#!/usr/bin/env python3
"""
示例工作流演示脚本

展示如何使用 LLM 应用编排平台的核心功能：
1. 注册表初始化
2. 创建工作流 DAG
3. 执行工作流
4. 变量作用域与节点间数据传递
5. 流式输出

运行方式: python example_workflow.py
"""
import asyncio
import json
import sys
from typing import Dict, Any

from apps import initialize_registry
from apps.workflow.contracts import NodeRegistry, ToolRegistry
from apps.workflow.schemas import (
    WorkflowGraph,
    WorkflowNode,
    WorkflowEdge,
    VariableDef,
)
from apps.engine.context import ExecutionContext, VariableStore, DAGAnalyzer
from apps.engine.scheduler import WorkflowExecutor
from apps.engine.state import ExecutionState
from apps.core.utils import generate_id, render_template
from apps.core.config import get_settings

settings = get_settings()


def print_separator(title: str = ""):
    print("\n" + "=" * 80)
    if title:
        print(f"  {title}")
        print("=" * 80)


async def demo_1_registry():
    """演示 1: 注册表与扩展契约"""
    print_separator("演示 1: 注册表与扩展契约")

    print("\n📋 已注册的节点类型:")
    for node_type in NodeRegistry.list():
        print(f"  - [{node_type.category}] {node_type.name} ({node_type.type})")
        print(f"    输入: {[i.name for i in node_type.inputs]}")
        print(f"    输出: {[o.name for o in node_type.outputs]}")

    print("\n🔧 已注册的工具:")
    for tool in ToolRegistry.list():
        func = tool["function"]
        print(f"  - {func['name']}: {func['description']}")
        print(f"    参数: {list(func['parameters']['properties'].keys())}")


def create_sample_workflow() -> WorkflowGraph:
    """创建一个示例工作流: 问答助手 RAG 流程"""

    nodes = [
        WorkflowNode(
            id="start",
            type="variable_assign",
            name="输入变量",
            position={"x": 100, "y": 100},
            config={
                "assignments": [
                    {"variable": "user_question", "value": "{{input.question}}", "operation": "set"},
                    {"variable": "user_name", "value": "{{input.name}}", "operation": "set"},
                ]
            },
        ),
        WorkflowNode(
            id="knowledge_search",
            type="knowledge_retrieval",
            name="知识库检索",
            position={"x": 100, "y": 250},
            config={
                "knowledge_base_id": "sample_kb",
                "top_k": 3,
                "score_threshold": 0.5,
            },
        ),
        WorkflowNode(
            id="prompt_build",
            type="prompt_template",
            name="构建提示词",
            position={"x": 350, "y": 250},
            config={
                "template": {
                    "system": "你是一个专业的助手，请根据以下上下文回答用户问题。\n\n上下文:\n{{knowledge_search.context}}",
                    "messages": [
                        {"role": "user", "content": "{{user_name}} 问: {{user_question}}"}
                    ],
                },
                "variables": [
                    {"name": "user_question", "type": "string"},
                    {"name": "user_name", "type": "string"},
                ],
            },
        ),
        WorkflowNode(
            id="llm_call",
            type="llm",
            name="LLM 回答",
            position={"x": 600, "y": 250},
            config={
                "model": "stub-gpt-4",
                "temperature": 0.7,
                "max_tokens": 1000,
                "enable_streaming": True,
            },
        ),
        WorkflowNode(
            id="check_answer",
            type="condition_branch",
            name="检查回答",
            position={"x": 850, "y": 250},
            config={
                "conditions": [
                    {
                        "id": "has_answer",
                        "label": "有有效回答",
                        "expression": {
                            "left": "{{llm_call.content}}",
                            "operator": "not_empty",
                        },
                        "target": "format_answer",
                    }
                ],
                "default_target": "default_answer",
            },
        ),
        WorkflowNode(
            id="format_answer",
            type="variable_assign",
            name="格式化回答",
            position={"x": 1100, "y": 150},
            config={
                "assignments": [
                    {
                        "variable": "final_answer",
                        "value": "✅ 回答: {{llm_call.content}}\n\n参考资料:\n{% for doc in knowledge_search.documents %}- [{{doc.metadata.source}}] 相似度: {{doc.score}}\n{% endfor %}",
                        "operation": "set",
                    }
                ]
            },
        ),
        WorkflowNode(
            id="default_answer",
            type="variable_assign",
            name="默认回答",
            position={"x": 1100, "y": 350},
            config={
                "assignments": [
                    {
                        "variable": "final_answer",
                        "value": "抱歉，我无法回答这个问题。",
                        "operation": "set",
                    }
                ]
            },
        ),
    ]

    edges = [
        WorkflowEdge(id="e1", source="start", target="knowledge_search"),
        WorkflowEdge(id="e2", source="knowledge_search", target="prompt_build"),
        WorkflowEdge(id="e3", source="prompt_build", target="llm_call"),
        WorkflowEdge(id="e4", source="llm_call", target="check_answer"),
        WorkflowEdge(id="e5", source="check_answer", target="format_answer", source_handle="has_answer"),
        WorkflowEdge(id="e6", source="check_answer", target="default_answer", source_handle="default"),
    ]

    variables = [
        VariableDef(name="input.question", type="string", description="用户问题"),
        VariableDef(name="input.name", type="string", description="用户姓名", default="用户"),
        VariableDef(name="final_answer", type="string", description="最终回答"),
    ]

    return WorkflowGraph(
        nodes=nodes,
        edges=edges,
        variables=variables,
        entry_node="start",
    )


