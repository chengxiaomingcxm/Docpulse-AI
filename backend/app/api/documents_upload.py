"""文档列表、详情、同步上传、Demo 样本加载、重新提取与删除路由。"""

from __future__ import annotations

import shutil
import uuid
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.api.documents_common import (
    _ASYNC_JOB_PROGRESS,
    _ensure_utc,
    _load_document_detail,
    _safe_error,
    _stage_upload,
    _upload_template,
)
from app.config import storage_root
from app.database import get_db
from app.models import Document, Template
from app.schemas import DemoSampleInfo, DocumentDetailOut, DocumentListItem, ReExtractRequest
from app.services.demo_samples import (
    DEMO_CATALOG_BY_LANG,
    ensure_demo_sample_pdf,
    get_demo_catalog,
)
from app.services.pipeline import run_extraction_pipeline
from app.services.runtime_byok import RuntimeBYOK, extract_runtime_byok

router = APIRouter(prefix="/api/documents", tags=["文档任务"])


@router.get("/demo-catalog", response_model=list[DemoSampleInfo])
def list_demo_catalog(
    lang: str = Query(default="zh", pattern="^(zh|en)$"),
) -> list[DemoSampleInfo]:
    """返回可一键体验的内置商业样本目录（支持中英双语）。"""
    catalog = get_demo_catalog(lang)
    return [DemoSampleInfo(**item) for item in catalog.values()]


@router.get("", response_model=list[DocumentListItem])
def list_documents(
    status_filter: str | None = None,
    template_id: str | None = None,
    lang: str | None = Query(default=None, pattern="^(zh|en)$"),
    db: Session = Depends(get_db),
) -> list[DocumentListItem]:
    """按创建时间倒序获取文档任务列表（传入 lang 时自动按当前语言隔离内置演示样本）。"""
    stmt = (
        select(Document)
        .options(joinedload(Document.template), joinedload(Document.extraction))
        .order_by(Document.created_at.desc())
    )
    if status_filter:
        stmt = stmt.where(Document.status == status_filter)
    if template_id:
        stmt = stmt.where(Document.template_id == template_id)

    allowed_demo_names = (
        {meta["filename"] for meta in get_demo_catalog(lang).values()} if lang else None
    )

    docs = list(db.scalars(stmt).all())
    results: list[DocumentListItem] = []
    for doc in docs:
        if (
            allowed_demo_names is not None
            and doc.is_demo_sample
            and doc.filename not in allowed_demo_names
        ):
            continue

        ext = doc.extraction
        results.append(
            DocumentListItem(
                id=doc.id,
                template_id=doc.template_id,
                template_name=doc.template.name if doc.template else "",
                filename=doc.filename,
                content_type=doc.content_type,
                file_size=doc.file_size,
                page_count=doc.page_count,
                status=doc.status,
                provider=doc.provider,
                model_name=doc.model_name,
                processing_ms=doc.processing_ms,
                is_demo_sample=doc.is_demo_sample,
                auto_classified=bool(doc.auto_classified),
                classification_confidence=doc.classification_confidence,
                classification_reason=doc.classification_reason,
                has_results=bool(
                    doc.status != "failed"
                    and ext
                    and any(
                        str(f.get("value")).strip()
                        for f in (ext.reviewed_fields or [])
                        if f.get("value") not in (None, [], {})
                    )
                ),
                low_confidence_count=ext.low_confidence_count if ext else 0,
                modified_fields_count=ext.modified_fields_count if ext else 0,
                accuracy_score=ext.accuracy_score if ext else None,
                created_at=_ensure_utc(doc.created_at),  # type: ignore[arg-type]
                reviewed_at=_ensure_utc(doc.reviewed_at),
            )
        )
    return results


@router.post("/upload", response_model=DocumentDetailOut, status_code=status.HTTP_201_CREATED)
async def upload_and_extract_document(
    file: UploadFile = File(...),
    template_id: str = Form("auto"),
    provider: str = Form("auto"),
    db: Session = Depends(get_db),
    runtime_byok: RuntimeBYOK | None = Depends(extract_runtime_byok),
) -> Document:
    """上传 PDF 或图片文件，支持 Auto-Classify 自动路由模板、高清逐页渲染与 AI 结构化坐标提取。"""
    req_tpl_id, template = _upload_template(db, template_id)
    paths: list[Path] = []
    committed = False
    try:
        doc, (_doc_id, saved_path, _content_type, _original_name) = await _stage_upload(
            db, file, template, provider, paths
        )
        db.commit()
        committed = True
    finally:
        if not committed:
            for path in paths:
                path.unlink(missing_ok=True)

    try:
        run_extraction_pipeline(
            db,
            doc,
            saved_path,
            template=template,
            auto_classify=req_tpl_id.lower() == "auto",
            provider=provider,
            runtime_byok=runtime_byok,
        )
    except Exception as exc:
        raise HTTPException(status_code=422, detail=_safe_error(exc)) from exc

    return _load_document_detail(db, doc.id)


