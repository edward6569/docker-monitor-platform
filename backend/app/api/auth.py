"""登录、当前用户、修改自己的密码。"""
from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.security import create_token, hash_password, verify_password
from app.db.session import get_db
from app.models import User
from app.schemas import LoginIn, PasswordChangeIn
from app.services.audit import write_audit

router = APIRouter(prefix="/api/auth", tags=["认证"])


def user_dict(u: User) -> dict:
    return {"id": u.id, "username": u.username, "role": u.role, "is_active": u.is_active}


@router.post("/login")
def login(body: LoginIn, request: Request, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.username == body.username))
    ok = verify_password(body.password, user.password_hash if user else None)
    if not ok or not user.is_active:
        reason = "用户已禁用" if ok else "用户名或密码错误"
        write_audit(db, request, body.username, "login", detail=reason, success=False)
        # 对外统一提示，不暴露用户名是否存在
        raise HTTPException(401, "用户名或密码错误")
    token, expires = create_token(user.id, user.username, user.role)
    write_audit(db, request, user.username, "login")
    return {"access_token": token, "token_type": "bearer", "expires_in": expires, "user": user_dict(user)}


@router.get("/me")
def me(user: User = Depends(get_current_user)):
    return user_dict(user)


@router.post("/password")
def change_password(body: PasswordChangeIn, request: Request,
                    user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    if not verify_password(body.old_password, user.password_hash):
        write_audit(db, request, user.username, "password.change", detail="原密码错误", success=False)
        raise HTTPException(400, "原密码错误")
    user.password_hash = hash_password(body.new_password)
    write_audit(db, request, user.username, "password.change")  # 内部 commit 一并提交密码修改
    return {"ok": True}
