from datetime import datetime
from typing import Any, Dict, List, Optional, Literal, Union
from enum import Enum
from pydantic import Field

from apps.core.schemas import BaseSchema, TimestampMixin, TenantMixin


class VariableType(str, Enum):
    STRING = "string"
    NUMBER = "number"
    BOOLEAN = "boolean"
    OBJECT = "object"
    ARRAY = "array"
    ANY = "any"


class NodeStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    SUCCESS = "success"
    FAILED = "failed"
    SKIPPED = "skipped"
    PAUSED = "paused"


class ExecutionStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    SUCCESS = "success"
    FAILED = "failed"
    PAUSED = "paused"
    TIMEOUT = "timeout"
    CANCELLED = "cancelled"


class WorkflowStatus(str, Enum):
    DRAFT = "draft"
    PUBLISHED = "published"
    ARCHIVED = "archived"


class VariableDef(BaseSchema):
    name: str
    var_type: VariableType = VariableType.STRING
    default_value: Optional[Any] = None
    description: Optional[str] = None
    is_required: bool = False


class NodePosition(BaseSchema):
    x: float = 0.0
    y: float = 0.0


class NodeData(BaseSchema):
    title: str
    description: Optional[str] = None
    config: Dict[str, Any] = Field(default_factory=dict)
    inputs: Dict[str, Any] = Field(default_factory=dict)
    inputs_mapping: Dict[str, str] = Field(default_factory=dict)
    outputs_mapping: Dict[str, str] = Field(default_factory=dict)


class WorkflowNode(BaseSchema):
    id: str
    type: str
    position: NodePosition = Field(default_factory=NodePosition)
    data: NodeData


class WorkflowEdge(BaseSchema):
    id: str
    source: str
    target: str
    sourceHandle: Optional[str] = None
    animated: Optional[bool] = False


class WorkflowGraph(BaseSchema):
    nodes: List[WorkflowNode] = Field(default_factory=list)
    edges: List[WorkflowEdge] = Field(default_factory=list)


class WorkflowCreate(BaseSchema):
    name: str
    description: Optional[str] = None
    graph: Optional[WorkflowGraph] = None
    variables: List[VariableDef] = Field(default_factory=list)
    entry_node_id: Optional[str] = None


class WorkflowUpdate(BaseSchema):
    name: Optional[str] = None
    description: Optional[str] = None
    status: Optional[WorkflowStatus] = None


class WorkflowVersionCreate(BaseSchema):
    version: str
    graph: WorkflowGraph
    variables: List[VariableDef] = Field(default_factory=list)
    entry_node_id: Optional[str] = None


class WorkflowResponse(TimestampMixin, TenantMixin):
    id: str
    name: str
    description: Optional[str]
    status: WorkflowStatus
    version: str
    current_version_id: Optional[str] = None
    config: Dict[str, Any] = Field(default_factory=dict)
    metadata: Dict[str, Any] = Field(default_factory=dict)


class WorkflowDetailResponse(WorkflowResponse):
    graph: Optional[WorkflowGraph] = None
    variables: List[VariableDef] = Field(default_factory=list)
    entry_node_id: Optional[str] = None


class WorkflowVersionResponse(TimestampMixin, TenantMixin):
    id: str
    workflow_id: str
    version: str
    graph: WorkflowGraph
    variables: List[VariableDef] = Field(default_factory=list)
    entry_node_id: Optional[str] = None


class NodeExecutionResponse(TimestampMixin):
    id: str
    execution_id: str
    node_id: str
    node_type: str
    status: NodeStatus
    input_data: Dict[str, Any] = Field(default_factory=dict)
    output_data: Dict[str, Any] = Field(default_factory=dict)
    error: Optional[Dict[str, Any]] = None
    duration_ms: int = 0
    tokens_input: int = 0
    tokens_output: int = 0
    retry_count: int = 0


class WorkflowExecutionCreate(BaseSchema):
    workflow_id: str
    version_id: Optional[str] = None
    input_data: Dict[str, Any] = Field(default_factory=dict)
    session_id: Optional[str] = None
    debug_mode: bool = False
    stream: bool = False


class WorkflowExecutionResponse(TimestampMixin, TenantMixin):
    id: str
    workflow_id: str
    version_id: str
    session_id: Optional[str] = None
    status: ExecutionStatus
    input_data: Dict[str, Any] = Field(default_factory=dict)
    output_data: Dict[str, Any] = Field(default_factory=dict)
    error: Optional[Dict[str, Any]] = None
    duration_ms: int = 0
    total_tokens: int = 0


class WorkflowExecutionDetailResponse(WorkflowExecutionResponse):
    node_executions: List[NodeExecutionResponse] = Field(default_factory=list)


class ExecuteWorkflowRequest(BaseSchema):
    input_data: Dict[str, Any] = Field(default_factory=dict)
    session_id: Optional[str] = None
    debug_mode: bool = False
    stream: bool = False


class NodeTypeInfo(BaseSchema):
    type: str
    name: str
    category: str
    description: str
    icon: Optional[str] = None
    inputs: List[Dict[str, Any]] = Field(default_factory=list)
    outputs: List[Dict[str, Any]] = Field(default_factory=list)
    config_schema: Dict[str, Any] = Field(default_factory=dict)
