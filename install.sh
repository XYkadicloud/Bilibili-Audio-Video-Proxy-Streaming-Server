#!/bin/bash
# BiliProxy Installer - Multi-distro & Container-compatible
# Supports: Arch, Ubuntu, Debian, Alpine, CentOS, RHEL, Fedora, openSUSE, Containers
# IPv4-only package management for maximum compatibility

set -e

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
INSTALL_DIR="/opt/bili_proxy"
CONFIG_DIR="/etc/bili_proxy"
LOG_FILE="/var/log/bili_proxy.log"
SERVICE_NAME="bili_proxy"

RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m'

# ==================== Options Parsing ====================
USE_DIALOG=true
FORCE_CONTAINER=false
NON_INTERACTIVE=false

while [[ $# -gt 0 ]]; do
    case "$1" in
        --no-dialog|--no-tui)
            USE_DIALOG=false
            shift
            ;;
        --container)
            FORCE_CONTAINER=true
            shift
            ;;
        --non-interactive|-y)
            NON_INTERACTIVE=true
            USE_DIALOG=false
            shift
            ;;
        --help|-h)
            echo "用法: $0 [选项]"
            echo ""
            echo "选项:"
            echo "  --no-dialog        不使用 TUI 界面，纯命令行安装"
            echo "  --container        强制容器模式（跳过 systemd/OpenRC）"
            echo "  --non-interactive  非交互模式，使用默认配置"
            echo "  --help, -h         显示帮助信息"
            exit 0
            ;;
        *)
            echo "未知选项: $1"
            echo "使用 --help 查看可用选项"
            exit 1
            ;;
    esac
done

# ==================== Helper Functions ====================

log_info()  { echo -e "${GREEN}[INFO]${NC}  $1"; }
log_warn()  { echo -e "${YELLOW}[WARN]${NC}  $1"; }
log_error() { echo -e "${RED}[ERROR]${NC} $1"; }

check_root() {
    if [ "$(id -u)" -ne 0 ]; then
        log_error "请使用 root 用户运行此脚本"
        exit 1
    fi
}

# ==================== Environment Detection ====================

detect_distro() {
    DISTRO_ID="unknown"
    DISTRO_NAME="Unknown"
    DISTRO_VERSION="unknown"

    if [ -f /etc/os-release ]; then
        . /etc/os-release
        DISTRO_ID="$ID"
        DISTRO_NAME="$NAME"
        DISTRO_VERSION="${VERSION_ID:-unknown}"
    elif [ -f /etc/arch-release ]; then
        DISTRO_ID="arch"
        DISTRO_NAME="Arch Linux"
        DISTRO_VERSION="rolling"
    elif [ -f /etc/alpine-release ]; then
        DISTRO_ID="alpine"
        DISTRO_NAME="Alpine Linux"
        DISTRO_VERSION="$(cat /etc/alpine-release | cut -d. -f1-2)"
    elif [ -f /etc/debian_version ]; then
        DISTRO_ID="debian"
        DISTRO_NAME="Debian"
        DISTRO_VERSION="$(cat /etc/debian_version)"
    elif [ -f /etc/redhat-release ]; then
        DISTRO_ID="rhel"
        DISTRO_NAME="RHEL/CentOS"
        DISTRO_VERSION="$(grep -oP '[0-9]+\.[0-9]+' /etc/redhat-release | head -1)"
    fi

    log_info "发行版: $DISTRO_NAME $DISTRO_VERSION ($DISTRO_ID)"
}

detect_container() {
    IS_CONTAINER=false

    if [ "$FORCE_CONTAINER" = true ]; then
        IS_CONTAINER=true
        log_info "已强制启用容器模式"
        return
    fi

    if [ -f /.dockerenv ]; then
        IS_CONTAINER=true
        log_info "检测到 Docker 容器环境"
    elif [ -f /run/.containerenv ]; then
        IS_CONTAINER=true
        log_info "检测到 Podman 容器环境"
    elif grep -qE 'docker|container|lxc' /proc/1/cgroup 2>/dev/null; then
        IS_CONTAINER=true
        log_info "检测到容器环境 (cgroup)"
    elif [ -n "${container:-}" ]; then
        IS_CONTAINER=true
        log_info "检测到容器环境 (env)"
    fi
}

