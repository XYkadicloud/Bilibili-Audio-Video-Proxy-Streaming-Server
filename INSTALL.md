# BiliProxy Installer - 快速开始

## 安装步骤

### 1. 上传安装包到服务器

```bash
# 将整个 bili_proxy_deploy 目录上传到服务器的 /opt 目录
scp -r bili_proxy_deploy/ root@your_server:/opt/
```

### 2. 运行安装脚本

```bash
# SSH 登录服务器
ssh root@your_server

# 进入安装目录
cd /opt/bili_proxy_deploy

# 运行安装脚本
./install.sh
```

### 3. 安装流程

安装脚本会显示半图形化界面，按以下顺序操作：

1. **选择 "1" - 安装/更新 BiliProxy**
   - 自动安装 Python 3 和 FFmpeg
   - 自动创建服务和配置文件

2. **配置 Bilibili Cookie**
   - 安装完成后会提示输入 Cookie
   - 也可以在主菜单选择 "2" 单独配置

3. **配置 FFmpeg 参数**（可选）
   - 选择 "3" 配置编码参数
   - 默认值已针对低内存服务器优化

4. **配置网站参数**（可选）
   - 选择 "4" 配置监听端口和地址
   - 默认监听所有 IPv4/IPv6 地址

5. **启动服务**
   - 选择 "5" 启动服务
   - 选择 "8" 查看访问地址

## 访问地址

安装完成后，可通过以下方式访问：

- **IPv4**: `http://你的服务器IP:8000/`
- **IPv6**: `http://[你的IPv6地址]:8000/`

## 管理命令

### 使用安装脚本管理

```bash
./install.sh
# 然后选择相应菜单项
```

### 使用命令行管理

```bash
# 启动服务
rc-service bili_proxy start

# 停止服务
rc-service bili_proxy stop

# 重启服务
rc-service bili_proxy restart

# 查看状态
rc-service bili_proxy status

# 查看日志
tail -f /var/log/bili_proxy.log
```

### 使用脚本管理

```bash
cd /opt/bili_proxy

# 启动
./start.sh

# 停止
./stop.sh

# 查看状态
./status.sh
```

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
5. 复制所有 Cookie 内容（或关键字段：`SESSDATA`, `bili_jct`, `DedeUserID`）

## 常见问题

### Q: 安装脚本无法运行？

```bash
# 确保有执行权限
chmod +x install.sh

# 确保使用 root 用户
sudo ./install.sh
```

### Q: FFmpeg 安装失败？

```bash
# 手动安装
apk update
apk add ffmpeg
```

### Q: 如何更新到新版本？

```bash
# 上传新的 bili_proxy_server.py 到 /opt/bili_proxy_deploy/
# 然后运行安装脚本，选择 "1" 安装/更新
```

### Q: 如何查看服务器是否支持 IPv6？

```bash
# 查看 IPv6 地址
ip -6 addr show

# 测试 IPv6 连接
curl -6 http://[::1]:8000/
```

## 卸载

```bash
# 停止服务
rc-service bili_proxy stop

# 删除服务
rc-update del bili_proxy
rm /etc/init.d/bili_proxy

# 删除文件
rm -rf /opt/bili_proxy
rm -rf /etc/bili_proxy
rm /var/log/bili_proxy.log
rm /etc/logrotate.d/bili_proxy
```

## 技术支持

- 项目地址: [GitHub Repository]
- 问题反馈: [Issues]

---

**注意**: 此安装脚本仅支持 Alpine Linux 3.19+ 系统。
