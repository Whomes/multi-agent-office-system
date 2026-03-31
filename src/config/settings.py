"""
统一配置管理
"""
from pydantic_settings import BaseSettings
from functools import lru_cache


class Settings(BaseSettings):
    # OpenAI API
    openai_api_key: str = ""
    openai_base_url: str = "https://api.openai.com/v1"
    openai_model: str = "gpt-4o-mini"

    # Redis
    redis_host: str = "localhost"
    redis_port: int = 6379
    redis_db: int = 0
    redis_password: str = ""

    # Kafka
    kafka_bootstrap_servers: str = "localhost:9092"
    kafka_consumer_group: str = "multi-agent-office"
    kafka_async_topic: str = "agent-async-messages"
    kafka_sync_topic: str = "agent-sync-messages"

    # PostgreSQL
    postgres_host: str = "localhost"
    postgres_port: int = 5432
    postgres_db: str = "multi_agent_office"
    postgres_user: str = "postgres"
    postgres_password: str = "postgres"

    # Agent配置
    agent_timeout_seconds: int = 120
    max_retry_attempts: int = 3
    context_window_size: int = 10

    # 调度配置
    scheduler_enabled: bool = True
    conflict_resolution_mode: str = "priority"  # priority | shapley

    # 监控配置
    prometheus_port: int = 9090
    enable_monitoring: bool = True

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"


@lru_cache()
def get_settings() -> Settings:
    return Settings()
