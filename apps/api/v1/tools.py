from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session

from apps.api.deps import get_db_session, get_current_tenant_id
from apps.tools.service import ToolService
from apps.workflow.contracts import ToolRegistry
from apps.core.schemas import SuccessResponse, PaginatedResponse
from apps.core.logging_config import get_logger

logger = get_logger("api.tools")
router = APIRouter(prefix="/tools", tags=["工具管理"])


@router.get("/registered", response_model=SuccessResponse[List[Dict[str, Any]]])
def list_registered_tools():
    tools = ToolRegistry.list()
    return SuccessResponse(data=tools)


@router.post("", response_model=SuccessResponse[Dict[str, Any]], status_code=status.HTTP_201_CREATED)
def create_tool(
    name: str,
    display_name: str,
    tool_type: str,
    parameters_schema: Dict[str, Any],
    request_config: Dict[str, Any],
    description: Optional[str] = None,
    auth_config: Optional[Dict] = None,
    category: Optional[str] = None,
    app_id: Optional[str] = None,
    db: Session = Depends(get_db_session),
    tenant_id: str = Depends(get_current_tenant_id),
):
    tool = ToolService.create_tool(
        db, name, display_name, tool_type, parameters_schema, request_config,
        tenant_id, description, auth_config, category, app_id
    )
    return SuccessResponse(data={
        "id": tool.id,
        "name": tool.name,
        "display_name": tool.display_name,
        "description": tool.description,
        "tool_type": tool.tool_type,
        "parameters_schema": tool.parameters_schema,
        "category": tool.category,
        "version": tool.version,
        "is_enabled": bool(tool.is_enabled),
        "call_count": tool.call_count,
        "created_at": tool.created_at,
    })


@router.get("", response_model=SuccessResponse[PaginatedResponse[Dict[str, Any]]])
def list_tools(
    category: Optional[str] = None,
    tool_type: Optional[str] = None,
    only_enabled: bool = True,
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db_session),
    tenant_id: str = Depends(get_current_tenant_id),
):
    items, total = ToolService.list_tools(
        db, tenant_id, category, tool_type, only_enabled, skip, limit
    )
    return SuccessResponse(data=PaginatedResponse(
        items=[{
            "id": tool.id,
            "name": tool.name,
            "display_name": tool.display_name,
            "description": tool.description,
            "tool_type": tool.tool_type,
            "category": tool.category,
            "is_enabled": bool(tool.is_enabled),
            "call_count": tool.call_count,
            "created_at": tool.created_at,
        } for tool in items],
        total=total,
        skip=skip,
        limit=limit,
    ))


@router.get("/{tool_id}", response_model=SuccessResponse[Dict[str, Any]])
def get_tool(
    tool_id: str,
    db: Session = Depends(get_db_session),
    tenant_id: str = Depends(get_current_tenant_id),
):
    tool = ToolService.get_tool(db, tool_id, tenant_id)
    if not tool:
        raise HTTPException(status_code=404, detail="Tool not found")
    return SuccessResponse(data={
        "id": tool.id,
        "name": tool.name,
        "display_name": tool.display_name,
        "description": tool.description,
        "tool_type": tool.tool_type,
        "parameters_schema": tool.parameters_schema,
        "request_config": tool.request_config,
        "auth_config": tool.auth_config,
        "category": tool.category,
        "version": tool.version,
        "is_enabled": bool(tool.is_enabled),
        "call_count": tool.call_count,
        "created_at": tool.created_at,
        "updated_at": tool.updated_at,
    })


@router.post("/{tool_id}/execute", response_model=SuccessResponse[Any])
async def execute_tool(
    tool_id: str,
    parameters: Dict[str, Any],
    db: Session = Depends(get_db_session),
    tenant_id: str = Depends(get_current_tenant_id),
):
    try:
        result = await ToolService.execute_tool(
            db, tool_id, tenant_id, parameters
        )
        return SuccessResponse(data=result)
    except Exception as e:
        logger.error(f"Tool execution failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.delete("/{tool_id}", response_model=SuccessResponse[bool])
def delete_tool(
    tool_id: str,
    db: Session = Depends(get_db_session),
    tenant_id: str = Depends(get_current_tenant_id),
):
    tool = ToolService.get_tool(db, tool_id, tenant_id)
    if not tool:
        raise HTTPException(status_code=404, detail="Tool not found")
    tool.is_deleted = 1
    db.commit()
    return SuccessResponse(data=True)


@router.get("/available", response_model=SuccessResponse[List[Dict[str, Any]]])
def get_available_tools(
    db: Session = Depends(get_db_session),
    tenant_id: str = Depends(get_current_tenant_id),
):
    tools = ToolService.get_available_tools(db, tenant_id)
    return SuccessResponse(data=tools)
