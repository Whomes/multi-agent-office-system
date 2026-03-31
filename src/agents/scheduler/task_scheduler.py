"""
任务调度Agent - 协同核心
基于契约网协议实现任务拆分与动态分配
"""
import asyncio
import time
from typing import Optional, Callable, Awaitable
from collections import defaultdict
import structlog

from ...core.base_agent import BaseAgent
from ...core.types import (
    AgentRole, Message, Task, TaskResult, TaskType, TaskStatus,
    TaskPriority, CollaborationMode
)

logger = structlog.get_logger()


class TaskSchedulerAgent(BaseAgent):
    """
    任务调度Agent - 多Agent协作的核心枢纽

    核心职责：
    - 任务拆分与分配
    - 协作模式决策（串行/并行/路由）
    - 依赖管理
    - 冲突消解
    - 结果汇总
    """

    def __init__(
        self,
        message_bus,
        short_term_memory,
        long_term_memory=None,
        enable_monitoring=True,
        conflict_mode: str = "priority",
    ):
        super().__init__(AgentRole.TASK_SCHEDULER, message_bus, short_term_memory, long_term_memory, enable_monitoring)
        self.conflict_mode = conflict_mode

        # 任务存储
        self._tasks: dict[str, Task] = {}
        self._task_results: dict[str, TaskResult] = {}
        self._task_dependencies: dict[str, list[str]] = defaultdict(list)

        # Agent能力注册表
        self._agent_capabilities: dict[AgentRole, list[str]] = {}

        # 任务完成回调
        self._completion_callbacks: list[Callable[[Task, TaskResult], Awaitable[None]]] = []

        logger.info("任务调度Agent初始化", conflict_mode=conflict_mode)

    def register_agent_capability(self, role: AgentRole, capabilities: list[str]):
        """注册Agent能力"""
        self._agent_capabilities[role] = capabilities
        logger.debug("Agent能力注册", role=role.value, capabilities=capabilities)

    def get_capabilities(self) -> list[str]:
        return [
            "task_splitting",
            "task_allocation",
            "dependency_management",
            "conflict_resolution",
            "result_aggregation",
        ]

    async def process_message(self, message: Message) -> Optional[Message]:
        """处理来自其他Agent的消息"""
        # 意图识别结果处理
        if message.metadata.get("task_type"):
            task_type = TaskType(message.metadata["task_type"])
            await self.dispatch_task(message, task_type)
        return None

    async def execute_task(self, task: Task) -> TaskResult:
        """执行调度任务"""
        start_time = time.time()

        try:
            task_type = TaskType(task.task_type.value)

            # 确定协作模式
            mode = self._decide_collaboration_mode(task)

            # 分发任务
            results = await self._dispatch_by_mode(task, mode)

            # 汇总结果
            aggregated = self._aggregate_results(results)

            return TaskResult(
                task_id=task.task_id,
                agent_role=self.role,
                success=True,
                output=aggregated,
                execution_time_ms=(time.time() - start_time) * 1000,
            )

        except Exception as e:
            logger.error("任务调度失败", task_id=task.task_id, error=str(e))
            return TaskResult(
                task_id=task.task_id,
                agent_role=self.role,
                success=False,
                output=None,
                error=str(e),
                execution_time_ms=(time.time() - start_time) * 1000,
            )

    async def dispatch_task(self, message: Message, task_type: TaskType):
        """分发任务到对应执行Agent"""
        # 任务拆分
        sub_tasks = self._split_task(message, task_type)

        # 决策协作模式
        mode = self._decide_collaboration_mode_by_type(task_type, len(sub_tasks))

        logger.info("任务分发", task_id=message.task_id, mode=mode.value, sub_tasks=len(sub_tasks))

        # 根据模式执行
        if mode == CollaborationMode.PARALLEL:
            await self._execute_parallel(sub_tasks)
        elif mode == CollaborationMode.ROUTING:
            await self._execute_routing(sub_tasks[0])
        else:
            await self._execute_serial(sub_tasks)

    def _decide_collaboration_mode(self, task: Task) -> CollaborationMode:
        """根据任务特性决定协作模式"""
        # 依赖检查
        if task.depends_on:
            return CollaborationMode.SERIAL

        # 多类型任务并行
        if isinstance(task.input_data.get("task_types"), list):
            if len(task.input_data["task_types"]) > 1:
                return CollaborationMode.PARALLEL

        return CollaborationMode.ROUTING

    def _decide_collaboration_mode_by_type(self, task_type: TaskType, sub_task_count: int) -> CollaborationMode:
        """根据任务类型决定协作模式"""
        if sub_task_count > 1:
            return CollaborationMode.PARALLEL

        # 路由模式：单任务分流
        if task_type in [TaskType.EMAIL, TaskType.SCHEDULE, TaskType.MEETING_MINUTES]:
            return CollaborationMode.ROUTING

        return CollaborationMode.SERIAL

    def _split_task(self, message: Message, task_type: TaskType) -> list[Task]:
        """拆分任务"""
        task_id = message.task_id or self._generate_task_id()

        # 根据任务类型决定是否需要拆分
        if task_type in [TaskType.EMAIL, TaskType.SCHEDULE, TaskType.MEETING_MINUTES]:
            return [Task(
                task_id=task_id,
                task_type=task_type,
                description=message.content,
                priority=TaskPriority(message.metadata.get("priority", 3)),
                source_agent=self.role,
                input_data=message.metadata,
            )]

        return [Task(
            task_id=task_id,
            task_type=task_type,
            description=message.content,
            priority=TaskPriority(message.metadata.get("priority", 3)),
            source_agent=self.role,
            input_data=message.metadata,
        )]

    def _allocate_agent(self, task: Task) -> AgentRole:
        """分配Agent（基于契约网协议）"""
        # 能力匹配
        task_capability_map = {
            TaskType.EMAIL: "email_processing",
            TaskType.SCHEDULE: "schedule_management",
            TaskType.MEETING_MINUTES: "minutes_generation",
            TaskType.TASK_ASSIGNMENT: "task_assignment",
        }

        required_cap = task_capability_map.get(task.task_type)
        if not required_cap:
            return AgentRole.EMAIL_EXECUTOR  # 默认

        for role, caps in self._agent_capabilities.items():
            if required_cap in caps:
                return role

        # 默认映射
        default_map = {
            TaskType.EMAIL: AgentRole.EMAIL_EXECUTOR,
            TaskType.SCHEDULE: AgentRole.SCHEDULE_EXECUTOR,
            TaskType.MEETING_MINUTES: AgentRole.MINUTES_EXECUTOR,
        }
        return default_map.get(task.task_type, AgentRole.EMAIL_EXECUTOR)

    async def _execute_serial(self, tasks: list[Task]):
        """串行执行"""
        for task in tasks:
            agent_role = self._allocate_agent(task)
            task.assigned_agent = agent_role
            self._tasks[task.task_id] = task

            result = await self._send_task_and_wait(task, agent_role)
            self._task_results[task.task_id] = result

            # 触发回调
            for callback in self._completion_callbacks:
                await callback(task, result)

    async def _execute_parallel(self, tasks: list[Task]):
        """并行执行"""
        async with asyncio.TaskGroup() as tg:
            for task in tasks:
                agent_role = self._allocate_agent(task)
                task.assigned_agent = agent_role
                self._tasks[task.task_id] = task

                tg.create_task(self._send_task_and_wait(task, agent_role))

    async def _execute_routing(self, task: Task):
        """路由执行"""
        agent_role = self._allocate_agent(task)
        task.assigned_agent = agent_role
        self._tasks[task.task_id] = task

        result = await self._send_task_and_wait(task, agent_role)
        self._task_results[task.task_id] = result

    async def _send_task_and_wait(self, task: Task, agent_role: AgentRole) -> TaskResult:
        """发送任务并等待结果"""
        task.status = TaskStatus.RUNNING

        msg = Message(
            msg_id=self._generate_msg_id(),
            sender=self.role,
            receiver=agent_role,
            content=task.description,
            task_id=task.task_id,
            msg_type="tool_call",
            tool_name="execute_task",
            tool_params=task.model_dump(),
            execution_state="running",
        )

        # 发送并等待响应
        response = await self.message_bus.send_and_wait(msg, timeout_seconds=120)

        if response and response.msg_type == "result":
            return TaskResult(
                task_id=task.task_id,
                agent_role=agent_role,
                success=response.execution_state == "completed",
                output=response.content,
                execution_time_ms=0,
            )

        return TaskResult(
            task_id=task.task_id,
            agent_role=agent_role,
            success=False,
            output=None,
            error="任务执行超时或失败",
            execution_time_ms=0,
        )

    def _aggregate_results(self, results: list[TaskResult]) -> dict:
        """汇总多Agent结果"""
        if not results:
            return {}

        if len(results) == 1:
            return {"result": results[0].output}

        return {
            "total_tasks": len(results),
            "successful": sum(1 for r in results if r.success),
            "failed": sum(1 for r in results if not r.success),
            "results": [r.output for r in results],
        }

    def register_completion_callback(self, callback: Callable[[Task, TaskResult], Awaitable[None]]):
        """注册任务完成回调"""
        self._completion_callbacks.append(callback)

    def get_task_status(self, task_id: str) -> Optional[Task]:
        """获取任务状态"""
        return self._tasks.get(task_id)

    def get_all_tasks(self) -> list[Task]:
        """获取所有任务"""
        return list(self._tasks.values())

    def _generate_task_id(self) -> str:
        """生成任务ID"""
        import uuid
        return f"task_{uuid.uuid4().hex[:12]}"
