"""Agent 连接管理：记录每台主机当前的 WebSocket 连接，下发指令并等待执行结果。

指令下发是"请求—响应"模式套在 WebSocket 上：每条指令带唯一 id，Agent 回传的 command_result 带同一个 id，
这里用 id → Future 的字典把结果交还给正在等待的 REST 请求。
"""
import asyncio
import logging
import uuid

from fastapi import WebSocket

log = logging.getLogger(__name__)


class HostOfflineError(Exception):
    """主机不在线（没有 Agent 连接），无法下发指令。"""


class AgentHub:
    def __init__(self):
        self._conns: dict[int, WebSocket] = {}
        self._pending: dict[str, tuple[int, asyncio.Future]] = {}  # 指令 id → (主机 ID, 等待结果的 Future)

    async def connect(self, host_id: int, ws: WebSocket):
        """同一主机重复连接（如 Agent 重启而旧连接未及时断开）时，关闭旧连接，以新连接为准。"""
        old = self._conns.get(host_id)
        self._conns[host_id] = ws
        if old is not None:
            log.info("主机 %s 建立了新连接，关闭旧连接", host_id)
            try:
                await old.close(code=4409, reason="replaced")
            except Exception:
                pass

    def disconnect(self, host_id: int, ws: WebSocket) -> bool:
        """只有当前登记的就是这条连接时才移除；返回该主机是否已无连接。
        连接断开时，发往该主机、还在等结果的指令立即以"主机离线"结束，不必干等到超时。"""
        if self._conns.get(host_id) is ws:
            del self._conns[host_id]
            for cmd_id, (hid, fut) in list(self._pending.items()):
                if hid == host_id and not fut.done():
                    fut.set_exception(HostOfflineError("执行过程中主机断开连接"))
        return host_id not in self._conns

    def is_connected(self, host_id: int) -> bool:
        return host_id in self._conns

    async def call(self, host_id: int, action: str, container: str, timeout: float, **params) -> dict:
        """向主机下发一条指令并等待结果；超时抛 asyncio.TimeoutError，主机离线抛 HostOfflineError。"""
        ws = self._conns.get(host_id)
        if ws is None:
            raise HostOfflineError("主机不在线")
        cmd_id = uuid.uuid4().hex
        fut = asyncio.get_running_loop().create_future()
        self._pending[cmd_id] = (host_id, fut)
        try:
            await ws.send_json({"type": "command", "id": cmd_id, "action": action, "container": container, **params})
            return await asyncio.wait_for(fut, timeout=timeout)
        finally:
            self._pending.pop(cmd_id, None)

    def resolve(self, host_id: int, msg: dict):
        """收到 Agent 的 command_result：交给对应的等待者。只接受发给该主机的指令的结果，防止串号。"""
        entry = self._pending.get(str(msg.get("id")))
        if entry is None:
            log.info("收到无人等待的指令结果（可能已超时）：%s", msg.get("id"))
            return
        hid, fut = entry
        if hid == host_id and not fut.done():
            fut.set_result(msg)


hub = AgentHub()
