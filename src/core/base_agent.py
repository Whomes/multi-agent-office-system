"""
Agent基类 - 所有Agent的抽象基类
定义Agent的通用能力：消息收发、状态管理、工具调用
"""
from abc import ABC, abstractmethod
from typing import Optional
from datetime import datetime
import asyncio
import structlog

from ..core.types import AgentRole, AgentState, Message, Task, TaskResult
from ..communication.bus import MessageBus
from ..memory.short_term import ShortTermMemory
from ..memory.long_term import LongTermMemory

logger = structlog.get_logger()


class BaseAgent(ABC):
    """
    Agent抽象基类

    职责:
    - 管理Agent生命周期（启动、运行、停止）
    - 处理消息接收与发送
    - 维护Agent状态
    - 管理记忆系统
    """

    def __init__(
        self,
        role: AgentRole,
        message_bus: MessageBus,
        short_term_memory: ShortTermMemory,
        long_term_memory: Optional[LongTermMemory] = None,
        enable_monitoring: bool = True,
    ):
        self.role = role
        self.message_bus = message_bus
        self.short_term_memory = short_term_memory
        self.long_term_memory = long_term_memory
        self.enable_monitoring = enable_monitoring

        self._state = AgentState(role=role, capabilities=self.get_capabilities())
        self._running = False
        self._message_queue: asyncio.Queue[Message] = asyncio.Queue()
        self._handlers: dict[str, callable] = {}

        # 注册默认处理器
        self._register_default_handlers()

        logger.info("Agent初始化", role=self.role.value)

    @abstractmethod
    def get_capabilities(self) -> list[str]:
        """返回Agent支持的能力列表"""
        pass

    @abstractmethod
    async def process_message(self, message: Message) -> Optional[Message]:
        """
        处理接收到的消息

        Args:
            message: 收到的消息

        Returns:
            回复消息（可选）
        """
        pass

    @abstractmethod
    async def execute_task(self, task: Task) -> TaskResult:
        """
        执行具体任务

        Args:
            task: 任务对象

        Returns:
            任务执行结果
        """
        pass

    def _register_default_handlers(self):
        """注册默认消息处理器"""
        self.add_handler("text", self._handle_text_message)
        self.add_handler("tool_call", self._handle_tool_call)
        self.add_handler("result", self._handle_result)
        self.add_handler("error", self._handle_error)

    def add_handler(self, msg_type: str, handler: callable):
        """注册消息处理器"""
        self._handlers[msg_type] = handler

    async def _handle_text_message(self, message: Message):
        """处理文本消息"""
        return await self.process_message(message)

    async def _handle_tool_call(self, message: Message):
        """处理工具调用消息"""
        tool_name = message.tool_name
        if not tool_name:
            return Message(
                msg_id=self._generate_msg_id(),
                sender=self.role,
                receiver=message.sender,
                content="工具名称不能为空",
                msg_type="error",
                task_id=message.task_id,
                execution_state="failed",
            )
        try:
            result = await self._call_tool(tool_name, message.tool_params or {})
            return Message(
                msg_id=self._generate_msg_id(),
                sender=self.role,
                receiver=message.sender,
                content=str(result),
                msg_type="result",
                task_id=message.task_id,
                execution_state="completed",
            )
        except Exception as e:
            logger.error("工具执行失败", tool=tool_name, error=str(e))
            return Message(
                msg_id=self._generate_msg_id(),
                sender=self.role,
                receiver=message.sender,
                content=f"工具执行失败: {str(e)}",
                msg_type="error",
                task_id=message.task_id,
                execution_state="failed",
            )

    async def _handle_result(self, message: Message):
        """处理结果消息"""
        return await self.process_message(message)

    async def _handle_error(self, message: Message):
        """处理错误消息"""
        logger.error("收到错误消息", sender=message.sender, content=message.content)
        return None

    async def _call_tool(self, tool_name: str, params: dict) -> any:
        """调用工具（子类可重写）"""
        raise NotImplementedError(f"Agent {self.role.value} 未实现工具调用")

    async def start(self):
        """启动Agent"""
        if self._running:
            logger.warning("Agent已在运行中", role=self.role.value)
            return

        self._running = True
        self._state.status = "idle"
        logger.info("Agent已启动", role=self.role.value)

        # 启动消息处理循环
        asyncio.create_task(self._message_loop())

    async def stop(self):
        """停止Agent"""
        self._running = False
        self._state.status = "offline"
        logger.info("Agent已停止", role=self.role.value)

    async def send_message(self, message: Message):
        """发送消息到消息总线"""
        await self.message_bus.publish(message)
        logger.debug("消息已发送", sender=self.role.value, receiver=message.receiver)

    async def broadcast_message(self, message: Message):
        """广播消息给所有Agent"""
        await self.message_bus.publish_broadcast(message)

    async def receive_message(self, message: Message):
        """接收消息"""
        self._state.last_active_time = datetime.now()
        await self._message_queue.put(message)

    async def _message_loop(self):
        """消息处理循环"""
        while self._running:
            try:
                message = await asyncio.wait_for(self._message_queue.get(), timeout=1.0)
                await self._dispatch_message(message)
            except asyncio.TimeoutError:
                continue
            except Exception as e:
                logger.error("消息处理异常", role=self.role.value, error=str(e))

    async def _dispatch_message(self, message: Message):
        """分发消息到对应处理器"""
        handler = self._handlers.get(message.msg_type)
        if handler:
            try:
                self._state.status = "busy"
                result = await handler(message)
                if result:
                    await self.send_message(result)
            except Exception as e:
                logger.error("消息处理失败", role=self.role.value, error=str(e))
            finally:
                self._state.status = "idle"
        else:
            logger.warning("未找到消息处理器", msg_type=message.msg_type)

    async def update_memory(self, key: str, value: any):
        """更新短期记忆"""
        await self.short_term_memory.set(f"{self.role.value}:{key}", value)

    async def get_memory(self, key: str) -> Optional[any]:
        """获取短期记忆"""
        return await self.short_term_memory.get(f"{self.role.value}:{key}")

    @property
    def state(self) -> AgentState:
        return self._state

    def _generate_msg_id(self) -> str:
        """生成唯一消息ID"""
        import uuid
        return f"{self.role.value}_{uuid.uuid4().hex[:8]}"

    async def save_to_long_term(self, key: str, value: any):
        """保存到长期记忆"""
        if self.long_term_memory:
            await self.long_term_memory.save(self.role.value, key, value)

    async def load_from_long_term(self, key: str) -> Optional[any]:
        """从长期记忆加载"""
        if self.long_term_memory:
            return await self.long_term_memory.load(self.role.value, key)
        return None
