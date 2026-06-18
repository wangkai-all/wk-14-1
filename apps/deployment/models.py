from sqlalchemy import Column, String, Text, Integer, ForeignKey, Boolean
from sqlalchemy.dialects.sqlite import JSON

from apps.core.models import TenantModel


class PublishedApp(TenantModel):
    __tablename__ = "published_apps"

    name = Column(String(255), nullable=False)
    description = Column(Text, nullable=True)
    app_type = Column(String(50), default="chat", nullable=False)
    workflow_id = Column(String, nullable=False, index=True)
    workflow_version_id = Column(String, nullable=False, index=True)
    entry_node_id = Column(String, nullable=True)
    icon = Column(String(500), nullable=True)
    default_model = Column(String(100), nullable=True)
    system_prompt = Column(Text, nullable=True)
    opening_message = Column(Text, nullable=True)
    suggested_questions = Column(JSON, default=list, nullable=False)
    variables = Column(JSON, default=dict, nullable=False)
    memory_enabled = Column(Integer, default=1, nullable=False)
    memory_window = Column(Integer, default=10, nullable=False)
    stream_enabled = Column(Integer, default=1, nullable=False)
    rate_limit = Column(Integer, default=100, nullable=False)
    rate_limit_period = Column(String(50), default="hour", nullable=False)
    is_public = Column(Integer, default=0, nullable=False)
    publish_status = Column(String(50), default="published", nullable=False)
    version = Column(String(50), default="1.0", nullable=False)
    access_code = Column(String(100), nullable=True)
    api_enabled = Column(Integer, default=0, nullable=False)
    api_key = Column(String(100), nullable=True)
    total_conversations = Column(Integer, default=0, nullable=False)
    total_messages = Column(Integer, default=0, nullable=False)


class Conversation(TenantModel):
    __tablename__ = "conversations"

    app_id = Column(String, ForeignKey("published_apps.id"), nullable=False, index=True)
    title = Column(String(255), nullable=True)
    user_id = Column(String, nullable=True, index=True)
    status = Column(String(50), default="active", nullable=False)
    message_count = Column(Integer, default=0, nullable=False)
    tokens_used = Column(Integer, default=0, nullable=False)
    metadata_ = Column("metadata", JSON, default=dict, nullable=False)


class Message(TenantModel):
    __tablename__ = "messages"

    conversation_id = Column(String, ForeignKey("conversations.id"), nullable=False, index=True)
    app_id = Column(String, nullable=True, index=True)
    role = Column(String(50), nullable=False)
    content = Column(Text, nullable=False)
    execution_id = Column(String, nullable=True)
    tokens_used = Column(Integer, default=0, nullable=False)
    token_details = Column(JSON, default=dict, nullable=False)
    tool_calls = Column(JSON, nullable=True)
    latency_ms = Column(Integer, default=0, nullable=False)
    rating = Column(Integer, nullable=True)
    feedback = Column(Text, nullable=True)
    metadata_ = Column("metadata", JSON, default=dict, nullable=False)


class AppVersion(TenantModel):
    __tablename__ = "app_versions"

    app_id = Column(String, ForeignKey("published_apps.id"), nullable=False, index=True)
    version = Column(String(50), nullable=False)
    workflow_version_id = Column(String, nullable=False)
    change_log = Column(Text, nullable=True)
    config = Column(JSON, default=dict, nullable=False)
    is_active = Column(Integer, default=0, nullable=False)
    deploy_time = Column(Integer, nullable=True)
    deployed_by = Column(String, nullable=True)
