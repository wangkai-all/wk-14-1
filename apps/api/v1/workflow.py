from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.orm import Session
import asyncio

from apps.api.deps import get_db_session, get_current_tenant_id, get_current_user_id
from apps.workflow.crud import WorkflowCRUD
from apps.workflow.schemas import (
    WorkflowCreate, WorkflowUpdate, WorkflowResponse, WorkflowListResponse,
    WorkflowVersionCreate, WorkflowVersionResponse,
    WorkflowExecuteRequest, WorkflowExecuteResponse,
    WorkflowGraph, NodeTypeInfo
)
from apps.workflow.contracts import NodeRegistry
from apps.engine.executor import WorkflowExecutionService
from apps.core.schemas import SuccessResponse, PaginatedResponse
from apps.core.logging_config import get_logger

logger = get_logger("api.workflow")
router = APIRouter(prefix="/workflows", tags=["工作流管理"])


@router.get("/node-types", response_model=SuccessResponse[List[NodeTypeInfo]])
def list_node_types():
    types = NodeRegistry.list_info()
    return SuccessResponse(data=types)


@router.post("", response_model=SuccessResponse[WorkflowResponse], status_code=status.HTTP_201_CREATED)
def create_workflow(
    data: WorkflowCreate,
    db: Session = Depends(get_db_session),
    tenant_id: str = Depends(get_current_tenant_id),
    user_id: Optional[str] = Depends(get_current_user_id),
):
    crud = WorkflowCRUD(db)
    wf = crud.create_workflow(data, tenant_id, user_id)
    return SuccessResponse(data=WorkflowResponse.model_validate(wf))


@router.get("", response_model=SuccessResponse[PaginatedResponse[WorkflowResponse]])
def list_workflows(
    app_id: Optional[str] = None,
    keyword: Optional[str] = None,
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db_session),
    tenant_id: str = Depends(get_current_tenant_id),
):
    crud = WorkflowCRUD(db)
    items, total = crud.list_workflows(tenant_id, app_id, keyword, skip, limit)
    return SuccessResponse(data=PaginatedResponse(
        items=[WorkflowResponse.model_validate(item) for item in items],
        total=total,
        skip=skip,
        limit=limit,
    ))


@router.get("/{workflow_id}", response_model=SuccessResponse[WorkflowResponse])
def get_workflow(
    workflow_id: str,
    db: Session = Depends(get_db_session),
    tenant_id: str = Depends(get_current_tenant_id),
):
    crud = WorkflowCRUD(db)
    wf = crud.get_workflow(workflow_id, tenant_id)
    if not wf:
        raise HTTPException(status_code=404, detail="Workflow not found")
    return SuccessResponse(data=WorkflowResponse.model_validate(wf))


@router.put("/{workflow_id}", response_model=SuccessResponse[WorkflowResponse])
def update_workflow(
    workflow_id: str,
    data: WorkflowUpdate,
    db: Session = Depends(get_db_session),
    tenant_id: str = Depends(get_current_tenant_id),
):
    crud = WorkflowCRUD(db)
    wf = crud.update_workflow(workflow_id, data, tenant_id)
    if not wf:
        raise HTTPException(status_code=404, detail="Workflow not found")
    return SuccessResponse(data=WorkflowResponse.model_validate(wf))


@router.delete("/{workflow_id}", response_model=SuccessResponse[bool])
def delete_workflow(
    workflow_id: str,
    db: Session = Depends(get_db_session),
    tenant_id: str = Depends(get_current_tenant_id),
):
    crud = WorkflowCRUD(db)
    success = crud.delete_workflow(workflow_id, tenant_id)
    if not success:
        raise HTTPException(status_code=404, detail="Workflow not found")
    return SuccessResponse(data=True)


@router.post("/{workflow_id}/versions", response_model=SuccessResponse[WorkflowVersionResponse], status_code=201)
def create_version(
    workflow_id: str,
    data: WorkflowVersionCreate,
    db: Session = Depends(get_db_session),
    tenant_id: str = Depends(get_current_tenant_id),
):
    crud = WorkflowCRUD(db)
    version = crud.create_version(workflow_id, data, tenant_id)
    return SuccessResponse(data=WorkflowVersionResponse.model_validate(version))


@router.get("/{workflow_id}/versions", response_model=SuccessResponse[List[WorkflowVersionResponse]])
def list_versions(
    workflow_id: str,
    db: Session = Depends(get_db_session),
    tenant_id: str = Depends(get_current_tenant_id),
):
    crud = WorkflowCRUD(db)
    versions = crud.list_versions(workflow_id, tenant_id)
    return SuccessResponse(data=[WorkflowVersionResponse.model_validate(v) for v in versions])


