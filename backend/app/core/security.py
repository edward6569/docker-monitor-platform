"""密码哈希与 JWT 令牌。"""
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt

from app.core.config import settings

ALGORITHM = "HS256"

# 用户不存在时也做一次哈希校验，使"用户不存在"和"密码错误"的响应耗时一致，防止通过耗时枚举用户名
_DUMMY_HASH = bcrypt.hashpw(b"dummy-password", bcrypt.gensalt()).decode()


def hash_password(password: str) -> str:
    # bcrypt 只使用前 72 字节，bcrypt 4.1+ 对超长密码直接报错，所以接口层已限制密码最多 72 字节
    return bcrypt.hashpw(password.encode(), bcrypt.gensalt()).decode()


def verify_password(password: str, password_hash: str | None) -> bool:
    try:
        return bcrypt.checkpw(password.encode(), (password_hash or _DUMMY_HASH).encode()) and password_hash is not None
    except ValueError:
        return False


def create_token(user_id: int, username: str, role: str) -> tuple[str, int]:
    """签发访问令牌，返回 (令牌, 有效秒数)。"""
    expires = settings.jwt_expire_minutes * 60
    now = datetime.now(timezone.utc)
    payload = {"sub": str(user_id), "name": username, "role": role, "iat": now, "exp": now + timedelta(seconds=expires)}
    return jwt.encode(payload, settings.jwt_secret, algorithm=ALGORITHM), expires


def decode_token(token: str) -> dict:
    """校验签名和过期时间，失败抛出 jwt.InvalidTokenError。"""
    return jwt.decode(token, settings.jwt_secret, algorithms=[ALGORITHM])
