"""服务端配置：从环境变量或 backend/.env 读取。"""
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    # 本地开发默认连接 docker-compose 暴露在 3307 的 MySQL（3306 被本机 MySQL84 服务占用）
    database_url: str = "mysql+pymysql://monitor:monitor123456@127.0.0.1:3307/monitor?charset=utf8mb4"
    jwt_secret: str = "change-me-to-a-long-random-string"
    jwt_expire_minutes: int = 60 * 8
    # 首次启动（用户表为空）时创建的两个初始账号的密码
    admin_password: str = "admin123456"
    viewer_password: str = "viewer123456"
    agent_token: str = "change-me-agent-token"
    # 主机超过该秒数未上报即判定离线
    offline_after_seconds: int = 30
    # 指标、日志保留天数
    retention_days: int = 7


settings = Settings()
