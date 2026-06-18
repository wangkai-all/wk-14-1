from typing import Any, Dict, List
import json
import httpx

from apps.workflow.contracts import register_node, NodeInput, NodeOutput
from apps.nodes.base import BaseWorkflowNode
from apps.engine.context import ExecutionContext
from apps.engine.state import NodeExecutionState


@register_node
class HTTPToolNode(BaseWorkflowNode):
    type: str = "http_tool"
    name: str = "HTTP 工具"
    category: str = "tools"
    description: str = "调用外部 HTTP API 接口"
    icon: str = "🌐"

    @classmethod
    def get_inputs(cls) -> List[NodeInput]:
        return [
            NodeInput(
                name="url_params",
                type="object",
                required=False,
                description="URL查询参数"
            ),
            NodeInput(
                name="body",
                type="any",
                required=False,
                description="请求体数据"
            ),
            NodeInput(
                name="headers",
                type="object",
                required=False,
                description="请求头"
            )
        ]

    @classmethod
    def get_outputs(cls) -> List[NodeOutput]:
        return [
            NodeOutput(
                name="status_code",
                type="integer",
                description="HTTP响应状态码"
            ),
            NodeOutput(
                name="response",
                type="any",
                description="响应数据（JSON自动解析）"
            ),
            NodeOutput(
                name="response_text",
                type="string",
                description="原始响应文本"
            ),
            NodeOutput(
                name="headers",
                type="object",
                description="响应头"
            ),
            NodeOutput(
                name="duration_ms",
                type="integer",
                description="请求耗时（毫秒）"
            )
        ]

    @classmethod
    def get_config_schema(cls) -> Dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "url": {
                    "type": "string",
                    "description": "请求URL，支持模板变量",
                    "required": True
                },
                "method": {
                    "type": "string",
                    "enum": ["GET", "POST", "PUT", "DELETE", "PATCH", "HEAD", "OPTIONS"],
                    "description": "HTTP方法",
                    "default": "GET"
                },
                "headers": {
                    "type": "object",
                    "description": "默认请求头",
                    "default": {}
                },
                "body_type": {
                    "type": "string",
                    "enum": ["json", "form", "text", "none"],
                    "description": "请求体类型",
                    "default": "json"
                },
                "timeout": {
                    "type": "integer",
                    "description": "超时时间（秒）",
                    "default": 30,
                    "minimum": 1,
                    "maximum": 300
                },
                "retry_count": {
                    "type": "integer",
                    "description": "重试次数",
                    "default": 0,
                    "minimum": 0,
                    "maximum": 5
                },
                "retry_delay": {
                    "type": "integer",
                    "description": "重试间隔（秒）",
                    "default": 1
                },
                "ignore_ssl": {
                    "type": "boolean",
                    "description": "忽略SSL证书验证",
                    "default": False
                }
            },
            "required": ["url"]
        }

    async def execute(
        self,
        context: ExecutionContext,
        node_state: NodeExecutionState,
        inputs: Dict[str, Any],
        config: Dict[str, Any]
    ) -> Dict[str, Any]:
        import time

        url_template = config["url"]
        method = config.get("method", "GET").upper()
        timeout = config.get("timeout", 30)
        retry_count = config.get("retry_count", 0)
        retry_delay = config.get("retry_delay", 1)
        body_type = config.get("body_type", "json")
        ignore_ssl = config.get("ignore_ssl", False)

        url = context.render_template(url_template)

        default_headers = config.get("headers", {})
        input_headers = inputs.get("headers", {})
        headers = {**default_headers, **input_headers}

        url_params = inputs.get("url_params", {})
        body = inputs.get("body")

        last_error = None
        start_time = time.time()

        for attempt in range(retry_count + 1):
            try:
                async with httpx.AsyncClient(
                    timeout=timeout,
                    verify=not ignore_ssl
                ) as client:
                    kwargs = {
                        "headers": headers,
                        "params": url_params
                    }

                    if body is not None and method in ["POST", "PUT", "PATCH"]:
                        if body_type == "json":
                            kwargs["json"] = body
                        elif body_type == "form":
                            kwargs["data"] = body
                        elif body_type == "text":
                            kwargs["content"] = str(body)

                    response = await client.request(method, url, **kwargs)

                    duration_ms = int((time.time() - start_time) * 1000)

                    try:
                        response_data = response.json()
                    except (json.JSONDecodeError, ValueError):
                        response_data = response.text

                    node_state.tokens_input = len(str(body or url_params)) // 4
                    node_state.tokens_output = len(str(response_data)) // 4

                    return {
                        "status_code": response.status_code,
                        "response": response_data,
                        "response_text": response.text,
                        "headers": dict(response.headers),
                        "duration_ms": duration_ms
                    }

            except Exception as e:
                last_error = e
                if attempt < retry_count:
                    await asyncio.sleep(retry_delay)
                continue

        duration_ms = int((time.time() - start_time) * 1000)
        raise Exception(f"HTTP request failed after {retry_count + 1} attempts: {last_error}")


import asyncio
