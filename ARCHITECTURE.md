# LLM 应用编排 / Agent 工作流平台 - 架构文档

## 1. 项目概述

这是一个类 Dify / Coze 的精简自研版 LLM 应用编排平台后端，采用模块化设计，支持可视化 DAG 工作流编排、知识库 RAG、工具调用、调试运行、应用发布、可观测与计费等完整功能。

**核心特性：**
- 可视化 DAG 工作流编排，7 种内置节点类型
- 5 层变量作用域系统，支持 `{{node_id.output_key}}` 语法
- 完整的知识库 RAG 流水线（文档解析→分块→向量化→检索）
- 工具注册与调用机制，支持参数 Schema 定义
- 单步调试、断点管理、Tracing 追踪
- 工作流发布为对话应用或 API，会话记忆与版本管理
- Token 统计、限流配额、审计日志

---

## 2. 工程目录组织

```
wk-14-1/
├── apps/
│   ├── __init__.py
│   │
│   ├── core/                     # 核心基础模块
│   │   ├── __init__.py
│   │   ├── config.py              # 配置管理（Settings + lru_cache）
│   │   ├── database.py            # SQLAlchemy 数据库连接
│   │   ├── models.py              # ORM 基类（BaseModel/TenantModel）
│   │   ├── schemas.py             # Pydantic Schema 基类
│   │   ├── exceptions.py          # 异常体系
│   │   ├── utils.py               # 通用工具（ID生成、模板渲染、嵌套访问）
│   │   └── logging_config.py      # 日志配置
│   │
│   ├── workflow/                 # 工作流定义模块
│   │   ├── __init__.py
│   │   ├── contracts.py           # ⭐ 核心扩展契约（4个抽象基类 + 4个Registry）
│   │   ├── models.py              # 工作流/版本/节点/边/变量/执行 ORM 模型
│   │   ├── schemas.py             # 工作流相关 Pydantic Schema
│   │   ├── crud.py                # DAG 验证、工作流增删改查
│   │   └── service.py             # 工作流业务逻辑
│   │
│   ├── engine/                   # 工作流执行引擎
│   │   ├── __init__.py
│   │   ├── context.py             # ⭐ 执行上下文、5层变量作用域、DAG分析器
│   │   ├── state.py               # 节点/工作流执行状态机
│   │   ├── scheduler.py           # ⭐ DAG 调度器（拓扑排序+依赖驱动+并发）
│   │   └── executor.py            # 执行服务（持久化+流式+调试）
│   │
│   ├── nodes/                    # 节点类型实现
│   │   ├── __init__.py
│   │   ├── base.py                # 节点基类 BaseWorkflowNode
│   │   ├── llm_node.py            # LLM 调用节点
│   │   ├── prompt_node.py         # 提示词模板节点
│   │   ├── knowledge_node.py      # 知识库检索节点
│   │   ├── http_node.py           # HTTP 工具节点
│   │   ├── condition_node.py      # 条件分支节点
│   │   ├── variable_node.py       # 变量赋值节点
│   │   └── code_node.py           # 代码节点（沙箱执行）
│   │
│   ├── llm/                      # LLM 抽象层
│   │   ├── __init__.py
│   │   ├── service.py             # 统一 LLM 调用接口
│   │   └── stub_provider.py       # Stub/OpenAI Provider 实现
│   │
│   ├── knowledge/                # 知识库 RAG 模块
│   │   ├── __init__.py
│   │   ├── models.py              # 知识库/文档/分块 ORM 模型
│   │   ├── service.py             # 知识库服务（上传/检索/删除）
│   │   ├── document.py            # 多格式文档解析
│   │   ├── chunker.py             # 多种分块策略
│   │   └── stub_vectorstore.py    # 内存向量库（余弦相似度）
│   │
│   ├── tools/                     # 工具调用模块
│   │   ├── __init__.py
│   │   ├── models.py              # 工具/执行日志 ORM 模型
│   │   └── service.py             # 工具注册/执行/管理（内置4个工具）
│   │
│   ├── prompt/                   # 提示词与变量模块
│   │   ├── __init__.py
│   │   ├── models.py              # 模板/少样本/消息模板 ORM 模型
│   │   └── service.py             # 模板管理、消息构建、渲染
│   │
│   ├── runtime/                  # 调试与运行模块
│   │   ├── __init__.py
│   │   ├── debugger.py            # 断点管理、单步执行、调试会话
│   │   └── tracing.py             # OpenTelemetry 风格 Tracing
│   │
│   ├── deployment/               # 发布与会话模块
│   │   ├── __init__.py
│   │   ├── models.py              # 应用/会话/消息/版本 ORM 模型
│   │   └── service.py             # 应用发布、会话管理、消息发送
│   │
│   ├── observability/            # 可观测与计费模块
│   │   ├── __init__.py
│   │   ├── models.py              # 执行日志/Token用量/配额/限流/审计 ORM 模型
│   │   └── service.py             # 日志记录、配额管理、限流、计费
│   │
│   └── api/                       # API 接口层
│       ├── __init__.py
│       ├── deps.py                # 依赖注入（DB会话、租户、限流）
│       ├── main.py                # FastAPI 应用入口、中间件、异常处理
│       └── v1/
│           ├── __init__.py
│           ├── workflow.py        # 工作流管理 API
│           ├── knowledge.py       # 知识库管理 API
│           ├── tools.py           # 工具管理 API
│           ├── prompts.py         # 提示词管理 API
│           ├── deployment.py      # 应用发布与会话 API
│           ├── observability.py   # 可观测与计费 API
│           └── websocket.py       # WebSocket 流式执行、调试、聊天
│
├── main.py                        # 应用启动入口
├── requirements.txt               # Python 依赖
├── pyproject.toml                 # 项目配置
├── .env.example                   # 环境变量示例
└── ARCHITECTURE.md                # 本文档
```

