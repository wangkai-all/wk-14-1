from typing import Any, Dict, List, Optional
from sqlalchemy.orm import Session
from sqlalchemy import and_, desc
import time

from apps.core.utils import generate_id, render_template, deep_merge
from apps.deployment.models import PublishedApp, Conversation, Message, AppVersion
from apps.workflow.crud import WorkflowCRUD
from apps.workflow.models import WorkflowExecution
from apps.engine.executor import WorkflowExecutionService
from apps.engine.context import ExecutionContext, VariableStore, VariableScope
from apps.core.config import get_settings
from apps.core.logging_config import get_logger

settings = get_settings()
logger = get_logger("deployment.service")


class ConversationMemory:
    def __init__(self, max_messages: int = 10):
        self.max_messages = max_messages
        self._messages: List[Dict[str, Any]] = []

    def add_message(self, role: str, content: str, **kwargs) -> None:
        self._messages.append({
            "role": role,
            "content": content,
            **kwargs
        })
        if len(self._messages) > self.max_messages * 2:
            self._messages = self._messages[-self.max_messages * 2:]

    def get_history(self, limit: Optional[int] = None) -> List[Dict[str, str]]:
        msgs = self._messages
        if limit:
            msgs = msgs[-limit * 2:]
        return [{"role": m["role"], "content": m["content"]} for m in msgs]

    def to_list(self) -> List[Dict[str, Any]]:
        return list(self._messages)

    def clear(self) -> None:
        self._messages = []


