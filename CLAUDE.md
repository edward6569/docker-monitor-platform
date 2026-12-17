# CLAUDE.md

毕业设计：**基于 Docker 的分布式服务器监控与运维管理平台**。
截止 **2026-12-30**：需交付可运行系统 + 论文。起始日 2026-12-16，每天全职投入。

---

## 协作约定（必须遵守）

1. **每完成一步，先运行验证，再汇报结果**；未验证的内容要明确说明"未验证"及原因。
2. **代码注释一律使用中文**。
3. **每天结束时更新 `docs/开发日志.md`**：当天做了什么、踩了什么坑、怎么解决的（论文素材）。
4. **不确定的地方先问用户，不要自己假设**。已做出但待确认的决定记录在本文件末尾「待确认事项」。
5. 提交信息用中文，按功能小步提交。

## 运行环境

- Windows 11 + Docker Desktop（WSL2 后端，cgroup v2）+ WSL2 Ubuntu
- 主机 1：在 WSL2 Ubuntu 里直接运行的 **host 模式** Agent
- 主机 2、3：docker-compose 中的 sim-host 模拟主机（**cgroup 模式** Agent）
- 注意：Windows 上编辑的 `*.sh` 必须是 LF 换行（已在 `.gitattributes` 中强制）
- **WSL 相关数据全部放在 `D:\wsl`**（C 盘空间不足）：Ubuntu 在 `D:\wsl\Ubuntu`（默认发行版），
  Docker Desktop 数据在 `D:\wsl\docker`（settings-store.json 的 `CustomWslDistroDir`）。以后新增发行版用 `wsl --install --location D:\wsl\<名称>`

## 目录结构

```
agent/        Python 采集程序（部署到每台被监控主机）
backend/      FastAPI + SQLAlchemy + MySQL 8 + APScheduler
frontend/     Vue 3 + Vite + Element Plus + ECharts + Pinia
sim-host/     模拟主机镜像（docker:27-dind + Agent + stress-ng）
scripts/      验证/运维脚本
docs/         开发日志、论文素材
docker-compose.yml
```

---

## 需求

### 1. agent/ —— 采集程序

- 两种模式，环境变量 `AGENT_MODE` 切换：
  - `host`：用 psutil 读 /proc
  - `cgroup`：读 `/sys/fs/cgroup` 下的 `cpu.stat`、`cpu.max`、`memory.current`、`memory.max`、`memory.stat`
- 用 Docker SDK 获取容器列表、状态和资源占用
- **主动**用 WebSocket 连接服务端（`SERVER_URL`、`AGENT_TOKEN`），定时上报指标，**断线自动重连**
- 接收服务端下发指令：**只允许** 启动 / 停止 / 重启容器、获取日志；**不执行任意命令**；执行结果回传服务端

### 2. backend/ —— 服务端

- Agent WebSocket 接入并校验令牌；指标入库；判断主机在线/离线
- REST 接口；通过 WebSocket 向浏览器实时推送最新指标
- JWT 登录，角色：**管理员**、**只读**；操作写入**审计日志**
- 告警规则（指标、阈值、持续时长）与告警记录
- 定时清理 **7 天前** 的数据（APScheduler）

### 3. frontend/ —— 前端

页面：登录、主机总览（卡片）、主机详情（实时 + 历史曲线）、容器管理（启停、看日志）、告警、审计日志

### 4. sim-host/ —— 模拟主机镜像

- 基于 `docker:27-dind`，内置 Agent（cgroup 模式）和 stress-ng
- 启动时自动拉起 `nginx`、`redis` 两个测试容器

### 5. docker-compose.yml

- 服务：`mysql`、`backend`、`web`（Nginx 托管前端，转发 `/api` 和 `/ws`）、`host-2`、`host-3`
- 模拟主机：`privileged`，限制 **1 核、512m**，`DOCKER_TLS_CERTDIR=""`

---

## 进度计划

| 日期 | 任务 | 状态 |
|---|---|---|
| 12/16 | git/目录/README/CLAUDE.md；sim-host 镜像及两项验证；FastAPI、Vue 骨架可启动 | ✅ 完成（两项验证通过，5 个服务全栈联调通过） |
| 12/17 | Agent WebSocket 上报 + 后端接入入库 + 在线/离线判定 | ✅ 12/16 下午提前完成并验证 |
| 12/18 | JWT 登录、管理员/只读角色、审计日志（+ 用户管理页） | ✅ 12/16 提前完成并验证（verify-auth.py 35/35） |
| 12/19–20 | 前端主机总览、主机详情（实时/历史曲线）、浏览器 WebSocket 实时推送 | ✅ 12/17 提前完成并验证（verify-live.py 15/15 + 浏览器实测） |
| 12/21 | 容器启停重启、查看日志（指令下发与结果回传） | ✅ 12/17 提前完成并验证（verify-containers.py 29/29 + 浏览器实测） |
| 12/22 | 告警规则与告警记录 | |
| 12/23 | 定时清理 7 天前数据；主机 1（WSL2 Ubuntu host 模式 Agent） | 主机 1 ✅ 12/16 提前接入（`scripts/install-agent-wsl.sh`），按需启停 |
| 12/24–25 | 联调测试 | |
| 12/26–29 | 论文 | |
| 12/30 | 提交 | |

