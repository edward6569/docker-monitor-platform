"""审计日志查询（登录用户均可查看，日志只增不改，不提供修改和删除接口）。"""
from datetime import datetime

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.timeutil import iso
from app.db.session import get_db
from app.models import AuditLog, User

router = APIRouter(prefix="/api/audit", tags=["审计日志"])


@router.get("")
def list_audit(
    page: int = Query(1, ge=1),
    size: int = Query(20, ge=1, le=100),
    username: str | None = None,
    action: str | None = Query(None, description="操作类型前缀，如 user 匹配 user.create/user.delete"),
    success: bool | None = None,
    start: datetime | None = Query(None, description="开始时间（UTC）"),
    end: datetime | None = Query(None, description="结束时间（UTC）"),
    _: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    conds = []
    if username:
        conds.append(AuditLog.username == username)
    if action:
        conds.append(AuditLog.action.startswith(action))
    if success is not None:
        conds.append(AuditLog.success.is_(success))
    if start:
        conds.append(AuditLog.ts >= start.replace(tzinfo=None))
    if end:
        conds.append(AuditLog.ts <= end.replace(tzinfo=None))
    total = db.scalar(select(func.count()).select_from(AuditLog).where(*conds))
    rows = db.scalars(
        select(AuditLog).where(*conds).order_by(AuditLog.id.desc()).offset((page - 1) * size).limit(size)
    ).all()
    items = [{
        "id": r.id, "ts": iso(r.ts), "username": r.username, "action": r.action,
        "target": r.target, "detail": r.detail, "success": r.success, "ip": r.ip,
    } for r in rows]
    return {"total": total, "items": items}
