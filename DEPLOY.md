# Bilibili Proxy Server - Deployment Guide / 部署指南

## Overview / 概述

Single-file Python server for Bilibili audio/video proxy & streaming. Compatible with Android 2.1/2.3.6 browsers.

单文件 Python 服务器，用于哔哩哔哩音频/视频代理和串流。兼容 Android 2.1/2.3.6 浏览器。

## Features / 功能

- WBI signature support (Bilibili anti-crawl)
- H.264 Baseline 640x360 800k video + 192k AAC audio streaming
- MPEG-TS real-time streaming (no temp files, pipeline-based)
- HTTP Range request support (206 Partial Content)
- Recommend feed, search, favorites, watch history tabs
- Cookie-based authentication
- IPv6+IPv4 dual-stack

## Requirements / 系统要求

- Alpine Linux 3.x (or any Linux with Python 3.7+)
- Python 3.7+
- FFmpeg
- 512MB+ RAM recommended
- 20Mbps+ bandwidth recommended

## Package Contents / 文件包内容

```
bili_proxy_deploy/
├── bili_proxy_server.py      # Main server script / 主服务脚本
├── start_bili_proxy.sh       # Start script / 启动脚本
├── stop_bili_proxy.sh        # Stop script / 停止脚本
├── bili_proxy.initd          # Alpine OpenRC service / Alpine OpenRC 服务
├── logrotate.bili_proxy      # Log rotation config / 日志轮转配置
└── DEPLOY.md                 # This file / 本文件
```

---

## Deployment Steps (Alpine Linux) / 部署步骤 (Alpine Linux)

### Step 1: Connect to Server / 连接服务器

```bash
ssh root@YOUR_SERVER_IP
# or for IPv6:
# ssh root@YOUR_IPV6_ADDRESS
```

### Step 2: Install Dependencies / 安装依赖

```bash
apk update
apk add python3 ffmpeg
```

### Step 3: Upload Files / 上传文件

From your local machine, upload the entire `bili_proxy_deploy` folder:

```bash
scp -r bili_proxy_deploy/ root@YOUR_SERVER_IP:/root/
```

Or upload files one by one:

```bash
scp bili_proxy_server.py root@YOUR_SERVER_IP:/root/
scp start_bili_proxy.sh root@YOUR_SERVER_IP:/root/
scp stop_bili_proxy.sh root@YOUR_SERVER_IP:/root/
```

### Step 4: Set File Permissions / 设置文件权限

On the server:

```bash
chmod 755 /root/bili_proxy_server.py
chmod 755 /root/start_bili_proxy.sh
chmod 755 /root/stop_bili_proxy.sh
```

### Step 5: Configure Cookie / 配置Cookie

Create the cookie file:

```bash
cat > /etc/bili_cookie << 'EOF'
buvid3=0c276865-e678-4ed3-a3e1-dbe386b657dfinfoc; b_nut=1749270457; _uuid=586105713-F10DA-9710-11464-F97106DA762E58487infoc; buvid4=E7FA6D6D-2193-2D52-FA69-C2597E74D78266858-025060717-3AoEjc7%2F3nqF9L0fdsgY0A%3D%3D; rpdid=|(k|k)J|ukYY0J'uY~kmYYkm|; enable_web_dark_mode=true; header_theme_version=RC19; home_feed_column=5; browser_resolution=1280-672; DedeUserID=577919254; DedeUserID__ckMd5=4a12260729045970; sid=6pqm3fn4; bp_t_offset_577919254=1088420330159579136; bili_ticket=eyJhbGciOiJIUzI1NiIsImtpZCI6InMwMyIsInR5cCI6IkpXVCJ9.eyJleHAiOjE3ODExMzQ5MjQsImlhdCI6MTc4MDg3NTY2NCwicGx0IjotMX0.4GE-bSoK6-dj27M1rwjSf0_p9bJXY3plWc2uBvRlyZE; bili_ticket_expires=1781134864; SESSDATA=3174f246%2C1781431110%2C96419%2A52; bili_jct=a1391e6feb0756b9981f0e25091c3751; bp_vt_577919254=1087963693569923270
EOF
chmod 600 /etc/bili_cookie
```

**Important / 重要**: The cookie contains a single quote (`'`) in the `rpdid` field. Using `'EOF'` (quoted heredoc) prevents shell expansion issues.

### Step 6: Install OpenRC Service (Optional) / 安装OpenRC服务 (可选)

If your Alpine uses OpenRC:

```bash
cp bili_proxy.initd /etc/init.d/bili_proxy
chmod 755 /etc/init.d/bili_proxy
rc-update add bili_proxy default
```

### Step 7: Configure Log Rotation (Optional) / 配置日志轮转 (可选)

```bash
cp logrotate.bili_proxy /etc/logrotate.d/bili_proxy
```

### Step 8: Start Service / 启动服务

**Method 1: Using OpenRC / 使用OpenRC:**

```bash
/etc/init.d/bili_proxy start
```

**Method 2: Using start script / 使用启动脚本:**

```bash
/root/start_bili_proxy.sh
```

**Method 3: Manual start / 手动启动:**

