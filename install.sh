#!/bin/bash
# BiliProxy Installer - Multi-distro support
# Supports: Arch Linux, Ubuntu, Debian, Alpine, CentOS, RHEL, Fedora, openSUSE
# Semi-graphical terminal installer with IPv4/IPv6 dual-stack support

set -e

# ==================== Constants ====================
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
INSTALL_DIR="/opt/bili_proxy"
CONFIG_DIR="/etc/bili_proxy"
LOG_FILE="/var/log/bili_proxy.log"
COOKIE_FILE="$CONFIG_DIR/bili_cookie"
HISTORY_FILE="$CONFIG_DIR/bili_history.json"
SERVICE_NAME="bili_proxy"
PYTHON_MIN_VERSION="3.8"
BACKTITLE="BiliProxy Installer v2.0 - Multi-Distro"

# Colors
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
CYAN='\033[0;36m'
NC='\033[0m' # No Color

# ==================== Distribution Detection ====================

detect_distro() {
    if [ -f /etc/os-release ]; then
        . /etc/os-release
        DISTRO_ID="$ID"
        DISTRO_NAME="$NAME"
        DISTRO_VERSION="$VERSION_ID"
    elif [ -f /etc/arch-release ]; then
        DISTRO_ID="arch"
        DISTRO_NAME="Arch Linux"
        DISTRO_VERSION="rolling"
    elif [ -f /etc/alpine-release ]; then
        DISTRO_ID="alpine"
        DISTRO_NAME="Alpine Linux"
        DISTRO_VERSION=$(cat /etc/alpine-release | cut -d. -f1-2)
    elif [ -f /etc/debian_version ]; then
        DISTRO_ID="debian"
        DISTRO_NAME="Debian"
        DISTRO_VERSION=$(cat /etc/debian_version)
    elif [ -f /etc/redhat-release ]; then
        DISTRO_ID="rhel"
        DISTRO_NAME="Red Hat Enterprise Linux"
        DISTRO_VERSION=$(grep -oP '[0-9]+\.[0-9]+' /etc/redhat-release | head -1)
    else
        DISTRO_ID="unknown"
        DISTRO_NAME="Unknown"
        DISTRO_VERSION="unknown"
    fi

    log_info "检测到发行版: $DISTRO_NAME $DISTRO_VERSION ($DISTRO_ID)"
}

# ==================== Helper Functions ====================

log_info() {
    echo -e "${GREEN}[INFO]${NC} $1"
}

log_warn() {
    echo -e "${YELLOW}[WARN]${NC} $1"
}

log_error() {
    echo -e "${RED}[ERROR]${NC} $1"
}

# Check if running as root
check_root() {
    if [ "$(id -u)" -ne 0 ]; then
        log_error "请使用 root 用户运行此脚本"
        exit 1
    fi
}

# Check if dialog is available, install if not
ensure_dialog() {
    if ! command -v dialog &> /dev/null; then
        log_info "安装 dialog (终端界面工具)..."
        case "$DISTRO_ID" in
            arch)
                pacman -S --noconfirm dialog
                ;;
            ubuntu|debian)
                apt-get update -qq && apt-get install -y -qq dialog
                ;;
            alpine)
                apk add --no-cache dialog
                ;;
            rhel|centos|fedora)
                if command -v dnf &> /dev/null; then
                    dnf install -y dialog
                else
                    yum install -y dialog
                fi
                ;;
            opensuse*|sles)
                zypper install -y dialog
                ;;
            *)
                log_error "不支持的发行版: $DISTRO_ID"
                exit 1
                ;;
        esac
    fi
}

# ==================== Dependency Installation ====================

