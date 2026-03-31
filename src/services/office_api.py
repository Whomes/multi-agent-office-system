"""
REST API层 - FastAPI服务
对外暴露HTTP接口
"""
from fastapi import FastAPI, HTTPException, BackgroundTasks
from pydantic import BaseModel, Field
from typing import Optional
import structlog

from .orchestrator import OfficeOrchestrator

logger = structlog.get_logger()

app = FastAPI(
    title="多Agent协同智能办公系统",
    description="基于LangGraph/AutoGen的多Agent协作引擎",
    version="1.0.0",
)

# 全局编排器实例
orchestrator: Optional[OfficeOrchestrator] = None


class ProcessRequest(BaseModel):
    """处理请求"""
    input: str = Field(..., description="用户输入")
    context: Optional[dict] = Field(default=None, description="额外上下文")


class TaskRequest(BaseModel):
    """直接任务请求"""
    task_type: str = Field(..., description="任务类型: email/schedule/meeting_minutes")
    description: str = Field(..., description="任务描述")
    input_data: Optional[dict] = Field(default_factory=dict, description="输入数据")


class AgentStatusResponse(BaseModel):
    """Agent状态响应"""
    agent_id: str
    status: str
    current_task: Optional[str] = None
    total_completed: int
    total_failed: int


@app.on_event("startup")
async def startup():
    """启动时初始化"""
    global orchestrator
    orchestrator = OfficeOrchestrator(enable_monitoring=True)
    await orchestrator.initialize()
    logger.info("API服务启动")


@app.on_event("shutdown")
async def shutdown():
    """关闭时清理"""
    if orchestrator:
        await orchestrator.shutdown()
    logger.info("API服务关闭")


# ========== 核心接口 ==========

@app.post("/api/office/process")
async def process_office_request(request: ProcessRequest):
    """
    处理办公请求（核心接口）

    用户输入自然语言指令，系统自动识别意图并协调多Agent完成处理。
    """
    if not orchestrator:
        raise HTTPException(status_code=503, detail="系统未初始化")

    result = await orchestrator.process_request(request.input, request.context)
    return result


@app.post("/api/office/task/direct")
async def execute_direct_task(request: TaskRequest):
    """
    直接执行指定任务

    绕过意图识别，直接分发给对应Agent处理。
    """
    if not orchestrator:
        raise HTTPException(status_code=503, detail="系统未初始化")

    from ..core.types import Task, TaskType

    task_type_map = {
        "email": TaskType.EMAIL,
        "schedule": TaskType.SCHEDULE,
        "meeting_minutes": TaskType.MEETING_MINUTES,
        "task_assignment": TaskType.TASK_ASSIGNMENT,
    }

    task = Task(
        task_id=f"direct_{request.task_type}",
        task_type=task_type_map.get(request.task_type, TaskType.UNKNOWN),
        description=request.description,
        input_data=request.input_data or {},
    )

    result = await orchestrator.execute_direct_task(task)
    return result


# ========== 查询接口 ==========

@app.get("/api/agents/status")
async def get_agent_status():
    """获取所有Agent状态"""
    if not orchestrator:
        raise HTTPException(status_code=503, detail="系统未初始化")

    return orchestrator.get_agent_status()


@app.get("/api/health")
async def health_check():
    """健康检查"""
    if not orchestrator:
        return {"healthy": False, "initialized": False}

    health = await orchestrator.health_check()
    return health


# ========== 邮件相关 ==========

@app.post("/api/email/classify")
async def classify_emails(request: dict):
    """
    邮件分类

    输入: {"filter": {"keyword": "项目"}}
    """
    if not orchestrator:
        raise HTTPException(status_code=503, detail="系统未初始化")

    from ..core.types import Task, TaskType

    task = Task(
        task_id="email_classify",
        task_type=TaskType.EMAIL,
        description="分类邮件",
        input_data={"action": "classify", **request.get("filter", {})},
    )

    result = await orchestrator.execute_direct_task(task)
    return result


@app.post("/api/email/reply")
async def generate_email_reply(request: dict):
    """
    生成邮件回复

    输入: {"original_email": {"subject": "...", "body": "..."}}
    """
    if not orchestrator:
        raise HTTPException(status_code=503, detail="系统未初始化")

    from ..core.types import Task, TaskType

    task = Task(
        task_id="email_reply",
        task_type=TaskType.EMAIL,
        description="生成邮件回复",
        input_data={"action": "reply", **request},
    )

    result = await orchestrator.execute_direct_task(task)
    return result


# ========== 日程相关 ==========

@app.post("/api/schedule/create")
async def create_schedule(request: dict):
    """
    创建日程

    输入: {"title": "会议", "start_time": "2024-01-15 10:00", "end_time": "2024-01-15 11:00", "participants": ["张三"]}
    """
    if not orchestrator:
        raise HTTPException(status_code=503, detail="系统未初始化")

    from ..core.types import Task, TaskType

    task = Task(
        task_id="schedule_create",
        task_type=TaskType.SCHEDULE,
        description="创建日程",
        input_data={"action": "create", **request},
    )

    result = await orchestrator.execute_direct_task(task)
    return result


@app.post("/api/schedule/query")
async def query_schedules(request: dict):
    """
    查询日程

    输入: {"date_from": "2024-01-01", "date_to": "2024-01-31"}
    """
    if not orchestrator:
        raise HTTPException(status_code=503, detail="系统未初始化")

    from ..core.types import Task, TaskType

    task = Task(
        task_id="schedule_query",
        task_type=TaskType.SCHEDULE,
        description="查询日程",
        input_data={"action": "query", **request},
    )

    result = await orchestrator.execute_direct_task(task)
    return result


@app.post("/api/schedule/conflict")
async def check_schedule_conflict(request: dict):
    """
    检测日程冲突

    输入: {"start_time": "2024-01-15 10:00", "end_time": "2024-01-15 11:00"}
    """
    if not orchestrator:
        raise HTTPException(status_code=503, detail="系统未初始化")

    from ..core.types import Task, TaskType

    task = Task(
        task_id="schedule_conflict",
        task_type=TaskType.SCHEDULE,
        description="检测日程冲突",
        input_data={"action": "conflict_check", **request},
    )

    result = await orchestrator.execute_direct_task(task)
    return result


# ========== 会议纪要相关 ==========

@app.post("/api/meeting/minutes/generate")
async def generate_minutes(request: dict):
    """
    生成会议纪要

    输入: {"title": "项目评审", "participants": ["张三", "李四"], "raw_content": "..."}
    """
    if not orchestrator:
        raise HTTPException(status_code=503, detail="系统未初始化")

    from ..core.types import Task, TaskType

    task = Task(
        task_id="meeting_minutes",
        task_type=TaskType.MEETING_MINUTES,
        description="生成会议纪要",
        input_data={"action": "generate", **request},
    )

    result = await orchestrator.execute_direct_task(task)
    return result


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8080)
