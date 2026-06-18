from typing import Any, Dict, List, Optional, Tuple
from sqlalchemy.orm import Session
from sqlalchemy import and_, func, desc
from datetime import datetime, timedelta
import time

from apps.core.utils import generate_id
from apps.observability.models import (
    ExecutionLog, TokenUsage, Quota, RateLimitLog, AuditLog
)
from apps.core.logging_config import get_logger

logger = get_logger("observability.service")


class ExecutionLogService:
    @staticmethod
    def create_log(
        db: Session,
        execution_id: str,
        workflow_id: str,
        tenant_id: str,
        version_id: Optional[str] = None,
        app_id: Optional[str] = None,
        user_id: Optional[str] = None,
        conversation_id: Optional[str] = None,
        input_data: Optional[Dict] = None,
    ) -> ExecutionLog:
        log = ExecutionLog(
            id=generate_id("el_"),
            execution_id=execution_id,
            workflow_id=workflow_id,
            version_id=version_id,
            app_id=app_id,
            user_id=user_id,
            conversation_id=conversation_id,
            status="running",
            input_data=input_data,
            tenant_id=tenant_id,
            config={},
            metadata_={}
        )
        db.add(log)
        db.commit()
        db.refresh(log)
        return log

    @staticmethod
    def update_log(
        db: Session,
        execution_id: str,
        tenant_id: str,
        status: Optional[str] = None,
        total_duration_ms: Optional[int] = None,
        total_tokens: Optional[int] = None,
        prompt_tokens: Optional[int] = None,
        completion_tokens: Optional[int] = None,
        output_data: Optional[Dict] = None,
        error_message: Optional[str] = None,
        node_executions: Optional[List] = None,
    ) -> Optional[ExecutionLog]:
        log = db.query(ExecutionLog).filter(
            and_(
                ExecutionLog.execution_id == execution_id,
                ExecutionLog.tenant_id == tenant_id,
            )
        ).first()
        if not log:
            return None

        if status:
            log.status = status
        if total_duration_ms is not None:
            log.total_duration_ms = total_duration_ms
        if total_tokens is not None:
            log.total_tokens = total_tokens
        if prompt_tokens is not None:
            log.prompt_tokens = prompt_tokens
        if completion_tokens is not None:
            log.completion_tokens = completion_tokens
        if output_data is not None:
            log.output_data = output_data
        if error_message is not None:
            log.error_message = error_message
        if node_executions is not None:
            log.node_executions = node_executions

        db.commit()
        db.refresh(log)
        return log

    @staticmethod
    def get_log(
        db: Session,
        execution_id: str,
        tenant_id: str,
    ) -> Optional[ExecutionLog]:
        return db.query(ExecutionLog).filter(
            and_(
                ExecutionLog.execution_id == execution_id,
                ExecutionLog.tenant_id == tenant_id,
            )
        ).first()

    @staticmethod
    def list_logs(
        db: Session,
        tenant_id: str,
        workflow_id: Optional[str] = None,
        app_id: Optional[str] = None,
        status: Optional[str] = None,
        start_time: Optional[int] = None,
        end_time: Optional[int] = None,
        skip: int = 0,
        limit: int = 100,
    ) -> Tuple[List[ExecutionLog], int]:
        query = db.query(ExecutionLog).filter(ExecutionLog.tenant_id == tenant_id)

        if workflow_id:
            query = query.filter(ExecutionLog.workflow_id == workflow_id)
        if app_id:
            query = query.filter(ExecutionLog.app_id == app_id)
        if status:
            query = query.filter(ExecutionLog.status == status)
        if start_time:
            query = query.filter(func.unixepoch(ExecutionLog.created_at) >= start_time)
        if end_time:
            query = query.filter(func.unixepoch(ExecutionLog.created_at) <= end_time)

        total = query.count()
        items = query.order_by(desc(ExecutionLog.created_at)).offset(skip).limit(limit).all()
        return items, total


