"""
意图识别Agent
负责解析用户指令，识别任务类型，提取核心需求
"""
import asyncio
import time
import re
from typing import Optional
import structlog

from ...core.base_agent import BaseAgent
from ...core.types import AgentRole, Message, Task, TaskResult, TaskType, TaskPriority

logger = structlog.get_logger()


class IntentDetectorAgent(BaseAgent):
    """
    意图识别Agent

    核心能力：
    - 文本意图解析
    - 任务类型识别
    - 关键信息提取
    - 任务标准化
    """

    def __init__(self, message_bus, short_term_memory, long_term_memory=None, enable_monitoring=True):
        super().__init__(AgentRole.INTENT_DETECTOR, message_bus, short_term_memory, long_term_memory, enable_monitoring)

        # 意图关键词映射
        self._intent_keywords = {
            TaskType.EMAIL: ["邮件", "email", "发邮件", "收邮件", "回复", "转发"],
            TaskType.SCHEDULE: ["日程", "calendar", "会议", "安排", "预约", "schedule"],
            TaskType.MEETING_MINUTES: ["纪要", "会议纪要", "minutes", "记录", "整理会议"],
            TaskType.TASK_ASSIGNMENT: ["分配", "任务", "指派", "安排给", "task"],
        }

    def get_capabilities(self) -> list[str]:
        return [
            "text_parsing",
            "intent_recognition",
            "entity_extraction",
            "task_classification",
        ]

    async def process_message(self, message: Message) -> Optional[Message]:
        """处理用户输入，识别意图"""
        user_input = message.content
        logger.info("意图识别开始", input=user_input[:100])

        # 意图识别
        task_type = self._classify_intent(user_input)

        # 实体提取
        entities = self._extract_entities(user_input)

        # 构建任务描述
        task_description = self._build_task_description(task_type, entities, user_input)

        # 确定优先级
        priority = self._determine_priority(user_input)

        # 保存到短期记忆
        await self.update_memory(f"last_intent:{message.msg_id}", {
            "task_type": task_type.value,
            "entities": entities,
            "original_input": user_input,
        })

        # 发送识别结果给调度Agent
        result_msg = Message(
            msg_id=self._generate_msg_id(),
            sender=self.role,
            receiver=AgentRole.TASK_SCHEDULER,
            content=task_description,
            task_id=message.task_id,
            msg_type="result",
            execution_state="completed",
            metadata={
                "task_type": task_type.value,
                "entities": entities,
                "priority": priority.value,
                "original_input": user_input,
            },
        )

        await self.send_message(result_msg)
        return None

    async def execute_task(self, task: Task) -> TaskResult:
        """执行意图识别任务"""
        start_time = time.time()

        try:
            task_type = self._classify_intent(task.description)
            entities = self._extract_entities(task.description)

            return TaskResult(
                task_id=task.task_id,
                agent_role=self.role,
                success=True,
                output={
                    "task_type": task_type.value,
                    "entities": entities,
                    "priority": self._determine_priority(task.description).value,
                },
                execution_time_ms=(time.time() - start_time) * 1000,
            )
        except Exception as e:
            logger.error("意图识别执行失败", task_id=task.task_id, error=str(e))
            return TaskResult(
                task_id=task.task_id,
                agent_role=self.role,
                success=False,
                output=None,
                error=str(e),
                execution_time_ms=(time.time() - start_time) * 1000,
            )

    def _classify_intent(self, text: str) -> TaskType:
        """基于关键词分类任务类型"""
        text_lower = text.lower()

        scores = {}
        for task_type, keywords in self._intent_keywords.items():
            score = sum(1 for kw in keywords if kw.lower() in text_lower)
            scores[task_type] = score

        if not any(scores.values()):
            return TaskType.UNKNOWN

        return max(scores, key=scores.get)

    def _extract_entities(self, text: str) -> dict:
        """提取关键实体"""
        entities = {}

        # 提取时间
        time_patterns = [
            r"(\d{4}[-/年]\d{1,2}[-/月]\d{1,2}[日]?)",
            r"(\d{1,2}[-/月]\d{1,2}[日]?)",
            r"(今天|明天|后天|下周|下个月)",
            r"(\d+点|\d+时)",
        ]
        for pattern in time_patterns:
            match = re.search(pattern, text)
            if match:
                entities["time"] = match.group(1)
                break

        # 提取人名
        name_patterns = [
            r"给(.+?)发",
            r"通知(.+?)的",
            r"安排(.+?)的",
        ]
        for pattern in name_patterns:
            match = re.search(pattern, text)
            if match:
                entities["person"] = match.group(1)
                break

        # 提取金额
        money_match = re.search(r"(\d+(?:\.\d+)?)\s*(?:元|块|千|万)", text)
        if money_match:
            entities["amount"] = money_match.group(1)

        # 提取主题/关键词
        subject_match = re.search(r"关于(.+?)[的，,]", text)
        if subject_match:
            entities["subject"] = subject_match.group(1)

        return entities

    def _build_task_description(self, task_type: TaskType, entities: dict, original: str) -> str:
        """构建标准化任务描述"""
        parts = [f"任务类型: {task_type.value}"]

        if entities.get("person"):
            parts.append(f"相关人员: {entities['person']}")
        if entities.get("time"):
            parts.append(f"时间: {entities['time']}")
        if entities.get("subject"):
            parts.append(f"主题: {entities['subject']}")

        parts.append(f"原始需求: {original}")

        return "\n".join(parts)

    def _determine_priority(self, text: str) -> TaskPriority:
        """判断任务优先级"""
        urgent_keywords = ["紧急", "立刻", "马上", "尽快", "asap", "urgent", "急"]
        high_keywords = ["重要", "优先", "高优先级", "尽快"]

        text_lower = text.lower()
        if any(kw in text_lower for kw in urgent_keywords):
            return TaskPriority.URGENT
        if any(kw in text_lower for kw in high_keywords):
            return TaskPriority.HIGH
        return TaskPriority.MEDIUM
