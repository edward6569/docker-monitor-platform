# 基于 Docker 的分布式服务器监控与运维管理平台

毕业设计项目。由三部分组成：部署在被监控主机上的 **Agent**、**FastAPI 服务端**、**Vue 3 前端**；
另提供 **sim-host** 模拟主机镜像，在一台电脑上用 docker-compose 模拟多台被监控主机。

## 架构

```
 浏览器 ──HTTP/WS──> web(Nginx) ──/api,/ws──> backend(FastAPI) ──> MySQL 8
                                                  ▲
                         WebSocket（Agent 主动连接、上报指标、接收指令）
                 ┌────────────────┼────────────────┐
           主机1 Agent(host)   host-2(sim-host)   host-3(sim-host)
           WSL2 Ubuntu 直接运行  cgroup 模式 Agent   cgroup 模式 Agent
                                + nginx + redis    + nginx + redis
```

## 目录

| 目录 | 说明 |
|---|---|
| `agent/` | Python 采集程序：host 模式（psutil）/ cgroup 模式（读 /sys/fs/cgroup），Docker SDK 管容器 |
| `backend/` | FastAPI + SQLAlchemy + MySQL 8 + APScheduler |
| `frontend/` | Vue 3 + Vite + Element Plus + ECharts + Pinia |
| `sim-host/` | 基于 docker:27-dind 的模拟主机镜像 |
| `scripts/` | 验证脚本 |
| `docs/` | 开发日志 |

## 环境要求

- Windows 11 + Docker Desktop（WSL2 后端）
- Node.js ≥ 20（前端开发）
- Python 3.12（后端/Agent 本地开发）

## 快速开始

```powershell
# 启动全部服务（首次会构建镜像，模拟主机内还会拉取 nginx、redis）
docker compose up -d --build

# 仅启动两台模拟主机
docker compose up -d --build host-2 host-3

# 验证模拟主机（容器隔离 + CPU 隔离）
./scripts/verify-sim-host.ps1
```

前端本地开发：

```powershell
cd frontend; npm install; npm run dev     # http://localhost:5173
```

后端本地开发：

```powershell
cd backend; python -m venv .venv; .venv\Scripts\pip install -r requirements.txt
.venv\Scripts\uvicorn app.main:app --reload    # http://localhost:8000/docs
```

## 主要环境变量

| 变量 | 所属 | 说明 |
|---|---|---|
| `AGENT_MODE` | agent | `host` 或 `cgroup` |
| `SERVER_URL` | agent | 服务端 WebSocket 地址，如 `ws://backend:8000/ws/agent` |
| `AGENT_TOKEN` | agent/backend | Agent 接入令牌 |
| `HOST_NAME` | agent | 主机显示名，缺省取 hostname |
| `REPORT_INTERVAL` | agent | 上报间隔秒数，默认 5 |
| `DATABASE_URL` | backend | SQLAlchemy 连接串 |
| `JWT_SECRET` | backend | JWT 签名密钥 |