class TokenUsageService:
    TOKEN_COSTS = {
        "gpt-4": {"prompt": 0.03, "completion": 0.06},
        "gpt-3.5-turbo": {"prompt": 0.0015, "completion": 0.002},
        "stub": {"prompt": 0.0, "completion": 0.0},
    }

    @staticmethod
    def record_usage(
        db: Session,
        tenant_id: str,
        model: str,
        provider: str,
        prompt_tokens: int = 0,
        completion_tokens: int = 0,
        execution_id: Optional[str] = None,
        app_id: Optional[str] = None,
        workflow_id: Optional[str] = None,
        user_id: Optional[str] = None,
    ) -> TokenUsage:
        total_tokens = prompt_tokens + completion_tokens
        now = datetime.utcnow()

        cost = 0.0
        cost_config = TokenUsageService.TOKEN_COSTS.get(model, {})
        if cost_config:
            cost = (prompt_tokens / 1000 * cost_config.get("prompt", 0) +
                    completion_tokens / 1000 * cost_config.get("completion", 0))

        usage = TokenUsage(
            id=generate_id("tu_"),
            execution_id=execution_id,
            app_id=app_id,
            workflow_id=workflow_id,
            user_id=user_id,
            model=model,
            provider=provider,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=total_tokens,
            cost_usd=int(cost * 1000000),
            usage_date=now.strftime("%Y-%m-%d"),
            usage_hour=now.hour,
            tenant_id=tenant_id,
            config={},
            metadata_={}
        )
        db.add(usage)
        db.commit()
        db.refresh(usage)
        return usage

    @staticmethod
    def get_usage_summary(
        db: Session,
        tenant_id: str,
        app_id: Optional[str] = None,
        start_date: Optional[str] = None,
        end_date: Optional[str] = None,
        group_by: str = "day",
    ) -> Dict[str, Any]:
        query = db.query(
            TokenUsage.usage_date,
            func.sum(TokenUsage.total_tokens).label("total_tokens"),
            func.sum(TokenUsage.prompt_tokens).label("prompt_tokens"),
            func.sum(TokenUsage.completion_tokens).label("completion_tokens"),
            func.sum(TokenUsage.cost_usd).label("cost_usd"),
            func.count(TokenUsage.id).label("request_count"),
        ).filter(TokenUsage.tenant_id == tenant_id)

        if app_id:
            query = query.filter(TokenUsage.app_id == app_id)
        if start_date:
            query = query.filter(TokenUsage.usage_date >= start_date)
        if end_date:
            query = query.filter(TokenUsage.usage_date <= end_date)

        query = query.group_by(TokenUsage.usage_date).order_by(TokenUsage.usage_date)
        rows = query.all()

        daily_data = []
        total_tokens = 0
        total_cost = 0
        total_requests = 0

        for row in rows:
            daily_data.append({
                "date": row.usage_date,
                "total_tokens": row.total_tokens or 0,
                "prompt_tokens": row.prompt_tokens or 0,
                "completion_tokens": row.completion_tokens or 0,
                "cost_usd": (row.cost_usd or 0) / 1000000,
                "request_count": row.request_count or 0,
            })
            total_tokens += row.total_tokens or 0
            total_cost += row.cost_usd or 0
            total_requests += row.request_count or 0

        return {
            "total_tokens": total_tokens,
            "total_cost_usd": total_cost / 1000000,
            "total_requests": total_requests,
            "daily_data": daily_data,
            "group_by": group_by,
        }


class QuotaService:
    @staticmethod
    def _get_period_range(period: str) -> Tuple[int, int]:
        now = datetime.utcnow()
        if period == "minute":
            start = now.replace(second=0, microsecond=0)
            end = start + timedelta(minutes=1)
        elif period == "hour":
            start = now.replace(minute=0, second=0, microsecond=0)
            end = start + timedelta(hours=1)
        elif period == "day":
            start = now.replace(hour=0, minute=0, second=0, microsecond=0)
            end = start + timedelta(days=1)
        elif period == "week":
            start = now - timedelta(days=now.weekday())
            start = start.replace(hour=0, minute=0, second=0, microsecond=0)
            end = start + timedelta(weeks=1)
        elif period == "month":
            start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
            if start.month == 12:
                end = start.replace(year=start.year + 1, month=1)
            else:
                end = start.replace(month=start.month + 1)
        else:
            start = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
            end = start + timedelta(days=365)

        return int(start.timestamp()), int(end.timestamp())

    @staticmethod
    def get_or_create_quota(
        db: Session,
        tenant_id: str,
        entity_type: str,
        entity_id: str,
        quota_type: str,
        limit: int,
        period: str = "month",
    ) -> Quota:
        period_start, period_end = QuotaService._get_period_range(period)

        quota = db.query(Quota).filter(
            and_(
                Quota.tenant_id == tenant_id,
                Quota.entity_type == entity_type,
                Quota.entity_id == entity_id,
                Quota.quota_type == quota_type,
                Quota.period == period,
                Quota.period_start <= int(time.time()),
                Quota.period_end > int(time.time()),
            )
        ).first()

        if not quota:
            quota = Quota(
                id=generate_id("qt_"),
                tenant_id=tenant_id,
                entity_type=entity_type,
                entity_id=entity_id,
                quota_type=quota_type,
                limit=limit,
                period=period,
                used=0,
                period_start=period_start,
                period_end=period_end,
                is_enabled=1,
                config={},
                metadata_={}
            )
            db.add(quota)
            db.commit()
            db.refresh(quota)

        return quota

    @staticmethod
    def check_and_consume(
        db: Session,
        tenant_id: str,
        entity_type: str,
        entity_id: str,
        quota_type: str,
        amount: int = 1,
    ) -> Tuple[bool, Dict[str, Any]]:
        quota = db.query(Quota).filter(
            and_(
                Quota.tenant_id == tenant_id,
                Quota.entity_type == entity_type,
                Quota.entity_id == entity_id,
                Quota.quota_type == quota_type,
                Quota.is_enabled == 1,
                Quota.period_start <= int(time.time()),
                Quota.period_end > int(time.time()),
            )
        ).with_for_update().first()

        info = {
            "limit": 0,
            "used": 0,
            "remaining": float("inf"),
            "reset_time": None,
        }

        if not quota:
            return True, info

        info["limit"] = quota.limit
        info["used"] = quota.used
        info["remaining"] = quota.limit - quota.used
        info["reset_time"] = quota.period_end

        if quota.used + amount > quota.limit:
            return False, info

        quota.used += amount
        db.commit()
        db.refresh(quota)

        info["used"] = quota.used
        info["remaining"] = quota.limit - quota.used

        return True, info

    @staticmethod
    def get_quota_status(
        db: Session,
        tenant_id: str,
        entity_type: str,
        entity_id: str,
    ) -> List[Dict[str, Any]]:
        quotas = db.query(Quota).filter(
            and_(
                Quota.tenant_id == tenant_id,
                Quota.entity_type == entity_type,
                Quota.entity_id == entity_id,
                Quota.is_enabled == 1,
                Quota.period_end > int(time.time()),
            )
        ).all()

        return [{
            "quota_type": q.quota_type,
            "period": q.period,
            "limit": q.limit,
            "used": q.used,
            "remaining": q.limit - q.used,
            "reset_time": q.period_end,
        } for q in quotas]


