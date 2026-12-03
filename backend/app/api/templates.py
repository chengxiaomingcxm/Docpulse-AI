"""文档提取模板管理接口（CRUD）。"""

import uuid
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import Template
from app.schemas import TemplateCreate, TemplateOut, TemplateUpdate


router = APIRouter(prefix="/api/templates", tags=["提取模板"])


@router.get("", response_model=list[TemplateOut])
def list_templates(db: Session = Depends(get_db)) -> list[Template]:
    """获取所有可用提取模板（内置模板置顶）。"""
    stmt = select(Template).order_by(Template.is_builtin.desc(), Template.created_at.asc())
    return list(db.scalars(stmt).all())


@router.get("/{template_id}", response_model=TemplateOut)
def get_template(template_id: str, db: Session = Depends(get_db)) -> Template:
    """获取单个模板详情。"""
    template = db.get(Template, template_id)
    if not template:
        raise HTTPException(status_code=404, detail="模板不存在")
    return template


@router.post("", response_model=TemplateOut, status_code=status.HTTP_201_CREATED)
def create_template(payload: TemplateCreate, db: Session = Depends(get_db)) -> Template:
    """新建自定义字段提取模板。"""
    template = Template(
        id=f"tpl_{uuid.uuid4().hex[:10]}",
        name=payload.name.strip(),
        category=payload.category.strip() or "custom",
        description=payload.description.strip(),
        fields_schema=[f.model_dump() for f in payload.fields_schema],
        validation_rules=payload.validation_rules,
        system_prompt=payload.system_prompt.strip(),
        is_builtin=False,
    )
    db.add(template)
    db.commit()
    db.refresh(template)
    return template


@router.put("/{template_id}", response_model=TemplateOut)
def update_template(
    template_id: str, payload: TemplateUpdate, db: Session = Depends(get_db)
) -> Template:
    """更新模板定义。"""
    template = db.get(Template, template_id)
    if not template:
        raise HTTPException(status_code=404, detail="模板不存在")

    if payload.name is not None:
        template.name = payload.name.strip()
    if payload.category is not None:
        template.category = payload.category.strip()
    if payload.description is not None:
        template.description = payload.description.strip()
    if payload.fields_schema is not None:
        template.fields_schema = [f.model_dump() for f in payload.fields_schema]
    if payload.validation_rules is not None:
        template.validation_rules = payload.validation_rules
    if payload.system_prompt is not None:
        template.system_prompt = payload.system_prompt.strip()

    db.commit()
    db.refresh(template)
    return template


@router.delete("/{template_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_template(template_id: str, db: Session = Depends(get_db)) -> None:
    """删除自定义模板（内置模板受保护不可删除）。"""
    template = db.get(Template, template_id)
    if not template:
        raise HTTPException(status_code=404, detail="模板不存在")
    if template.is_builtin:
        raise HTTPException(status_code=400, detail="内置演示模板不可删除")

    db.delete(template)
    db.commit()
