#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Bilibili Audio/Video Proxy & Streaming Server
Ultra-lightweight, single-file, zero Docker dependency.
Compatible with Android 2.1+ browsers and Alpine Linux.

Features:
  - WBI signature mechanism for Bilibili API
  - FFmpeg real-time transcoding pipeline
  - Android 2.1/2.3.6 compatible HTML 4.01 UI
  - Server-side rendered pages (no AJAX dependency for feed)
  - MPEG-TS streaming for legacy devices
  - MP4 proxy with Range support
  - History tracking
"""

# ==============================================================================
#  ULTRA-LIGHTWEIGHT CONFIGURATION CENTER (ANDROID 2.1 & ALPINE COMPATIBLE)
# ==============================================================================

import os

# Load configuration from config files if they exist
def _load_config():
    """Load configuration from environment variables or config files."""
    config = {}

    # Website config
    website_conf = "/etc/bili_proxy/website.conf"
    if os.path.exists(website_conf):
        with open(website_conf, 'r') as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith('#') and '=' in line:
                    key, value = line.split('=', 1)
                    config[key.strip()] = value.strip()

    # FFmpeg config
    ffmpeg_conf = "/etc/bili_proxy/ffmpeg.conf"
    if os.path.exists(ffmpeg_conf):
        with open(ffmpeg_conf, 'r') as f:
            for line in f:
                line = line.strip()
                if line and not line.startswith('#') and '=' in line:
                    key, value = line.split('=', 1)
                    config[key.strip()] = value.strip()

    return config

_config = _load_config()

# Server configuration - priority: environment variable > config file > default
LISTEN_HOST    = os.environ.get("BILI_LISTEN_HOST", _config.get("LISTEN_HOST", "::"))
LISTEN_PORT    = int(os.environ.get("BILI_LISTEN_PORT", _config.get("LISTEN_PORT", "8000")))
COOKIE_PATH    = os.environ.get("BILI_COOKIE_FILE", "/etc/bili_proxy/bili_cookie")
HISTORY_PATH   = "/etc/bili_proxy/bili_history.json"
FFMPEG_PATH    = "ffmpeg"
MAX_FEED_COUNT = 20
COVER_QUALITY  = os.environ.get("BILI_COVER_QUALITY", _config.get("COVER_QUALITY", "360w_240h"))
MAX_HISTORY    = 50
LOG_PATH       = "/var/log/bili_proxy.log"

# FFmpeg transcoding parameters - from config or defaults
FFMPEG_VIDEO_CODEC   = "libx264"
FFMPEG_VIDEO_PROFILE = "baseline"
FFMPEG_VIDEO_LEVEL   = "3.0"
FFMPEG_RESOLUTION    = "640x360"
FFMPEG_FPS           = "24"
FFMPEG_VIDEO_BITRATE = "800k"
FFMPEG_AUDIO_CODEC    = "aac"
FFMPEG_AUDIO_BITRATE  = "192k"
FFMPEG_AUDIO_CHANNEL  = "2"
FFMPEG_AUDIO_SAMPLERATE = "44100"
FFMPEG_FORMAT         = "mpegts"

# Override FFmpeg threads from config
FFMPEG_THREADS = os.environ.get("BILI_FFMPEG_THREADS", _config.get("FFMPEG_THREADS", "1"))
# ==============================================================================

import os
import sys
import json
import time
import hashlib
import hmac
import struct
import socket
import threading
import subprocess
import logging
import re
import urllib.parse
import urllib.request
import ssl
from functools import partial
from http.server import BaseHTTPRequestHandler, HTTPServer
from socketserver import ThreadingMixIn
from datetime import datetime

# ==============================================================================
#  TS STREAM CACHE
# ==============================================================================
TS_CACHE_DIR     = "/tmp/bili_ts_cache"
TS_CACHE_MAX_AGE = 1800  # 30 minutes
_ts_cache        = {}    # {cache_key: {"path": ..., "created": ..., "complete": False}}
_ts_cache_lock   = threading.Lock()
# ==============================================================================

# ==============================================================================
#  LOGGING SETUP
# ==============================================================================
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(message)s",
    handlers=[
        logging.FileHandler(LOG_PATH, encoding="utf-8"),
        logging.StreamHandler(sys.stdout)
    ]
)
log = logging.getLogger("bili_proxy")

# ==============================================================================
#  SSL CONTEXT (skip verification for Bilibili API)
# ==============================================================================
def _make_ssl_ctx():
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    return ctx

_SSL_CTX = _make_ssl_ctx()

# ==============================================================================
#  COOKIE READER
# ==============================================================================
def read_cookie():
    try:
        with open(COOKIE_PATH, "r", encoding="utf-8") as f:
            return f.read().strip()
    except Exception as e:
        log.warning("Cannot read cookie: %s", e)
        return ""

# ==============================================================================
#  HISTORY MANAGEMENT
# ==============================================================================
_history_lock = threading.Lock()

def load_history():
    try:
        with open(HISTORY_PATH, "r", encoding="utf-8") as f:
            return json.loads(f.read())
    except Exception:
        return []

def save_history(history):
    try:
        with open(HISTORY_PATH, "w", encoding="utf-8") as f:
            f.write(json.dumps(history, ensure_ascii=False))
    except Exception as e:
        log.warning("Cannot save history: %s", e)

def add_history(bvid, title="", up="", pic=""):
    with _history_lock:
        h = load_history()
        # Remove duplicate
        h = [x for x in h if x.get("bvid") != bvid]
        h.insert(0, {
            "bvid": bvid,
            "title": title,
            "up": up,
            "pic": pic,
            "time": datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        })
        if len(h) > MAX_HISTORY:
            h = h[:MAX_HISTORY]
        save_history(h)

def clear_history():
    with _history_lock:
        save_history([])

# ==============================================================================
#  HTTP REQUEST HELPER
# ==============================================================================
_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                  "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36",
    "Referer": "https://www.bilibili.com",
    "Origin": "https://www.bilibili.com",
}

def api_get(url, extra_headers=None, timeout=15):
    """Perform an HTTP GET with Bilibili headers and return parsed JSON."""
    cookie = read_cookie()
    hdrs = dict(_HEADERS)
    if cookie:
        hdrs["Cookie"] = cookie
    if extra_headers:
        hdrs.update(extra_headers)
    req = urllib.request.Request(url, headers=hdrs)
    try:
        with urllib.request.urlopen(req, timeout=timeout, context=_SSL_CTX) as resp:
            data = resp.read()
            return json.loads(data.decode("utf-8"))
    except Exception as e:
        log.error("API GET failed [%s]: %s", url[:100], e)
        return None

def api_get_raw(url, extra_headers=None, timeout=15):
    """Perform an HTTP GET and return raw bytes + response object."""
    cookie = read_cookie()
    hdrs = dict(_HEADERS)
    if cookie:
        hdrs["Cookie"] = cookie
    if extra_headers:
        hdrs.update(extra_headers)
    req = urllib.request.Request(url, headers=hdrs)
    resp = urllib.request.urlopen(req, timeout=timeout, context=_SSL_CTX)
    return resp

# ==============================================================================
#  WBI SIGNATURE MECHANISM
# ==============================================================================
_WBI_MIXIN_KEY_ENC_TAB = [
    46, 47, 18, 2, 53, 8, 23, 32, 15, 50, 10, 31, 58, 3, 45, 35,
    27, 43, 5, 49, 33, 9, 42, 19, 29, 28, 14, 39, 12, 38, 41, 13,
    37, 48, 7, 16, 24, 55, 40, 61, 26, 17, 0, 1, 60, 51, 30, 4,
    22, 25, 54, 21, 56, 59, 6, 63, 57, 62, 11, 36, 20, 34, 44, 52
]

class WBISigner:
    def __init__(self):
        self._mixin_key = ""
        self._last_update = 0
        self._lock = threading.Lock()

    def _get_mixin_key(self):
        """Fetch WBI keys and compute mixin_key."""
        now = time.time()
        if self._mixin_key and (now - self._last_update) < 600:
            return self._mixin_key

        with self._lock:
            if self._mixin_key and (now - self._last_update) < 600:
                return self._mixin_key

            log.info("Refreshing WBI keys...")
            nav_data = api_get("https://api.bilibili.com/x/web-interface/nav")
            if not nav_data or nav_data.get("code") != 0:
                log.warning("Failed to fetch WBI nav, using fallback")
                return self._mixin_key

            wbi_img = nav_data.get("data", {}).get("wbi_img", {})
            img_url = wbi_img.get("img_url", "")
            sub_url = wbi_img.get("sub_url", "")

            img_key = img_url.rsplit("/", 1)[-1].split(".")[0] if img_url else ""
            sub_key = sub_url.rsplit("/", 1)[-1].split(".")[0] if sub_url else ""

            raw = img_key + sub_key
            mixin_key = "".join(raw[i] for i in _WBI_MIXIN_KEY_ENC_TAB if i < len(raw))[:32]

            self._mixin_key = mixin_key
            self._last_update = time.time()
            log.info("WBI mixin_key updated: %s...", mixin_key[:8])
            return mixin_key

    def sign(self, params):
        """Sign parameters with WBI and return signed params dict."""
        mixin_key = self._get_mixin_key()
        params["wts"] = int(time.time())

        # Filter illegal chars from values
        filtered = {}
        for k, v in params.items():
            sv = str(v)
            sv = re.sub(r"[!'()*]", "", sv)
            filtered[k] = sv

        # Sort by key
        sorted_keys = sorted(filtered.keys())
        query = urllib.parse.urlencode([(k, filtered[k]) for k in sorted_keys])
        w_rid = hashlib.md5((query + mixin_key).encode("utf-8")).hexdigest()

        filtered["w_rid"] = w_rid
        return filtered

_wbi = WBISigner()

# ==============================================================================
#  TS CACHE HELPERS
# ==============================================================================
def _cache_cleanup():
    """Remove expired entries from TS cache."""
    now = time.time()
    with _ts_cache_lock:
        expired = [k for k, v in _ts_cache.items() if now - v["created"] > TS_CACHE_MAX_AGE]
        for k in expired:
            info = _ts_cache.pop(k, None)
            if info and info.get("path"):
                try:
                    os.remove(info["path"])
                except OSError:
                    pass
    try:
        os.makedirs(TS_CACHE_DIR, exist_ok=True)
        for fname in os.listdir(TS_CACHE_DIR):
            fpath = os.path.join(TS_CACHE_DIR, fname)
            try:
                if now - os.path.getmtime(fpath) > TS_CACHE_MAX_AGE:
                    os.remove(fpath)
            except OSError:
                pass
    except OSError:
        pass

def _cache_size_bytes():
    """Return total size of cached TS files in bytes."""
    total = 0
    try:
        os.makedirs(TS_CACHE_DIR, exist_ok=True)
        for fname in os.listdir(TS_CACHE_DIR):
            try:
                total += os.path.getsize(os.path.join(TS_CACHE_DIR, fname))
            except OSError:
                pass
    except OSError:
        pass
    return total

# ==============================================================================
#  BILIBILI API FUNCTIONS
# ==============================================================================
def get_recommend_feed(count=20):
    """Get recommended videos from Bilibili home feed."""
    params = _wbi.sign({
        "ps": count,
        "fresh_idx": 1,
        "feed_version": "V8",
        "homepage_ver": 1,
    })
    url = "https://api.bilibili.com/x/web-interface/wbi/index/top/feed/rcmd?" + urllib.parse.urlencode(params)
    data = api_get(url)
    if not data or data.get("code") != 0:
        log.warning("Feed API failed: %s", data)
        return []
    items = data.get("data", {}).get("item", [])
    results = []
    for it in items:
        bvid = it.get("bvid", "")
        if not bvid:
            continue
        owner = it.get("owner", {})
        stat = it.get("stat") or {}
        duration = it.get("duration", 0)
        mm, ss = divmod(duration, 60)
        results.append({
            "bvid": bvid,
            "aid": it.get("aid", 0),
            "title": it.get("title", ""),
            "pic": it.get("pic", ""),
            "up": (owner or {}).get("name", ""),
            "up_mid": (owner or {}).get("mid", 0),
            "view": stat.get("view", 0),
            "danmaku": stat.get("danmaku", 0),
            "like": stat.get("like", 0),
            "duration": "%d:%02d" % (mm, ss),
        })
    return results

def search_videos(keyword, page=1, page_size=20):
    """Search Bilibili videos by keyword."""
    log.info("Searching: keyword=%s, page=%d", keyword, page)
    params = _wbi.sign({
        "search_type": "video",
        "keyword": keyword,
        "page": page,
        "page_size": page_size,
        "order": "totalrank",
    })
    url = "https://api.bilibili.com/x/web-interface/wbi/search/type?" + urllib.parse.urlencode(params)
    log.info("Search URL: %s", url[:100])
    data = api_get(url)
    if not data:
        log.error("Search API returned None for keyword: %s", keyword)
        return []
    if data.get("code") != 0:
        log.error("Search API error: code=%s, msg=%s, keyword=%s", data.get("code"), data.get("message", ""), keyword)
        return []
    results_data = data.get("data", {}).get("result", [])
    log.info("Search results count: %d", len(results_data))
    results = []
    for it in results_data:
        duration_str = it.get("duration", "0:00")
        results.append({
            "bvid": it.get("bvid", ""),
            "aid": it.get("aid", 0),
            "title": _strip_html(it.get("title", "")),
            "pic": it.get("pic", ""),
            "up": it.get("author", ""),
            "up_mid": it.get("mid", 0),
            "view": it.get("play", 0),
            "danmaku": it.get("video_review", 0),
            "like": 0,
            "duration": duration_str,
            "description": it.get("description", ""),
        })
    return results

def get_video_detail(bvid):
    """Get video detail info including cid, stat, description."""
    log.info("get_video_detail: bvid=%s", bvid)
    url = "https://api.bilibili.com/x/web-interface/view?bvid=" + bvid
    data = api_get(url)
    if not data:
        log.error("get_video_detail returned None for bvid=%s", bvid)
        return None
    if data.get("code") != 0:
        log.error("get_video_detail error: code=%s, msg=%s, bvid=%s", data.get("code"), data.get("message", ""), bvid)
        return None
    d = data.get("data", {})
    owner = d.get("owner", {})
    stat = d.get("stat", {})
    duration = d.get("duration", 0)
    mm, ss = divmod(duration, 60)
    return {
        "bvid": d.get("bvid", ""),
        "aid": d.get("aid", 0),
        "cid": d.get("cid", 0),
        "title": d.get("title", ""),
        "desc": d.get("desc", ""),
        "pic": d.get("pic", ""),
        "up": owner.get("name", ""),
        "up_mid": owner.get("mid", 0),
        "duration": "%d:%02d" % (mm, ss),
        "duration_sec": duration,
        "view": stat.get("view", 0),
        "danmaku": stat.get("danmaku", 0),
        "like": stat.get("like", 0),
        "coin": stat.get("coin", 0),
        "favorite": stat.get("favorite", 0),
        "reply": stat.get("reply", 0),
        "share": stat.get("share", 0),
        "pages": d.get("pages", []),
    }

def get_play_url(bvid, cid=None, qn=32):
    """Get video stream direct URL."""
    log.info("get_play_url: bvid=%s, cid=%s, qn=%d", bvid, cid, qn)
    if not cid:
        detail = get_video_detail(bvid)
        if not detail:
            log.error("get_video_detail returned None for bvid=%s", bvid)
            return None
        cid = detail["cid"]
        log.info("get_play_url: resolved cid=%d", cid)
    params = _wbi.sign({
        "bvid": bvid,
        "cid": cid,
        "qn": qn,
        "fnval": 4048,
        "fourk": 0,
    })
    url = "https://api.bilibili.com/x/player/wbi/playurl?" + urllib.parse.urlencode(params)
    log.info("Play URL API: %s", url[:100])
    data = api_get(url)
    if not data:
        log.error("Play URL API returned None for bvid=%s", bvid)
        return None
    if data.get("code") != 0:
        log.error("Play URL API error: code=%s, msg=%s, bvid=%s", data.get("code"), data.get("message", ""), bvid)
        return None
    d = data.get("data", {})
    dash = d.get("dash")
    durl = d.get("durl")

    result = {"audio_url": "", "video_url": "", "durl": ""}

    if dash:
        # Prefer lowest quality for compatibility
        videos = dash.get("video", [])
        audios = dash.get("audio", [])
        if videos:
            # Pick the lowest bandwidth video
            videos.sort(key=lambda x: x.get("bandwidth", 0))
            result["video_url"] = videos[0].get("baseUrl") or videos[0].get("base_url", "")
        if audios:
            audios.sort(key=lambda x: x.get("bandwidth", 0))
            result["audio_url"] = audios[0].get("baseUrl") or audios[0].get("base_url", "")
        log.info("Play URL result: dash mode, video_url=%s, audio_url=%s", 
                 result["video_url"][:50] if result["video_url"] else "None",
                 result["audio_url"][:50] if result["audio_url"] else "None")
    elif durl:
        result["durl"] = durl[0].get("url", "") if durl else ""
        log.info("Play URL result: durl mode, durl=%s", result["durl"][:50] if result["durl"] else "None")
    else:
        log.warning("Play URL result: no dash or durl found")

    return result

def get_favorites_list(mid, page=1, page_size=20):
    """Get user's favorites list."""
    params = _wbi.sign({
        "up_mid": mid,
        "page": page,
        "page_size": page_size,
    })
    url = "https://api.bilibili.com/x/v3/fav/folder/created/list-all?" + urllib.parse.urlencode(params)
    data = api_get(url)
    if not data or data.get("code") != 0:
        return []
    return data.get("data", {}).get("list", [])

