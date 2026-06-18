from typing import List, Optional, Dict, Any
from sqlalchemy.orm import Session
from sqlalchemy import and_

from apps.core.models import utc_now
from apps.core.utils import generate_id, json_dumps
from apps.core.exceptions import WorkflowNotFound, WorkflowValidationError
from apps.workflow.models import (
    Workflow, WorkflowVersion, WorkflowNode, WorkflowEdge,
    WorkflowVariable, WorkflowExecution, NodeExecution
)
from apps.workflow.schemas import (
    WorkflowCreate, WorkflowUpdate, WorkflowGraph,
    WorkflowVersionCreate, WorkflowStatus, VariableDef
)


def create_workflow(
    db: Session,
    workflow_in: WorkflowCreate,
    tenant_id: str,
    created_by: Optional[str] = None
) -> Workflow:
    workflow_id = generate_id("wf_")

    workflow = Workflow(
        id=workflow_id,
        name=workflow_in.name,
        description=workflow_in.description,
        status=workflow_in.status or WorkflowStatus.DRAFT.value,
        version="1.0",
        tenant_id=tenant_id,
        created_by=created_by,
        config={},
        metadata_={}
    )
    db.add(workflow)
    db.flush()

    version_id = generate_id("wfv_")
    version = WorkflowVersion(
        id=version_id,
        workflow_id=workflow_id,
        version="1.0",
        tenant_id=workflow.tenant_id,
        graph=workflow_in.graph.model_dump() if workflow_in.graph else {"nodes": [], "edges": []},
        variables=[v.model_dump() for v in workflow_in.variables],
        entry_node_id=workflow_in.entry_node_id,
        config={},
        metadata_={}
    )
    db.add(version)

    workflow.current_version_id = version_id

    for var in workflow_in.variables:
        var_obj = WorkflowVariable(
            id=generate_id("wfvar_"),
            workflow_id=workflow_id,
            tenant_id=tenant_id,
            name=var.name,
            var_type=var.var_type.value,
            default_value=var.default_value,
            description=var.description,
            is_required=1 if var.is_required else 0,
            config={},
            metadata_={}
        )
        db.add(var_obj)

    db.commit()
    db.refresh(workflow)
    return workflow


def get_workflow(db: Session, workflow_id: str, tenant_id: str) -> Optional[Workflow]:
    workflow = db.query(Workflow).filter(
        and_(
            Workflow.id == workflow_id,
            Workflow.tenant_id == tenant_id,
            Workflow.is_deleted == 0
        )
    ).first()
    if not workflow:
        raise WorkflowNotFound(workflow_id)
    return workflow


def list_workflows(
    db: Session,
    tenant_id: str,
    app_id: Optional[str] = None,
    status: Optional[str] = None,
    skip: int = 0,
    limit: int = 100
) -> tuple[List[Workflow], int]:
    query = db.query(Workflow).filter(
        and_(
            Workflow.tenant_id == tenant_id,
            Workflow.is_deleted == 0
        )
    )

    if app_id:
        query = query.filter(Workflow.app_id == app_id)

    if status:
        query = query.filter(Workflow.status == status)

    total = query.count()
    items = query.order_by(Workflow.updated_at.desc()).offset(skip).limit(limit).all()
    return items, total


def update_workflow(
    db: Session,
    workflow_id: str,
    workflow_in: WorkflowUpdate,
    tenant_id: str
) -> Workflow:
    workflow = get_workflow(db, workflow_id, tenant_id)

    update_data = workflow_in.model_dump(exclude_unset=True)
    for key, value in update_data.items():
        if value is not None:
            setattr(workflow, key, value)

    workflow.updated_at = utc_now()
    db.commit()
    db.refresh(workflow)
    return workflow


def create_workflow_version(
    db: Session,
    workflow_id: str,
    version_in: WorkflowVersionCreate,
    tenant_id: str
) -> WorkflowVersion:
    workflow = get_workflow(db, workflow_id, tenant_id)

    version_id = generate_id("wfv_")
    version = WorkflowVersion(
        id=version_id,
        workflow_id=workflow_id,
        version=version_in.version,
        tenant_id=tenant_id,
        graph=version_in.graph.model_dump(),
        variables=[v.model_dump() for v in version_in.variables],
        entry_node_id=version_in.entry_node_id,
        config={},
        metadata_={}
    )
    db.add(version)

    workflow.current_version_id = version_id
    workflow.version = version_in.version

    db.commit()
    db.refresh(version)
    return version


def get_workflow_version(
    db: Session,
    version_id: str,
    tenant_id: str
) -> Optional[WorkflowVersion]:
    return db.query(WorkflowVersion).filter(
        and_(
            WorkflowVersion.id == version_id,
            WorkflowVersion.tenant_id == tenant_id,
            WorkflowVersion.is_deleted == 0
        )
    ).first()


