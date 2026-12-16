"""用户管理（仅管理员）。"""
from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.auth import user_dict
from app.api.deps import require_admin
from app.core.security import hash_password
from app.core.timeutil import iso
from app.db.session import get_db
from app.models import User
from app.schemas import PasswordResetIn, UserCreateIn, UserUpdateIn
from app.services.audit import write_audit

router = APIRouter(prefix="/api/users", tags=["用户管理"])


def _get(db: Session, user_id: int) -> User:
    u = db.get(User, user_id)
    if u is None:
        raise HTTPException(404, "用户不存在")
    return u


def _active_admin_count(db: Session) -> int:
    return db.scalar(select(func.count()).select_from(User).where(User.role == "admin", User.is_active.is_(True)))


@router.get("")
def list_users(_: User = Depends(require_admin), db: Session = Depends(get_db)):
    return [{**user_dict(u), "created_at": iso(u.created_at)} for u in db.scalars(select(User).order_by(User.id))]


@router.post("", status_code=201)
def create_user(body: UserCreateIn, request: Request, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    if db.scalar(select(User).where(User.username == body.username)):
        raise HTTPException(409, "用户名已存在")
    u = User(username=body.username, password_hash=hash_password(body.password), role=body.role)
    db.add(u)
    db.flush()
    write_audit(db, request, admin.username, "user.create", target=u.username, detail=f"角色={u.role}")
    return user_dict(u)


@router.put("/{user_id}")
def update_user(user_id: int, body: UserUpdateIn, request: Request,
                admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    u = _get(db, user_id)
    # 防止把自己锁在门外：不能降级或禁用自己
    if u.id == admin.id and (body.role == "viewer" or body.is_active is False):
        raise HTTPException(400, "不能降级或禁用当前登录的管理员自己")
    changes = []
    if body.role is not None and body.role != u.role:
        changes.append(f"角色 {u.role}→{body.role}")
        u.role = body.role
    if body.is_active is not None and body.is_active != u.is_active:
        changes.append("启用" if body.is_active else "禁用")
        u.is_active = body.is_active
    if not changes:
        return user_dict(u)
    db.flush()
    # 系统至少保留一个可用的管理员
    if _active_admin_count(db) == 0:
        db.rollback()
        raise HTTPException(400, "至少要保留一个启用的管理员")
    write_audit(db, request, admin.username, "user.update", target=u.username, detail="，".join(changes))
    return user_dict(u)


@router.post("/{user_id}/reset-password")
def reset_password(user_id: int, body: PasswordResetIn, request: Request,
                   admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    u = _get(db, user_id)
    u.password_hash = hash_password(body.new_password)
    write_audit(db, request, admin.username, "user.reset_password", target=u.username)
    return {"ok": True}


@router.delete("/{user_id}")
def delete_user(user_id: int, request: Request, admin: User = Depends(require_admin), db: Session = Depends(get_db)):
    u = _get(db, user_id)
    if u.id == admin.id:
        raise HTTPException(400, "不能删除当前登录的管理员自己")
    name = u.username
    db.delete(u)
    db.flush()
    if _active_admin_count(db) == 0:
        db.rollback()
        raise HTTPException(400, "至少要保留一个启用的管理员")
    write_audit(db, request, admin.username, "user.delete", target=name)
    return {"ok": True}
