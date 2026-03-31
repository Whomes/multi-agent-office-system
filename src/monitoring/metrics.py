"""
监控模块 - Prometheus指标收集
"""
import time
from typing import Dict
from prometheus_client import Counter, Histogram, Gauge, CollectorRegistry, generate_latest, CONTENT_TYPE_LATEST

# 注册表
REGISTRY = CollectorRegistry()

# 指标定义
# 任务计数器
task_counter = Counter(
    "agent_tasks_total",
    "Total number of tasks processed",
    ["agent_role", "task_type", "status"],
    registry=REGISTRY,
)

# 任务执行时间
task_duration = Histogram(
    "agent_task_duration_seconds",
    "Task execution duration in seconds",
    ["agent_role", "task_type"],
    buckets=[0.01, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0],
    registry=REGISTRY,
)

# Agent状态
agent_status = Gauge(
    "agent_status",
    "Agent current status (1=active, 0=inactive)",
    ["agent_role", "status_type"],
    registry=REGISTRY,
)

# 消息计数
message_counter = Counter(
    "agent_messages_total",
    "Total messages sent/received",
    ["agent_role", "direction"],
    registry=REGISTRY,
)

# 队列长度
queue_size = Gauge(
    "agent_queue_size",
    "Current message queue size",
    ["agent_role"],
    registry=REGISTRY,
)

# 错误计数
error_counter = Counter(
    "agent_errors_total",
    "Total errors encountered",
    ["agent_role", "error_type"],
    registry=REGISTRY,
)


class MetricsCollector:
    """指标收集器"""

    @staticmethod
    def record_task(agent_role: str, task_type: str, status: str, duration: float):
        """记录任务执行"""
        task_counter.labels(agent_role=agent_role, task_type=task_type, status=status).inc()
        if duration > 0:
            task_duration.labels(agent_role=agent_role, task_type=task_type).observe(duration)

    @staticmethod
    def record_message(agent_role: str, direction: str):
        """记录消息"""
        message_counter.labels(agent_role=agent_role, direction=direction).inc()

    @staticmethod
    def record_error(agent_role: str, error_type: str):
        """记录错误"""
        error_counter.labels(agent_role=agent_role, error_type=error_type).inc()

    @staticmethod
    def update_agent_status(agent_role: str, status: str, value: float = 1.0):
        """更新Agent状态"""
        agent_status.labels(agent_role=agent_role, status_type=status).set(value)

    @staticmethod
    def update_queue_size(agent_role: str, size: int):
        """更新队列大小"""
        queue_size.labels(agent_role=agent_role).set(size)

    @staticmethod
    def get_metrics() -> bytes:
        """获取所有指标"""
        return generate_latest(REGISTRY)

    @staticmethod
    def get_content_type() -> str:
        """获取Content-Type"""
        return CONTENT_TYPE_LATEST


class MetricsContext:
    """指标上下文（用于with语句）"""

    def __init__(self, agent_role: str, task_type: str):
        self.agent_role = agent_role
        self.task_type = task_type
        self.start_time = None

    def __enter__(self):
        self.start_time = time.time()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        duration = time.time() - self.start_time
        status = "success" if exc_type is None else "failed"
        MetricsCollector.record_task(self.agent_role, self.task_type, status, duration)

        if exc_type is not None:
            MetricsCollector.record_error(self.agent_role, exc_type.__name__)

        return False  # 不抑制异常