async def demo_2_workflow_execution():
    """演示 2: 工作流执行"""
    print_separator("演示 2: 工作流执行 - RAG 问答助手")

    workflow_graph = create_sample_workflow()
    print(f"\n📊 工作流结构:")
    print(f"  - 节点数: {len(workflow_graph.nodes)}")
    print(f"  - 边数: {len(workflow_graph.edges)}")

    analyzer = DAGAnalyzer(workflow_graph)
    topo_order = analyzer.topological_sort()
    print(f"  - 拓扑顺序: {topo_order}")

    workflow_id = generate_id("wf")
    version_id = generate_id("ver")
    execution_id = generate_id("exec")
    tenant_id = "demo_tenant"

    input_vars = {
        "input": {
            "question": "什么是大语言模型?",
            "name": "张三",
        }
    }

    print(f"\n🚀 开始执行工作流:")
    print(f"  工作流 ID: {workflow_id}")
    print(f"  执行 ID: {execution_id}")
    print(f"  输入变量: {json.dumps(input_vars, ensure_ascii=False, indent=2)}")

    variable_store = VariableStore(
        workflow_vars={"user_name": "默认用户"},
        env_vars={"ENV": "demo"},
    )

    async def stream_callback(event: Dict[str, Any]):
        event_type = event.get("type", "")
        if event_type == "node_started":
            print(f"\n  ▶️ 节点开始: {event['node_id']} ({event['node_name']})")
        elif event_type == "node_completed":
            print(f"  ✅ 节点完成: {event['node_id']} - 耗时 {event['duration_ms']}ms, Token: {event.get('tokens', 0)}")
        elif event_type == "stream_chunk":
            content = event.get("content", "")
            if content:
                print(f"  📤 流式输出: {content[:50]}...")
        elif event_type == "node_skipped":
            print(f"  ⏭️  节点跳过: {event['node_id']}")

    context = ExecutionContext(
        execution_id=execution_id,
        workflow_id=workflow_id,
        version_id=version_id,
        tenant_id=tenant_id,
        variable_store=variable_store,
        input_data=input_vars,
        stream_callback=stream_callback,
    )

    for key, value in input_vars.items():
        context.variables.set(key, value)

    context.variables.set("workflow_name", "RAG 问答助手", scope="workflow")

    executor = WorkflowExecutor(
        workflow_graph=workflow_graph,
        context=context,
    )

    print(f"\n⚙️  执行中...")
    result_state = await executor.execute()

    print_separator("执行结果")
    print(f"\n📈 执行状态: {result_state.status.value}")
    print(f"⏱️  总耗时: {result_state.total_duration_ms}ms")
    print(f"🔢 总 Token: {result_state.total_tokens}")
    print(f"📋 执行顺序: {result_state.execution_order}")

    print(f"\n📦 变量存储:")
    print(f"  - 工作流变量: {json.dumps(context.variables.workflow_vars, ensure_ascii=False, indent=4)}")
    print(f"  - 节点输出: {json.dumps(context.variables.node_outputs, ensure_ascii=False, indent=4)}")

    print(f"\n🔍 节点执行详情:")
    for node_id, node_state in result_state.node_states.items():
        status_icon = {
            "success": "✅",
            "failed": "❌",
            "skipped": "⏭️",
            "running": "🔄",
            "pending": "⏳",
            "ready": "📋",
        }.get(node_state.status.value, "❓")

        print(f"\n  {status_icon} {node_id}:")
        print(f"    状态: {node_state.status.value}")
        print(f"    输入: {json.dumps(node_state.inputs, ensure_ascii=False)[:100]}...")
        print(f"    输出: {json.dumps(node_state.outputs, ensure_ascii=False)[:100]}...")
        if node_state.duration_ms:
            print(f"    耗时: {node_state.duration_ms}ms")
        if node_state.tokens:
            print(f"    Token: {node_state.tokens}")

    final_answer = context.variables.get("final_answer")
    print(f"\n💬 最终回答:")
    print("-" * 80)
    print(final_answer)
    print("-" * 80)

    return result_state


