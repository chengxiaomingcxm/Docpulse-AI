"""文档接口共享辅助函数、异步进度缓存与上传暂存逻辑。"""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import HTTPException, UploadFile
from sqlalchemy import select
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, joinedload

from app.config import storage_root
from app.database import SessionLocal
from app.models import Document, Template
from app.services.pipeline import run_extraction_pipeline, safe_error as _safe_error
from app.services.runtime_byok import RuntimeBYOK
from app.services.validator import evaluate_validation_rules

ALLOWED_EXTENSIONS = {".pdf", ".png", ".jpg", ".jpeg", ".webp"}
MAX_FILE_SIZE_BYTES = 20 * 1024 * 1024  # 20 MB

# 内存级异步任务分步进度表（rendering -> classifying -> extracting -> validating -> completed/failed）
# 仅作为同进程内的快速读取缓存；权威进度同时写入 documents.job_stage / job_progress，
# 因此进程重启或多 worker 部署后 /status 仍然可用。
_ASYNC_JOB_PROGRESS: dict[str, dict[str, Any]] = {}


def _set_job_progress(
    doc_id: str,
    stage: str,
    progress: int,
    detail: str = "",
    db: Session | None = None,
) -> None:
    """记录异步任务阶段：先更新内存缓存，再（可选）持久化到文档行。"""
    _ASYNC_JOB_PROGRESS[doc_id] = {
        "stage": stage,
        "progress": progress,
        "detail": detail,
    }
    if db is None:
        return
    doc = db.get(Document, doc_id)
    if doc is not None:
        doc.job_stage = stage
        doc.job_progress = progress
        db.commit()
    if stage in ("completed", "failed"):
        _ASYNC_JOB_PROGRESS.pop(doc_id, None)


def _job_status(doc: Document) -> dict[str, Any]:
    """根据内存进度与数据库字段汇总异步任务的当前阶段与进度百分比。"""
    document_id = doc.id
    mem = _ASYNC_JOB_PROGRESS.get(document_id)
    if doc.status == "failed":
        stage, progress = "failed", 100
    elif doc.status in ("reviewing", "approved", "rejected"):
        stage, progress = "completed", 100
    elif mem:
        stage = mem["stage"]
        progress = mem["progress"]
    elif doc.job_stage:
        stage, progress = doc.job_stage, doc.job_progress
    else:
        stage, progress = "extracting", 60

    return {
        "document_id": doc.id,
        "filename": doc.filename,
        "status": doc.status,
        "stage": stage,
        "progress": progress,
        "template_id": doc.template_id,
        "template_name": doc.template.name if doc.template else doc.template_id,
        "auto_classified": bool(doc.auto_classified),
        "classification_confidence": doc.classification_confidence,
        "error_message": doc.error_message,
    }


async def _limited_job(limit: Any, *args: Any) -> None:
    from anyio import to_thread

    await to_thread.run_sync(_run_async_extraction_job, *args, limiter=limit)


def _run_async_extraction_job(
    db_engine: Engine,
    doc_id: str,
    saved_path: Path,
    content_type: str,
    original_name: str,
    req_tpl_id: str,
    provider: str,
    runtime_byok: RuntimeBYOK | None,
) -> None:
    """后台异步执行文档渲染、自动分类路由、多模态提取与业务校验，实时更新阶段进度。"""
    del content_type, original_name  # 已持久化在 Document 记录上
    db = SessionLocal(bind=db_engine)
    try:
        doc = db.get(Document, doc_id)
        if not doc:
            return

        run_extraction_pipeline(
            db,
            doc,
            saved_path,
            auto_classify=req_tpl_id.lower() == "auto",
            provider=provider,
            runtime_byok=runtime_byok,
            commit_intermediate=True,
            on_stage=lambda stage, progress, detail: _set_job_progress(
                doc_id, stage, progress, detail, db=db
            ),
        )
    except Exception:
        # 流水线内部已落库 failed 状态与脱敏错误信息，后台任务不再向上抛出
        return
    finally:
        db.close()


