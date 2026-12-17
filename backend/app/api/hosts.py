"""主机相关 REST 接口：登录用户（管理员、只读）均可查看。"""
from datetime import timedelta

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import func, select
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


# 上报间隔 5 秒：7 天约 12 万个点，全部返回给浏览器既慢又没必要（屏幕也就上千像素宽）
REPORT_INTERVAL = 5


@router.get("/{host_id}/metrics")
def host_metrics(
    host_id: int,
    minutes: int = Query(60, ge=1, le=7 * 24 * 60),
    points: int = Query(600, ge=10, le=5000, description="最多返回的点数，超过时按时间分桶求平均"),
    db: Session = Depends(get_db),
):
    """历史指标：最近 minutes 分钟的数据，按时间升序。

    预计点数不超过 points 时返回原始数据；否则在数据库里按固定时长分桶，每桶取平均值，
    时间取桶内最早一条的时间。返回中的 bucket_seconds 表示每个点代表的时长（原始数据为 0）。
    """
    if db.get(Host, host_id) is None:
        raise HTTPException(404, "主机不存在")
    since = utcnow() - timedelta(minutes=minutes)
    cond = (Metric.host_id == host_id, Metric.ts >= since)

    bucket = -(-minutes * 60 // points)  # 向上取整：每桶秒数
    if bucket <= REPORT_INTERVAL:
        rows = db.scalars(select(Metric).where(*cond).order_by(Metric.ts)).all()
        return {"bucket_seconds": 0, "items": [_metric_dict(m) for m in rows]}

    # UNIX_TIMESTAMP 会按会话时区换算 naive 时间，但对所有行是同一个固定偏移，不影响分桶，只用作分组键
    key = func.floor(func.unix_timestamp(Metric.ts) / bucket).label("k")
    stmt = (
        select(
            func.min(Metric.ts).label("ts"),
            func.avg(Metric.cpu_percent).label("cpu_percent"),
            func.avg(Metric.mem_used).label("mem_used"),
            func.max(Metric.mem_limit).label("mem_limit"),
            func.avg(Metric.mem_percent).label("mem_percent"),
            func.avg(Metric.disk_percent).label("disk_percent"),
        )
        .where(*cond)
        .group_by(key)
        .order_by(key)
    )
    r2 = lambda v: None if v is None else round(float(v), 2)  # noqa: E731
    items = [
        {
            "ts": iso(r.ts),
            "cpu_percent": r2(r.cpu_percent),
            "mem_used": None if r.mem_used is None else int(r.mem_used),
            "mem_limit": r.mem_limit,
            "mem_percent": r2(r.mem_percent),
            "disk_percent": r2(r.disk_percent),
        }
        for r in db.execute(stmt)
    ]
    return {"bucket_seconds": bucket, "items": items}