def get_watch_later(page=1, page_size=20):
    """Get watch later list."""
    params = _wbi.sign({"page": page, "page_size": page_size})
    url = "https://api.bilibili.com/x/v2/history/toview/web?" + urllib.parse.urlencode(params)
    data = api_get(url)
    if not data or data.get("code") != 0:
        return []
    items = data.get("data", {}).get("list", [])
    results = []
    for it in items:
        owner = it.get("owner", {})
        stat = it.get("stat") or {}
        duration = it.get("duration", 0)
        mm, ss = divmod(duration, 60)
        results.append({
            "bvid": it.get("bvid", ""),
            "title": it.get("title", ""),
            "pic": it.get("pic", ""),
            "up": owner.get("name", ""),
            "view": stat.get("view", 0),
            "duration": "%d:%02d" % (mm, ss),
        })
    return results

def get_user_info():
    """Get current logged-in user info."""
    data = api_get("https://api.bilibili.com/x/web-interface/nav")
    if not data or data.get("code") != 0:
        return None
    d = data.get("data", {})
    return {
        "mid": d.get("mid", 0),
        "uname": d.get("uname", ""),
        "face": d.get("face", ""),
        "vip": d.get("vipStatus", 0),
    }

# ==============================================================================
#  UTILITY
# ==============================================================================
def _strip_html(s):
    return re.sub(r"<[^>]+>", "", s)

