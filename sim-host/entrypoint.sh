#!/bin/sh
# 模拟主机启动脚本：
#   1. 后台启动内层 dockerd（复用 dind 官方入口，它会处理 cgroup v2 嵌套）
#   2. 等待 dockerd 就绪
#   3. 拉起 nginx、redis 两个测试容器（已存在则直接启动）
#   4. 前台运行 Agent，作为容器主进程
set -e

# 清理上次运行残留的 pid 文件（12/16 踩坑）：docker stop/start 会保留容器可写层，
# 旧的 containerd.pid 若恰好与本次某个进程 PID 相同，dockerd 会误以为 containerd 仍在运行而一直等待
rm -f /var/run/docker.pid /var/run/docker/containerd/containerd.pid

# 内层 dockerd 拉镜像走国内加速（REGISTRY_MIRRORS 空格分隔，可多个）；
# 加速站全部失败时 dockerd 会自动回退到 Docker Hub 官方
mirror_args=""
for m in $REGISTRY_MIRRORS; do
    mirror_args="$mirror_args --registry-mirror=$m"
done
echo "[sim-host] 镜像加速：${REGISTRY_MIRRORS:-无}"
# shellcheck disable=SC2086  # 需要按空格拆分成多个参数
dockerd-entrypoint.sh dockerd $mirror_args >/var/log/dockerd.log 2>&1 &

echo "[sim-host] 等待 dockerd 就绪..."
i=0
# docker info 在 dockerd 卡住时会一直阻塞，必须加超时，否则下面的 60 秒超时判断永远走不到
until timeout 5 docker info >/dev/null 2>&1; do
    i=$((i + 1))
    if [ "$i" -gt 60 ]; then
        echo "[sim-host] dockerd 60 秒内未就绪，日志如下："
        cat /var/log/dockerd.log
        exit 1
    fi
    sleep 1
done
echo "[sim-host] dockerd 已就绪"

# 启动测试容器：存在则 start，不存在则 run（镜像缓存在 /var/lib/docker 卷里，重启不必重拉）
# 注意：函数以 "start_container ... || echo" 形式调用时 set -e 在函数内失效，
# 所以每一步都必须显式判断返回值，否则失败也会打印"已启动"（12/16 踩坑）
start_container() {
    name="$1"; image="$2"
    if docker inspect "$name" >/dev/null 2>&1 && docker start "$name" >/dev/null; then
        echo "[sim-host] 测试容器 $name 已存在，已启动"
        return 0
    fi
    # 拉取镜像可能因网络抖动失败（如 registry 返回 EOF），最多重试 5 次
    n=1
    while [ "$n" -le 5 ]; do
        docker rm -f "$name" >/dev/null 2>&1 || true
        if docker run -d --name "$name" --restart unless-stopped "$image" >/dev/null; then
            echo "[sim-host] 测试容器 $name ($image) 已启动"
            return 0
        fi
        echo "[sim-host] 第 $n 次启动 $name 失败，10 秒后重试"
        n=$((n + 1))
        sleep 10
    done
    echo "[sim-host] 测试容器 $name 启动失败，已放弃"
    return 1
}
# 拉取失败（如网络问题）不应让整台模拟主机退出，Agent 仍要运行
start_container nginx nginx:alpine || true
start_container redis redis:alpine || true

exec /opt/agent-venv/bin/python -m agent
