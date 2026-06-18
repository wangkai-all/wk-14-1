from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from apps.api.deps import get_db_session, get_current_tenant_id
from apps.prompt.service import PromptService
from apps.core.schemas import SuccessResponse, PaginatedResponse
from apps.core.logging_config import get_logger

logger = get_logger("api.prompts")
router = APIRouter(prefix="/prompts", tags=["提示词管理"])


@router.post("", response_model=SuccessResponse[Dict[str, Any]], status_code=status.HTTP_201_CREATED)
def create_template(
    name: str,
    content: str,
    description: Optional[str] = None,
    template_type: str = "text",
    system_prompt: Optional[str] = None,
    few_shot_examples: Optional[List[Dict]] = None,
    category: Optional[str] = None,
    app_id: Optional[str] = None,
    db: Session = Depends(get_db_session),
    tenant_id: str = Depends(get_current_tenant_id),
):
    template = PromptService.create_template(
        db, name, content, tenant_id, description, template_type,
        system_prompt, few_shot_examples, category, app_id
    )
    return SuccessResponse(data={
        "id": template.id,
        "name": template.name,
        "description": template.description,
        "template_type": template.template_type,
        "variables": template.variables,
        "category": template.category,
        "version": template.version,
        "created_at": template.created_at,
    })


@router.get("", response_model=SuccessResponse[PaginatedResponse[Dict[str, Any]]])
def list_templates(
    category: Optional[str] = None,
    template_type: Optional[str] = None,
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db_session),
    tenant_id: str = Depends(get_current_tenant_id),
):
    items, total = PromptService.list_templates(
        db, tenant_id, category, template_type, skip, limit
    )
    return SuccessResponse(data=PaginatedResponse(
        items=[{
            "id": t.id,
            "name": t.name,
            "description": t.description,
            "template_type": t.template_type,
            "category": t.category,
            "variable_count": len(t.variables),
            "version": t.version,
            "is_public": bool(t.is_public),
            "created_at": t.created_at,
            "updated_at": t.updated_at,
        } for t in items],
        total=total,
        skip=skip,
        limit=limit,
    ))


@router.get("/{template_id}", response_model=SuccessResponse[Dict[str, Any]])
def get_template(
    template_id: str,
    db: Session = Depends(get_db_session),
    tenant_id: str = Depends(get_current_tenant_id),
):
    template = PromptService.get_template(db, template_id, tenant_id)
    if not template:
        raise HTTPException(status_code=404, detail="Template not found")
    return SuccessResponse(data={
        "id": template.id,
        "name": template.name,
        "description": template.description,
        "template_type": template.template_type,
        "content": template.content,
        "system_prompt": template.system_prompt,
        "variables": template.variables,
        "few_shot_examples": template.few_shot_examples,
        "category": template.category,
        "version": template.version,
        "created_at": template.created_at,
        "updated_at": template.updated_at,
    })


@router.post("/{template_id}/render", response_model=SuccessResponse[Dict[str, Any]])
def render_template(
    template_id: str,
    variables: Dict[str, Any],
    db: Session = Depends(get_db_session),
    tenant_id: str = Depends(get_current_tenant_id),
):
    result = PromptService.render_template(db, template_id, tenant_id, variables)
    return SuccessResponse(data=result)


@router.post("/validate", response_model=SuccessResponse[Dict[str, Any]])
def validate_template(content: str):
    result = PromptService.validate_template(content)
    return SuccessResponse(data=result)


@router.post("/build-messages", response_model=SuccessResponse[List[Dict[str, str]]])
def build_messages(
    system_prompt: Optional[str] = None,
    user_prompt: Optional[str] = None,
    few_shots: Optional[List[Dict]] = None,
    variables: Optional[Dict[str, Any]] = None,
):
    messages = PromptService.build_messages(system_prompt, few_shots, user_prompt, variables)
    return SuccessResponse(data=messages)


@router.delete("/{template_id}", response_model=SuccessResponse[bool])
def delete_template(
    template_id: str,
    db: Session = Depends(get_db_session),
    tenant_id: str = Depends(get_current_tenant_id),
):
    template = PromptService.get_template(db, template_id, tenant_id)
    if not template:
        raise HTTPException(status_code=404, detail="Template not found")
    template.is_deleted = 1
    db.commit()
    return SuccessResponse(data=True)


@router.post("/few-shot-examples", response_model=SuccessResponse[Dict[str, Any]], status_code=201)
def create_few_shot_example(
    title: str,
    user_message: str,
    assistant_message: str,
    template_id: Optional[str] = None,
    metadata: Optional[Dict] = None,
    db: Session = Depends(get_db_session),
    tenant_id: str = Depends(get_current_tenant_id),
):
    example = PromptService.create_few_shot_example(
        db, title, user_message, assistant_message, tenant_id, template_id, metadata
    )
    return SuccessResponse(data={
        "id": example.id,
        "template_id": example.template_id,
        "title": example.title,
        "user_message": example.user_message,
        "assistant_message": example.assistant_message,
        "created_at": example.created_at,
    })
