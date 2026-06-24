#!/bin/sh
# BiliProxy 启动脚本 (wrapper)
# 优先使用 bili-manager，回退到直接启动

if command -v bili-manager &>/dev/null; then
    exec bili-manager start
fi

PIDFILE="/var/run/bili_proxy.pid"
LOGFILE="/var/log/bili_proxy.log"
SCRIPT="/opt/bili_proxy/bili_proxy_server.py"

if [ -f "$PIDFILE" ] && kill -0 $(cat "$PIDFILE") 2>/dev/null; then
    echo "bili_proxy already running (PID $(cat $PIDFILE))"
    exit 0
fi

echo "Starting bili_proxy_server..."
mkdir -p "$(dirname "$LOGFILE")" "$(dirname "$PIDFILE")"
nohup python3 "$SCRIPT" >> "$LOGFILE" 2>&1 &
echo $! > "$PIDFILE"
echo "Started with PID $!"
