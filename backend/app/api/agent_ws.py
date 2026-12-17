"""Agent 接入的 WebSocket 端点：/ws/agent"""
import asyncio
import logging
import secrets

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from starlette.concurrency import run_in_threadpool

from app.core.config import settings
from app.services import host_service
from app.core.timeutil import from_unix, iso, utcnow
from app.services.agent_hub import hub
from app.services.live_hub import live

log = logging.getLogger(__name__)
router = APIRouter()


@router.websocket("/ws/agent")
async def agent_ws(ws: WebSocket):
    await ws.accept()
    peer = f"{ws.client.host}:{ws.client.port}" if ws.client else "?"

    # 1. 握手：第一帧必须是 hello 且令牌正确，10 秒内不发视为非法连接
    try:
        hello = await asyncio.wait_for(ws.receive_json(), timeout=10)
    except Exception:
        await ws.close(code=4400, reason="hello required")
        return
    token = str(hello.get("token", ""))
    # compare_digest 做常量时间比较，防止时序攻击猜测令牌
    if hello.get("type") != "hello" or not hello.get("host") or not secrets.compare_digest(token, settings.agent_token):
        log.warning("Agent 认证失败：来源=%s 主机=%s", peer, hello.get("host"))
        await ws.close(code=4401, reason="invalid token")
        return

    host_id = await run_in_threadpool(host_service.register_host, hello)
    await hub.connect(host_id, ws)
    await ws.send_json({"type": "hello_ack", "host_id": host_id})
    log.info("Agent 已接入：%s（ID=%s，来源=%s）", hello["host"], host_id, peer)
    name = hello["host"]
    await live.broadcast({"type": "host_status", "host_id": host_id, "host": name, "online": True, "last_seen": iso(utcnow())})

    # 2. 循环接收上报
    try:
        while True:
            msg = await ws.receive_json()
            if msg.get("type") == "metrics":
                await run_in_threadpool(host_service.save_metrics, host_id, msg)
                # 入库成功后立即推送给浏览器（不再经过数据库查询）
                await live.broadcast({
                    "type": "metrics",
                    "host_id": host_id,
                    "host": name,
                    "ts": iso(from_unix(msg["ts"])) if msg.get("ts") else iso(utcnow()),
                    "metrics": msg.get("metrics") or {},
                    "containers": msg.get("containers"),
                })
            elif msg.get("type") == "command_result":
                hub.resolve(host_id, msg)
    except WebSocketDisconnect:
        pass
    except Exception:
        log.exception("处理 Agent %s 消息出错", hello["host"])
    finally:
        # 3. 断开：若该主机已没有其他连接，立即标记离线
        if hub.disconnect(host_id, ws):
            await run_in_threadpool(host_service.mark_offline, host_id)
            log.info("Agent 已断开：%s，标记离线", hello["host"])
            await live.broadcast({"type": "host_status", "host_id": host_id, "host": hello["host"], "online": False, "last_seen": None})
