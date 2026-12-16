"""Agent 入口：python -m agent

当前阶段（12/16）：定时采集并以 JSON 行打印到标准输出，用于验证 sim-host。
WebSocket 上报、断线重连、指令执行在后续阶段实现。
"""
import json
import logging
import time

from .collectors import create_collector
from .config import load_config
from .containers import ContainerCollector

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
log = logging.getLogger("agent")


def main():
    cfg = load_config()
    log.info("Agent 启动：主机=%s 模式=%s 间隔=%ss", cfg.host_name, cfg.mode, cfg.interval)
    if cfg.server_url:
        log.warning("WebSocket 上报尚未实现，仅本地打印指标（SERVER_URL=%s）", cfg.server_url)

    collector = create_collector(cfg)
    try:
        containers = ContainerCollector()
    except Exception as e:
        log.error("连接 Docker 失败，容器信息不可用：%s", e)
        containers = None

    while True:
        started = time.monotonic()
        payload = {"host": cfg.host_name, "ts": int(time.time()), "metrics": collector.collect()}
        if containers:
            try:
                payload["containers"] = containers.collect()
            except Exception as e:
                log.error("采集容器信息失败：%s", e)
        print(json.dumps(payload, ensure_ascii=False), flush=True)
        # 扣除采集耗时，尽量保持固定间隔
        time.sleep(max(0.0, cfg.interval - (time.monotonic() - started)))


if __name__ == "__main__":
    main()
