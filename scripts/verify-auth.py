"""验证 JWT 登录、角色权限、用户管理和审计日志。

用法：python scripts/verify-auth.py [基础地址，默认 http://127.0.0.1:8080]
要求：服务已启动，初始账号密码为默认值（admin123456 / viewer123456）。
只用标准库，不依赖第三方包。测试中创建的用户会在结束时删除。
"""
import base64
import hashlib
import hmac
import json
import sys
import time
import urllib.error
import urllib.request

BASE = sys.argv[1] if len(sys.argv) > 1 else "http://127.0.0.1:8080"
results = []


def call(method, path, body=None, token=None):
    """发请求，返回 (状态码, JSON 或文本)。"""
    req = urllib.request.Request(BASE + path, method=method)
    if body is not None:
        req.data = json.dumps(body).encode()
        req.add_header("Content-Type", "application/json")
    if token:
        req.add_header("Authorization", f"Bearer {token}")
    try:
        with urllib.request.urlopen(req) as r:
            code, raw = r.status, r.read()
    except urllib.error.HTTPError as e:
        code, raw = e.code, e.read()
    try:
        return code, json.loads(raw)
    except ValueError:
        return code, raw.decode(errors="replace")


def check(name, cond, extra=""):
    cond = bool(cond)  # 条件可能是令牌字符串等真值，统一转成布尔再统计
    results.append(cond)
    print(f"{'✅' if cond else '❌'} {name}" + (f"  ({extra})" if extra else ""))


def login(username, password):
    code, data = call("POST", "/api/auth/login", {"username": username, "password": password})
    return code, (data.get("access_token") if isinstance(data, dict) else None)


def forge_token(secret, sub="1", role="admin", exp_offset=3600):
    """用指定密钥手工签一个 HS256 令牌，模拟伪造/过期令牌。"""
    b64 = lambda b: base64.urlsafe_b64encode(b).rstrip(b"=").decode()
    header = b64(json.dumps({"alg": "HS256", "typ": "JWT"}).encode())
    payload = b64(json.dumps({"sub": sub, "role": role, "exp": int(time.time()) + exp_offset}).encode())
    sig = b64(hmac.new(secret.encode(), f"{header}.{payload}".encode(), hashlib.sha256).digest())
    return f"{header}.{payload}.{sig}"


print(f"== 目标：{BASE} ==\n-- 认证 --")
code, _ = call("GET", "/api/hosts")
check("未登录访问 /api/hosts 返回 401", code == 401, code)
code, _ = login("admin", "wrong-password")
check("错误密码登录返回 401", code == 401, code)
code, _ = login("nobody-xyz", "whatever")
check("不存在的用户登录返回 401（与密码错误提示一致）", code == 401, code)
code, admin = login("admin", "admin123456")
check("admin 登录成功", code == 200 and admin, code)
code, me = call("GET", "/api/auth/me", token=admin)
check("/api/auth/me 返回管理员角色", code == 200 and me.get("role") == "admin", me)
code, viewer = login("viewer", "viewer123456")
check("viewer 登录成功", code == 200 and viewer, code)
code, _ = call("GET", "/api/hosts", token=forge_token("guessed-secret"))
check("用错误密钥伪造的令牌返回 401", code == 401, code)
code, _ = call("GET", "/api/hosts", token=forge_token("change-me-to-a-long-random-string", exp_offset=-10))
check("已过期的令牌返回 401", code == 401, code)

print("-- 角色权限 --")
code, hosts = call("GET", "/api/hosts", token=viewer)
check("viewer 可以查看主机列表", code == 200 and isinstance(hosts, list), f"{len(hosts) if isinstance(hosts, list) else hosts} 台")
code, _ = call("GET", "/api/users", token=viewer)
check("viewer 查看用户列表返回 403", code == 403, code)
code, _ = call("POST", "/api/users", {"username": "hack", "password": "123456"}, token=viewer)
check("viewer 新建用户返回 403", code == 403, code)
code, logs = call("GET", "/api/audit?size=5", token=viewer)
check("viewer 可以查看审计日志", code == 200 and "items" in logs, code)

