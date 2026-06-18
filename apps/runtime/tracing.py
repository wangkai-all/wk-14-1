from typing import Any, Dict, List, Optional
from enum import Enum
from dataclasses import dataclass, field
from datetime import datetime
import json
import uuid

from apps.core.logging_config import get_logger

logger = get_logger("runtime.tracing")


class SpanStatus(str, Enum):
    UNSET = "unset"
    OK = "ok"
    ERROR = "error"


class SpanKind(str, Enum):
    INTERNAL = "internal"
    NODE = "node"
    TOOL = "tool"
    LLM = "llm"
    HTTP = "http"
    DB = "db"


@dataclass
class TraceSpan:
    trace_id: str
    span_id: str
    parent_span_id: Optional[str]
    name: str
    kind: SpanKind
    status: SpanStatus = SpanStatus.UNSET
    start_time: datetime = field(default_factory=datetime.utcnow)
    end_time: Optional[datetime] = None
    duration_ms: int = 0
    attributes: Dict[str, Any] = field(default_factory=dict)
    events: List[Dict[str, Any]] = field(default_factory=list)
    error_message: Optional[str] = None

    def set_attribute(self, key: str, value: Any) -> None:
        self.attributes[key] = value

    def add_event(self, name: str, attributes: Optional[Dict[str, Any]] = None) -> None:
        self.events.append({
            "name": name,
            "timestamp": datetime.utcnow().isoformat(),
            "attributes": attributes or {},
        })

    def set_status(self, status: SpanStatus, error_message: Optional[str] = None) -> None:
        self.status = status
        self.error_message = error_message

    def end(self) -> None:
        self.end_time = datetime.utcnow()
        self.duration_ms = int((self.end_time - self.start_time).total_seconds() * 1000)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "trace_id": self.trace_id,
            "span_id": self.span_id,
            "parent_span_id": self.parent_span_id,
            "name": self.name,
            "kind": self.kind.value,
            "status": self.status.value,
            "start_time": self.start_time.isoformat(),
            "end_time": self.end_time.isoformat() if self.end_time else None,
            "duration_ms": self.duration_ms,
            "attributes": self.attributes,
            "events": self.events,
            "error_message": self.error_message,
        }


class ExecutionTracer:
    def __init__(self, execution_id: str, tenant_id: str = "default", app_id: Optional[str] = None):
        self.execution_id = execution_id
        self.tenant_id = tenant_id
        self.app_id = app_id
        self.trace_id = f"trace_{execution_id}"
        self._spans: Dict[str, TraceSpan] = {}
        self._active_spans: List[TraceSpan] = []
        self._root_span: Optional[TraceSpan] = None

    def start_span(
        self,
        name: str,
        kind: SpanKind = SpanKind.INTERNAL,
        parent_span_id: Optional[str] = None,
        attributes: Optional[Dict[str, Any]] = None,
    ) -> TraceSpan:
        span_id = str(uuid.uuid4())[:8]

        if parent_span_id is None and self._active_spans:
            parent_span_id = self._active_spans[-1].span_id

        span = TraceSpan(
            trace_id=self.trace_id,
            span_id=span_id,
            parent_span_id=parent_span_id,
            name=name,
            kind=kind,
            attributes=attributes or {},
        )

        self._spans[span_id] = span
        self._active_spans.append(span)

        if parent_span_id is None and self._root_span is None:
            self._root_span = span

        return span

    def end_span(self, span_id: str, status: SpanStatus = SpanStatus.OK, error_message: Optional[str] = None) -> None:
        span = self._spans.get(span_id)
        if not span:
            logger.warning(f"Span {span_id} not found")
            return

        span.set_status(status, error_message)
        span.end()

        if self._active_spans and self._active_spans[-1].span_id == span_id:
            self._active_spans.pop()

    def add_event_to_span(self, span_id: str, name: str, attributes: Optional[Dict[str, Any]] = None) -> None:
        span = self._spans.get(span_id)
        if span:
            span.add_event(name, attributes)

    def set_span_attribute(self, span_id: str, key: str, value: Any) -> None:
        span = self._spans.get(span_id)
        if span:
            span.set_attribute(key, value)

    def get_span(self, span_id: str) -> Optional[TraceSpan]:
        return self._spans.get(span_id)

    def get_spans(self) -> List[TraceSpan]:
        return list(self._spans.values())

    def get_root_span(self) -> Optional[TraceSpan]:
        return self._root_span

    def to_dict(self) -> Dict[str, Any]:
        return {
            "trace_id": self.trace_id,
            "execution_id": self.execution_id,
            "tenant_id": self.tenant_id,
            "app_id": self.app_id,
            "span_count": len(self._spans),
            "spans": [span.to_dict() for span in self._spans.values()],
            "total_duration_ms": self._root_span.duration_ms if self._root_span else 0,
        }

    def export_json(self) -> str:
        return json.dumps(self.to_dict(), ensure_ascii=False, indent=2)

    def get_summary(self) -> Dict[str, Any]:
        total_duration = self._root_span.duration_ms if self._root_span else 0

        span_stats = {}
        for span in self._spans.values():
            kind = span.kind.value
            if kind not in span_stats:
                span_stats[kind] = {
                    "count": 0,
                    "total_duration_ms": 0,
                    "avg_duration_ms": 0,
                    "errors": 0,
                }
            span_stats[kind]["count"] += 1
            span_stats[kind]["total_duration_ms"] += span.duration_ms
            if span.status == SpanStatus.ERROR:
                span_stats[kind]["errors"] += 1

        for kind in span_stats:
            if span_stats[kind]["count"] > 0:
                span_stats[kind]["avg_duration_ms"] = int(
                    span_stats[kind]["total_duration_ms"] / span_stats[kind]["count"]
                )

        return {
            "trace_id": self.trace_id,
            "execution_id": self.execution_id,
            "total_duration_ms": total_duration,
            "span_count": len(self._spans),
            "node_count": span_stats.get("node", {}).get("count", 0),
            "llm_count": span_stats.get("llm", {}).get("count", 0),
            "tool_count": span_stats.get("tool", {}).get("count", 0),
            "error_count": sum(s["errors"] for s in span_stats.values()),
            "span_stats": span_stats,
        }
