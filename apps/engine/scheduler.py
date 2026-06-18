from typing import Dict, List, Optional, Set, Tuple
from collections import deque
import asyncio

from apps.core.utils import generate_id
from apps.core.logging_config import get_logger
from apps.workflow.contracts import NodeRegistry
from apps.workflow.schemas import WorkflowGraph, WorkflowNode
from apps.engine.context import ExecutionContext, DAGAnalyzer
from apps.engine.state import ExecutionState, NodeExecutionState, NodeState, ExecutionPhase

logger = get_logger("engine.scheduler")


class NodeScheduler:
    def __init__(self, graph: WorkflowGraph, context: ExecutionContext, execution_state: ExecutionState):
        self.graph = graph
        self.context = context
        self.execution_state = execution_state
        self._node_map: Dict[str, WorkflowNode] = {n.id: n for n in graph.nodes}
        self._reverse_adj = DAGAnalyzer.build_reverse_adjacency_list(
            [n.model_dump() for n in graph.nodes],
            [e.model_dump() for e in graph.edges]
        )
        self._forward_adj = DAGAnalyzer.build_adjacency_list(
            [n.model_dump() for n in graph.nodes],
            [e.model_dump() for e in graph.edges]
        )
        self._execution_order = DAGAnalyzer.topological_sort(
            [n.model_dump() for n in graph.nodes],
            [e.model_dump() for e in graph.edges]
        )
        self._edge_map: Dict[str, List[Dict]] = {}
        for edge in graph.edges:
            if edge.source not in self._edge_map:
                self._edge_map[edge.source] = []
            self._edge_map[edge.source].append(edge.model_dump())

    def initialize_node_states(self):
        for node in self.graph.nodes:
            node_state = NodeExecutionState(
                node_id=node.id,
                node_type=node.type,
                state=NodeState.PENDING,
                input_data={}
            )
            self.execution_state.node_states[node.id] = node_state
        self.execution_state.execution_order = self._execution_order

    def get_ready_nodes(self) -> List[str]:
        ready = []
        for node_id, node_state in self.execution_state.node_states.items():
            if node_state.state != NodeState.PENDING:
                continue

            deps = self._reverse_adj.get(node_id, [])
            all_deps_completed = all(
                self.execution_state.node_states[dep].is_finished()
                for dep in deps
                if dep in self.execution_state.node_states
            )

            if all_deps_completed and deps:
                all_deps_successful = all(
                    self.execution_state.node_states[dep].is_success()
                    or self.execution_state.node_states[dep].state == NodeState.SKIPPED
                    for dep in deps
                    if dep in self.execution_state.node_states
                )

                if all_deps_successful:
                    node_state.state = NodeState.READY
                    ready.append(node_id)
                else:
                    node_state.skip("dependency_failed")
            elif not deps:
                node_state.state = NodeState.READY
                ready.append(node_id)

        return ready

    def get_node(self, node_id: str) -> Optional[WorkflowNode]:
        return self._node_map.get(node_id)

    def get_node_dependencies(self, node_id: str) -> List[str]:
        return self._reverse_adj.get(node_id, [])

    def get_node_dependents(self, node_id: str) -> List[str]:
        return self._forward_adj.get(node_id, [])

    def get_outgoing_edges(self, node_id: str, handle: Optional[str] = None) -> List[Dict]:
        edges = self._edge_map.get(node_id, [])
        if handle:
            return [e for e in edges if e.get("sourceHandle") == handle]
        return edges

    def get_execution_order(self) -> List[str]:
        return self._execution_order


