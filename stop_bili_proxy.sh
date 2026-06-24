#!/bin/sh
# BiliProxy 停止脚本 (wrapper)
# 优先使用 bili-manager，回退到直接停止

if command -v bili-manager &>/dev/null; then
    exec bili-manager stop
fi

PIDFILE="/var/run/bili_proxy.pid"

if [ -f "$PIDFILE" ]; then
    PID=$(cat "$PIDFILE")
    if kill -0 "$PID" 2>/dev/null; then
        kill "$PID"
        echo "Stopped bili_proxy (PID $PID)"
    else
        echo "Process $PID not running"
    fi
    rm -f "$PIDFILE"
else
    echo "PID file not found, trying to find process..."
    pkill -f bili_proxy_server.py && echo "Killed" || echo "Not found"
fi