install_dependencies() {
    log_info "安装依赖..."

    case "$DISTRO_ID" in
        arch)
            log_info "使用 pacman 安装依赖..."
            pacman -Syu --noconfirm
            pacman -S --noconfirm python python-pip ffmpeg
            ;;
        ubuntu|debian)
            log_info "使用 apt 安装依赖..."
            apt-get update -qq
            apt-get install -y -qq python3 python3-pip ffmpeg
            ;;
        alpine)
            log_info "使用 apk 安装依赖..."
            apk update
            apk add --no-cache python3 py3-pip ffmpeg
            ;;
        rhel|centos|fedora)
            log_info "使用 yum/dnf 安装依赖..."
            if command -v dnf &> /dev/null; then
                dnf install -y python3 python3-pip ffmpeg
            else
                yum install -y python3 python3-pip ffmpeg
            fi
            ;;
        opensuse*|sles)
            log_info "使用 zypper 安装依赖..."
            zypper refresh
            zypper install -y python3 python3-pip ffmpeg
            ;;
        *)
            log_error "不支持的发行版: $DISTRO_ID"
            exit 1
            ;;
    esac

    log_info "依赖安装完成"
}

# Verify installations
verify_installations() {
    local errors=""

    # Check Python
    if ! command -v python3 &> /dev/null; then
        errors="${errors}Python3 未安装\n"
    else
        local py_version=$(python3 --version 2>&1 | cut -d' ' -f2)
        log_info "Python 版本: $py_version"
    fi

    # Check FFmpeg
    if ! command -v ffmpeg &> /dev/null; then
        errors="${errors}FFmpeg 未安装\n"
    else
        local ffmpeg_version=$(ffmpeg -version 2>&1 | head -n1 | cut -d' ' -f3)
        log_info "FFmpeg 版本: $ffmpeg_version"
    fi

    if [ -n "$errors" ]; then
        log_error "依赖验证失败:"
        echo -e "$errors"
        return 1
    fi

    return 0
}

# ==================== Configuration Functions ====================

# Get current server IP addresses
get_server_ips() {
    local ipv4=$(ip -4 addr show | grep -oP '(?<=inet\s)\d+(\.\d+){3}' | grep -v '127.0.0.1' | head -n1)
    local ipv6=$(ip -6 addr show | grep -oP '(?<=inet6\s)[0-9a-f:]+' | grep -v '::1' | grep -v 'fe80' | head -n1)
    echo "$ipv4|$ipv6"
}

# Configure Bilibili cookie
configure_cookie() {
    local current_cookie=""
    if [ -f "$COOKIE_FILE" ]; then
        current_cookie=$(cat "$COOKIE_FILE")
    fi

    # Create temp file for dialog
    local tmpfile=$(mktemp)

    dialog --backtitle "$BACKTITLE" \
        --title "配置 Bilibili Cookie" \
        --editbox "$tmpfile" 20 80 \
        2>"$tmpfile"

    local result=$(cat "$tmpfile")
    rm -f "$tmpfile"

    if [ -n "$result" ]; then
        mkdir -p "$CONFIG_DIR"
        echo "$result" > "$COOKIE_FILE"
        chmod 600 "$COOKIE_FILE"
        log_info "Cookie 已保存到 $COOKIE_FILE"
        return 0
    else
        log_warn "Cookie 配置已取消"
        return 1
    fi
}

# Configure FFmpeg settings
configure_ffmpeg() {
    local current_threads="${FFMPEG_THREADS:-1}"
    local current_crf="${FFMPEG_CRF:-23}"
    local current_preset="${FFMPEG_PRESET:-veryfast}"

    local tmpfile=$(mktemp)
    cat > "$tmpfile" << EOF
# FFmpeg 配置
# 线程数 (建议: CPU核心数的一半)
FFMPEG_THREADS=$current_threads

# 视频质量 (CRF值, 越小质量越高, 范围: 18-28)
FFMPEG_CRF=$current_crf

# 编码速度预设 (ultrafast/superfast/veryfast/faster/fast/medium/slow/slower/veryslow)
FFMPEG_PRESET=$current_preset
EOF

    dialog --backtitle "$BACKTITLE" \
        --title "配置 FFmpeg 参数" \
        --editbox "$tmpfile" 20 80 \
        2>"$tmpfile"

    local result=$(cat "$tmpfile")
    rm -f "$tmpfile"

    if [ -n "$result" ]; then
        # Save to config file
        mkdir -p "$CONFIG_DIR"
        echo "$result" > "$CONFIG_DIR/ffmpeg.conf"
        chmod 644 "$CONFIG_DIR/ffmpeg.conf"
        log_info "FFmpeg 配置已保存"
        return 0
    else
        log_warn "FFmpeg 配置已取消"
        return 1
    fi
}

