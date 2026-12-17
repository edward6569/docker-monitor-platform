"""FastAPI 应用入口：uvicorn app.main:app"""
import logging
from contextlib import asynccontextmanager

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from fastapi import FastAPI
from starlette.concurrency import run_in_threadpool

from app.api import agent_ws, audit, auth, containers, health, hosts, live_ws, users
from app.core.config import settings
from app.db.init_db import init_db, seed_users
from app.services import host_service
from app.services.live_hub import live

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
log = logging.getLogger("backend")

# 定时任务调度器：同步任务会在线程池中执行，不阻塞事件循环
scheduler = AsyncIOScheduler(timezone="Asia/Shanghai")


async def check_offline_job():
    """超时离线检查：数据库操作放到线程池，判定离线的主机推送给浏览器。"""
    for host_id, name in await run_in_threadpool(host_service.check_offline):
        await live.broadcast({"type": "host_status", "host_id": host_id, "host": name, "online": False, "last_seen": None})


@asynccontextmanager
async def lifespan(app: FastAPI):
    if settings.jwt_secret.startswith("change-me"):
        log.warning("JWT_SECRET 仍是默认值，任何人都能伪造令牌，正式部署前务必在 .env 中修改")
    await run_in_threadpool(init_db)
    await run_in_threadpool(seed_users)
    await run_in_threadpool(host_service.mark_all_offline)
    # 每 10 秒检查一次超时未上报的主机
    scheduler.add_job(check_offline_job, "interval", seconds=10, id="check_offline", max_instances=1)
    scheduler.start()
    log.info("调度器已启动")
    yield
    scheduler.shutdown(wait=False)
    log.info("调度器已关闭")


app = FastAPI(title="分布式服务器监控与运维管理平台", version="0.1.0", lifespan=lifespan)
app.include_router(health.router)
app.include_router(auth.router)
app.include_router(users.router)
app.include_router(audit.router)
app.include_router(hosts.router)
app.include_router(containers.router)
app.include_router(agent_ws.router)
app.include_router(live_ws.router)
