from typing import Any, Dict, List, Optional
import json
import time
import httpx
from sqlalchemy.orm import Session
from sqlalchemy import and_

from apps.core.utils import generate_id, render_template
from apps.tools.models import Tool, ToolExecutionLog
from apps.workflow.contracts import BaseTool, register_tool
from apps.core.logging_config import get_logger

logger = get_logger("tools.service")


@register_tool
class HTTPTool(BaseTool):
    name: str = "http_generic"
    description: str = "通用HTTP工具调用"

    @classmethod
    def get_parameters_schema(cls) -> Dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "url": {"type": "string", "description": "请求URL"},
                "method": {"type": "string", "enum": ["GET", "POST", "PUT", "DELETE"], "description": "HTTP方法"},
                "params": {"type": "object", "description": "查询参数"},
                "body": {"type": "object", "description": "请求体"}
            },
            "required": ["url", "method"]
        }

    @classmethod
    async def execute(cls, **kwargs) -> Any:
        url = kwargs.get("url")
        method = kwargs.get("method", "GET")
        params = kwargs.get("params", {})
        body = kwargs.get("body")
        headers = kwargs.get("headers", {})
        timeout = kwargs.get("timeout", 30)

        async with httpx.AsyncClient(timeout=timeout) as client:
            request_kwargs = {"params": params, "headers": headers}
            if body and method in ["POST", "PUT", "PATCH"]:
                request_kwargs["json"] = body

            response = await client.request(method, url, **request_kwargs)
            try:
                return response.json()
            except:
                return {"text": response.text, "status_code": response.status_code}


@register_tool
class SearchTool(BaseTool):
    name: str = "web_search"
    description: str = "搜索互联网信息"

    @classmethod
    def get_parameters_schema(cls) -> Dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "搜索查询词"},
                "num_results": {"type": "integer", "description": "返回结果数量", "default": 5}
            },
            "required": ["query"]
        }

    @classmethod
    async def execute(cls, **kwargs) -> Any:
        query = kwargs.get("query", "")
        num_results = kwargs.get("num_results", 5)

        return {
            "results": [
                {
                    "title": f"关于 {query} 的搜索结果 {i+1}",
                    "snippet": f"这是关于「{query}」的第 {i+1} 条模拟搜索结果。实际使用时请配置真实的搜索API。",
                    "url": f"https://example.com/search?q={query}&page={i+1}"
                }
                for i in range(min(num_results, 5))
            ],
            "query": query,
            "total_results": num_results
        }


@register_tool
class CalculatorTool(BaseTool):
    name: str = "calculator"
    description: str = "执行数学计算"

    @classmethod
    def get_parameters_schema(cls) -> Dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "expression": {"type": "string", "description": "数学表达式，如 '2 + 3 * 4'"}
            },
            "required": ["expression"]
        }

    @classmethod
    async def execute(cls, **kwargs) -> Any:
        expression = kwargs.get("expression", "")
        try:
            allowed_chars = set("0123456789+-*/(). ")
            if not all(c in allowed_chars for c in expression):
                raise ValueError("Invalid characters in expression")

            result = eval(expression, {"__builtins__": {}}, {})
            return {
                "expression": expression,
                "result": result
            }
        except Exception as e:
            return {
                "expression": expression,
                "error": str(e)
            }


@register_tool
class WeatherTool(BaseTool):
    name: str = "get_weather"
    description: str = "获取指定城市的天气信息"

    @classmethod
    def get_parameters_schema(cls) -> Dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "city": {"type": "string", "description": "城市名称，如 '北京'、'上海'"},
                "unit": {"type": "string", "enum": ["celsius", "fahrenheit"], "default": "celsius"}
            },
            "required": ["city"]
        }

    @classmethod
    async def execute(cls, **kwargs) -> Any:
        import random
        city = kwargs.get("city", "")
        unit = kwargs.get("unit", "celsius")

        temp = random.randint(15, 35)
        if unit == "fahrenheit":
            temp = int(temp * 9/5 + 32)

        conditions = ["晴朗", "多云", "阴天", "小雨", "大风"]
        condition = random.choice(conditions)

        return {
            "city": city,
            "temperature": temp,
            "unit": unit,
            "condition": condition,
            "humidity": random.randint(30, 80),
            "wind_speed": random.randint(5, 30),
            "forecast": [
                {"day": "今天", "temp": temp, "condition": condition},
                {"day": "明天", "temp": temp + random.randint(-3, 3), "condition": random.choice(conditions)},
                {"day": "后天", "temp": temp + random.randint(-3, 3), "condition": random.choice(conditions)}
            ]
        }


