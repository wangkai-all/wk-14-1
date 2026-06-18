from typing import Any, Dict, List
import json

from apps.workflow.contracts import register_node, NodeInput, NodeOutput
from apps.nodes.base import BaseWorkflowNode
from apps.engine.context import ExecutionContext
from apps.engine.state import NodeExecutionState
from apps.core.utils import render_template, extract_template_variables


@register_node
class PromptTemplateNode(BaseWorkflowNode):
    type: str = "prompt_template"
    name: str = "提示词模板"
    category: str = "prompt"
    description: str = "使用模板生成提示词，支持变量替换"
    icon: str = "📝"

    @classmethod
    def get_inputs(cls) -> List[NodeInput]:
        return [
            NodeInput(
                name="variables",
                type="object",
                required=False,
                description="模板变量字典，用于渲染模板"
            )
        ]

    @classmethod
    def get_outputs(cls) -> List[NodeOutput]:
        return [
            NodeOutput(
                name="prompt",
                type="string",
                description="渲染后的提示词文本"
            ),
            NodeOutput(
                name="messages",
                type="array",
                description="格式化的消息列表（当使用消息模板时）"
            ),
            NodeOutput(
                name="used_variables",
                type="array",
                description="模板中使用的变量列表"
            )
        ]

    @classmethod
    def get_config_schema(cls) -> Dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "template": {
                    "type": "string",
                    "description": "提示词模板，使用 {{variable}} 语法引用变量",
                    "default": ""
                },
                "template_type": {
                    "type": "string",
                    "enum": ["text", "messages"],
                    "description": "模板类型：纯文本或消息列表",
                    "default": "text"
                },
                "messages_template": {
                    "type": "array",
                    "description": "消息模板列表，每项包含 role 和 content 模板",
                    "default": []
                },
                "system_prompt": {
                    "type": "string",
                    "description": "系统提示词模板",
                    "default": ""
                },
                "few_shot_examples": {
                    "type": "array",
                    "description": "少样本示例列表",
                    "default": []
                }
            },
            "required": ["template"]
        }

    async def execute(
        self,
        context: ExecutionContext,
        node_state: NodeExecutionState,
        inputs: Dict[str, Any],
        config: Dict[str, Any]
    ) -> Dict[str, Any]:
        template_vars = inputs.get("variables", {})

        template_type = config.get("template_type", "text")
        used_variables = []

        if template_type == "messages":
            messages_template = config.get("messages_template", [])
            system_prompt = config.get("system_prompt", "")
            few_shot = config.get("few_shot_examples", [])

            messages = []

            if system_prompt:
                rendered_system = context.render_template(system_prompt)
                used_variables.extend(extract_template_variables(system_prompt))
                messages.append({"role": "system", "content": rendered_system})

            for example in few_shot:
                if "user" in example:
                    user_content = context.render_template(example["user"])
                    used_variables.extend(extract_template_variables(example["user"]))
                    messages.append({"role": "user", "content": user_content})
                if "assistant" in example:
                    ass_content = context.render_template(example["assistant"])
                    used_variables.extend(extract_template_variables(example["assistant"]))
                    messages.append({"role": "assistant", "content": ass_content})

            for msg_template in messages_template:
                role = msg_template.get("role", "user")
                content_template = msg_template.get("content", "")
                rendered_content = context.render_template(content_template)
                used_variables.extend(extract_template_variables(content_template))
                messages.append({"role": role, "content": rendered_content})

            full_prompt = "\n".join([f"{m['role']}: {m['content']}" for m in messages])

            return {
                "prompt": full_prompt,
                "messages": messages,
                "used_variables": list(set(used_variables))
            }
        else:
            template = config.get("template", "")
            used_variables = extract_template_variables(template)

            rendered_prompt = context.render_template(template)

            return {
                "prompt": rendered_prompt,
                "messages": [{"role": "user", "content": rendered_prompt}],
                "used_variables": used_variables
            }
