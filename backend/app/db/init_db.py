"""启动时建表。表结构简单且只有本项目使用，直接用 create_all，不引入 Alembic 迁移。"""
import logging
import time

from sqlalchemy import func, select
from sqlalchemy.exc import OperationalError

from app import models  # noqa: F401  导入后模型才会注册到 Base.metadata
from app.core.config import settings
from app.core.security import hash_password
from app.db.session import Base, SessionLocal, engine

log = logging.getLogger(__name__)


def seed_users():
    """用户表为空时创建初始账号 admin（管理员）和 viewer（只读）。
    只在表为空时创建：管理员之后删除 viewer，重启也不会被重新创建。"""
    with SessionLocal() as db:
        if db.scalar(select(func.count()).select_from(models.User)):
            return
        db.add_all([
            models.User(username="admin", password_hash=hash_password(settings.admin_password), role="admin"),
            models.User(username="viewer", password_hash=hash_password(settings.viewer_password), role="viewer"),
        ])
        db.commit()
        log.info("已创建初始账号 admin（管理员）、viewer（只读），密码见 ADMIN_PASSWORD / VIEWER_PASSWORD")


def init_db(retries: int = 30, interval: float = 2):
    """MySQL 刚启动时可能还连不上，重试一段时间。"""
    for i in range(1, retries + 1):
        try:
            Base.metadata.create_all(engine)
            log.info("数据库表已就绪")
            return
        except OperationalError as e:
            log.warning("连接数据库失败（第 %d 次）：%s", i, e.orig)
            time.sleep(interval)
    raise RuntimeError("数据库始终无法连接，服务退出")
