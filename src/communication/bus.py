"""
通信层 - 消息总线（Message Bus）
支持同步和异步通信模式
"""
import asyncio
from typing import Optional, Callable, Awaitable
from collections import defaultdict
import structlog

from ..core.types import Message, AgentRole

logger = structlog.get_logger()


class MessageBus:
    """
    消息总线 - Agent间通信的核心枢纽

    支持：
    - 点对点发送
    - 广播
    - 订阅/发布模式
    - 同步/异步通信
    """

    def __init__(self):
        # 订阅者：role -> list[callback]
        self._subscribers: dict[AgentRole, list[Callable[[Message], Awaitable[None]]]] = defaultdict(list)
        # 广播订阅者：收到所有消息
        self._broadcast_subscribers: list[Callable[[Message], Awaitable[None]]] = []
        # 同步响应存储
        self._response_queues: dict[str, asyncio.Queue[Message]] = {}
        # 锁
        self._lock = asyncio.Lock()

        logger.info("MessageBus初始化完成")

    async def subscribe(self, agent_role: AgentRole, callback: Callable[[Message], Awaitable[None]]):
        """订阅特定Agent的消息"""
        async with self._lock:
            self._subscribers[agent_role].append(callback)
            logger.debug("订阅成功", subscriber=agent_role.value)

    async def subscribe_broadcast(self, callback: Callable[[Message], Awaitable[None]]):
        """订阅所有广播消息"""
        async with self._lock:
            self._broadcast_subscribers.append(callback)

    async def unsubscribe(self, agent_role: AgentRole, callback: Callable[[Message], Awaitable[None]]):
        """取消订阅"""
        async with self._lock:
            if agent_role in self._subscribers:
                self._subscribers[agent_role].remove(callback)

    async def publish(self, message: Message):
        """发布消息到指定接收者"""
        # 点对点发送
        if message.receiver:
            await self._deliver_to_agent(message.receiver, message)

        # 广播消息
        if message.receiver is None:
            await self._deliver_broadcast(message)

    async def publish_broadcast(self, message: Message):
        """广播消息给所有订阅者"""
        message.receiver = None  # 清除接收者表示广播
        await self._deliver_broadcast(message)

    async def send_and_wait(
        self,
        message: Message,
        timeout_seconds: float = 30.0
    ) -> Optional[Message]:
        """
        发送消息并等待响应（同步通信）

        Args:
            message: 要发送的消息
            timeout_seconds: 超时时间

        Returns:
            响应消息
        """
        response_queue: asyncio.Queue[Message] = asyncio.Queue()
        self._response_queues[message.msg_id] = response_queue

        try:
            await self.publish(message)

            try:
                response = await asyncio.wait_for(response_queue.get(), timeout=timeout_seconds)
                return response
            except asyncio.TimeoutError:
                logger.warning("消息等待超时", msg_id=message.msg_id)
                return None
        finally:
            del self._response_queues[message.msg_id]

    async def _deliver_to_agent(self, receiver: AgentRole, message: Message):
        """投递消息给特定Agent"""
        if receiver in self._subscribers:
            for callback in self._subscribers[receiver]:
                try:
                    await callback(message)
                except Exception as e:
                    logger.error("消息投递失败", receiver=receiver.value, error=str(e))

    async def _deliver_broadcast(self, message: Message):
        """投递广播消息"""
        for callback in self._broadcast_subscribers:
            try:
                await callback(message)
            except Exception as e:
                logger.error("广播消息投递失败", error=str(e))

    async def handle_response(self, original_msg_id: str, response: Message):
        """处理响应消息（供Agent调用）"""
        if original_msg_id in self._response_queues:
            await self._response_queues[original_msg_id].put(response)

    def get_subscriber_count(self) -> int:
        """获取订阅者数量"""
        return len(self._broadcast_subscribers) + sum(len(v) for v in self._subscribers.values())
