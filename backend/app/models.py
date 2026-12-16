"""ORM 数据模型。"""
from datetime import datetime

from sqlalchemy import JSON, BigInteger, ForeignKey, Index, String
from sqlalchemy.orm import Mapped, mapped_column

from app.core.timeutil import utcnow
from app.db.session import Base


class Host(Base):
    """被监控主机：Agent 首次连接时按主机名自动注册。"""
    __tablename__ = "hosts"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(64), unique=True, comment="主机名，Agent 的 HOST_NAME")
    mode: Mapped[str] = mapped_column(String(16), comment="采集模式 host/cgroup")
    os_info: Mapped[str | None] = mapped_column(String(255))
    online: Mapped[bool] = mapped_column(default=False)
    last_seen: Mapped[datetime | None] = mapped_column(comment="最近一次收到上报的时间（UTC）")
    cpu_cores: Mapped[float | None] = mapped_column(comment="CPU 核数或配额核数")
    mem_total: Mapped[int | None] = mapped_column(BigInteger, comment="内存总量或限额（字节）")
    containers: Mapped[list | None] = mapped_column(JSON, comment="最近一次上报的容器列表快照")
    created_at: Mapped[datetime] = mapped_column(default=utcnow)


class Metric(Base):
    """主机指标时序数据：每台主机每 5 秒一条。"""
    __tablename__ = "metrics"
    # 查询都是"某主机某时间段"，建 (host_id, ts) 联合索引；清理旧数据按 ts，单独建索引
    __table_args__ = (Index("ix_metrics_host_ts", "host_id", "ts"), Index("ix_metrics_ts", "ts"))

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    host_id: Mapped[int] = mapped_column(ForeignKey("hosts.id", ondelete="CASCADE"))
    ts: Mapped[datetime] = mapped_column(comment="采集时间（UTC）")
    cpu_percent: Mapped[float | None]
    mem_used: Mapped[int | None] = mapped_column(BigInteger)
    mem_limit: Mapped[int | None] = mapped_column(BigInteger)
    mem_percent: Mapped[float | None]
    disk_percent: Mapped[float | None] = mapped_column(comment="仅 host 模式有")
