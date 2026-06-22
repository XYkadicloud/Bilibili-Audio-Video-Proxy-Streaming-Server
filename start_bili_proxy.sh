#!/bin/sh
LOGFILE="/var/log/bili_proxy.log"
PIDFILE="/var/run/bili_proxy.pid"
SCRIPT="/root/bili_proxy_server.py"

if [ -f "$PIDFILE" ] && kill -0 $(cat "$PIDFILE") 2>/dev/null; then
    echo "bili_proxy already running (PID $(cat $PIDFILE))"
    exit 0
fi

echo "Starting bili_proxy_server..."
nohup python3 "$SCRIPT" >> "$LOGFILE" 2>&1 &
echo $! > "$PIDFILE"
echo "Started with PID $!"
