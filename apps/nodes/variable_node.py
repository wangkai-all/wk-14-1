from typing import Any, Dict, List

from apps.workflow.contracts import register_node, NodeInput, NodeOutput
from apps.nodes.base import BaseWorkflowNode
from apps.engine.context import ExecutionContext, VariableScope
from apps.engine.state import NodeExecutionState
from apps.core.utils import deep_merge, get_nested_value, set_nested_value


@register_node
class VariableAssignmentNode(BaseWorkflowNode):
    type: str = "variable_assignment"
    name: str = "变量赋值"
    category: str = "control"
    description: str = "设置或修改变量值"
    icon: str = "📦"

    @classmethod
    def get_inputs(cls) -> List[NodeInput]:
        return [
            NodeInput(
                name="source",
                type="any",
                required=False,
                description="数据源，用于赋值给变量"
            )
        ]

    @classmethod
    def get_outputs(cls) -> List[NodeOutput]:
        return [
            NodeOutput(
                name="value",
                type="any",
                description="赋给变量的值"
            ),
            NodeOutput(
                name="variable_path",
                type="string",
                description="变量路径"
            )
        ]

    @classmethod
    def get_config_schema(cls) -> Dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "assignments": {
                    "type": "array",
                    "description": "赋值操作列表",
                    "default": [],
                    "items": {
                        "type": "object",
                        "properties": {
                            "variable_path": {
                                "type": "string",
                                "description": "目标变量路径，如 user.name 或 result.value"
                            },
                            "value": {
                                "type": "any",
                                "description": "固定值（不使用source时）"
                            },
                            "source_path": {
                                "type": "string",
                                "description": "从source中提取的路径"
                            },
                            "operation": {
                                "type": "string",
                                "enum": ["set", "append", "merge", "increment", "decrement", "multiply", "divide"],
                                "description": "赋值操作类型",
                                "default": "set"
                            },
                            "scope": {
                                "type": "string",
                                "enum": ["workflow", "session", "global"],
                                "description": "变量作用域",
                                "default": "workflow"
                            }
                        },
                        "required": ["variable_path"]
                    }
                },
                "scope": {
                    "type": "string",
                    "enum": ["workflow", "session", "global"],
                    "description": "默认作用域",
                    "default": "workflow"
                }
            },
            "required": ["assignments"]
        }

    async def execute(
        self,
        context: ExecutionContext,
        node_state: NodeExecutionState,
        inputs: Dict[str, Any],
        config: Dict[str, Any]
    ) -> Dict[str, Any]:
        assignments = config.get("assignments", [])
        source = inputs.get("source")
        default_scope = config.get("scope", "workflow")

        scope_map = {
            "workflow": VariableScope.WORKFLOW,
            "session": VariableScope.SESSION,
            "global": VariableScope.GLOBAL
        }

        last_value = None
        last_path = None

        for assignment in assignments:
            var_path = assignment["variable_path"]
            operation = assignment.get("operation", "set")
            scope_name = assignment.get("scope", default_scope)
            scope = scope_map.get(scope_name, VariableScope.WORKFLOW)

            if "value" in assignment:
                value = assignment["value"]
            elif "source_path" in assignment and source is not None:
                value = get_nested_value(source, assignment["source_path"])
            else:
                value = source

            try:
                current_value = context.get_variable(var_path)
            except:
                current_value = None

            new_value = self._apply_operation(current_value, value, operation)

            context.set_variable(var_path, new_value, scope)

            last_value = new_value
            last_path = var_path

        return {
            "value": last_value,
            "variable_path": last_path,
            "assignments_count": len(assignments)
        }

    def _apply_operation(self, current: Any, new: Any, operation: str) -> Any:
        if operation == "set":
            return new

        if operation == "append":
            if isinstance(current, list):
                return current + [new] if new is not None else current
            if isinstance(current, str):
                return current + str(new) if new is not None else current
            return new

        if operation == "merge":
            if isinstance(current, dict) and isinstance(new, dict):
                return deep_merge(current, new)
            return new

        if operation == "increment":
            try:
                return (current or 0) + (new if isinstance(new, (int, float)) else 1)
            except:
                return new

        if operation == "decrement":
            try:
                return (current or 0) - (new if isinstance(new, (int, float)) else 1)
            except:
                return new

        if operation == "multiply":
            try:
                return (current or 1) * (new if isinstance(new, (int, float)) else 1)
            except:
                return new

        if operation == "divide":
            try:
                return (current or 0) / (new if isinstance(new, (int, float)) and new != 0 else 1)
            except:
                return new

        return new
