import asyncio
import random
import time
from typing import Any, Dict, List, Optional, AsyncGenerator

from apps.workflow.contracts import BaseLLMProvider, register_llm_provider
from apps.core.logging_config import get_logger

logger = get_logger("llm.stub")


@register_llm_provider
class StubLLMProvider(BaseLLMProvider):
    provider_name: str = "stub"

    DEFAULT_MODEL = "stub-gpt-4"

    def _count_tokens(self, text: str) -> int:
        return len(text.split())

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
        await asyncio.sleep(0.3)

        last_user_message = ""
        system_message = ""
        for msg in messages:
            if msg.get("role") == "user":
                last_user_message = msg.get("content", "")
            elif msg.get("role") == "system":
                system_message = msg.get("content", "")

        if tools:
            response = {
                "id": f"stub-{int(time.time())}",
                "object": "chat.completion",
                "created": int(time.time()),
                "model": model or self.DEFAULT_MODEL,
                "choices": [{
                    "index": 0,
                    "message": {
                        "role": "assistant",
                        "content": None,
                        "tool_calls": [{
                            "id": f"call_{int(time.time())}",
                            "type": "function",
                            "function": {
                                "name": tools[0]["function"]["name"] if tools else "none",
                                "arguments": '{"query": "stub query"}'
                            }
                        }]
                    },
                    "finish_reason": "tool_calls"
                }],
                "usage": {
                    "prompt_tokens": self._count_tokens(str(messages)),
                    "completion_tokens": 20,
                    "total_tokens": self._count_tokens(str(messages)) + 20
                }
            }
        else:
            stub_responses = [
                f"这是对问题「{last_user_message[:50]}...」的模拟回答。",
                f"基于系统提示「{system_message[:30]}...」，我生成了以下响应。",
                f"收到您的消息：{last_user_message[:100]}。这是Stub模型的模拟回复。",
                "作为Stub LLM，我正在模拟真实的AI响应。实际使用时请配置真实的LLM Provider。"
            ]
            content = random.choice(stub_responses)

            if max_tokens:
                content = " ".join(content.split()[:max_tokens])

            prompt_tokens = self._count_tokens(str(messages))
            completion_tokens = self._count_tokens(content)

            response = {
                "id": f"stub-{int(time.time())}",
                "object": "chat.completion",
                "created": int(time.time()),
                "model": model or self.DEFAULT_MODEL,
                "choices": [{
                    "index": 0,
                    "message": {
                        "role": "assistant",
                        "content": content
                    },
                    "finish_reason": "stop"
                }],
                "usage": {
                    "prompt_tokens": prompt_tokens,
                    "completion_tokens": completion_tokens,
                    "total_tokens": prompt_tokens + completion_tokens
                }
            }

        logger.debug(f"[Stub LLM] chat_completion: {response['usage']}")
        return response

    async def chat_completion_stream(
        self,
        messages: List[Dict[str, Any]],
        model: Optional[str] = None,
        temperature: float = 0.7,
        max_tokens: Optional[int] = None,
        **kwargs
    ) -> AsyncGenerator[Dict[str, Any], None]:
        last_user_message = ""
        for msg in messages:
            if msg.get("role") == "user":
                last_user_message = msg.get("content", "")

        content = f"这是对「{last_user_message[:30]}」的流式响应..."
        words = content.split()

        for i, word in enumerate(words):
            await asyncio.sleep(0.05)
            yield {
                "id": f"stub-stream-{int(time.time())}",
                "object": "chat.completion.chunk",
                "created": int(time.time()),
                "model": model or self.DEFAULT_MODEL,
                "choices": [{
                    "index": i,
                    "delta": {
                        "content": word + (" " if i < len(words) - 1 else "")
                    },
                    "finish_reason": None
                }]
            }

        yield {
            "id": f"stub-stream-{int(time.time())}",
            "object": "chat.completion.chunk",
            "created": int(time.time()),
            "model": model or self.DEFAULT_MODEL,
            "choices": [{
                "index": len(words),
                "delta": {},
                "finish_reason": "stop"
            }]
        }

    async def embedding(
        self,
        texts: List[str],
        model: Optional[str] = None,
        **kwargs
    ) -> List[List[float]]:
        await asyncio.sleep(0.1)

        embeddings = []
        for text in texts:
            seed = hash(text) % 10000
            random.seed(seed)
            vector = [random.uniform(-1, 1) for _ in range(1536)]
            norm = sum(v * v for v in vector) ** 0.5
            normalized = [v / norm for v in vector]
            embeddings.append(normalized)

        logger.debug(f"[Stub LLM] embedding: {len(texts)} texts, dim=1536")
        return embeddings


@register_llm_provider
class OpenAIProvider(BaseLLMProvider):
    provider_name: str = "openai"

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
        import os
        api_key = os.environ.get("OPENAI_API_KEY")
        if not api_key:
            raise Exception("OPENAI_API_KEY not configured")

        import httpx
        model = model or "gpt-4"

        payload = {
            "model": model,
            "messages": messages,
            "temperature": temperature,
        }
        if max_tokens:
            payload["max_tokens"] = max_tokens
        if tools:
            payload["tools"] = tools

        async with httpx.AsyncClient() as client:
            response = await client.post(
                "https://api.openai.com/v1/chat/completions",
                headers={
                    "Authorization": f"Bearer {api_key}",
                    "Content-Type": "application/json"
                },
                json=payload,
                timeout=60
            )
            response.raise_for_status()
            return response.json()

    async def embedding(
        self,
        texts: List[str],
        model: Optional[str] = None,
        **kwargs
    ) -> List[List[float]]:
        import os
        api_key = os.environ.get("OPENAI_API_KEY")
        if not api_key:
            raise Exception("OPENAI_API_KEY not configured")

        import httpx
        model = model or "text-embedding-ada-002"

        async with httpx.AsyncClient() as client:
            response = await client.post(
                "https://api.openai.com/v1/embeddings",
                headers={
                    "Authorization": f"Bearer {api_key}",
                    "Content-Type": "application/json"
                },
                json={"model": model, "input": texts},
                timeout=60
            )
            response.raise_for_status()
            data = response.json()
            return [item["embedding"] for item in data["data"]]


import asyncio
