"""通过 Docker SDK 获取本机容器列表、状态和资源占用。"""
from concurrent.futures import ThreadPoolExecutor

import docker


class ContainerCollector:
    def __init__(self):
        # 读取 DOCKER_HOST 等环境变量，默认连接 unix:///var/run/docker.sock
        self.client = docker.from_env()

    @staticmethod
    def _calc_stats(stats: dict) -> dict:
        """按 docker stats 的算法计算 CPU% 和内存。"""
        cpu, pre = stats.get("cpu_stats", {}), stats.get("precpu_stats", {})
        cpu_delta = cpu.get("cpu_usage", {}).get("total_usage", 0) - pre.get("cpu_usage", {}).get("total_usage", 0)
        sys_delta = cpu.get("system_cpu_usage", 0) - pre.get("system_cpu_usage", 0)
        online = cpu.get("online_cpus") or 1
        cpu_percent = cpu_delta / sys_delta * online * 100 if sys_delta > 0 and cpu_delta >= 0 else 0.0

        mem = stats.get("memory_stats", {})
        usage = mem.get("usage", 0) - mem.get("stats", {}).get("inactive_file", 0)
        return {"cpu_percent": round(cpu_percent, 2), "mem_used": max(0, usage), "mem_limit": mem.get("limit", 0)}

    def _one(self, c) -> dict:
        info = {
            "id": c.short_id,
            "name": c.name,
            "image": c.image.tags[0] if c.image.tags else c.attrs["Config"]["Image"],
            "status": c.status,
        }
        if c.status == "running":
            try:
                # stream=False 会等待两次采样（约 1~2 秒），所以用线程池并发
                info.update(self._calc_stats(c.stats(stream=False)))
            except Exception as e:  # 容器在采样期间退出等情况
                info["error"] = str(e)
        return info

    def collect(self) -> list:
        containers = self.client.containers.list(all=True)
        with ThreadPoolExecutor(max_workers=8) as pool:
            return list(pool.map(self._one, containers))
