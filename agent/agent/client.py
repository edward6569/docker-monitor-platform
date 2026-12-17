"""与服务端的 WebSocket 通信：连接、握手、定时上报、断线自动重连。

通信协议（JSON 文本帧）：
  Agent → 服务端  {"type": "hello", "token", "host", "mode", "os"}        连接后第一帧，校验令牌
  服务端 → Agent  {"type": "hello_ack", "host_id"}                        握手成功
  Agent → 服务端  {"type": "metrics", "host", "ts", "metrics", "containers"} 每 REPORT_INTERVAL 秒一次
  服务端 → Agent  {"type": "command", "id", "action", "container", ...}    容器操作指令（白名单见 commands.py）
  Agent → 服务端  {"type": "command_result", "id", "ok", ...}              指令执行结果，id 与指令对应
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
    def __init__(self, cfg, build_payload, execute=None):
        self.cfg = cfg
        # build_payload：同步函数，返回一次采集结果（含主机指标和容器列表）
        self.build_payload = build_payload
        # execute：同步函数，执行一条指令并返回结果字典（见 commands.CommandExecutor.execute）
        self.execute = execute
        # 容器操作完成后置位，让上报循环立即上报一次，页面上的容器状态不用等到下一个 5 秒周期
        self._report_now = asyncio.Event()
        # 容器操作完成计数：采集期间若有操作完成，这次采集到的容器状态可能是操作前的旧状态，需要丢弃重采
        self._cmd_done_seq = 0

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
            # 先清除"立即上报"标记再采集：采集期间完成的操作会重新置位，保证下一轮能反映最新状态
            self._report_now.clear()
            seq = self._cmd_done_seq
            # 采集会阻塞（容器 stats 约 1~2 秒），放到线程里执行，不阻塞心跳
            payload = await asyncio.to_thread(self.build_payload)
            if seq != self._cmd_done_seq:
                # 12/17 踩坑：采集开始后才完成的启停操作，会被这份旧快照覆盖，页面上状态短暂"跳回去"
                log.info("采集期间有容器操作完成，丢弃这次可能过时的采集，立即重采")
                continue
            payload["type"] = "metrics"
            await ws.send(json.dumps(payload, ensure_ascii=False))
            try:
                await asyncio.wait_for(self._report_now.wait(), timeout=max(0.0, self.cfg.interval - (time.monotonic() - started)))
            except asyncio.TimeoutError:
                pass

    async def _recv_loop(self, ws):
        tasks = set()
        async for raw in ws:
            msg = json.loads(raw)
            if msg.get("type") == "command":
                # 每条指令单独一个任务：停止容器可能要等 10 秒，不能阻塞后续指令和日志查询
                t = asyncio.create_task(self._handle_command(ws, msg))
                tasks.add(t)
                t.add_done_callback(tasks.discard)

    async def _handle_command(self, ws, msg: dict):
        log.info("收到指令：%s %s", msg.get("action"), msg.get("container"))
        if self.execute is None:
            result = {"ok": False, "code": "unsupported", "error": "Agent 未启用指令执行"}
        else:
            # Docker SDK 是同步阻塞调用，放到线程里执行
            result = await asyncio.to_thread(self.execute, msg)
        try:
            await ws.send(json.dumps({"type": "command_result", "id": msg.get("id"), **result}, ensure_ascii=False))
        except Exception as e:  # 回传时连接已断开：服务端那边会因断线而结束等待
            log.warning("指令结果回传失败：%s", e)
        if result.get("ok") and msg.get("action") in ("start", "stop", "restart"):
            self._cmd_done_seq += 1
            self._report_now.set()


def _describe(e: Exception) -> str:
    """把 TaskGroup 抛出的 ExceptionGroup 展开成可读信息。"""
    if isinstance(e, ExceptionGroup):
        return "; ".join(_describe(x) for x in e.exceptions)
    return f"{type(e).__name__}: {e}"