def _fmt_num(n):
    if n >= 10000:
        return "%.1f万" % (n / 10000)
    return str(n)

def _safe_filename(s):
    return re.sub(r'[\\/:*?"<>|]', '_', s)

# ==============================================================================
#  HTML TEMPLATES (HTML 4.01 / CSS 2.1 / ECMAScript 3)
# ==============================================================================

_CSS = """
body { margin:0; padding:0; background:#1a1a2e; color:#e0e0e0; font-family:Arial,Helvetica,sans-serif; font-size:14px; }
a { color:#4fc3f7; text-decoration:none; }
a:hover { text-decoration:underline; }
h1 { margin:0; padding:10px 15px; background:#16213e; color:#e94560; font-size:20px; border-bottom:2px solid #e94560; }
h2 { margin:10px 0 5px; font-size:16px; color:#4fc3f7; }
.nav { background:#16213e; padding:8px 15px; border-bottom:1px solid #333; }
.nav a { display:inline-block; padding:6px 14px; margin-right:5px; background:#0f3460; color:#e0e0e0; border:1px solid #333; font-size:13px; }
.nav a.active { background:#e94560; color:#fff; border-color:#e94560; }
.btn { display:inline-block; padding:8px 18px; margin:4px; background:#e94560; color:#fff; border:1px solid #c0392b; font-size:13px; cursor:pointer; }
.btn:hover { background:#c0392b; }
.btn-big { padding:14px 28px; font-size:16px; }
.btn-sm { padding:4px 10px; font-size:12px; }
.btn-blue { background:#0f3460; border-color:#1a5276; }
.btn-blue:hover { background:#1a5276; }
.btn-green { background:#27ae60; border-color:#1e8449; }
.btn-green:hover { background:#1e8449; }
.card { background:#16213e; border:1px solid #333; margin:8px 10px; padding:10px; }
.card-img { width:160px; height:100px; object-fit:cover; border:1px solid #333; }
.card-title { font-size:14px; font-weight:bold; color:#e0e0e0; margin-bottom:4px; }
.card-info { font-size:12px; color:#999; }
.container { padding:10px; }
.search-box { padding:10px; background:#16213e; border-bottom:1px solid #333; }
.search-box input[type=text] { width:70%; padding:6px 10px; background:#1a1a2e; color:#e0e0e0; border:1px solid #555; font-size:14px; }
.detail-pic { max-width:300px; max-height:200px; border:1px solid #333; }
.stat-box { background:#0f3460; border:1px solid #1a5276; padding:8px; margin:5px 0; }
.stat-item { display:inline-block; margin-right:15px; font-size:13px; }
.stat-num { color:#e94560; font-weight:bold; }
.tab-content { display:none; }
.tab-content.active { display:block; }
.footer { text-align:center; padding:10px; color:#666; font-size:11px; border-top:1px solid #333; margin-top:20px; }
.msg { padding:15px; text-align:center; color:#999; }
.play-link { display:block; padding:12px; margin:8px 0; background:#e94560; color:#fff; text-align:center; font-size:15px; border:1px solid #c0392b; }
.play-link:hover { background:#c0392b; text-decoration:none; }
table.info-table { width:100%; border-collapse:collapse; }
table.info-table td { padding:6px 10px; border-bottom:1px solid #333; vertical-align:top; }
table.info-table td:first-child { width:80px; color:#999; white-space:nowrap; }
"""

def _base_html(title, body_content, active_tab="feed"):
    tabs = [
        ("feed", "推荐", "/"),
        ("search", "搜索", "/?tab=search"),
        ("favorites", "收藏", "/?tab=favorites"),
        ("history", "历史", "/?tab=history"),
    ]
    nav_html = ""
    for tid, tlabel, turl in tabs:
        cls = ' class="active"' if tid == active_tab else ""
        nav_html += '<a href="%s"%s>%s</a>' % (turl, cls, tlabel)

    return """<!DOCTYPE html>
<html>
<head>
<meta http-equiv="Content-Type" content="text/html; charset=utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1.0,maximum-scale=1.0,user-scalable=no">
<title>%s</title>
<style type="text/css">%s</style>
</head>
<body>
<h1>BiliProxy</h1>
<div class="nav">%s</div>
%s
<div class="footer">BiliProxy - Ultra-lightweight Bilibili Proxy Server | Android 2.1 Compatible</div>
</body>
</html>""" % (title, _CSS, nav_html, body_content)

def _render_video_card(v, show_detail=True):
    """Render a single video card as table row."""
    pic = v.get("pic", "")
    if pic and not pic.startswith("http"):
        pic = "https:" + pic
    bvid = v.get("bvid", "")
    title = v.get("title", "")
    up = v.get("up", "")
    duration = v.get("duration", "")
    view = _fmt_num(v.get("view", 0))

    detail_link = '/detail?bvid=%s' % bvid
    stream_link = '/v/%s.ts' % bvid

    html = '<div class="card">'
    html += '<table width="100%%"><tr>'
    html += '<td width="170" valign="top">'
    if pic:
        html += '<img src="/cover?url=%s" class="card-img" alt="cover">' % urllib.parse.quote(pic, safe="")
    html += '</td>'
    html += '<td valign="top" style="padding-left:10px;">'
    html += '<div class="card-title">%s</div>' % title
    html += '<div class="card-info">UP: %s | %s | %s</div>' % (up, view, duration)
    html += '<div style="margin-top:8px;">'
    html += '<a class="btn btn-sm" href="%s">TS流播放</a> ' % stream_link
    html += '<a class="btn btn-sm btn-blue" href="/proxy?bvid=%s">MP4下载</a> ' % bvid
    if show_detail:
        html += '<a class="btn btn-sm btn-green" href="%s">详情</a>' % detail_link
    html += '</div></td></tr></table></div>'
    return html

# ==============================================================================
#  PAGE RENDERERS
# ==============================================================================

def page_feed():
    """Server-side rendered feed page."""
    items = get_recommend_feed(MAX_FEED_COUNT)
    if not items:
        body = '<div class="msg">无法获取推荐列表，请检查Cookie是否有效。</div>'
        return _base_html("推荐 - BiliProxy", body, "feed")

    body = '<div class="container">'
    body += '<div style="margin-bottom:10px;">'
    body += '<a class="btn btn-sm" href="/?tab=feed&refresh=1">刷新推荐</a> '
    body += '<a class="btn btn-sm btn-green" href="/random">随机播放</a>'
    body += '</div>'
    for v in items:
        body += _render_video_card(v)
    body += '</div>'
    return _base_html("推荐 - BiliProxy", body, "feed")