class WorkflowExecutor:
    def __init__(self, scheduler: NodeScheduler, context: ExecutionContext, execution_state: ExecutionState):
        self.scheduler = scheduler
        self.context = context
        self.execution_state = execution_state
        self._pause_event: Optional[asyncio.Event] = None
        self._cancel_requested = False

    async def execute(self) -> ExecutionState:
        self.execution_state.phase = ExecutionPhase.VALIDATING
        self._push_event("execution_started", self.execution_state.to_dict())

        try:
            self.scheduler.initialize_node_states()

            self.execution_state.phase = ExecutionPhase.EXECUTING

            while not self._is_execution_complete():
                if self._cancel_requested:
                    self._handle_cancellation()
                    break

                if self._pause_event and self._pause_event.is_set():
                    await self._pause_event.wait()
                    self._pause_event.clear()

                ready_nodes = self.scheduler.get_ready_nodes()
                if not ready_nodes:
                    if not self.execution_state.all_nodes_finished():
                        logger.warning("No ready nodes but execution not complete - checking for deadlock")
                    break

                await asyncio.gather(*[
                    self._execute_node(node_id)
                    for node_id in ready_nodes
                ])

            self.execution_state.phase = ExecutionPhase.FINALIZING
            self._finalize_execution()

            self.execution_state.phase = ExecutionPhase.COMPLETED
            self.execution_state.completed_at = self._now()
            self.execution_state.calculate_duration()
            self.execution_state.calculate_total_tokens()

            self._push_event("execution_completed", self.execution_state.to_dict())

        except Exception as e:
            logger.exception(f"Execution failed: {e}")
            self.execution_state.phase = ExecutionPhase.FAILED
            self.execution_state.error = {
                "code": "EXECUTION_ERROR",
                "message": str(e),
                "type": type(e).__name__
            }
            self.execution_state.completed_at = self._now()
            self.execution_state.calculate_duration()
            self._push_event("execution_failed", self.execution_state.to_dict())

        return self.execution_state

    async def _execute_node(self, node_id: str):
        node_state = self.execution_state.get_node_state(node_id)
        node = self.scheduler.get_node(node_id)

        if not node:
            node_state.fail({"code": "NODE_NOT_FOUND", "message": f"Node {node_id} not found in graph"})
            return

        try:
            node_class = NodeRegistry.get(node.type)
            node_instance = node_class()

            node_state.start()
            self._push_event("node_started", node_state.to_dict())

            inputs = self.context.resolve_inputs(node.data.inputs, node.data.inputs_mapping)
            node_state.input_data = inputs

            config = node.data.config

            self.context.push_stream_event("node_inputs", {
                "node_id": node_id,
                "inputs": inputs,
                "config": config
            })

            output = await node_instance.execute(
                context=self.context,
                node_state=node_state,
                inputs=inputs,
                config=config
            )

            if node.data.outputs_mapping:
                mapped_output = {}
                for output_key, target_var in node.data.outputs_mapping.items():
                    if output_key in output:
                        self.context.set_variable(target_var, output[output_key])
                        mapped_output[output_key] = output[output_key]
                output = {**output, "_mapped": mapped_output}

            node_state.complete(
                output_data=output,
                tokens_input=node_state.tokens_input,
                tokens_output=node_state.tokens_output
            )

            self.context.register_node_output(node_id, output)

            self._push_event("node_completed", node_state.to_dict())
            self.context.push_stream_event("node_output", {
                "node_id": node_id,
                "output": output
            })

        except Exception as e:
            logger.exception(f"Node {node_id} execution failed: {e}")
            error_dict = {
                "code": "NODE_EXECUTION_ERROR",
                "message": str(e),
                "type": type(e).__name__
            }
            node_state.fail(error_dict)
            self._push_event("node_failed", node_state.to_dict())
            self.context.push_stream_event("node_error", {
                "node_id": node_id,
                "error": error_dict
            })

    def _is_execution_complete(self) -> bool:
        return self.execution_state.is_complete() or self.execution_state.all_nodes_finished()

    def _handle_cancellation(self):
        for node_state in self.execution_state.node_states.values():
            if not node_state.is_finished():
                node_state.fail({"code": "CANCELLED", "message": "Execution cancelled by user"})
        self.execution_state.phase = ExecutionPhase.FAILED
        self.execution_state.error = {"code": "CANCELLED", "message": "Execution cancelled"}

    def _finalize_execution(self):
        exit_nodes = DAGAnalyzer.find_exit_nodes(
            [n.model_dump() for n in self.scheduler.graph.nodes],
            [e.model_dump() for e in self.scheduler.graph.edges]
        )

        if exit_nodes:
            main_exit = exit_nodes[0]
            exit_state = self.execution_state.node_states.get(main_exit)
            if exit_state and exit_state.is_success():
                self.execution_state.output_data = exit_state.output_data

        if not self.execution_state.all_nodes_success():
            failed_nodes = [
                nid for nid, state in self.execution_state.node_states.items()
                if state.state == NodeState.FAILED
            ]
            if failed_nodes:
                raise Exception(f"Nodes failed: {', '.join(failed_nodes)}")

    def _push_event(self, event_type: str, data: Dict):
        if self.context.debug_mode or self.context.stream:
            self.context.push_stream_event(event_type, data)

    def _now(self):
        from apps.core.utils import utc_now
        return utc_now()

    def request_cancel(self):
        self._cancel_requested = True

    def set_pause_event(self, event: asyncio.Event):
        self._pause_event = event


class WorkflowRunner:
    @staticmethod
    async def run_workflow(
        graph: WorkflowGraph,
        context: ExecutionContext,
        execution_state: ExecutionState
    ) -> ExecutionState:
        scheduler = NodeScheduler(graph, context, execution_state)
        executor = WorkflowExecutor(scheduler, context, execution_state)

        context.execution_state = execution_state

        return await executor.execute()

    @staticmethod
    def create_execution_state(
        workflow_id: str,
        version_id: str,
        input_data: Dict
    ) -> ExecutionState:
        return ExecutionState(
            execution_id=generate_id("exe_"),
            workflow_id=workflow_id,
            version_id=version_id,
            input_data=input_data
        )
