from typing import Optional, Dict, Any
from sqlalchemy.orm import Session

from apps.workflow import crud
from apps.workflow.schemas import (
    WorkflowCreate, WorkflowUpdate, WorkflowVersionCreate,
    WorkflowGraph, VariableDef
)
from apps.workflow.contracts import NodeRegistry


class WorkflowService:
    @staticmethod
    def create_workflow(
        db: Session,
        workflow_in: WorkflowCreate,
        tenant_id: str,
        created_by: Optional[str] = None
    ):
        if workflow_in.graph:
            crud.validate_workflow_graph(workflow_in.graph)

        return crud.create_workflow(db, workflow_in, tenant_id, created_by)

    @staticmethod
    def get_workflow(db: Session, workflow_id: str, tenant_id: str):
        return crud.get_workflow(db, workflow_id, tenant_id)

    @staticmethod
    def get_workflow_detail(db: Session, workflow_id: str, tenant_id: str):
        workflow = crud.get_workflow(db, workflow_id, tenant_id)
        version = crud.get_workflow_version(db, workflow.current_version_id, tenant_id)
        return workflow, version

    @staticmethod
    def list_workflows(
        db: Session,
        tenant_id: str,
        app_id: Optional[str] = None,
        status: Optional[str] = None,
        page: int = 1,
        page_size: int = 20
    ):
        skip = (page - 1) * page_size
        items, total = crud.list_workflows(
            db, tenant_id, app_id, status, skip, page_size
        )
        return items, total, page, page_size

    @staticmethod
    def update_workflow(
        db: Session,
        workflow_id: str,
        workflow_in: WorkflowUpdate,
        tenant_id: str
    ):
        return crud.update_workflow(db, workflow_id, workflow_in, tenant_id)

    @staticmethod
    def create_version(
        db: Session,
        workflow_id: str,
        version_in: WorkflowVersionCreate,
        tenant_id: str
    ):
        crud.validate_workflow_graph(version_in.graph)
        return crud.create_workflow_version(db, workflow_id, version_in, tenant_id)

    @staticmethod
    def get_version(db: Session, version_id: str, tenant_id: str):
        return crud.get_workflow_version(db, version_id, tenant_id)

    @staticmethod
    def list_versions(
        db: Session,
        workflow_id: str,
        tenant_id: str,
        page: int = 1,
        page_size: int = 20
    ):
        skip = (page - 1) * page_size
        return crud.list_workflow_versions(db, workflow_id, tenant_id, skip, page_size)

    @staticmethod
    def get_available_node_types():
        return NodeRegistry.list()

    @staticmethod
    def validate_graph(graph: WorkflowGraph):
        crud.validate_workflow_graph(graph)
        for node in graph.nodes:
            if not NodeRegistry.has(node.type):
                from apps.core.exceptions import NodeTypeNotFound(node.type)
            node_class = NodeRegistry.get(node.type)
            node_class.validate_config(node.data.config)
        return True
