"""
长期记忆 - PostgreSQL + 向量存储
存储历史经验、知识、模式
"""
import json
import asyncio
from typing import Optional, Any, list as TList
from datetime import datetime
import structlog

try:
    from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession, async_sessionmaker
    from sqlalchemy import Column, String, Text, DateTime, Integer, JSON, select
    from sqlalchemy.orm import declarative_base
    SQLALCHEMY_AVAILABLE = True
except ImportError:
    SQLALCHEMY_AVAILABLE = False

from ..config.settings import get_settings
from ..core.exceptions import MemoryError

logger = structlog.get_logger()

# SQLAlchemy模型
Base = None
if SQLALCHEMY_AVAILABLE:
    Base = declarative_base()

    class LongTermMemoryRecord(Base):
        __tablename__ = "long_term_memory"

        id = Column(Integer, primary_key=True, autoincrement=True)
        agent_role = Column(String(64), nullable=False, index=True)
        memory_key = Column(String(255), nullable=False)
        memory_value = Column(Text)
        metadata = Column(JSON, default=dict)
        importance = Column(Integer, default=5)  # 1-10重要性评分
        access_count = Column(Integer, default=0)
        created_at = Column(DateTime, default=datetime.now)
        updated_at = Column(DateTime, default=datetime.now, onupdate=datetime.now)
        last_accessed_at = Column(DateTime, nullable=True)


