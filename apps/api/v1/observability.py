from typing import Any, Dict, List, Optional
from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from apps.api.deps import get_db_session, get_current_tenant_id
from apps.observability.service import (
    ExecutionLogService, TokenUsageService, QuotaService, AuditLogService
)
from apps.core.schemas import SuccessResponse, PaginatedResponse
from apps.core.logging_config import get_logger

logger = get_logger("api.observability")
router = APIRouter(prefix="/observability", tags=["可观测与计费"])


@router.get("/executions", response_model=SuccessResponse[PaginatedResponse[Dict[str, Any]]])
def list_execution_logs(
    workflow_id: Optional[str] = None,
    app_id: Optional[str] = None,
    status: Optional[str] = None,
    start_time: Optional[int] = None,
    end_time: Optional[int] = None,
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db_session),
    tenant_id: str = Depends(get_current_tenant_id),
):
    items, total = ExecutionLogService.list_logs(
        db, tenant_id, workflow_id, app_id, status, start_time, end_time, skip, limit
    )
    return SuccessResponse(data=PaginatedResponse(
        items=[{
            "execution_id": item.execution_id,
            "workflow_id": item.workflow_id,
            "app_id": item.app_id,
            "conversation_id": item.conversation_id,
            "user_id": item.user_id,
            "status": item.status,
            "total_duration_ms": item.total_duration_ms,
            "total_tokens": item.total_tokens,
            "error_message": item.error_message,
            "created_at": item.created_at,
        } for item in items],
        total=total,
        skip=skip,
        limit=limit,
    ))


@router.get("/executions/{execution_id}", response_model=SuccessResponse[Dict[str, Any]])
def get_execution_log(
    execution_id: str,
    db: Session = Depends(get_db_session),
    tenant_id: str = Depends(get_current_tenant_id),
):
    log = ExecutionLogService.get_log(db, execution_id, tenant_id)
    if not log:
        raise HTTPException(status_code=404, detail="Execution log not found")
    return SuccessResponse(data={
        "execution_id": log.execution_id,
        "workflow_id": log.workflow_id,
        "version_id": log.version_id,
        "app_id": log.app_id,
        "conversation_id": log.conversation_id,
        "user_id": log.user_id,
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


@router.get("/token-usage/summary", response_model=SuccessResponse[Dict[str, Any]])
def get_token_usage_summary(
    app_id: Optional[str] = None,
    start_date: Optional[str] = None,
    end_date: Optional[str] = None,
    group_by: str = "day",
    db: Session = Depends(get_db_session),
    tenant_id: str = Depends(get_current_tenant_id),
):
    summary = TokenUsageService.get_usage_summary(
        db, tenant_id, app_id, start_date, end_date, group_by
    )
    return SuccessResponse(data=summary)


@router.post("/quotas", response_model=SuccessResponse[Dict[str, Any]], status_code=201)
def create_quota(
    entity_type: str,
    entity_id: str,
    quota_type: str,
    limit: int,
    period: str = "month",
    db: Session = Depends(get_db_session),
    tenant_id: str = Depends(get_current_tenant_id),
):
    quota = QuotaService.get_or_create_quota(
        db, tenant_id, entity_type, entity_id, quota_type, limit, period
    )
    return SuccessResponse(data={
        "id": quota.id,
        "entity_type": quota.entity_type,
        "entity_id": quota.entity_id,
        "quota_type": quota.quota_type,
        "limit": quota.limit,
        "period": quota.period,
        "used": quota.used,
        "remaining": quota.limit - quota.used,
        "period_start": quota.period_start,
        "period_end": quota.period_end,
        "is_enabled": bool(quota.is_enabled),
    })


@router.get("/quotas/status", response_model=SuccessResponse[List[Dict[str, Any]]])
def get_quota_status(
    entity_type: str,
    entity_id: str,
    db: Session = Depends(get_db_session),
    tenant_id: str = Depends(get_current_tenant_id),
):
    quotas = QuotaService.get_quota_status(db, tenant_id, entity_type, entity_id)
    return SuccessResponse(data=quotas)


@router.get("/audit-logs", response_model=SuccessResponse[PaginatedResponse[Dict[str, Any]]])
def list_audit_logs(
    action: Optional[str] = None,
    resource_type: Optional[str] = None,
    resource_id: Optional[str] = None,
    user_id: Optional[str] = None,
    skip: int = Query(0, ge=0),
    limit: int = Query(50, ge=1, le=200),
    db: Session = Depends(get_db_session),
    tenant_id: str = Depends(get_current_tenant_id),
):
    items, total = AuditLogService.list_audit_logs(
        db, tenant_id, action, resource_type, resource_id, user_id, skip, limit
    )
    return SuccessResponse(data=PaginatedResponse(
        items=[{
            "id": log.id,
            "user_id": log.user_id,
            "action": log.action,
            "resource_type": log.resource_type,
            "resource_id": log.resource_id,
            "ip_address": log.ip_address,
            "status": log.status,
            "error_message": log.error_message,
            "created_at": log.created_at,
        } for log in items],
        total=total,
        skip=skip,
        limit=limit,
    ))


@router.get("/metrics/dashboard", response_model=SuccessResponse[Dict[str, Any]])
def get_dashboard_metrics(
    app_id: Optional[str] = None,
    days: int = Query(7, ge=1, le=90),
    db: Session = Depends(get_db_session),
    tenant_id: str = Depends(get_current_tenant_id),
):
    from datetime import datetime, timedelta

    end_date = datetime.utcnow()
    start_date = (end_date - timedelta(days=days)).strftime("%Y-%m-%d")
    end_date_str = end_date.strftime("%Y-%m-%d")

    usage = TokenUsageService.get_usage_summary(
        db, tenant_id, app_id, start_date, end_date_str
    )

    exec_total, _ = ExecutionLogService.list_logs(
        db, tenant_id, app_id=app_id, limit=1
    )

    from apps.deployment.models import PublishedApp, Conversation, Message
    from sqlalchemy import and_, func

    app_count = db.query(PublishedApp).filter(
        and_(PublishedApp.tenant_id == tenant_id, PublishedApp.is_deleted == 0)
    ).count()

    conv_count = db.query(Conversation).filter(
        and_(Conversation.tenant_id == tenant_id, Conversation.is_deleted == 0)
    ).count()

    msg_count = db.query(Message).filter(
        and_(Message.tenant_id == tenant_id, Message.is_deleted == 0)
    ).count()

    success_execs = db.query(ExecutionLogService.__class__).filter(
        and_(ExecutionLogService.__class__.tenant_id == tenant_id, ExecutionLogService.__class__.status == "success")
    ).count() if False else 0

    return SuccessResponse(data={
        "period_days": days,
        "total_apps": app_count,
        "total_conversations": conv_count,
        "total_messages": msg_count,
        "total_tokens": usage["total_tokens"],
        "total_cost_usd": usage["total_cost_usd"],
        "total_requests": usage["total_requests"],
        "daily_trend": usage["daily_data"],
    })
