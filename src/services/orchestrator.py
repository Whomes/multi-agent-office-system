"""
服务层 - 核心Orchestrator（编排器）
整合所有Agent，统一对外提供智能办公服务
"""
import asyncio
import time
import uuid
from typing import Optional
import structlog

from ..core.types import AgentRole, Message, Task, TaskType, TaskStatus, CollaborationMode
from ..core.exceptions import AgentSystemError
from ..communication.bus import MessageBus
from ..memory.short_term import ShortTermMemory
from ..memory.long_term import LongTermMemory
from ..agents.roles.intent_detector import IntentDetectorAgent
from ..agents.scheduler.task_scheduler import TaskSchedulerAgent
from ..agents.roles.email_executor import EmailExecutorAgent
from ..agents.roles.schedule_executor import ScheduleExecutorAgent
from ..agents.roles.minutes_executor import MinutesExecutorAgent
from ..agents.roles.result_reviewer import ResultReviewerAgent

logger = structlog.get_logger()


class OfficeOrchestrator:
    """
    智能办公系统编排器

    整合5个Agent，统一协调任务执行流程：
    1. 意图识别Agent → 解析用户指令
    2. 任务调度Agent → 拆分分配任务
    3. 功能执行Agent → 执行具体任务
    4. 结果审核Agent → 校验输出质量
    """

    def __init__(self, enable_monitoring: bool = True):
        # 初始化组件
        self.message_bus = MessageBus()
        self.short_term_memory = ShortTermMemory()
        self.long_term_memory = LongTermMemory()
        self.enable_monitoring = enable_monitoring

        # Agent注册表
        self.agents: dict[AgentRole, any] = {}

        # 系统状态
        self._initialized = False
        self._running = False

        logger.info("OfficeOrchestrator创建")

    async def initialize(self):
        """初始化所有Agent"""
        if self._initialized:
            logger.warning("Orchestrator已初始化")
            return

        logger.info("开始初始化Agent系统...")

        # 初始化记忆系统
        await self.short_term_memory.initialize()
        await self.long_term_memory.initialize()

        # 创建并注册Agent
        self.agents[AgentRole.INTENT_DETECTOR] = IntentDetectorAgent(
            message_bus=self.message_bus,
            short_term_memory=self.short_term_memory,
            long_term_memory=self.long_term_memory,
            enable_monitoring=self.enable_monitoring,
        )

        self.agents[AgentRole.TASK_SCHEDULER] = TaskSchedulerAgent(
            message_bus=self.message_bus,
            short_term_memory=self.short_term_memory,
            long_term_memory=self.long_term_memory,
            enable_monitoring=self.enable_monitoring,
        )

        self.agents[AgentRole.EMAIL_EXECUTOR] = EmailExecutorAgent(
            message_bus=self.message_bus,
            short_term_memory=self.short_term_memory,
            long_term_memory=self.long_term_memory,
            enable_monitoring=self.enable_monitoring,
        )

        self.agents[AgentRole.SCHEDULE_EXECUTOR] = ScheduleExecutorAgent(
            message_bus=self.message_bus,
            short_term_memory=self.short_term_memory,
            long_term_memory=self.long_term_memory,
            enable_monitoring=self.enable_monitoring,
        )

        self.agents[AgentRole.MINUTES_EXECUTOR] = MinutesExecutorAgent(
            message_bus=self.message_bus,
            short_term_memory=self.short_term_memory,
            long_term_memory=self.long_term_memory,
            enable_monitoring=self.enable_monitoring,
        )

        self.agents[AgentRole.RESULT_REVIEWER] = ResultReviewerAgent(
            message_bus=self.message_bus,
            short_term_memory=self.short_term_memory,
            long_term_memory=self.long_term_memory,
            enable_monitoring=self.enable_monitoring,
        )

        # 注册Agent能力到调度器
        scheduler = self.agents[AgentRole.TASK_SCHEDULER]
        for role, agent in self.agents.items():
            scheduler.register_agent_capability(role, agent.get_capabilities())

        # 订阅消息
        for role, agent in self.agents.items():
            await self.message_bus.subscribe(role, agent.receive_message)

        # 启动所有Agent
        for agent in self.agents.values():
            await agent.start()

        self._initialized = True
        logger.info("Agent系统初始化完成", agent_count=len(self.agents))

    async def shutdown(self):
        """关闭所有Agent"""
        logger.info("正在关闭Agent系统...")

        for agent in self.agents.values():
            await agent.stop()

        await self.short_term_memory.close()

        self._running = False
        self._initialized = False
        logger.info("Agent系统已关闭")

    async def process_request(self, user_input: str, context: Optional[dict] = None) -> dict:
        """
        处理用户请求（主入口）

        Args:
            user_input: 用户输入
            context: 额外上下文

        Returns:
            处理结果
        """
        if not self._initialized:
            await self.initialize()

        request_id = f"req_{uuid.uuid4().hex[:8]}"
        start_time = time.time()

        logger.info("收到用户请求", request_id=request_id, input=user_input[:50])

        try:
            # 1. 构建意图识别消息
            intent_msg = Message(
                msg_id=request_id,
                sender=AgentRole.INTENT_DETECTOR,  # 临时sender，实际处理时会替换
                receiver=AgentRole.INTENT_DETECTOR,
                content=user_input,
                task_id=request_id,
                metadata=context or {},
            )

            # 2. 意图识别
            intent_agent = self.agents[AgentRole.INTENT_DETECTOR]
            await intent_agent.receive_message(intent_msg)

            # 3. 等待调度结果（简化处理，实际用回调）
            await asyncio.sleep(0.5)

            # 4. 获取任务结果
            result = await self._collect_result(request_id)

            # 5. 结果审核
            if result:
                reviewed = await self._review_result(request_id, result)

            execution_time = (time.time() - start_time) * 1000

            return {
                "success": True,
                "request_id": request_id,
                "input": user_input,
                "result": result or {"status": "processed"},
                "execution_time_ms": execution_time,
            }

        except Exception as e:
            logger.error("请求处理失败", request_id=request_id, error=str(e))
            return {
                "success": False,
                "request_id": request_id,
                "error": str(e),
                "execution_time_ms": (time.time() - start_time) * 1000,
            }

    async def _collect_result(self, request_id: str) -> Optional[dict]:
        """收集任务执行结果"""
        # 从记忆系统获取结果
        result = await self.short_term_memory.get(f"result:{request_id}")
        return result

    async def _review_result(self, request_id: str, result: dict) -> dict:
        """审核结果"""
        reviewer = self.agents[AgentRole.RESULT_REVIEWER]

        task = Task(
            task_id=f"review_{request_id}",
            task_type=TaskType.ROUTING,
            description="结果审核",
            input_data={
                "result_data": result,
                "result_type": result.get("type", "general"),
            },
        )

        review_result = await reviewer.execute_task(task)
        return review_result.output if review_result.success else result

    async def execute_direct_task(self, task: Task) -> dict:
        """直接执行指定任务（绕过意图识别）"""
        if not self._initialized:
            await self.initialize()

        scheduler = self.agents[AgentRole.TASK_SCHEDULER]
        result = await scheduler.execute_task(task)

        return {
            "success": result.success,
            "output": result.output,
            "error": result.error,
            "execution_time_ms": result.execution_time_ms,
        }

    def get_agent_status(self) -> dict:
        """获取所有Agent状态"""
        status = {}
        for role, agent in self.agents.items():
            state = agent.state
            status[role.value] = {
                "status": state.status,
                "current_task": state.current_task_id,
                "total_completed": state.total_tasks_completed,
                "total_failed": state.total_tasks_failed,
            }
        return status

    async def health_check(self) -> dict:
        """健康检查"""
        if not self._initialized:
            return {"healthy": False, "reason": "not_initialized"}

        agent_health = {}
        all_healthy = True

        for role, agent in self.agents.items():
            state = agent.state
            healthy = state.status != "error" and state.status != "offline"
            agent_health[role.value] = {
                "healthy": healthy,
                "status": state.status,
            }
            if not healthy:
                all_healthy = False

        return {
            "healthy": all_healthy,
            "initialized": self._initialized,
            "agents": agent_health,
        }