detect_service_manager() {
    SERVICE_MANAGER="none"

    if [ "$IS_CONTAINER" = true ]; then
        SERVICE_MANAGER="direct"
        log_info "容器环境，使用直接进程管理"
        return
    fi

    if command -v systemctl &>/dev/null && pidof systemd &>/dev/null; then
        SERVICE_MANAGER="systemd"
        log_info "服务管理: systemd"
    elif command -v rc-service &>/dev/null; then
        SERVICE_MANAGER="openrc"
        log_info "服务管理: OpenRC"
    else
        SERVICE_MANAGER="direct"
        log_warn "未检测到 systemd 或 OpenRC，使用直接进程管理"
    fi
}

# ==================== IPv4-Only Package Manager Config ====================

configure_ipv4_only() {
    case "$DISTRO_ID" in
        ubuntu|debian)
            if [ -d /etc/apt/apt.conf.d ]; then
                echo 'Acquire::ForceIPv4 "true";' > /etc/apt/apt.conf.d/99force-ipv4
                log_info "APT 已配置为仅 IPv4"
            fi
            ;;
        alpine)
            log_info "Alpine apk 默认使用 IPv4"
            ;;
        arch)
            log_info "Arch pacman 默认使用系统路由"
            ;;
        rhel|centos|fedora)
            if [ -f /etc/dnf/dnf.conf ]; then
                if ! grep -q '^ip_resolve' /etc/dnf/dnf.conf 2>/dev/null; then
                    echo 'ip_resolve=4' >> /etc/dnf/dnf.conf
                    log_info "DNF 已配置为仅 IPv4"
                fi
            fi
            if [ -f /etc/yum.conf ]; then
                if ! grep -q '^ip_resolve' /etc/yum.conf 2>/dev/null; then
                    echo 'ip_resolve=4' >> /etc/yum.conf
                    log_info "YUM 已配置为仅 IPv4"
                fi
            fi
            ;;
        opensuse*|sles)
            log_info "Zypper 将使用系统路由"
            ;;
    esac
}

# ==================== Dependency Installation (IPv4 Only) ====================

install_dependencies() {
    log_info "开始安装依赖..."

    case "$DISTRO_ID" in
        arch)
            pacman -Sy --noconfirm 2>/dev/null
            pacman -S --noconfirm python python-pip ffmpeg
            ;;
        ubuntu|debian)
            apt-get update -qq
            DEBIAN_FRONTEND=noninteractive apt-get install -y -qq \
                python3 python3-pip ffmpeg
            ;;
        alpine)
            apk update
            apk add --no-cache python3 py3-pip ffmpeg
            ;;
        rhel|centos)
            if command -v dnf &>/dev/null; then
                dnf install -y python3 python3-pip ffmpeg 2>/dev/null || \
                dnf install -y python3 python3-pip
                # EPEL may be needed for ffmpeg
                if ! command -v ffmpeg &>/dev/null; then
                    dnf install -y epel-release 2>/dev/null || true
                    dnf install -y ffmpeg 2>/dev/null || true
                fi
            else
                yum install -y python3 python3-pip ffmpeg 2>/dev/null || \
                yum install -y python3 python3-pip
                if ! command -v ffmpeg &>/dev/null; then
                    yum install -y epel-release 2>/dev/null || true
                    yum install -y ffmpeg 2>/dev/null || true
                fi
            fi
            ;;
        fedora)
            dnf install -y python3 python3-pip ffmpeg
            ;;
        opensuse*|sles)
            zypper --non-interactive refresh
            zypper --non-interactive install -y python3 python3-pip ffmpeg
            ;;
        *)
            log_error "不支持的发行版: $DISTRO_ID"
            log_info "请手动安装 python3、pip 和 ffmpeg 后重新运行"
            exit 1
            ;;
    esac

    log_info "依赖安装完成"
}

