"""容器管理接口：
  GET  /api/containers                                     所有主机的容器（登录用户）
  POST /api/hosts/{host_id}/containers/{cid}/{action}      启动 / 停止 / 重启（仅管理员，写审计）
  GET  /api/hosts/{host_id}/containers/{cid}/logs?tail=N   查看日志（登录用户，属查询，不写审计）
操作经 WebSocket 下发给对应主机的 Agent 执行，等待结果后返回；Agent 端另有白名单校验（双重限制）。
"""
import asyncio
import logging
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Path, Query, Request
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user, require_admin
from app.core.timeutil import iso
from app.db.session import get_db
from app.models import Host, User
from app.services.agent_hub import HostOfflineError, hub
from app.services.audit import write_audit

log = logging.getLogger(__name__)
router = APIRouter(tags=["容器"])

# 停止/重启在 Agent 端最多等容器退出 10 秒，再留出余量
ACTION_TIMEOUT = 30
LOGS_TIMEOUT = 15
# 与 Agent 端一致：容器 ID 或名称的合法字符
CID = Path(pattern=r"^[a-zA-Z0-9][a-zA-Z0-9_.-]{0,127}$")
# Agent 返回的错误码 → HTTP 状态码
ERROR_STATUS = {"not_found": 404, "bad_request": 400, "forbidden": 403, "docker_unavailable": 503}


@router.get("/api/containers", dependencies=[Depends(get_current_user)])
def list_containers(db: Session = Depends(get_db)):
    """按主机分组返回容器快照（来自最近一次上报），主机按名称排序。"""
    hosts = db.scalars(select(Host).order_by(Host.name)).all()
    return [
        {"host_id": h.id, "host": h.name, "online": h.online, "last_seen": iso(h.last_seen), "containers": h.containers or []}
        for h in hosts
    ]


def _get_host(db: Session, host_id: int) -> Host:
    h = db.get(Host, host_id)
    if h is None:
        raise HTTPException(404, "主机不存在")
    return h


def _container_name(h: Host, cid: str) -> str:
    """审计里记录可读的"主机/容器名"；快照里找不到时退回容器 ID。"""
    for c in h.containers or []:
        if c.get("id") == cid or c.get("name") == cid:
            return c.get("name") or cid
    return cid


async def _call(host_id: int, action: str, cid: str, timeout: float, **params) -> dict:
    """下发指令，把各种失败统一转成 HTTP 错误；返回 Agent 的结果（可能 ok=False）。"""
    try:
        return await hub.call(host_id, action, cid, timeout=timeout, **params)
    except HostOfflineError as e:
        raise HTTPException(409, str(e))
    except asyncio.TimeoutError:
        raise HTTPException(504, f"Agent 在 {timeout} 秒内未返回结果")


@router.post("/api/hosts/{host_id}/containers/{cid}/{action}")
async def container_action(
    host_id: int,
    action: Literal["start", "stop", "restart"],
    request: Request,
    cid: str = CID,
    admin: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    h = _get_host(db, host_id)
    target = f"{h.name}/{_container_name(h, cid)}"
    try:
        res = await _call(host_id, action, cid, ACTION_TIMEOUT)
    except HTTPException as e:
        # 离线、超时也要留下审计记录：谁在什么时候尝试了什么操作
        write_audit(db, request, admin.username, f"container.{action}", target=target, detail=e.detail, success=False)
        raise
    ok = bool(res.get("ok"))
    write_audit(db, request, admin.username, f"container.{action}", target=target,
                detail=None if ok else res.get("error"), success=ok)
    if not ok:
        raise HTTPException(ERROR_STATUS.get(res.get("code"), 502), res.get("error") or "操作失败")
    return {"ok": True, "status": res.get("status"), "name": res.get("name")}


@router.get("/api/hosts/{host_id}/containers/{cid}/logs", dependencies=[Depends(get_current_user)])
async def container_logs(
    host_id: int,
    cid: str = CID,
    tail: int = Query(200, ge=1, le=2000),
    db: Session = Depends(get_db),
):
    _get_host(db, host_id)
    res = await _call(host_id, "logs", cid, LOGS_TIMEOUT, tail=tail)
    if not res.get("ok"):
        raise HTTPException(ERROR_STATUS.get(res.get("code"), 502), res.get("error") or "获取日志失败")
    return {"name": res.get("name"), "logs": res.get("logs", ""), "truncated": bool(res.get("truncated"))}