async def demo_3_variable_scope():
    """演示 3: 变量作用域"""
    print_separator("演示 3: 5 层变量作用域系统")

    from apps.engine.context import VariableScope, VariableStore

    store = VariableStore(
        global_vars={"app_name": "LLM Orchestrator", "version": "1.0.0"},
        workflow_vars={"workflow_name": "Demo Workflow", "priority": "high"},
        session_vars={"user_id": "user_123", "conversation_id": "conv_456"},
        node_outputs={
            "node_a": {"result": "来自节点A的结果", "score": 0.95},
            "node_b": {"result": "来自节点B的结果", "details": {"key": "value"}},
        },
        env_vars={"DEBUG": "true", "LOG_LEVEL": "info"},
    )

    print("\n🔍 变量查找优先级: NODE → SESSION → WORKFLOW → GLOBAL → ENV")
    print("\n📋 测试变量访问:")

    test_cases = [
        ("node_a.result", "节点输出 - 嵌套访问"),
        ("node_b.details.key", "节点输出 - 深层嵌套"),
        ("user_id", "会话变量"),
        ("workflow_name", "工作流变量"),
        ("app_name", "全局变量"),
        ("DEBUG", "环境变量"),
    ]

    for var_path, description in test_cases:
        try:
            value = store.get(var_path)
            print(f"  ✅ {{ {{ {var_path} }} }} = {value} ({description})")
        except Exception as e:
            print(f"  ❌ {{ {{ {var_path} }} }} - {e}")

    print("\n🔄 测试模板渲染:")
    template = "用户 {{user_id}} 在工作流 {{workflow_name}} 中使用 {{app_name}} v{{version}}"
    rendered = render_template(template, {
        "user_id": store.get("user_id"),
        "workflow_name": store.get("workflow_name"),
        "app_name": store.get("app_name"),
        "version": store.get("version"),
    })
    print(f"  模板: {template}")
    print(f"  渲染: {rendered}")

    print("\n✏️  测试变量设置:")
    store.set("new_var", "新变量值", scope=VariableScope.WORKFLOW)
    print(f"  设置 workflow.new_var = '新变量值'")
    print(f"  获取: {store.get('new_var')}")

    store.set_node_output("node_c", {"output": "新节点输出"})
    print(f"\n  设置 node_c.output = '新节点输出'")
    print(f"  获取: {store.get('node_c.output')}")


async def demo_4_extension_contract():
    """演示 4: 扩展契约 - 新增自定义节点"""
    print_separator("演示 4: 扩展契约 - 新增自定义节点")

    from apps.workflow.contracts import register_node, NodeInput, NodeOutput
    from apps.nodes.base import BaseWorkflowNode
    from apps.engine.context import ExecutionContext
    from apps.engine.state import NodeExecutionState
    from typing import Any, Dict, List

    @register_node
    class CustomTranslationNode(BaseWorkflowNode):
        """自定义翻译节点 - 展示如何扩展新节点类型"""
        type: str = "custom_translation"
        name: str = "自定义翻译"
        category: str = "custom"
        description: str = "将文本翻译为指定语言"
        icon: str = "🌐"

        @classmethod
        def get_inputs(cls) -> List[NodeInput]:
            return [
                NodeInput(name="text", type="string", required=True, description="待翻译文本"),
                NodeInput(name="target_lang", type="string", required=False, default="en", description="目标语言"),
            ]

        @classmethod
        def get_outputs(cls) -> List[NodeOutput]:
            return [
                NodeOutput(name="translated_text", type="string", description="翻译后的文本"),
                NodeOutput(name="source_lang", type="string", description="源语言"),
            ]

        @classmethod
        def get_config_schema(cls) -> Dict[str, Any]:
            return {
                "type": "object",
                "properties": {
                    "translate_engine": {
                        "type": "string",
                        "enum": ["google", "baidu", "stub"],
                        "default": "stub",
                    }
                },
                "required": []
            }

        async def execute(
            self,
            context: ExecutionContext,
            node_state: NodeExecutionState,
            inputs: Dict[str, Any],
            config: Dict[str, Any],
        ) -> Dict[str, Any]:
            text = inputs.get("text", "")
            target_lang = inputs.get("target_lang", config.get("target_lang", "en"))
            engine = config.get("translate_engine", "stub")

            translations = {
                "en": f"[Translated to English] {text}",
                "ja": f"[日本語に翻訳] {text}",
                "zh": f"[翻译成中文] {text}",
            }

            translated = translations.get(target_lang, f"[{target_lang}] {text}")

            return {
                "translated_text": translated,
                "source_lang": "auto",
            }

    print("\n✨ 已注册自定义节点: CustomTranslationNode")
    print(f"   类型: {CustomTranslationNode.type}")
    print(f"   名称: {CustomTranslationNode.name}")

    print("\n📋 验证节点已注册到 NodeRegistry:")
    node_config = NodeRegistry.get(CustomTranslationNode.type)
    print(f"   输入: {[i.name for i in node_config.get_inputs()]}")
    print(f"   输出: {[o.name for o in node_config.get_outputs()]}")
    print(f"   配置 Schema: {json.dumps(node_config.get_config_schema(), indent=2)}")

    print("\n🔧 现在可以在工作流中使用这个节点了!")
    print(f"   完整的节点类型列表: {NodeRegistry.list_types()}")


