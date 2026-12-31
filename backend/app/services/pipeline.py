"""统一的文档解析、自动分类路由、结构化提取与落库流水线。"""

from __future__ import annotations

import copy
import re
import uuid
from collections.abc import Callable
from pathlib import Path
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Document, Extraction, Template
from app.services.classifier import classify_document_template
from app.services.extractor import LOW_CONFIDENCE_THRESHOLD, extract_document_fields
from app.services.pdf_parser import parse_and_render_document
from app.services.runtime_byok import RuntimeBYOK

StageCallback = Callable[[str, int, str], None]


def safe_error(exc: Exception) -> str:
    """对异常文本做密钥与敏感凭据脱敏，避免泄露到数据库或接口响应。"""
    text = re.sub(r"(?i)bearer\s+[^\s,\x22']+", "Bearer ***", str(exc))
    text = re.sub(
        r"(?i)(bearer\s+|(?:api[_-]?key|key|token|authorization)[\x22' ]*[:=]\s*[\x22']*)[^&\s\x22',]+",
        r"\1***",
        text,
    )
    return re.sub(r"(?:sk-|AIza)[\w-]{12,}", "***", text)[:1500]


def create_or_update_extraction(
    db: Session,
    doc: Document,
    ai_fields: list[dict[str, Any]],
) -> Extraction:
    """将提取字段持久化为 Extraction 记录（重置人工 Diff 状态）。"""
    low_conf = sum(
        1 for f in ai_fields if float(f.get("confidence", 1.0)) < LOW_CONFIDENCE_THRESHOLD
    )
    reviewed_copy = copy.deepcopy(ai_fields)

    ext = doc.extraction
    if ext is None:
        ext = Extraction(
            id=f"ext_{uuid.uuid4().hex}",
            document_id=doc.id,
            ai_fields=ai_fields,
            reviewed_fields=reviewed_copy,
            diff_records=[],
            total_fields=len(ai_fields),
            modified_fields_count=0,
            low_confidence_count=low_conf,
            accuracy_score=1.0,
            reviewer_note="",
        )
        db.add(ext)
    else:
        ext.ai_fields = ai_fields
        ext.reviewed_fields = reviewed_copy
        ext.diff_records = []
        ext.total_fields = len(ai_fields)
        ext.modified_fields_count = 0
        ext.low_confidence_count = low_conf
        ext.accuracy_score = 1.0

    return ext


def run_extraction_pipeline(
    db: Session,
    doc: Document,
    file_path: Path,
    *,
    template: Template | None = None,
    auto_classify: bool = False,
    provider: str = "auto",
    runtime_byok: RuntimeBYOK | None = None,
    demo_sample_key: str | None = None,
    lang: str = "zh",
    clear_reviewed_at: bool = False,
    commit_intermediate: bool = False,
    on_stage: StageCallback | None = None,
) -> Document:
    """执行完整的 render -> classify -> extract -> 写指标 -> extraction 落库流水线。

    同步上传、异步后台任务、内置商业样本加载与重新提取 4 条链路均复用本函数；
    失败时自动将文档状态置为 failed 并写入脱敏错误信息，再将异常抛给调用方决定响应方式。
    """
    doc_id = doc.id

    def notify(stage: str, progress: int, detail: str) -> None:
        if on_stage is not None:
            on_stage(stage, progress, detail)

    try:
        notify("rendering", 20, "Rendering high-DPI pages & text layer")
        parsed = parse_and_render_document(doc_id, file_path, doc.content_type)
        doc.page_count = parsed.page_count
        doc.pages_meta = parsed.pages_meta
        if commit_intermediate:
            db.commit()

        target_template = template or db.get(Template, doc.template_id)

        if auto_classify:
            notify("classifying", 45, "Auto-classifying document & routing template")
            all_templates = list(
                db.scalars(
                    select(Template).order_by(Template.is_builtin.desc(), Template.created_at.asc())
                ).all()
            )
            if all_templates:
                cls_res = classify_document_template(
                    parsed=parsed,
                    templates=all_templates,
                    filename=doc.filename,
                    provider=provider,
                    runtime_byok=runtime_byok,
                )
                routed_tpl = next(
                    (t for t in all_templates if t.id == cls_res.template_id),
                    all_templates[0],
                )
                target_template = routed_tpl
                doc.template_id = routed_tpl.id
                doc.auto_classified = True
                doc.classification_confidence = cls_res.confidence
                doc.classification_reason = cls_res.reason
                if commit_intermediate:
                    db.commit()
        else:
            notify("classifying", 45, "Template schema locked")

        if target_template is None:
            raise ValueError(f"提取模板不存在: {doc.template_id}")

        notify("extracting", 72, "Extracting structured fields & BBox grounding")
        extraction_res = extract_document_fields(
            template=target_template,
            parsed=parsed,
            provider=provider,
            demo_sample_key=demo_sample_key,
            lang=lang,
            runtime_byok=runtime_byok,
        )

        notify("validating", 92, "Running math cross-checks & business rules")
        doc.provider = extraction_res.provider
        doc.model_name = extraction_res.model_name
        doc.processing_ms = extraction_res.processing_ms
        doc.prompt_tokens = extraction_res.prompt_tokens
        doc.completion_tokens = extraction_res.completion_tokens
        doc.status = "reviewing"
        if clear_reviewed_at:
            doc.reviewed_at = None
        doc.error_message = None

        create_or_update_extraction(db, doc, extraction_res.fields)
        db.commit()
        notify("completed", 100, "Ready for review")
        return doc
    except Exception as exc:
        err_text = safe_error(exc)
        try:
            doc.status = "failed"
            doc.error_message = err_text
            db.commit()
        except Exception:
            db.rollback()
            fresh_doc = db.get(Document, doc_id)
            if fresh_doc is not None:
                fresh_doc.status = "failed"
                fresh_doc.error_message = err_text
                db.commit()
        notify("failed", 100, err_text)
        raise
