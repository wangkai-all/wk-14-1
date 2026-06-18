from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional, Type, TYPE_CHECKING
from dataclasses import dataclass, field

if TYPE_CHECKING:
    from apps.engine.context import ExecutionContext
    from apps.engine.state import NodeExecutionState


@dataclass
class NodeInput:
    name: str
    type: str = "any"
    required: bool = False
    default: Any = None
    description: str = ""
    supported_modes: List[str] = field(default_factory=lambda: ["value", "reference"])


@dataclass
class NodeOutput:
    name: str
    type: str = "any"
    description: str = ""


@dataclass
class NodeTypeConfig:
    type: str
    name: str
    category: str
    description: str
    icon: Optional[str] = None
    inputs: List[NodeInput] = field(default_factory=list)
    outputs: List[NodeOutput] = field(default_factory=list)
    config_schema: Dict[str, Any] = field(default_factory=dict)


class BaseNode(ABC):
    type: str = "base"
    name: str = "Base Node"
    category: str = "general"
    description: str = ""
    icon: Optional[str] = None

    @classmethod
    def get_config(cls) -> NodeTypeConfig:
        return NodeTypeConfig(
            type=cls.type,
            name=cls.name,
            category=cls.category,
            description=cls.description,
            icon=cls.icon,
            inputs=cls.get_inputs(),
            outputs=cls.get_outputs(),
            config_schema=cls.get_config_schema()
        )

    @classmethod
    @abstractmethod
    def get_inputs(cls) -> List[NodeInput]:
        pass

    @classmethod
    @abstractmethod
    def get_outputs(cls) -> List[NodeOutput]:
        pass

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

    @abstractmethod
    async def execute(
        self,
        context: "ExecutionContext",
        node_state: "NodeExecutionState",
        inputs: Dict[str, Any],
        config: Dict[str, Any]
    ) -> Dict[str, Any]:
        pass


class BaseTool(ABC):
    name: str = "base_tool"
    description: str = ""
    version: str = "1.0"

    @classmethod
    @abstractmethod
    def get_parameters_schema(cls) -> Dict[str, Any]:
        pass

    @classmethod
    def get_description(cls) -> Dict[str, Any]:
        return {
            "type": "function",
            "function": {
                "name": cls.name,
                "description": cls.description,
                "parameters": cls.get_parameters_schema()
            }
        }

    @classmethod
    @abstractmethod
    async def execute(cls, **kwargs) -> Any:
        pass


class BaseLLMProvider(ABC):
    provider_name: str = "base"

    @abstractmethod
    async def chat_completion(
        self,
        messages: List[Dict[str, Any]],
        model: Optional[str] = None,
        temperature: float = 0.7,
        max_tokens: Optional[int] = None,
        tools: Optional[List[Dict[str, Any]]] = None,
        stream: bool = False,
        **kwargs
    ) -> Dict[str, Any]:
        pass

    @abstractmethod
    async def embedding(
        self,
        texts: List[str],
        model: Optional[str] = None,
        **kwargs
    ) -> List[List[float]]:
        pass


class BaseVectorStore(ABC):
    store_name: str = "base"

    @abstractmethod
    async def add_vectors(
        self,
        collection_name: str,
        vectors: List[List[float]],
        metadata: List[Dict[str, Any]],
        ids: Optional[List[str]] = None,
        **kwargs
    ) -> List[str]:
        pass

    @abstractmethod
    async def search(
        self,
        collection_name: str,
        query_vector: List[float],
        top_k: int = 5,
        filter: Optional[Dict[str, Any]] = None,
        **kwargs
    ) -> List[Dict[str, Any]]:
        pass

    @abstractmethod
    async def delete(
        self,
        collection_name: str,
        ids: Optional[List[str]] = None,
        filter: Optional[Dict[str, Any]] = None,
        **kwargs
    ) -> bool:
        pass

    async def create_collection(self, collection_name: str, **kwargs) -> bool:
        return True

    async def delete_collection(self, collection_name: str, **kwargs) -> bool:
        return True


