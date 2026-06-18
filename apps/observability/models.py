from sqlalchemy import Column, String, Text, Integer, BigInteger, Index
from sqlalchemy.dialects.sqlite import JSON

from apps.core.models import TenantModel


class ExecutionLog(TenantModel):
    __tablename__ = "execution_logs"

    execution_id = Column(String, nullable=False, unique=True, index=True)
    workflow_id = Column(String, nullable=False, index=True)
    version_id = Column(String, nullable=True, index=True)
    app_id = Column(String, nullable=True, index=True)
    user_id = Column(String, nullable=True, index=True)
    conversation_id = Column(String, nullable=True, index=True)
    status = Column(String(50), default="running", nullable=False)
    total_duration_ms = Column(Integer, default=0, nullable=False)
    total_tokens = Column(Integer, default=0, nullable=False)
    prompt_tokens = Column(Integer, default=0, nullable=False)
    completion_tokens = Column(Integer, default=0, nullable=False)
    input_data = Column(JSON, nullable=True)
    output_data = Column(JSON, nullable=True)
    error_message = Column(Text, nullable=True)
    node_executions = Column(JSON, default=list, nullable=False)
    metadata_ = Column("metadata", JSON, default=dict, nullable=False)

    __table_args__ = (
        Index("idx_exec_tenant_workflow", "tenant_id", "workflow_id"),
        Index("idx_exec_tenant_app", "tenant_id", "app_id"),
        Index("idx_exec_status", "status"),
    )


class TokenUsage(TenantModel):
    __tablename__ = "token_usage"

    execution_id = Column(String, nullable=True, index=True)
    app_id = Column(String, nullable=True, index=True)
    workflow_id = Column(String, nullable=True, index=True)
    user_id = Column(String, nullable=True, index=True)
    model = Column(String(100), nullable=False, index=True)
    provider = Column(String(100), nullable=False)
    prompt_tokens = Column(Integer, default=0, nullable=False)
    completion_tokens = Column(Integer, default=0, nullable=False)
    total_tokens = Column(Integer, default=0, nullable=False)
    cost_usd = Column(Integer, default=0, nullable=False)
    usage_date = Column(String(20), nullable=False, index=True)
    usage_hour = Column(Integer, nullable=True, index=True)

    __table_args__ = (
        Index("idx_token_tenant_app_date", "tenant_id", "app_id", "usage_date"),
        Index("idx_token_tenant_model_date", "tenant_id", "model", "usage_date"),
    )


class Quota(TenantModel):
    __tablename__ = "quotas"

    entity_type = Column(String(50), nullable=False)
    entity_id = Column(String, nullable=False)
    quota_type = Column(String(50), nullable=False)
    limit = Column(BigInteger, default=0, nullable=False)
    period = Column(String(50), default="month", nullable=False)
    used = Column(BigInteger, default=0, nullable=False)
    period_start = Column(Integer, nullable=False)
    period_end = Column(Integer, nullable=False)
    is_enabled = Column(Integer, default=1, nullable=False)

    __table_args__ = (
        Index("idx_quota_entity", "tenant_id", "entity_type", "entity_id", "quota_type", unique=True),
    )


class RateLimitLog(TenantModel):
    __tablename__ = "rate_limit_logs"

    app_id = Column(String, nullable=True, index=True)
    user_id = Column(String, nullable=True, index=True)
    api_key = Column(String, nullable=True, index=True)
    path = Column(String(500), nullable=True)
    remote_ip = Column(String(50), nullable=True)
    period = Column(String(50), nullable=False)
    requests = Column(Integer, default=1, nullable=False)
    allowed = Column(Integer, default=1, nullable=False)
    log_time = Column(Integer, nullable=False, index=True)


class AuditLog(TenantModel):
    __tablename__ = "audit_logs"

    user_id = Column(String, nullable=True, index=True)
    action = Column(String(100), nullable=False, index=True)
    resource_type = Column(String(100), nullable=True)
    resource_id = Column(String, nullable=True)
    old_value = Column(JSON, nullable=True)
    new_value = Column(JSON, nullable=True)
    ip_address = Column(String(50), nullable=True)
    user_agent = Column(String(500), nullable=True)
    status = Column(String(20), default="success", nullable=False)
    error_message = Column(Text, nullable=True)
