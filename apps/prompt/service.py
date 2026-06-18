from typing import Any, Dict, List, Optional
from sqlalchemy.orm import Session
from sqlalchemy import and_

from apps.core.utils import generate_id, extract_template_variables, render_template
from apps.prompt.models import PromptTemplate, FewShotExample, MessageTemplate
from apps.core.logging_config import get_logger

logger = get_logger("prompt.service")


class PromptService:
    @staticmethod
    def create_template(
        db: Session,
        name: str,
        content: str,
        tenant_id: str,
        description: Optional[str] = None,
        template_type: str = "text",
        system_prompt: Optional[str] = None,
        few_shot_examples: Optional[List[Dict]] = None,
        category: Optional[str] = None,
        app_id: Optional[str] = None,
    ) -> PromptTemplate:
        variables = extract_template_variables(content)
        if system_prompt:
            variables.extend(extract_template_variables(system_prompt))
        variables = list(set(variables))

        template = PromptTemplate(
            id=generate_id("pt_"),
            name=name,
            description=description,
            template_type=template_type,
            content=content,
            system_prompt=system_prompt,
            variables=[{"name": v, "type": "string"} for v in variables],
            few_shot_examples=few_shot_examples or [],
            category=category,
            version="1.0",
            tenant_id=tenant_id,
            app_id=app_id,
            config={},
            metadata_={}
        )
        db.add(template)
        db.commit()
        db.refresh(template)
        return template

    @staticmethod
    def get_template(db: Session, template_id: str, tenant_id: str) -> Optional[PromptTemplate]:
        return db.query(PromptTemplate).filter(
            and_(
                PromptTemplate.id == template_id,
                PromptTemplate.tenant_id == tenant_id,
                PromptTemplate.is_deleted == 0
            )
        ).first()

    @staticmethod
    def list_templates(
        db: Session,
        tenant_id: str,
        category: Optional[str] = None,
        template_type: Optional[str] = None,
        skip: int = 0,
        limit: int = 100
    ) -> tuple[List[PromptTemplate], int]:
        query = db.query(PromptTemplate).filter(
            and_(
                PromptTemplate.tenant_id == tenant_id,
                PromptTemplate.is_deleted == 0
            )
        )
        if category:
            query = query.filter(PromptTemplate.category == category)
        if template_type:
            query = query.filter(PromptTemplate.template_type == template_type)

        total = query.count()
        items = query.order_by(PromptTemplate.updated_at.desc()).offset(skip).limit(limit).all()
        return items, total

    @staticmethod
    def render_template(
        db: Session,
        template_id: str,
        tenant_id: str,
        variables: Dict[str, Any]
    ) -> Dict[str, Any]:
        template = PromptService.get_template(db, template_id, tenant_id)
        if not template:
            raise Exception(f"Template {template_id} not found")

        rendered_content = render_template(template.content, variables)

        messages = []
        if template.system_prompt:
            rendered_system = render_template(template.system_prompt, variables)
            messages.append({"role": "system", "content": rendered_system})

        for example in template.few_shot_examples:
            if "user" in example:
                user_rendered = render_template(example["user"], variables)
                messages.append({"role": "user", "content": user_rendered})
            if "assistant" in example:
                ass_rendered = render_template(example["assistant"], variables)
                messages.append({"role": "assistant", "content": ass_rendered})

        if template.template_type == "messages":
            messages.append({"role": "user", "content": rendered_content})
        else:
            messages = [{"role": "user", "content": rendered_content}]

        return {
            "prompt": rendered_content,
            "messages": messages,
            "variables_used": extract_template_variables(template.content)
        }

    @staticmethod
    def create_few_shot_example(
        db: Session,
        title: str,
        user_message: str,
        assistant_message: str,
        tenant_id: str,
        template_id: Optional[str] = None,
        metadata: Optional[Dict] = None
    ) -> FewShotExample:
        example = FewShotExample(
            id=generate_id("fse_"),
            template_id=template_id,
            title=title,
            user_message=user_message,
            assistant_message=assistant_message,
            tenant_id=tenant_id,
            metadata_=metadata or {},
            config={}
        )
        db.add(example)
        db.commit()
        db.refresh(example)
        return example

    @staticmethod
    def build_messages(
        system_prompt: Optional[str] = None,
        few_shots: Optional[List[Dict]] = None,
        user_prompt: Optional[str] = None,
        variables: Optional[Dict[str, Any]] = None
    ) -> List[Dict[str, str]]:
        variables = variables or {}
        messages = []

        if system_prompt:
            rendered = render_template(system_prompt, variables)
            messages.append({"role": "system", "content": rendered})

        for shot in few_shots or []:
            if "user" in shot:
                user_rendered = render_template(shot["user"], variables)
                messages.append({"role": "user", "content": user_rendered})
            if "assistant" in shot:
                ass_rendered = render_template(shot["assistant"], variables)
                messages.append({"role": "assistant", "content": ass_rendered})

        if user_prompt:
            rendered = render_template(user_prompt, variables)
            messages.append({"role": "user", "content": rendered})

        return messages

    @staticmethod
    def validate_template(content: str) -> Dict[str, Any]:
        variables = extract_template_variables(content)
        return {
            "valid": True,
            "variables": variables,
            "variable_count": len(variables)
        }