class LongTermMemory:
    """
    长期记忆 - 基于PostgreSQL

    特点：
    - 持久化存储
    - 可配置重要性
    - 自动清理低价值记忆
    """

    def __init__(self):
        self.settings = get_settings()
        self._engine = None
        self._session_factory = None
        self._initialized = False

    async def initialize(self):
        """初始化数据库连接"""
        if self._initialized:
            return

        if SQLALCHEMY_AVAILABLE:
            try:
                db_url = (
                    f"postgresql+asyncpg://{self.settings.postgres_user}:{self.settings.postgres_password}"
                    f"@{self.settings.postgres_host}:{self.settings.postgres_port}/{self.settings.postgres_db}"
                )
                self._engine = create_async_engine(db_url, echo=False, pool_size=10)
                self._session_factory = async_sessionmaker(
                    self._engine, class_=AsyncSession, expire_on_commit=False
                )

                # 创建表
                async with self._engine.begin() as conn:
                    await conn.run_sync(Base.metadata.create_all)

                self._initialized = True
                logger.info("长期记忆数据库连接成功")
            except Exception as e:
                logger.error("数据库连接失败，长期记忆将使用模拟模式", error=str(e))
                self._engine = None
                self._initialized = True
        else:
            logger.warning("SQLAlchemy未安装，长期记忆使用模拟模式")
            self._initialized = True

        # 内存回退
        if not self._engine:
            self._memory_store: dict[str, dict] = {}

    async def save(
        self,
        agent_role: str,
        memory_key: str,
        memory_value: Any,
        metadata: Optional[dict] = None,
        importance: int = 5,
    ) -> bool:
        """保存记忆"""
        await self.initialize()

        try:
            if self._engine:
                async with self._session_factory() as session:
                    # 检查是否已存在
                    stmt = select(LongTermMemoryRecord).where(
                        LongTermMemoryRecord.agent_role == agent_role,
                        LongTermMemoryRecord.memory_key == memory_key,
                    )
                    result = await session.execute(stmt)
                    existing = result.scalar_one_or_none()

                    if existing:
                        existing.memory_value = json.dumps(memory_value, default=self._json_default)
                        existing.metadata = metadata or {}
                        existing.importance = importance
                        existing.access_count = existing.access_count
                        existing.updated_at = datetime.now()
                    else:
                        record = LongTermMemoryRecord(
                            agent_role=agent_role,
                            memory_key=memory_key,
                            memory_value=json.dumps(memory_value, default=self._json_default),
                            metadata=metadata or {},
                            importance=importance,
                        )
                        session.add(record)

                    await session.commit()
            else:
                self._memory_store[f"{agent_role}:{memory_key}"] = {
                    "value": memory_value,
                    "metadata": metadata or {},
                    "importance": importance,
                    "created_at": datetime.now(),
                }
            return True

        except Exception as e:
            logger.error("长期记忆保存失败", agent_role=agent_role, key=memory_key, error=str(e))
            return False

    async def load(self, agent_role: str, memory_key: str) -> Optional[Any]:
        """加载记忆"""
        await self.initialize()

        try:
            if self._engine:
                async with self._session_factory() as session:
                    stmt = select(LongTermMemoryRecord).where(
                        LongTermMemoryRecord.agent_role == agent_role,
                        LongTermMemoryRecord.memory_key == memory_key,
                    )
                    result = await session.execute(stmt)
                    record = result.scalar_one_or_none()

                    if record:
                        # 更新访问计数
                        record.access_count += 1
                        record.last_accessed_at = datetime.now()
                        await session.commit()
                        return json.loads(record.memory_value)
                    return None
            else:
                entry = self._memory_store.get(f"{agent_role}:{memory_key}")
                return entry["value"] if entry else None

        except Exception as e:
            logger.error("长期记忆加载失败", agent_role=agent_role, key=memory_key, error=str(e))
            return None

    async def search(
        self,
        agent_role: Optional[str] = None,
        keyword: Optional[str] = None,
        limit: int = 10,
    ) -> TList[dict]:
        """搜索记忆"""
        await self.initialize()

        results = []
        try:
            if self._engine:
                async with self._session_factory() as session:
                    stmt = select(LongTermMemoryRecord)

                    if agent_role:
                        stmt = stmt.where(LongTermMemoryRecord.agent_role == agent_role)
                    if keyword:
                        stmt = stmt.where(LongTermMemoryRecord.memory_value.contains(keyword))

                    stmt = stmt.order_by(LongTermMemoryRecord.importance.desc(), LongTermMemoryRecord.access_count.desc())
                    stmt = stmt.limit(limit)

                    result = await session.execute(stmt)
                    records = result.scalars().all()

                    for record in records:
                        results.append({
                            "agent_role": record.agent_role,
                            "memory_key": record.memory_key,
                            "memory_value": json.loads(record.memory_value),
                            "importance": record.importance,
                            "access_count": record.access_count,
                        })
            else:
                for key, entry in self._memory_store.items():
                    if agent_role and not key.startswith(agent_role + ":"):
                        continue
                    if keyword and keyword not in str(entry.get("value", "")):
                        continue
                    results.append({
                        "memory_key": key.split(":", 1)[1] if ":" in key else key,
                        "memory_value": entry.get("value"),
                        "importance": entry.get("importance", 5),
                    })

        except Exception as e:
            logger.error("记忆搜索失败", error=str(e))

        return results

    async def delete(self, agent_role: str, memory_key: str) -> bool:
        """删除记忆"""
        await self.initialize()

        try:
            if self._engine:
                async with self._session_factory() as session:
                    stmt = select(LongTermMemoryRecord).where(
                        LongTermMemoryRecord.agent_role == agent_role,
                        LongTermMemoryRecord.memory_key == memory_key,
                    )
                    result = await session.execute(stmt)
                    record = result.scalar_one_or_none()
                    if record:
                        await session.delete(record)
                        await session.commit()
            else:
                self._memory_store.pop(f"{agent_role}:{memory_key}", None)
            return True
        except Exception as e:
            logger.error("删除记忆失败", error=str(e))
            return False

    async def cleanup_low_value(self, min_importance: int = 3, max_records: int = 1000) -> int:
        """清理低价值记忆"""
        await self.initialize()

        deleted = 0
        try:
            if self._engine:
                async with self._session_factory() as session:
                    stmt = select(LongTermMemoryRecord).where(
                        LongTermMemoryRecord.importance < min_importance
                    ).order_by(LongTermMemoryRecord.access_count.asc()).limit(max_records)

                    result = await session.execute(stmt)
                    records = result.scalars().all()

                    for record in records:
                        await session.delete(record)
                        deleted += 1

                    await session.commit()
            logger.info("低价值记忆清理完成", deleted=deleted)
        except Exception as e:
            logger.error("清理失败", error=str(e))

        return deleted

    @staticmethod
    def _json_default(obj):
        if isinstance(obj, datetime):
            return obj.isoformat()
        if hasattr(obj, '__dict__'):
            return obj.__dict__
        return str(obj)
