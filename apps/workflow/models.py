from sqlalchemy import Column, String, Integer, ForeignKey, Text
from sqlalchemy.orm import relationship
from sqlalchemy.dialects.sqlite import JSON

from apps.core.models import TenantModel
from apps.core.database import Base


class Workflow(TenantModel):
    __tablename__ = "workflows"

    name = Column(String(255), nullable=False)
    description = Column(Text, nullable=True)
    status = Column(String(50), default="draft", nullable=False)
    version = Column(String(50), default="1.0", nullable=False)
    current_version_id = Column(String, nullable=True)

    __mapper_args__ = {
        "polymorphic_identity": "workflow"
    }


class WorkflowVersion(TenantModel):
    __tablename__ = "workflow_versions"

    workflow_id = Column(String, ForeignKey("workflows.id"), nullable=False, index=True)
    version = Column(String(50), nullable=False)
    graph = Column(JSON, nullable=False)
    variables = Column(JSON, default=list, nullable=False)
    entry_node_id = Column(String, nullable=True)

    workflow = relationship("Workflow", backref="versions")


class WorkflowNode(TenantModel):
    __tablename__ = "workflow_nodes"

    workflow_id = Column(String, ForeignKey("workflows.id"), nullable=False, index=True)
    version_id = Column(String, ForeignKey("workflow_versions.id"), nullable=False, index=True)
    node_type = Column(String(100), nullable=False, index=True)
    node_id = Column(String, nullable=False)
    title = Column(String(255), nullable=False)
    position = Column(JSON, default=dict, nullable=False)

    workflow = relationship("Workflow")
    version = relationship("WorkflowVersion")


class WorkflowEdge(TenantModel):
    __tablename__ = "workflow_edges"

    workflow_id = Column(String, ForeignKey("workflows.id"), nullable=False, index=True)
    version_id = Column(String, ForeignKey("workflow_versions.id"), nullable=False, index=True)
    edge_id = Column(String, nullable=False)
    source_node_id = Column(String, nullable=False, index=True)
    target_node_id = Column(String, nullable=False, index=True)
    source_handle = Column(String, nullable=True)

    workflow = relationship("Workflow")
    version = relationship("WorkflowVersion")


class WorkflowVariable(TenantModel):
    __tablename__ = "workflow_variables"

    workflow_id = Column(String, ForeignKey("workflows.id"), nullable=False, index=True)
    name = Column(String(255), nullable=False)
    var_type = Column(String(50), default="string", nullable=False)
    default_value = Column(JSON, nullable=True)
    description = Column(Text, nullable=True)
    is_required = Column(Integer, default=0, nullable=False)

    workflow = relationship("Workflow", backref="variables_def")


class WorkflowExecution(TenantModel):
    __tablename__ = "workflow_executions"

    workflow_id = Column(String, ForeignKey("workflows.id"), nullable=False, index=True)
    version_id = Column(String, ForeignKey("workflow_versions.id"), nullable=False, index=True)
    session_id = Column(String, nullable=True, index=True)
    status = Column(String(50), default="pending", nullable=False)
    input_data = Column(JSON, default=dict, nullable=False)
    output_data = Column(JSON, default=dict, nullable=False)
    error = Column(JSON, nullable=True)
    duration_ms = Column(Integer, default=0, nullable=False)
    total_tokens = Column(Integer, default=0, nullable=False)

    workflow = relationship("Workflow")
    version = relationship("WorkflowVersion")


class NodeExecution(TenantModel):
    __tablename__ = "node_executions"

    execution_id = Column(String, ForeignKey("workflow_executions.id"), nullable=False, index=True)
    node_id = Column(String, nullable=False, index=True)
    node_type = Column(String(100), nullable=False)
    status = Column(String(50), default="pending", nullable=False)
    input_data = Column(JSON, default=dict, nullable=False)
    output_data = Column(JSON, default=dict, nullable=False)
    error = Column(JSON, nullable=True)
    duration_ms = Column(Integer, default=0, nullable=False)
    tokens_input = Column(Integer, default=0, nullable=False)
    tokens_output = Column(Integer, default=0, nullable=False)
    retry_count = Column(Integer, default=0, nullable=False)
    started_at = Column(JSON, nullable=True)
    completed_at = Column(JSON, nullable=True)

    execution = relationship("WorkflowExecution", backref="node_executions")
