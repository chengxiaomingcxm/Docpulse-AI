"""文档上传、商业样本一键加载、AI 提取与重提管理接口。"""

from __future__ import annotations

import copy
import shutil
import uuid
from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, UploadFile, status
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.config import PAGES_DIR, UPLOADS_DIR
from app.database import get_db
from app.models import Document, Extraction, Template
from app.schemas import (
    DemoSampleInfo,
    DocumentAskRequest,
    DocumentAskResponse,
    DocumentDetailOut,
    DocumentListItem,
    QACitationItem,
    ReExtractRequest,
    ReviewSubmitRequest,
)
from app.services.demo_samples import (
    DEMO_CATALOG_BY_LANG,
    ensure_demo_sample_pdf,
    get_demo_catalog,
)
from app.services.document_qa import answer_document_question
from app.services.extractor import LOW_CONFIDENCE_THRESHOLD, extract_document_fields
from app.services.pdf_parser import load_parsed_document_for_qa, parse_and_render_document


router = APIRouter(prefix="/api/documents", tags=["文档任务"])

ALLOWED_EXTENSIONS = {".pdf", ".png", ".jpg", ".jpeg", ".webp"}
MAX_FILE_SIZE_BYTES = 20 * 1024 * 1024  # 20 MB


def _create_or_update_extraction(
    db: Session,
    doc: Document,
    ai_fields: list[dict],
) -> Extraction:
    """将提取字段持久化为 Extraction 记录（重置人工 Diff 状态）。"""
    low_conf = sum(
        1 for f in ai_fields if float(f.get("confidence", 1.0)) < LOW_CONFIDENCE_THRESHOLD
    )
    reviewed_copy = copy.deepcopy(ai_fields)

    ext = doc.extraction
    if ext is None:
        ext = Extraction(
            id=f"ext_{uuid.uuid4().hex[:10]}",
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


def _ensure_utc(dt: datetime | None) -> datetime | None:
    """SQLite 读取出的 naive datetime 补回 UTC 时区标记，确保前端按本地时区精准渲染。"""
    if dt is None:
        return None
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


def _load_document_detail(db: Session, document_id: str) -> Document:
    """预加载关联对象返回完整文档详情。"""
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
    return doc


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
        # 演示样本按语言隔离；用户自行上传的真实业务文档在所有语言下均可见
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
    template_id: str = Form("tpl_invoice_cn"),
    provider: str = Form("auto"),
    db: Session = Depends(get_db),
) -> Document:
    """上传 PDF 或图片文件，完成高清逐页渲染与 AI 结构化坐标提取。"""
    template = db.get(Template, template_id)
    if not template:
        raise HTTPException(status_code=404, detail=f"提取模板不存在: {template_id}")

    original_name = Path(file.filename or "document.pdf").name
    ext = Path(original_name).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"不支持的文件格式 ({ext})，目前支持 PDF / PNG / JPG / WEBP",
        )

    raw_bytes = await file.read()
    if not raw_bytes:
        raise HTTPException(status_code=400, detail="上传文件不能为空")
    if len(raw_bytes) > MAX_FILE_SIZE_BYTES:
        raise HTTPException(status_code=400, detail="单文件大小不能超过 20MB")

    doc_id = f"doc_{uuid.uuid4().hex[:10]}"
    saved_path = UPLOADS_DIR / f"{doc_id}{ext}"
    saved_path.write_bytes(raw_bytes)

    content_type = file.content_type or (
        "application/pdf" if ext == ".pdf" else "image/png"
    )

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
    )
    db.add(doc)
    db.commit()

    try:
        parsed = parse_and_render_document(doc_id, saved_path, content_type)
        doc.page_count = parsed.page_count
        doc.pages_meta = parsed.pages_meta

        extraction_res = extract_document_fields(
            template=template,
            parsed=parsed,
            provider=provider,
        )
        doc.provider = extraction_res.provider
        doc.model_name = extraction_res.model_name
        doc.processing_ms = extraction_res.processing_ms
        doc.prompt_tokens = extraction_res.prompt_tokens
        doc.completion_tokens = extraction_res.completion_tokens
        doc.status = "reviewing"
        doc.error_message = None

        _create_or_update_extraction(db, doc, extraction_res.fields)
        db.commit()
    except Exception as exc:
        doc.status = "failed"
        doc.error_message = str(exc)
        db.commit()
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    return _load_document_detail(db, doc.id)