---

## 3. 核心架构设计

### 3.1 DAG 执行模型

#### 3.1.1 整体流程

```
工作流定义（DAG Graph）
       ↓
DAGAnalyzer.analyze() → 拓扑排序 + 依赖分析
       ↓
ExecutionState 初始化所有节点为 PENDING
       ↓
while 未完成:
   ├─ 获取就绪节点（所有入边依赖 SUCCESS）
   ├─ 并发执行多个就绪节点 (asyncio.gather)
   └─ 更新节点状态，触发下游节点检查
       ↓
完成（SUCCESS/FAILED/CANCELLED）
```

#### 3.1.2 拓扑排序算法（Kahn 算法）

位于 [context.py](file:///c:/Users/Administrator/Desktop/0601wangkai/wk-14-1/apps/engine/context.py#L180-L218) `DAGAnalyzer.topological_sort()`:

```python
@staticmethod
def topological_sort(nodes: List[Dict], edges: List[Dict]) -> List[str]:
    in_degree = {node["id"]: 0 for node in nodes}
    adj = {node["id"]: [] for node in nodes}
    
    for edge in edges:
        in_degree[edge["target"]] += 1
        adj[edge["source"]].append(edge["target"])
    
    queue = [nid for nid, d in in_degree.items() if d == 0]
    result = []
    
    while queue:
        nid = queue.pop(0)
        result.append(nid)
        for neighbor in adj[nid]:
            in_degree[neighbor] -= 1
            if in_degree[neighbor] == 0:
                queue.append(neighbor)
    
    if len(result) != len(nodes):
        raise WorkflowValidationError("DAG 存在循环")
    
    return result
```

#### 3.1.3 节点调度逻辑

位于 [scheduler.py](file:///c:/Users/Administrator/Desktop/0601wangkai/wk-14-1/apps/engine/scheduler.py#L45-L80) `NodeScheduler.get_ready_nodes()`:

```python
def get_ready_nodes(self) -> List[str]:
    ready = []
    for node_id, state in self.state.node_states.items():
        if state.status != NodeStatus.PENDING:
            continue
        
        incoming_edges = self.dag_analyzer.get_incoming_edges(node_id)
        if not incoming_edges:  # 入口节点
            state.status = NodeStatus.READY
            ready.append(node_id)
            continue
        
        all_deps_completed = all(
            self.state.node_states[edge["source"]].status == NodeStatus.SUCCESS
            for edge in incoming_edges
        )
        
        if all_deps_completed:
            state.status = NodeStatus.READY
            ready.append(node_id)
    
    return ready
```

#### 3.1.4 并发执行模型

位于 [scheduler.py](file:///c:/Users/Administrator/Desktop/0601wangkai/wk-14-1/apps/engine/scheduler.py#L120-L150) `WorkflowExecutor.execute()`:

```python
async def execute(self) -> ExecutionState:
    while not self._is_execution_complete():
        ready_nodes = self.scheduler.get_ready_nodes()
        if not ready_nodes:
            break
        
        await asyncio.gather(*[
            self._execute_node(node_id)
            for node_id in ready_nodes
        ])
    
    return self.state
```

**关键特性：**
- ✅ 无依赖的节点可以并发执行（独立分支并行）
- ✅ 依赖驱动：只有所有前置节点 SUCCESS 才会执行
- ✅ 短路执行：条件分支跳过的节点标记为 SKIPPED
- ✅ 可取消：支持执行中取消，设置 state.status = "cancelled"

---

### 3.2 变量作用域系统

#### 3.2.1 5 层作用域设计

位于 [context.py](file:///c:/Users/Administrator/Desktop/0601wangkai/wk-14-1/apps/engine/context.py#L40-L70) `VariableScope` 枚举:

| 作用域层级 | 枚举值     | 说明                                   | 生命周期          |
|-----------|-----------|----------------------------------------|-------------------|
| 1（最高） | NODE      | 节点输出，`{{node_id.output_key}}`     | 单次执行          |
| 2         | SESSION   | 会话变量，跨多轮对话持久化             | 会话周期          |
| 3         | WORKFLOW  | 工作流定义的变量                       | 工作流版本周期    |
| 4         | GLOBAL    | 全局变量（跨工作流）                   | 租户周期          |
| 5（最低） | ENV       | 环境变量（.env 配置）                  | 进程周期          |

#### 3.2.2 变量查找顺序

位于 [context.py](file:///c:/Users/Administrator/Desktop/0601wangkai/wk-14-1/apps/engine/context.py#L105-L140) `VariableStore.get()`:

```python
def get(self, var_path: str, scopes: Optional[List[VariableScope]] = None) -> Any:
    scopes = scopes or [
        VariableScope.NODE,
        VariableScope.SESSION,
        VariableScope.WORKFLOW,
        VariableScope.GLOBAL,
        VariableScope.ENV,
    ]
    
    if "." in var_path:  # node_id.output_key 格式
        node_id, key = var_path.split(".", 1)
        return get_nested_value(self._store["node"].get(node_id, {}), key)
    
    for scope in scopes:
        scope_data = self._store.get(scope.value, {})
        if var_path in scope_data:
            return scope_data[var_path]
    
    raise VariableNotFoundError(f"Variable {var_path} not found")
```

#### 3.2.3 模板渲染语法

位于 [utils.py](file:///c:/Users/Administrator/Desktop/0601wangkai/wk-14-1/apps/core/utils.py#L60-L80) `render_template()`:

```python
VAR_PATTERN = re.compile(r"\{\{\s*([a-zA-Z_][a-zA-Z0-9_.]*)\s*\}\}")

def render_template(template: str, context: Dict[str, Any]) -> str:
    def replace_var(match):
        var_path = match.group(1)
        value = get_nested_value(context, var_path)
        return str(value) if value is not None else ""
    return VAR_PATTERN.sub(replace_var, template)
```

**支持的语法：**
- `{{variable}}` - 简单变量
- `{{node_id.output_key}}` - 节点输出引用
- `{{user.profile.name}}` - 嵌套路径访问
- `{{conversation.history[-1].content}}` - 支持列表索引

---

### 3.3 扩展契约设计

#### 3.3.1 四个核心抽象基类

位于 [contracts.py](file:///c:/Users/Administrator/Desktop/0601wangkai/wk-14-1/apps/workflow/contracts.py):

```
BaseNode          → 工作流节点基类
  ├─ get_inputs()    → 声明输入端口
  ├─ get_outputs()   → 声明输出端口
  └─ execute()       → 执行逻辑

BaseTool          → 工具基类
  ├─ get_parameters_schema()  → 参数 Schema（JSON Schema）
  └─ execute()                → 工具执行逻辑

BaseLLMProvider   → LLM Provider 基类
  ├─ chat()         → 对话补全
  ├─ complete()     → 文本补全
  ├─ embedding()    → 向量嵌入
  └─ chat_stream()  → 流式对话

BaseVectorStore   → 向量库基类
  ├─ create_collection()   → 创建集合
  ├─ add_vectors()         → 添加向量
  ├─ search()              → 相似度检索
  ├─ delete()              → 删除向量
  └─ delete_collection()   → 删除集合
```

#### 3.3.2 四个 Registry 注册中心

```python
NodeRegistry        → 节点类型注册表
ToolRegistry        → 工具注册表
LLMProviderRegistry → LLM Provider 注册表
VectorStoreRegistry → 向量库注册表
```

**Registry 通用接口：**
- `.register(name, cls)` - 注册实现类
- `.get(name)` - 获取实现类
- `.has(name)` - 检查是否存在
- `.list()` - 列出所有已注册项

#### 3.3.3 四个装饰器

```python
@register_node           → 注册节点类型
@register_tool           → 注册工具
@register_llm_provider   → 注册 LLM Provider
@register_vector_store   → 注册向量库
```

---

### 3.4 新增节点扩展契约

**步骤：**

1. 在 `apps/nodes/` 下创建新文件 `my_node.py`
2. 继承 `BaseWorkflowNode`
3. 使用 `@register_node` 装饰器
4. 实现 `get_inputs()`, `get_outputs()`, `execute()` 方法

**示例代码：**

```python
from apps.workflow.contracts import register_node, NodeInput, NodeOutput
from apps.nodes.base import BaseWorkflowNode
from apps.engine.context import ExecutionContext
from apps.engine.state import NodeExecutionState

@register_node
class MyCustomNode(BaseWorkflowNode):
    type: str = "custom_node"           # 唯一标识
    name: str = "自定义节点"            # 显示名称
    category: str = "custom"            # 分类
    icon: str = "🔧"                    # 图标
    description: str = "自定义节点描述"

    @classmethod
    def get_inputs(cls) -> List[NodeInput]:
        return [
            NodeInput(name="input_str", type="string", required=True, 
                      description="输入字符串"),
            NodeInput(name="num", type="number", required=False, default=0,
                      description="数字参数"),
        ]

    @classmethod
    def get_outputs(cls) -> List[NodeOutput]:
        return [
            NodeOutput(name="result", type="string", description="处理结果"),
            NodeOutput(name="length", type="number", description="长度"),
        ]

    async def execute(
        self,
        context: ExecutionContext,
        node_state: NodeExecutionState,
        inputs: Dict[str, Any],
        config: Dict[str, Any],
    ) -> Dict[str, Any]:
        input_str = inputs.get("input_str", "")
        num = inputs.get("num", 0)
        
        result = f"{input_str} - processed: {num}"
        
        return {
            "result": result,
            "length": len(result)
        }
```

**自动生效：** 无需修改其他文件，导入即注册！

在 `apps/nodes/__init__.py` 中添加导入：
```python
from .my_node import MyCustomNode
```

---

### 3.5 新增工具扩展契约

**步骤：**

1. 在 `apps/tools/service.py` 或新文件中定义类
2. 继承 `BaseTool`
3. 使用 `@register_tool` 装饰器
4. 实现 `get_parameters_schema()`, `execute()` 方法

**示例代码：**

```python
from apps.workflow.contracts import BaseTool, register_tool

@register_tool
class ImageGeneratorTool(BaseTool):
    name: str = "image_generator"
    description: str = "根据文字描述生成图片"

    @classmethod
    def get_parameters_schema(cls) -> Dict[str, Any]:
        return {
            "type": "object",
            "properties": {
                "prompt": {
                    "type": "string",
                    "description": "图片描述文字"
                },
                "size": {
                    "type": "string",
                    "enum": ["256x256", "512x512", "1024x1024"],
                    "default": "512x512",
                    "description": "图片尺寸"
                },
                "n": {
                    "type": "integer",
                    "default": 1,
                    "description": "生成数量"
                }
            },
            "required": ["prompt"]
        }

    @classmethod
    async def execute(cls, **kwargs) -> Any:
        prompt = kwargs.get("prompt", "")
        size = kwargs.get("size", "512x512")
        n = kwargs.get("n", 1)
        
        # 调用真实的图片生成 API
        # response = await openai.images.generate(prompt=prompt, size=size, n=n)
        
        return {
            "images": [
                {
                    "url": f"https://example.com/generated/{i}.png",
                    "prompt": prompt,
                    "size": size
                }
                for i in range(n)
            ],
            "prompt": prompt
        }
```

**在工作流中使用：**
1. LLM 节点配置 `tool_calls_enabled=True`
2. 选择 `image_generator` 工具
3. LLM 会自动判断何时调用该工具

---

### 3.6 外部模型可替换抽象

#### 3.6.1 抽象基类

位于 [contracts.py](file:///c:/Users/Administrator/Desktop/0601wangkai/wk-14-1/apps/workflow/contracts.py#L260-L320) `BaseLLMProvider`:

```python
class BaseLLMProvider(ABC):
    name: str = "base"
    
    @classmethod
    @abstractmethod
    async def chat(
        cls,
        messages: List[Dict[str, str]],
        model: str,
        temperature: float = 0.7,
        max_tokens: Optional[int] = None,
        tools: Optional[List[Dict]] = None,
        **kwargs
    ) -> LLMResponse:
        pass
    
    @classmethod
    @abstractmethod
    async def embedding(
        cls,
        texts: List[str],
        model: Optional[str] = None,
        **kwargs
    ) -> List[List[float]]:
        pass
```

#### 3.6.2 Stub 实现（默认）

位于 [stub_provider.py](file:///c:/Users/Administrator/Desktop/0601wangkai/wk-14-1/apps/llm/stub_provider.py):

```python
@register_llm_provider
class StubLLMProvider(BaseLLMProvider):
    name: str = "stub"
    
    @classmethod
    async def chat(cls, messages, model, **kwargs) -> LLMResponse:
        last_user_msg = next(
            (m["content"] for m in reversed(messages) if m["role"] == "user"),
            ""
        )
        
        prompt_tokens = sum(len(m["content"]) for m in messages) // 4
        completion_tokens = 100
        
        return LLMResponse(
            content=f"[Stub响应] 收到你的消息：{last_user_msg[:50]}...",
            role="assistant",
            usage=TokenUsage(
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
                total_tokens=prompt_tokens + completion_tokens
            )
        )
    
    @classmethod
    async def embedding(cls, texts, **kwargs) -> List[List[float]]:
        import hashlib
        embeddings = []
        for text in texts:
            h = hashlib.md5(text.encode()).digest()
            vec = [b / 255.0 for b in h[:16]] * 8  # 128维
            norm = sum(x*x for x in vec) ** 0.5
            embeddings.append([x/norm for x in vec])
        return embeddings
```

#### 3.6.3 OpenAI 实现示例

```python
@register_llm_provider
class OpenAIProvider(BaseLLMProvider):
    name: str = "openai"
    
    @classmethod
    async def chat(cls, messages, model, **kwargs) -> LLMResponse:
        import openai
        client = openai.AsyncClient(api_key=get_settings().OPENAI_API_KEY)
        
        resp = await client.chat.completions.create(
            model=model,
            messages=messages,
            temperature=kwargs.get("temperature", 0.7),
            max_tokens=kwargs.get("max_tokens"),
            tools=kwargs.get("tools"),
        )
        
        msg = resp.choices[0].message
        return LLMResponse(
            content=msg.content,
            role=msg.role,
            tool_calls=msg.tool_calls,
            usage=TokenUsage(
                prompt_tokens=resp.usage.prompt_tokens,
                completion_tokens=resp.usage.completion_tokens,
                total_tokens=resp.usage.total_tokens
            )
        )
```

#### 3.6.4 切换 Provider

**方式1：配置文件全局切换**
```env
DEFAULT_LLM_PROVIDER=openai
```

**方式2：工作流级指定**
```python
# 工作流配置中指定
workflow_config = {
    "llm_provider": "openai",
    "default_model": "gpt-4"
}
```

**方式3：节点级指定**
```json
{
  "id": "llm_1",
  "type": "llm",
  "config": {
    "provider": "anthropic",
    "model": "claude-3-opus"
  }
}
```

---

### 3.7 向量库可替换抽象

#### 3.7.1 抽象基类

位于 [contracts.py](file:///c:/Users/Administrator/Desktop/0601wangkai/wk-14-1/apps/workflow/contracts.py#L340-L400) `BaseVectorStore`:

```python
class BaseVectorStore(ABC):
    name: str = "base"
    
    @classmethod
    @abstractmethod
    async def create_collection(cls, collection_name: str, dimension: int = 1536) -> None:
        pass
    
    @classmethod
    @abstractmethod
    async def add_vectors(
        cls,
        collection_name: str,
        vectors: List[List[float]],
        metadata: List[Dict[str, Any]],
        ids: Optional[List[str]] = None
    ) -> List[str]:
        pass
    
    @classmethod
    @abstractmethod
    async def search(
        cls,
        collection_name: str,
        query_vector: List[float],
        top_k: int = 5,
        filter: Optional[Dict[str, Any]] = None,
    ) -> List[Dict[str, Any]]:
        pass
```

#### 3.7.2 Stub 实现（内存向量库）

位于 [stub_vectorstore.py](file:///c:/Users/Administrator/Desktop/0601wangkai/wk-14-1/apps/knowledge/stub_vectorstore.py):

```python
@register_vector_store
class StubVectorStore(BaseVectorStore):
    name: str = "stub"
    
    def __init__(self):
        self._collections: Dict[str, Dict[str, Any]] = {}
    
    @classmethod
    async def create_collection(cls, collection_name: str, dimension: int = 128):
        if collection_name not in cls._collections:
            cls._collections[collection_name] = {
                "vectors": {},
                "metadata": {},
                "dimension": dimension
            }
    
    @classmethod
    async def search(
        cls, collection_name: str, query_vector: List[float],
        top_k: int = 5, filter: Optional[Dict] = None
    ) -> List[Dict]:
        coll = cls._collections.get(collection_name, {
            "vectors": {}, "metadata": {}
        })
        
        results = []
        for vec_id, vec in coll["vectors"].items():
            score = cls._cosine_similarity(query_vector, vec)
            meta = coll["metadata"].get(vec_id, {})
            
            if filter and not cls._match_filter(meta, filter):
                continue
                
            results.append({
                "id": vec_id,
                "score": score,
                "metadata": meta,
                "content": meta.get("content", "")
            })
        
        results.sort(key=lambda x: x["score"], reverse=True)
        return results[:top_k]
    
    @staticmethod
    def _cosine_similarity(v1: List[float], v2: List[float]) -> float:
        dot = sum(a*b for a, b in zip(v1, v2))
        norm1 = sum(a*a for a in v1) ** 0.5
        norm2 = sum(b*b for b in v2) ** 0.5
        return dot / (norm1 * norm2) if norm1 and norm2 else 0
```

#### 3.7.3 其他实现示例

**Milvus / Pinecone / Weaviate / Qdrant / ChromaDB 等：**

只需继承 `BaseVectorStore` 并实现对应方法，使用 `@register_vector_store` 注册即可。

**切换向量库：**
```env
VECTOR_STORE_TYPE=milvus
```

---

## 4. 关键数据流

### 4.1 工作流执行完整流程

```
用户调用 POST /api/v1/workflows/{id}/execute
        ↓
1. 验证工作流和版本存在
2. 创建 ExecutionLog（status=running）
3. 初始化 ExecutionContext（变量、事件队列）
4. 初始化 ExecutionState（所有节点 PENDING）
5. DAGAnalyzer 拓扑排序 + 依赖分析
6. WorkflowExecutor 循环调度：
   ├─ 获取就绪节点
   ├─ 并发执行（asyncio.gather）
   │   ├─ 节点 execute() 方法
   │   ├─ 收集输入（从 VariableStore）
   │   ├─ 执行业务逻辑
   │   ├─ 输出写入 VariableStore[NODE][node_id]
   │   └─ 更新 NodeExecutionState
   ├─ 流式事件推送（如果有 stream_callback）
   └─ 检查完成状态
7. 更新 ExecutionLog（status=success/failed）
8. 记录 TokenUsage
9. 返回执行结果
```

### 4.2 对话应用消息发送流程

```
用户调用 POST /api/v1/apps/{app_id}/conversations/{conv_id}/messages
        ↓
1. 验证 App 和 Conversation 存在
2. 保存用户消息到数据库
3. 构建 ConversationMemory（最近 N 轮历史）
4. 准备变量（user_input, conversation_id, ...）
5. 调用 WorkflowExecutionService.execute()
6. 获取 LLM 响应，保存助手消息
7. 更新统计数据（message_count++, tokens_used++）
8. 返回响应
```

### 4.3 知识库文档上传流程

```
用户调用 POST /api/v1/knowledge/bases/{base_id}/documents
        ↓
1. DocumentParser.extract_text() 解析文件内容
   ├─ TXT/MD → 直接读取
   ├─ PDF → PyPDF2/pdfplumber
   ├─ DOCX → python-docx
   └─ CSV/HTML → 专门解析
2. DocumentParser.clean_text() 清洗文本
3. TextChunker.split_smart() 智能分块
4. LLMService.embedding() 生成向量
5. 保存 DocumentChunk 到数据库
6. VectorStore.add_vectors() 存入向量库
7. 更新 KnowledgeBase 统计
8. 返回处理结果
```

---

## 5. 数据库表结构概览

| 表名 | 说明 | 核心字段 |
|------|------|----------|
| **workflows** | 工作流定义 | id, name, description, tenant_id |
| **workflow_versions** | 工作流版本 | id, workflow_id, version, graph(json) |
| **workflow_nodes** | 节点定义 | id, version_id, type, config(json) |
| **workflow_edges** | 边定义 | id, source, target, version_id |
| **workflow_executions** | 执行记录 | id, workflow_id, status, duration_ms |
| **node_executions** | 节点执行记录 | execution_id, node_id, inputs, outputs, tokens |
| **knowledge_bases** | 知识库 | id, name, embedding_provider, vector_store |
| **knowledge_documents** | 文档 | base_id, filename, content, content_length |
| **document_chunks** | 文档分块 | document_id, content, vector_id |
| **tools** | 工具定义 | name, parameters_schema(json), request_config(json) |
| **tool_execution_logs** | 工具执行日志 | tool_id, parameters, response, duration_ms |
| **published_apps** | 发布的应用 | workflow_id, version_id, api_key |
| **conversations** | 会话 | app_id, user_id, message_count |
| **messages** | 消息 | conversation_id, role, content, tokens_used |
| **execution_logs** | 执行日志 | execution_id, total_tokens, node_executions |
| **token_usage** | Token 用量 | model, prompt_tokens, completion_tokens, cost_usd |
| **quotas** | 配额 | entity_type, limit, used, period |
| **audit_logs** | 审计日志 | user_id, action, resource_type, ip_address |

---

## 6. API 接口概览

### 6.1 工作流管理 `/api/v1/workflows`
| Method | Path | 说明 |
|--------|------|------|
| GET    | `/node-types` | 获取所有节点类型 |
| POST   | `/` | 创建工作流 |
| GET    | `/` | 工作流列表 |
| GET    | `/{id}` | 工作流详情 |
| PUT    | `/{id}` | 更新工作流 |
| DELETE | `/{id}` | 删除工作流 |
| POST   | `/{id}/versions` | 创建版本 |
| GET    | `/{id}/versions` | 版本列表 |
| POST   | `/{id}/validate` | 验证 DAG |
| POST   | `/{id}/execute` | 执行工作流 |
| GET    | `/{id}/executions` | 执行记录 |
| GET    | `/executions/{id}` | 执行详情 |

### 6.2 知识库管理 `/api/v1/knowledge`
| Method | Path | 说明 |
|--------|------|------|
| POST   | `/bases` | 创建知识库 |
| GET    | `/bases` | 知识库列表 |
| POST   | `/bases/{id}/documents` | 上传文档 |
| GET    | `/bases/{id}/documents` | 文档列表 |
| POST   | `/bases/{id}/search` | 检索 |

### 6.3 工具管理 `/api/v1/tools`
| Method | Path | 说明 |
|--------|------|------|
| GET    | `/registered` | 内置工具列表 |
| POST   | `/` | 创建自定义工具 |
| POST   | `/{id}/execute` | 执行工具 |

### 6.4 应用发布 `/api/v1/apps`
| Method | Path | 说明 |
|--------|------|------|
| POST   | `/` | 发布应用 |
| GET    | `/` | 应用列表 |
| POST   | `/{id}/conversations` | 创建会话 |
| GET    | `/{id}/conversations` | 会话列表 |
| POST   | `/{id}/conversations/{cid}/messages` | 发送消息 |
| GET    | `/{id}/conversations/{cid}/messages` | 消息历史 |

### 6.5 WebSocket 接口
| Path | 说明 |
|------|------|
| `/ws/workflow/{id}/execute` | 流式执行工作流 |
| `/ws/debug/{execution_id}` | 调试控制（断点/单步） |
| `/ws/chat/{app_id}` | 流式对话 |

### 6.6 可观测 `/api/v1/observability`
| Method | Path | 说明 |
|--------|------|------|
| GET    | `/executions` | 执行日志 |
| GET    | `/token-usage/summary` | Token 用量统计 |
| POST   | `/quotas` | 设置配额 |
| GET    | `/quotas/status` | 配额状态 |
| GET    | `/metrics/dashboard` | 仪表盘数据 |

---

## 7. 启动与使用

### 7.1 安装依赖

```bash
pip install -r requirements.txt
```

### 7.2 配置环境变量

```bash
cp .env.example .env
# 编辑 .env 配置
```

### 7.3 启动服务

```bash
python main.py
```

服务启动在 `http://localhost:8000`

- API 文档: http://localhost:8000/docs
- Redoc: http://localhost:8000/redoc
- 健康检查: http://localhost:8000/health
- 服务信息: http://localhost:8000/info

### 7.4 快速验证

```bash
# 1. 健康检查
curl http://localhost:8000/health

# 2. 获取节点类型列表
curl http://localhost:8000/api/v1/workflows/node-types

# 3. 获取服务信息
curl http://localhost:8000/info
```

---

## 8. 扩展开发指南

### 8.1 添加新的 LLM Provider

1. 创建 `apps/llm/anthropic_provider.py`
2. 继承 `BaseLLMProvider`，实现 `chat()`, `embedding()` 等
3. 使用 `@register_llm_provider` 装饰
4. 在 `apps/llm/__init__.py` 中导入

### 8.2 添加新的向量库

1. 创建 `apps/knowledge/milvus_store.py`
2. 继承 `BaseVectorStore`，实现所有抽象方法
3. 使用 `@register_vector_store` 装饰
4. 在 `apps/knowledge/__init__.py` 中导入
5. 配置 `VECTOR_STORE_TYPE=milvus`

### 8.3 添加新的节点类型

参考 3.4 节，在 `apps/nodes/` 下创建节点文件。

### 8.4 添加新的工具

参考 3.5 节，在 `apps/tools/service.py` 中添加工具类。

---

## 9. 核心设计原则

1. **面向抽象编程**：所有外部依赖（LLM、向量库）都通过抽象基类访问，便于替换
2. **Registry 模式**：使用注册表 + 装饰器实现插件化扩展，无需修改核心代码
3. **依赖注入**：FastAPI Depends 管理数据库会话、租户上下文
4. **状态机设计**：节点和工作流执行都有明确的状态流转
5. **异步优先**：IO 密集型操作全部 async，支持高并发
6. **租户隔离**：所有数据库模型继承 `TenantModel`，数据天然隔离
7. **可观测性**：每个操作都有日志、Trace、审计记录
8. **契约优先**：所有接口都有 Pydantic Schema 验证，类型安全

---

## 10. 后续优化方向

- [ ] 分布式执行（Celery/RQ），支持大规模并发
- [ ] 工作流暂停/恢复持久化
- [ ] 代码节点安全沙箱（Docker 隔离）
- [ ] 向量库批量操作优化
- [ ] LLM 缓存层，减少重复调用
- [ ] 工作流模板市场
- [ ] 多租户权限管理（RBAC）
- [ ] S3/OSS 文档存储
- [ ] 实时指标监控（Prometheus/Grafana）
- [ ] 告警规则配置

