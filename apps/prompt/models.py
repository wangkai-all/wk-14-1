from sqlalchemy import Column, String, Text, Integer
from sqlalchemy.dialects.sqlite import JSON

from apps.core.models import TenantModel


class PromptTemplate(TenantModel):
    __tablename__ = "prompt_templates"

    name = Column(String(255), nullable=False)
    description = Column(Text, nullable=True)
    template_type = Column(String(50), default="text", nullable=False)
    content = Column(Text, nullable=False)
    system_prompt = Column(Text, nullable=True)
    variables = Column(JSON, default=list, nullable=False)
    few_shot_examples = Column(JSON, default=list, nullable=False)
    category = Column(String(100), nullable=True)
    version = Column(String(50), default="1.0", nullable=False)
    is_public = Column(Integer, default=0, nullable=False)


class FewShotExample(TenantModel):
    __tablename__ = "few_shot_examples"

    template_id = Column(String, nullable=True, index=True)
    title = Column(String(255), nullable=False)
    user_message = Column(Text, nullable=False)
    assistant_message = Column(Text, nullable=False)
    metadata_ = Column("metadata", JSON, default=dict, nullable=False)


class MessageTemplate(TenantModel):
    __tablename__ = "message_templates"

    name = Column(String(255), nullable=False)
    description = Column(Text, nullable=True)
    role = Column(String(50), nullable=False)
    content_template = Column(Text, nullable=False)
    variables = Column(JSON, default=list, nullable=False)
    order_index = Column(Integer, default=0, nullable=False)