print("-- 用户管理 --")
code, u = call("POST", "/api/users", {"username": "test-user", "password": "test123456", "role": "viewer"}, token=admin)
check("admin 新建用户 test-user", code == 201, code)
uid = u.get("id") if isinstance(u, dict) else None
code, _ = call("POST", "/api/users", {"username": "test-user", "password": "test123456"}, token=admin)
check("重复用户名返回 409", code == 409, code)
code, _ = call("POST", "/api/users", {"username": "x2", "password": "密" * 25}, token=admin)
check("超过 72 字节的密码（25 个汉字=75 字节）返回 422", code == 422, code)
code, _ = call("PUT", f"/api/users/{uid}", {"role": "admin"}, token=admin)
check("把 test-user 升为管理员", code == 200, code)
code, tu = login("test-user", "test123456")
code2, _ = call("PUT", f"/api/users/{uid}", {"is_active": False}, token=admin)
code3, _ = call("GET", "/api/auth/me", token=tu)
check("禁用 test-user 后其已签发的令牌立即失效", code2 == 200 and code3 == 401, f"禁用={code2} 旧令牌访问={code3}")
code, _ = login("test-user", "test123456")
check("被禁用的用户不能登录", code == 401, code)
code, _ = call("POST", f"/api/users/{uid}/reset-password", {"new_password": "reset123456"}, token=admin)
check("admin 重置 test-user 密码", code == 200, code)
code, me = call("GET", "/api/auth/me", token=admin)
admin_id = me["id"]
code, _ = call("DELETE", f"/api/users/{admin_id}", token=admin)
check("admin 不能删除自己（400）", code == 400, code)
code, _ = call("PUT", f"/api/users/{admin_id}", {"role": "viewer"}, token=admin)
check("admin 不能把自己降为只读（400）", code == 400, code)
code, _ = call("DELETE", f"/api/users/{uid}", token=admin)
check("admin 删除 test-user", code == 200, code)

print("-- 修改自己的密码 --")
code, _ = call("POST", "/api/auth/password", {"old_password": "wrong", "new_password": "newpass123"}, token=viewer)
check("原密码错误返回 400", code == 400, code)
code, _ = call("POST", "/api/auth/password", {"old_password": "viewer123456", "new_password": "newpass123"}, token=viewer)
code2, _ = login("viewer", "newpass123")
call("POST", "/api/auth/password", {"old_password": "newpass123", "new_password": "viewer123456"}, token=viewer)  # 改回原密码
code3, _ = login("viewer", "viewer123456")
check("viewer 改密码后新密码可登录，改回后原密码可登录", code == 200 and code2 == 200 and code3 == 200, f"{code}/{code2}/{code3}")

print("-- 审计日志 --")
code, logs = call("GET", "/api/audit?size=100", token=admin)
items = logs.get("items", [])
actions = {(i["action"], i["success"]) for i in items}
for act, ok in [("login", True), ("login", False), ("user.create", True), ("user.update", True),
                ("user.reset_password", True), ("user.delete", True), ("password.change", True), ("password.change", False)]:
    check(f"审计中有 {act}（{'成功' if ok else '失败'}）", (act, ok) in actions)
fail = next((i for i in items if i["action"] == "login" and not i["success"]), {})
check("登录失败记录了 IP", bool(fail.get("ip")), fail.get("ip"))
check("查询类接口不写审计（无 GET 产生的记录）", all(not i["action"].startswith(("hosts", "audit")) for i in items))
code, f = call("GET", "/api/audit?action=user&size=100", token=admin)
check("按操作类型前缀 user 过滤", code == 200 and f["items"] and all(i["action"].startswith("user") for i in f["items"]), f"{f.get('total')} 条")

print(f"\n共 {len(results)} 项，通过 {sum(results)} 项，失败 {len(results) - sum(results)} 项")
sys.exit(0 if all(results) else 1)
