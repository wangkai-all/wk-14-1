from typing import Any, Dict, List, Optional
from sqlalchemy.orm import Session
from sqlalchemy import and_

from apps.core.utils import generate_id
from apps.knowledge.models import KnowledgeBase, KnowledgeDocument, DocumentChunk
from apps.knowledge.chunker import TextChunker
from apps.knowledge.document import DocumentParser
from apps.llm.service import LLMService
from apps.workflow.contracts import VectorStoreRegistry
from apps.core.config import get_settings
from apps.core.logging_config import get_logger

settings = get_settings()
logger = get_logger("knowledge.service")


class KnowledgeService:
    @staticmethod
    def create_base(
        db: Session,
        name: str,
        tenant_id: str,
        description: Optional[str] = None,
        embedding_provider: Optional[str] = None,
        vector_store: Optional[str] = None,
        app_id: Optional[str] = None,
    ) -> KnowledgeBase:
        base_id = generate_id("kb_")

        base = KnowledgeBase(
            id=base_id,
            name=name,
            description=description,
            embedding_provider=embedding_provider or settings.DEFAULT_LLM_PROVIDER,
            vector_store=vector_store or settings.VECTOR_STORE_TYPE,
            chunk_size=1000,
            chunk_overlap=200,
            tenant_id=tenant_id,
            app_id=app_id,
            config={},
            metadata_={}
        )
        db.add(base)
        db.commit()
        db.refresh(base)

        vector_store_instance = VectorStoreRegistry.get(base.vector_store)
        import asyncio
        asyncio.create_task(vector_store_instance.create_collection(base_id))

        return base

    @staticmethod
    def get_base(db: Session, base_id: str, tenant_id: str) -> Optional[KnowledgeBase]:
        return db.query(KnowledgeBase).filter(
            and_(
                KnowledgeBase.id == base_id,
                KnowledgeBase.tenant_id == tenant_id,
                KnowledgeBase.is_deleted == 0
            )
        ).first()

    @staticmethod
    def list_bases(
        db: Session,
        tenant_id: str,
        app_id: Optional[str] = None,
        skip: int = 0,
        limit: int = 100
    ) -> tuple[List[KnowledgeBase], int]:
        query = db.query(KnowledgeBase).filter(
            and_(
                KnowledgeBase.tenant_id == tenant_id,
                KnowledgeBase.is_deleted == 0
            )
        )
        if app_id:
            query = query.filter(KnowledgeBase.app_id == app_id)

        total = query.count()
        items = query.order_by(KnowledgeBase.updated_at.desc()).offset(skip).limit(limit).all()
        return items, total

    @staticmethod
    async def add_document(
        db: Session,
        base_id: str,
        tenant_id: str,
        filename: str,
        file_content: bytes,
        metadata: Optional[Dict] = None,
    ) -> KnowledgeDocument:
        base = KnowledgeService.get_base(db, base_id, tenant_id)
        if not base:
            raise Exception(f"Knowledge base {base_id} not found")

        text = DocumentParser.extract_text(file_content, filename)
        text = DocumentParser.clean_text(text)
        file_meta = DocumentParser.get_metadata(filename, file_content)

        doc_id = generate_id("doc_")
        document = KnowledgeDocument(
            id=doc_id,
            base_id=base_id,
            filename=filename,
            content=text,
            content_length=len(text),
            file_metadata=file_meta,
            metadata_=metadata or {},
            tenant_id=tenant_id,
            config={}
        )
        db.add(document)
        db.flush()

        chunks = TextChunker.split_smart(
            text,
            max_chunk_size=base.chunk_size,
            chunk_overlap=base.chunk_overlap
        )

        chunk_texts = [c["content"] for c in chunks]
        embeddings = await LLMService.embedding(
            texts=chunk_texts,
            provider=base.embedding_provider
        )

        chunk_metas = []
        for i, chunk in enumerate(chunks):
            chunk_meta = {
                "document_id": doc_id,
                "filename": filename,
                "chunk_index": i,
                "content": chunk["content"],
                "char_length": chunk["char_length"],
                **(metadata or {})
            }
            chunk_metas.append(chunk_meta)

            chunk_obj = DocumentChunk(
                id=generate_id("chk_"),
                document_id=doc_id,
                base_id=base_id,
                chunk_index=i,
                content=chunk["content"],
                char_length=chunk["char_length"],
                metadata_=chunk_meta,
                tenant_id=tenant_id,
                config={}
            )
            db.add(chunk_obj)

        vector_store = VectorStoreRegistry.get(base.vector_store)
        await vector_store.add_vectors(
            collection_name=base_id,
            vectors=embeddings,
            metadata=chunk_metas
        )

        base.document_count = (base.document_count or 0) + 1
        base.chunk_count = (base.chunk_count or 0) + len(chunks)

        db.commit()
        db.refresh(document)
        return document

    @staticmethod
    async def search(
        db: Session,
        base_id: str,
        tenant_id: str,
        query: str,
        top_k: int = 5,
        score_threshold: float = 0.0,
        filter: Optional[Dict] = None,
    ) -> List[Dict[str, Any]]:
        base = KnowledgeService.get_base(db, base_id, tenant_id)
        if not base:
            raise Exception(f"Knowledge base {base_id} not found")

        query_vector = await LLMService.embedding(
            texts=[query],
            provider=base.embedding_provider
        )

        vector_store = VectorStoreRegistry.get(base.vector_store)
        results = await vector_store.search(
            collection_name=base_id,
            query_vector=query_vector[0],
            top_k=top_k,
            filter=filter
        )

        if score_threshold > 0:
            results = [r for r in results if r.get("score", 0) >= score_threshold]

        return results

    @staticmethod
    def get_document(db: Session, doc_id: str, tenant_id: str) -> Optional[KnowledgeDocument]:
        return db.query(KnowledgeDocument).filter(
            and_(
                KnowledgeDocument.id == doc_id,
                KnowledgeDocument.tenant_id == tenant_id,
                KnowledgeDocument.is_deleted == 0
            )
        ).first()

    @staticmethod
    def list_documents(
        db: Session,
        base_id: str,
        tenant_id: str,
        skip: int = 0,
        limit: int = 100
    ) -> tuple[List[KnowledgeDocument], int]:
        query = db.query(KnowledgeDocument).filter(
            and_(
                KnowledgeDocument.base_id == base_id,
                KnowledgeDocument.tenant_id == tenant_id,
                KnowledgeDocument.is_deleted == 0
            )
        )
        total = query.count()
        items = query.order_by(KnowledgeDocument.created_at.desc()).offset(skip).limit(limit).all()
        return items, total

    @staticmethod
    async def delete_document(
        db: Session,
        doc_id: str,
        tenant_id: str,
    ) -> bool:
        document = KnowledgeService.get_document(db, doc_id, tenant_id)
        if not document:
            return False

        base = KnowledgeService.get_base(db, document.base_id, tenant_id)

        document.is_deleted = 1

        chunks = db.query(DocumentChunk).filter(
            DocumentChunk.document_id == doc_id
        ).all()
        chunk_ids = [c.id for c in chunks]

        if base and chunk_ids:
            vector_store = VectorStoreRegistry.get(base.vector_store)
            await vector_store.delete(
                collection_name=base.id,
                ids=chunk_ids
            )

        for chunk in chunks:
            chunk.is_deleted = 1

        if base:
            base.document_count = max(0, (base.document_count or 1) - 1)
            base.chunk_count = max(0, (base.chunk_count or len(chunk_ids)) - len(chunk_ids))

        db.commit()
        return True
