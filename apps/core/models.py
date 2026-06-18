from datetime import datetime, timezone
from sqlalchemy import Column, String, DateTime, Boolean, Integer
from sqlalchemy.dialects.sqlite import JSON

from apps.core.database import Base


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class BaseModel(Base):
    __abstract__ = True

    id = Column(String, primary_key=True, index=True)
    created_at = Column(DateTime, default=utc_now, nullable=False)
    updated_at = Column(DateTime, default=utc_now, onupdate=utc_now, nullable=False)
    created_by = Column(String, nullable=True)
    is_deleted = Column(Boolean, default=False, nullable=False)


class JSONModel(BaseModel):
    __abstract__ = True

    config = Column(JSON, default=dict, nullable=False)
    metadata_ = Column("metadata", JSON, default=dict, nullable=False)


class TenantModel(JSONModel):
    __abstract__ = True

    tenant_id = Column(String, index=True, nullable=False)
    app_id = Column(String, index=True, nullable=True)
