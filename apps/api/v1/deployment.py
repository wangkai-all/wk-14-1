from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session
import json

from apps.api.deps import get_db_session, get_current_tenant_id, get_current_user_id, check_app_rate_limit
from apps.deployment.service import DeploymentService
from apps.core.schemas import SuccessResponse, PaginatedResponse
from apps.core.logging_config import get_logger

logger = get_logger("api.deployment")
router = APIRouter(prefix="/apps", tags=["应用发布与会话"])


@router.post("", response_model=SuccessResponse[Dict[str, Any]], status_code=status.HTTP_201_CREATED)
def publish_app(
    workflow_id: str,
    workflow_version_id: str,
    name: str,
    app_type: str = "chat",
    description: Optional[str] = None,
    entry_node_id: Optional[str] = None,
    system_prompt: Optional[str] = None,
    opening_message: Optional[str] = None,
    memory_enabled: bool = True,
    memory_window: int = 10,
    variables: Optional[str] = None,
    db: Session = Depends(get_db_session),
    tenant_id: str = Depends(get_current_tenant_id),
):
    vars_dict = json.loads(variables) if variables else None

    app = DeploymentService.publish_app(
        db, workflow_id, workflow_version_id, name, tenant_id,
        app_type, description, entry_node_id, system_prompt, opening_message,
        memory_enabled, memory_window, vars_dict
    )
    return SuccessResponse(data={
        "id": app.id,
        "name": app.name,
        "description": app.description,
        "app_type": app.app_type,
        "workflow_id": app.workflow_id,
        "workflow_version_id": app.workflow_version_id,
        "system_prompt": app.system_prompt,
        "opening_message": app.opening_message,
        "memory_enabled": bool(app.memory_enabled),
        "memory_window": app.memory_window,
        "stream_enabled": bool(app.stream_enabled),
        "version": app.version,
        "api_key": app.api_key,
        "publish_status": app.publish_status,
        "is_public": bool(app.is_public),
        "created_at": app.created_at,
    })


@router.get("", response_model=SuccessResponse[PaginatedResponse[Dict[str, Any]]])
def list_apps(
    app_type: Optional[str] = None,
    publish_status: Optional[str] = None,
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db_session),
    tenant_id: str = Depends(get_current_tenant_id),
):
    from apps.deployment.models import PublishedApp
    from sqlalchemy import and_

    query = db.query(PublishedApp).filter(
        and_(PublishedApp.tenant_id == tenant_id, PublishedApp.is_deleted == 0)
    )
    if app_type:
        query = query.filter(PublishedApp.app_type == app_type)
    if publish_status:
        query = query.filter(PublishedApp.publish_status == publish_status)

    total = query.count()
    items = query.order_by(PublishedApp.updated_at.desc()).offset(skip).limit(limit).all()

    return SuccessResponse(data=PaginatedResponse(
        items=[{
            "id": app.id,
            "name": app.name,
            "description": app.description,
            "app_type": app.app_type,
            "version": app.version,
            "publish_status": app.publish_status,
            "total_conversations": app.total_conversations,
            "total_messages": app.total_messages,
            "created_at": app.created_at,
            "updated_at": app.updated_at,
        } for app in items],
        total=total,
        skip=skip,
        limit=limit,
    ))


@router.get("/{app_id}", response_model=SuccessResponse[Dict[str, Any]])
def get_app(
    app_id: str,
    db: Session = Depends(get_db_session),
    tenant_id: str = Depends(get_current_tenant_id),
):
    app = DeploymentService.get_app(db, app_id, tenant_id)
    if not app:
        raise HTTPException(status_code=404, detail="App not found")
    return SuccessResponse(data={
        "id": app.id,
        "name": app.name,
        "description": app.description,
        "app_type": app.app_type,
        "workflow_id": app.workflow_id,
        "workflow_version_id": app.workflow_version_id,
        "entry_node_id": app.entry_node_id,
        "system_prompt": app.system_prompt,
        "opening_message": app.opening_message,
        "suggested_questions": app.suggested_questions,
        "variables": app.variables,
        "memory_enabled": bool(app.memory_enabled),
        "memory_window": app.memory_window,
        "stream_enabled": bool(app.stream_enabled),
        "version": app.version,
        "publish_status": app.publish_status,
        "is_public": bool(app.is_public),
        "api_enabled": bool(app.api_enabled),
        "api_key": app.api_key if app.api_enabled else None,
        "total_conversations": app.total_conversations,
        "total_messages": app.total_messages,
        "created_at": app.created_at,
        "updated_at": app.updated_at,
    })


@router.delete("/{app_id}", response_model=SuccessResponse[bool])
def delete_app(
    app_id: str,
    db: Session = Depends(get_db_session),
    tenant_id: str = Depends(get_current_tenant_id),
):
    app = DeploymentService.get_app(db, app_id, tenant_id)
    if not app:
        raise HTTPException(status_code=404, detail="App not found")
    app.is_deleted = 1
    app.publish_status = "unpublished"
    db.commit()
    return SuccessResponse(data=True)