def get_latest_version(
    db: Session,
    workflow_id: str,
    tenant_id: str
) -> Optional[WorkflowVersion]:
    return db.query(WorkflowVersion).filter(
        and_(
            WorkflowVersion.workflow_id == workflow_id,
            WorkflowVersion.tenant_id == tenant_id,
            WorkflowVersion.is_deleted == 0
        )
    ).order_by(WorkflowVersion.created_at.desc()).first()


def list_workflow_versions(
    db: Session,
    workflow_id: str,
    tenant_id: str,
    skip: int = 0,
    limit: int = 20
) -> List[WorkflowVersion]:
    return db.query(WorkflowVersion).filter(
        and_(
            WorkflowVersion.workflow_id == workflow_id,
            WorkflowVersion.tenant_id == tenant_id,
            WorkflowVersion.is_deleted == 0
        )
    ).order_by(WorkflowVersion.created_at.desc()).offset(skip).limit(limit).all()


def create_execution(
    db: Session,
    workflow_id: str,
    version_id: str,
    input_data: Dict[str, Any],
    tenant_id: str,
    session_id: Optional[str] = None,
    app_id: Optional[str] = None
) -> WorkflowExecution:
    execution_id = generate_id("exe_")
    execution = WorkflowExecution(
        id=execution_id,
        workflow_id=workflow_id,
        version_id=version_id,
        session_id=session_id,
        tenant_id=tenant_id,
        app_id=app_id,
        status="pending",
        input_data=input_data,
        output_data={},
        config={},
        metadata_={}
    )
    db.add(execution)
    db.commit()
    db.refresh(execution)
    return execution


def get_execution(
    db: Session,
    execution_id: str,
    tenant_id: str
) -> Optional[WorkflowExecution]:
    return db.query(WorkflowExecution).filter(
        and_(
            WorkflowExecution.id == execution_id,
            WorkflowExecution.tenant_id == tenant_id,
            WorkflowExecution.is_deleted == 0
        )
    ).first()


def list_executions(
    db: Session,
    tenant_id: str,
    workflow_id: Optional[str] = None,
    session_id: Optional[str] = None,
    status: Optional[str] = None,
    skip: int = 0,
    limit: int = 100
) -> tuple[List[WorkflowExecution], int]:
    query = db.query(WorkflowExecution).filter(
        and_(
            WorkflowExecution.tenant_id == tenant_id,
            WorkflowExecution.is_deleted == 0
        )
    )

    if workflow_id:
        query = query.filter(WorkflowExecution.workflow_id == workflow_id)

    if session_id:
        query = query.filter(WorkflowExecution.session_id == session_id)

    if status:
        query = query.filter(WorkflowExecution.status == status)

    total = query.count()
    items = query.order_by(WorkflowExecution.created_at.desc()).offset(skip).limit(limit).all()
    return items, total


def create_node_execution(
    db: Session,
    execution_id: str,
    node_id: str,
    node_type: str,
    tenant_id: str,
    input_data: Optional[Dict[str, Any]] = None
) -> NodeExecution:
    node_exec_id = generate_id("nde_")
    node_exec = NodeExecution(
        id=node_exec_id,
        execution_id=execution_id,
        node_id=node_id,
        node_type=node_type,
        tenant_id=tenant_id,
        status="pending",
        input_data=input_data or {},
        output_data={},
        config={},
        metadata_={}
    )
    db.add(node_exec)
    db.commit()
    db.refresh(node_exec)
    return node_exec


def list_node_executions(
    db: Session,
    execution_id: str,
    tenant_id: str
) -> List[NodeExecution]:
    return db.query(NodeExecution).filter(
        and_(
            NodeExecution.execution_id == execution_id,
            NodeExecution.tenant_id == tenant_id,
            NodeExecution.is_deleted == 0
        )
    ).order_by(NodeExecution.created_at.asc()).all()


def validate_workflow_graph(graph: WorkflowGraph) -> None:
    node_ids = {node.id for node in graph.nodes}

    for edge in graph.edges:
        if edge.source not in node_ids:
            raise WorkflowValidationError(
                f"Edge source '{edge.source}' references non-existent node",
                details={"edge_id": edge.id, "source": edge.source}
            )
        if edge.target not in node_ids:
            raise WorkflowValidationError(
                f"Edge target '{edge.target}' references non-existent node",
                details={"edge_id": edge.id, "target": edge.target}
            )

    if not graph.nodes:
        raise WorkflowValidationError("Workflow must have at least one node")

    in_degree = {node_id: 0 for node_id in node_ids}
    for edge in graph.edges:
        in_degree[edge.target] += 1

    entry_nodes = [nid for nid, deg in in_degree.items() if deg == 0]
    if not entry_nodes:
        raise WorkflowValidationError(
            "Workflow has no entry node (no node with in-degree 0)",
            details={"node_ids": list(node_ids)}
        )
