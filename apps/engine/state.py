from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Dict, List, Optional
from enum import Enum

from apps.core.utils import utc_now


class NodeState(str, Enum):
    PENDING = "pending"
    WAITING = "waiting"
    READY = "ready"
    RUNNING = "running"
    SUCCESS = "success"
    FAILED = "failed"
    SKIPPED = "skipped"
    PAUSED = "paused"


@dataclass
class NodeExecutionState:
    node_id: str
    node_type: str
    state: NodeState = NodeState.PENDING
    input_data: Dict[str, Any] = field(default_factory=dict)
    output_data: Dict[str, Any] = field(default_factory=dict)
    error: Optional[Dict[str, Any]] = None
    started_at: Optional[datetime] = None
    completed_at: Optional[datetime] = None
    duration_ms: int = 0
    tokens_input: int = 0
    tokens_output: int = 0
    retry_count: int = 0
    dependencies_completed: List[str] = field(default_factory=list)
    metadata: Dict[str, Any] = field(default_factory=dict)

    def start(self):
        self.state = NodeState.RUNNING
        self.started_at = utc_now()

    def complete(self, output_data: Dict[str, Any], tokens_input: int = 0, tokens_output: int = 0):
        self.state = NodeState.SUCCESS
        self.output_data = output_data
        self.tokens_input = tokens_input
        self.tokens_output = tokens_output
        self.completed_at = utc_now()
        if self.started_at:
            self.duration_ms = int((self.completed_at - self.started_at).total_seconds() * 1000)

    def fail(self, error: Dict[str, Any]):
        self.state = NodeState.FAILED
        self.error = error
        self.completed_at = utc_now()
        if self.started_at:
            self.duration_ms = int((self.completed_at - self.started_at).total_seconds() * 1000)

    def skip(self, reason: str = ""):
        self.state = NodeState.SKIPPED
        self.output_data = {"skipped": True, "reason": reason}
        self.completed_at = utc_now()

    def is_finished(self) -> bool:
        return self.state in {NodeState.SUCCESS, NodeState.FAILED, NodeState.SKIPPED}

    def is_success(self) -> bool:
        return self.state == NodeState.SUCCESS

    def to_dict(self) -> Dict[str, Any]:
        return {
            "node_id": self.node_id,
            "node_type": self.node_type,
            "state": self.state.value,
            "input_data": self.input_data,
            "output_data": self.output_data,
            "error": self.error,
            "started_at": self.started_at.isoformat() if self.started_at else None,
            "completed_at": self.completed_at.isoformat() if self.completed_at else None,
            "duration_ms": self.duration_ms,
            "tokens_input": self.tokens_input,
            "tokens_output": self.tokens_output,
            "retry_count": self.retry_count,
            "metadata": self.metadata
        }


class ExecutionPhase(str, Enum):
    INIT = "init"
    VALIDATING = "validating"
    EXECUTING = "executing"
    FINALIZING = "finalizing"
    COMPLETED = "completed"
    FAILED = "failed"


@dataclass
class ExecutionState:
    execution_id: str
    workflow_id: str
    version_id: str
    phase: ExecutionPhase = ExecutionPhase.INIT
    input_data: Dict[str, Any] = field(default_factory=dict)
    output_data: Dict[str, Any] = field(default_factory=dict)
    error: Optional[Dict[str, Any]] = None
    started_at: datetime = field(default_factory=utc_now)
    completed_at: Optional[datetime] = None
    duration_ms: int = 0
    total_tokens: int = 0
    node_states: Dict[str, NodeExecutionState] = field(default_factory=dict)
    execution_order: List[str] = field(default_factory=list)
    metadata: Dict[str, Any] = field(default_factory=dict)

    def get_node_state(self, node_id: str) -> NodeExecutionState:
        if node_id not in self.node_states:
            raise ValueError(f"Node state for {node_id} not found")
        return self.node_states[node_id]

    def get_success_outputs(self) -> Dict[str, Dict[str, Any]]:
        return {
            node_id: state.output_data
            for node_id, state in self.node_states.items()
            if state.is_success()
        }

    def is_complete(self) -> bool:
        return self.phase in {ExecutionPhase.COMPLETED, ExecutionPhase.FAILED}

    def all_nodes_finished(self) -> bool:
        return all(state.is_finished() for state in self.node_states.values())

    def all_nodes_success(self) -> bool:
        return all(state.is_success() or state.state == NodeState.SKIPPED for state in self.node_states.values())

    def calculate_duration(self):
        if self.completed_at:
            self.duration_ms = int((self.completed_at - self.started_at).total_seconds() * 1000)

    def calculate_total_tokens(self):
        self.total_tokens = sum(
            state.tokens_input + state.tokens_output
            for state in self.node_states.values()
        )

    def to_dict(self) -> Dict[str, Any]:
        return {
            "execution_id": self.execution_id,
            "workflow_id": self.workflow_id,
            "version_id": self.version_id,
            "phase": self.phase.value,
            "input_data": self.input_data,
            "output_data": self.output_data,
            "error": self.error,
            "started_at": self.started_at.isoformat(),
            "completed_at": self.completed_at.isoformat() if self.completed_at else None,
            "duration_ms": self.duration_ms,
            "total_tokens": self.total_tokens,
            "nodes": {nid: state.to_dict() for nid, state in self.node_states.items()},
            "execution_order": self.execution_order,
            "metadata": self.metadata
        }
