"""浏览器实时推送与历史指标接口的回归验证（经 Nginx 8080 入口，顺带验证 /ws 转发）。

用法（需要 websockets 库，后端虚拟环境里已有）：
    backend/.venv/Scripts/python scripts/verify-live.py [--base http://127.0.0.1:8080] [--skip-docker]
--skip-docker：跳过停启 host-3 的上下线推送测试（该测试约 1 分钟）。
测试过程中会临时创建一个只读用户 live-test 并在结束时删除。
"""
import argparse
import asyncio
import json
import time
import urllib.error
import urllib.request

import websockets

ADMIN = ("admin", "admin123456")
results = []


def check(name, cond, detail=""):
    ok = bool(cond)
    results.append(ok)
    print(("✅ " if ok else "❌ ") + name + (f"  ({detail})" if detail else ""), flush=True)
    return ok


def api(base, method, path, data=None, token=None):
    req = urllib.request.Request(
        base + "/api" + path,
        data=json.dumps(data).encode() if data is not None else None,
        method=method,
        headers={"Content-Type": "application/json", **({"Authorization": f"Bearer {token}"} if token else {})},
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            body = r.read()
            return r.status, json.loads(body) if body else None
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"null")


def login(base, user, pwd):
    code, body = api(base, "POST", "/auth/login", {"username": user, "password": pwd})
    return body["access_token"] if code == 200 else None


async def close_code(url):
    """连接后等待服务端关闭，返回关闭码。"""
    try:
        async with websockets.connect(url) as ws:
            await asyncio.wait_for(ws.recv(), timeout=10)
    except websockets.ConnectionClosed as e:
        return e.rcvd.code if e.rcvd else None
    return None


async def collect(url, seconds, until=None):
    """收集 seconds 秒内的推送消息；until(msg) 为真时提前结束。"""
    msgs = []
    async with websockets.connect(url) as ws:
        end = time.monotonic() + seconds
        while (left := end - time.monotonic()) > 0:
            try:
                m = json.loads(await asyncio.wait_for(ws.recv(), timeout=left))
            except asyncio.TimeoutError:
                break
            msgs.append(m)
            if until and until(m):
                break
    return msgs


async def docker_compose(*args) -> bool:
    """异步执行 docker compose（不能用 subprocess.run：会阻塞事件循环，导致同时进行的推送接收停摆）。"""
    try:
        p = await asyncio.create_subprocess_exec("docker", "compose", *args,
                                                 stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.PIPE)
        _, err = await p.communicate()
    except FileNotFoundError:
        print("   ⚠ 找不到 docker 命令")
        return False
    if p.returncode != 0:
        print(f"   ⚠ docker compose {' '.join(args)} 失败：{err.decode(errors='ignore').strip()[:120]}")
    return p.returncode == 0


