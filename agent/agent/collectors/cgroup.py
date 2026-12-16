"""cgroup v2 模式采集。

模拟主机（sim-host）本身是一个容器，/proc 里看到的是宿主机（WSL2 虚拟机）的整体数据，
所以不能用 psutil，而要读本容器所在 cgroup 的统计文件，才能得到"这台主机"自己的资源占用。

在 cgroupns=private（Docker 在 cgroup v2 下的默认值）时，容器内 /sys/fs/cgroup 的根
就是本容器的 cgroup，其中 cpu.stat、memory.current 已包含所有子 cgroup（内层 dockerd 启动的
nginx、redis 等容器）的用量。
"""
import os
import time


class CgroupCollector:
    def __init__(self, root: str = "/sys/fs/cgroup"):
        self.root = root
        self._last_cpu = None  # 上一次采样：(usage_usec, 单调时钟纳秒)
        if not os.path.exists(os.path.join(root, "cgroup.controllers")):
            raise RuntimeError(f"{root} 不是 cgroup v2 挂载点，cgroup 模式不可用")

    # ---------- 文件读取工具 ----------
    def _read(self, name: str) -> str:
        with open(os.path.join(self.root, name)) as f:
            return f.read().strip()

    def _read_kv(self, name: str) -> dict:
        """读取 "键 值" 每行一对的文件，如 cpu.stat、memory.stat。"""
        result = {}
        for line in self._read(name).splitlines():
            key, value = line.split()
            result[key] = int(value)
        return result

    # ---------- CPU ----------
    def cpu_limit_cores(self) -> float:
        """由 cpu.max（格式 "quota period"）换算限额核数；quota 为 max 表示不限，取可见 CPU 数。"""
        quota, period = self._read("cpu.max").split()
        if quota == "max":
            return float(os.cpu_count() or 1)
        return int(quota) / int(period)

    def cpu_percent(self):
        """两次采样间 CPU 使用率（占配额的百分比）；首次调用只记录基线，返回 None。"""
        usage = self._read_kv("cpu.stat")["usage_usec"]
        now = time.monotonic_ns()
        last, self._last_cpu = self._last_cpu, (usage, now)
        if last is None:
            return None
        elapsed_us = (now - last[1]) / 1000
        if elapsed_us <= 0:
            return None
        percent = (usage - last[0]) / elapsed_us / self.cpu_limit_cores() * 100
        return round(max(0.0, min(100.0, percent)), 2)

    # ---------- 内存 ----------
    @staticmethod
    def _mem_total_bytes() -> int:
        with open("/proc/meminfo") as f:
            for line in f:
                if line.startswith("MemTotal:"):
                    return int(line.split()[1]) * 1024
        return 0

    def memory(self) -> dict:
        """内存用量 = memory.current − inactive_file（不计可回收的页缓存，与 docker stats 一致）。"""
        current = int(self._read("memory.current"))
        raw_max = self._read("memory.max")
        limit = self._mem_total_bytes() if raw_max == "max" else int(raw_max)
        inactive_file = self._read_kv("memory.stat").get("inactive_file", 0)
        used = max(0, current - inactive_file)
        return {
            "mem_used": used,
            "mem_limit": limit,
            "mem_percent": round(used / limit * 100, 2) if limit else None,
        }

    def collect(self) -> dict:
        return {
            "cpu_percent": self.cpu_percent(),
            "cpu_limit_cores": self.cpu_limit_cores(),
            **self.memory(),
        }


if __name__ == "__main__":
    # 调试入口：每秒打印一次 CPU/内存，便于在容器里直接观察
    c = CgroupCollector()
    c.cpu_percent()
    while True:
        time.sleep(1)
        print(c.collect(), flush=True)