verify_installations() {
    local errors=""

    if ! command -v python3 &>/dev/null; then
        errors="${errors}  - Python3 未安装\n"
    else
        log_info "Python3: $(python3 --version 2>&1)"
    fi

    if ! command -v ffmpeg &>/dev/null; then
        errors="${errors}  - FFmpeg 未安装\n"
    else
        log_info "FFmpeg: $(ffmpeg -version 2>&1 | head -1)"
    fi

    if [ -n "$errors" ]; then
        log_error "依赖验证失败:"
        echo -e "$errors"
        return 1
    fi
    return 0
}

# ==================== Server Installation ====================

install_server_script() {
    mkdir -p "$INSTALL_DIR"

    if [ -f "$SCRIPT_DIR/bili_proxy_server.py" ]; then
        cp "$SCRIPT_DIR/bili_proxy_server.py" "$INSTALL_DIR/bili_proxy_server.py"
    else
        log_error "找不到 bili_proxy_server.py，请确保在正确目录运行安装脚本"
        exit 1
    fi

    chmod 755 "$INSTALL_DIR/bili_proxy_server.py"
    log_info "服务器脚本已安装到 $INSTALL_DIR"
}

# ==================== Configuration ====================

create_default_configs() {
    mkdir -p "$CONFIG_DIR"

    if [ ! -f "$CONFIG_DIR/website.conf" ]; then
        cat > "$CONFIG_DIR/website.conf" << 'EOF'
# BiliProxy 网站配置
LISTEN_PORT=8000
LISTEN_HOST=::
ENABLE_ACCESS_LOG=true
MAX_CONNECTIONS=100
EOF
        log_info "已创建默认网站配置"
    fi

    if [ ! -f "$CONFIG_DIR/ffmpeg.conf" ]; then
        cat > "$CONFIG_DIR/ffmpeg.conf" << 'EOF'
# BiliProxy FFmpeg 配置
FFMPEG_THREADS=1
FFMPEG_CRF=23
FFMPEG_PRESET=veryfast
EOF
        log_info "已创建默认 FFmpeg 配置"
    fi

    if [ ! -f "$CONFIG_DIR/bili_cookie" ]; then
        touch "$CONFIG_DIR/bili_cookie"
        chmod 600 "$CONFIG_DIR/bili_cookie"
        log_warn "Cookie 文件已创建但为空，请配置 Bilibili Cookie"
    fi

    chmod 644 "$CONFIG_DIR/website.conf" "$CONFIG_DIR/ffmpeg.conf" 2>/dev/null || true
}

# ==================== Service Creation ====================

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
    log_info "systemd 服务已创建"
}

create_openrc_service() {
    if [ -f "$SCRIPT_DIR/bili_proxy.initd" ]; then
        cp "$SCRIPT_DIR/bili_proxy.initd" /etc/init.d/bili_proxy
        chmod 755 /etc/init.d/bili_proxy
        rc-update add bili_proxy default 2>/dev/null || true
        log_info "OpenRC 服务已创建"
    else
        log_warn "未找到 bili_proxy.initd 文件，跳过 OpenRC 服务创建"
    fi
}

create_direct_service() {
    log_info "容器/无 init 环境：使用直接进程管理"
}

setup_service() {
    case "$SERVICE_MANAGER" in
        systemd)
            create_systemd_service
            ;;
        openrc)
            create_openrc_service
            ;;
        direct)
            create_direct_service
            ;;
    esac
}

# ==================== Install Management Script ====================

