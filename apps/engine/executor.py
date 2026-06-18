from typing import Dict, Any, Optional, AsyncGenerator
import asyncio
from sqlalchemy.orm import Session

from apps.core.logging_config import get_logger
from apps.core.utils import generate_id
from apps.workflow import crud as workflow_crud
from apps.workflow.schemas import WorkflowGraph, ExecutionStatus
from apps.workflow.models import WorkflowExecution
from apps.engine.context import ExecutionContext, VariableStore, VariableScope
from apps.engine.state import ExecutionState
from apps.engine.scheduler import WorkflowRunner

logger = get_logger("engine.executor")


class WorkflowExecutionService:
    def __init__(self, db: Session):
        self.db = db

    async def execute_workflow(
        self,
        workflow_id: str,
        tenant_id: str,
        input_data: Dict[str, Any],
        version_id: Optional[str] = None,
        session_id: Optional[str] = None,
        app_id: Optional[str] = None,
        debug_mode: bool = False,
        stream: bool = False,
        workflow_vars: Optional[Dict[str, Any]] = None,
        session_vars: Optional[Dict[str, Any]] = None,
    ) -> ExecutionState:
        if not version_id:
            version = workflow_crud.get_latest_version(self.db, workflow_id, tenant_id)
            if not version:
                from apps.core.exceptions import WorkflowValidationError
                raise WorkflowValidationError(f"No version found for workflow {workflow_id}")
            version_id = version.id
        else:
            version = workflow_crud.get_workflow_version(self.db, version_id, tenant_id)
            if not version:
                from apps.core.exceptions import WorkflowValidationError
                raise WorkflowValidationError(f"Version {version_id} not found")

        graph = WorkflowGraph(**version.graph)

        execution = workflow_crud.create_execution(
            self.db, workflow_id, version_id, input_data, tenant_id, session_id, app_id
        )

        execution_state = ExecutionState(
            execution_id=execution.id,
            workflow_id=workflow_id,
            version_id=version_id,
            input_data=input_data
        )

        variable_store = VariableStore()
        variable_store.workflow_vars = input_data.copy()
        if workflow_vars:
            variable_store.workflow_vars.update(workflow_vars)
        if session_vars:
            variable_store.session_vars = session_vars

        for var_def in version.variables:
            var_name = var_def.get("name")
            if var_name and var_name not in variable_store.workflow_vars:
                default_val = var_def.get("default_value")
                if default_val is not None:
                    variable_store.workflow_vars[var_name] = default_val

        stream_queue = asyncio.Queue() if stream else None

        context = ExecutionContext(
            execution_id=execution.id,
            workflow_id=workflow_id,
            version_id=version_id,
            tenant_id=tenant_id,
            app_id=app_id,
            session_id=session_id,
            variables=variable_store,
            execution_state=execution_state,
            debug_mode=debug_mode,
            stream=stream,
            stream_queue=stream_queue
        )

        self._update_execution_status(execution.id, ExecutionStatus.RUNNING)

        try:
            result = await WorkflowRunner.run_workflow(graph, context, execution_state)
            await self._save_execution_result(execution.id, result)
            return result
        except Exception as e:
            logger.exception(f"Execution {execution.id} failed: {e}")
            self._update_execution_status(execution.id, ExecutionStatus.FAILED, error=str(e))
            raise

    async def execute_workflow_stream(
        self,
        workflow_id: str,
        tenant_id: str,
        input_data: Dict[str, Any],
        **kwargs
    ) -> AsyncGenerator[Dict[str, Any], None]:
        stream_queue: asyncio.Queue = asyncio.Queue()
        kwargs["stream"] = True

        async def run_execution():
            try:
                await self.execute_workflow(
                    workflow_id=workflow_id,
                    tenant_id=tenant_id,
                    input_data=input_data,
                    **kwargs
                )
            except Exception as e:
                await stream_queue.put({
                    "event": "error",
                    "data": {"message": str(e)},
                    "timestamp": self._now_iso()
                })
            finally:
                await stream_queue.put(None)

        task = asyncio.create_task(run_execution())

        try:
            while True:
                event = await stream_queue.get()
                if event is None:
                    break
                yield event
        finally:
            if not task.done():
                task.cancel()

    def _update_execution_status(
        self,
        execution_id: str,
        status: ExecutionStatus,
        error: Optional[str] = None
    ):
        execution = self.db.query(WorkflowExecution).filter(
            WorkflowExecution.id == execution_id
        ).first()
        if execution:
            execution.status = status.value
            if error:
                execution.error = {"message": error}
            self.db.commit()

    async def _save_execution_result(self, execution_id: str, result: ExecutionState):
        execution = self.db.query(WorkflowExecution).filter(
            WorkflowExecution.id == execution_id
        ).first()
        if execution:
            if result.phase.value == "completed":
                execution.status = ExecutionStatus.SUCCESS.value
            elif result.phase.value == "failed":
                execution.status = ExecutionStatus.FAILED.value
                execution.error = result.error

            execution.output_data = result.output_data
            execution.duration_ms = result.duration_ms
            execution.total_tokens = result.total_tokens
            self.db.commit()

            for node_state in result.node_states.values():
                node_exec = workflow_crud.create_node_execution(
                    self.db,
                    execution_id=execution_id,
                    node_id=node_state.node_id,
                    node_type=node_state.node_type,
                    tenant_id=execution.tenant_id,
                    input_data=node_state.input_data
                )
                node_exec.status = node_state.state.value
                node_exec.output_data = node_state.output_data
                node_exec.error = node_state.error
                node_exec.duration_ms = node_state.duration_ms
                node_exec.tokens_input = node_state.tokens_input
                node_exec.tokens_output = node_state.tokens_output
                node_exec.retry_count = node_state.retry_count
                node_exec.started_at = node_state.started_at.isoformat() if node_state.started_at else None
                node_exec.completed_at = node_state.completed_at.isoformat() if node_state.completed_at else None
                self.db.commit()

    def get_execution(self, execution_id: str, tenant_id: str):
        return workflow_crud.get_execution(self.db, execution_id, tenant_id)

    def get_execution_detail(self, execution_id: str, tenant_id: str):
        execution = workflow_crud.get_execution(self.db, execution_id, tenant_id)
        node_executions = workflow_crud.list_node_executions(self.db, execution_id, tenant_id)
        return execution, node_executions

    def list_executions(
        self,
        tenant_id: str,
        workflow_id: Optional[str] = None,
        session_id: Optional[str] = None,
        status: Optional[str] = None,
        page: int = 1,
        page_size: int = 20
    ):
        skip = (page - 1) * page_size
        items, total = workflow_crud.list_executions(
            self.db, tenant_id, workflow_id, session_id, status, skip, page_size
        )
        return items, total, page, page_size

    def _now_iso(self) -> str:
        from apps.core.utils import to_isoformat
        return to_isoformat()
