#!/usr/bin/env python3
"""
测试所有模块的导入和注册是否正常工作
"""
import sys
import traceback

def test_import(module_name):
    try:
        __import__(module_name)
        print(f"✅ {module_name}")
        return True
    except Exception as e:
        print(f"❌ {module_name}")
        print(f"   错误: {e}")
        traceback.print_exc()
        return False

def main():
    print("=" * 60)
    print("测试模块导入...")
    print("=" * 60)

    modules = [
        "apps",
        "apps.core",
        "apps.core.config",
        "apps.core.database",
        "apps.core.models",
        "apps.core.schemas",
        "apps.core.exceptions",
        "apps.core.utils",
        "apps.core.logging_config",
        "apps.workflow",
        "apps.workflow.contracts",
        "apps.workflow.models",
        "apps.workflow.schemas",
        "apps.workflow.crud",
        "apps.workflow.service",
        "apps.engine",
        "apps.engine.context",
        "apps.engine.state",
        "apps.engine.scheduler",
        "apps.engine.executor",
        "apps.llm",
        "apps.llm.stub_provider",
        "apps.llm.service",
        "apps.knowledge",
        "apps.knowledge.stub_vectorstore",
        "apps.knowledge.chunker",
        "apps.knowledge.document",
        "apps.knowledge.models",
        "apps.knowledge.service",
        "apps.nodes",
        "apps.nodes.base",
        "apps.nodes.llm_node",
        "apps.nodes.prompt_node",
        "apps.nodes.knowledge_node",
        "apps.nodes.http_node",
        "apps.nodes.condition_node",
        "apps.nodes.variable_node",
        "apps.nodes.code_node",
        "apps.prompt",
        "apps.prompt.models",
        "apps.prompt.service",
        "apps.tools",
        "apps.tools.models",
        "apps.tools.service",
        "apps.runtime",
        "apps.runtime.debugger",
        "apps.runtime.tracing",
        "apps.deployment",
        "apps.deployment.models",
        "apps.deployment.service",
        "apps.observability",
        "apps.observability.models",
        "apps.observability.service",
        "apps.api",
        "apps.api.deps",
        "apps.api.main",
        "apps.api.v1",
        "apps.api.v1.workflow",
        "apps.api.v1.knowledge",
        "apps.api.v1.tools",
        "apps.api.v1.prompts",
        "apps.api.v1.deployment",
        "apps.api.v1.observability",
        "apps.api.v1.websocket",
    ]

    results = []
    for module in modules:
        results.append(test_import(module))

    print("\n" + "=" * 60)
    print(f"测试结果: {sum(results)}/{len(results)} 模块导入成功")
    print("=" * 60)

    if all(results):
        print("\n🎉 所有模块导入成功！")

        print("\n" + "=" * 60)
        print("测试注册表初始化...")
        print("=" * 60)

        try:
            from apps import initialize_registry
            initialize_registry()
            print("✅ initialize_registry() 执行成功")

            from apps.workflow.contracts import (
                NodeRegistry, ToolRegistry,
                LLMProviderRegistry, VectorStoreRegistry
            )

            print(f"\n已注册的节点类型: {NodeRegistry.list_types()}")
            print(f"已注册的工具: {ToolRegistry.list_names()}")
            print(f"已注册的LLM Provider: {LLMProviderRegistry.list()}")
            print(f"已注册的Vector Store: {VectorStoreRegistry.list()}")

            print("\n🎉 所有注册表初始化成功！")
            return 0
        except Exception as e:
            print(f"❌ 注册表初始化失败: {e}")
            traceback.print_exc()
            return 1
    else:
        print("\n❌ 部分模块导入失败，请检查错误信息")
        return 1

if __name__ == "__main__":
    sys.exit(main())
