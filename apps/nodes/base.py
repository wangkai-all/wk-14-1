from typing import Any, Dict, List

from apps.workflow.contracts import BaseNode, NodeInput, NodeOutput
from apps.engine.context import ExecutionContext
from apps.engine.state import NodeExecutionState


class BaseWorkflowNode(BaseNode):
    @classmethod
    def get_config_schema(cls) -> Dict[str, Any]:
        return {
            "type": "object",
            "properties": {},
            "required": []
        }

    @classmethod
    def validate_config(cls, config: Dict[str, Any]) -> bool:
        return True
