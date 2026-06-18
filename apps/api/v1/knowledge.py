from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, UploadFile, File, status
from sqlalchemy.orm import Session

from apps.api.deps import get_db_session, get_current_tenant_id, get_current_user_id
from apps.knowledge.service import KnowledgeService
from apps.knowledge.models import KnowledgeBase, KnowledgeDocument
from apps.core.schemas import SuccessResponse, PaginatedResponse
from apps.core.logging_config import get_logger
import asyncio

logger = get_logger("api.knowledge")
router = APIRouter(prefix="/knowledge", tags=["知识库管理"])


@router.post("/bases", response_model=SuccessResponse[Dict[str, Any]], status_code=status.HTTP_201_CREATED)
def create_knowledge_base(
    name: str,
    description: Optional[str] = None,
    embedding_provider: Optional[str] = None,
    vector_store: Optional[str] = None,
    app_id: Optional[str] = None,
    db: Session = Depends(get_db_session),
    tenant_id: str = Depends(get_current_tenant_id),
):
    base = KnowledgeService.create_base(
        db, name, tenant_id, description, embedding_provider, vector_store, app_id
    )
    return SuccessResponse(data={
        "id": base.id,
        "name": base.name,
        "description": base.description,
        "embedding_provider": base.embedding_provider,
        "vector_store": base.vector_store,
        "chunk_size": base.chunk_size,
        "chunk_overlap": base.chunk_overlap,
        "document_count": base.document_count,
        "chunk_count": base.chunk_count,
        "created_at": base.created_at,
    })


@router.get("/bases", response_model=SuccessResponse[PaginatedResponse[Dict[str, Any]]])
def list_knowledge_bases(
    app_id: Optional[str] = None,
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db_session),
    tenant_id: str = Depends(get_current_tenant_id),
):
    items, total = KnowledgeService.list_bases(db, tenant_id, app_id, skip, limit)
    return SuccessResponse(data=PaginatedResponse(
        items=[{
            "id": base.id,
            "name": base.name,
            "description": base.description,
            "document_count": base.document_count,
            "chunk_count": base.chunk_count,
            "created_at": base.created_at,
            "updated_at": base.updated_at,
        } for base in items],
        total=total,
        skip=skip,
        limit=limit,
    ))


@router.get("/bases/{base_id}", response_model=SuccessResponse[Dict[str, Any]])
def get_knowledge_base(
    base_id: str,
    db: Session = Depends(get_db_session),
    tenant_id: str = Depends(get_current_tenant_id),
):
    base = KnowledgeService.get_base(db, base_id, tenant_id)
    if not base:
        raise HTTPException(status_code=404, detail="Knowledge base not found")
    return SuccessResponse(data={
        "id": base.id,
        "name": base.name,
        "description": base.description,
        "embedding_provider": base.embedding_provider,
        "vector_store": base.vector_store,
        "chunk_size": base.chunk_size,
        "chunk_overlap": base.chunk_overlap,
        "document_count": base.document_count,
        "chunk_count": base.chunk_count,
        "created_at": base.created_at,
        "updated_at": base.updated_at,
    })


@router.delete("/bases/{base_id}", response_model=SuccessResponse[bool])
def delete_knowledge_base(
    base_id: str,
    db: Session = Depends(get_db_session),
    tenant_id: str = Depends(get_current_tenant_id),
):
    base = KnowledgeService.get_base(db, base_id, tenant_id)
    if not base:
        raise HTTPException(status_code=404, detail="Knowledge base not found")
    base.is_deleted = 1
    db.commit()
    return SuccessResponse(data=True)


@router.post("/bases/{base_id}/documents", response_model=SuccessResponse[Dict[str, Any]], status_code=status.HTTP_201_CREATED)
async def upload_document(
    base_id: str,
    file: UploadFile = File(...),
    metadata: Optional[str] = None,
    db: Session = Depends(get_db_session),
    tenant_id: str = Depends(get_current_tenant_id),
):
    import json
    meta = json.loads(metadata) if metadata else None

    content = await file.read()
    doc = await KnowledgeService.add_document(
        db, base_id, tenant_id, file.filename or "unnamed.txt", content, meta
    )
    return SuccessResponse(data={
        "id": doc.id,
        "filename": doc.filename,
        "content_length": doc.content_length,
        "chunk_count": doc.chunk_count,
        "status": doc.processing_status,
        "created_at": doc.created_at,
    })


@router.get("/bases/{base_id}/documents", response_model=SuccessResponse[PaginatedResponse[Dict[str, Any]]])
def list_documents(
    base_id: str,
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db_session),
    tenant_id: str = Depends(get_current_tenant_id),
):
    items, total = KnowledgeService.list_documents(db, base_id, tenant_id, skip, limit)
    return SuccessResponse(data=PaginatedResponse(
        items=[{
            "id": doc.id,
            "filename": doc.filename,
            "content_length": doc.content_length,
            "chunk_count": doc.chunk_count,
            "processing_status": doc.processing_status,
            "created_at": doc.created_at,
        } for doc in items],
        total=total,
        skip=skip,
        limit=limit,
    ))


@router.delete("/bases/{base_id}/documents/{doc_id}", response_model=SuccessResponse[bool])
async def delete_document(
    base_id: str,
    doc_id: str,
    db: Session = Depends(get_db_session),
    tenant_id: str = Depends(get_current_tenant_id),
):
    success = await KnowledgeService.delete_document(db, doc_id, tenant_id)
    if not success:
        raise HTTPException(status_code=404, detail="Document not found")
    return SuccessResponse(data=True)


@router.post("/bases/{base_id}/search", response_model=SuccessResponse[List[Dict[str, Any]]])
async def search_knowledge(
    base_id: str,
    query: str,
    top_k: int = Query(5, ge=1, le=20),
    score_threshold: float = Query(0.0, ge=0.0, le=1.0),
    db: Session = Depends(get_db_session),
    tenant_id: str = Depends(get_current_tenant_id),
):
    results = await KnowledgeService.search(
        db, base_id, tenant_id, query, top_k, score_threshold
    )
    return SuccessResponse(data=results)