# Configure website settings
configure_website() {
    local current_port="${LISTEN_PORT:-8000}"
    local current_host="${LISTEN_HOST:-::}"

    local tmpfile=$(mktemp)
    cat > "$tmpfile" << EOF
# 网站配置
# 监听端口 (默认: 8000)
LISTEN_PORT=$current_port

# 监听地址 (:: 表示所有IPv4和IPv6地址)
# 仅IPv4: 0.0.0.0
# 仅IPv6: ::
# 双栈: ::
LISTEN_HOST=$current_host

# 是否启用访问日志 (true/false)
ENABLE_ACCESS_LOG=true

# 最大并发连接数
MAX_CONNECTIONS=100
EOF

    dialog --backtitle "$BACKTITLE" \
        --title "配置网站参数" \
        --editbox "$tmpfile" 25 80 \
        2>"$tmpfile"

    local result=$(cat "$tmpfile")
    rm -f "$tmpfile"

    if [ -n "$result" ]; then
        mkdir -p "$CONFIG_DIR"
        echo "$result" > "$CONFIG_DIR/website.conf"
        chmod 644 "$CONFIG_DIR/website.conf"
        log_info "网站配置已保存"
        return 0
    else
        log_warn "网站配置已取消"
        return 1
    fi
}

# ==================== Installation Functions ====================

# Copy server script
install_server_script() {
    mkdir -p "$INSTALL_DIR"

    # Check if source exists
    if [ -f "$SCRIPT_DIR/bili_proxy_server.py" ]; then
        cp "$SCRIPT_DIR/bili_proxy_server.py" "$INSTALL_DIR/bili_proxy_server.py"
    elif [ -f "$SCRIPT_DIR/bili_proxy_deploy/bili_proxy_server.py" ]; then
        cp "$SCRIPT_DIR/bili_proxy_deploy/bili_proxy_server.py" "$INSTALL_DIR/bili_proxy_server.py"
    else
        log_error "找不到 bili_proxy_server.py"
        return 1
    fi

    chmod 755 "$INSTALL_DIR/bili_proxy_server.py"
    log_info "服务器脚本已安装到 $INSTALL_DIR"
}

# Create systemd service (for systemd-based distros)
create_systemd_service() {
    cat > "/etc/systemd/system/$SERVICE_NAME.service" << EOF
[Unit]
Description=Bilibili Proxy Server
After=network.target

[Service]
Type=simple
User=root
WorkingDirectory=$INSTALL_DIR
EnvironmentFile=-$CONFIG_DIR/website.conf
EnvironmentFile=-$CONFIG_DIR/ffmpeg.conf
ExecStart=/usr/bin/python3 $INSTALL_DIR/bili_proxy_server.py
Restart=on-failure
RestartSec=5

[Install]
WantedBy=multi-user.target
EOF

    systemctl daemon-reload
    systemctl enable "$SERVICE_NAME"
    log_info "systemd 服务已创建并启用"
}