## 关键技术口径（已实现）

- **cgroup CPU 使用率** = Δ`cpu.stat.usage_usec` / Δ墙钟时间(μs) / 限额核数 × 100%；
  限额核数 = `cpu.max` 的 quota/period，`max` 时取可见 CPU 数。即"占自身配额的百分比"。
- **cgroup 内存使用量** = `memory.current` − `memory.stat.inactive_file`（与 `docker stats` 口径一致）；
  上限取 `memory.max`，为 `max` 时取 /proc/meminfo 的 MemTotal。

## 已确认决定（12/16）

- CPU 使用率按"占自身配额百分比"（1 核跑满 = 100%）。
- 内存扣除 `inactive_file`，与 docker stats 一致。
- 指标上报间隔 5 秒。
- 只用 compose 里的 MySQL（宿主端口 3307），不使用本机已有的 MySQL84 服务（占 3306，不要动它）。
- 初始账号：用户表为空时自动创建 admin（管理员）、viewer（只读），密码取 `ADMIN_PASSWORD` / `VIEWER_PASSWORD`。
- 增加"用户管理"页（仅管理员）：增删用户、改角色、启用/禁用、重置密码。
- 审计范围：登录（成功/失败）+ 所有写操作；查询类接口不记录。审计操作类型命名为 `对象.动作`，如 `user.create`、后续 `container.restart`、`alert_rule.update`。
- 测试镜像（nginx、redis）获取统一走 `sim-host/ensure-image.sh`：仓库 `images/` 离线包优先（`.\scripts\save-images.ps1` 生成，不进 git），
  其次限时拉取（默认 120 秒 × 3 次）。新机器或清空数据卷后，先运行 save-images 再启动可省去联网拉取。
- 主机 1 **不常驻**（用户 12/16 决定，内存占用影响日常使用）：用 `.\scripts\host1.ps1 start|stop|status` 按需启停；演示/联调前先 start。
- 主机 1 用 Ubuntu 内独立安装的 Docker Engine（docker.io），不打开 Docker Desktop 的 WSL 集成，避免主机 1 看到平台自身容器。
- 只读用户可查看所有页面（含审计日志），不能做任何操作；用户管理页仅管理员。
- 构建与拉镜像默认走国内源：apk/pip 用阿里云、npm 用 npmmirror；模拟主机内层 Docker 用
  `REGISTRY_MIRRORS`（dockerproxy.net → docker.1ms.run → docker.m.daocloud.io，全失败回退 Docker Hub）。
  均可在 `.env` 覆盖。Docker Desktop 本身拉基础镜像未改（属本机全局设置，基础镜像已缓存）。

## 权限约定

- 所有 `/api/*`（除登录、健康检查）需登录；写操作接口一律加 `require_admin`。
- 新增写操作接口时必须调用 `write_audit`，并在前端 `utils/format.js` 的 `ACTION_LABELS` 加中文名。
- 回归验证：`python scripts/verify-auth.py`、`./scripts/verify-sim-host.ps1`、
  `backend/.venv/Scripts/python scripts/verify-live.py`（实时推送与历史降采样；在本工具环境里 Python 调不动 docker，需加 `--skip-docker`，上下线推送另行手动验证）。
- 容器指令：服务端 `hub.call()` 下发 `{"type":"command","id",action,container}`，Agent 回 `command_result`（同 id）。
  白名单两道：后端路由只接受 start/stop/restart（日志单独接口），Agent `commands.py` 再校验动作和容器标识；
  不存在执行 shell / docker exec 的代码路径。操作超时 30 秒、日志 15 秒；离线 409、超时 504。
  只读用户可查看日志（属查询，不写审计）；启停重启仅管理员，成功失败都写审计 `container.*`。
- 回归验证另有：`python scripts/verify-containers.py`（会重启/停启测试容器，结束时恢复运行）。
- 浏览器实时推送：`/ws/live?token=<JWT>`，消息 `metrics` / `host_status`；新增需推送的事件统一经 `services/live_hub.live.broadcast()`。
- 压测：Ubuntu 26.04 的 stress-ng 须加 `--cpu-method int64`（默认方法用 AVX-512，本机 CPU 不支持会 SIGILL）。

## 待确认事项（需用户拍板）

- [ ] 主机总览/详情的展示口径（12/17 先按此实现）：卡片颜色阈值 <70% 绿、70–90% 黄、≥90% 红；实时窗口 10 分钟；
  历史档位 1 小时 / 6 小时 / 24 小时 / 7 天，最多 800 点，超出按时间分桶取平均（1 小时为原始数据）。
- [ ] 电脑重启后 5 个服务不会自动恢复（已配 unless-stopped，Docker Desktop 未开机自启）：联调时（12/24）复现排查；在此之前打开 Docker Desktop 后手动 `docker compose up -d`。
- [ ] 正式演示/答辩部署前，在 `.env` 改掉默认密码和 `JWT_SECRET`、`AGENT_TOKEN`。
