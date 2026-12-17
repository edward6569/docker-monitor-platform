"""主机与指标的数据库操作（同步函数，在异步接口中通过线程池调用）。"""
import logging
from datetime import timedelta

from sqlalchemy import select, update

from app.core.config import settings
from app.core.timeutil import from_unix, utcnow
from app.db.session import SessionLocal
from app.models import Host, Metric

log = logging.getLogger(__name__)


def register_host(hello: dict) -> int:
    """按主机名注册或更新主机，标记在线，返回主机 ID。"""
    with SessionLocal() as db:
        host = db.scalar(select(Host).where(Host.name == hello["host"]))
        if host is None:
            host = Host(name=hello["host"], mode=hello.get("mode", "host"))
            db.add(host)
            log.info("新主机注册：%s", hello["host"])
        host.mode = hello.get("mode", host.mode)
        host.os_info = (hello.get("os") or "")[:255]
        host.online = True
        host.last_seen = utcnow()
        db.commit()
        return host.id


def save_metrics(host_id: int, msg: dict):
    """保存一次上报：插入指标记录，并更新主机的最近上报时间、配额和容器快照。"""
    m = msg.get("metrics") or {}
    with SessionLocal() as db:
        db.add(Metric(
            host_id=host_id,
            ts=from_unix(msg.get("ts") or utcnow().timestamp()),
            cpu_percent=m.get("cpu_percent"),
            mem_used=m.get("mem_used"),
            mem_limit=m.get("mem_limit"),
            mem_percent=m.get("mem_percent"),
            disk_percent=m.get("disk_percent"),
        ))
        values = {"online": True, "last_seen": utcnow(), "cpu_cores": m.get("cpu_limit_cores"), "mem_total": m.get("mem_limit")}
        if "containers" in msg:
            values["containers"] = msg["containers"]
        db.execute(update(Host).where(Host.id == host_id).values(**values))
        db.commit()


def mark_offline(host_id: int):
    with SessionLocal() as db:
        db.execute(update(Host).where(Host.id == host_id).values(online=False))
        db.commit()


def mark_all_offline():
    """服务端启动时所有 Agent 连接都已不存在，先全部置为离线，等 Agent 重连后再恢复。"""
    with SessionLocal() as db:
        db.execute(update(Host).values(online=False))
        db.commit()


def check_offline() -> list[tuple[int, str]]:
    """定时任务：超过 offline_after_seconds 未上报的主机判定离线（兜底处理半开连接、Agent 卡死等情况）。
    返回本次被判定离线的 (主机 ID, 主机名)，供调用方推送给浏览器。"""
    deadline = utcnow() - timedelta(seconds=settings.offline_after_seconds)
    with SessionLocal() as db:
        rows = db.execute(select(Host.id, Host.name).where(Host.online.is_(True), Host.last_seen < deadline)).all()
        if rows:
            ids = [r.id for r in rows]
            db.execute(update(Host).where(Host.id.in_(ids)).values(online=False))
            db.commit()
            log.warning("主机超时未上报，判定离线：%s", ", ".join(r.name for r in rows))
        return [(r.id, r.name) for r in rows]
