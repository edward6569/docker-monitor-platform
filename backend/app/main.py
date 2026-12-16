"""FastAPI 应用入口：uvicorn app.main:app"""
import logging
from contextlib import asynccontextmanager

from apscheduler.schedulers.asyncio import AsyncIOScheduler
from fastapi import FastAPI

from app.api import health

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")
log = logging.getLogger("backend")

# 定时任务调度器：后续在此注册"清理 7 天前数据""判定主机离线""告警评估"等任务
scheduler = AsyncIOScheduler(timezone="Asia/Shanghai")


@asynccontextmanager
async def lifespan(app: FastAPI):
    scheduler.start()
    log.info("调度器已启动")
    yield
    scheduler.shutdown(wait=False)
    log.info("调度器已关闭")


app = FastAPI(title="分布式服务器监控与运维管理平台", version="0.1.0", lifespan=lifespan)
app.include_router(health.router)