class NodeRegistry:
    _node_types: Dict[str, Type[BaseNode]] = {}

    @classmethod
    def register(cls, node_class: Type[BaseNode]) -> Type[BaseNode]:
        cls._node_types[node_class.type] = node_class
        return node_class

    @classmethod
    def get(cls, node_type: str) -> Type[BaseNode]:
        from apps.core.exceptions import NodeTypeNotFound
        if node_type not in cls._node_types:
            raise NodeTypeNotFound(node_type)
        return cls._node_types[node_type]

    @classmethod
    def has(cls, node_type: str) -> bool:
        return node_type in cls._node_types

    @classmethod
    def list(cls) -> List[NodeTypeConfig]:
        return [node_class.get_config() for node_class in cls._node_types.values()]

    @classmethod
    def list_types(cls) -> List[str]:
        return list(cls._node_types.keys())


class ToolRegistry:
    _tools: Dict[str, Type[BaseTool]] = {}

    @classmethod
    def register(cls, tool_class: Type[BaseTool]) -> Type[BaseTool]:
        cls._tools[tool_class.name] = tool_class
        return tool_class

    @classmethod
    def get(cls, tool_name: str) -> Type[BaseTool]:
        from apps.core.exceptions import ToolNotFound
        if tool_name not in cls._tools:
            raise ToolNotFound(tool_name)
        return cls._tools[tool_name]

    @classmethod
    def has(cls, tool_name: str) -> bool:
        return tool_name in cls._tools

    @classmethod
    def list(cls) -> List[Dict[str, Any]]:
        return [tool_class.get_description() for tool_class in cls._tools.values()]

    @classmethod
    def list_names(cls) -> List[str]:
        return list(cls._tools.keys())


class LLMProviderRegistry:
    _providers: Dict[str, Type[BaseLLMProvider]] = {}

    @classmethod
    def register(cls, provider_class: Type[BaseLLMProvider]) -> Type[BaseLLMProvider]:
        cls._providers[provider_class.provider_name] = provider_class
        return provider_class

    @classmethod
    def get(cls, provider_name: str) -> BaseLLMProvider:
        from apps.core.exceptions import LLMProviderException
        if provider_name not in cls._providers:
            raise LLMProviderException(
                code="PROVIDER_NOT_FOUND",
                message=f"LLM provider '{provider_name}' not found",
                details={"provider_name": provider_name}
            )
        return cls._providers[provider_name]()

    @classmethod
    def has(cls, provider_name: str) -> bool:
        return provider_name in cls._providers

    @classmethod
    def list(cls) -> List[str]:
        return list(cls._providers.keys())


class VectorStoreRegistry:
    _stores: Dict[str, Type[BaseVectorStore]] = {}

    @classmethod
    def register(cls, store_class: Type[BaseVectorStore]) -> Type[BaseVectorStore]:
        cls._stores[store_class.store_name] = store_class
        return store_class

    @classmethod
    def get(cls, store_name: str) -> BaseVectorStore:
        from apps.core.exceptions import KnowledgeException
        if store_name not in cls._stores:
            raise KnowledgeException(
                code="VECTOR_STORE_NOT_FOUND",
                message=f"Vector store '{store_name}' not found",
                details={"store_name": store_name}
            )
        return cls._stores[store_name]()

    @classmethod
    def has(cls, store_name: str) -> bool:
        return store_name in cls._stores

    @classmethod
    def list(cls) -> List[str]:
        return list(cls._stores.keys())


def register_node(node_class: Type[BaseNode]) -> Type[BaseNode]:
    return NodeRegistry.register(node_class)


def register_tool(tool_class: Type[BaseTool]) -> Type[BaseTool]:
    return ToolRegistry.register(tool_class)


def register_llm_provider(provider_class: Type[BaseLLMProvider]) -> Type[BaseLLMProvider]:
    return LLMProviderRegistry.register(provider_class)


def register_vector_store(store_class: Type[BaseVectorStore]) -> Type[BaseVectorStore]:
    return VectorStoreRegistry.register(store_class)