class ToolService:
    @staticmethod
    def create_tool(
        db: Session,
        name: str,
        display_name: str,
        tool_type: str,
        parameters_schema: Dict[str, Any],
        request_config: Dict[str, Any],
        tenant_id: str,
        description: Optional[str] = None,
        auth_config: Optional[Dict] = None,
        category: Optional[str] = None,
        app_id: Optional[str] = None,
    ) -> Tool:
        tool = Tool(
            id=generate_id("tool_"),
            name=name,
            display_name=display_name,
            description=description,
            tool_type=tool_type,
            parameters_schema=parameters_schema,
            request_config=request_config,
            auth_config=auth_config or {},
            category=category,
            version="1.0",
            tenant_id=tenant_id,
            app_id=app_id,
            config={},
            metadata_={}
        )
        db.add(tool)
        db.commit()
        db.refresh(tool)
        return tool

    @staticmethod
    def get_tool(db: Session, tool_id: str, tenant_id: str) -> Optional[Tool]:
        return db.query(Tool).filter(
            and_(
                Tool.id == tool_id,
                Tool.tenant_id == tenant_id,
                Tool.is_deleted == 0
            )
        ).first()

    @staticmethod
    def list_tools(
        db: Session,
        tenant_id: str,
        category: Optional[str] = None,
        tool_type: Optional[str] = None,
        only_enabled: bool = True,
        skip: int = 0,
        limit: int = 100
    ) -> tuple[List[Tool], int]:
        query = db.query(Tool).filter(
            and_(
                Tool.tenant_id == tenant_id,
                Tool.is_deleted == 0
            )
        )
        if category:
            query = query.filter(Tool.category == category)
        if tool_type:
            query = query.filter(Tool.tool_type == tool_type)
        if only_enabled:
            query = query.filter(Tool.is_enabled == 1)

        total = query.count()
        items = query.order_by(Tool.updated_at.desc()).offset(skip).limit(limit).all()
        return items, total

    @staticmethod
    async def execute_tool(
        db: Session,
        tool_id: str,
        tenant_id: str,
        parameters: Dict[str, Any],
        execution_id: Optional[str] = None,
    ) -> Any:
        tool = ToolService.get_tool(db, tool_id, tenant_id)
        if not tool:
            raise Exception(f"Tool {tool_id} not found")

        start_time = time.time()
        error_message = None
        status = "success"
        response = None

        try:
            if tool.tool_type == "http":
                url_template = tool.request_config.get("url", "")
                url = render_template(url_template, parameters)
                method = tool.request_config.get("method", "GET")
                headers = tool.request_config.get("headers", {})
                body_template = tool.request_config.get("body", {})

                body = {}
                if isinstance(body_template, dict):
                    for k, v in body_template.items():
                        if isinstance(v, str) and "{{" in v:
                            body[k] = render_template(v, parameters)
                        else:
                            body[k] = v

                async with httpx.AsyncClient(timeout=30) as client:
                    kwargs = {"headers": headers}
                    if method in ["POST", "PUT", "PATCH"] and body:
                        kwargs["json"] = body
                    elif parameters:
                        kwargs["params"] = parameters

                    resp = await client.request(method, url, **kwargs)
                    try:
                        response = resp.json()
                    except:
                        response = {"text": resp.text}

            else:
                from apps.workflow.contracts import ToolRegistry
                if ToolRegistry.has(tool.name):
                    tool_class = ToolRegistry.get(tool.name)
                    response = await tool_class.execute(**parameters)
                else:
                    raise Exception(f"Unknown tool type: {tool.tool_type}")

        except Exception as e:
            status = "failed"
            error_message = str(e)
            logger.error(f"Tool {tool.name} execution failed: {e}")
            raise

        finally:
            duration_ms = int((time.time() - start_time) * 1000)
            log = ToolExecutionLog(
                id=generate_id("tel_"),
                tool_id=tool_id,
                tool_name=tool.name,
                execution_id=execution_id,
                parameters=parameters,
                response=response,
                status=status,
                duration_ms=duration_ms,
                error_message=error_message,
                tenant_id=tenant_id,
                config={},
                metadata_={}
            )
            db.add(log)
            tool.call_count = (tool.call_count or 0) + 1
            db.commit()

        return response

    @staticmethod
    def get_tool_definition(tool: Tool) -> Dict[str, Any]:
        return {
            "type": "function",
            "function": {
                "name": tool.name,
                "description": tool.description or "",
                "parameters": tool.parameters_schema
            }
        }

    @staticmethod
    def get_available_tools(db: Session, tenant_id: str) -> List[Dict[str, Any]]:
        from apps.workflow.contracts import ToolRegistry
        registered_tools = ToolRegistry.list()

        custom_tools, _ = ToolService.list_tools(db, tenant_id)
        custom_tool_defs = [ToolService.get_tool_definition(t) for t in custom_tools]

        return registered_tools + custom_tool_defs
