"""Custom exceptions for AI Agent with proper hierarchy"""

class AIAgentError(Exception):
    """Base exception for all AI Agent errors"""
    def __init__(self, message: str, details: dict = None):
        super().__init__(message)
        self.message = message
        self.details = details or {}


# Provider errors
class ProviderError(AIAgentError):
    """Base exception for provider-related errors"""
    pass

class ProviderNotAvailableError(ProviderError):
    """Raised when a provider is not available"""
    pass

class RateLimitError(ProviderError):
    """Raised when rate limit is exceeded"""
    def __init__(self, provider: str, retry_after: int = 60):
        super().__init__(f"Rate limit exceeded for {provider}", {"provider": provider, "retry_after": retry_after})
        self.provider = provider
        self.retry_after = retry_after


# Tool errors
class ToolError(AIAgentError):
    """Base exception for tool-related errors"""
    pass

class ToolNotFoundError(ToolError):
    """Raised when a tool is not found"""
    pass

class ToolExecutionError(ToolError):
    """Raised when tool execution fails"""
    pass

class SecurityViolationError(ToolError):
    """Raised when a dangerous operation is blocked"""
    pass


# Validation errors
class ValidationError(AIAgentError):
    """Raised when validation fails"""
    pass

class ParameterValidationError(ValidationError):
    """Raised when tool parameters are invalid"""
    def __init__(self, tool: str, param: str, reason: str):
        super().__init__(f"Invalid parameter '{param}' for {tool}: {reason}", 
                        {"tool": tool, "parameter": param, "reason": reason})
        self.tool = tool
        self.param = param
        self.reason = reason


# Context errors
class ContextError(AIAgentError):
    """Base exception for context-related errors"""
    pass

class ContextOverflowError(ContextError):
    """Raised when context exceeds maximum size"""
    pass


# Orchestrator errors
class OrchestratorError(AIAgentError):
    """Base exception for orchestrator errors"""
    pass

class AgentCreationError(OrchestratorError):
    """Raised when agent creation fails"""
    pass

class TaskExecutionError(OrchestratorError):
    """Raised when task execution fails"""
    pass