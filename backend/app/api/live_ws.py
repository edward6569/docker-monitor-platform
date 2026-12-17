"""浏览器实时推送端点：/ws/live?token=<JWT>

浏览器的 WebSocket API 不能自定义请求头，所以令牌放在查询参数里。
校验规则与 REST 接口一致（签名、过期、用户存在且启用），失败以 4401 关闭；
连接期间每 60 秒复查一次，令牌过期或用户被禁用/删除后主动断开。
"""
import asyncio
import logging
import time

import jwt
from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from starlette.concurrency import run_in_threadpool

from app.core.security import decode_token
from app.db.session import SessionLocal
from app.models import User
from app.services.live_hub import live

log = logging.getLogger(__name__)
router = APIRouter()

RECHECK_SECONDS = 60


def _check(token: str) -> tuple[str, float] | None:
    """校验令牌和用户状态，通过时返回 (用户名, 令牌过期的 Unix 时间)。"""
    try:
        payload = decode_token(token)
        user_id = int(payload["sub"])
    except (jwt.InvalidTokenError, KeyError, ValueError):
        return None
    with SessionLocal() as db:
        user = db.get(User, user_id)
        if user is None or not user.is_active:
            return None
        return user.username, float(payload["exp"])


@router.websocket("/ws/live")
async def live_ws(ws: WebSocket, token: str = ""):
    await ws.accept()
    info = await run_in_threadpool(_check, token)
    if info is None:
        await ws.close(code=4401, reason="unauthorized")
        return
    username, exp = info
    live.add(ws)
    log.info("浏览器已连接实时推送：%s（共 %d）", username, live.count)
    try:
        while True:
            # 浏览器不需要发消息（前端会定期发 ping 保活），这里主要用于感知断开和定期复查权限
            try:
                await asyncio.wait_for(ws.receive_text(), timeout=RECHECK_SECONDS)
            except asyncio.TimeoutError:
                pass
            if time.time() >= exp or await run_in_threadpool(_check, token) is None:
                await ws.close(code=4401, reason="token expired or user disabled")
                break
    except WebSocketDisconnect:
        pass
    finally:
        live.remove(ws)
        log.info("浏览器断开实时推送：%s（剩余 %d）", username, live.count)
