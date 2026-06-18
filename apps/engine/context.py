from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Set
from enum import Enum
from collections import deque

from apps.core.utils import get_nested_value, set_nested_value, deep_merge, render_template
from apps.core.exceptions import VariableNotFound
from apps.engine.state import ExecutionState, NodeExecutionState


class VariableScope(str, Enum):
    GLOBAL = "global"
    WORKFLOW = "workflow"
    SESSION = "session"
    NODE = "node"
    ENV = "env"


@dataclass
class VariableStore:
    global_vars: Dict[str, Any] = field(default_factory=dict)
    workflow_vars: Dict[str, Any] = field(default_factory=dict)
    session_vars: Dict[str, Any] = field(default_factory=dict)
    node_outputs: Dict[str, Dict[str, Any]] = field(default_factory=dict)
    env_vars: Dict[str, Any] = field(default_factory=dict)

    def get(self, var_path: str, scopes: Optional[List[VariableScope]] = None) -> Any:
        if scopes is None:
            scopes = [
                VariableScope.NODE,
                VariableScope.SESSION,
                VariableScope.WORKFLOW,
                VariableScope.GLOBAL,
                VariableScope.ENV
            ]

        for scope in scopes:
            value = self._get_from_scope(var_path, scope)
            if value is not None:
                return value

        raise VariableNotFound(var_path, "all_scopes")

    def _get_from_scope(self, var_path: str, scope: VariableScope) -> Any:
        store_map = {
            VariableScope.GLOBAL: self.global_vars,
            VariableScope.WORKFLOW: self.workflow_vars,
            VariableScope.SESSION: self.session_vars,
            VariableScope.ENV: self.env_vars,
        }

        if scope == VariableScope.NODE:
            if "." in var_path:
                node_id, rest = var_path.split(".", 1)
                if node_id in self.node_outputs:
                    return get_nested_value(self.node_outputs[node_id], rest)
            return None

        store = store_map.get(scope)
        if store:
            return get_nested_value(store, var_path)
        return None

    def set(self, var_path: str, value: Any, scope: VariableScope = VariableScope.WORKFLOW):
        if scope == VariableScope.NODE:
            if "." in var_path:
                node_id, rest = var_path.split(".", 1)
                if node_id not in self.node_outputs:
                    self.node_outputs[node_id] = {}
                set_nested_value(self.node_outputs[node_id], rest, value)
        elif scope == VariableScope.WORKFLOW:
            set_nested_value(self.workflow_vars, var_path, value)
        elif scope == VariableScope.SESSION:
            set_nested_value(self.session_vars, var_path, value)
        elif scope == VariableScope.GLOBAL:
            set_nested_value(self.global_vars, var_path, value)

    def set_node_output(self, node_id: str, output: Dict[str, Any]):
        self.node_outputs[node_id] = output

    def has(self, var_path: str, scopes: Optional[List[VariableScope]] = None) -> bool:
        try:
            self.get(var_path, scopes)
            return True
        except VariableNotFound:
            return False

    def merge_from(self, other: "VariableStore"):
        self.global_vars = deep_merge(self.global_vars, other.global_vars)
        self.workflow_vars = deep_merge(self.workflow_vars, other.workflow_vars)
        self.session_vars = deep_merge(self.session_vars, other.session_vars)
        self.node_outputs = deep_merge(self.node_outputs, other.node_outputs)


