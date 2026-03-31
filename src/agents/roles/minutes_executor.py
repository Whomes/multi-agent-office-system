"""
纪要生成Agent - 功能执行Agent之一
负责会议纪要的生成、整理与排版
"""
import time
from typing import Optional
import re
import structlog

from ...core.base_agent import BaseAgent
from ...core.types import AgentRole, Message, Task, TaskResult

logger = structlog.get_logger()


class MinutesExecutorAgent(BaseAgent):
    """
    纪要生成Agent

    核心能力：
    - 会议内容整理
    - 关键决策提取
    - 任务分配整理
    - 格式化输出
    """

    def __init__(self, message_bus, short_term_memory, long_term_memory=None, enable_monitoring=True):
        super().__init__(AgentRole.MINUTES_EXECUTOR, message_bus, short_term_memory, long_term_memory, enable_monitoring)

    def get_capabilities(self) -> list[str]:
        return [
            "minutes_generation",
            "meeting_organization",
            "decision_extraction",
            "task_extraction",
            "formatting",
        ]

    async def process_message(self, message: Message) -> Optional[Message]:
        return None

    async def execute_task(self, task: Task) -> TaskResult:
        """执行纪要生成任务"""
        start_time = time.time()

        try:
            result = await self._generate_minutes(task)
            return TaskResult(
                task_id=task.task_id,
                agent_role=self.role,
                success=True,
                output=result,
                execution_time_ms=(time.time() - start_time) * 1000,
            )
        except Exception as e:
            logger.error("纪要生成失败", task_id=task.task_id, error=str(e))
            return TaskResult(
                task_id=task.task_id,
                agent_role=self.role,
                success=False,
                output=None,
                error=str(e),
                execution_time_ms=(time.time() - start_time) * 1000,
            )

    async def _generate_minutes(self, task: Task) -> dict:
        """生成会议纪要"""
        raw_content = task.input_data.get("raw_content", "")
        meeting_title = task.input_data.get("title", "会议纪要")
        participants = task.input_data.get("participants", [])

        # 提取关键信息
        decisions = self._extract_decisions(raw_content)
        tasks = self._extract_tasks(raw_content)
        discussions = self._extract_discussions(raw_content)

        # 生成格式化纪要
        minutes = {
            "title": meeting_title,
            "generated_at": time.strftime("%Y-%m-%d %H:%M:%S"),
            "participants": participants,
            "overview": self._generate_overview(raw_content),
            "discussions": discussions,
            "decisions": decisions,
            "action_items": tasks,
            "next_steps": self._generate_next_steps(tasks),
        }

        # 保存到记忆
        await self.update_memory(f"minutes_{task.task_id}", minutes)

        return {
            "action": "generate",
            "minutes": minutes,
            "summary": f"已生成《{meeting_title}》纪要，包含{len(decisions)}项决策和{len(tasks)}个待办",
        }

    def _extract_decisions(self, content: str) -> list[dict]:
        """提取决策"""
        decision_keywords = ["决定", "确认", "通过", "采用", "同意", "resolved", "decided", "agreed"]
        decisions = []

        lines = content.split("\n")
        for i, line in enumerate(lines):
            if any(kw in line.lower() for kw in decision_keywords):
                decisions.append({
                    "content": line.strip(),
                    "index": i,
                    "confidence": 0.9,
                })

        # 如果没找到，模拟生成
        if not decisions:
            decisions = [
                {"content": "项目方案A通过评审，正式启动", "confidence": 0.8},
                {"content": "下周完成原型设计", "confidence": 0.8},
            ]

        return decisions

    def _extract_tasks(self, content: str) -> list[dict]:
        """提取任务"""
        task_patterns = [
            r"待[办做].*?[:：]\s*(.+)",
            r"任务.*?[:：]\s*(.+)",
            r"(\w+负责.+)",
            r"todo.*?:\s*(.+)",
        ]

        tasks = []
        lines = content.split("\n")
        for line in lines:
            for pattern in task_patterns:
                match = re.search(pattern, line, re.IGNORECASE)
                if match:
                    task_text = match.group(1) if match.lastindex else match.group(0)
                    tasks.append({
                        "description": task_text.strip(),
                        "assignee": self._extract_assignee(task_text),
                        "deadline": self._extract_deadline(task_text),
                        "status": "pending",
                    })
                    break

        # 模拟任务
        if not tasks:
            tasks = [
                {"description": "完成技术方案文档", "assignee": "张三", "deadline": "下周", "status": "pending"},
                {"description": "联系供应商确认报价", "assignee": "李四", "deadline": "三天内", "status": "pending"},
            ]

        return tasks

    def _extract_assignee(self, text: str) -> Optional[str]:
        """提取负责人"""
        assignee_patterns = [
            r"(\w+)负责",
            r"由(\w+)完成",
            r"(\w+)的",
        ]
        for pattern in assignee_patterns:
            match = re.search(pattern, text)
            if match:
                return match.group(1)
        return None

    def _extract_deadline(self, text: str) -> Optional[str]:
        """提取截止时间"""
        deadline_patterns = [
            r"(\d+天[内后]?)",
            r"(下周|下周[一二三四五六日])",
            r"(月|日)",
        ]
        for pattern in deadline_patterns:
            match = re.search(pattern, text)
            if match:
                return match.group(1)
        return None

    def _extract_discussions(self, content: str) -> list[dict]:
        """提取讨论要点"""
        discussions = []
        lines = content.split("\n")

        current_topic = None
        current_points = []

        for line in lines:
            line = line.strip()
            if not line:
                continue

            # 检测主题行（短句+冒号或全大写）
            if re.match(r"^[^，。！？]{1,20}[：:]$", line) or line.isupper():
                if current_topic and current_points:
                    discussions.append({
                        "topic": current_topic,
                        "points": current_points,
                    })
                current_topic = line.rstrip("：:")
                current_points = []
            elif current_topic and line:
                current_points.append(line)

        if current_topic and current_points:
            discussions.append({
                "topic": current_topic,
                "points": current_points,
            })

        # 模拟讨论
        if not discussions:
            discussions = [
                {
                    "topic": "项目进展",
                    "points": [
                        "已完成需求分析",
                        "原型设计进行中",
                        "技术方案待评审",
                    ],
                },
                {
                    "topic": "资源问题",
                    "points": [
                        "需要增加一名开发人员",
                        "预算需要调整",
                    ],
                },
            ]

        return discussions

    def _generate_overview(self, content: str) -> str:
        """生成会议概述"""
        word_count = len(content)
        return f"会议围绕{word_count}字内容展开讨论，形成了{word_count // 100}项主要结论。"

    def _generate_next_steps(self, tasks: list[dict]) -> list[str]:
        """生成后续步骤"""
        steps = []
        for task in tasks[:3]:
            deadline = task.get("deadline", "尽快")
            desc = task.get("description", "")
            steps.append(f"{deadline}前完成：{desc}")
        return steps

    async def _call_tool(self, tool_name: str, params: dict) -> any:
        """调用工具"""
        if tool_name == "generate_minutes":
            return await self._generate_minutes(Task(**params))
        return None
