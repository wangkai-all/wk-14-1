from typing import Any, Dict, List
import json

from apps.workflow.contracts import register_node, NodeInput, NodeOutput
from apps.nodes.base import BaseWorkflowNode
from apps.engine.context import ExecutionContext
from apps.engine.state import NodeExecutionState


@register_node
class CodeNode(BaseWorkflowNode):
    type: str = "code"
    name: str = "代码节点"
    category: str = "advanced"
    description: str = "执行自定义Python代码（沙箱占位实现）"
    icon: str = "💻"

    @classmethod
    def get_inputs(cls) -> List[NodeInput]:
        return [
            NodeInput(
                name="args",
                type="object",
                required=False,
                description="传递给代码的参数字典，可在代码中通过 args 访问"
            )
        ]

    @classmethod
    def get_outputs(cls) -> List[NodeOutput]:
        return [
            NodeOutput(
                name="result",
                type="any",
                description="代码执行返回值"
            ),
            NodeOutput(
                name="logs",
                type="array",
                description="代码执行中的打印输出"
            ),
            NodeOutput(
                name="variables",
                type="object",
                description="代码执行后设置的变量"
            )
        ]

    @classmethod
    def get_config_schema(cls) -> Dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "code": {
                    "type": "string",
                    "description": "Python代码，最后通过 return 语句返回结果",
                    "default": "# 示例代码\n# args 是输入参数\n# context 是执行上下文\n# 可以使用以下方法:\n# context.get_variable(path)\n# context.set_variable(path, value)\n\nresult = args.get('input', 'Hello')\nprint(f'处理: {result}')\nreturn {'output': result.upper()}"
                },
                "timeout": {
                    "type": "integer",
                    "description": "代码执行超时时间（秒）",
                    "default": 10,
                    "minimum": 1,
                    "maximum": 60
                },
                "mode": {
                    "type": "string",
                    "enum": ["expression", "function"],
                    "description": "代码模式：表达式或函数",
                    "default": "function"
                },
                "safe_globals": {
                    "type": "array",
                    "description": "允许使用的全局函数/模块",
                    "default": ["json", "math", "re", "datetime", "time"]
                }
            },
            "required": ["code"]
        }

    async def execute(
        self,
        context: ExecutionContext,
        node_state: NodeExecutionState,
        inputs: Dict[str, Any],
        config: Dict[str, Any]
    ) -> Dict[str, Any]:
        import asyncio
        import io
        import sys
        import traceback

        code = config.get("code", "")
        timeout = config.get("timeout", 10)
        safe_globals = config.get("safe_globals", [])

        args = inputs.get("args", {})
        logs = []

        class PrintCapture:
            def __init__(self):
                self.logs = []
            def write(self, text):
                if text.strip():
                    self.logs.append(text.strip())
            def flush(self):
                pass

        print_capture = PrintCapture()

        allowed_modules = {}
        for mod_name in safe_globals:
            try:
                allowed_modules[mod_name] = __import__(mod_name)
            except ImportError:
                pass

        safe_env = {
            **allowed_modules,
            "json": __import__("json"),
            "print": lambda *args, **kwargs: print_capture.write(" ".join(map(str, args))),
            "True": True,
            "False": False,
            "None": None,
            "list": list,
            "dict": dict,
            "str": str,
            "int": int,
            "float": float,
            "bool": bool,
            "len": len,
            "range": range,
            "enumerate": enumerate,
            "zip": zip,
            "map": map,
            "filter": filter,
            "min": min,
            "max": max,
            "sum": sum,
            "abs": abs,
            "round": round,
            "sorted": sorted,
            "reversed": reversed,
        }

        local_vars = {
            "args": args,
            "context": context,
            "result": None,
        }

        result = None
        error = None

        async def run_code():
            nonlocal result, error
            try:
                old_stdout = sys.stdout
                sys.stdout = print_capture

                wrapped_code = f"""
async def __code_func__(args, context):
{self._indent_code(code)}

"""
                exec(wrapped_code, safe_env, local_vars)
                func = local_vars["__code_func__"]
                result = await func(args, context)

            except Exception as e:
                error = {
                    "type": type(e).__name__,
                    "message": str(e),
                    "traceback": traceback.format_exc()
                }
            finally:
                sys.stdout = old_stdout

        try:
            await asyncio.wait_for(run_code(), timeout=timeout)
        except asyncio.TimeoutError:
            error = {
                "type": "TimeoutError",
                "message": f"Code execution timed out after {timeout}s",
                "traceback": ""
            }

        if error:
            raise Exception(f"Code execution failed: {error['type']}: {error['message']}")

        output_vars = {k: v for k, v in local_vars.items() if not k.startswith("__") and k not in ["args", "context"]}

        node_state.tokens_input = len(code) // 4
        node_state.tokens_output = len(str(result)) // 4 if result else 0

        return {
            "result": result,
            "logs": print_capture.logs,
            "variables": output_vars
        }

    def _indent_code(self, code: str) -> str:
        lines = code.split("\n")
        indented = []
        for line in lines:
            if "return" in line and not line.strip().startswith("#"):
                line = line.replace("return ", "result = ")
            indented.append("    " + line)
        indented.append("    return result")
        return "\n".join(indented)
