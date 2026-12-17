"""Agent 入口：python -m agent

设置了 SERVER_URL 时通过 WebSocket 上报服务端；未设置时只把指标以 JSON 行打印到标准输出（调试用）。
"""
import asyncio
import json
import logging
import time

from .client import AgentClient
from .collectors import create_collector
from .commands import CommandExecutor
from .config import load_config
from .containers import ContainerCollector

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
log = logging.getLogger("agent")


def main():
    cfg = load_config()
    log.info("Agent 启动：主机=%s 模式=%s 间隔=%ss", cfg.host_name, cfg.mode, cfg.interval)

    collector = create_collector(cfg)
    try:
        containers = ContainerCollector()
    except Exception as e:
        log.error("连接 Docker 失败，容器信息不可用：%s", e)
        containers = None

    def build_payload() -> dict:
        """采集一次：主机级指标 + 容器列表。"""
        payload = {"host": cfg.host_name, "ts": int(time.time()), "metrics": collector.collect()}
        if containers:
            try:
                payload["containers"] = containers.collect()
            except Exception as e:
                log.error("采集容器信息失败：%s", e)
        return payload

    if cfg.server_url:
        executor = CommandExecutor(containers.client if containers else None)
        asyncio.run(AgentClient(cfg, build_payload, executor.execute).run_forever())
        return

    # 调试模式：本地打印
    while True:
        started = time.monotonic()
        print(json.dumps(build_payload(), ensure_ascii=False), flush=True)
        time.sleep(max(0.0, cfg.interval - (time.monotonic() - started)))


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        log.info("Agent 退出")