install_manager_script() {
    local manager_path="/usr/local/bin/bili-manager"

    cat > "$manager_path" << 'MANAGEREOF'
#!/bin/bash
# BiliProxy Management Script
# 用法: bili-manager [命令]
# 不带参数进入交互式 TUI

INSTALL_DIR="/opt/bili_proxy"
CONFIG_DIR="/etc/bili_proxy"
LOG_FILE="/var/log/bili_proxy.log"
PID_FILE="/var/run/bili_proxy.pid"
SERVICE_NAME="bili_proxy"

RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
CYAN='\033[0;36m'
NC='\033[0m'

# ==================== Detection ====================

detect_service_manager() {
    if command -v systemctl &>/dev/null && pidof systemd &>/dev/null; then
        echo "systemd"
    elif command -v rc-service &>/dev/null; then
        echo "openrc"
    else
        echo "direct"
    fi
}

detect_container() {
    if [ -f /.dockerenv ] || [ -f /run/.containerenv ] || [ -n "${container:-}" ]; then
        echo "true"
    else
        echo "false"
    fi
}

# ==================== Service Control ====================

do_start() {
    local mgr=$(detect_service_manager)
    case "$mgr" in
        systemd)
            systemctl start "$SERVICE_NAME"
            echo "服务已通过 systemd 启动"
            ;;
        openrc)
            rc-service "$SERVICE_NAME" start
            echo "服务已通过 OpenRC 启动"
            ;;
        direct)
            if [ -f "$PID_FILE" ] && kill -0 $(cat "$PID_FILE") 2>/dev/null; then
                echo "服务已在运行中 (PID: $(cat $PID_FILE))"
                return 0
            fi
            cd "$INSTALL_DIR"
            nohup python3 bili_proxy_server.py >> "$LOG_FILE" 2>&1 &
            echo $! > "$PID_FILE"
            echo "服务已启动 (PID: $!)"
            ;;
    esac
}

do_stop() {
    local mgr=$(detect_service_manager)
    case "$mgr" in
        systemd)
            systemctl stop "$SERVICE_NAME"
            echo "服务已通过 systemd 停止"
            ;;
        openrc)
            rc-service "$SERVICE_NAME" stop
            echo "服务已通过 OpenRC 停止"
            ;;
        direct)
            if [ -f "$PID_FILE" ]; then
                local pid=$(cat "$PID_FILE")
                if kill -0 "$pid" 2>/dev/null; then
                    kill "$pid"
                    echo "服务已停止 (PID: $pid)"
                else
                    echo "进程 $pid 已不存在"
                fi
                rm -f "$PID_FILE"
            else
                pkill -f "bili_proxy_server.py" 2>/dev/null && echo "已终止残留进程" || echo "未找到运行中的进程"
            fi
            ;;
    esac
}

do_restart() {
    echo "正在重启服务..."
    do_stop
    sleep 1
    do_start
}

do_status() {
    local mgr=$(detect_service_manager)
    local running=false
    local pid=""

    case "$mgr" in
        systemd)
            if systemctl is-active --quiet "$SERVICE_NAME" 2>/dev/null; then
                running=true
                pid=$(systemctl show -p MainPID "$SERVICE_NAME" 2>/dev/null | cut -d= -f2)
            fi
            ;;
        openrc)
            if rc-service "$SERVICE_NAME" status &>/dev/null; then
                running=true
                pid=$(cat "$PID_FILE" 2>/dev/null || echo "?")
            fi
            ;;
        direct)
            if [ -f "$PID_FILE" ]; then
                pid=$(cat "$PID_FILE")
                if kill -0 "$pid" 2>/dev/null; then
                    running=true
                fi
            fi
            ;;
    esac

    if [ "$running" = true ]; then
        echo -e "${GREEN}状态: 运行中${NC} (PID: $pid)"
        local port=$(grep -oP 'LISTEN_PORT=\K[0-9]+' "$CONFIG_DIR/website.conf" 2>/dev/null || echo "8000")

        # Show IPs
        local ipv4=$(ip -4 addr show 2>/dev/null | grep -oP '(?<=inet\s)\d+(\.\d+){3}' | grep -v '127.0.0.1' | head -1)
        if [ -n "$ipv4" ]; then
            echo "  IPv4: http://${ipv4}:${port}/"
        fi

        local ipv6=$(ip -6 addr show 2>/dev/null | grep -oP '(?<=inet6\s)[0-9a-f:]+' | grep -v '::1' | grep -v '^fe80' | head -1)
        if [ -n "$ipv6" ]; then
            echo "  IPv6: http://[${ipv6}]:${port}/"
        fi

        return 0
    else
        echo -e "${RED}状态: 已停止${NC}"
        return 1
    fi
}

