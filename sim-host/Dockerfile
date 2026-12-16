# 模拟主机：Docker-in-Docker + cgroup 模式 Agent + stress-ng
# 构建上下文为仓库根目录（需要复制 agent/ 代码）
FROM docker:27-dind

# 可选镜像加速，例如 --build-arg APK_MIRROR=https://mirrors.aliyun.com
ARG APK_MIRROR=
ARG PIP_INDEX_URL=https://pypi.org/simple

RUN if [ -n "$APK_MIRROR" ]; then \
        sed -i "s#https\?://dl-cdn.alpinelinux.org#${APK_MIRROR}#g" /etc/apk/repositories; \
    fi \
 && apk add --no-cache python3 stress-ng tzdata

# Agent 依赖装在独立虚拟环境，避免与 Alpine 系统包冲突（PEP 668）
COPY agent/requirements.txt /opt/agent/requirements.txt
RUN python3 -m venv /opt/agent-venv \
 && /opt/agent-venv/bin/pip install --no-cache-dir -i "$PIP_INDEX_URL" -r /opt/agent/requirements.txt

COPY agent/ /opt/agent/
COPY sim-host/entrypoint.sh /usr/local/bin/sim-entrypoint.sh
# 兜底：去掉 Windows 换行符，防止脚本在 Linux 下无法执行
RUN sed -i 's/\r$//' /usr/local/bin/sim-entrypoint.sh && chmod +x /usr/local/bin/sim-entrypoint.sh

# TZ 让日志显示北京时间（需要 tzdata）；指标时间戳本身是 Unix 时间，不受时区影响
ENV TZ=Asia/Shanghai \
    AGENT_MODE=cgroup \
    PYTHONPATH=/opt/agent \
    PYTHONUNBUFFERED=1 \
    DOCKER_TLS_CERTDIR=""

ENTRYPOINT ["/usr/local/bin/sim-entrypoint.sh"]
