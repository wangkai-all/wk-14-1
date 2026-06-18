from typing import Any, Dict, Optional
import json
import asyncio
from fastapi import APIRouter, WebSocket, WebSocketDisconnect, Depends, Query
from sqlalchemy.orm import Session

from apps.api.deps import get_db_session, get_current_tenant_id
from apps.engine.executor import WorkflowExecutionService
from apps.workflow.crud import WorkflowCRUD
from apps.runtime.debugger import WorkflowDebugger, DebugCommand, Breakpoint, BreakpointType
from apps.core.logging_config import get_logger

logger = get_logger("api.websocket")
router = APIRouter(tags=["WebSocket流式接口"])

_debugger = WorkflowDebugger()


class ConnectionManager:
    def __init__(self):
        self._active_connections: Dict[str, WebSocket] = {}
        self._executions: Dict[str, Dict[str, Any]] = {}

    async def connect(self, websocket: WebSocket, execution_id: str):
        await websocket.accept()
        self._active_connections[execution_id] = websocket
        logger.info(f"WebSocket connected for execution: {execution_id}")

    def disconnect(self, execution_id: str):
        if execution_id in self._active_connections:
            del self._active_connections[execution_id]
            logger.info(f"WebSocket disconnected for execution: {execution_id}")

    async def send_event(self, execution_id: str, event: Dict[str, Any]):
        if execution_id in self._active_connections:
            try:
                await self._active_connections[execution_id].send_text(json.dumps(event, ensure_ascii=False))
            except Exception as e:
                logger.error(f"Failed to send event: {e}")

    def register_execution(self, execution_id: str, info: Dict[str, Any]):
        self._executions[execution_id] = info

    def unregister_execution(self, execution_id: str):
        if execution_id in self._executions:
            del self._executions[execution_id]


manager = ConnectionManager()


async def create_stream_callback(execution_id: str):
    async def callback(event: Dict[str, Any]):
        await manager.send_event(execution_id, event)
    return callback


@router.websocket("/ws/workflow/{workflow_id}/execute")
async def websocket_execute_workflow(
    websocket: WebSocket,
    workflow_id: str,
    version_id: Optional[str] = Query(None),
    tenant_id: Optional[str] = Query(None),
    x_tenant_id: Optional[str] = None,
    db: Session = Depends(get_db_session),
):
    tid = tenant_id or x_tenant_id or "default_tenant"
    execution_id = f"ws_exec_{asyncio.get_event_loop().time_ns()}"

    await manager.connect(websocket, execution_id)

    try:
        data = await websocket.receive_text()
        init_data = json.loads(data) if data else {}
        variables = init_data.get("variables", {})
        entry_node_id = init_data.get("entry_node_id")
        single_step = init_data.get("single_step", False)
        debug_mode = init_data.get("debug_mode", False)

        crud = WorkflowCRUD(db)
        wf = crud.get_workflow(workflow_id, tid)
        if not wf:
            await manager.send_event(execution_id, {
                "type": "error",
                "error": "Workflow not found",
            })
            return

        if not version_id:
            versions = crud.list_versions(workflow_id, tid)
            if not versions:
                await manager.send_event(execution_id, {
                    "type": "error",
                    "error": "No workflow version found",
                })
                return
            version_id = versions[0].id

        await manager.send_event(execution_id, {
            "type": "execution_started",
            "execution_id": execution_id,
            "workflow_id": workflow_id,
            "version_id": version_id,
        })

        stream_cb = await create_stream_callback(execution_id)
        service = WorkflowExecutionService(db)

        if debug_mode:
            from apps.engine.context import ExecutionContext
            from apps.engine.state import ExecutionState

            state = ExecutionState()
            context = ExecutionContext(
                variables={},
                workflow_version_id=version_id,
                tenant_id=tid,
            )
            debug_session = _debugger.create_session(execution_id, context, state)

            breakpoints = init_data.get("breakpoints", [])
            for bp_data in breakpoints:
                bp = Breakpoint(
                    id=bp_data.get("id", f"bp_{asyncio.get_event_loop().time_ns()}"),
                    node_id=bp_data.get("node_id"),
                    bp_type=BreakpointType(bp_data.get("type", "node_entry")),
                    condition=bp_data.get("condition"),
                    enabled=bp_data.get("enabled", True),
                )
                debug_session.add_breakpoint(bp)

        result = await service.execute(
            workflow_id=workflow_id,
            version_id=version_id,
            tenant_id=tid,
            variables=variables,
            entry_node_id=entry_node_id,
            execution_mode="auto",
            single_step=single_step,
            stream_callback=stream_cb,
            debug_session=_debugger.get_session(f"debug_{execution_id}") if debug_mode else None,
        )

        await manager.send_event(execution_id, {
            "type": "execution_completed",
            "execution_id": execution_id,
            "result": result,
        })

    except WebSocketDisconnect:
        logger.info(f"Client disconnected for execution: {execution_id}")
    except Exception as e:
        logger.error(f"WebSocket execution error: {e}")
        await manager.send_event(execution_id, {
            "type": "error",
            "error": str(e),
        })
    finally:
        manager.disconnect(execution_id)
        _debugger.close_session(f"debug_{execution_id}")


