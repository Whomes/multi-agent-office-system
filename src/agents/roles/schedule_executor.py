"""
日程管理Agent - 功能执行Agent之一
负责日程的创建、查询、冲突检测等
"""
import time
from typing import Optional
from datetime import datetime, timedelta
import structlog

from ...core.base_agent import BaseAgent
from ...core.types import AgentRole, Message, Task, TaskResult, TaskType

logger = structlog.get_logger()


class ScheduleExecutorAgent(BaseAgent):
    """
    日程管理Agent

    核心能力：
    - 日程创建与修改
    - 日程查询
    - 冲突检测
    - 日程提醒
    """

    def __init__(self, message_bus, short_term_memory, long_term_memory=None, enable_monitoring=True):
        super().__init__(AgentRole.SCHEDULE_EXECUTOR, message_bus, short_term_memory, long_term_memory, enable_monitoring)

        # 模拟日程存储
        self._schedules: list[dict] = self._get_mock_schedules()

    def get_capabilities(self) -> list[str]:
        return [
            "schedule_management",
            "schedule_creation",
            "conflict_detection",
            "calendar_integration",
            "meeting_arrangement",
        ]

    async def process_message(self, message: Message) -> Optional[Message]:
        return None

    async def execute_task(self, task: Task) -> TaskResult:
        """执行日程管理任务"""
        start_time = time.time()

        try:
            result = await self._process_schedule_task(task)
            return TaskResult(
                task_id=task.task_id,
                agent_role=self.role,
                success=True,
                output=result,
                execution_time_ms=(time.time() - start_time) * 1000,
            )
        except Exception as e:
            logger.error("日程处理失败", task_id=task.task_id, error=str(e))
            return TaskResult(
                task_id=task.task_id,
                agent_role=self.role,
                success=False,
                output=None,
                error=str(e),
                execution_time_ms=(time.time() - start_time) * 1000,
            )

    async def _process_schedule_task(self, task: Task) -> dict:
        """处理日程任务"""
        desc = task.description.lower()

        if any(kw in desc for kw in ["创建", "添加", "新增", "create", "add"]):
            return await self._create_schedule(task)
        elif any(kw in desc for kw in ["查询", "查看", "query", "check"]):
            return await self._query_schedules(task)
        elif any(kw in desc for kw in ["冲突", "conflict"]):
            return await self._check_conflict(task)
        elif any(kw in desc for kw in ["修改", "更新", "update"]):
            return await self._update_schedule(task)
        else:
            return await self._handle_general_schedule(task)

    async def _create_schedule(self, task: Task) -> dict:
        """创建日程"""
        schedule_data = task.input_data

        # 冲突检测
        conflicts = self._detect_conflicts(
            schedule_data.get("start_time"),
            schedule_data.get("end_time"),
        )

        if conflicts:
            return {
                "action": "create_with_conflict",
                "schedule": schedule_data,
                "conflicts": conflicts,
                "warning": "检测到日程冲突，请确认是否继续",
            }

        new_schedule = {
            "id": f"schedule_{len(self._schedules) + 1}",
            **schedule_data,
            "created_at": datetime.now().isoformat(),
        }
        self._schedules.append(new_schedule)

        return {
            "action": "create",
            "schedule": new_schedule,
            "status": "created",
        }

    async def _query_schedules(self, task: Task) -> dict:
        """查询日程"""
        date_from = task.input_data.get("date_from")
        date_to = task.input_data.get("date_to")
        participant = task.input_data.get("participant")

        results = []
        for schedule in self._schedules:
            match = True

            if date_from and schedule.get("start_time", "") < date_from:
                match = False
            if date_to and schedule.get("end_time", "") > date_to:
                match = False
            if participant and participant not in schedule.get("participants", []):
                match = False

            if match:
                results.append(schedule)

        return {
            "action": "query",
            "total": len(results),
            "schedules": results,
        }

    def _detect_conflicts(self, start_time: str, end_time: str, exclude_id: str = None) -> list[dict]:
        """检测日程冲突"""
        conflicts = []

        for schedule in self._schedules:
            if exclude_id and schedule.get("id") == exclude_id:
                continue

            # 简化的时间比较
            if schedule.get("start_time") and start_time:
                # 这里应该用真实的时间解析
                if schedule.get("start_time") == start_time:
                    conflicts.append(schedule)

        return conflicts

    async def _check_conflict(self, task: Task) -> dict:
        """冲突检测"""
        start_time = task.input_data.get("start_time")
        end_time = task.input_data.get("end_time")

        conflicts = self._detect_conflicts(start_time, end_time)

        return {
            "action": "conflict_check",
            "has_conflict": len(conflicts) > 0,
            "conflicts": conflicts,
            "suggestions": self._generate_conflict_suggestions(conflicts) if conflicts else [],
        }

    def _generate_conflict_suggestions(self, conflicts: list[dict]) -> list[str]:
        """生成冲突解决建议"""
        suggestions = []
        for conflict in conflicts[:3]:
            suggestions.append(
                f"与「{conflict.get('title', '未知日程')}」"
                f"({conflict.get('start_time', '')} ~ {conflict.get('end_time', '')})冲突"
            )
        return suggestions

    async def _update_schedule(self, task: Task) -> dict:
        """更新日程"""
        schedule_id = task.input_data.get("schedule_id")
        updates = task.input_data.get("updates", {})

        for schedule in self._schedules:
            if schedule.get("id") == schedule_id:
                schedule.update(updates)
                return {
                    "action": "update",
                    "schedule": schedule,
                    "status": "updated",
                }

        return {
            "action": "update",
            "status": "not_found",
            "message": f"未找到日程 {schedule_id}",
        }

    async def _handle_general_schedule(self, task: Task) -> dict:
        """通用日程处理"""
        return {
            "action": "general",
            "processed": True,
            "total_schedules": len(self._schedules),
        }

    def _get_mock_schedules(self) -> list[dict]:
        """获取模拟日程数据"""
        base_date = datetime.now().strftime("%Y-%m-%d")
        return [
            {
                "id": "schedule_1",
                "title": "项目评审会议",
                "start_time": f"{base_date} 09:00",
                "end_time": f"{base_date} 10:00",
                "participants": ["张三", "李四", "王五"],
                "location": "会议室A",
                "description": "Q1项目进度评审",
            },
            {
                "id": "schedule_2",
                "title": "客户电话会议",
                "start_time": f"{base_date} 14:00",
                "end_time": f"{base_date} 15:00",
                "participants": ["销售团队"],
                "location": "电话会议",
                "description": "与重要客户讨论合作方案",
            },
            {
                "id": "schedule_3",
                "title": "技术分享会",
                "start_time": f"{base_date} 16:00",
                "end_time": f"{base_date} 17:00",
                "participants": ["技术部全员"],
                "location": "会议室B",
                "description": "AI Agent技术分享",
            },
        ]

    async def _call_tool(self, tool_name: str, params: dict) -> any:
        """调用日程工具"""
        if tool_name == "create_event":
            return await self._create_schedule(Task(**params))
        elif tool_name == "query_events":
            return await self._query_schedules(Task(**params))
        return None