class DeploymentService:
    @staticmethod
    def publish_app(
        db: Session,
        workflow_id: str,
        workflow_version_id: str,
        name: str,
        tenant_id: str,
        app_type: str = "chat",
        description: Optional[str] = None,
        entry_node_id: Optional[str] = None,
        system_prompt: Optional[str] = None,
        opening_message: Optional[str] = None,
        memory_enabled: bool = True,
        memory_window: int = 10,
        variables: Optional[Dict] = None,
        app_id: Optional[str] = None,
    ) -> PublishedApp:
        workflow_crud = WorkflowCRUD(db)
        wf = workflow_crud.get_workflow(workflow_id, tenant_id)
        if not wf:
            raise Exception(f"Workflow {workflow_id} not found")

        version = workflow_crud.get_version(workflow_version_id, tenant_id)
        if not version:
            raise Exception(f"Workflow version {workflow_version_id} not found")

        app = PublishedApp(
            id=generate_id("app_"),
            name=name,
            description=description,
            app_type=app_type,
            workflow_id=workflow_id,
            workflow_version_id=workflow_version_id,
            entry_node_id=entry_node_id,
            system_prompt=system_prompt,
            opening_message=opening_message,
            memory_enabled=1 if memory_enabled else 0,
            memory_window=memory_window,
            variables=variables or {},
            version="1.0",
            publish_status="published",
            api_key=generate_id("sk-") if app_type == "api" else None,
            tenant_id=tenant_id,
            app_id=app_id,
            config={},
            metadata_={}
        )
        db.add(app)
        db.commit()
        db.refresh(app)

        app_version = AppVersion(
            id=generate_id("av_"),
            app_id=app.id,
            version=app.version,
            workflow_version_id=workflow_version_id,
            change_log="Initial publish",
            is_active=1,
            deploy_time=int(time.time()),
            tenant_id=tenant_id,
            config={},
            metadata_={}
        )
        db.add(app_version)
        db.commit()

        return app

    @staticmethod
    def get_app(db: Session, app_id: str, tenant_id: str) -> Optional[PublishedApp]:
        return db.query(PublishedApp).filter(
            and_(
                PublishedApp.id == app_id,
                PublishedApp.tenant_id == tenant_id,
                PublishedApp.is_deleted == 0
            )
        ).first()

    @staticmethod
    def create_conversation(
        db: Session,
        app_id: str,
        tenant_id: str,
        user_id: Optional[str] = None,
        title: Optional[str] = None,
    ) -> Conversation:
        app = DeploymentService.get_app(db, app_id, tenant_id)
        if not app:
            raise Exception(f"App {app_id} not found")

        conv = Conversation(
            id=generate_id("conv_"),
            app_id=app_id,
            title=title or f"对话 {time.strftime('%Y-%m-%d %H:%M')}",
            user_id=user_id,
            tenant_id=tenant_id,
            config={},
            metadata_={}
        )
        db.add(conv)
        app.total_conversations = (app.total_conversations or 0) + 1
        db.commit()
        db.refresh(conv)
        return conv

    @staticmethod
    def get_conversation(db: Session, conv_id: str, tenant_id: str) -> Optional[Conversation]:
        return db.query(Conversation).filter(
            and_(
                Conversation.id == conv_id,
                Conversation.tenant_id == tenant_id,
                Conversation.is_deleted == 0
            )
        ).first()

    @staticmethod
    def get_conversation_messages(
        db: Session,
        conv_id: str,
        limit: int = 50,
        before_id: Optional[str] = None,
    ) -> List[Message]:
        query = db.query(Message).filter(
            and_(
                Message.conversation_id == conv_id,
                Message.is_deleted == 0
            )
        )
        if before_id:
            before_msg = db.query(Message).filter(Message.id == before_id).first()
            if before_msg:
                query = query.filter(Message.created_at < before_msg.created_at)

        return query.order_by(desc(Message.created_at)).limit(limit).all()[::-1]

    @staticmethod
    def build_memory(
        db: Session,
        conv_id: str,
        memory_window: int = 10,
    ) -> ConversationMemory:
        messages = DeploymentService.get_conversation_messages(db, conv_id, limit=memory_window * 2)
        memory = ConversationMemory(max_messages=memory_window)
        for msg in messages:
            memory.add_message(msg.role, msg.content)
        return memory

    @staticmethod
    async def send_message(
        db: Session,
        app_id: str,
        conv_id: str,
        user_message: str,
        tenant_id: str,
        stream_callback: Optional[callable] = None,
        user_id: Optional[str] = None,
        extra_variables: Optional[Dict] = None,
    ) -> Dict[str, Any]:
        app = DeploymentService.get_app(db, app_id, tenant_id)
        if not app:
            raise Exception(f"App {app_id} not found")

        conv = DeploymentService.get_conversation(db, conv_id, tenant_id)
        if not conv:
            raise Exception(f"Conversation {conv_id} not found")

        user_msg = Message(
            id=generate_id("msg_"),
            conversation_id=conv_id,
            app_id=app_id,
            role="user",
            content=user_message,
            tenant_id=tenant_id,
            config={},
            metadata_={}
        )
        db.add(user_msg)
        conv.message_count = (conv.message_count or 0) + 1
        app.total_messages = (app.total_messages or 0) + 1
        db.flush()

        memory = None
        history = []
        if app.memory_enabled:
            memory = DeploymentService.build_memory(db, conv_id, app.memory_window)
            memory.add_message("user", user_message)
            history = memory.get_history()

        variables = deep_merge(app.variables or {}, extra_variables or {})
        variables["user_input"] = user_message
        variables["conversation_id"] = conv_id
        variables["app_id"] = app_id

        workflow_crud = WorkflowCRUD(db)
        version = workflow_crud.get_version(app.workflow_version_id, tenant_id)
        if not version:
            raise Exception(f"Workflow version not found")

        entry_node_id = app.entry_node_id
        if not entry_node_id:
            dag = version.graph
            if dag and dag.get("nodes"):
                input_nodes = [n for n in dag["nodes"] if n.get("type") == "variable_assignment"]
                if input_nodes:
                    entry_node_id = input_nodes[0]["id"]

        exec_service = WorkflowExecutionService(db)
        execution = await exec_service.execute(
            workflow_id=app.workflow_id,
            version_id=app.workflow_version_id,
            tenant_id=tenant_id,
            variables=variables,
            user_id=user_id,
            app_id=app_id,
            entry_node_id=entry_node_id,
            stream_callback=stream_callback,
            conversation_memory=memory,
        )

        assistant_content = ""
        token_usage = execution.get("token_usage", {})
        total_tokens = token_usage.get("total", 0)

        if execution.get("final_output"):
            output = execution["final_output"]
            if isinstance(output, str):
                assistant_content = output
            elif isinstance(output, dict):
                for v in output.values():
                    if isinstance(v, str) and len(v) > len(assistant_content):
                        assistant_content = v
                    elif isinstance(v, dict) and "content" in v:
                        assistant_content = str(v["content"])

        if not assistant_content and execution.get("node_outputs"):
            for nid, out in execution["node_outputs"].items():
                if isinstance(out, dict) and "content" in out:
                    assistant_content = str(out["content"])
                elif isinstance(out, str) and len(out) > len(assistant_content):
                    assistant_content = out

        start_time = execution.get("start_time", 0)
        end_time = execution.get("end_time", 0)
        latency_ms = int((end_time - start_time) * 1000) if start_time and end_time else 0

        assistant_msg = Message(
            id=generate_id("msg_"),
            conversation_id=conv_id,
            app_id=app_id,
            role="assistant",
            content=assistant_content,
            execution_id=execution.get("execution_id"),
            tokens_used=total_tokens,
            token_details=token_usage,
            latency_ms=latency_ms,
            tenant_id=tenant_id,
            config={},
            metadata_={}
        )
        db.add(assistant_msg)
        conv.message_count = (conv.message_count or 0) + 1
        conv.tokens_used = (conv.tokens_used or 0) + total_tokens
        app.total_messages = (app.total_messages or 0) + 1
        db.commit()

        return {
            "message_id": assistant_msg.id,
            "content": assistant_content,
            "role": "assistant",
            "execution_id": execution.get("execution_id"),
            "tokens": total_tokens,
            "latency_ms": latency_ms,
            "node_outputs": execution.get("node_outputs", {}),
        }

    @staticmethod
    def list_conversations(
        db: Session,
        app_id: str,
        tenant_id: str,
        user_id: Optional[str] = None,
        skip: int = 0,
        limit: int = 50,
    ) -> tuple[List[Conversation], int]:
        query = db.query(Conversation).filter(
            and_(
                Conversation.app_id == app_id,
                Conversation.tenant_id == tenant_id,
                Conversation.is_deleted == 0
            )
        )
        if user_id:
            query = query.filter(Conversation.user_id == user_id)

        total = query.count()
        items = query.order_by(desc(Conversation.updated_at)).offset(skip).limit(limit).all()
        return items, total

    @staticmethod
    def update_conversation_title(
        db: Session,
        conv_id: str,
        title: str,
        tenant_id: str,
    ) -> Optional[Conversation]:
        conv = DeploymentService.get_conversation(db, conv_id, tenant_id)
        if conv:
            conv.title = title
            db.commit()
            db.refresh(conv)
        return conv