def page_search(keyword="", page=1):
    """Server-side rendered search page."""
    body = '<div class="search-box">'
    body += '<form method="get" action="/">'
    body += '<input type="hidden" name="tab" value="search">'
    body += '<input type="text" name="q" value="%s" placeholder="搜索视频..."> ' % _strip_html(keyword)
    body += '<input type="submit" class="btn btn-sm" value="搜索">'
    body += '</form></div>'
    body += '<div class="container">'

    if keyword:
        items = search_videos(keyword, page)
        if items:
            for v in items:
                body += _render_video_card(v)
            if page > 1:
                body += '<a class="btn btn-sm" href="/?tab=search&q=%s&page=%d">上一页</a> ' % (
                    urllib.parse.quote(keyword), page - 1)
            body += '<a class="btn btn-sm" href="/?tab=search&q=%s&page=%d">下一页</a> ' % (
                urllib.parse.quote(keyword), page + 1)
        else:
            body += '<div class="msg">未找到相关视频。</div>'
    else:
        body += '<div class="msg">请输入关键词搜索。</div>'
    body += '</div>'
    return _base_html("搜索 - BiliProxy", body, "search")

def page_favorites():
    """Server-side rendered favorites page - collection list only."""
    body = '<div class="container">'

    # 稍后观看 as a clickable entry
    wl = get_watch_later()
    wl_count = len(wl) if wl else 0
    body += '<div class="card">'
    body += '<table width="100%"><tr>'
    body += '<td><b>稍后观看</b> (%d个)</td>' % wl_count
    body += '<td align="right"><a class="btn btn-sm" href="/fav?id=watch_later&page=1">查看</a></td>'
    body += '</tr></table></div>'

    # Regular collections
    user = get_user_info()
    if user and user.get("mid"):
        favs = get_favorites_list(user["mid"])
        if favs:
            for fav in favs:
                body += '<div class="card">'
                body += '<table width="100%"><tr>'
                body += '<td><b>%s</b> (%d个)</td>' % (fav.get("title", ""), fav.get("media_count", 0))
                body += '<td align="right"><a class="btn btn-sm" href="/fav?id=%d&page=1">查看</a></td>' % fav.get("id", 0)
                body += '</tr></table></div>'
        else:
            body += '<div class="msg">无收藏夹。</div>'
    else:
        body += '<div class="msg">请登录后查看收藏。</div>'
    body += '</div>'
    return _base_html("收藏 - BiliProxy", body, "favorites")

def page_wl_detail(page=1):
    """Show watch later videos with pagination."""
    wl = get_watch_later(page)
    body = '<div class="container">'
    body += '<a href="/?tab=favorites">返回收藏夹</a>'
    if wl:
        for v in wl:
            body += _render_video_card(v)
        # Pagination controls
        body += '<div style="margin-top:10px;">'
        if page > 1:
            body += '<a class="btn btn-sm" href="/fav?id=watch_later&page=%d">上一页</a> ' % (page - 1)
        if len(wl) >= 20:
            body += '<a class="btn btn-sm" href="/fav?id=watch_later&page=%d">下一页</a>' % (page + 1)
        body += '</div>'
    else:
        body += '<div class="msg">稍后观看列表为空。</div>'
    body += '</div>'
    return _base_html("稍后观看 - BiliProxy", body, "favorites")

def page_history():
    """Server-side rendered history page."""
    items = load_history()
    body = '<div class="container">'
    if items:
        body += '<div style="margin-bottom:10px;">'
        body += '<a class="btn btn-sm" href="/clear_history">清空历史</a>'
        body += '</div>'
        for v in items:
            body += '<div class="card">'
            body += '<table width="100%%"><tr>'
            pic = v.get("pic", "")
            if pic and not pic.startswith("http"):
                pic = "https:" + pic
            body += '<td width="170" valign="top">'
            if pic:
                body += '<img src="/cover?url=%s" class="card-img" alt="cover">' % urllib.parse.quote(pic, safe="")
            body += '</td>'
            body += '<td valign="top" style="padding-left:10px;">'
            body += '<div class="card-title">%s</div>' % v.get("title", "")
            body += '<div class="card-info">UP: %s | %s</div>' % (v.get("up", ""), v.get("time", ""))
            body += '<div style="margin-top:8px;">'
            body += '<a class="btn btn-sm" href="/v/%s.ts">TS流播放</a> ' % v.get("bvid", "")
            body += '<a class="btn btn-sm btn-blue" href="/proxy?bvid=%s">MP4下载</a> ' % v.get("bvid", "")
            body += '<a class="btn btn-sm btn-green" href="/detail?bvid=%s">详情</a>' % v.get("bvid", "")
            body += '</div></td></tr></table></div>'
    else:
        body += '<div class="msg">暂无观看历史。</div>'
    body += '</div>'
    return _base_html("历史 - BiliProxy", body, "history")

def page_detail(bvid):
    """Video detail page."""
    detail = get_video_detail(bvid)
    if not detail:
        return _base_html("错误", '<div class="msg">无法获取视频信息。</div>', "feed")

    add_history(bvid, detail.get("title", ""), detail.get("up", ""), detail.get("pic", ""))

    pic = detail.get("pic", "")
    if pic and not pic.startswith("http"):
        pic = "https:" + pic

    body = '<div class="container">'
    body += '<a href="/">返回首页</a>'
    body += '<h2>%s</h2>' % detail.get("title", "")
    if pic:
        body += '<img src="/cover?url=%s" class="detail-pic" alt="cover"><br><br>' % urllib.parse.quote(pic, safe="")

    body += '<table class="info-table">'
    body += '<tr><td>UP主</td><td>%s</td></tr>' % detail.get("up", "")
    body += '<tr><td>时长</td><td>%s</td></tr>' % detail.get("duration", "")
    body += '<tr><td>播放</td><td class="stat-num">%s</td></tr>' % _fmt_num(detail.get("view", 0))
    body += '<tr><td>弹幕</td><td class="stat-num">%s</td></tr>' % _fmt_num(detail.get("danmaku", 0))
    body += '<tr><td>点赞</td><td class="stat-num">%s</td></tr>' % _fmt_num(detail.get("like", 0))
    body += '<tr><td>投币</td><td class="stat-num">%s</td></tr>' % _fmt_num(detail.get("coin", 0))
    body += '<tr><td>收藏</td><td class="stat-num">%s</td></tr>' % _fmt_num(detail.get("favorite", 0))
    body += '<tr><td>评论</td><td class="stat-num">%s</td></tr>' % _fmt_num(detail.get("reply", 0))
    body += '<tr><td>分享</td><td class="stat-num">%s</td></tr>' % _fmt_num(detail.get("share", 0))
    body += '<tr><td>简介</td><td>%s</td></tr>' % _strip_html(detail.get("desc", ""))
    body += '</table>'

    body += '<div style="margin-top:15px;">'
    body += '<a class="play-link" href="/v/%s.ts">&#9654; TS流播放 (MPEG-TS / 低延迟)</a>' % bvid
    body += '<a class="play-link" href="/proxy?bvid=%s" style="background:#0f3460;border-color:#1a5276;">&#8681; MP4直链下载</a>' % bvid
    body += '<a class="play-link" href="/play?bvid=%s" style="background:#27ae60;border-color:#1e8449;">&#9654; 播放页 (MX Player兼容)</a>' % bvid
    body += '<a class="play-link" href="/mp3?bvid=%s" style="background:#8e44ad;border-color:#6c3483;">&#8681; MP3下载 (192kbps)</a>' % bvid
    body += '</div>'

    # Stream link copy section
    body += '<div style="margin-top:20px;padding:15px;background:#16213e;border:1px solid #333;">'
    body += '<h2 style="margin-top:0;">视频流链接</h2>'
    body += '<p style="color:#999;font-size:12px;margin-bottom:10px;">复制下方链接到播放器或下载工具中使用：</p>'
    body += '<label style="display:block;color:#999;font-size:12px;margin-bottom:3px;">TS流链接 (MPEG-TS / H.264 Baseline):</label>'
    body += '<div style="display:table;width:100%;margin-bottom:10px;">'
    body += '<input type="text" id="ts_url" data-path="/v/%s.ts" style="display:table-cell;width:100%%;padding:8px;background:#0d1b2a;border:1px solid #555;color:#e0e0e0;font-size:12px;font-family:monospace;" readonly>' % bvid
    body += '<button onclick="document.getElementById(\'ts_url\').focus();document.getElementById(\'ts_url\').select();" style="display:table-cell;padding:8px 12px;background:#e94560;color:#fff;border:1px solid #c0392b;font-size:12px;cursor:pointer;white-space:nowrap;">复制</button>'
    body += '</div>'
    body += '<label style="display:block;color:#999;font-size:12px;margin-bottom:3px;">MP4直链 (DASH视频):</label>'
    body += '<div style="display:table;width:100%;margin-bottom:10px;">'
    body += '<input type="text" id="mp4_url" data-path="/proxy?bvid=%s" style="display:table-cell;width:100%%;padding:8px;background:#0d1b2a;border:1px solid #555;color:#e0e0e0;font-size:12px;font-family:monospace;" readonly>' % bvid
    body += '<button onclick="document.getElementById(\'mp4_url\').focus();document.getElementById(\'mp4_url\').select();" style="display:table-cell;padding:8px 12px;background:#e94560;color:#fff;border:1px solid #c0392b;font-size:12px;cursor:pointer;white-space:nowrap;">复制</button>'
    body += '</div>'
    body += '<label style="display:block;color:#999;font-size:12px;margin-bottom:3px;">MP3下载链接 (192kbps):</label>'
    body += '<div style="display:table;width:100%;">'
    body += '<input type="text" id="mp3_url" data-path="/mp3?bvid=%s" style="display:table-cell;width:100%%;padding:8px;background:#0d1b2a;border:1px solid #555;color:#e0e0e0;font-size:12px;font-family:monospace;" readonly>' % bvid
    body += '<button onclick="document.getElementById(\'mp3_url\').focus();document.getElementById(\'mp3_url\').select();" style="display:table-cell;padding:8px 12px;background:#e94560;color:#fff;border:1px solid #c0392b;font-size:12px;cursor:pointer;white-space:nowrap;">复制</button>'
    body += '</div>'
    body += '<script>var o=window.location.origin;document.querySelectorAll("input[data-path]").forEach(function(e){e.value=o+e.dataset.path;});</script>'
    body += '</div>'

    # P / multi-part
    pages = detail.get("pages", [])
    if len(pages) > 1:
        body += '<h2>分P列表</h2>'
        for p in pages:
            p_cid = p.get("cid", 0)
            p_part = p.get("part", "")
            p_page = p.get("page", 1)
            body += '<div class="card">'
            body += 'P%d: %s ' % (p_page, p_part)
            body += '<a class="btn btn-sm" href="/v/%s.ts?cid=%d">播放</a>' % (bvid, p_cid)
            body += '</div>'

    body += '</div>'
    return _base_html("详情 - BiliProxy", body, "feed")

