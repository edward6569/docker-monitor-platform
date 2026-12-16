"""Agent 配置：全部来自环境变量，便于在容器和裸机上统一部署。"""
import os
import socket
from dataclasses import dataclass


@dataclass(frozen=True)
class Config:
    mode: str              # 采集模式：host（psutil 读 /proc）或 cgroup（读 /sys/fs/cgroup）
    server_url: str        # 服务端 WebSocket 地址，为空时只在本地打印指标（调试用）
    token: str             # 接入令牌
    host_name: str         # 主机显示名
    interval: float        # 上报间隔（秒）
    cgroup_root: str       # cgroup v2 挂载点


def load_config() -> Config:
    mode = os.getenv("AGENT_MODE", "host").strip().lower()
    if mode not in ("host", "cgroup"):
        raise ValueError(f"AGENT_MODE 只能是 host 或 cgroup，当前为: {mode}")
    return Config(
        mode=mode,
        server_url=os.getenv("SERVER_URL", "").strip(),
        token=os.getenv("AGENT_TOKEN", ""),
        host_name=os.getenv("HOST_NAME") or socket.gethostname(),
        interval=float(os.getenv("REPORT_INTERVAL", "5")),
        cgroup_root=os.getenv("CGROUP_ROOT", "/sys/fs/cgroup"),
    )