do_logs() {
    local lines="${1:-50}"
    if [ -f "$LOG_FILE" ]; then
        tail -"$lines" "$LOG_FILE"
    else
        echo "日志文件不存在: $LOG_FILE"
    fi
}

do_enable() {
    local mgr=$(detect_service_manager)
    local container=$(detect_container)

    if [ "$container" = "true" ]; then
        echo "容器环境：自启动由容器编排层管理"
        return 0
    fi

    case "$mgr" in
        systemd)
            systemctl enable "$SERVICE_NAME"
            echo "已设置开机自启 (systemd)"
            ;;
        openrc)
            rc-update add "$SERVICE_NAME" default
            echo "已设置开机自启 (OpenRC)"
            ;;
        direct)
            echo "当前环境不支持自动配置开机自启，请手动添加"
            ;;
    esac
}

do_disable() {
    local mgr=$(detect_service_manager)
    local container=$(detect_container)

    if [ "$container" = "true" ]; then
        echo "容器环境：自启动由容器编排层管理"
        return 0
    fi

    case "$mgr" in
        systemd)
            systemctl disable "$SERVICE_NAME"
            echo "已取消开机自启 (systemd)"
            ;;
        openrc)
            rc-update del "$SERVICE_NAME" default
            echo "已取消开机自启 (OpenRC)"
            ;;
        direct)
            echo "当前环境无需此操作"
            ;;
    esac
}

# ==================== Configuration ====================

do_config_cookie() {
    local cookie_file="$CONFIG_DIR/bili_cookie"

    if [ -t 0 ] && command -v dialog &>/dev/null; then
        local tmpfile=$(mktemp)
        if [ -f "$cookie_file" ] && [ -s "$cookie_file" ]; then
            cp "$cookie_file" "$tmpfile"
        fi

        dialog --title "配置 Bilibili Cookie" \
            --editbox "$tmpfile" 20 80 2>/tmp/dialog_cookie_out

        if [ $? -eq 0 ]; then
            cp /tmp/dialog_cookie_out "$cookie_file"
            chmod 600 "$cookie_file"
            echo "Cookie 已保存"
        else
            echo "已取消"
        fi
        rm -f "$tmpfile" /tmp/dialog_cookie_out
    else
        echo "请输入 Bilibili Cookie 字符串 (Ctrl+D 完成):"
        cat > "$cookie_file"
        chmod 600 "$cookie_file"
        echo "Cookie 已保存"
    fi
}

do_config_ffmpeg() {
    local ffmpeg_conf="$CONFIG_DIR/ffmpeg.conf"

    if [ -t 0 ] && command -v dialog &>/dev/null; then
        local tmpfile=$(mktemp)
        if [ -f "$ffmpeg_conf" ]; then
            cp "$ffmpeg_conf" "$tmpfile"
        else
            cat > "$tmpfile" << 'EOF'
FFMPEG_THREADS=1
FFMPEG_CRF=23
FFMPEG_PRESET=veryfast
EOF
        fi

        dialog --title "配置 FFmpeg 参数" \
            --editbox "$tmpfile" 20 80 2>/tmp/dialog_ffmpeg_out

        if [ $? -eq 0 ]; then
            cp /tmp/dialog_ffmpeg_out "$ffmpeg_conf"
            chmod 644 "$ffmpeg_conf"
            echo "FFmpeg 配置已保存"
        else
            echo "已取消"
        fi
        rm -f "$tmpfile" /tmp/dialog_ffmpeg_out
    else
        if [ -f "$ffmpeg_conf" ]; then
            echo "当前 FFmpeg 配置:"
            cat "$ffmpeg_conf"
        fi
        echo "请直接编辑: $ffmpeg_conf"
    fi
}

