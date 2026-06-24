# BiliProxy Installer - 快速开始

## 安装步骤

### 1. 获取项目

```bash
git clone https://github.com/XYkadicloud/Bilibili-Audio-Video-Proxy-Streaming-Server.git
cd Bilibili-Audio-Video-Proxy-Streaming-Server
```

### 2. 运行安装脚本

```bash
# 默认安装（自动检测环境）
sudo bash install.sh

# 容器环境
sudo bash install.sh --container

# 非交互模式（自动使用默认配置）
sudo bash install.sh --non-interactive

# 纯命令行（不使用 TUI 界面）
sudo bash install.sh --no-dialog
```

### 3. 配置 Cookie

```bash
sudo bili-manager config-cookie
```

### 4. 启动服务

```bash
sudo bili-manager start
sudo bili-manager status
```

## 管理命令

安装完成后使用 `bili-manager` 进行所有管理操作：

| 命令 | 说明 |
|------|------|
| `sudo bili-manager` | 打开 TUI 交互式管理面板 |
| `sudo bili-manager start` | 启动服务 |
| `sudo bili-manager stop` | 停止服务 |
| `sudo bili-manager restart` | 重启服务 |
| `sudo bili-manager status` | 查看服务和访问地址 |
| `sudo bili-manager logs [行数]` | 查看日志 |
| `sudo bili-manager enable` | 设置开机自启 |
| `sudo bili-manager disable` | 取消开机自启 |
| `sudo bili-manager config-cookie` | 配置 Bilibili Cookie |
| `sudo bili-manager config-ffmpeg` | 配置 FFmpeg 参数 |
| `sudo bili-manager config-website` | 配置网站参数 |

## 容器部署

```bash
# Docker 部署时使用 --container 标志
sudo bash install.sh --container

# 在 Dockerfile 中:
RUN bash install.sh --container --non-interactive

# 容器启动后:
CMD ["python3", "/opt/bili_proxy/bili_proxy_server.py"]
```

容器模式会自动跳过 systemd/OpenRC 服务创建，使用直接进程管理。

## 支持的发行版

| 发行版 | 包管理器 | 服务管理 |
|--------|----------|----------|
| Arch Linux | pacman | systemd |
| Ubuntu/Debian | apt | systemd |
| Alpine Linux | apk | OpenRC |
| CentOS/RHEL | yum | systemd |
| Fedora | dnf | systemd |
| openSUSE | zypper | systemd |
| Docker/Podman/LXC | - | 直接管理 |

## 配置文件位置

| 文件 | 用途 |
|------|------|
| `/etc/bili_proxy/bili_cookie` | Bilibili Cookie |
| `/etc/bili_proxy/website.conf` | 网站配置 |
| `/etc/bili_proxy/ffmpeg.conf` | FFmpeg 配置 |
| `/etc/bili_proxy/bili_history.json` | 观看历史 |
| `/var/log/bili_proxy.log` | 运行日志 |

## 获取 Bilibili Cookie

1. 使用 Chrome/Edge 浏览器登录 [bilibili.com](https://www.bilibili.com)
2. 按 `F12` 打开开发者工具
3. 切换到 `Application` (应用程序) 标签
4. 左侧选择 `Cookies` -> `https://www.bilibili.com`
5. 复制所有 Cookie 内容

## 卸载

```bash
# 停止服务
sudo bili-manager stop
sudo bili-manager disable

# 删除文件
rm -f /usr/local/bin/bili-manager
rm -rf /opt/bili_proxy
rm -rf /etc/bili_proxy
rm -f /var/log/bili_proxy.log
rm -f /etc/systemd/system/bili_proxy.service
rm -f /etc/init.d/bili_proxy
rm -f /etc/logrotate.d/bili_proxy
```

## 技术支持

- 项目地址: https://github.com/XYkadicloud/Bilibili-Audio-Video-Proxy-Streaming-Server

---

**注意**: 本安装脚本支持 Arch、Ubuntu、Debian、Alpine、CentOS、RHEL、Fedora、openSUSE 及 Docker/Podman/LXC 容器环境。
