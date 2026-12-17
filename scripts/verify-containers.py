"""容器启停重启、日志查看的回归验证（仅用标准库，经 Nginx 8080 入口）。

用法：python scripts/verify-containers.py [--base http://127.0.0.1:8080]
前提：host-2、host-3 在线且各有 nginx、redis；主机 1 离线时会额外验证"离线主机返回 409"。
会对测试容器执行重启、停止、启动，结束时保证 redis/nginx 都恢复为运行中。
测试过程中会临时创建只读用户 ctr-test 并在结束时删除。
"""
import argparse
import json
import sys
import time
import urllib.error
import urllib.request

ADMIN = ("admin", "admin123456")
results = []


def check(name, cond, detail=""):
    ok = bool(cond)
    results.append(ok)
    print(("✅ " if ok else "❌ ") + name + (f"  ({detail})" if detail else ""), flush=True)
    return ok


def api(base, method, path, data=None, token=None, timeout=40):
    req = urllib.request.Request(
        base + "/api" + path,
        data=json.dumps(data).encode() if data is not None else None,
        method=method,
        headers={"Content-Type": "application/json", **({"Authorization": f"Bearer {token}"} if token else {})},
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            body = r.read()
            return r.status, json.loads(body) if body else None
    except urllib.error.HTTPError as e:
        raw = e.read()
        try:
            return e.code, json.loads(raw or b"null")
        except ValueError:
            return e.code, raw.decode(errors="ignore")


def login(base, user, pwd):
    code, body = api(base, "POST", "/auth/login", {"username": user, "password": pwd})
    return body["access_token"] if code == 200 else None


def find(base, token, host, name):
    """在容器列表里找到某主机的某容器，返回 (host_id, 容器字典)。"""
    _, groups = api(base, "GET", "/containers", token=token)
    for g in groups:
        if g["host"] == host:
            for c in g["containers"]:
                if c["name"] == name:
                    return g["host_id"], c
            return g["host_id"], None
    return None, None


def wait_status(base, token, host, name, want, seconds=15):
    """等待容器列表里的状态变成 want（依赖 Agent 操作后的立即上报），返回实际耗时。"""
    t0 = time.monotonic()
    while time.monotonic() - t0 < seconds:
        _, c = find(base, token, host, name)
        if c and c["status"] == want:
            return time.monotonic() - t0
        time.sleep(0.5)
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--base", default="http://127.0.0.1:8080")
    base = ap.parse_args().base

    admin = login(base, *ADMIN)
    if not check("管理员登录", admin):
        sys.exit(1)

    print("\n== 容器列表 ==")
    code, groups = api(base, "GET", "/containers", token=admin)
    check("GET /api/containers 返回 200", code == 200)
    online = {g["host"]: g for g in groups if g["online"]}
    for h in ("host-2", "host-3"):
        names = {c["name"] for c in online.get(h, {}).get("containers", [])}
        check(f"{h} 在线且有 nginx、redis", {"nginx", "redis"} <= names, f"{sorted(names)}")
    code, _ = api(base, "GET", "/containers")
    check("未登录查看容器列表返回 401", code == 401)

    print("\n== 启动 / 停止 / 重启 ==")
    h2, nginx = find(base, admin, "host-2", "nginx")
    t0 = time.monotonic()
    code, body = api(base, "POST", f"/hosts/{h2}/containers/{nginx['id']}/restart", token=admin)
    check("重启 host-2/nginx 成功且状态为 running", code == 200 and body["status"] == "running", f"{time.monotonic() - t0:.1f}s")

    h3, redis = find(base, admin, "host-3", "redis")
    t0 = time.monotonic()
    code, body = api(base, "POST", f"/hosts/{h3}/containers/{redis['id']}/stop", token=admin)
    check("停止 host-3/redis 成功且状态为 exited", code == 200 and body["status"] == "exited", f"{time.monotonic() - t0:.1f}s")
    t = wait_status(base, admin, "host-3", "redis", "exited")
    check("容器列表在 5 秒内反映为已停止（Agent 立即上报）", t is not None and t < 5, f"{t:.1f}s" if t is not None else "超时")
    code, body = api(base, "POST", f"/hosts/{h3}/containers/{redis['id']}/stop", token=admin)
    check("对已停止的容器再次停止：幂等成功", code == 200 and body["status"] == "exited")
    code, body = api(base, "POST", f"/hosts/{h3}/containers/redis/start", token=admin)
    check("按容器名称启动 host-3/redis 成功", code == 200 and body["status"] == "running")
    t = wait_status(base, admin, "host-3", "redis", "running")
    check("容器列表在 5 秒内反映为运行中", t is not None and t < 5, f"{t:.1f}s" if t is not None else "超时")

    print("\n== 日志 ==")
    code, body = api(base, "GET", f"/hosts/{h2}/containers/{nginx['id']}/logs?tail=20", token=admin)
    lines = body["logs"].splitlines() if code == 200 else []
    check("获取 nginx 最近 20 行日志", code == 200 and 0 < len(lines) <= 20, f"{len(lines)} 行")
    check("日志带时间戳", lines and lines[-1][:4].isdigit() and "T" in lines[-1][:20], lines[-1][:40] if lines else "")
    code, _ = api(base, "GET", f"/hosts/{h2}/containers/{nginx['id']}/logs?tail=5000", token=admin)
    check("tail 超过 2000 返回 422", code == 422)

    print("\n== 权限与白名单 ==")
    api(base, "POST", "/users", {"username": "ctr-test", "password": "ctrtest123", "role": "viewer"}, admin)
    viewer = login(base, "ctr-test", "ctrtest123")
    code, _ = api(base, "POST", f"/hosts/{h2}/containers/{nginx['id']}/stop", token=viewer)
    check("只读用户停止容器返回 403", code == 403)
    code, _ = api(base, "GET", f"/hosts/{h2}/containers/{nginx['id']}/logs?tail=5", token=viewer)
    check("只读用户可以查看日志", code == 200)
    for bad in ("exec", "remove", "kill"):
        code, _ = api(base, "POST", f"/hosts/{h2}/containers/{nginx['id']}/{bad}", token=admin)
        check(f"不在白名单的操作 {bad} 被拒绝（404/405/422）", code in (404, 405, 422), f"HTTP {code}")
    code, _ = api(base, "POST", f"/hosts/{h2}/containers/a;rm%20-rf/stop", token=admin)
    check("非法容器标识返回 422", code == 422, f"HTTP {code}")
    code, body = api(base, "POST", f"/hosts/{h2}/containers/no-such-container/start", token=admin)
    check("不存在的容器返回 404", code == 404, body.get("detail") if isinstance(body, dict) else body)
    code, _ = api(base, "POST", "/hosts/99999/containers/nginx/start", token=admin)
    check("不存在的主机返回 404", code == 404)

    offline = [g for g in groups if not g["online"]]
    if offline:
        g = offline[0]
        code, body = api(base, "POST", f"/hosts/{g['host_id']}/containers/nginx/restart", token=admin)
        check(f"离线主机 {g['host']} 操作返回 409", code == 409, body.get("detail") if isinstance(body, dict) else "")
    else:
        print("   （没有离线主机，跳过 409 测试）")

    print("\n== 审计 ==")
    _, page = api(base, "GET", "/audit?action=container&size=50", token=admin)
    items = page["items"] if isinstance(page, dict) else page
    acts = {(i["action"], i["success"]) for i in items}
    for a in ("container.restart", "container.stop", "container.start"):
        check(f"审计中有成功的 {a}", (a, True) in acts)
    check("失败的操作也记录了审计（不存在的容器）", any(i["action"] == "container.start" and not i["success"] for i in items))
    check("审计目标为“主机/容器名”", any(i["target"] == "host-3/redis" for i in items))
    check("查看日志不写审计", not any("log" in i["action"] for i in items))

    _, users = api(base, "GET", "/users", token=admin)
    for u in users:
        if u["username"] == "ctr-test":
            api(base, "DELETE", f"/users/{u['id']}", token=admin)

    # 收尾：确保测试容器都在运行
    for host, name in (("host-2", "nginx"), ("host-2", "redis"), ("host-3", "nginx"), ("host-3", "redis")):
        hid, c = find(base, admin, host, name)
        if c and c["status"] != "running":
            api(base, "POST", f"/hosts/{hid}/containers/{c['id']}/start", token=admin)

    print(f"\n共 {len(results)} 项，通过 {sum(results)} 项，失败 {len(results) - sum(results)} 项")


if __name__ == "__main__":
    main()
