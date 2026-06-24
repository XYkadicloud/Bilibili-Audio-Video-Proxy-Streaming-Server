# Bilibili Audio/Video Proxy & Streaming Server

超轻量级、单文件、零 Docker 依赖的 Bilibili 音视频代理服务器。支持 Android 2.1+ 浏览器和 Alpine Linux，提供 HLS 实时转码、MP4 代理、音频转码等功能。

## 功能特性

- **HLS 实时转码** — FFmpeg 将 Bilibili 视频转码为 MPEG-TS 流，支持低带宽设备
- **MP4 代理** — 直接代理 MP4 视频，支持 Range 请求
- **MP3 转码** — 将视频转码为 MP3 音频下载
- **WBI 签名** — 支持 Bilibili 新版 WBI 签名机制
- **Android 2.1 兼容** — 服务器端渲染，无 AJAX 依赖
- **历史记录** — 自动记录浏览历史，支持一键随机播放(注意是网页的历史纪录并不是B站上的历史纪录）
- **收藏夹** — 支持浏览 Bilibili 收藏夹内容
- **超轻量级** — 单 Python 文件，零外部依赖（仅需 FFmpeg）

## 快速开始

### 安装

```bash
# 下载项目
git clone https://github.com/XYkadicloud/Bilibili-Audio-Video-Proxy-Streaming-Server.git
cd Bilibili-Audio-Video-Proxy-Streaming-Server

# 运行安装脚本（支持 Arch Linux、Ubuntu、Debian、Alpine、CentOS、Fedora、openSUSE 及容器环境）
sudo bash install.sh

# 容器环境添加 --container 标志
sudo bash install.sh --container

# 纯命令行安装（无 TUI 界面）
sudo bash install.sh --no-dialog
```

### 配置 Bilibili Cookie

```bash
# 使用管理脚本配置
sudo bili-manager config-cookie

# 或直接编辑文件
sudo nano /etc/bili_proxy/bili_cookie
```

### 管理服务

```bash
# TUI 管理面板（交互式菜单）
sudo bili-manager

# 命令行管理
sudo bili-manager start        # 启动服务
sudo bili-manager stop         # 停止服务
sudo bili-manager restart      # 重启服务
sudo bili-manager status       # 查看状态和访问地址
sudo bili-manager logs         # 查看日志
sudo bili-manager enable       # 设置开机自启
sudo bili-manager disable      # 取消开机自启
sudo bili-manager config-cookie    # 配置 Cookie
sudo bili-manager config-ffmpeg    # 配置 FFmpeg
sudo bili-manager config-website   # 配置网站参数
```

## 配置说明

### 网站配置

编辑 `/etc/bili_proxy/website.conf`：

```bash
# 监听地址和端口
LISTEN_HOST=::
LISTEN_PORT=8000

# 封面质量（可选：360w_240h, 120x120, 等）
COVER_QUALITY=360w_240h

# FFmpeg 线程数
FFMPEG_THREADS=1
```

### FFmpeg 转码配置

编辑 `/etc/bili_proxy/ffmpeg.conf`：

```bash
# 视频编码设置
FFMPEG_VIDEO_CODEC=libx264
FFMPEG_VIDEO_PROFILE=baseline
FFMPEG_VIDEO_LEVEL=3.0
FFMPEG_RESOLUTION=640x360
FFMPEG_FPS=24
FFMPEG_VIDEO_BITRATE=800k

# 音频编码设置
FFMPEG_AUDIO_CODEC=aac
FFMPEG_AUDIO_BITRATE=192k
FFMPEG_AUDIO_CHANNEL=2
FFMPEG_AUDIO_SAMPLERATE=44100
```

### 修改分辨率

要调整视频分辨率，修改 `ffmpeg.conf` 中的 `FFMPEG_RESOLUTION` 参数：

```bash
# 480p（默认）
FFMPEG_RESOLUTION=640x360

# 720p
FFMPEG_RESOLUTION=1280x720

# 1080p（需要更高带宽）
FFMPEG_RESOLUTION=1920x1080
```

修改后重启服务生效：

```bash
sudo bili-manager restart
```

### 修改码率

```bash
# 视频码率（影响画质和带宽）
FFMPEG_VIDEO_BITRATE=1500k  # 提高画质

# 音频码率（影响音质）
FFMPEG_AUDIO_BITRATE=320k   # 提高音质
```

## 多发行版安装说明

### 支持的发行版

| 发行版 | 包管理器 | 服务管理 |
|--------|----------|----------|
| Arch Linux | pacman | systemd |
| Ubuntu/Debian | apt | systemd |
| Alpine Linux | apk | OpenRC |
| CentOS/RHEL | yum | systemd |
| Fedora | dnf | systemd |
| openSUSE | zypper | systemd |

### 手动安装（通用）

如果自动安装脚本不支持你的发行版，可以手动安装：

```bash
# 1. 安装依赖
# Python 3
# FFmpeg

# 2. 创建配置目录
sudo mkdir -p /etc/bili_proxy

# 3. 创建 Cookie 文件
sudo tee /etc/bili_proxy/bili_cookie << 'EOF'
SESSDATA=your_sessdata; bili_jct=your_bili_jct; DedeUserID=your_dedeuserid
EOF

# 4. 创建配置文件
sudo tee /etc/bili_proxy/website.conf << 'EOF'
LISTEN_HOST=::
LISTEN_PORT=8000
EOF

sudo tee /etc/bili_proxy/ffmpeg.conf << 'EOF'
FFMPEG_RESOLUTION=640x360
FFMPEG_FPS=24
FFMPEG_VIDEO_BITRATE=800k
FFMPEG_AUDIO_BITRATE=192k
EOF

# 5. 复制服务器文件
sudo cp bili_proxy_server.py /opt/bili_proxy/bili_proxy_server.py

# 6. 创建 systemd 服务（参见 deploy/ 目录）
# 或使用 OpenRC（Alpine）
```

## 使用说明

### 基本使用

1. 访问首页，输入 Bilibili 视频 BV 号或链接
2. 点击"播放"进入播放页面
3. 选择视频或音频格式：
   - **HLS** — 实时转码流，适合低带宽设备
   - **MP4** — 原始画质，直接代理
   - **MP3** — 音频格式，适合下载

### 随机播放

点击"随机播放"按钮，从历史记录中随机选择一个视频播放。

### 收藏夹

点击"收藏夹"按钮，浏览 Bilibili 收藏夹内容。

### 历史记录

所有浏览的视频会自动记录在历史中，支持一键清除。

## 目录结构

```
bili_proxy/
├── bili_proxy_server.py    # 主服务器文件
├── README.md              # 本文件
├── INSTALL.md             # 详细安装指南
├── DEPLOY.md              # 部署指南
├── install.sh             # 安装脚本（支持多发行版+容器）
├── start_bili_proxy.sh    # 启动脚本 (wrapper)
├── stop_bili_proxy.sh     # 停止脚本 (wrapper)
├── deploy_vps.sh          # VPS 部署脚本
├── bili_proxy.initd        # OpenRC 服务文件（Alpine）
└── logrotate.bili_proxy    # 日志轮转配置

安装后:
├── /opt/bili_proxy/              # 安装目录
├── /etc/bili_proxy/              # 配置目录
│   ├── bili_cookie               # Bilibili Cookie
│   ├── website.conf              # 网站配置
│   ├── ffmpeg.conf               # FFmpeg 配置
│   └── bili_history.json         # 浏览历史
└── /usr/local/bin/bili-manager   # 管理脚本
```

## 常见问题

### Q: 为什么需要 Bilibili Cookie？

A: Bilibili API 需要登录凭证才能访问视频信息。没有 Cookie 将无法获取视频播放地址。

### Q: 如何获取 Bilibili Cookie？

A: 参见上方"配置 Bilibili Cookie"章节。

### Q: 如何修改监听端口？

A: 编辑 `/etc/bili_proxy/website.conf`，修改 `LISTEN_PORT` 参数，然后重启服务。

### Q: 如何查看日志？

A: 使用 `sudo bili-manager logs` 或 `tail -f /var/log/bili_proxy.log`。

### Q: 支持哪些视频格式？

A: 支持 HLS（MPEG-TS 流）、MP4（原始画质）和 MP3（音频）。

### Q: 如何调整画质？

A: 修改 `/etc/bili_proxy/ffmpeg.conf` 中的分辨率和码率参数，然后重启服务。

## 技术架构

- **零外部依赖** — 仅需 Python 3 标准库 + FFmpeg
- **服务器端渲染** — 所有页面在服务器生成，兼容老旧浏览器
- **实时转码** — FFmpeg 边转码边输出，延迟极低
- **WBI 签名** — 支持 Bilibili 新版签名机制

## 许可证

MIT License

## 使用

- Bilibili API
- FFmpeg
- Python 标准库
