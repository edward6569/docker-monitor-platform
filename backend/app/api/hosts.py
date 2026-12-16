"""主机相关 REST 接口：登录用户（管理员、只读）均可查看。"""
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.timeutil import iso, utcnow
from app.db.session import get_db
from app.models import Host, Metric

router = APIRouter(prefix="/api/hosts", tags=["主机"], dependencies=[Depends(get_current_user)])


def _metric_dict(m: Metric | None) -> dict | None:
    if m is None:
        return None
    return {
        "ts": iso(m.ts),
        "cpu_percent": m.cpu_percent,
        "mem_used": m.mem_used,
        "mem_limit": m.mem_limit,
        "mem_percent": m.mem_percent,
        "disk_percent": m.disk_percent,
    }


def _latest_metric(db: Session, host_id: int) -> Metric | None:
    return db.scalar(select(Metric).where(Metric.host_id == host_id).order_by(Metric.ts.desc()).limit(1))


def _host_dict(db: Session, h: Host, with_containers: bool = False) -> dict:
    d = {
        "id": h.id,
        "name": h.name,
        "mode": h.mode,
        "os_info": h.os_info,
        "online": h.online,
        "last_seen": iso(h.last_seen),
        "cpu_cores": h.cpu_cores,
        "mem_total": h.mem_total,
        "container_count": len(h.containers or []),
        "latest": _metric_dict(_latest_metric(db, h.id)),
    }
    if with_containers:
        d["containers"] = h.containers or []
    return d


@router.get("")
def list_hosts(db: Session = Depends(get_db)):
    """主机列表（总览页卡片用），包含在线状态和最新一条指标。"""
    hosts = db.scalars(select(Host).order_by(Host.id)).all()
    return [_host_dict(db, h) for h in hosts]


@router.get("/{host_id}")
def get_host(host_id: int, db: Session = Depends(get_db)):
    """主机详情，包含容器列表快照。"""
    h = db.get(Host, host_id)
    if h is None:
        raise HTTPException(404, "主机不存在")
    return _host_dict(db, h, with_containers=True)


@router.get("/{host_id}/metrics")
def host_metrics(host_id: int, minutes: int = Query(60, ge=1, le=7 * 24 * 60), db: Session = Depends(get_db)):
    """历史指标：最近 minutes 分钟的数据点，按时间升序。"""
    if db.get(Host, host_id) is None:
        raise HTTPException(404, "主机不存在")
    since = utcnow() - timedelta(minutes=minutes)
    rows = db.scalars(
        select(Metric).where(Metric.host_id == host_id, Metric.ts >= since).order_by(Metric.ts)
    ).all()
    return [_metric_dict(m) for m in rows]
