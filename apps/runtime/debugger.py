from typing import Any, Dict, List, Optional, Callable
from enum import Enum
from dataclasses import dataclass, field
from datetime import datetime
import asyncio

from apps.core.logging_config import get_logger
from apps.engine.context import ExecutionContext
from apps.engine.state import ExecutionState, NodeExecutionState

logger = get_logger("runtime.debugger")


class DebugCommand(str, Enum):
    CONTINUE = "continue"
    STEP_OVER = "step_over"
    STEP_INTO = "step_into"
    PAUSE = "pause"
    STOP = "stop"
    INSPECT = "inspect"


class BreakpointType(str, Enum):
    NODE_ENTRY = "node_entry"
    NODE_EXIT = "node_exit"
    ERROR = "error"
    CONDITION = "condition"


@dataclass
class Breakpoint:
    id: str
    node_id: Optional[str] = None
    bp_type: BreakpointType = BreakpointType.NODE_ENTRY
    condition: Optional[str] = None
    enabled: bool = True
    created_at: datetime = field(default_factory=datetime.utcnow)


@dataclass
class DebugSession:
    id: str
    execution_id: str
    context: ExecutionContext
    state: ExecutionState
    breakpoints: List[Breakpoint] = field(default_factory=list)
    is_paused: bool = False
    paused_at_node: Optional[str] = None
    command_queue: asyncio.Queue = field(default_factory=asyncio.Queue)
    created_at: datetime = field(default_factory=datetime.utcnow)

    def add_breakpoint(self, bp: Breakpoint) -> None:
        self.breakpoints.append(bp)

    def remove_breakpoint(self, bp_id: str) -> bool:
        for i, bp in enumerate(self.breakpoints):
            if bp.id == bp_id:
                del self.breakpoints[i]
                return True
        return False

    def should_break(self, node_id: str, bp_type: BreakpointType, state: NodeExecutionState) -> bool:
        for bp in self.breakpoints:
            if not bp.enabled:
                continue
            if bp.bp_type != bp_type:
                continue
            if bp.node_id and bp.node_id != node_id:
                continue
            if bp.condition:
                try:
                    ctx = {"inputs": state.inputs, "outputs": state.outputs}
                    if not eval(bp.condition, {"__builtins__": {}}, ctx):
                        continue
                except:
                    continue
            return True
        return False

    async def wait_for_command(self) -> DebugCommand:
        cmd = await self.command_queue.get()
        return DebugCommand(cmd)

    def send_command(self, cmd: DebugCommand) -> None:
        self.command_queue.put_nowait(cmd.value)


class WorkflowDebugger:
    def __init__(self):
        self._sessions: Dict[str, DebugSession] = {}

    def create_session(
        self,
        execution_id: str,
        context: ExecutionContext,
        state: ExecutionState,
    ) -> DebugSession:
        session = DebugSession(
            id=f"debug_{execution_id}",
            execution_id=execution_id,
            context=context,
            state=state,
        )
        self._sessions[session.id] = session
        logger.info(f"Debug session created: {session.id}")
        return session

    def get_session(self, session_id: str) -> Optional[DebugSession]:
        return self._sessions.get(session_id)

    def close_session(self, session_id: str) -> None:
        if session_id in self._sessions:
            del self._sessions[session_id]
            logger.info(f"Debug session closed: {session_id}")

    async def on_node_start(
        self,
        session: DebugSession,
        node_id: str,
        node_state: NodeExecutionState,
    ) -> None:
        if session.should_break(node_id, BreakpointType.NODE_ENTRY, node_state):
            session.is_paused = True
            session.paused_at_node = node_id
            logger.info(f"Execution paused at node entry: {node_id}")

            await self._emit_event(session, {
                "type": "breakpoint_hit",
                "node_id": node_id,
                "breakpoint_type": BreakpointType.NODE_ENTRY.value,
                "inputs": node_state.inputs,
            })

            await self._handle_pause(session, node_id)

    async def on_node_end(
        self,
        session: DebugSession,
        node_id: str,
        node_state: NodeExecutionState,
    ) -> None:
        if session.should_break(node_id, BreakpointType.NODE_EXIT, node_state):
            session.is_paused = True
            session.paused_at_node = node_id
            logger.info(f"Execution paused at node exit: {node_id}")

            await self._emit_event(session, {
                "type": "breakpoint_hit",
                "node_id": node_id,
                "breakpoint_type": BreakpointType.NODE_EXIT.value,
                "outputs": node_state.outputs,
                "duration_ms": node_state.duration_ms,
            })

            await self._handle_pause(session, node_id)

    async def on_node_error(
        self,
        session: DebugSession,
        node_id: str,
        node_state: NodeExecutionState,
        error: Exception,
    ) -> None:
        if session.should_break(node_id, BreakpointType.ERROR, node_state):
            session.is_paused = True
            session.paused_at_node = node_id
            logger.info(f"Execution paused on error at node: {node_id}")

            await self._emit_event(session, {
                "type": "breakpoint_hit",
                "node_id": node_id,
                "breakpoint_type": BreakpointType.ERROR.value,
                "error": str(error),
                "inputs": node_state.inputs,
            })

            await self._handle_pause(session, node_id)

    async def _handle_pause(self, session: DebugSession, node_id: str) -> None:
        while session.is_paused:
            cmd = await session.wait_for_command()

            if cmd == DebugCommand.CONTINUE:
                session.is_paused = False
                session.paused_at_node = None
                await self._emit_event(session, {
                    "type": "execution_resumed",
                    "node_id": node_id,
                })
                break

            elif cmd == DebugCommand.STEP_OVER:
                session.is_paused = False
                session.paused_at_node = None
                break

            elif cmd == DebugCommand.STOP:
                session.is_paused = False
                session.paused_at_node = None
                session.state.status = "cancelled"
                await self._emit_event(session, {
                    "type": "execution_stopped",
                    "node_id": node_id,
                })
                break

            elif cmd == DebugCommand.INSPECT:
                variables = session.context.variables.dump()
                node_states = {
                    nid: {
                        "status": ns.status.value,
                        "inputs": ns.inputs,
                        "outputs": ns.outputs,
                        "duration_ms": ns.duration_ms,
                        "tokens": ns.tokens_used,
                    }
                    for nid, ns in session.state.node_states.items()
                }
                await self._emit_event(session, {
                    "type": "inspect_result",
                    "variables": variables,
                    "node_states": node_states,
                    "current_node": node_id,
                })

            else:
                await self._emit_event(session, {
                    "type": "unknown_command",
                    "command": cmd.value,
                })

    async def _emit_event(self, session: DebugSession, event: Dict[str, Any]) -> None:
        if session.context.debug_events:
            try:
                await session.context.debug_events.put(event)
            except Exception as e:
                logger.error(f"Failed to emit debug event: {e}")
