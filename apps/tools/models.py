from sqlalchemy import Column, String, Text, Integer
from sqlalchemy.dialects.sqlite import JSON

from apps.core.models import TenantModel


class Tool(TenantModel):
    __tablename__ = "tools"

    name = Column(String(255), nullable=False, unique=True)
    display_name = Column(String(255), nullable=False)
    description = Column(Text, nullable=True)
    tool_type = Column(String(50), default="http", nullable=False)
    parameters_schema = Column(JSON, default=dict, nullable=False)
    request_config = Column(JSON, default=dict, nullable=False)
    auth_config = Column(JSON, default=dict, nullable=False)
    category = Column(String(100), nullable=True)
    version = Column(String(50), default="1.0", nullable=False)
    is_enabled = Column(Integer, default=1, nullable=False)
    call_count = Column(Integer, default=0, nullable=False)


class ToolExecutionLog(TenantModel):
    __tablename__ = "tool_execution_logs"

    tool_id = Column(String, nullable=False, index=True)
    tool_name = Column(String(255), nullable=False)
    execution_id = Column(String, nullable=True, index=True)
    parameters = Column(JSON, default=dict, nullable=False)
    response = Column(JSON, nullable=True)
    status = Column(String(50), default="success", nullable=False)
    duration_ms = Column(Integer, default=0, nullable=False)
    error_message = Column(Text, nullable=True)
