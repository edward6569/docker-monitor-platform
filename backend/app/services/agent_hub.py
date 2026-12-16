"""Agent 连接管理：记录每台主机当前的 WebSocket 连接，供后续下发指令、判断在线使用。"""
import logging

from fastapi import WebSocket

log = logging.getLogger(__name__)


class AgentHub:
    def __init__(self):
        self._conns: dict[int, WebSocket] = {}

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
        """只有当前登记的就是这条连接时才移除；返回该主机是否已无连接。"""
        if self._conns.get(host_id) is ws:
            del self._conns[host_id]
        return host_id not in self._conns

    def is_connected(self, host_id: int) -> bool:
        return host_id in self._conns


hub = AgentHub()
