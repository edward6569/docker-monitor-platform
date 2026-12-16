"""FastAPI 应用入口：uvicorn app.main:app"""
import logging
from contextlib import asynccontextmanager

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from fastapi import FastAPI
from starlette.concurrency import run_in_threadpool

from app.api import agent_ws, health, hosts
from app.db.init_db import init_db
from app.services import host_service

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
log = logging.getLogger("backend")

# 定时任务调度器：同步任务会在线程池中执行，不阻塞事件循环
scheduler = AsyncIOScheduler(timezone="Asia/Shanghai")


@asynccontextmanager
async def lifespan(app: FastAPI):
    await run_in_threadpool(init_db)
    await run_in_threadpool(host_service.mark_all_offline)
    # 每 10 秒检查一次超时未上报的主机
    scheduler.add_job(host_service.check_offline, "interval", seconds=10, id="check_offline", max_instances=1)
    scheduler.start()
    log.info("调度器已启动")
    yield
    scheduler.shutdown(wait=False)
    log.info("调度器已关闭")


app = FastAPI(title="分布式服务器监控与运维管理平台", version="0.1.0", lifespan=lifespan)
app.include_router(health.router)
app.include_router(hosts.router)
app.include_router(agent_ws.router)
