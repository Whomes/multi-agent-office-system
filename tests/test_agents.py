"""
测试套件 - Agent核心功能测试
"""
import pytest
import asyncio
from unittest.mock import AsyncMock, MagicMock

from src.core.types import AgentRole, Message, Task, TaskType, TaskPriority
from src.agents.roles.intent_detector import IntentDetectorAgent
from src.agents.roles.email_executor import EmailExecutorAgent
from src.agents.roles.schedule_executor import ScheduleExecutorAgent
from src.agents.roles.minutes_executor import MinutesExecutorAgent
from src.memory.short_term import ShortTermMemory
from src.communication.bus import MessageBus


@pytest.fixture
def message_bus():
    return MessageBus()


@pytest.fixture
async def short_term_memory():
    memory = ShortTermMemory()
    await memory.initialize()
    return memory


@pytest.mark.asyncio
class TestIntentDetectorAgent:
    """意图识别Agent测试"""

    async def test_email_intent_detection(self, message_bus, short_term_memory):
        """测试邮件意图识别"""
        agent = IntentDetectorAgent(message_bus, short_term_memory)

        message = Message(
            msg_id="test_001",
            sender=AgentRole.INTENT_DETECTOR,
            receiver=AgentRole.INTENT_DETECTOR,
            content="帮我处理一下上周的邮件",
            task_id="task_001",
        )

        # 模拟处理
        await agent.process_message(message)

        # 验证记忆保存
        memory = await agent.get_memory(f"last_intent:{message.msg_id}")
        assert memory is not None
        assert memory["task_type"] == "email"

    async def test_schedule_intent_detection(self, message_bus, short_term_memory):
        """测试日程意图识别"""
        agent = IntentDetectorAgent(message_bus, short_term_memory)

        message = Message(
            msg_id="test_002",
            sender=AgentRole.INTENT_DETECTOR,
            receiver=AgentRole.INTENT_DETECTOR,
            content="帮我安排明天下午的会议",
            task_id="task_002",
        )

        await agent.process_message(message)
        memory = await agent.get_memory(f"last_intent:{message.msg_id}")
        assert memory["task_type"] == "schedule"

    def test_priority_detection(self, message_bus, short_term_memory):
        """测试优先级检测"""
        agent = IntentDetectorAgent(message_bus, short_term_memory)

        # 紧急
        assert agent._determine_priority("紧急会议").value == 1

        # 普通
        assert agent._determine_priority("安排一个会议").value == 3


@pytest.mark.asyncio
class TestEmailExecutorAgent:
    """邮件处理Agent测试"""

    async def test_email_classification(self, message_bus, short_term_memory):
        """测试邮件分类"""
        agent = EmailExecutorAgent(message_bus, short_term_memory)

        task = Task(
            task_id="email_test",
            task_type=TaskType.EMAIL,
            description="分类我的邮件",
            input_data={"action": "classify"},
        )

        result = await agent.execute_task(task)

        assert result.success is True
        assert result.output["action"] == "classify"
        assert "classified" in result.output

    async def test_email_filtering(self, message_bus, short_term_memory):
        """测试邮件筛选"""
        agent = EmailExecutorAgent(message_bus, short_term_memory)

        task = Task(
            task_id="filter_test",
            task_type=TaskType.EMAIL,
            description="筛选关于项目的邮件",
            input_data={"action": "filter", "keyword": "项目"},
        )

        result = await agent.execute_task(task)

        assert result.success is True
        assert result.output["matched_count"] >= 0


@pytest.mark.asyncio
class TestScheduleExecutorAgent:
    """日程管理Agent测试"""

    async def test_schedule_creation(self, message_bus, short_term_memory):
        """测试日程创建"""
        agent = ScheduleExecutorAgent(message_bus, short_term_memory)

        task = Task(
            task_id="schedule_create_test",
            task_type=TaskType.SCHEDULE,
            description="创建会议日程",
            input_data={
                "action": "create",
                "title": "项目评审",
                "start_time": "2024-01-15 10:00",
                "end_time": "2024-01-15 11:00",
            },
        )

        result = await agent.execute_task(task)

        assert result.success is True
        assert result.output["action"] == "create"

    async def test_schedule_query(self, message_bus, short_term_memory):
        """测试日程查询"""
        agent = ScheduleExecutorAgent(message_bus, short_term_memory)

        task = Task(
            task_id="schedule_query_test",
            task_type=TaskType.SCHEDULE,
            description="查询日程",
            input_data={"action": "query"},
        )

        result = await agent.execute_task(task)

        assert result.success is True
        assert result.output["total"] >= 0

    async def test_conflict_detection(self, message_bus, short_term_memory):
        """测试冲突检测"""
        agent = ScheduleExecutorAgent(message_bus, short_term_memory)

        task = Task(
            task_id="conflict_test",
            task_type=TaskType.SCHEDULE,
            description="检测日程冲突",
            input_data={
                "action": "conflict_check",
                "start_time": "2024-01-15 09:00",
                "end_time": "2024-01-15 10:00",
            },
        )

        result = await agent.execute_task(task)

        assert result.success is True
        assert "has_conflict" in result.output


@pytest.mark.asyncio
class TestMinutesExecutorAgent:
    """纪要生成Agent测试"""

    async def test_minutes_generation(self, message_bus, short_term_memory):
        """测试纪要生成"""
        agent = MinutesExecutorAgent(message_bus, short_term_memory)

        task = Task(
            task_id="minutes_test",
            task_type=TaskType.MEETING_MINUTES,
            description="生成会议纪要",
            input_data={
                "title": "Q1项目评审",
                "participants": ["张三", "李四"],
                "raw_content": "讨论了项目进度，决定采用方案A，需要在两周内完成开发。",
            },
        )

        result = await agent.execute_task(task)

        assert result.success is True
        assert result.output["action"] == "generate"
        assert "minutes" in result.output


@pytest.mark.asyncio
class TestMessageBus:
    """消息总线测试"""

    async def test_subscribe_and_publish(self):
        """测试订阅和发布"""
        bus = MessageBus()
        received = []

        async def handler(msg):
            received.append(msg)

        await bus.subscribe(AgentRole.EMAIL_EXECUTOR, handler)

        msg = Message(
            msg_id="test_msg",
            sender=AgentRole.INTENT_DETECTOR,
            receiver=AgentRole.EMAIL_EXECUTOR,
            content="测试消息",
        )

        await bus.publish(msg)
        await asyncio.sleep(0.1)

        assert len(received) == 1
        assert received[0].content == "测试消息"

    async def test_broadcast(self):
        """测试广播"""
        bus = MessageBus()
        received = []

        async def handler(msg):
            received.append(msg)

        await bus.subscribe_broadcast(handler)

        msg = Message(
            msg_id="broadcast_test",
            sender=AgentRole.INTENT_DETECTOR,
            receiver=None,
            content="广播消息",
        )

        await bus.publish_broadcast(msg)
        await asyncio.sleep(0.1)

        assert len(received) == 1


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
