"""
邮件处理Agent - 功能执行Agent之一
负责邮件的分类、筛选、回复等操作
"""
import time
import asyncio
from typing import Optional
import structlog

from ...core.base_agent import BaseAgent
from ...core.types import AgentRole, Message, Task, TaskResult, TaskType

logger = structlog.get_logger()


class EmailExecutorAgent(BaseAgent):
    """
    邮件处理Agent

    核心能力：
    - 邮件分类（重要/普通/垃圾）
    - 邮件筛选与搜索
    - 自动回复生成
    - 邮件摘要提取
    """

    def __init__(self, message_bus, short_term_memory, long_term_memory=None, enable_monitoring=True):
        super().__init__(AgentRole.EMAIL_EXECUTOR, message_bus, short_term_memory, long_term_memory, enable_monitoring)

        # 邮件模拟数据（实际应对接邮件API）
        self._email_store: list[dict] = []

    def get_capabilities(self) -> list[str]:
        return [
            "email_processing",
            "email_classification",
            "email_filtering",
            "auto_reply_generation",
            "email_summary",
        ]

    async def process_message(self, message: Message) -> Optional[Message]:
        """处理邮件相关请求"""
        return None

    async def execute_task(self, task: Task) -> TaskResult:
        """执行邮件处理任务"""
        start_time = time.time()

        try:
            result = await self._process_email_task(task)
            return TaskResult(
                task_id=task.task_id,
                agent_role=self.role,
                success=True,
                output=result,
                execution_time_ms=(time.time() - start_time) * 1000,
            )
        except Exception as e:
            logger.error("邮件处理失败", task_id=task.task_id, error=str(e))
            return TaskResult(
                task_id=task.task_id,
                agent_role=self.role,
                success=False,
                output=None,
                error=str(e),
                execution_time_ms=(time.time() - start_time) * 1000,
            )

    async def _process_email_task(self, task: Task) -> dict:
        """根据任务类型处理邮件"""
        action = self._determine_email_action(task)

        if action == "classify":
            return await self._classify_emails(task)
        elif action == "filter":
            return await self._filter_emails(task)
        elif action == "reply":
            return await self._generate_reply(task)
        elif action == "summary":
            return await self._summarize_email(task)
        else:
            return await self._handle_general_email(task)

    def _determine_email_action(self, task: Task) -> str:
        """确定邮件操作类型"""
        desc = task.description.lower()

        if any(kw in desc for kw in ["分类", "重要", "classify"]):
            return "classify"
        elif any(kw in desc for kw in ["筛选", "过滤", "filter", "搜索"]):
            return "filter"
        elif any(kw in desc for kw in ["回复", "回复邮件", "reply"]):
            return "reply"
        elif any(kw in desc for kw in ["摘要", "summary", "总结"]):
            return "summary"
        return "general"

    async def _classify_emails(self, task: Task) -> dict:
        """邮件分类"""
        # 模拟邮件数据
        emails = self._get_mock_emails()

        classified = {
            "important": [],
            "normal": [],
            "spam": [],
        }

        for email in emails:
            category = self._classify_single_email(email)
            classified[category].append(email)

        # 保存到记忆
        await self.update_memory(f"classified_{task.task_id}", classified)

        return {
            "action": "classify",
            "total": len(emails),
            "classified": {
                "important_count": len(classified["important"]),
                "normal_count": len(classified["normal"]),
                "spam_count": len(classified["spam"]),
            },
            "top_important": classified["important"][:5] if classified["important"] else [],
        }

    def _classify_single_email(self, email: dict) -> str:
        """分类单封邮件"""
        subject = email.get("subject", "").lower()
        sender = email.get("sender", "").lower()

        # 关键词分类
        important_keywords = ["重要", "紧急", "urgent", "合同", "invoice", "payment"]
        spam_keywords = ["广告", "促销", "免费", "AD", "promotion", "lottery"]

        if any(kw in subject for kw in important_keywords):
            return "important"
        if any(kw in subject for kw in spam_keywords):
            return "spam"
        if "boss" in sender or "manager" in sender:
            return "important"

        return "normal"

    async def _filter_emails(self, task: Task) -> dict:
        """邮件筛选"""
        sender = task.input_data.get("sender")
        keyword = task.input_data.get("keyword")
        date_from = task.input_data.get("date_from")
        date_to = task.input_data.get("date_to")

        filtered = []
        for email in self._get_mock_emails():
            match = True

            if sender and sender not in email.get("sender", ""):
                match = False
            if keyword and keyword not in email.get("subject", "") + email.get("body", ""):
                match = False

            if match:
                filtered.append(email)

        return {
            "action": "filter",
            "criteria": {"sender": sender, "keyword": keyword},
            "matched_count": len(filtered),
            "emails": filtered[:20],
        }

    async def _generate_reply(self, task: Task) -> dict:
        """生成邮件回复"""
        original_email = task.input_data.get("original_email", {})

        # 模拟回复生成
        reply_content = {
            "to": original_email.get("sender", ""),
            "subject": f"Re: {original_email.get('subject', '')}",
            "body": f"您好，\n\n感谢您的来信。我已收到您的邮件，会尽快处理。\n\n祝好",
            "suggested_tone": "professional",
            "generated_at": asyncio.get_event_loop().time(),
        }

        return {
            "action": "reply",
            "original": original_email.get("subject"),
            "reply": reply_content,
        }

    async def _summarize_email(self, task: Task) -> dict:
        """邮件摘要"""
        email = task.input_data.get("email", {})

        return {
            "action": "summary",
            "subject": email.get("subject", ""),
            "sender": email.get("sender", ""),
            "summary": f"发件人就{email.get('subject', '该主题')}发送了邮件，主要内容涉及{email.get('body', '邮件正文')}的相关事宜。",
            "key_points": [
                "邮件主题明确",
                "内容完整",
                "建议及时回复",
            ],
        }

    async def _handle_general_email(self, task: Task) -> dict:
        """通用邮件处理"""
        return {
            "action": "general",
            "processed": True,
            "message": "邮件处理完成",
        }

    def _get_mock_emails(self) -> list[dict]:
        """获取模拟邮件数据"""
        return [
            {"id": "1", "subject": "项目进度汇报", "sender": "boss@company.com", "date": "2024-01-15", "body": "请汇报项目A的当前进度..."},
            {"id": "2", "subject": "会议邀请：周三下午3点", "sender": "colleague@company.com", "date": "2024-01-15", "body": "邀请您参加项目评审会议..."},
            {"id": "3", "subject": "【促销】限时优惠等你来", "sender": "promo@shop.com", "date": "2024-01-15", "body": "尊敬的用户，我们有新品促销..."},
            {"id": "4", "subject": "合同签署通知", "sender": "legal@partner.com", "date": "2024-01-14", "body": "您的合同已签署，请查收附件..."},
            {"id": "5", "subject": "周报汇总", "sender": "teammate@company.com", "date": "2024-01-14", "body": "本周工作完成情况如下..."},
        ]

    async def _call_tool(self, tool_name: str, params: dict) -> any:
        """调用邮件工具"""
        # 这里可以接入真实的邮件API（Outlook/Gmail/企业邮箱等）
        if tool_name == "fetch_emails":
            return self._get_mock_emails()
        elif tool_name == "send_email":
            return {"status": "sent", "message_id": "mock_msg_id"}
        return None
