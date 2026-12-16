"""审计日志写入。"""
from fastapi import Request
from sqlalchemy.orm import Session

from app.models import AuditLog


def client_ip(request: Request) -> str | None:
    """经 Nginx 转发时真实 IP 在 X-Real-IP 头里（nginx.conf 中设置），直连时取对端地址。"""
    return request.headers.get("x-real-ip") or (request.client.host if request.client else None)


def write_audit(db: Session, request: Request, username: str, action: str,
                target: str | None = None, detail: str | None = None, success: bool = True):
    """写一条审计日志并立即提交。调用方的业务修改应在此之前已提交或一起提交。"""
    db.add(AuditLog(
        username=username[:32],
        action=action,
        target=(target or None) and target[:128],
        detail=(detail or None) and detail[:512],
        success=success,
        ip=client_ip(request),
    ))
    db.commit()
