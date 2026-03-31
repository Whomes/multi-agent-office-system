"""
结果审核Agent
负责校验各Agent执行结果，修正格式错误，确保输出符合标准
"""
import time
from typing import Optional
import structlog

from ...core.base_agent import BaseAgent
from ...core.types import AgentRole, Message, Task, TaskResult

logger = structlog.get_logger()


class ResultReviewerAgent(BaseAgent):
    """
    结果审核Agent

    核心能力：
    - 格式校验
    - 内容审核
    - 错误修正
    - 标准对齐
    """

    def __init__(self, message_bus, short_term_memory, long_term_memory=None, enable_monitoring=True):
        super().__init__(AgentRole.RESULT_REVIEWER, message_bus, short_term_memory, long_term_memory, enable_monitoring)

        # 审核标准
        self._standards = {
            "email": {
                "required_fields": ["to", "subject", "body"],
                "max_length": 5000,
            },
            "schedule": {
                "required_fields": ["title", "start_time", "end_time"],
            },
            "minutes": {
                "required_fields": ["title", "decisions", "action_items"],
                "min_decisions": 1,
            },
        }

    def get_capabilities(self) -> list[str]:
        return [
            "result_review",
            "format_validation",
            "error_correction",
            "standard_compliance",
        ]

    async def process_message(self, message: Message) -> Optional[Message]:
        """处理结果审核请求"""
        return None

    async def execute_task(self, task: Task) -> TaskResult:
        """执行结果审核"""
        start_time = time.time()

        try:
            review_result = await self._review_result(task)

            if review_result["passed"]:
                return TaskResult(
                    task_id=task.task_id,
                    agent_role=self.role,
                    success=True,
                    output=review_result,
                    execution_time_ms=(time.time() - start_time) * 1000,
                )
            else:
                # 修正后重新审核
                corrected = await self._correct_errors(task, review_result)
                return TaskResult(
                    task_id=task.task_id,
                    agent_role=self.role,
                    success=corrected["passed"],
                    output=corrected,
                    execution_time_ms=(time.time() - start_time) * 1000,
                )

        except Exception as e:
            logger.error("结果审核失败", task_id=task.task_id, error=str(e))
            return TaskResult(
                task_id=task.task_id,
                agent_role=self.role,
                success=False,
                output=None,
                error=str(e),
                execution_time_ms=(time.time() - start_time) * 1000,
            )

    async def _review_result(self, task: Task) -> dict:
        """审核结果"""
        result_data = task.input_data.get("result_data", {})
        result_type = task.input_data.get("result_type", "general")

        issues = []
        warnings = []
        score = 100

        # 格式校验
        standard = self._standards.get(result_type, {})
        if standard.get("required_fields"):
            for field in standard["required_fields"]:
                if field not in result_data or not result_data[field]:
                    issues.append(f"缺少必填字段: {field}")
                    score -= 20

        # 内容校验
        if result_type == "email":
            body = result_data.get("body", "")
            if len(body) > standard.get("max_length", 5000):
                warnings.append(f"内容过长 ({len(body)}/{standard['max_length']})")
                score -= 5

        elif result_type == "minutes":
            decisions = result_data.get("decisions", [])
            if len(decisions) < standard.get("min_decisions", 1):
                warnings.append("缺少决策事项")
                score -= 15

        passed = len(issues) == 0 and score >= 70

        return {
            "passed": passed,
            "score": max(0, score),
            "issues": issues,
            "warnings": warnings,
            "result_type": result_type,
            "needs_correction": len(issues) > 0,
        }

    async def _correct_errors(self, task: Task, review_result: dict) -> dict:
        """修正错误"""
        result_data = task.input_data.get("result_data", {})
        issues = review_result.get("issues", [])
        result_type = task.input_data.get("result_type", "general")

        corrections_applied = []

        for issue in issues:
            if "缺少必填字段" in issue:
                field = issue.split(": ")[1] if ": " in issue else None
                if field == "body" and "body" not in result_data:
                    result_data["body"] = "[待补充内容]"
                    corrections_applied.append(f"已补充缺失字段: body")

                elif field == "title" and "title" not in result_data:
                    result_data["title"] = "未命名"
                    corrections_applied.append(f"已补充缺失字段: title")

        # 重新审核
        new_review = await self._review_result(task)
        new_review["corrections_applied"] = corrections_applied
        new_review["auto_corrected"] = True

        return new_review

    async def _call_tool(self, tool_name: str, params: dict) -> any:
        """调用审核工具"""
        if tool_name == "review":
            return await self._review_result(Task(**params))
        return None
