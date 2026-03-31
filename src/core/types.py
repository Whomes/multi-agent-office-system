"""
多Agent协同智能办公系统 - 核心类型定义
"""
from enum import Enum
from datetime import datetime
from typing import Optional, Any
from pydantic import BaseModel, Field


class TaskType(str, Enum):
    """任务类型枚举"""
    EMAIL = "email"
    SCHEDULE = "schedule"
    MEETING_MINUTES = "meeting_minutes"
    TASK_ASSIGNMENT = "task_assignment"
    ROUTING = "routing"
    UNKNOWN = "unknown"


class TaskStatus(str, Enum):
    """任务状态"""
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    CANCELLED = "cancelled"


class TaskPriority(int, Enum):
    """任务优先级（数值越小优先级越高）"""
    URGENT = 1    # 紧急
    HIGH = 2      # 高
    MEDIUM = 3    # 中
    LOW = 4       # 低


class AgentRole(str, Enum):
    """Agent角色"""
    INTENT_DETECTOR = "intent_detector"       # 意图识别Agent
    TASK_SCHEDULER = "task_scheduler"          # 任务调度Agent
    EMAIL_EXECUTOR = "email_executor"          # 邮件处理Agent
    SCHEDULE_EXECUTOR = "schedule_executor"   # 日程管理Agent
    MINUTES_EXECUTOR = "minutes_executor"     # 纪要生成Agent
    RESULT_REVIEWER = "result_reviewer"       # 结果审核Agent


class CollaborationMode(str, Enum):
    """协作模式"""
    SERIAL = "serial"         # 串行模式
    PARALLEL = "parallel"     # 并行模式
    ROUTING = "routing"       # 路由模式


class Message(BaseModel):
    """MCP标准协议消息格式"""
    msg_id: str = Field(..., description="消息唯一ID")
    sender: AgentRole = Field(..., description="发送者角色")
    receiver: Optional[AgentRole] = Field(None, description="接收者角色，广播时为None")
    content: str = Field(..., description="消息内容")
    task_id: Optional[str] = Field(None, description="关联任务ID")
    msg_type: str = Field(default="text", description="消息类型: text/tool_call/result/error")
    tool_name: Optional[str] = Field(None, description="工具名称")
    tool_params: Optional[dict] = Field(None, description="工具参数")
    execution_state: Optional[str] = Field(None, description="执行状态: pending/running/completed/failed")
    timestamp: datetime = Field(default_factory=datetime.now)
    metadata: dict = Field(default_factory=dict)

    class Config:
        json_encoders = {datetime: lambda v: v.isoformat()}


class Task(BaseModel):
    """任务定义"""
    task_id: str = Field(..., description="任务唯一ID")
    task_type: TaskType = Field(..., description="任务类型")
    description: str = Field(..., description="任务描述")
    priority: TaskPriority = Field(default=TaskPriority.MEDIUM)
    status: TaskStatus = Field(default=TaskStatus.PENDING)
    source_agent: Optional[AgentRole] = Field(None, description="任务来源Agent")
    assigned_agent: Optional[AgentRole] = Field(None, description="指派的执行Agent")
    depends_on: list[str] = Field(default_factory=list, description="依赖的前置任务ID")
    input_data: dict = Field(default_factory=dict)
    output_data: Optional[dict] = Field(None, description="任务输出")
    error_message: Optional[str] = Field(None)
    retry_count: int = Field(default=0)
    created_at: datetime = Field(default_factory=datetime.now)
    updated_at: datetime = Field(default_factory=datetime.now)
    completed_at: Optional[datetime] = None


class TaskResult(BaseModel):
    """任务执行结果"""
    task_id: str
    agent_role: AgentRole
    success: bool
    output: Any
    error: Optional[str] = None
    execution_time_ms: float
    timestamp: datetime = Field(default_factory=datetime.now)


class AgentState(BaseModel):
    """Agent状态"""
    role: AgentRole
    status: str = "idle"  # idle | busy | error | offline
    current_task_id: Optional[str] = None
    last_active_time: datetime = Field(default_factory=datetime.now)
    total_tasks_completed: int = 0
    total_tasks_failed: int = 0
    capabilities: list[str] = Field(default_factory=list)