# Create OpenRC service (for Alpine Linux)
create_openrc_service() {
    cat > "/etc/init.d/$SERVICE_NAME" << 'SERVICEEOF'
#!/sbin/openrc-run

name="bili_proxy"
description="Bilibili Proxy Server"

: ${BILI_PROXY_CONFIG_DIR:=/etc/bili_proxy}
: ${BILI_PROXY_INSTALL_DIR:=/opt/bili_proxy}
: ${BILI_PROXY_LOG_FILE:=/var/log/bili_proxy.log}

command="/usr/bin/python3"
command_args="$BILI_PROXY_INSTALL_DIR/bili_proxy_server.py"
command_background=true
pidfile="/run/${RC_SVCNAME}.pid"
output_log="$BILI_PROXY_LOG_FILE"
error_log="$BILI_PROXY_LOG_FILE"

depend() {
    need net
    after firewall
}

start_pre() {
    # Load configuration
    if [ -f "$BILI_PROXY_CONFIG_DIR/website.conf" ]; then
        . "$BILI_PROXY_CONFIG_DIR/website.conf"
    fi

    # Ensure log directory exists
    mkdir -p "$(dirname "$BILI_PROXY_LOG_FILE")"
    touch "$BILI_PROXY_LOG_FILE"
}

start() {
    ebegin "Starting $name"

    # Set environment variables for configuration
    if [ -f "$BILI_PROXY_CONFIG_DIR/website.conf" ]; then
        . "$BILI_PROXY_CONFIG_DIR/website.conf"
        export BILI_LISTEN_PORT="${LISTEN_PORT:-8000}"
        export BILI_LISTEN_HOST="${LISTEN_HOST:-::}"
    fi

    if [ -f "$BILI_PROXY_CONFIG_DIR/ffmpeg.conf" ]; then
        . "$BILI_PROXY_CONFIG_DIR/ffmpeg.conf"
        export BILI_FFMPEG_THREADS="${FFMPEG_THREADS:-1}"
        export BILI_FFMPEG_CRF="${FFMPEG_CRF:-23}"
        export BILI_FFMPEG_PRESET="${FFMPEG_PRESET:-veryfast}"
    fi

    if [ -f "$BILI_PROXY_CONFIG_DIR/bili_cookie" ]; then
        export BILI_COOKIE_FILE="$BILI_PROXY_CONFIG_DIR/bili_cookie"
    fi

    start-stop-daemon --start --background \
        --make-pidfile --pidfile "$pidfile" \
        --stdout "$output_log" --stderr "$error_log" \
        --exec "$command" -- $command_args

    eend $?
}

stop() {
    ebegin "Stopping $name"
    start-stop-daemon --stop --pidfile "$pidfile"
    eend $?
}
SERVICEEOF

    chmod 755 "/etc/init.d/$SERVICE_NAME"
    rc-update add "$SERVICE_NAME" default
    log_info "OpenRC 服务已创建并添加到启动项"
}

# Create service based on distro
create_service() {
    if command -v systemctl &> /dev/null; then
        create_systemd_service
    elif command -v rc-service &> /dev/null; then
        create_openrc_service
    else
        log_warn "未检测到 systemd 或 OpenRC，跳过服务创建"
        log_info "请手动启动: python3 $INSTALL_DIR/bili_proxy_server.py"
    fi
}

