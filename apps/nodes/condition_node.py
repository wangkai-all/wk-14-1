from typing import Any, Dict, List, Optional
import operator

from apps.workflow.contracts import register_node, NodeInput, NodeOutput
from apps.nodes.base import BaseWorkflowNode
from apps.engine.context import ExecutionContext
from apps.engine.state import NodeExecutionState


@register_node
class ConditionBranchNode(BaseWorkflowNode):
    type: str = "condition_branch"
    name: str = "条件分支"
    category: str = "control"
    description: str = "根据条件判断选择执行分支"
    icon: str = "🔀"

    @classmethod
    def get_inputs(cls) -> List[NodeInput]:
        return [
            NodeInput(
                name="input",
                type="any",
                required=True,
                description="用于条件判断的输入值"
            )
        ]

    @classmethod
    def get_outputs(cls) -> List[NodeOutput]:
        return [
            NodeOutput(
                name="matched_branch",
                type="string",
                description="匹配的分支名称"
            ),
            NodeOutput(
                name="condition_result",
                type="boolean",
                description="条件判断结果"
            ),
            NodeOutput(
                name="output",
                type="any",
                description="分支输出值"
            )
        ]

    @classmethod
    def get_config_schema(cls) -> Dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "mode": {
                    "type": "string",
                    "enum": ["if_else", "switch", "expression"],
                    "description": "判断模式",
                    "default": "if_else"
                },
                "conditions": {
                    "type": "array",
                    "description": "条件列表，按顺序判断，第一个匹配的执行",
                    "default": [],
                    "items": {
                        "type": "object",
                        "properties": {
                            "name": {"type": "string", "description": "分支名称"},
                            "operator": {
                                "type": "string",
                                "enum": ["==", "!=", ">", ">=", "<", "<=", "contains", "not_contains", "in", "not_in", "is_empty", "not_empty", "regex"]
                            },
                            "compare_value": {"type": "any", "description": "比较值"},
                            "output_value": {"type": "any", "description": "此分支的输出值"}
                        }
                    }
                },
                "expression": {
                    "type": "string",
                    "description": "自定义表达式，使用 {{input}} 引用输入，返回布尔值",
                    "default": ""
                },
                "default_branch": {
                    "type": "string",
                    "description": "默认分支名称",
                    "default": "default"
                },
                "default_output": {
                    "type": "any",
                    "description": "默认分支输出值",
                    "default": None
                }
            },
            "required": ["mode"]
        }

    async def execute(
        self,
        context: ExecutionContext,
        node_state: NodeExecutionState,
        inputs: Dict[str, Any],
        config: Dict[str, Any]
    ) -> Dict[str, Any]:
        input_value = inputs.get("input")
        mode = config.get("mode", "if_else")

        matched_branch = None
        condition_result = False
        output_value = config.get("default_output")

        if mode == "expression":
            expression = config.get("expression", "")
            expr_context = {"input": input_value}
            try:
                condition_result = eval(expression, {"__builtins__": {}}, expr_context)
                matched_branch = "expression" if condition_result else config.get("default_branch", "default")
                output_value = input_value if condition_result else config.get("default_output")
            except Exception as e:
                raise Exception(f"Expression evaluation failed: {e}")

        elif mode == "switch":
            conditions = config.get("conditions", [])
            for condition in conditions:
                op = condition.get("operator", "==")
                compare_value = condition.get("compare_value")
                if self._evaluate_condition(input_value, op, compare_value):
                    matched_branch = condition.get("name", f"branch_{conditions.index(condition)}")
                    condition_result = True
                    output_value = condition.get("output_value", input_value)
                    break

        else:
            conditions = config.get("conditions", [])
            for condition in conditions:
                op = condition.get("operator", "==")
                compare_value = condition.get("compare_value")
                if self._evaluate_condition(input_value, op, compare_value):
                    matched_branch = condition.get("name", f"branch_{conditions.index(condition)}")
                    condition_result = True
                    output_value = condition.get("output_value", input_value)
                    break

        if matched_branch is None:
            matched_branch = config.get("default_branch", "default")

        node_state.metadata["matched_branch"] = matched_branch

        return {
            "matched_branch": matched_branch,
            "condition_result": condition_result,
            "output": output_value
        }

    def _evaluate_condition(self, input_value: Any, operator: str, compare_value: Any) -> bool:
        ops = {
            "==": operator.eq,
            "!=": operator.ne,
            ">": operator.gt,
            ">=": operator.ge,
            "<": operator.lt,
            "<=": operator.le,
        }

        if operator in ops:
            try:
                return ops[operator](input_value, compare_value)
            except:
                return False

        if operator == "contains":
            if isinstance(input_value, (str, list, dict)):
                return compare_value in input_value
            return False

        if operator == "not_contains":
            if isinstance(input_value, (str, list, dict)):
                return compare_value not in input_value
            return False

        if operator == "in":
            if isinstance(compare_value, (list, str, dict)):
                return input_value in compare_value
            return False

        if operator == "not_in":
            if isinstance(compare_value, (list, str, dict)):
                return input_value not in compare_value
            return False

        if operator == "is_empty":
            return input_value is None or input_value == "" or input_value == [] or input_value == {}

        if operator == "not_empty":
            return input_value is not None and input_value != "" and input_value != [] and input_value != {}

        if operator == "regex":
            import re
            try:
                return bool(re.match(str(compare_value), str(input_value)))
            except:
                return False

        return False
