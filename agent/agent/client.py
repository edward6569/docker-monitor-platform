"""与服务端的 WebSocket 通信：连接、握手、定时上报、断线自动重连。

通信协议（JSON 文本帧）：
  Agent → 服务端  {"type": "hello", "token", "host", "mode", "os"}        连接后第一帧，校验令牌
  服务端 → Agent  {"type": "hello_ack", "host_id"}                        握手成功
  Agent → 服务端  {"type": "metrics", "host", "ts", "metrics", "containers"} 每 REPORT_INTERVAL 秒一次
  服务端 → Agent  {"type": "command", ...}                                容器操作指令（12/21 实现）
令牌错误时服务端以关闭码 4401 断开连接。
"""
import asyncio
import json
import logging
import platform
import time

import websockets

log = logging.getLogger("agent.client")

# 重连退避：1, 2, 4 ... 最长 30 秒，避免服务端宕机时疯狂重连
RECONNECT_MIN = 1
RECONNECT_MAX = 30


class AgentClient:
    def __init__(self, cfg, build_payload):
        self.cfg = cfg
        # build_payload：同步函数，返回一次采集结果（含主机指标和容器列表）
        self.build_payload = build_payload

    def _hello(self) -> dict:
        return {
            "type": "hello",
            "token": self.cfg.token,
            "host": self.cfg.host_name,
            "mode": self.cfg.mode,
            "os": platform.platform(),
        }

    async def run_forever(self):
        delay = RECONNECT_MIN
        while True:
            try:
                async with websockets.connect(
                    self.cfg.server_url,
                    open_timeout=10,
                    ping_interval=20,   # 协议层心跳，及时发现半开连接
                    ping_timeout=20,
                    max_size=2**22,
                ) as ws:
                    await ws.send(json.dumps(self._hello()))
                    reply = json.loads(await asyncio.wait_for(ws.recv(), timeout=10))
                    if reply.get("type") != "hello_ack":
                        raise RuntimeError(f"握手失败：{reply}")
                    log.info("已连接服务端 %s，主机 ID=%s", self.cfg.server_url, reply.get("host_id"))
                    delay = RECONNECT_MIN
                    # 上报和接收并行；任一方出错（如连接断开）时 TaskGroup 会取消另一方
                    async with asyncio.TaskGroup() as tg:
                        tg.create_task(self._report_loop(ws))
                        tg.create_task(self._recv_loop(ws))
            except asyncio.CancelledError:
                raise
            except Exception as e:
                log.warning("连接断开或失败：%s；%s 秒后重连", _describe(e), delay)
            await asyncio.sleep(delay)
            delay = min(delay * 2, RECONNECT_MAX)

    async def _report_loop(self, ws):
        while True:
            started = time.monotonic()
            # 采集会阻塞（容器 stats 约 1~2 秒），放到线程里执行，不阻塞心跳
            payload = await asyncio.to_thread(self.build_payload)
            payload["type"] = "metrics"
            await ws.send(json.dumps(payload, ensure_ascii=False))
            await asyncio.sleep(max(0.0, self.cfg.interval - (time.monotonic() - started)))

    async def _recv_loop(self, ws):
        async for raw in ws:
            msg = json.loads(raw)
            if msg.get("type") == "command":
                # 指令执行（启停重启容器、取日志）按排期 12/21 实现
                log.info("收到指令（暂未实现）：%s", msg)


def _describe(e: Exception) -> str:
    """把 TaskGroup 抛出的 ExceptionGroup 展开成可读信息。"""
    if isinstance(e, ExceptionGroup):
        return "; ".join(_describe(x) for x in e.exceptions)
    return f"{type(e).__name__}: {e}"