do_config_website() {
    local website_conf="$CONFIG_DIR/website.conf"

    if [ -t 0 ] && command -v dialog &>/dev/null; then
        local tmpfile=$(mktemp)
        if [ -f "$website_conf" ]; then
            cp "$website_conf" "$tmpfile"
        else
            cat > "$tmpfile" << 'EOF'
LISTEN_PORT=8000
LISTEN_HOST=::
ENABLE_ACCESS_LOG=true
MAX_CONNECTIONS=100
EOF
        fi

        dialog --title "配置网站参数" \
            --editbox "$tmpfile" 25 80 2>/tmp/dialog_website_out

        if [ $? -eq 0 ]; then
            cp /tmp/dialog_website_out "$website_conf"
            chmod 644 "$website_conf"
            echo "网站配置已保存"
        else
            echo "已取消"
        fi
        rm -f "$tmpfile" /tmp/dialog_website_out
    else
        if [ -f "$website_conf" ]; then
            echo "当前网站配置:"
            cat "$website_conf"
        fi
        echo "请直接编辑: $website_conf"
    fi
}

# ==================== TUI ====================

show_tui() {
    if ! command -v dialog &>/dev/null; then
        echo "dialog 未安装，使用命令行模式: bili-manager [命令]"
        echo "可用命令: start|stop|restart|status|logs|enable|disable|config-cookie|config-ffmpeg|config-website"
        return 1
    fi

    while true; do
        local status_line=""
        if do_status &>/dev/null; then
            status_line="当前状态: 运行中"
        else
            status_line="当前状态: 已停止"
        fi

        dialog --title "BiliProxy 管理面板" \
            --menu "$status_line\n\n请选择操作:" 20 70 12 \
            "1" "启动服务" \
            "2" "停止服务" \
            "3" "重启服务" \
            "4" "查看服务状态" \
            "5" "查看日志 (最近50行)" \
            "6" "配置 Bilibili Cookie" \
            "7" "配置 FFmpeg 参数" \
            "8" "配置网站参数" \
            "9" "设置开机自启" \
            "10" "取消开机自启" \
            "0" "退出" \
            2>/tmp/bili_menu_choice

        [ $? -ne 0 ] && { clear; break; }

        local choice=$(cat /tmp/bili_menu_choice)
        rm -f /tmp/bili_menu_choice

        clear
        case "$choice" in
            1) do_start ;;
            2) do_stop ;;
            3) do_restart ;;
            4) do_status ;;
            5) do_logs 50 ;;
            6) do_config_cookie ;;
            7) do_config_ffmpeg ;;
            8) do_config_website ;;
            9) do_enable ;;
            10) do_disable ;;
            0) echo "退出管理面板"; exit 0 ;;
        esac

        echo ""
        echo -n "按 Enter 继续..."
        read -r
    done
}

# ==================== CLI Mode ====================

show_help() {
    echo "BiliProxy 管理工具"
    echo ""
    echo "用法: bili-manager [命令] [参数]"
    echo ""
    echo "命令:"
    echo "  start               启动服务"
    echo "  stop                停止服务"
    echo "  restart             重启服务"
    echo "  status              查看服务状态"
    echo "  logs [行数]         查看日志 (默认50行)"
    echo "  enable              设置开机自启"
    echo "  disable             取消开机自启"
    echo "  config-cookie       配置 Bilibili Cookie"
    echo "  config-ffmpeg       配置 FFmpeg 参数"
    echo "  config-website      配置网站参数"
    echo "  help                显示帮助"
    echo ""
    echo "不带参数运行进入交互式 TUI 管理面板"
}

# ==================== Main ====================