def page_play(bvid):
    """MX Player / legacy device compatible play page."""
    detail = get_video_detail(bvid)
    title = detail.get("title", bvid) if detail else bvid

    body = '<div class="container">'
    body += '<h2>%s</h2>' % title
    body += '<p style="color:#999;">选择播放方式：</p>'

    body += '<a class="play-link" href="/v/%s.ts">&#9654; TS流 (MPEG-TS / H.264 Baseline)</a>' % bvid
    body += '<a class="play-link" href="/proxy?bvid=%s" style="background:#0f3460;border-color:#1a5276;">&#8681; MP4直链</a>' % bvid
    body += '<a class="play-link" href="/download?bvid=%s" style="background:#8e44ad;border-color:#6c3483;">&#8681; 下载MP4文件</a>' % bvid
    body += '<a class="play-link" href="/mp3?bvid=%s" style="background:#c0392b;border-color:#922b21;">&#8681; MP3下载 (192kbps)</a>' % bvid

    body += '<div style="margin-top:15px;padding:10px;background:#16213e;border:1px solid #333;">'
    body += '<p style="color:#999;font-size:12px;">提示：在Android设备上，点击上方链接后系统会弹出播放器选择窗口。'
    body += '推荐使用 MX Player 或 VPlayer 进行播放。</p>'
    body += '</div>'

    # Stream link copy section
    body += '<div style="margin-top:20px;padding:15px;background:#16213e;border:1px solid #333;">'
    body += '<h2 style="margin-top:0;">视频流链接</h2>'
    body += '<p style="color:#999;font-size:12px;margin-bottom:10px;">复制下方链接到播放器或下载工具中使用：</p>'
    body += '<label style="display:block;color:#999;font-size:12px;margin-bottom:3px;">TS流链接 (MPEG-TS / H.264 Baseline):</label>'
    body += '<div style="display:table;width:100%;margin-bottom:10px;">'
    body += '<input type="text" id="ts_url2" data-path="/v/%s.ts" style="display:table-cell;width:100%%;padding:8px;background:#0d1b2a;border:1px solid #555;color:#e0e0e0;font-size:12px;font-family:monospace;" readonly>' % bvid
    body += '<button onclick="document.getElementById(\'ts_url2\').focus();document.getElementById(\'ts_url2\').select();" style="display:table-cell;padding:8px 12px;background:#e94560;color:#fff;border:1px solid #c0392b;font-size:12px;cursor:pointer;white-space:nowrap;">复制</button>'
    body += '</div>'
    body += '<label style="display:block;color:#999;font-size:12px;margin-bottom:3px;">MP4直链 (DASH视频):</label>'
    body += '<div style="display:table;width:100%;">'
    body += '<input type="text" id="mp4_url2" data-path="/proxy?bvid=%s" style="display:table-cell;width:100%%;padding:8px;background:#0d1b2a;border:1px solid #555;color:#e0e0e0;font-size:12px;font-family:monospace;" readonly>' % bvid
    body += '<button onclick="document.getElementById(\'mp4_url2\').focus();document.getElementById(\'mp4_url2\').select();" style="display:table-cell;padding:8px 12px;background:#e94560;color:#fff;border:1px solid #c0392b;font-size:12px;cursor:pointer;white-space:nowrap;">复制</button>'
    body += '</div>'
    body += '<label style="display:block;color:#999;font-size:12px;margin-bottom:3px;">MP3下载链接 (192kbps):</label>'
    body += '<div style="display:table;width:100%;">'
    body += '<input type="text" id="mp3_url2" data-path="/mp3?bvid=%s" style="display:table-cell;width:100%%;padding:8px;background:#0d1b2a;border:1px solid #555;color:#e0e0e0;font-size:12px;font-family:monospace;" readonly>' % bvid
    body += '<button onclick="document.getElementById(\'mp3_url2\').focus();document.getElementById(\'mp3_url2\').select();" style="display:table-cell;padding:8px 12px;background:#e94560;color:#fff;border:1px solid #c0392b;font-size:12px;cursor:pointer;white-space:nowrap;">复制</button>'
    body += '</div>'
    body += '<script>var o=window.location.origin;document.querySelectorAll("input[data-path]").forEach(function(e){e.value=o+e.dataset.path;});</script>'
    body += '</div>'

    body += '<br><a href="/detail?bvid=%s">返回详情</a>' % bvid
    body += '</div>'
    return _base_html("播放 - BiliProxy", body, "feed")

def page_fav_detail(fav_id, page=1):
    """Show videos in a specific favorites folder."""
    params = _wbi.sign({
        "media_id": fav_id,
        "pn": page,
        "ps": 20,
        "order": "mtime",
    })
    url = "https://api.bilibili.com/x/v3/fav/resource/list?" + urllib.parse.urlencode(params)
    data = api_get(url)

    body = '<div class="container">'
    body += '<a href="/?tab=favorites">返回收藏夹</a>'
    if data and data.get("code") == 0:
        has_more = data.get("data", {}).get("has_more", False)
        medias = data.get("data", {}).get("medias", [])
        if medias:
            for m in medias:
                owner = (m.get("upper") or {})
                duration = m.get("duration", 0)
                mm, ss = divmod(duration, 60)
                v = {
                    "bvid": m.get("bvid", ""),
                    "title": m.get("title", ""),
                    "pic": m.get("cover", ""),
                    "up": owner.get("name", ""),
                    "view": (m.get("cnt_info") or {}).get("play", 0),
                    "duration": "%d:%02d" % (mm, ss),
                }
                body += _render_video_card(v)
            # Pagination controls
            body += '<div style="margin-top:10px;">'
            if page > 1:
                body += '<a class="btn btn-sm" href="/fav?id=%d&page=%d">上一页</a> ' % (fav_id, page - 1)
            if has_more:
                body += '<a class="btn btn-sm" href="/fav?id=%d&page=%d">下一页</a>' % (fav_id, page + 1)
            body += '</div>'
        else:
            body += '<div class="msg">收藏夹为空。</div>'
    else:
        body += '<div class="msg">无法获取收藏夹内容。</div>'
    body += '</div>'
    return _base_html("收藏夹 - BiliProxy", body, "favorites")

