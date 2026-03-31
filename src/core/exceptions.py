"""
异常定义
"""


class AgentSystemError(Exception):
    """系统基础异常"""
    pass


class AgentNotFoundError(AgentSystemError):
    """Agent未找到"""
    pass


class TaskNotFoundError(AgentSystemError):
    """任务未找到"""
    pass


class TaskDependencyError(AgentSystemError):
    """任务依赖错误"""
    pass


class CommunicationError(AgentSystemError):
    """通信错误"""
    pass


class SchedulerError(AgentSystemError):
    """调度器错误"""
    pass


class ConflictResolutionError(AgentSystemError):
    """冲突消解错误"""
    pass


class ToolExecutionError(AgentSystemError):
    """工具执行错误"""
    pass


class MemoryError(AgentSystemError):
    """记忆存储错误"""
    pass