async def demo_5_custom_tool():
    """演示 5: 扩展契约 - 新增自定义工具"""
    print_separator("演示 5: 扩展契约 - 新增自定义工具")

    from apps.workflow.contracts import register_tool, BaseTool
    from typing import Any, Dict

    @register_tool
    class WeatherForecastTool(BaseTool):
        """自定义天气预报工具 - 展示如何扩展新工具"""
        name: str = "weather_forecast"
        description: str = "获取指定城市的天气预报"
        version: str = "1.0"

        @classmethod
        def get_parameters_schema(cls) -> Dict[str, Any]:
            return {
                "type": "object",
                "properties": {
                    "city": {
                        "type": "string",
                        "description": "城市名称，如: 北京、上海、广州",
                    },
                    "days": {
                        "type": "integer",
                        "description": "预报天数 (1-7)",
                        "default": 3,
                        "minimum": 1,
                        "maximum": 7,
                    },
                    "unit": {
                        "type": "string",
                        "enum": ["celsius", "fahrenheit"],
                        "default": "celsius",
                        "description": "温度单位",
                    },
                },
                "required": ["city"],
            }

        @classmethod
        async def execute(cls, **kwargs) -> Any:
            city = kwargs.get("city", "")
            days = kwargs.get("days", 3)
            unit = kwargs.get("unit", "celsius")

            unit_symbol = "°C" if unit == "celsius" else "°F"

            forecast = []
            for i in range(days):
                base_temp = 20 + i * 2
                forecast.append({
                    "date": f"第{i+1}天",
                    "weather": ["晴天", "多云", "小雨", "阴天"][i % 4],
                    "temp_high": f"{base_temp}{unit_symbol}",
                    "temp_low": f"{base_temp - 10}{unit_symbol}",
                    "humidity": f"{40 + i * 10}%",
                })

            return {
                "city": city,
                "unit": unit,
                "forecast": forecast,
                "source": "Mock Weather API",
            }

    print("\n✨ 已注册自定义工具: WeatherForecastTool")
    print(f"   名称: {WeatherForecastTool.name}")
    print(f"   描述: {WeatherForecastTool.description}")

    print("\n📋 验证工具已注册到 ToolRegistry:")
    tool_desc = WeatherForecastTool.get_description()
    print(f"   参数 Schema: {json.dumps(tool_desc['function']['parameters'], indent=2, ensure_ascii=False)}")

    print("\n🔧 测试工具执行:")
    result = await WeatherForecastTool.execute(city="北京", days=3, unit="celsius")
    print(f"   输入: city='北京', days=3, unit='celsius'")
    print(f"   输出: {json.dumps(result, indent=2, ensure_ascii=False)}")

    print("\n📋 完整的工具列表:")
    for tool_name in ToolRegistry.list_names():
        print(f"   - {tool_name}")


async def main():
    print("\n" + "╔" + "═" * 78 + "╗")
    print("║" + " " * 20 + "🚀 LLM 应用编排平台 - 功能演示" + " " * 23 + "║")
    print("╚" + "═" * 78 + "╝")

    print("\n📦 初始化注册表...")
    initialize_registry()
    print("✅ 注册表初始化完成\n")

    try:
        await demo_1_registry()
        await demo_2_workflow_execution()
        await demo_3_variable_scope()
        await demo_4_extension_contract()
        await demo_5_custom_tool()

        print_separator("🎉 所有演示完成!")
        print("\n📚 下一步操作建议:")
        print("  1. 查看 ARCHITECTURE.md 了解完整架构设计")
        print("  2. 运行 'python main.py' 启动 API 服务")
        print("  3. 访问 http://localhost:8000/docs 查看 API 文档")
        print("  4. 查看 apps/nodes/ 目录学习如何扩展新节点")
        print("  5. 查看 apps/tools/ 目录学习如何扩展新工具")
        print("\n")

    except Exception as e:
        print(f"\n❌ 演示执行出错: {e}")
        import traceback
        traceback.print_exc()
        return 1

    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