@router.post("/demo/{sample_key}", response_model=DocumentDetailOut, status_code=status.HTTP_201_CREATED)
def load_demo_sample_document(
    sample_key: str,
    provider: str = Query(default="demo", pattern="^(auto|openai|gemini|claude|custom|deepseek|demo)$"),
    lang: str = Query(default="zh", pattern="^(zh|en)$"),
    db: Session = Depends(get_db),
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
    doc_id = f"doc_{uuid.uuid4().hex[:10]}"
    saved_path = UPLOADS_DIR / f"{doc_id}.pdf"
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
        parsed = parse_and_render_document(doc_id, saved_path, "application/pdf")
        doc.page_count = parsed.page_count
        doc.pages_meta = parsed.pages_meta

        extraction_res = extract_document_fields(
            template=template,
            parsed=parsed,
            provider=provider,
            demo_sample_key=sample_key,
            lang=lang,
        )
        doc.provider = extraction_res.provider
        doc.model_name = extraction_res.model_name
        doc.processing_ms = extraction_res.processing_ms
        doc.prompt_tokens = extraction_res.prompt_tokens
        doc.completion_tokens = extraction_res.completion_tokens
        doc.status = "reviewing"
        doc.error_message = None

        _create_or_update_extraction(db, doc, extraction_res.fields)
        db.commit()
    except Exception as exc:
        doc.status = "failed"
        doc.error_message = str(exc)
        db.commit()
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    return _load_document_detail(db, doc.id)


@router.post("/{document_id}/re-extract", response_model=DocumentDetailOut)
def re_extract_document(
    document_id: str,
    payload: ReExtractRequest,
    db: Session = Depends(get_db),
) -> Document:
    """对已有文档切换 AI 引擎或模板重新提取。"""
    doc = _load_document_detail(db, document_id)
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
    # 若为内置样本，尝试反推 sample_key 与语言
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
        parsed = parse_and_render_document(doc.id, file_path, doc.content_type)
        doc.page_count = parsed.page_count
        doc.pages_meta = parsed.pages_meta

        extraction_res = extract_document_fields(
            template=target_template,
            parsed=parsed,
            provider=payload.provider,
            demo_sample_key=sample_key,
            lang=sample_lang,
        )
        doc.provider = extraction_res.provider
        doc.model_name = extraction_res.model_name
        doc.processing_ms = extraction_res.processing_ms
        doc.prompt_tokens = extraction_res.prompt_tokens
        doc.completion_tokens = extraction_res.completion_tokens
        doc.status = "reviewing"
        doc.reviewed_at = None
        doc.error_message = None

        _create_or_update_extraction(db, doc, extraction_res.fields)
        db.commit()
    except Exception as exc:
        doc.status = "failed"
        doc.error_message = str(exc)
        db.commit()
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    return _load_document_detail(db, doc.id)


@router.patch("/{document_id}/review", response_model=DocumentDetailOut)
def submit_document_review(
    document_id: str,
    payload: ReviewSubmitRequest,
    db: Session = Depends(get_db),
) -> Document:
    """保存人工校对结果、实时计算字段级 Diff 与 AI 准确率，并推进审核状态流转。"""
    doc = _load_document_detail(db, document_id)
    ext = doc.extraction
    if ext is None:
        raise HTTPException(status_code=400, detail="该文档尚无提取结果，无法执行人工校对")

    now = datetime.now(timezone.utc)
    now_iso = now.isoformat()

    # 若执行 reopen，仅将文档状态解锁回 reviewing
    if payload.action == "reopen":
        doc.status = "reviewing"
        doc.reviewed_at = None
        if payload.reviewer_note is not None:
            ext.reviewer_note = payload.reviewer_note.strip()
        db.commit()
        return _load_document_detail(db, doc.id)

    ai_by_key = {item["key"]: item for item in (ext.ai_fields or [])}
    prev_reviewed_by_key = {item["key"]: item for item in (ext.reviewed_fields or [])}
    prev_diff_by_key = {item["key"]: item for item in (ext.diff_records or [])}
    patch_by_key = {item.key: item for item in payload.fields}

    next_reviewed_fields: list[dict] = []
    next_diff_records: list[dict] = []

    for ai_item in ext.ai_fields or []:
        key = ai_item["key"]
        prev_item = prev_reviewed_by_key.get(key, ai_item)
        patch = patch_by_key.get(key)

        new_val = patch.value if patch is not None else prev_item.get("value", "")
        if new_val is None:
            new_val = ""

        ai_val = ai_item.get("value", "")
        if ai_val is None:
            ai_val = ""

        is_modified = str(new_val).strip() != str(ai_val).strip()
        is_reviewed = (
            True
            if payload.action == "approve"
            else (patch.reviewed if patch is not None else bool(prev_item.get("reviewed", False)))
        )
        # 人工主动修改过的字段自动视作已复核
        if is_modified and patch is not None and not is_reviewed:
            is_reviewed = True

        merged = copy.deepcopy(ai_item)
        merged["value"] = new_val
        merged["modified"] = is_modified
        merged["reviewed"] = is_reviewed
        next_reviewed_fields.append(merged)

        if is_modified:
            prev_diff = prev_diff_by_key.get(key)
            # 仅当值真正发生变化时更新 edited_at，保留先前未变动的修改时间
            edited_at = (
                prev_diff["edited_at"]
                if prev_diff and str(prev_diff.get("new_value", "")) == str(new_val)
                else now_iso
            )
            next_diff_records.append(
                {
                    "key": key,
                    "label": ai_item.get("label", key),
                    "old_value": ai_val,
                    "new_value": new_val,
                    "edited_at": edited_at,
                }
            )

    total_fields = len(next_reviewed_fields)
    modified_count = len(next_diff_records)
    accuracy = (
        round(max(0.0, (total_fields - modified_count) / total_fields), 4)
        if total_fields > 0
        else 1.0
    )

    ext.reviewed_fields = next_reviewed_fields
    ext.diff_records = next_diff_records
    ext.total_fields = total_fields
    ext.modified_fields_count = modified_count
    ext.accuracy_score = accuracy
    ext.reviewer_note = payload.reviewer_note.strip()

    if payload.action == "approve":
        doc.status = "approved"
        doc.reviewed_at = now
    elif payload.action == "reject":
        doc.status = "rejected"
        doc.reviewed_at = now
    else:
        doc.status = "reviewing"

    db.commit()
    return _load_document_detail(db, doc.id)


@router.post("/{document_id}/reset-review", response_model=DocumentDetailOut)
def reset_document_review(
    document_id: str,
    db: Session = Depends(get_db),
) -> Document:
    """将全部人工校对修改还原为 AI 原始提取结果。"""
    doc = _load_document_detail(db, document_id)
    ext = doc.extraction
    if ext is None:
        raise HTTPException(status_code=400, detail="该文档尚无提取结果")

    ext.reviewed_fields = copy.deepcopy(ext.ai_fields or [])
    ext.diff_records = []
    ext.modified_fields_count = 0
    ext.accuracy_score = 1.0
    ext.reviewer_note = ""
    doc.status = "reviewing"
    doc.reviewed_at = None

    db.commit()
    return _load_document_detail(db, doc.id)


@router.post("/{document_id}/ask", response_model=DocumentAskResponse)
def ask_document_ai(
    document_id: str,
    payload: DocumentAskRequest,
    db: Session = Depends(get_db),
) -> DocumentAskResponse:
    """对单份文档执行带视觉 BBox 溯源的 AI 问答（Grounded Document Q&A）。"""
    doc = _load_document_detail(db, document_id)
    file_path = Path(doc.file_path)
    if not file_path.exists():
        raise HTTPException(status_code=404, detail="Original document file not found on disk")

    parsed = load_parsed_document_for_qa(
        doc_id=doc.id,
        file_path=file_path,
        content_type=doc.content_type,
        pages_meta=doc.pages_meta or [],
    )
    try:
        res = answer_document_question(
            doc=doc,
            parsed=parsed,
            question=payload.question,
            history=[m.model_dump() for m in payload.history],
            provider=payload.provider,
            lang=payload.lang,
        )
    except Exception as exc:
        raise HTTPException(status_code=400, detail=f"Ask AI failed: {exc}") from exc

    return DocumentAskResponse(
        answer=res.answer,
        grounded=res.grounded,
        citations=[QACitationItem(**c) for c in res.citations],
        suggested_followups=res.suggested_followups,
        provider=res.provider,
        model_name=res.model_name,
        processing_ms=res.processing_ms,
        prompt_tokens=res.prompt_tokens,
        completion_tokens=res.completion_tokens,
    )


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
    pages_dir = PAGES_DIR / doc.id

    db.delete(doc)
    db.commit()

    if file_path.exists():
        file_path.unlink(missing_ok=True)
    if pages_dir.exists():
        shutil.rmtree(pages_dir, ignore_errors=True)
