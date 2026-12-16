"""指标采集器：按 AGENT_MODE 选择 host 或 cgroup 采集实现。"""
from .cgroup import CgroupCollector
from .host import HostCollector


def create_collector(cfg):
    """根据配置创建主机级指标采集器。"""
    if cfg.mode == "cgroup":
        return CgroupCollector(cfg.cgroup_root)
    return HostCollector()
