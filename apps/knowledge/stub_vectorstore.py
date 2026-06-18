import random
import math
from typing import Any, Dict, List, Optional

from apps.workflow.contracts import BaseVectorStore, register_vector_store
from apps.core.logging_config import get_logger

logger = get_logger("knowledge.stub_vectorstore")


@register_vector_store
class StubVectorStore(BaseVectorStore):
    store_name: str = "stub"

    def __init__(self):
        self._collections: Dict[str, List[Dict[str, Any]]] = {}

    def _cosine_similarity(self, v1: List[float], v2: List[float]) -> float:
        dot_product = sum(a * b for a, b in zip(v1, v2))
        norm1 = math.sqrt(sum(a * a for a in v1))
        norm2 = math.sqrt(sum(b * b for b in v2))
        if norm1 == 0 or norm2 == 0:
            return 0.0
        return dot_product / (norm1 * norm2)

    async def create_collection(self, collection_name: str, **kwargs) -> bool:
        if collection_name not in self._collections:
            self._collections[collection_name] = []
            logger.info(f"[Stub VectorStore] Created collection: {collection_name}")
        return True

    async def delete_collection(self, collection_name: str, **kwargs) -> bool:
        if collection_name in self._collections:
            del self._collections[collection_name]
            logger.info(f"[Stub VectorStore] Deleted collection: {collection_name}")
        return True

    async def add_vectors(
        self,
        collection_name: str,
        vectors: List[List[float]],
        metadata: List[Dict[str, Any]],
        ids: Optional[List[str]] = None,
        **kwargs
    ) -> List[str]:
        await self.create_collection(collection_name)

        if ids is None:
            from apps.core.utils import generate_id
            ids = [generate_id("vec_") for _ in vectors]

        if len(vectors) != len(metadata) != len(ids):
            raise ValueError("Vectors, metadata, and ids must have the same length")

        items = []
        for vec, meta, vid in zip(vectors, metadata, ids):
            items.append({
                "id": vid,
                "vector": vec,
                "metadata": meta
            })

        self._collections[collection_name].extend(items)
        logger.info(f"[Stub VectorStore] Added {len(items)} vectors to {collection_name}")
        return ids

    async def search(
        self,
        collection_name: str,
        query_vector: List[float],
        top_k: int = 5,
        filter: Optional[Dict[str, Any]] = None,
        **kwargs
    ) -> List[Dict[str, Any]]:
        if collection_name not in self._collections:
            logger.warning(f"[Stub VectorStore] Collection not found: {collection_name}")
            return []

        items = self._collections[collection_name]

        if filter:
            items = [
                item for item in items
                if all(item["metadata"].get(k) == v for k, v in filter.items())
            ]

        scored = []
        for item in items:
            score = self._cosine_similarity(query_vector, item["vector"])
            scored.append({
                "id": item["id"],
                "score": score,
                "metadata": item["metadata"],
                "content": item["metadata"].get("content", "")
            })

        scored.sort(key=lambda x: x["score"], reverse=True)
        results = scored[:top_k]

        logger.debug(f"[Stub VectorStore] Search {collection_name}: {len(results)} results")
        return results

    async def delete(
        self,
        collection_name: str,
        ids: Optional[List[str]] = None,
        filter: Optional[Dict[str, Any]] = None,
        **kwargs
    ) -> bool:
        if collection_name not in self._collections:
            return False

        items = self._collections[collection_name]

        if ids:
            items = [item for item in items if item["id"] not in ids]
        elif filter:
            items = [
                item for item in items
                if not all(item["metadata"].get(k) == v for k, v in filter.items())
            ]

        self._collections[collection_name] = items
        return True

    def list_collections(self) -> List[str]:
        return list(self._collections.keys())

    def count(self, collection_name: str) -> int:
        return len(self._collections.get(collection_name, []))
