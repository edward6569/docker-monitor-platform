"""host 模式采集：直接用 psutil 读 /proc，适用于物理机、虚拟机或 WSL2 里直接运行的 Agent。"""
import psutil


class HostCollector:
    def __init__(self):
        # psutil.cpu_percent(interval=None) 首次调用返回 0，先调用一次建立基线
        psutil.cpu_percent(interval=None)

    def collect(self) -> dict:
        mem = psutil.virtual_memory()
        disk = psutil.disk_usage("/")
        return {
            "cpu_percent": psutil.cpu_percent(interval=None),
            "cpu_limit_cores": float(psutil.cpu_count() or 1),
            "mem_used": mem.total - mem.available,
            "mem_limit": mem.total,
            "mem_percent": mem.percent,
            "disk_used": disk.used,
            "disk_total": disk.total,
            "disk_percent": disk.percent,
        }