if [ "$(id -u)" -ne 0 ]; then
    echo "请使用 root 用户运行"
    exit 1
fi

case "${1:-}" in
    start)            do_start ;;
    stop)             do_stop ;;
    restart)          do_restart ;;
    status)           do_status ;;
    logs)             do_logs "${2:-50}" ;;
    enable)           do_enable ;;
    disable)          do_disable ;;
    config-cookie)    do_config_cookie ;;
    config-ffmpeg)    do_config_ffmpeg ;;
    config-website)   do_config_website ;;
    help|--help|-h)   show_help ;;
    "")
        if [ -t 0 ]; then
            show_tui
        else
            show_help
        fi
        ;;
    *)
        echo "未知命令: $1"
        echo "使用 'bili-manager help' 查看帮助"
        exit 1
        ;;
esac
MANAGEREOF

    chmod 755 "$manager_path"
    log_info "管理脚本已安装到 $manager_path"
}

# ==================== Post-Install Info ====================

show_post_install_info() {
    local port="8000"
    if [ -f "$CONFIG_DIR/website.conf" ]; then
        port=$(grep -oP 'LISTEN_PORT=\K[0-9]+' "$CONFIG_DIR/website.conf" 2>/dev/null || echo "8000")
    fi

    echo ""
    echo -e "${GREEN}===============================================${NC}"
    echo -e "${GREEN}  BiliProxy 安装完成!${NC}"
    echo -e "${GREEN}===============================================${NC}"
    echo ""
    echo -e "发行版:    ${BLUE}$DISTRO_NAME${NC}"
    echo -e "服务管理:  ${BLUE}$SERVICE_MANAGER${NC}"
    echo -e "容器环境:  ${BLUE}$IS_CONTAINER${NC}"
    echo ""
    echo -e "${CYAN} 管理命令:${NC}"
    echo "  sudo bili-manager              # 打开 TUI 管理面板"
    echo "  sudo bili-manager start        # 启动服务"
    echo "  sudo bili-manager stop         # 停止服务"
    echo "  sudo bili-manager status       # 查看状态"
    echo "  sudo bili-manager logs         # 查看日志"
    echo "  sudo bili-manager config-cookie # 配置 Cookie"
    echo ""
    echo -e "${CYAN} 配置目录:${NC} $CONFIG_DIR"
    echo -e "${CYAN} 安装目录:${NC} $INSTALL_DIR"
    echo ""
    echo -e "${YELLOW} 注意: 请先配置 Bilibili Cookie 再启动服务${NC}"
    echo "  sudo bili-manager config-cookie"
    echo ""
}

# ==================== Main ====================

main() {
    echo ""
    echo -e "${BLUE}===============================================${NC}"
    echo -e "${BLUE}  BiliProxy 安装程序 v3.0${NC}"
    echo -e "${BLUE}  多发行版 + 容器兼容${NC}"
    echo -e "${BLUE}===============================================${NC}"
    echo ""

    check_root
    detect_distro
    detect_container
    detect_service_manager

    if [ "$NON_INTERACTIVE" = false ] && [ -t 0 ]; then
        echo -e "即将安装 BiliProxy:"
        echo "  发行版: $DISTRO_NAME"
        echo "  容器:   $IS_CONTAINER"
        echo "  服务管理: $SERVICE_MANAGER"
        echo ""
        echo -n "继续安装? [Y/n] "
        read -r confirm
        case "$confirm" in
            [Nn]|[Nn][Oo]) echo "已取消"; exit 0 ;;
        esac
    fi

    echo ""

    configure_ipv4_only

    log_info "===== 安装依赖 ====="
    install_dependencies

    log_info "===== 验证安装 ====="
    verify_installations

    log_info "===== 安装服务器 ====="
    install_server_script

    log_info "===== 创建配置文件 ====="
    create_default_configs

    log_info "===== 设置服务 ====="
    setup_service

    log_info "===== 安装管理脚本 ====="
    install_manager_script

    show_post_install_info
}

main