@router.get("/{workflow_id}/versions/{version_id}", response_model=SuccessResponse[WorkflowVersionResponse])
def get_version(
    workflow_id: str,
    version_id: str,
    db: Session = Depends(get_db_session),
    tenant_id: str = Depends(get_current_tenant_id),
):
    crud = WorkflowCRUD(db)
    version = crud.get_version(version_id, tenant_id)
    if not version or version.workflow_id != workflow_id:
        raise HTTPException(status_code=404, detail="Version not found")
    return SuccessResponse(data=WorkflowVersionResponse.model_validate(version))


@router.post("/{workflow_id}/validate", response_model=SuccessResponse[Dict[str, Any]])
def validate_workflow(
    workflow_id: str,
    graph: WorkflowGraph,
    db: Session = Depends(get_db_session),
    tenant_id: str = Depends(get_current_tenant_id),
):
    crud = WorkflowCRUD(db)
    wf = crud.get_workflow(workflow_id, tenant_id)
    if not wf:
        raise HTTPException(status_code=404, detail="Workflow not found")

    errors, warnings = crud.validate_workflow_graph(graph)
    return SuccessResponse(data={
        "valid": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
    })


@router.post("/{workflow_id}/execute", response_model=SuccessResponse[WorkflowExecuteResponse])
async def execute_workflow(
    workflow_id: str,
    data: WorkflowExecuteRequest,
    db: Session = Depends(get_db_session),
    tenant_id: str = Depends(get_current_tenant_id),
    user_id: Optional[str] = Depends(get_current_user_id),
):
    crud = WorkflowCRUD(db)
    wf = crud.get_workflow(workflow_id, tenant_id)
    if not wf:
        raise HTTPException(status_code=404, detail="Workflow not found")

    version_id = data.version_id
    if not version_id:
        versions = crud.list_versions(workflow_id, tenant_id)
        if not versions:
            raise HTTPException(status_code=400, detail="No workflow version found")
        version_id = versions[0].id

    service = WorkflowExecutionService(db)
    try:
        result = await service.execute(
            workflow_id=workflow_id,
            version_id=version_id,
            tenant_id=tenant_id,
            variables=data.variables or {},
            user_id=user_id,
            entry_node_id=data.entry_node_id,
            execution_mode=data.execution_mode or "auto",
            single_step=data.single_step or False,
        )
        return SuccessResponse(data=WorkflowExecuteResponse(**result))
    except Exception as e:
        logger.error(f"Workflow execution failed: {e}")
        raise HTTPException(status_code=500, detail=str(e))


@router.get("/{workflow_id}/executions", response_model=SuccessResponse[PaginatedResponse[Dict[str, Any]]])
def list_executions(
    workflow_id: str,
    status: Optional[str] = None,
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db_session),
    tenant_id: str = Depends(get_current_tenant_id),
):
    from apps.observability.service import ExecutionLogService
    items, total = ExecutionLogService.list_logs(
        db, tenant_id, workflow_id=workflow_id, status=status, skip=skip, limit=limit
    )
    return SuccessResponse(data=PaginatedResponse(
        items=[{
            "execution_id": item.execution_id,
            "status": item.status,
            "total_duration_ms": item.total_duration_ms,
            "total_tokens": item.total_tokens,
            "created_at": item.created_at,
        } for item in items],
        total=total,
        skip=skip,
        limit=limit,
    ))


@router.get("/executions/{execution_id}", response_model=SuccessResponse[Dict[str, Any]])
def get_execution(
    execution_id: str,
    db: Session = Depends(get_db_session),
    tenant_id: str = Depends(get_current_tenant_id),
):
    from apps.observability.service import ExecutionLogService
    log = ExecutionLogService.get_log(db, execution_id, tenant_id)
    if not log:
        raise HTTPException(status_code=404, detail="Execution not found")
    return SuccessResponse(data={
        "execution_id": log.execution_id,
        "workflow_id": log.workflow_id,
        "version_id": log.version_id,
        "status": log.status,
        "total_duration_ms": log.total_duration_ms,
        "total_tokens": log.total_tokens,
        "prompt_tokens": log.prompt_tokens,
        "completion_tokens": log.completion_tokens,
        "input_data": log.input_data,
        "output_data": log.output_data,
        "error_message": log.error_message,
        "node_executions": log.node_executions,
        "created_at": log.created_at,
        "updated_at": log.updated_at,
    })
