"""服务端下发指令的执行器：只允许 启动 / 停止 / 重启容器、获取日志 四种操作。

安全约束（需求明确要求"不执行任意命令"）：
  - 动作必须在 ACTIONS 白名单里，其余一律拒绝，代码中不存在执行 shell 或 docker exec 的路径；
  - 容器标识只接受容器 ID 或名称的字符集，防止注入奇怪的参数；
  - 所有操作都通过 Docker SDK 的固定 API 完成，参数（超时、日志行数）做上下限约束。

指令格式（服务端 → Agent）：{"type": "command", "id", "action", "container", "tail"?}
返回格式（Agent → 服务端）：{"type": "command_result", "id", "ok", "code"?, "error"?, "status"?, "logs"?, "truncated"?}
"""
import logging
import re

import docker
from docker.errors import APIError, NotFound

log = logging.getLogger("agent.commands")

ACTIONS = {"start", "stop", "restart", "logs"}
# Docker 容器 ID 为十六进制，名称允许字母数字和 _.-（与 Docker 自身的命名规则一致）
CONTAINER_RE = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9_.-]{0,127}$")
STOP_TIMEOUT = 10            # 停止/重启时等待容器优雅退出的秒数，超时后 Docker 会强制结束
TAIL_DEFAULT, TAIL_MAX = 200, 2000
LOG_MAX_BYTES = 512 * 1024   # 单次回传日志上限，防止超大日志撑爆 WebSocket 消息


def _fail(code: str, error: str) -> dict:
    return {"ok": False, "code": code, "error": error}


class CommandExecutor:
    def __init__(self, client: "docker.DockerClient | None"):
        self.client = client  # Docker 不可用时为 None，所有指令返回错误

    def execute(self, msg: dict) -> dict:
        """同步执行一条指令（调用方放到线程里运行），返回结果字典，不抛异常。"""
        action = msg.get("action")
        ref = str(msg.get("container") or "")
        if action not in ACTIONS:
            log.warning("拒绝不在白名单内的指令：%r", action)
            return _fail("forbidden", f"不支持的操作：{action}")
        if not CONTAINER_RE.match(ref):
            return _fail("bad_request", "容器标识不合法")
        if self.client is None:
            return _fail("docker_unavailable", "本机 Docker 不可用")

        try:
            c = self.client.containers.get(ref)
            if action == "logs":
                return self._logs(c, msg.get("tail"))
            if action == "start":
                c.start()
            elif action == "stop":
                c.stop(timeout=STOP_TIMEOUT)
            elif action == "restart":
                c.restart(timeout=STOP_TIMEOUT)
            c.reload()  # 取操作后的最新状态
            log.info("指令执行成功：%s %s → %s", action, c.name, c.status)
            return {"ok": True, "status": c.status, "name": c.name}
        except NotFound:
            return _fail("not_found", "容器不存在")
        except APIError as e:
            # Docker 返回的错误（如端口冲突导致启动失败），原样回传便于排查
            return _fail("docker_error", e.explanation or str(e))
        except Exception as e:  # 兜底：任何异常都要回传结果，不能让服务端一直等
            log.exception("执行指令出错")
            return _fail("error", f"{type(e).__name__}: {e}")

    @staticmethod
    def _logs(c, tail) -> dict:
        try:
            n = int(tail) if tail is not None else TAIL_DEFAULT
        except (TypeError, ValueError):
            n = TAIL_DEFAULT
        n = max(1, min(n, TAIL_MAX))
        raw = c.logs(tail=n, timestamps=True, stdout=True, stderr=True)
        truncated = len(raw) > LOG_MAX_BYTES
        if truncated:
            raw = raw[-LOG_MAX_BYTES:]  # 保留最新的部分
        return {"ok": True, "name": c.name, "logs": raw.decode("utf-8", errors="replace"), "truncated": truncated}