@router.post("/{app_id}/conversations", response_model=SuccessResponse[Dict[str, Any]], status_code=201)
def create_conversation(
    app_id: str,
    title: Optional[str] = None,
    db: Session = Depends(get_db_session),
    tenant_id: str = Depends(get_current_tenant_id),
    user_id: Optional[str] = Depends(get_current_user_id),
):
    conv = DeploymentService.create_conversation(db, app_id, tenant_id, user_id, title)
    return SuccessResponse(data={
        "id": conv.id,
        "app_id": conv.app_id,
        "title": conv.title,
        "user_id": conv.user_id,
        "status": conv.status,
        "message_count": conv.message_count,
        "created_at": conv.created_at,
        "updated_at": conv.updated_at,
    })


@router.get("/{app_id}/conversations", response_model=SuccessResponse[PaginatedResponse[Dict[str, Any]]])
def list_conversations(
    app_id: str,
    user_id: Optional[str] = None,
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db_session),
    tenant_id: str = Depends(get_current_tenant_id),
):
    items, total = DeploymentService.list_conversations(
        db, app_id, tenant_id, user_id, skip, limit
    )
    return SuccessResponse(data=PaginatedResponse(
        items=[{
            "id": conv.id,
            "title": conv.title,
            "message_count": conv.message_count,
            "tokens_used": conv.tokens_used,
            "status": conv.status,
            "updated_at": conv.updated_at,
        } for conv in items],
        total=total,
        skip=skip,
        limit=limit,
    ))


@router.get("/{app_id}/conversations/{conv_id}", response_model=SuccessResponse[Dict[str, Any]])
def get_conversation(
    app_id: str,
    conv_id: str,
    db: Session = Depends(get_db_session),
    tenant_id: str = Depends(get_current_tenant_id),
):
    conv = DeploymentService.get_conversation(db, conv_id, tenant_id)
    if not conv or conv.app_id != app_id:
        raise HTTPException(status_code=404, detail="Conversation not found")
    return SuccessResponse(data={
        "id": conv.id,
        "app_id": conv.app_id,
        "title": conv.title,
        "user_id": conv.user_id,
        "message_count": conv.message_count,
        "tokens_used": conv.tokens_used,
        "status": conv.status,
        "metadata": conv.metadata_,
        "created_at": conv.created_at,
        "updated_at": conv.updated_at,
    })


@router.get("/{app_id}/conversations/{conv_id}/messages", response_model=SuccessResponse[List[Dict[str, Any]]])
def get_conversation_messages(
    app_id: str,
    conv_id: str,
    limit: int = Query(50, ge=1, le=200),
    before_id: Optional[str] = None,
    db: Session = Depends(get_db_session),
    tenant_id: str = Depends(get_current_tenant_id),
):
    messages = DeploymentService.get_conversation_messages(db, conv_id, limit, before_id)
    return SuccessResponse(data=[{
        "id": msg.id,
        "role": msg.role,
        "content": msg.content,
        "execution_id": msg.execution_id,
        "tokens_used": msg.tokens_used,
        "latency_ms": msg.latency_ms,
        "rating": msg.rating,
        "feedback": msg.feedback,
        "created_at": msg.created_at,
    } for msg in messages])


@router.post("/{app_id}/conversations/{conv_id}/messages", response_model=SuccessResponse[Dict[str, Any]])
async def send_message(
    app_id: str,
    conv_id: str,
    message: str,
    extra_variables: Optional[str] = None,
    db: Session = Depends(get_db_session),
    tenant_id: str = Depends(get_current_tenant_id),
    user_id: Optional[str] = Depends(get_current_user_id),
):
    vars_dict = json.loads(extra_variables) if extra_variables else None

    try:
        result = await DeploymentService.send_message(
            db, app_id, conv_id, message, tenant_id,
            user_id=user_id, extra_variables=vars_dict
        )
        return SuccessResponse(data=result)
    except Exception as e:
        logger.error(f"Send message failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.patch("/{app_id}/conversations/{conv_id}/title", response_model=SuccessResponse[Dict[str, Any]])
def update_conversation_title(
    app_id: str,
    conv_id: str,
    title: str,
    db: Session = Depends(get_db_session),
    tenant_id: str = Depends(get_current_tenant_id),
):
    conv = DeploymentService.update_conversation_title(db, conv_id, title, tenant_id)
    if not conv or conv.app_id != app_id:
        raise HTTPException(status_code=404, detail="Conversation not found")
    return SuccessResponse(data={
        "id": conv.id,
        "title": conv.title,
        "updated_at": conv.updated_at,
    })
