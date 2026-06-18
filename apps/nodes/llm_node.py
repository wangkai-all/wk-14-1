from typing import Any, Dict, List

from apps.workflow.contracts import register_node, NodeInput, NodeOutput
from apps.nodes.base import BaseWorkflowNode
from apps.llm.service import LLMService
from apps.engine.context import ExecutionContext
from apps.engine.state import NodeExecutionState


@register_node
class LLMNode(BaseWorkflowNode):
    type: str = "llm"
    name: str = "LLM 调用"
    category: str = "llm"
    description: str = "调用大语言模型进行对话生成"
    icon: str = "🤖"

    @classmethod
    def get_inputs(cls) -> List[NodeInput]:
        return [
            NodeInput(
                name="messages",
                type="array",
                required=True,
                description="对话消息列表，格式: [{role: 'system'|'user'|'assistant', content: '...'}]"
            ),
            NodeInput(
                name="system_prompt",
                type="string",
                required=False,
                description="系统提示词，会被添加到 messages 开头"
            )
        ]

    @classmethod
    def get_outputs(cls) -> List[NodeOutput]:
        return [
            NodeOutput(
                name="content",
                type="string",
                description="LLM生成的文本内容"
            ),
            NodeOutput(
                name="usage",
                type="object",
                description="Token使用统计 {prompt_tokens, completion_tokens, total_tokens}"
            ),
            NodeOutput(
                name="tool_calls",
                type="array",
                description="工具调用请求列表"
            ),
            NodeOutput(
                name="raw_response",
                type="object",
                description="LLM原始响应"
            )
        ]

    @classmethod
    def get_config_schema(cls) -> Dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "provider": {
                    "type": "string",
                    "description": "LLM Provider名称",
                    "default": "stub"
                },
                "model": {
                    "type": "string",
                    "description": "模型名称",
                    "default": "stub-gpt-4"
                },
                "temperature": {
                    "type": "number",
                    "description": "温度参数 0-2",
                    "default": 0.7,
                    "minimum": 0,
                    "maximum": 2
                },
                "max_tokens": {
                    "type": "integer",
                    "description": "最大生成token数",
                    "default": 2000
                },
                "enable_tools": {
                    "type": "boolean",
                    "description": "是否启用工具调用",
                    "default": False
                },
                "tools": {
                    "type": "array",
                    "description": "可用工具列表",
                    "default": []
                }
            },
            "required": []
        }

    async def execute(
        self,
        context: ExecutionContext,
        node_state: NodeExecutionState,
        inputs: Dict[str, Any],
        config: Dict[str, Any]
    ) -> Dict[str, Any]:
        messages = inputs.get("messages", [])

        system_prompt = inputs.get("system_prompt") or config.get("system_prompt")
        if system_prompt:
            messages = [{"role": "system", "content": system_prompt}] + messages

        provider = config.get("provider")
        model = config.get("model")
        temperature = config.get("temperature", 0.7)
        max_tokens = config.get("max_tokens")
        enable_tools = config.get("enable_tools", False)
        tools = config.get("tools", []) if enable_tools else None

        response = await LLMService.chat_completion(
            messages=messages,
            provider=provider,
            model=model,
            temperature=temperature,
            max_tokens=max_tokens,
            tools=tools
        )

        usage = LLMService.get_token_usage(response)
        node_state.tokens_input = usage.get("prompt_tokens", 0)
        node_state.tokens_output = usage.get("completion_tokens", 0)

        content = LLMService.extract_content(response)

        tool_calls = []
        try:
            choice = response["choices"][0]
            message = choice.get("message", {})
            if "tool_calls" in message:
                import json
                tool_calls = [
                    {
                        "name": tc["function"]["name"],
                        "arguments": json.loads(tc["function"]["arguments"])
                    }
                    for tc in message["tool_calls"]
                ]
        except (KeyError, IndexError):
            pass

        if context.stream:
            context.push_stream_event("llm_chunk", {
                "node_id": node_state.node_id,
                "content": content,
                "usage": usage
            })

        return {
            "content": content,
            "usage": usage,
            "tool_calls": tool_calls,
            "raw_response": response
        }