@dataclass
class ExecutionContext:
    execution_id: str
    workflow_id: str
    version_id: str
    tenant_id: str
    app_id: Optional[str] = None
    session_id: Optional[str] = None
    variables: VariableStore = field(default_factory=VariableStore)
    execution_state: Optional[ExecutionState] = None
    debug_mode: bool = False
    stream: bool = False
    stream_queue: Optional[Any] = None
    metadata: Dict[str, Any] = field(default_factory=dict)

    def get_variable(self, var_path: str) -> Any:
        return self.variables.get(var_path)

    def set_variable(self, var_path: str, value: Any, scope: VariableScope = VariableScope.WORKFLOW):
        self.variables.set(var_path, value, scope)

    def resolve_inputs(self, inputs_config: Dict[str, Any], inputs_mapping: Dict[str, str]) -> Dict[str, Any]:
        resolved = {}

        for key, value in inputs_config.items():
            if isinstance(value, str) and "{{" in value and "}}" in value:
                resolved[key] = self.render_template(value)
            else:
                resolved[key] = value

        for target_key, source_ref in inputs_mapping.items():
            try:
                if source_ref.startswith("{{") and source_ref.endswith("}}"):
                    var_path = source_ref[2:-2].strip()
                    resolved[target_key] = self.get_variable(var_path)
                else:
                    resolved[target_key] = self.get_variable(source_ref)
            except VariableNotFound:
                resolved[target_key] = None

        return resolved

    def render_template(self, template: str) -> str:
        context = self._build_template_context()
        return render_template(template, context)

    def _build_template_context(self) -> Dict[str, Any]:
        context = {}
        context.update(self.variables.global_vars)
        context.update(self.variables.workflow_vars)
        context.update(self.variables.session_vars)
        context.update(self.variables.node_outputs)
        context["env"] = self.variables.env_vars
        context["execution"] = {
            "id": self.execution_id,
            "workflow_id": self.workflow_id,
            "version_id": self.version_id,
            "session_id": self.session_id,
            "tenant_id": self.tenant_id,
        }
        return context

    def register_node_output(self, node_id: str, output: Dict[str, Any]):
        self.variables.set_node_output(node_id, output)

    def push_stream_event(self, event_type: str, data: Dict[str, Any]):
        if self.stream and self.stream_queue is not None:
            event = {
                "event": event_type,
                "data": data,
                "timestamp": self._now_iso()
            }
            self.stream_queue.put_nowait(event)

    def _now_iso(self) -> str:
        from apps.core.utils import to_isoformat
        return to_isoformat()

    def to_dict(self) -> Dict[str, Any]:
        return {
            "execution_id": self.execution_id,
            "workflow_id": self.workflow_id,
            "version_id": self.version_id,
            "tenant_id": self.tenant_id,
            "app_id": self.app_id,
            "session_id": self.session_id,
            "debug_mode": self.debug_mode,
            "stream": self.stream,
            "metadata": self.metadata
        }


class DAGAnalyzer:
    @staticmethod
    def build_adjacency_list(nodes: List[Dict[str, Any]], edges: List[Dict[str, Any]]) -> Dict[str, List[str]]:
        adj = {node["id"]: [] for node in nodes}
        for edge in edges:
            source = edge["source"]
            target = edge["target"]
            if source in adj:
                adj[source].append(target)
        return adj

    @staticmethod
    def build_reverse_adjacency_list(nodes: List[Dict[str, Any]], edges: List[Dict[str, Any]]) -> Dict[str, List[str]]:
        rev_adj = {node["id"]: [] for node in nodes}
        for edge in edges:
            source = edge["source"]
            target = edge["target"]
            if target in rev_adj:
                rev_adj[target].append(source)
        return rev_adj

    @staticmethod
    def topological_sort(nodes: List[Dict[str, Any]], edges: List[Dict[str, Any]]) -> List[str]:
        node_ids = {node["id"] for node in nodes}
        in_degree = {nid: 0 for nid in node_ids}

        for edge in edges:
            if edge["target"] in in_degree:
                in_degree[edge["target"]] += 1

        queue = deque([nid for nid, deg in in_degree.items() if deg == 0])
        result = []

        while queue:
            node_id = queue.popleft()
            result.append(node_id)

            for edge in edges:
                if edge["source"] == node_id:
                    target = edge["target"]
                    in_degree[target] -= 1
                    if in_degree[target] == 0:
                        queue.append(target)

        if len(result) != len(node_ids):
            from apps.core.exceptions import WorkflowValidationError
            raise WorkflowValidationError(
                "Workflow graph contains a cycle",
                details={"sorted": result, "total_nodes": len(node_ids)}
            )

        return result

    @staticmethod
    def find_entry_nodes(nodes: List[Dict[str, Any]], edges: List[Dict[str, Any]]) -> List[str]:
        node_ids = {node["id"] for node in nodes}
        has_incoming = {edge["target"] for edge in edges}
        return [nid for nid in node_ids if nid not in has_incoming]

    @staticmethod
    def find_exit_nodes(nodes: List[Dict[str, Any]], edges: List[Dict[str, Any]]) -> List[str]:
        node_ids = {node["id"] for node in nodes}
        has_outgoing = {edge["source"] for edge in edges}
        return [nid for nid in node_ids if nid not in has_outgoing]

    @staticmethod
    def get_dependencies(node_id: str, edges: List[Dict[str, Any]]) -> List[str]:
        return [edge["source"] for edge in edges if edge["target"] == node_id]

    @staticmethod
    def get_dependents(node_id: str, edges: List[Dict[str, Any]]) -> List[str]:
        return [edge["target"] for edge in edges if edge["source"] == node_id]