async def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://127.0.0.1:8080")
    ap.add_argument("--skip-docker", action="store_true")
    args = ap.parse_args()
    base = args.base
    ws_base = base.replace("http", "ws", 1) + "/ws/live"

    admin = login(base, *ADMIN)
    check("管理员登录", admin)
    _, hosts = api(base, "GET", "/hosts", token=admin)
    online = {h["name"]: h["id"] for h in hosts if h["online"]}
    print(f"   当前在线主机：{', '.join(online) or '无'}")

    print("\n== 认证 ==")
    check("无令牌连接被 4401 关闭", await close_code(ws_base) == 4401)
    check("伪造令牌被 4401 关闭", await close_code(ws_base + "?token=abc.def.ghi") == 4401)

    print("\n== 实时推送 ==")
    msgs = await collect(f"{ws_base}?token={admin}", 12)
    metrics = [m for m in msgs if m.get("type") == "metrics"]
    got = {m["host"] for m in metrics}
    check("12 秒内收到所有在线主机的指标", online and set(online) <= got, f"收到 {sorted(got)}")
    if metrics:
        m = metrics[0]
        check("消息含 host_id/ts/metrics/containers", all(k in m for k in ("host_id", "ts", "metrics", "containers")))
        check("metrics 含 cpu_percent、mem_percent", "cpu_percent" in m["metrics"] and "mem_percent" in m["metrics"])
    per_host = {}
    for m in metrics:
        per_host.setdefault(m["host"], []).append(m)
    check("每台主机 12 秒内 2~3 条（5 秒间隔）", per_host and all(2 <= len(v) <= 3 for v in per_host.values()),
          ", ".join(f"{k}:{len(v)}" for k, v in sorted(per_host.items())))

    # 只读用户同样可以订阅
    code, _ = api(base, "POST", "/users", {"username": "live-test", "password": "livetest123", "role": "viewer"}, admin)
    if code == 409:
        print("   live-test 已存在（上次中断残留），继续使用")
    viewer = login(base, "live-test", "livetest123")
    msgs = await collect(f"{ws_base}?token={viewer}", 8, until=lambda m: m.get("type") == "metrics")
    check("只读用户可以订阅实时推送", any(m.get("type") == "metrics" for m in msgs))

    print("\n== 用户被禁用后连接被断开（服务端每 60 秒复查，最多等 70 秒）==")
    _, users = api(base, "GET", "/users", token=admin)
    uid = next(u["id"] for u in users if u["username"] == "live-test")
    t0 = time.monotonic()
    code_box = {}

    async def watch():
        try:
            async with websockets.connect(f"{ws_base}?token={viewer}") as ws:
                while True:
                    await ws.recv()
        except websockets.ConnectionClosed as e:
            code_box["code"] = e.rcvd.code if e.rcvd else None

    task = asyncio.create_task(watch())
    await asyncio.sleep(2)
    api(base, "PUT", f"/users/{uid}", {"is_active": False}, admin)
    try:
        await asyncio.wait_for(task, timeout=70)
    except asyncio.TimeoutError:
        task.cancel()
    check("禁用后连接以 4401 关闭", code_box.get("code") == 4401, f"关闭码 {code_box.get('code')}，用时 {time.monotonic() - t0:.0f}s")
    api(base, "DELETE", f"/users/{uid}", token=admin)

    if not args.skip_docker and "host-3" in online:
        print("\n== 主机上下线推送（停启 host-3）==")
        url = f"{ws_base}?token={admin}"
        t0 = time.monotonic()
        task = asyncio.create_task(collect(url, 20, until=lambda m: m.get("type") == "host_status" and m["host"] == "host-3" and not m["online"]))
        await asyncio.sleep(1)
        if not await docker_compose("stop", "host-3"):
            task.cancel()
            print("   未验证：无法执行 docker 命令，跳过上下线推送测试（可用 --skip-docker 跳过）")
        else:
            msgs = await task
            check("停止 host-3 后收到离线推送", any(m.get("type") == "host_status" and m["host"] == "host-3" and not m["online"] for m in msgs),
                  f"用时 {time.monotonic() - t0:.0f}s")
            t0 = time.monotonic()
            task = asyncio.create_task(collect(url, 90, until=lambda m: m.get("type") == "metrics" and m["host"] == "host-3"))
            await asyncio.sleep(1)
            await docker_compose("start", "host-3")
            msgs = await task
            st = [m for m in msgs if m.get("type") == "host_status" and m["host"] == "host-3"]
            check("启动 host-3 后收到上线推送", st and st[-1]["online"])
            check("随后收到 host-3 的指标", any(m.get("type") == "metrics" and m["host"] == "host-3" for m in msgs),
                  f"用时 {time.monotonic() - t0:.0f}s")

    print("\n== 历史指标（降采样）==")
    hid = next(iter(online.values()), hosts[0]["id"])
    code, body = api(base, "GET", f"/hosts/{hid}/metrics?minutes=10", token=admin)
    check("10 分钟返回原始数据（bucket_seconds=0）", code == 200 and body["bucket_seconds"] == 0, f"{len(body['items'])} 个点")
    code, body = api(base, "GET", f"/hosts/{hid}/metrics?minutes=10080", token=admin)
    check("7 天按 1008 秒分桶且不超过 600 个点", code == 200 and body["bucket_seconds"] == 1008 and len(body["items"]) <= 600,
          f"{len(body['items'])} 个点")
    code, body = api(base, "GET", f"/hosts/{hid}/metrics?minutes=60&points=60", token=admin)
    items = body["items"]
    check("1 小时 / 60 点：每桶 60 秒，点数 ≤ 61", body["bucket_seconds"] == 60 and len(items) <= 61, f"{len(items)} 个点")
    ts = [i["ts"] for i in items]
    check("分桶结果按时间升序", ts == sorted(ts))
    code, _ = api(base, "GET", f"/hosts/{hid}/metrics?minutes=60&points=5", token=admin)
    check("points 小于 10 返回 422", code == 422)
    code, _ = api(base, "GET", f"/hosts/{hid}/metrics?minutes=60")
    check("未登录查询历史返回 401", code == 401)

    print(f"\n共 {len(results)} 项，通过 {sum(results)} 项，失败 {len(results) - sum(results)} 项")


asyncio.run(main())
