"""
短期记忆 - Redis实现
存储当前任务上下文、高频访问数据
"""
import json
import asyncio
from typing import Optional, Any
from datetime import datetime, timedelta
import structlog

try:
    import redis.asyncio as aioredis
    REDIS_AVAILABLE = True
except ImportError:
    import redis as sync_redis
    REDIS_AVAILABLE = False

from ..config.settings import get_settings
from ..core.exceptions import MemoryError

logger = structlog.get_logger()


class ShortTermMemory:
    """
    短期记忆 - 基于Redis的快速存储

    特点：
    - 高性能读写
    - 自动过期
    - 支持复杂数据结构
    """

    def __init__(self):
        self.settings = get_settings()
        self._redis = None
        self._initialized = False

    async def initialize(self):
        """初始化Redis连接"""
        if self._initialized:
            return

        if REDIS_AVAILABLE:
            try:
                self._redis = aioredis.from_url(
                    f"redis://{self.settings.redis_host}:{self.settings.redis_port}/{self.settings.redis_db}",
                    password=self.settings.redis_password or None,
                    decode_responses=True,
                )
                await self._redis.ping()
                self._initialized = True
                logger.info("短期记忆Redis连接成功")
            except Exception as e:
                logger.error("Redis连接失败，短期记忆将使用内存模式", error=str(e))
                self._redis = None
                self._initialized = True

        # 内存回退
        if not self._redis:
            self._memory_store: dict[str, tuple[Any, Optional[datetime]]] = {}
            logger.warning("短期记忆使用内存回退模式（非持久化）")

    async def set(
        self,
        key: str,
        value: Any,
        expire_seconds: int = 3600,
    ) -> bool:
        """存储数据"""
        await self.initialize()

        try:
            if self._redis:
                serialized = json.dumps(value, default=self._json_default)
                await self._redis.setex(key, expire_seconds, serialized)
            else:
                self._memory_store[key] = (value, datetime.now() + timedelta(seconds=expire_seconds))
            return True
        except Exception as e:
            logger.error("短期记忆存储失败", key=key, error=str(e))
            return False

    async def get(self, key: str) -> Optional[Any]:
        """获取数据"""
        await self.initialize()

        try:
            if self._redis:
                value = await self._redis.get(key)
                if value:
                    return json.loads(value)
                return None
            else:
                entry = self._memory_store.get(key)
                if entry:
                    value, expire_at = entry
                    if expire_at is None or expire_at > datetime.now():
                        return value
                    else:
                        del self._memory_store[key]
                return None
        except Exception as e:
            logger.error("短期记忆读取失败", key=key, error=str(e))
            return None

    async def delete(self, key: str) -> bool:
        """删除数据"""
        await self.initialize()

        try:
            if self._redis:
                await self._redis.delete(key)
            else:
                self._memory_store.pop(key, None)
            return True
        except Exception as e:
            logger.error("短期记忆删除失败", key=key, error=str(e))
            return False

    async def exists(self, key: str) -> bool:
        """检查key是否存在"""
        await self.initialize()

        try:
            if self._redis:
                return await self._redis.exists(key) > 0
            else:
                entry = self._memory_store.get(key)
                if entry:
                    _, expire_at = entry
                    return expire_at is None or expire_at > datetime.now()
                return False
        except Exception as e:
            logger.error("短期记忆检查失败", key=key, error=str(e))
            return False

    async def get_many(self, pattern: str) -> dict[str, Any]:
        """批量获取匹配的key"""
        await self.initialize()

        results = {}
        try:
            if self._redis:
                keys = await self._redis.keys(pattern)
                if keys:
                    values = await self._redis.mget(keys)
                    for key, value in zip(keys, values):
                        if value:
                            results[key] = json.loads(value)
            else:
                for key, (value, expire_at) in self._memory_store.items():
                    if expire_at is None or expire_at > datetime.now():
                        if self._match_pattern(key, pattern):
                            results[key] = value
        except Exception as e:
            logger.error("批量获取失败", pattern=pattern, error=str(e))

        return results

    async def increment(self, key: str, amount: int = 1) -> int:
        """递增计数"""
        await self.initialize()

        try:
            if self._redis:
                return await self._redis.incrby(key, amount)
            else:
                entry = self._memory_store.get(key)
                current = entry[0] if entry else 0
                self._memory_store[key] = (current + amount, None)
                return current + amount
        except Exception as e:
            logger.error("递增失败", key=key, error=str(e))
            return 0

    async def close(self):
        """关闭连接"""
        if self._redis:
            await self._redis.close()

    @staticmethod
    def _json_default(obj):
        """JSON默认序列化"""
        if isinstance(obj, datetime):
            return obj.isoformat()
        if hasattr(obj, '__dict__'):
            return obj.__dict__
        return str(obj)

    @staticmethod
    def _match_pattern(key: str, pattern: str) -> bool:
        """简单通配符匹配"""
        import fnmatch
        return fnmatch.fnmatch(key, pattern)
