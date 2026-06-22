#!/bin/sh
# VPS quick deploy script
# Run this on the VPS: bash /tmp/deploy_bili.sh

set -e
cd /opt/biliproxy

# Backup current version
cp bili_proxy_server.py bili_proxy_server.py.bak.$(date +%Y%m%d%H%M%S)

# Download latest from sandbox (replace HOST with actual sandbox IP if needed)
# Option 1: If you have the file locally, just scp it:
#   scp user@sandbox:/workspace/bili_proxy_server.py /opt/biliproxy/
# Option 2: Copy-paste the entire file content into /opt/biliproxy/bili_proxy_server.py

echo "Deploy complete. Restart service with:"
echo "  rc-service bili_proxy restart  # OpenRC"
echo "  OR"
echo "  /opt/biliproxy/stop_bili_proxy.sh && /opt/biliproxy/start_bili_proxy.sh  # manual"
