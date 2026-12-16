#!/bin/bash
# 主机 1（WSL2 Ubuntu）一键部署：独立 Docker Engine + 测试容器 + host 模式 Agent（systemd 服务）
#
# 在 Windows 上以 root 身份运行（无需输入 sudo 密码）：
#   wsl -d Ubuntu -u root -- bash /mnt/d/2026-2/bs/scripts/install-agent-wsl.sh
# 可用环境变量覆盖：SERVER_URL、AGENT_TOKEN、HOST_NAME、AGENT_USER
# 重复执行是安全的：已完成的步骤会跳过或覆盖为相同结果；更新 Agent 代码后重新运行即可。
set -euo pipefail

REPO_DIR="$(cd "$(dirname "$0")/.." && pwd)"
SERVER_URL="${SERVER_URL:-ws://localhost:8000/ws/agent}"   # WSL 访问 Windows 上 Docker Desktop 暴露的 8000 端口
AGENT_TOKEN="${AGENT_TOKEN:-change-me-agent-token}"
HOST_NAME="${HOST_NAME:-host-1}"
AGENT_USER="${AGENT_USER:-$(id -nu 1000)}"                  # Agent 以普通用户运行（加入 docker 组），不用 root
APT_MIRROR="${APT_MIRROR:-https://mirrors.aliyun.com}"
REGISTRY_MIRRORS="${REGISTRY_MIRRORS:-https://dockerproxy.net https://docker.1ms.run https://docker.m.daocloud.io}"
INSTALL_DIR=/opt/dmon-agent

log() { echo "[install] $*"; }

[ "$(id -u)" -eq 0 ] || { echo "请以 root 运行（wsl -d Ubuntu -u root -- bash $0）"; exit 1; }

# ---------- 1. apt 国内源 ----------
SRC=/etc/apt/sources.list.d/ubuntu.sources
if [ -f "$SRC" ] && ! grep -q "$APT_MIRROR" "$SRC"; then
    cp "$SRC" "$SRC.bak"
    sed -i -E "s#https?://(archive|security)\.ubuntu\.com#${APT_MIRROR}#g" "$SRC"
    log "apt 源已切换到 $APT_MIRROR（原文件备份为 $SRC.bak）"
fi

# ---------- 2. Docker Engine（Ubuntu 官方仓库的 docker.io，不依赖外部仓库） ----------
if ! command -v dockerd >/dev/null 2>&1; then
    log "安装 docker.io、python3-venv ..."
    apt-get update -q
    DEBIAN_FRONTEND=noninteractive apt-get install -y -q docker.io python3-venv
fi
mkdir -p /etc/docker
mirrors_json=$(printf '"%s",' $REGISTRY_MIRRORS); mirrors_json="[${mirrors_json%,}]"
cat > /etc/docker/daemon.json <<EOF
{
  "registry-mirrors": $mirrors_json
}
EOF
systemctl enable --now docker >/dev/null 2>&1
systemctl restart docker
usermod -aG docker "$AGENT_USER"
log "Docker $(docker version --format '{{.Server.Version}}') 已就绪，加速站：$REGISTRY_MIRRORS"

# ---------- 3. 测试容器（与模拟主机一致：nginx、redis） ----------
# 镜像获取与模拟主机共用 sim-host/ensure-image.sh：仓库 images/ 下的离线包优先，其次限时拉取并重试
start_container() {
    local name="$1" image="$2"
    if docker inspect "$name" >/dev/null 2>&1 && docker start "$name" >/dev/null; then
        log "测试容器 $name 已存在，已启动"; return 0
    fi
    if ! IMAGE_BUNDLE_DIR="$REPO_DIR/images" sh "$REPO_DIR/sim-host/ensure-image.sh" "$image"; then
        log "测试容器 $name 启动失败：镜像 $image 不可用"; return 1
    fi
    docker rm -f "$name" >/dev/null 2>&1 || true
    if docker run -d --name "$name" --restart unless-stopped "$image" >/dev/null; then
        log "测试容器 $name ($image) 已启动"; return 0
    fi
    log "测试容器 $name 启动失败"; return 1
}
start_container nginx nginx:alpine || true
start_container redis redis:alpine || true

# ---------- 4. Agent 代码与虚拟环境 ----------
mkdir -p "$INSTALL_DIR"
rm -rf "$INSTALL_DIR/agent"
cp -r "$REPO_DIR/agent/agent" "$INSTALL_DIR/agent"
find "$INSTALL_DIR/agent" -name "__pycache__" -prune -exec rm -rf {} +
cp "$REPO_DIR/agent/requirements.txt" "$INSTALL_DIR/"
[ -x "$INSTALL_DIR/venv/bin/python" ] || python3 -m venv "$INSTALL_DIR/venv"
"$INSTALL_DIR/venv/bin/pip" install -q -i "$APT_MIRROR/pypi/simple/" -r "$INSTALL_DIR/requirements.txt"
log "Agent 已安装到 $INSTALL_DIR"

# ---------- 5. 配置文件（含令牌，仅 root 和 Agent 用户可读） ----------
cat > /etc/dmon-agent.env <<EOF
AGENT_MODE=host
SERVER_URL=$SERVER_URL
AGENT_TOKEN=$AGENT_TOKEN
HOST_NAME=$HOST_NAME
PYTHONUNBUFFERED=1
EOF
chown root:"$AGENT_USER" /etc/dmon-agent.env
chmod 640 /etc/dmon-agent.env

# ---------- 6. systemd 服务：开机自启、异常退出自动重启 ----------
cat > /etc/systemd/system/dmon-agent.service <<EOF
[Unit]
Description=Docker 监控平台 Agent（host 模式）
After=network-online.target docker.service
Wants=network-online.target docker.service

[Service]
User=$AGENT_USER
Group=docker
EnvironmentFile=/etc/dmon-agent.env
WorkingDirectory=$INSTALL_DIR
ExecStart=$INSTALL_DIR/venv/bin/python -m agent
Restart=always
RestartSec=5

[Install]
WantedBy=multi-user.target
EOF
systemctl daemon-reload
systemctl enable dmon-agent >/dev/null 2>&1
systemctl restart dmon-agent
sleep 3
systemctl --no-pager --lines=5 status dmon-agent || true
log "完成。查看日志：journalctl -u dmon-agent -f"
