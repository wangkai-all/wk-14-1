from typing import Any, Dict, List, Optional

from apps.workflow.contracts import LLMProviderRegistry
from apps.core.config import get_settings
from apps.core.logging_config import get_logger

logger = get_logger("llm.service")

settings = get_settings()


class LLMService:
    @staticmethod
    def get_provider(provider_name: Optional[str] = None):
        provider_name = provider_name or settings.DEFAULT_LLM_PROVIDER
        return LLMProviderRegistry.get(provider_name)

    @staticmethod
    async def chat_completion(
        messages: List[Dict[str, Any]],
        provider: Optional[str] = None,
        model: Optional[str] = None,
        temperature: float = 0.7,
        max_tokens: Optional[int] = None,
        tools: Optional[List[Dict[str, Any]]] = None,
        stream: bool = False,
        **kwargs
    ) -> Dict[str, Any]:
        llm = LLMService.get_provider(provider)
        result = await llm.chat_completion(
            messages=messages,
            model=model,
            temperature=temperature,
            max_tokens=max_tokens,
            tools=tools,
            stream=stream,
            **kwargs
        )
        return result

    @staticmethod
    def extract_content(response: Dict[str, Any]) -> Optional[str]:
        try:
            choice = response["choices"][0]
            message = choice.get("message", {})
            content = message.get("content")
            if content:
                return content

            tool_calls = message.get("tool_calls")
            if tool_calls:
                import json
                return json.dumps({
                    "tool_calls": [
                        {
                            "name": tc["function"]["name"],
                            "arguments": json.loads(tc["function"]["arguments"])
                        }
                        for tc in tool_calls
                    ]
                }, ensure_ascii=False)

            return None
        except (KeyError, IndexError):
            return None

    @staticmethod
    def get_token_usage(response: Dict[str, Any]) -> Dict[str, int]:
        usage = response.get("usage", {})
        return {
            "prompt_tokens": usage.get("prompt_tokens", 0),
            "completion_tokens": usage.get("completion_tokens", 0),
            "total_tokens": usage.get("total_tokens", 0)
        }

    @staticmethod
    async def embedding(
        texts: List[str],
        provider: Optional[str] = None,
        model: Optional[str] = None,
        **kwargs
    ) -> List[List[float]]:
        llm = LLMService.get_provider(provider)
        return await llm.embedding(texts=texts, model=model, **kwargs)

    @staticmethod
    def list_providers() -> List[str]:
        return LLMProviderRegistry.list()