# ==============================================================================
#  HTTP REQUEST HANDLER
# ==============================================================================

class BiliProxyHandler(BaseHTTPRequestHandler):
    """HTTP request handler for BiliProxy."""

    server_version = "BiliProxy/1.0"

    def log_message(self, format, *args):
        log.info("%s - %s", self.client_address[0], format % args)

    def _send_html(self, html, code=200):
        encoded = html.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(encoded)))
        self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.write(encoded)

    def _send_error_page(self, code, msg):
        html = _base_html("错误", '<div class="msg">%s</div>' % msg, "feed")
        self._send_html(html, code)

    def _send_redirect(self, url):
        self.send_response(302)
        self.send_header("Location", url)
        self.send_header("Connection", "close")
        self.end_headers()

    def do_GET(self):
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        qs = urllib.parse.parse_qs(parsed.query)

        try:
            if path == "/":
                tab = qs.get("tab", ["feed"])[0]
                if tab == "search":
                    keyword = qs.get("q", [""])[0]
                    page = int(qs.get("page", ["1"])[0])
                    self._send_html(page_search(keyword, page))
                elif tab == "favorites":
                    self._send_html(page_favorites())
                elif tab == "history":
                    self._send_html(page_history())
                else:
                    refresh = qs.get("refresh", [""])[0]
                    if refresh:
                        self._send_html(page_feed())
                    else:
                        self._send_html(page_feed())

            elif path == "/detail":
                bvid = qs.get("bvid", [""])[0]
                if not bvid:
                    self._send_error_page(400, "缺少bvid参数")
                else:
                    self._send_html(page_detail(bvid))

            elif path == "/play":
                bvid = qs.get("bvid", [""])[0]
                if not bvid:
                    self._send_error_page(400, "缺少bvid参数")
                else:
                    self._send_html(page_play(bvid))

            elif path == "/fav":
                fav_id = qs.get("id", [""])[0]
                page = int(qs.get("page", ["1"])[0])
                if fav_id == "watch_later":
                    self._send_html(page_wl_detail(page))
                elif fav_id:
                    self._send_html(page_fav_detail(int(fav_id), page))
                else:
                    self._send_html(page_favorites())

            elif path == "/random":
                items = get_recommend_feed(MAX_FEED_COUNT)
                if items:
                    import random
                    v = random.choice(items)
                    self._send_redirect("/play?bvid=%s" % v["bvid"])
                else:
                    self._send_error_page(500, "无法获取推荐列表")

            elif path == "/clear_history":
                clear_history()
                self._send_redirect("/?tab=history")

            elif path.startswith("/v/") and path.endswith(".ts"):
                # MPEG-TS streaming endpoint
                bvid = path[3:-3]  # Remove /v/ prefix and .ts suffix
                cid = qs.get("cid", [None])[0]
                self._handle_ts_stream(bvid, cid)

            elif path == "/mp3":
                bvid = qs.get("bvid", [""])[0]
                cid = qs.get("cid", [None])[0]
                if not bvid:
                    self._send_error_page(400, "缺少bvid参数")
                else:
                    self._handle_mp3(bvid, cid)

            elif path == "/cover":
                url = qs.get("url", [""])[0]
                if not url:
                    self._send_error_page(400, "缺少url参数")
                else:
                    self._handle_cover(url)

            elif path == "/proxy":
                bvid = qs.get("bvid", [""])[0]
                log.info("MP4 proxy request: bvid=%s", bvid)
                if not bvid:
                    self._send_error_page(400, "缺少bvid参数")
                else:
                    self._handle_proxy(bvid)

            elif path == "/download":
                bvid = qs.get("bvid", [""])[0]
                if not bvid:
                    self._send_error_page(400, "缺少bvid参数")
                else:
                    self._handle_download(bvid)

            else:
                self._send_error_page(404, "页面未找到")

        except Exception as e:
            log.error("Handler error: %s", e, exc_info=True)
            try:
                self._send_error_page(500, "服务器内部错误")
            except Exception:
                pass

    def do_HEAD(self):
        """Support HEAD requests for Range pre-check."""
        parsed = urllib.parse.urlparse(self.path)
        path = parsed.path
        qs = urllib.parse.parse_qs(parsed.query)

        if path == "/proxy":
            bvid = qs.get("bvid", [""])[0]
            if bvid:
                detail = get_video_detail(bvid)
                if detail:
                    self.send_response(200)
                    self.send_header("Content-Type", "video/mp4")
                    self.send_header("Accept-Ranges", "bytes")
                    self.send_header("Connection", "close")
                    self.end_headers()
                    return
        self.send_response(404)
        self.send_header("Connection", "close")
        self.end_headers()

    def _handle_ts_stream(self, bvid, cid=None):
        """Handle MPEG-TS stream via FFmpeg with disk cache."""
        log.info("TS stream request: bvid=%s, cid=%s", bvid, cid)
        _cache_cleanup()
        cache_key = "%s_%s" % (bvid, cid or "0")

        with _ts_cache_lock:
            entry = _ts_cache.get(cache_key)
            if entry and entry.get("complete"):
                log.info("Serving complete cached TS: %s", cache_key)
                self._serve_ts_file(entry["path"], entry["created"])
                return

        play = get_play_url(bvid, cid=cid, qn=32)
        if not play:
            log.error("get_play_url returned None for bvid=%s, cid=%s", bvid, cid)
            self._send_error_page(500, "无法获取视频流地址")
            return

        video_url = play.get("video_url", "")
        audio_url = play.get("audio_url", "")
        durl = play.get("durl", "")

        if not video_url and not durl:
            self._send_error_page(500, "无可用的视频流地址")
            return

        cookie = read_cookie()
        ffheaders = "User-Agent: %s\r\nReferer: https://www.bilibili.com\r\n" % _HEADERS["User-Agent"]
        if cookie:
            ffheaders += "Cookie: %s\r\n" % cookie

        cmd = [FFMPEG_PATH]

        if durl:
            cmd += ["-headers", ffheaders, "-i", durl]
        else:
            cmd += ["-headers", ffheaders, "-i", video_url]
            if audio_url:
                cmd += ["-headers", ffheaders, "-i", audio_url]

        cmd += [
            "-c:v", FFMPEG_VIDEO_CODEC,
            "-profile:v", FFMPEG_VIDEO_PROFILE,
            "-level:v", FFMPEG_VIDEO_LEVEL,
            "-pix_fmt", "yuv420p",
            "-s", FFMPEG_RESOLUTION,
            "-r", FFMPEG_FPS,
            "-b:v", FFMPEG_VIDEO_BITRATE,
            "-maxrate", FFMPEG_VIDEO_BITRATE,
            "-bufsize", str(int(FFMPEG_VIDEO_BITRATE.rstrip("k")) * 2) + "k",
            "-g", str(int(FFMPEG_FPS) * 2),
            "-bf", "0",
            "-c:a", FFMPEG_AUDIO_CODEC,
            "-b:a", FFMPEG_AUDIO_BITRATE,
            "-ac", FFMPEG_AUDIO_CHANNEL,
            "-ar", FFMPEG_AUDIO_SAMPLERATE,
            "-profile:a", "aac_low",
            "-f", FFMPEG_FORMAT,
            "-fflags", "nobuffer",
            "-flags", "low_delay",
            "-max_interleave_delta", "0",
            "-threads", FFMPEG_THREADS,
        ]

        if durl:
            cmd += ["-map", "0:v", "-map", "0:a"]
        else:
            cmd += ["-map", "0:v"]
            if audio_url:
                cmd += ["-map", "1:a"]

        cmd += ["pipe:1"]

        log.info("Starting TS stream for bvid=%s, durl=%s, video=%s, audio=%s",
                 bvid, durl[:50] if durl else "None",
                 video_url[:50] if video_url else "None",
                 audio_url[:50] if audio_url else "None")

        os.makedirs(TS_CACHE_DIR, exist_ok=True)
        cache_path = os.path.join(TS_CACHE_DIR, "%s.ts" % cache_key)

        with _ts_cache_lock:
            if cache_key not in _ts_cache:
                _ts_cache[cache_key] = {
                    "path": cache_path,
                    "created": time.time(),
                    "complete": False,
                }

        try:
            proc = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                bufsize=0
            )
        except FileNotFoundError:
            self._send_error_page(500, "FFmpeg未安装或路径错误")
            return
        except Exception as e:
            self._send_error_page(500, "FFmpeg启动失败: %s" % str(e))
            return

        def _drain_stderr(p):
            try:
                while True:
                    line = p.stderr.readline()
                    if not line:
                        break
            except Exception:
                pass

        stderr_thread = threading.Thread(target=_drain_stderr, args=(proc,), daemon=True)
        stderr_thread.start()

        cache_fp = None
        try:
            cache_fp = open(cache_path, "ab", buffering=65536)

            self.send_response(200)
            self.send_header("Content-Type", "video/mp2t")
            self.send_header("Cache-Control", "no-cache, no-store")
            self.send_header("Connection", "close")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()

            while True:
                chunk = proc.stdout.read(4096)
                if not chunk:
                    break
                try:
                    cache_fp.write(chunk)
                except Exception:
                    pass
                try:
                    self.wfile.write(chunk)
                    self.wfile.flush()
                except (BrokenPipeError, ConnectionResetError, OSError):
                    log.info("Client disconnected during TS stream, FFmpeg continues to cache")
                    break

        except Exception as e:
            log.error("TS stream error: %s", e)
        finally:
            if cache_fp:
                try:
                    cache_fp.flush()
                    cache_fp.close()
                except Exception:
                    pass
            try:
                proc.terminate()
                proc.wait(timeout=5)
            except Exception:
                try:
                    proc.kill()
                except Exception:
                    pass
            stderr_thread.join(timeout=2)
            with _ts_cache_lock:
                if cache_key in _ts_cache:
                    _ts_cache[cache_key]["complete"] = True
            log.info("TS stream finished: %s, cache size: %.1f MB",
                     cache_key, os.path.getsize(cache_path) / 1048576)

    def _serve_ts_file(self, fpath, created):
        """Serve a cached TS file to client."""
        try:
            fsize = os.path.getsize(fpath)
        except OSError:
            self._send_error_page(500, "缓存文件不存在")
            return

        self.send_response(200)
        self.send_header("Content-Type", "video/mp2t")
        self.send_header("Content-Length", str(fsize))
        self.send_header("Cache-Control", "max-age=3600")
        self.send_header("Connection", "close")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()

        try:
            with open(fpath, "rb") as f:
                while True:
                    chunk = f.read(65536)
                    if not chunk:
                        break
                    try:
                        self.wfile.write(chunk)
                        self.wfile.flush()
                    except (BrokenPipeError, ConnectionResetError, OSError):
                        break
        except Exception as e:
            log.error("Error serving cached TS: %s", e)

    def _handle_mp3(self, bvid, cid=None):
        """Download audio-only as MP3 via FFmpeg."""
        log.info("MP3 download request: bvid=%s, cid=%s", bvid, cid)
        play = get_play_url(bvid, cid=cid, qn=32)
        if not play:
            self._send_error_page(500, "无法获取视频流地址")
            return

        audio_url = play.get("audio_url", "")
        durl = play.get("durl", "")
        video_url = play.get("video_url", "")

        if not audio_url and not durl and not video_url:
            self._send_error_page(500, "无可用的流地址")
            return

        cookie = read_cookie()
        ffheaders = "User-Agent: %s\r\nReferer: https://www.bilibili.com\r\n" % _HEADERS["User-Agent"]
        if cookie:
            ffheaders += "Cookie: %s\r\n" % cookie

        cmd = [FFMPEG_PATH]
        if audio_url:
            cmd += ["-headers", ffheaders, "-i", audio_url]
        elif durl:
            cmd += ["-headers", ffheaders, "-i", durl]
        else:
            cmd += ["-headers", ffheaders, "-i", video_url]

        cmd += [
            "-vn",
            "-c:a", "libmp3lame",
            "-b:a", "192k",
            "-ar", "44100",
            "-ac", "2",
            "-f", "mp3",
            "-threads", FFMPEG_THREADS,
            "pipe:1",
        ]

        log.info("Starting MP3 encode for bvid=%s", bvid)
        try:
            proc = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                bufsize=0
            )
        except FileNotFoundError:
            self._send_error_page(500, "FFmpeg未安装或路径错误")
            return
        except Exception as e:
            self._send_error_page(500, "FFmpeg启动失败: %s" % str(e))
            return

        def _drain_stderr(p):
            try:
                while True:
                    line = p.stderr.readline()
                    if not line:
                        break
            except Exception:
                pass

        stderr_thread = threading.Thread(target=_drain_stderr, args=(proc,), daemon=True)
        stderr_thread.start()

        try:
            self.send_response(200)
            self.send_header("Content-Type", "audio/mpeg")
            self.send_header("Cache-Control", "no-cache, no-store")
            self.send_header("Connection", "close")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Content-Disposition", "attachment; filename=\"%s.mp3\"" % bvid)
            self.end_headers()

            while True:
                chunk = proc.stdout.read(4096)
                if not chunk:
                    break
                try:
                    self.wfile.write(chunk)
                    self.wfile.flush()
                except (BrokenPipeError, ConnectionResetError, OSError):
                    log.info("Client disconnected during MP3 stream")
                    break

        except Exception as e:
            log.error("MP3 stream error: %s", e)
        finally:
            try:
                proc.terminate()
                proc.wait(timeout=5)
            except Exception:
                try:
                    proc.kill()
                except Exception:
                    pass
            stderr_thread.join(timeout=2)

    def _handle_cover(self, url):
        """Proxy Bilibili CDN cover images over HTTP."""
        # Decode and normalize URL
        url = urllib.parse.unquote(url)
        if url.startswith("//"):
            url = "https:" + url

        # Append resolution suffix for B站 CDN image resizing
        if COVER_QUALITY and "@" not in url:
            url = url + "@" + COVER_QUALITY

        hdrs = dict(_HEADERS)
        cookie = read_cookie()
        if cookie:
            hdrs["Cookie"] = cookie
        hdrs["Referer"] = "https://www.bilibili.com"

        log.info("Fetching cover: %s", url[:80])

        req = urllib.request.Request(url, headers=hdrs)
        try:
            resp = urllib.request.urlopen(req, timeout=15, context=_SSL_CTX)
        except Exception as e:
            log.error("Cover fetch failed: %s", e)
            self._send_error_page(500, "图片获取失败: %s" % str(e))
            return

        content_type = resp.headers.get("Content-Type", "image/jpeg")

        try:
            body = resp.read()
            self.send_response(200)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "max-age=3600")
            self.send_header("Connection", "close")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError, OSError):
            pass
        finally:
            resp.close()

    def _merge_mp4_ffmpeg(self, bvid, video_url, audio_url, cookie, filename_display):
        """Download video+audio via FFmpeg and stream merged MP4 to client."""
        ffheaders = "User-Agent: %s\r\nReferer: https://www.bilibili.com\r\n" % _HEADERS["User-Agent"]
        if cookie:
            ffheaders += "Cookie: %s\r\n" % cookie

        tmpfile = "/tmp/bili_merge_%s.mp4" % bvid
        cmd = [
            FFMPEG_PATH, "-y",
            "-headers", ffheaders, "-i", video_url,
            "-headers", ffheaders, "-i", audio_url,
            "-c", "copy",
            "-movflags", "+faststart",
            "-f", "mp4", tmpfile,
        ]

        log.info("MP4 merge ffmpeg: video=%s, audio=%s", video_url[:60], audio_url[:60])
        proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)

        # Capture stderr for error reporting
        stderr_lines = []
        def _drain_stderr(p):
            try:
                while True:
                    line = p.stderr.readline()
                    if not line:
                        break
                    stderr_lines.append(line.decode("utf-8", errors="replace"))
            except Exception:
                pass

        threading.Thread(target=_drain_stderr, args=(proc,), daemon=True).start()
        proc.wait()

        if proc.returncode != 0:
            err_tail = "".join(stderr_lines[-5:])
            log.error("MP4 merge ffmpeg failed (rc=%d): %s", proc.returncode, err_tail.strip())
            self._send_error_page(500, "FFmpeg 合并失败: %s" % err_tail[-200:])
            try:
                os.unlink(tmpfile)
            except Exception:
                pass
            return

        fsize = os.path.getsize(tmpfile) if os.path.exists(tmpfile) else 0
        log.info("MP4 merge done, file=%s, size=%d", tmpfile, fsize)

        cd = 'inline; filename="%s.mp4"; filename*=UTF-8\'\'%s.mp4' % (
            bvid, urllib.parse.quote(filename_display))
        self.send_response(200)
        self.send_header("Content-Type", "video/mp4")
        self.send_header("Content-Disposition", cd)
        self.send_header("Content-Length", str(fsize))
        self.send_header("Connection", "close")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()

        try:
            with open(tmpfile, "rb") as f:
                while True:
                    chunk = f.read(65536)
                    if not chunk:
                        break
                    self.wfile.write(chunk)
        except (BrokenPipeError, ConnectionResetError, OSError):
            log.warning("MP4 merge client disconnected")
        finally:
            try:
                os.unlink(tmpfile)
            except Exception:
                pass

    def _handle_proxy(self, bvid):
        """Handle MP4 proxy — merges video+audio via FFmpeg when DASH."""
        log.info("MP4 proxy request: bvid=%s", bvid)
        play = get_play_url(bvid, qn=32)
        if not play:
            log.error("get_play_url returned None for bvid=%s", bvid)
            self._send_error_page(500, "无法获取视频流地址")
            return

        durl = play.get("durl", "")
        video_url = play.get("video_url", "")
        audio_url = play.get("audio_url", "")

        if not durl and not video_url:
            log.error("No video URL found for bvid=%s, play=%s", bvid, play)
            self._send_error_page(500, "无可用的视频流地址")
            return

        detail = get_video_detail(bvid)
        safe_name = _safe_filename(detail.get("title", bvid)) if detail else bvid
        filename_display = safe_name + ".mp4"

        cookie = read_cookie()

        # DASH mode: video+audio separate → merge via FFmpeg
        if video_url and audio_url:
            log.info("DASH mode: merging video+audio for bvid=%s", bvid)
            self._merge_mp4_ffmpeg(bvid, video_url, audio_url, cookie, filename_display)
            return

        # durl mode: single stream, proxy directly with Range support
        src_url = durl or video_url
        log.info("DURL mode: direct proxy for bvid=%s", bvid)

        hdrs = dict(_HEADERS)
        if cookie:
            hdrs["Cookie"] = cookie
        range_header = self.headers.get("Range")
        if range_header:
            hdrs["Range"] = range_header

        req = urllib.request.Request(src_url, headers=hdrs)
        try:
            resp = urllib.request.urlopen(req, timeout=30, context=_SSL_CTX)
        except Exception as e:
            self._send_error_page(500, "代理请求失败: %s" % str(e))
            return

        content_type = resp.headers.get("Content-Type", "video/mp4")
        content_length = resp.headers.get("Content-Length")
        content_range = resp.headers.get("Content-Range")
        accept_ranges = resp.headers.get("Accept-Ranges", "bytes")

        cd = 'inline; filename="%s.mp4"; filename*=UTF-8\'\'%s.mp4' % (
            bvid, urllib.parse.quote(filename_display))

        if content_range:
            self.send_response(206)
            self.send_header("Content-Range", content_range)
        else:
            self.send_response(200)

        self.send_header("Content-Type", content_type)
        if content_length:
            self.send_header("Content-Length", content_length)
        self.send_header("Accept-Ranges", accept_ranges)
        self.send_header("Content-Disposition", cd)
        self.send_header("Cache-Control", "no-cache")
        self.send_header("Connection", "close")
        self.send_header("Access-Control-Allow-Origin", "*")
        self.end_headers()

        try:
            while True:
                chunk = resp.read(8192)
                if not chunk:
                    break
                self.wfile.write(chunk)
        except (BrokenPipeError, ConnectionResetError, OSError):
            pass
        finally:
            resp.close()

    def _handle_download(self, bvid):
        """Handle video download — merges video+audio via FFmpeg when DASH."""
        log.info("Download request: bvid=%s", bvid)
        play = get_play_url(bvid, qn=32)
        if not play:
            log.error("get_play_url returned None for bvid=%s", bvid)
            self._send_error_page(500, "无法获取视频流地址")
            return

        durl = play.get("durl", "")
        video_url = play.get("video_url", "")
        audio_url = play.get("audio_url", "")

        if not durl and not video_url:
            log.error("No video URL found for bvid=%s, play=%s", bvid, play)
            self._send_error_page(500, "无可用的视频流地址")
            return

        detail = get_video_detail(bvid)
        safe_name = _safe_filename(detail.get("title", bvid)) if detail else bvid
        filename_display = safe_name + ".mp4"

        cookie = read_cookie()

        # DASH mode: video+audio separate → merge via FFmpeg
        if video_url and audio_url:
            log.info("DASH mode download: merging video+audio for bvid=%s", bvid)
            self._merge_mp4_ffmpeg(bvid, video_url, audio_url, cookie, filename_display)
            return

        # durl mode: single stream, proxy directly
        src_url = durl or video_url
        log.info("DURL mode download: direct proxy for bvid=%s", bvid)

        hdrs = dict(_HEADERS)
        if cookie:
            hdrs["Cookie"] = cookie

        req = urllib.request.Request(src_url, headers=hdrs)
        try:
            resp = urllib.request.urlopen(req, timeout=30, context=_SSL_CTX)
        except Exception as e:
            self._send_error_page(500, "下载请求失败: %s" % str(e))
            return

        cd = 'attachment; filename="%s.mp4"; filename*=UTF-8\'\'%s.mp4' % (
            bvid, urllib.parse.quote(filename_display))

        content_length = resp.headers.get("Content-Length")

        self.send_response(200)
        self.send_header("Content-Type", "video/mp4")
        if content_length:
            self.send_header("Content-Length", content_length)
        self.send_header("Content-Disposition", cd)
        self.send_header("Connection", "close")
        self.end_headers()

        try:
            while True:
                chunk = resp.read(8192)
                if not chunk:
                    break
                self.wfile.write(chunk)
        except (BrokenPipeError, ConnectionResetError, OSError):
            pass
        finally:
            resp.close()


