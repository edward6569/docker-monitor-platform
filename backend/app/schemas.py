"""请求体校验模型。"""
from typing import Literal

from pydantic import BaseModel, Field, field_validator

Role = Literal["admin", "viewer"]


def _check_password_bytes(v: str) -> str:
    # bcrypt 只处理前 72 字节，新版 bcrypt 对超长密码直接报错；中文每字 3 字节，按字节数限制
    if len(v.encode()) > 72:
        raise ValueError("密码不能超过 72 字节")
    return v


class LoginIn(BaseModel):
    username: str = Field(min_length=1, max_length=32)
    password: str = Field(min_length=1, max_length=72)


class PasswordChangeIn(BaseModel):
    old_password: str = Field(min_length=1, max_length=72)
    new_password: str = Field(min_length=6, max_length=72)

    @field_validator("new_password")
    @classmethod
    def check_new_password(cls, v: str) -> str:
        return _check_password_bytes(v)


class UserCreateIn(BaseModel):
    username: str = Field(min_length=3, max_length=32, pattern=r"^[A-Za-z0-9_.-]+$")
    password: str = Field(min_length=6, max_length=72)
    role: Role = "viewer"

    @field_validator("password")
    @classmethod
    def check_password(cls, v: str) -> str:
        return _check_password_bytes(v)


class UserUpdateIn(BaseModel):
    role: Role | None = None
    is_active: bool | None = None


class PasswordResetIn(BaseModel):
    new_password: str = Field(min_length=6, max_length=72)

    @field_validator("new_password")
    @classmethod
    def check_new_password(cls, v: str) -> str:
        return _check_password_bytes(v)
