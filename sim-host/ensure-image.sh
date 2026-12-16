#!/bin/sh
# 确保本机 Docker 里有指定镜像（模拟主机和主机 1 共用，POSIX sh 写法，Alpine/Ubuntu 都能跑）
#   用法：ensure-image.sh <镜像>，例如 ensure-image.sh redis:alpine
#   顺序：本地已有 → 直接返回；离线包存在 → docker load；否则限时拉取，失败重试
# 背景（12/16 踩坑）：公共加速站时好时坏，docker pull 卡住时没有超时，曾经一个镜像拉了 9 分钟还没完
# 环境变量：
#   IMAGE_BUNDLE_DIR  离线包目录，默认 /images；文件名为镜像名把 / 和 : 换成 _ 再加 .tar.gz，如 redis_alpine.tar.gz
#   PULL_TIMEOUT      单次拉取超时秒数，默认 120
#   PULL_RETRIES      拉取次数，默认 3
image="$1"
[ -n "$image" ] || { echo "用法：$0 <镜像>"; exit 2; }
dir="${IMAGE_BUNDLE_DIR:-/images}"
to="${PULL_TIMEOUT:-120}"
tries="${PULL_RETRIES:-3}"

if docker image inspect "$image" >/dev/null 2>&1; then
    exit 0
fi

bundle="$dir/$(echo "$image" | tr '/:' '__').tar.gz"
if [ -f "$bundle" ]; then
    if docker load -i "$bundle" >/dev/null && docker image inspect "$image" >/dev/null 2>&1; then
        echo "[ensure-image] 已从离线包加载 $image"
        exit 0
    fi
    echo "[ensure-image] 离线包 $bundle 加载失败，改为联网拉取"
fi

n=1
while [ "$n" -le "$tries" ]; do
    # timeout 结束 docker 客户端后，dockerd 会取消这次拉取；下次重试时重新从第一个加速站开始。
    # 注意（12/16 踩坑）：docker 客户端被 timeout 发 SIGTERM 结束时退出码可能是 0，
    # 不能只看退出码，必须再确认镜像确实在本地了
    timeout "$to" docker pull -q "$image" >/dev/null 2>&1
    if docker image inspect "$image" >/dev/null 2>&1; then
        echo "[ensure-image] 已联网拉取 $image"
        exit 0
    fi
    echo "[ensure-image] 第 $n/$tries 次拉取 $image 失败或超过 ${to} 秒"
    n=$((n + 1))
    [ "$n" -le "$tries" ] && sleep 5
done
echo "[ensure-image] $image 获取失败，已放弃"
exit 1
