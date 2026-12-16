"""健康检查接口：用于部署后快速确认服务和数据库是否可用。"""
from fastapi import APIRouter
from sqlalchemy import text

from app.db.session import engine

router = APIRouter(prefix="/api", tags=["健康检查"])


@router.get("/health")
def health():
    return {"status": "ok"}


@router.get("/health/db")
def health_db():
    """尝试执行 SELECT 1；数据库不可用时返回错误信息而不是 500。"""
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return {"database": "ok"}
    except Exception as e:
        return {"database": "error", "detail": str(e)[:200]}