```bash
nohup python3 /root/bili_proxy_server.py > /var/log/bili_proxy.log 2>&1 &
echo $! > /var/run/bili_proxy.pid
```

### Step 9: Verify / 验证

```bash
# Check process / 检查进程
ps aux | grep bili_proxy

# Check port / 检查端口
ss -tlnp | grep 8000

# Test HTTP / 测试HTTP
curl -s http://localhost:8000/ | head -5
```

### Step 10: Stop Service / 停止服务

**Using OpenRC:**

```bash
/etc/init.d/bili_proxy stop
```

**Using stop script:**

```bash
/root/stop_bili_proxy.sh
```

---

## Windows Deployment / Windows 部署

### Requirements / 系统要求

- Python 3.7+ (download from python.org)
- FFmpeg (download from ffmpeg.org, add to PATH)

### Steps / 步骤

1. **Install Python / 安装Python:**
   - Download from https://www.python.org/downloads/
   - Check "Add Python to PATH" during installation

2. **Install FFmpeg / 安装FFmpeg:**
   - Download from https://ffmpeg.org/download.html
   - Extract and add `bin` folder to system PATH
   - Or place `ffmpeg.exe` in the same directory as the script

3. **Configure Cookie / 配置Cookie:**
   Create `C:\bili_cookie` with your Bilibili cookie content

4. **Update Script Config / 更新脚本配置:**
   Edit `bili_proxy_server.py`, change the cookie path:
   ```python
   COOKIE_FILE = r"C:\bili_cookie"
   ```

5. **Run / 运行:**
   ```bash
   python bili_proxy_server.py
   ```

6. **Access / 访问:**
   Open browser to http://localhost:8000/

---

## Configuration / 配置说明

Edit the top of `bili_proxy_server.py` to customize:

编辑 `bili_proxy_server.py` 顶部配置：

```python
LISTEN_HOST = "[::]"      # Listen on IPv6+IPv4 / 监听IPv6+IPv4
LISTEN_PORT = 8000        # Server port / 服务端口
COOKIE_FILE = "/etc/bili_cookie"  # Cookie file path / Cookie文件路径
HISTORY_FILE = "/etc/bili_history.json"  # History file / 历史记录文件
FFMPEG_CMD = "ffmpeg"     # FFmpeg path / FFmpeg路径
FFMPEG_VIDEO_BITRATE = "800k"  # Video bitrate / 视频码率
FFMPEG_AUDIO_BITRATE = "192k"  # Audio bitrate / 音频码率
FFMPEG_WIDTH = 640        # Video width / 视频宽度
FFMPEG_HEIGHT = 360       # Video height / 视频高度
```

## Access URLs / 访问地址

- Home (Feed/Search/Favorites/History): `http://YOUR_IP:8000/`
- Video Detail: `http://YOUR_IP:8000/detail?bvid=xxx`
- Play (MPEG-TS stream): `http://YOUR_IP:8000/v/xxx.ts`
- Play (MP4): `http://YOUR_IP:8000/play?bvid=xxx`
- Download: `http://YOUR_IP:8000/download?bvid=xxx`
- Random Video: `http://YOUR_IP:8000/random`
- Proxy (direct MP4): `http://YOUR_IP:8000/proxy?url=xxx`

## Troubleshooting / 故障排除

### Service won't start / 服务无法启动

```bash
# Check Python version / 检查Python版本
python3 --version

# Check FFmpeg / 检查FFmpeg
ffmpeg -version

# Check cookie file / 检查Cookie文件
ls -la /etc/bili_cookie

# Check log / 检查日志
tail -20 /var/log/bili_proxy.log
```

### Port already in use / 端口被占用

```bash
# Find process using port 8000 / 查找占用8000端口的进程
ss -tlnp | grep 8000
# or
netstat -tlnp | grep 8000

# Kill process / 杀死进程
kill PID_NUMBER
```

### Cookie expired / Cookie过期

Update `/etc/bili_cookie` with fresh cookie from browser DevTools (Network tab -> copy Cookie header).

从浏览器开发者工具获取新的Cookie，更新 `/etc/bili_cookie`。

### Memory issues / 内存问题

The script uses ~30-50MB RAM. If OOM kills occur:

脚本使用约30-50MB内存。如果出现OOM：

```bash
# Check memory / 检查内存
free -h

# Reduce FFmpeg threads / 减少FFmpeg线数
# In bili_proxy_server.py, ensure FFMPEG_THREADS = 1
```

## Update Cookie / 更新Cookie

When cookie expires, get a fresh one from browser:

Cookie过期时，从浏览器获取新的：

1. Open Bilibili in browser / 在浏览器打开哔哩哔哩
2. Press F12 -> Network tab / 按F12 -> 网络标签
3. Refresh page / 刷新页面
4. Click any request -> Headers -> Cookie / 点击任意请求 -> 头信息 -> Cookie
5. Copy the full cookie string / 复制完整Cookie字符串
6. Update `/etc/bili_cookie` on server / 更新服务器上的 `/etc/bili_cookie`
7. Restart service / 重启服务: `/etc/init.d/bili_proxy restart`

## License / 许可

This is a personal project for educational purposes only. Use at your own risk.

这是个人项目，仅供学习使用。使用风险自负。
