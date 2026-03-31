"""
Kafka适配器 - 异步消息持久化与跨服务通信
"""
import json
import asyncio
from typing import Optional, Callable, Awaitable
from datetime import datetime
import structlog

try:
    from kafka import KafkaProducer, KafkaConsumer
    from kafka.errors import KafkaError
    KAFKA_AVAILABLE = True
except ImportError:
    KAFKA_AVAILABLE = False

from ..config.settings import get_settings
from ..core.types import Message

logger = structlog.get_logger()


class KafkaAdapter:
    """
    Kafka适配器 - 用于异步消息传输

    功能：
    - 异步消息发送（生产）
    - 异步消息消费（订阅）
    - 消息持久化
    """

    def __init__(self):
        self.settings = get_settings()
        self._producer: Optional[Any] = None
        self._consumers: dict[str, Any] = {}
        self._running = False

        if KAFKA_AVAILABLE:
            self._init_producer()
        else:
            logger.warning("Kafka库未安装，Kafka适配器将使用模拟模式")

    def _init_producer(self):
        """初始化Kafka生产者"""
        try:
            self._producer = KafkaProducer(
                bootstrap_servers=self.settings.kafka_bootstrap_servers,
                value_serializer=lambda v: json.dumps(v, default=self._json_serializer).encode('utf-8'),
                key_serializer=lambda k: k.encode('utf-8') if k else None,
                acks='all',
                retries=3,
            )
            logger.info("Kafka生产者初始化成功", servers=self.settings.kafka_bootstrap_servers)
        except Exception as e:
            logger.error("Kafka生产者初始化失败", error=str(e))
            self._producer = None

    async def send_async(self, topic: str, message: Message, key: Optional[str] = None):
        """异步发送消息到Kafka"""
        if not self._producer:
            logger.warning("Kafka生产者未初始化，消息未发送", topic=topic)
            return

        try:
            future = self._producer.send(
                topic,
                key=key or message.msg_id,
                value=message.model_dump(),
            )
            await asyncio.get_event_loop().run_in_executor(None, future.get, 10)
            logger.debug("Kafka消息发送成功", topic=topic, msg_id=message.msg_id)
        except Exception as e:
            logger.error("Kafka消息发送失败", topic=topic, error=str(e))

    def create_consumer(
        self,
        topic: str,
        group_id: str,
        callback: Callable[[Message], Awaitable[None]],
    ):
        """创建消费者"""
        if not KAFKA_AVAILABLE:
            logger.warning("Kafka库未安装，无法创建消费者")
            return None

        try:
            consumer = KafkaConsumer(
                topic,
                bootstrap_servers=self.settings.kafka_bootstrap_servers,
                group_id=group_id,
                value_deserializer=lambda m: json.loads(m.decode('utf-8')),
                auto_offset_reset='earliest',
                enable_auto_commit=False,
            )

            async def consume_loop():
                self._running = True
                logger.info("Kafka消费者已启动", topic=topic, group=group_id)

                while self._running:
                    try:
                        records = consumer.poll(timeout_ms=1000)
                        for tp, messages in records.items():
                            for msg in messages:
                                try:
                                    msg_dict = msg.value
                                    message = Message(**msg_dict)
                                    await callback(message)
                                except Exception as e:
                                    logger.error("消息处理失败", error=str(e))

                        consumer.commit()
                    except Exception as e:
                        logger.error("Kafka消费异常", topic=topic, error=str(e))

                consumer.close()

            return consume_loop

        except Exception as e:
            logger.error("Kafka消费者创建失败", topic=topic, error=str(e))
            return None

    async def start_consumers(self):
        """启动所有消费者"""
        pass

    async def stop(self):
        """停止所有消费者"""
        self._running = False
        if self._producer:
            self._producer.close()

    @staticmethod
    def _json_serializer(obj):
        """JSON序列化辅助"""
        if isinstance(obj, datetime):
            return obj.isoformat()
        raise TypeError(f"Object of type {type(obj)} is not JSON serializable")