# ==============================================================================
#  THREADED HTTP SERVER
# ==============================================================================

class ThreadedHTTPServer(ThreadingMixIn, HTTPServer):
    daemon_threads = True
    allow_reuse_address = True
    address_family = socket.AF_INET6

    def __init__(self, server_address, handler_class):
        # Enable dual-stack (IPv4 + IPv6) on Linux
        if hasattr(socket, "IPV6_V6ONLY"):
            try:
                self.address_family = socket.AF_INET6
                self.socket = socket.socket(self.address_family, socket.SOCK_STREAM)
                self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                self.socket.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 0)
                HTTPServer.__init__(self, server_address, handler_class)
            except Exception:
                # Fallback to IPv4 only
                self.address_family = socket.AF_INET
                self.socket = socket.socket(self.address_family, socket.SOCK_STREAM)
                self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                HTTPServer.__init__(self, (server_address[0].replace("[::]", "0.0.0.0"), server_address[1]), handler_class)
        else:
            HTTPServer.__init__(self, server_address, handler_class)


# ==============================================================================
#  MAIN ENTRY POINT
# ==============================================================================

def main():
    # Ensure history file exists
    if not os.path.exists(HISTORY_PATH):
        save_history([])

    # Validate cookie
    cookie = read_cookie()
    if cookie:
        log.info("Cookie loaded from %s (%d bytes)", COOKIE_PATH, len(cookie))
    else:
        log.warning("No cookie found at %s - some features may be limited", COOKIE_PATH)

    # Check FFmpeg
    try:
        r = subprocess.run([FFMPEG_PATH, "-version"], capture_output=True, timeout=5)
        if r.returncode == 0:
            ver_line = r.stdout.decode("utf-8", errors="ignore").split("\n")[0]
            log.info("FFmpeg detected: %s", ver_line)
        else:
            log.warning("FFmpeg returned non-zero exit code")
    except FileNotFoundError:
        log.warning("FFmpeg not found at '%s' - TS streaming will not work", FFMPEG_PATH)
    except Exception as e:
        log.warning("FFmpeg check failed: %s", e)

    # Ensure configuration directory exists
    config_dir = os.path.dirname(COOKIE_PATH)
    if config_dir and not os.path.exists(config_dir):
        os.makedirs(config_dir, 0o755)

    # Start server
    server = ThreadedHTTPServer((LISTEN_HOST, LISTEN_PORT), BiliProxyHandler)
    log.info("BiliProxy starting on %s:%d", LISTEN_HOST, LISTEN_PORT)

    # Display access URLs
    import socket
    try:
        # Get IPv4 address
        s4 = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s4.connect(("8.8.8.8", 80))
        ipv4 = s4.getsockname()[0]
        s4.close()
        log.info("IPv4: http://%s:%d/", ipv4, LISTEN_PORT)
    except:
        log.info("IPv4: http://0.0.0.0:%d/ (dual-stack mode)", LISTEN_PORT)

    log.info("IPv6: http://[::]:%d/ (dual-stack mode)", LISTEN_PORT)

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        log.info("Shutting down...")
    finally:
        server.server_close()

if __name__ == "__main__":
    main()