def _ensure_utc(dt: datetime | None) -> datetime | None:
    """SQLite 读取出的 naive datetime 补回 UTC 时区标记，确保前端按本地时区精准渲染。"""
    if dt is None:
        return None
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


def _load_document_detail(db: Session, document_id: str) -> Document:
    """预加载关联对象返回完整文档详情，并实时挂载确定性业务校验结果。"""
    stmt = (
        select(Document)
        .options(joinedload(Document.template), joinedload(Document.extraction))
        .where(Document.id == document_id)
    )
    doc = db.scalar(stmt)
    if not doc:
        raise HTTPException(status_code=404, detail="文档记录不存在")
    doc.created_at = _ensure_utc(doc.created_at)  # type: ignore[assignment]
    doc.updated_at = _ensure_utc(doc.updated_at)  # type: ignore[assignment]
    doc.reviewed_at = _ensure_utc(doc.reviewed_at)

    rules = doc.template.validation_rules if doc.template else []
    active_fields = (
        (doc.extraction.reviewed_fields or doc.extraction.ai_fields)
        if doc.extraction
        else []
    )
    doc.validation_results = evaluate_validation_rules(rules, active_fields)  # type: ignore[attr-defined]
    return doc


def _upload_template(db: Session, template_id: str) -> tuple[str, Template]:
    """解析上传请求的模板 ID（支持 auto 自动路由回落默认模板）。"""
    req_tpl_id = (template_id or "auto").strip()
    is_auto_route = req_tpl_id.lower() == "auto"

    if is_auto_route:
        default_tpl = db.scalar(
            select(Template).order_by(Template.is_builtin.desc(), Template.created_at.asc())
        )
        if not default_tpl:
            raise HTTPException(status_code=404, detail="当前没有任何可用提取模板")
        template = default_tpl
    else:
        template = db.get(Template, req_tpl_id)
        if not template:
            raise HTTPException(status_code=404, detail=f"提取模板不存在: {req_tpl_id}")

    return req_tpl_id, template


async def _stage_upload(
    db: Session,
    file: UploadFile,
    template: Template,
    provider: str,
    paths: list[Path],
) -> tuple[Document, tuple[str, Path, str, str]]:
    """校验上传文件格式与 20MB 体积上限，落盘并创建 processing 状态 Document 记录。"""
    original_name = Path(file.filename or "document.pdf").name
    ext = Path(original_name).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"不支持的文件格式 ({ext})，目前支持 PDF / PNG / JPG / WEBP",
        )

    raw_bytes = await file.read(MAX_FILE_SIZE_BYTES + 1)
    if not raw_bytes:
        raise HTTPException(status_code=400, detail="上传文件不能为空")
    if len(raw_bytes) > MAX_FILE_SIZE_BYTES:
        raise HTTPException(status_code=400, detail="单文件大小不能超过 20MB")

    doc_id = f"doc_{uuid.uuid4().hex}"
    saved_path = storage_root() / "uploads" / f"{doc_id}{ext}"
    paths.append(saved_path)
    saved_path.write_bytes(raw_bytes)
    content_type = file.content_type or ("application/pdf" if ext == ".pdf" else "image/png")

    doc = Document(
        id=doc_id,
        template_id=template.id,
        filename=original_name,
        content_type=content_type,
        file_path=str(saved_path),
        file_size=len(raw_bytes),
        status="processing",
        provider=provider,
        is_demo_sample=False,
        job_stage="rendering",
        job_progress=10,
    )
    db.add(doc)
    return doc, (doc_id, saved_path, content_type, original_name)


__all__ = [
    "ALLOWED_EXTENSIONS",
    "MAX_FILE_SIZE_BYTES",
    "_ASYNC_JOB_PROGRESS",
    "_ensure_utc",
    "_job_status",
    "_limited_job",
    "_load_document_detail",
    "_run_async_extraction_job",
    "_safe_error",
    "_set_job_progress",
    "_stage_upload",
    "_upload_template",
]