class RateLimiter:
    def __init__(self, db: Session):
        self.db = db

    async def check_rate_limit(
        self,
        tenant_id: str,
        entity_type: str,
        entity_id: str,
        path: Optional[str] = None,
        remote_ip: Optional[str] = None,
        period: str = "minute",
        limit: int = 100,
    ) -> Tuple[bool, Dict[str, Any]]:
        allowed, info = QuotaService.check_and_consume(
            self.db,
            tenant_id=tenant_id,
            entity_type=entity_type,
            entity_id=entity_id,
            quota_type=f"rate_limit_{period}",
            amount=1,
        )

        info["limit"] = limit
        log = RateLimitLog(
            id=generate_id("rll_"),
            app_id=entity_id if entity_type == "app" else None,
            user_id=entity_id if entity_type == "user" else None,
            path=path,
            remote_ip=remote_ip,
            period=period,
            requests=1,
            allowed=1 if allowed else 0,
            log_time=int(time.time()),
            tenant_id=tenant_id,
            config={},
            metadata_={}
        )
        self.db.add(log)
        self.db.commit()

        return allowed, info


class AuditLogService:
    @staticmethod
    def log_action(
        db: Session,
        tenant_id: str,
        action: str,
        user_id: Optional[str] = None,
        resource_type: Optional[str] = None,
        resource_id: Optional[str] = None,
        old_value: Optional[Dict] = None,
        new_value: Optional[Dict] = None,
        ip_address: Optional[str] = None,
        user_agent: Optional[str] = None,
        status: str = "success",
        error_message: Optional[str] = None,
    ) -> AuditLog:
        log = AuditLog(
            id=generate_id("al_"),
            tenant_id=tenant_id,
            user_id=user_id,
            action=action,
            resource_type=resource_type,
            resource_id=resource_id,
            old_value=old_value,
            new_value=new_value,
            ip_address=ip_address,
            user_agent=user_agent,
            status=status,
            error_message=error_message,
            config={},
            metadata_={}
        )
        db.add(log)
        db.commit()
        db.refresh(log)
        return log

    @staticmethod
    def list_audit_logs(
        db: Session,
        tenant_id: str,
        action: Optional[str] = None,
        resource_type: Optional[str] = None,
        resource_id: Optional[str] = None,
        user_id: Optional[str] = None,
        skip: int = 0,
        limit: int = 100,
    ) -> Tuple[List[AuditLog], int]:
        query = db.query(AuditLog).filter(AuditLog.tenant_id == tenant_id)

        if action:
            query = query.filter(AuditLog.action == action)
        if resource_type:
            query = query.filter(AuditLog.resource_type == resource_type)
        if resource_id:
            query = query.filter(AuditLog.resource_id == resource_id)
        if user_id:
            query = query.filter(AuditLog.user_id == user_id)

        total = query.count()
        items = query.order_by(desc(AuditLog.created_at)).offset(skip).limit(limit).all()
        return items, total
