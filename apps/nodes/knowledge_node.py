from typing import Any, Dict, List

from apps.workflow.contracts import register_node, NodeInput, NodeOutput
from apps.nodes.base import BaseWorkflowNode
from apps.engine.context import ExecutionContext
from apps.engine.state import NodeExecutionState
from apps.workflow.contracts import VectorStoreRegistry
from apps.llm.service import LLMService
from apps.core.config import get_settings
from apps.core.utils import render_template

settings = get_settings()


@register_node
class KnowledgeRetrievalNode(BaseWorkflowNode):
    type: str = "knowledge_retrieval"
    name: str = "知识库检索"
    category: str = "knowledge"
    description: str = "从知识库中检索相关文档片段"
    icon: str = "📚"

    @classmethod
    def get_inputs(cls) -> List[NodeInput]:
        return [
            NodeInput(
                name="query",
                type="string",
                required=True,
                description="检索查询文本"
            ),
            NodeInput(
                name="filter",
                type="object",
                required=False,
                description="元数据过滤条件"
            )
        ]

    @classmethod
    def get_outputs(cls) -> List[NodeOutput]:
        return [
            NodeOutput(
                name="documents",
                type="array",
                description="检索到的文档列表 [{content, score, metadata}]"
            ),
            NodeOutput(
                name="context",
                type="string",
                description="合并后的上下文文本，可直接用于提示词"
            ),
            NodeOutput(
                name="scores",
                type="array",
                description="相似度分数列表"
            )
        ]

    @classmethod
    def get_config_schema(cls) -> Dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "knowledge_base_id": {
                    "type": "string",
                    "description": "知识库ID",
                    "required": True
                },
                "top_k": {
                    "type": "integer",
                    "description": "返回结果数量",
                    "default": 5,
                    "minimum": 1,
                    "maximum": 50
                },
                "score_threshold": {
                    "type": "number",
                    "description": "相似度阈值，低于此分数的结果会被过滤",
                    "default": 0.0,
                    "minimum": 0.0,
                    "maximum": 1.0
                },
                "vector_store": {
                    "type": "string",
                    "description": "向量库类型",
                    "default": "stub"
                },
                "embedding_provider": {
                    "type": "string",
                    "description": "Embedding模型Provider",
                    "default": "stub"
                },
                "context_template": {
                    "type": "string",
                    "description": "上下文合并模板，使用 {{content}} 和 {{metadata.xxx}}",
                    "default": "---\n文档 {{index}}:\n{{content}}\n"
                }
            },
            "required": ["knowledge_base_id"]
        }

    async def execute(
        self,
        context: ExecutionContext,
        node_state: NodeExecutionState,
        inputs: Dict[str, Any],
        config: Dict[str, Any]
    ) -> Dict[str, Any]:
        query = inputs.get("query", "")
        filter_condition = inputs.get("filter") or config.get("filter")
        top_k = config.get("top_k", 5)
        score_threshold = config.get("score_threshold", 0.0)
        knowledge_base_id = config["knowledge_base_id"]
        vector_store_name = config.get("vector_store", settings.VECTOR_STORE_TYPE)
        embedding_provider = config.get("embedding_provider")

        query_vector = await LLMService.embedding(
            texts=[query],
            provider=embedding_provider
        )

        vector_store = VectorStoreRegistry.get(vector_store_name)

        results = await vector_store.search(
            collection_name=knowledge_base_id,
            query_vector=query_vector[0],
            top_k=top_k,
            filter=filter_condition
        )

        if score_threshold > 0:
            results = [r for r in results if r.get("score", 0) >= score_threshold]

        node_state.tokens_input = len(query.split())

        context_template = config.get("context_template", "---\n文档 {{index}}:\n{{content}}\n")
        context_parts = []
        for i, doc in enumerate(results, 1):
            template_context = {
                "index": i,
                "content": doc.get("content", ""),
                "score": doc.get("score", 0),
                "metadata": doc.get("metadata", {})
            }
            rendered = render_template(context_template, template_context)
            context_parts.append(rendered)

        merged_context = "".join(context_parts)
        node_state.tokens_output = len(merged_context.split())

        return {
            "documents": results,
            "context": merged_context,
            "scores": [r.get("score", 0) for r in results]
        }