@router.post("/demo/{sample_key}", response_model=DocumentDetailOut, status_code=status.HTTP_201_CREATED)
def load_demo_sample_document(
    sample_key: str,
    provider: str = Query(default="demo", pattern="^(auto|openai|gemini|claude|custom|deepseek|demo)$"),
    lang: str = Query(default="zh", pattern="^(zh|en)$"),
    db: Session = Depends(get_db),
    runtime_byok: RuntimeBYOK | None = Depends(extract_runtime_byok),
) -> Document:
    """一键加载并提取内置商业样本（支持 invoice / contract / resume 与 zh / en 双语）。"""
    catalog = get_demo_catalog(lang)
    if sample_key not in catalog:
        raise HTTPException(
            status_code=404,
            detail=f"未知样本类型: {sample_key}，可选值: invoice / contract / resume",
        )

    sample_meta = catalog[sample_key]
    template = db.get(Template, sample_meta["template_id"])
    if not template:
        raise HTTPException(status_code=404, detail="内置样本对应模板未初始化")

    sample_pdf = ensure_demo_sample_pdf(sample_key, lang=lang)
    doc_id = f"doc_{uuid.uuid4().hex}"
    saved_path = storage_root() / "uploads" / f"{doc_id}.pdf"
    shutil.copy2(sample_pdf, saved_path)

    doc = Document(
        id=doc_id,
        template_id=template.id,
        filename=sample_meta["filename"],
        content_type="application/pdf",
        file_path=str(saved_path),
        file_size=saved_path.stat().st_size,
        status="processing",
        provider=provider,
        is_demo_sample=True,
    )
    db.add(doc)
    db.commit()

    try:
        run_extraction_pipeline(
            db,
            doc,
            saved_path,
            template=template,
            provider=provider,
            runtime_byok=runtime_byok,
            demo_sample_key=sample_key,
            lang=lang,
        )
    except Exception as exc:
        raise HTTPException(status_code=422, detail=_safe_error(exc)) from exc

    return _load_document_detail(db, doc.id)


@router.post("/{document_id}/re-extract", response_model=DocumentDetailOut)
def re_extract_document(
    document_id: str,
    payload: ReExtractRequest,
    db: Session = Depends(get_db),
    runtime_byok: RuntimeBYOK | None = Depends(extract_runtime_byok),
) -> Document:
    """对已有文档切换 AI 引擎或模板重新提取。"""
    doc = _load_document_detail(db, document_id)
    if doc.status == "approved":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="该文档已批准锁定，如需重新提取请先执行「重新解锁」(reopen)",
        )
    file_path = Path(doc.file_path)
    if not file_path.exists():
        raise HTTPException(status_code=404, detail="原文档文件已丢失，请重新上传")

    target_template = doc.template
    if payload.template_id and payload.template_id != doc.template_id:
        target_template = db.get(Template, payload.template_id)
        if not target_template:
            raise HTTPException(status_code=404, detail="目标模板不存在")
        doc.template_id = target_template.id

    assert target_template is not None
    sample_key = None
    sample_lang = "zh"
    if doc.is_demo_sample:
        for lang_code, catalog_map in DEMO_CATALOG_BY_LANG.items():
            for k, meta in catalog_map.items():
                if meta["filename"] == doc.filename:
                    sample_key = k
                    sample_lang = lang_code
                    break
            if sample_key:
                break

    try:
        run_extraction_pipeline(
            db,
            doc,
            file_path,
            template=target_template,
            provider=payload.provider,
            runtime_byok=runtime_byok,
            demo_sample_key=sample_key,
            lang=sample_lang,
            clear_reviewed_at=True,
        )
    except Exception as exc:
        raise HTTPException(status_code=422, detail=_safe_error(exc)) from exc

    return _load_document_detail(db, doc.id)


@router.get("/{document_id}", response_model=DocumentDetailOut)
def get_document(document_id: str, db: Session = Depends(get_db)) -> Document:
    """获取文档完整详情（含页面图、模板及提取/校对结果）。"""
    return _load_document_detail(db, document_id)


@router.delete("/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_document(document_id: str, db: Session = Depends(get_db)) -> None:
    """删除文档记录并清理磁盘文件。"""
    doc = db.get(Document, document_id)
    if not doc:
        raise HTTPException(status_code=404, detail="文档记录不存在")

    file_path = Path(doc.file_path)
    pages_dir = storage_root() / "pages" / doc.id

    db.delete(doc)
    db.commit()
    _ASYNC_JOB_PROGRESS.pop(document_id, None)

    if file_path.exists():
        file_path.unlink(missing_ok=True)
    if pages_dir.exists():
        shutil.rmtree(pages_dir, ignore_errors=True)