@router.websocket("/ws/debug/{execution_id}")
async def websocket_debug(
    websocket: WebSocket,
    execution_id: str,
    tenant_id: Optional[str] = Query(None),
    x_tenant_id: Optional[str] = None,
):
    tid = tenant_id or x_tenant_id or "default_tenant"
    debug_session_id = f"debug_{execution_id}"

    await websocket.accept()

    try:
        debug_session = _debugger.get_session(debug_session_id)
        if not debug_session:
            await websocket.send_text(json.dumps({
                "type": "error",
                "error": f"Debug session {debug_session_id} not found",
            }))
            return

        while True:
            data = await websocket.receive_text()
            try:
                msg = json.loads(data)
                cmd = msg.get("command")

                if cmd == "continue":
                    debug_session.send_command(DebugCommand.CONTINUE)
                elif cmd == "step_over":
                    debug_session.send_command(DebugCommand.STEP_OVER)
                elif cmd == "step_into":
                    debug_session.send_command(DebugCommand.STEP_INTO)
                elif cmd == "stop":
                    debug_session.send_command(DebugCommand.STOP)
                elif cmd == "inspect":
                    debug_session.send_command(DebugCommand.INSPECT)
                elif cmd == "add_breakpoint":
                    bp_data = msg.get("breakpoint", {})
                    bp = Breakpoint(
                        id=bp_data.get("id", f"bp_{asyncio.get_event_loop().time_ns()}"),
                        node_id=bp_data.get("node_id"),
                        bp_type=BreakpointType(bp_data.get("type", "node_entry")),
                        condition=bp_data.get("condition"),
                        enabled=True,
                    )
                    debug_session.add_breakpoint(bp)
                    await websocket.send_text(json.dumps({
                        "type": "breakpoint_added",
                        "breakpoint_id": bp.id,
                    }))
                elif cmd == "remove_breakpoint":
                    bp_id = msg.get("breakpoint_id")
                    removed = debug_session.remove_breakpoint(bp_id)
                    await websocket.send_text(json.dumps({
                        "type": "breakpoint_removed",
                        "breakpoint_id": bp_id,
                        "success": removed,
                    }))
                elif cmd == "list_breakpoints":
                    await websocket.send_text(json.dumps({
                        "type": "breakpoint_list",
                        "breakpoints": [
                            {
                                "id": bp.id,
                                "node_id": bp.node_id,
                                "type": bp.bp_type.value,
                                "condition": bp.condition,
                                "enabled": bp.enabled,
                            }
                            for bp in debug_session.breakpoints
                        ],
                    }))
                else:
                    await websocket.send_text(json.dumps({
                        "type": "unknown_command",
                        "command": cmd,
                    }))

            except json.JSONDecodeError:
                await websocket.send_text(json.dumps({
                    "type": "error",
                    "error": "Invalid JSON",
                }))

            if debug_session.context.debug_events and not debug_session.context.debug_events.empty():
                try:
                    event = debug_session.context.debug_events.get_nowait()
                    await websocket.send_text(json.dumps(event, ensure_ascii=False))
                except asyncio.QueueEmpty:
                    pass

    except WebSocketDisconnect:
        logger.info(f"Debug client disconnected: {debug_session_id}")
    except Exception as e:
        logger.error(f"WebSocket debug error: {e}")


@router.websocket("/ws/chat/{app_id}")
async def websocket_chat(
    websocket: WebSocket,
    app_id: str,
    conversation_id: Optional[str] = Query(None),
    tenant_id: Optional[str] = Query(None),
    x_tenant_id: Optional[str] = None,
    db: Session = Depends(get_db_session),
):
    from apps.deployment.service import DeploymentService

    tid = tenant_id or x_tenant_id or "default_tenant"
    execution_id = f"chat_{asyncio.get_event_loop().time_ns()}"

    await websocket.accept()

    try:
        if not conversation_id:
            conv = DeploymentService.create_conversation(db, app_id, tid)
            conversation_id = conv.id
            await websocket.send_text(json.dumps({
                "type": "conversation_created",
                "conversation_id": conversation_id,
            }, ensure_ascii=False))

        while True:
            data = await websocket.receive_text()
            msg_data = json.loads(data)
            user_message = msg_data.get("message", "")
            extra_variables = msg_data.get("variables", {})

            await websocket.send_text(json.dumps({
                "type": "message_received",
                "role": "user",
                "content": user_message,
            }, ensure_ascii=False))

            result = await DeploymentService.send_message(
                db, app_id, conversation_id, user_message, tid,
                extra_variables=extra_variables,
                stream_callback=await create_stream_callback(f"chat_{conversation_id}"),
            )

            await websocket.send_text(json.dumps({
                "type": "message_completed",
                "message_id": result["message_id"],
                "role": "assistant",
                "content": result["content"],
                "tokens": result["tokens"],
                "latency_ms": result["latency_ms"],
            }, ensure_ascii=False))

    except WebSocketDisconnect:
        logger.info(f"Chat client disconnected: {conversation_id}")
    except Exception as e:
        logger.error(f"WebSocket chat error: {e}")
        try:
            await websocket.send_text(json.dumps({
                "type": "error",
                "error": str(e),
            }, ensure_ascii=False))
        except:
            pass
    finally:
        manager.disconnect(f"chat_{conversation_id}")
