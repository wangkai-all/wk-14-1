from typing import Any, Dict, Optional
from fastapi import HTTPException, status


class OrchestratorException(Exception):
    code: str
    message: str
    details: Optional[Dict[str, Any]]

    def __init__(
        self,
        code: str,
        message: str,
        details: Optional[Dict[str, Any]] = None
    ):
        self.code = code
        self.message = message
        self.details = details or {}
        super().__init__(message)


class WorkflowException(OrchestratorException):
    pass


class WorkflowNotFound(WorkflowException):
    def __init__(self, workflow_id: str):
        super().__init__(
            code="WORKFLOW_NOT_FOUND",
            message=f"Workflow {workflow_id} not found",
            details={"workflow_id": workflow_id}
        )


class WorkflowValidationError(WorkflowException):
    def __init__(self, message: str, details: Optional[Dict[str, Any]] = None):
        super().__init__(
            code="WORKFLOW_VALIDATION_ERROR",
            message=message,
            details=details
        )


class NodeException(OrchestratorException):
    pass


class NodeNotFound(NodeException):
    def __init__(self, node_id: str, workflow_id: str):
        super().__init__(
            code="NODE_NOT_FOUND",
            message=f"Node {node_id} not found in workflow {workflow_id}",
            details={"node_id": node_id, "workflow_id": workflow_id}
        )


class NodeExecutionError(NodeException):
    def __init__(self, node_id: str, message: str, details: Optional[Dict[str, Any]] = None):
        super().__init__(
            code="NODE_EXECUTION_ERROR",
            message=f"Node {node_id} execution failed: {message}",
            details={"node_id": node_id, **(details or {})}
        )


class NodeTypeNotFound(NodeException):
    def __init__(self, node_type: str):
        super().__init__(
            code="NODE_TYPE_NOT_FOUND",
            message=f"Node type '{node_type}' is not registered",
            details={"node_type": node_type}
        )


class ExecutionException(OrchestratorException):
    pass


class ExecutionTimeout(ExecutionException):
    def __init__(self, execution_id: str, timeout: int):
        super().__init__(
            code="EXECUTION_TIMEOUT",
            message=f"Execution {execution_id} timed out after {timeout}s",
            details={"execution_id": execution_id, "timeout": timeout}
        )


class VariableException(OrchestratorException):
    pass


class VariableNotFound(VariableException):
    def __init__(self, var_name: str, scope: str):
        super().__init__(
            code="VARIABLE_NOT_FOUND",
            message=f"Variable '{var_name}' not found in scope '{scope}'",
            details={"variable": var_name, "scope": scope}
        )


class ToolException(OrchestratorException):
    pass


class ToolNotFound(ToolException):
    def __init__(self, tool_name: str):
        super().__init__(
            code="TOOL_NOT_FOUND",
            message=f"Tool '{tool_name}' not found",
            details={"tool_name": tool_name}
        )


class KnowledgeException(OrchestratorException):
    pass


class LLMProviderException(OrchestratorException):
    pass


class QuotaExceeded(OrchestratorException):
    def __init__(self, app_id: str, quota_type: str, limit: int, used: int):
        super().__init__(
            code="QUOTA_EXCEEDED",
            message=f"App {app_id} exceeded {quota_type} quota: {used}/{limit}",
            details={
                "app_id": app_id,
                "quota_type": quota_type,
                "limit": limit,
                "used": used
            }
        )


def to_http_exception(exc: OrchestratorException) -> HTTPException:
    status_map = {
        "WORKFLOW_NOT_FOUND": status.HTTP_404_NOT_FOUND,
        "NODE_NOT_FOUND": status.HTTP_404_NOT_FOUND,
        "TOOL_NOT_FOUND": status.HTTP_404_NOT_FOUND,
        "WORKFLOW_VALIDATION_ERROR": status.HTTP_400_BAD_REQUEST,
        "NODE_EXECUTION_ERROR": status.HTTP_500_INTERNAL_SERVER_ERROR,
        "NODE_TYPE_NOT_FOUND": status.HTTP_400_BAD_REQUEST,
        "EXECUTION_TIMEOUT": status.HTTP_408_REQUEST_TIMEOUT,
        "VARIABLE_NOT_FOUND": status.HTTP_400_BAD_REQUEST,
        "QUOTA_EXCEEDED": status.HTTP_429_TOO_MANY_REQUESTS,
    }
    return HTTPException(
        status_code=status_map.get(exc.code, status.HTTP_500_INTERNAL_SERVER_ERROR),
        detail={
            "code": exc.code,
            "message": exc.message,
            "details": exc.details
        }
    )
