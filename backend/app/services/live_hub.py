"""浏览器实时推送：管理所有浏览器的 WebSocket 连接，把最新指标和主机上下线广播出去。

消息格式（服务端 → 浏览器，JSON）：
  {"type": "metrics", "host_id", "host", "ts", "metrics": {...}, "containers": [...]}
  {"type": "host_status", "host_id", "host", "online": true/false, "last_seen"}
所有调用都在事件循环线程里进行（Agent 接入端点、异步定时任务），不需要额外加锁。
"""
import asyncio
import logging

from fastapi import WebSocket

log = logging.getLogger(__name__)

# 单个浏览器发送超时：网络很差的客户端不能拖慢对其他人的推送
SEND_TIMEOUT = 5


class LiveHub:
    def __init__(self):
        self._clients: set[WebSocket] = set()

    def add(self, ws: WebSocket):
        self._clients.add(ws)

    def remove(self, ws: WebSocket):
        self._clients.discard(ws)

    @property
    def count(self) -> int:
        return len(self._clients)

    async def _send(self, ws: WebSocket, msg: dict) -> bool:
        try:
            await asyncio.wait_for(ws.send_json(msg), timeout=SEND_TIMEOUT)
            return True
        except Exception:
            return False

    async def broadcast(self, msg: dict):
        """并发发送给所有浏览器；发送失败或超时的连接直接移除（浏览器端会自动重连）。"""
        if not self._clients:
            return
        clients = list(self._clients)
        results = await asyncio.gather(*(self._send(ws, msg) for ws in clients))
        for ws, ok in zip(clients, results):
            if not ok:
                self._clients.discard(ws)
                log.info("浏览器推送失败，移除连接（剩余 %d）", len(self._clients))


live = LiveHub()