# Create start/stop scripts
create_scripts() {
    # Start script
    cat > "$INSTALL_DIR/start.sh" << 'STARTEOF'
#!/bin/bash
cd /opt/bili_proxy

# Load configuration
if [ -f /etc/bili_proxy/website.conf ]; then
    . /etc/bili_proxy/website.conf
fi

if [ -f /etc/bili_proxy/ffmpeg.conf ]; then
    . /etc/bili_proxy/ffmpeg.conf
fi

# Set environment
export BILI_LISTEN_PORT="${LISTEN_PORT:-8000}"
export BILI_LISTEN_HOST="${LISTEN_HOST:-::}"
export BILI_FFMPEG_THREADS="${FFMPEG_THREADS:-1}"
export BILI_FFMPEG_CRF="${FFMPEG_CRF:-23}"
export BILI_FFMPEG_PRESET="${FFMPEG_PRESET:-veryfast}"

if [ -f /etc/bili_proxy/bili_cookie ]; then
    export BILI_COOKIE_FILE="/etc/bili_proxy/bili_cookie"
fi

# Start server
nohup python3 bili_proxy_server.py > /var/log/bili_proxy.log 2>&1 &
echo $! > /var/run/bili_proxy.pid
echo "BiliProxy 已启动 (PID: $!)"
STARTEOF

    # Stop script
    cat > "$INSTALL_DIR/stop.sh" << 'STOPEOF'
#!/bin/bash
if [ -f /var/run/bili_proxy.pid ]; then
    PID=$(cat /var/run/bili_proxy.pid)
    if kill -0 "$PID" 2>/dev/null; then
        kill "$PID"
        echo "BiliProxy 已停止 (PID: $PID)"
    else
        echo "进程不存在"
    fi
    rm -f /var/run/bili_proxy.pid
else
    echo "PID 文件不存在"
fi
STOPEOF

    # Status script
    cat > "$INSTALL_DIR/status.sh" << 'STATUSEOF'
#!/bin/bash
if [ -f /var/run/bili_proxy.pid ]; then
    PID=$(cat /var/run/bili_proxy.pid)
    if kill -0 "$PID" 2>/dev/null; then
        echo "BiliProxy 运行中 (PID: $PID)"
        echo "监听端口: ${LISTEN_PORT:-8000}"

        # Show IP addresses
        IPV4=$(ip -4 addr show | grep -oP '(?<=inet\s)\d+(\.\d+){3}' | grep -v '127.0.0.1' | head -n1)
        IPV6=$(ip -6 addr show | grep -oP '(?<=inet6\s)[0-9a-f:]+' | grep -v '::1' | grep -v 'fe80' | head -n1)

        [ -n "$IPV4" ] && echo "IPv4: http://$IPV4:${LISTEN_PORT:-8000}"
        [ -n "$IPV6" ] && echo "IPv6: http://[$IPV6]:${LISTEN_PORT:-8000}"
    else
        echo "BiliProxy 未运行 (PID 文件存在但进程不存在)"
    fi
else
    echo "BiliProxy 未运行"
fi
STATUSEOF

    chmod 755 "$INSTALL_DIR"/*.sh
    log_info "管理脚本已创建"
}

# Create logrotate config
create_logrotate() {
    if [ -d /etc/logrotate.d ]; then
        cat > "/etc/logrotate.d/$SERVICE_NAME" << EOF
/var/log/bili_proxy.log {
    daily
    rotate 3
    compress
    delaycompress
    missingok
    notifempty
    copytruncate
    maxsize 10M
}
EOF
        log_info "日志轮转配置已创建"
    else
        log_warn "logrotate 目录不存在，跳过日志轮转配置"
    fi
}

# ==================== Service Control ====================

start_service() {
    if command -v systemctl &> /dev/null; then
        systemctl start "$SERVICE_NAME"
    elif command -v rc-service &> /dev/null; then
        rc-service "$SERVICE_NAME" start
    else
        "$INSTALL_DIR/start.sh"
    fi
}

stop_service() {
    if command -v systemctl &> /dev/null; then
        systemctl stop "$SERVICE_NAME"
    elif command -v rc-service &> /dev/null; then
        rc-service "$SERVICE_NAME" stop
    else
        "$INSTALL_DIR/stop.sh"
    fi
}

restart_service() {
    if command -v systemctl &> /dev/null; then
        systemctl restart "$SERVICE_NAME"
    elif command -v rc-service &> /dev/null; then
        rc-service "$SERVICE_NAME" restart
    else
        stop_service
        sleep 1
        start_service
    fi
}

get_service_status() {
    if command -v systemctl &> /dev/null; then
        if systemctl is-active --quiet "$SERVICE_NAME"; then
            echo "running"
            return 0
        fi
    elif command -v rc-service &> /dev/null; then
        if rc-service "$SERVICE_NAME" status &> /dev/null; then
            echo "running"
            return 0
        fi
    else
        if [ -f /var/run/bili_proxy.pid ]; then
            local pid=$(cat /var/run/bili_proxy.pid)
            if kill -0 "$pid" 2>/dev/null; then
                echo "running"
                return 0
            fi
        fi
    fi
    echo "stopped"
    return 1
}

# ==================== Main Menu Functions ====================

show_main_menu() {
    local status=$(get_service_status)
    local status_text=""
    if [ "$status" = "running" ]; then
        status_text="\\n\\n当前状态: ${GREEN}运行中${NC}"
    else
        status_text="\\n\\n当前状态: ${RED}已停止${NC}"
    fi

    dialog --backtitle "$BACKTITLE" \
        --title "BiliProxy 管理面板" \
        --menu "$status_text\\n请选择操作:" 20 70 10 \
        "1" "安装/更新 BiliProxy" \
        "2" "配置 Bilibili Cookie" \
        "3" "配置 FFmpeg 参数" \
        "4" "配置网站参数" \
        "5" "启动服务" \
        "6" "停止服务" \
        "7" "重启服务" \
        "8" "查看服务状态" \
        "9" "查看日志" \
        "0" "退出" \
        2>/tmp/menu_choice

    return $?
}

# ==================== Installation Flow ====================

full_install() {
    dialog --backtitle "$BACKTITLE" \
        --title "安装确认" \
        --yesno "即将安装 BiliProxy 及其依赖:\\n\\n- Python 3\\n- FFmpeg\\n- 服务管理\\n\\n发行版: $DISTRO_NAME\\n\\n是否继续?" 14 50

    if [ $? -ne 0 ]; then
        return 1
    fi

    # Progress dialog
    {
        echo "XXX"
        echo "10"
        echo "检测系统环境..."
        echo "XXX"
        detect_distro

        echo "XXX"
        echo "20"
        echo "安装依赖..."
        echo "XXX"
        install_dependencies

        echo "XXX"
        echo "50"
        echo "验证安装..."
        echo "XXX"
        verify_installations

        echo "XXX"
        echo "60"
        echo "安装服务器脚本..."
        echo "XXX"
        install_server_script

        echo "XXX"
        echo "70"
        echo "创建服务配置..."
        echo "XXX"
        create_service
        create_scripts
        create_logrotate

        echo "XXX"
        echo "90"
        echo "完成安装..."
        echo "XXX"
        sleep 1

        echo "XXX"
        echo "100"
        echo "安装完成!"
        echo "XXX"
    } | dialog --backtitle "$BACKTITLE" \
        --title "安装进度" \
        --gauge "正在安装..." 10 60 0

    dialog --backtitle "$BACKTITLE" \
        --title "安装完成" \
        --msgbox "BiliProxy 安装完成!\\n\\n发行版: $DISTRO_NAME\\n\\n接下来请配置 Bilibili Cookie。" 12 50

    # Prompt for cookie configuration
    configure_cookie
}

# ==================== Main Entry Point ====================

main() {
    check_root
    detect_distro
    ensure_dialog

    while true; do
        show_main_menu
        if [ $? -ne 0 ]; then
            clear
            break
        fi

        choice=$(cat /tmp/menu_choice)
        rm -f /tmp/menu_choice

        case "$choice" in
            1)
                full_install
                ;;
            2)
                configure_cookie
                ;;
            3)
                configure_ffmpeg
                ;;
            4)
                configure_website
                ;;
            5)
                start_service
                dialog --backtitle "$BACKTITLE" --msgbox "服务已启动" 6 30
                ;;
            6)
                stop_service
                dialog --backtitle "$BACKTITLE" --msgbox "服务已停止" 6 30
                ;;
            7)
                restart_service
                dialog --backtitle "$BACKTITLE" --msgbox "服务已重启" 6 30
                ;;
            8)
                local status=$(get_service_status)
                local ips=$(get_server_ips)
                local ipv4=$(echo "$ips" | cut -d'|' -f1)
                local ipv6=$(echo "$ips" | cut -d'|' -f2)

                local status_msg=""
                if [ "$status" = "running" ]; then
                    status_msg="状态: 运行中\\n"
                    [ -n "$ipv4" ] && status_msg="${status_msg}IPv4: http://${ipv4}:${LISTEN_PORT:-8000}\\n"
                    [ -n "$ipv6" ] && status_msg="${status_msg}IPv6: http://[${ipv6}]:${LISTEN_PORT:-8000}\\n"
                else
                    status_msg="状态: 已停止"
                fi

                dialog --backtitle "$BACKTITLE" \
                    --title "服务状态" \
                    --msgbox "$status_msg" 10 60
                ;;
            9)
                if [ -f "$LOG_FILE" ]; then
                    tail -50 "$LOG_FILE" > /tmp/bili_log
                    dialog --backtitle "$BACKTITLE" \
                        --title "最近日志 (50行)" \
                        --textbox /tmp/bili_log 25 80
                    rm -f /tmp/bili_log
                else
                    dialog --backtitle "$BACKTITLE" --msgbox "日志文件不存在" 6 30
                fi
                ;;
            0)
                clear
                echo -e "${GREEN}感谢使用 BiliProxy!${NC}"
                exit 0
                ;;
        esac
    done
}

# Run main function
main
