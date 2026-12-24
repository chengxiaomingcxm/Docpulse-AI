"""文档上传、商业样本一键加载、AI 提取与重提管理接口。"""

from __future__ import annotations

import asyncio
import copy
import json
import shutil
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import re
from fastapi import (
    APIRouter,
    BackgroundTasks,
    Request,
    Depends,
    File,
    Form,
    HTTPException,
    Query,
    UploadFile,
    status,
)
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, joinedload

from app.config import storage_root
from app.database import SessionLocal, get_db
from app.services.gemini import request_counter
from app.models import BatchItem, Document, Extraction, Template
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
from app.services.classifier import classify_document_template
from app.services.demo_samples import (
    DEMO_CATALOG_BY_LANG,
    ensure_demo_sample_pdf,
    get_demo_catalog,
)
from app.services.document_qa import answer_document_question
from app.services.extractor import LOW_CONFIDENCE_THRESHOLD, extract_document_fields
from app.services.pdf_parser import load_parsed_document_for_qa, parse_and_render_document
from app.services.runtime_byok import RuntimeBYOK, extract_runtime_byok
from app.services.validator import evaluate_validation_rules


def _safe_error(exc):
    text = re.sub(r"(?i)bearer\s+[^\s,\x22']+", "Bearer ***", str(exc))
    text = re.sub(r"(?i)(bearer\s+|(?:api[_-]?key|key|token|authorization)[\x22' ]*[:=]\s*[\x22']*)[^&\s\x22',]+", r"\1***", text)
    return re.sub(r"(?:sk-|AIza)[\w-]{12,}", "***", text)[:1500]


router = APIRouter(prefix="/api/documents", tags=["文档任务"])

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
    """记录异步任务阶段：先更新内存缓存，再（可选）持久化到文档行。

    终态（completed / failed）落库后从内存字典弹出，避免长期运行进程内存无限增长；
    查询端在终态优先由 doc.status 判定，并支持从数据库 job_stage 回退读取。
    """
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


async def _limited_job(limit, *args):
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
    db = SessionLocal(bind=db_engine)
    try:
        doc = db.get(Document, doc_id)
        if not doc:
            return

        _set_job_progress(doc_id, "rendering", 20, "Rendering high-DPI pages & text layer", db=db)
        parsed = parse_and_render_document(doc_id, saved_path, content_type)
        doc.page_count = parsed.page_count
        doc.pages_meta = parsed.pages_meta
        db.commit()

        is_auto_route = req_tpl_id.lower() == "auto"
        template = db.get(Template, doc.template_id)

        if is_auto_route:
            _set_job_progress(
                doc_id, "classifying", 45, "Auto-classifying document & routing template", db=db
            )
            all_templates = list(
                db.scalars(
                    select(Template).order_by(Template.is_builtin.desc(), Template.created_at.asc())
                ).all()
            )
            if all_templates:
                cls_res = classify_document_template(
                    parsed=parsed,
                    templates=all_templates,
                    filename=original_name,
                    provider=provider,
                    runtime_byok=runtime_byok,
                )
                routed_tpl = next((t for t in all_templates if t.id == cls_res.template_id), all_templates[0])
                template = routed_tpl
                doc.template_id = routed_tpl.id
                doc.auto_classified = True
                doc.classification_confidence = cls_res.confidence
                doc.classification_reason = cls_res.reason
                db.commit()
        else:
            _set_job_progress(doc_id, "classifying", 45, "Template schema locked", db=db)

        assert template is not None
        _set_job_progress(
            doc_id, "extracting", 72, "Extracting structured fields & BBox grounding", db=db
        )
        extraction_res = extract_document_fields(
            template=template,
            parsed=parsed,
            provider=provider,
            runtime_byok=runtime_byok,
        )

        _set_job_progress(
            doc_id, "validating", 92, "Running math cross-checks & business rules", db=db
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
        _set_job_progress(doc_id, "completed", 100, "Ready for review", db=db)
    except Exception as exc:
        doc = db.get(Document, doc_id)
        if doc:
            doc.status = "failed"
            doc.error_message = _safe_error(exc)
            db.commit()
        _set_job_progress(doc_id, "failed", 100, _safe_error(exc), db=db)
    finally:
        db.close()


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

    # 动态挂载实时业务校验结果（供 DocumentDetailOut.validation_results 序列化）
    rules = doc.template.validation_rules if doc.template else []
    active_fields = (
        (doc.extraction.reviewed_fields or doc.extraction.ai_fields)
        if doc.extraction
        else []
    )
    doc.validation_results = evaluate_validation_rules(rules, active_fields)  # type: ignore[attr-defined]
    return doc


def _normalize_comparable_value(val: Any) -> Any:
    """规范化字段值以便精准判断人工是否修改（对 table 字段剥离 _page/_bbox 等内部元数据）。"""
    if isinstance(val, list):
        cleaned = []
        for row in val:
            if isinstance(row, dict):
                cleaned.append(
                    {
                        str(k): str(v).strip()
                        for k, v in sorted(row.items())
                        if not str(k).startswith("_")
                    }
                )
            else:
                cleaned.append(str(row).strip())
        return cleaned
    if val is None:
        return ""
    return str(val).strip()


def _summarize_diff_value(val: Any) -> Any:
    """为 Diff 记录生成人类可读值（table 字段输出行数摘要）。"""
    if isinstance(val, list):
        return f"{len(val)} line item(s)"
    return val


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
                auto_classified=bool(doc.auto_classified),
                classification_confidence=doc.classification_confidence,
                classification_reason=doc.classification_reason,
                has_results=bool(doc.status != "failed" and ext and any(
                    str(f.get("value")).strip() for f in (ext.reviewed_fields or [])
                    if f.get("value") not in (None, [], {})
                )),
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
    req_tpl_id = (template_id or "auto").strip()
    is_auto_route = req_tpl_id.lower() == "auto"

    template: Template | None = None
    all_templates: list[Template] = []
    if is_auto_route:
        all_templates = list(
            db.scalars(
                select(Template).order_by(Template.is_builtin.desc(), Template.created_at.asc())
            ).all()
        )
        if not all_templates:
            raise HTTPException(status_code=404, detail="当前没有任何可用提取模板")
        # 暂挂默认模板以满足外键约束，分类完成后立即替换为路由命中的模板
        template = all_templates[0]
    else:
        template = db.get(Template, req_tpl_id)
        if not template:
            raise HTTPException(status_code=404, detail=f"提取模板不存在: {req_tpl_id}")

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

    doc_id = f"doc_{uuid.uuid4().hex}"
    saved_path = storage_root() / "uploads" / f"{doc_id}{ext}"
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

        # 若选择 Auto-Classify，自动识别单据类型并路由到最匹配模板
        if is_auto_route:
            cls_res = classify_document_template(
                parsed=parsed,
                templates=all_templates,
                filename=original_name,
                provider=provider,
                runtime_byok=runtime_byok,
            )
            routed_tpl = next((t for t in all_templates if t.id == cls_res.template_id), template)
            template = routed_tpl
            doc.template_id = routed_tpl.id
            doc.auto_classified = True
            doc.classification_confidence = cls_res.confidence
            doc.classification_reason = cls_res.reason

        extraction_res = extract_document_fields(
            template=template,
            parsed=parsed,
            provider=provider,
            runtime_byok=runtime_byok,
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
        doc.error_message = _safe_error(exc)
        db.commit()
        raise HTTPException(status_code=422, detail=_safe_error(exc)) from exc

    return _load_document_detail(db, doc.id)


@router.get("/session/start")
def start_session():
    return {"ready": True}


def _batch_rows(db, batch_id):
    return db.scalars(select(BatchItem).where(
        BatchItem.batch_id == batch_id
    ).order_by(BatchItem.position)).all()


@router.get("/batch/{batch_id}/progress")
def batch_progress(batch_id: str, db: Session = Depends(get_db)):
    rows = _batch_rows(db, batch_id)
    if not rows:
        raise HTTPException(404, "未找到批次，请确认文件是否传完或演示会话是否已过期")
    return [
        dict(_job_status(doc), starts=row.starts, gemini_requests=row.gemini_requests)
        for row, doc in db.execute(
            select(BatchItem, Document).join(Document, Document.id == BatchItem.document_id)
            .options(joinedload(Document.template))
            .where(BatchItem.batch_id == batch_id).order_by(BatchItem.position)
        )
    ]


async def _batch_job(limit, engine, doc_id, *args):
    with SessionLocal(bind=engine) as db:
        claimed = db.execute(update(BatchItem).where(
            BatchItem.document_id == doc_id, BatchItem.starts == 0
        ).values(starts=1))
        db.commit()
        if not claimed.rowcount:
            return

    def count_request():
        with SessionLocal(bind=engine) as db:
            db.execute(update(BatchItem).where(
                BatchItem.document_id == doc_id
            ).values(gemini_requests=BatchItem.gemini_requests + 1))
            db.commit()

    token = request_counter.set(count_request)
    try:
        await _limited_job(limit, engine, doc_id, *args)
    finally:
        request_counter.reset(token)


async def _run_batch(limit, engine, jobs):
    await asyncio.gather(*(_batch_job(limit, engine, *job) for job in jobs))


def _upload_template(db, template_id):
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


async def _stage_upload(db, file, template, provider, paths):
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


@router.post("/batch/{batch_id}", status_code=202)
async def upload_batch(
    batch_id: str, request: Request, background_tasks: BackgroundTasks,
    files: list[UploadFile] = File(...), template_id: str = Form("auto"),
    provider: str = Form("auto"), db: Session = Depends(get_db),
    runtime_byok: RuntimeBYOK | None = Depends(extract_runtime_byok),
):
    if not re.fullmatch("[0-9a-f]{32}", batch_id) or not 1 <= len(files) <= 50:
        raise HTTPException(400, "批次编号无效或文件超过 50 份")
    if _batch_rows(db, batch_id):
        return {"batch_id": batch_id}
    req_tpl_id, template = _upload_template(db, template_id)
    paths, jobs = [], []
    committed = False
    try:
        for pos, file in enumerate(files):
            doc, job = await _stage_upload(db, file, template, provider, paths)
            db.add(BatchItem(batch_id=batch_id, position=pos, document_id=doc.id))
            jobs.append((*job, req_tpl_id, provider, runtime_byok))
        db.commit()
        committed = True
    except IntegrityError:
        db.rollback()
        if not _batch_rows(db, batch_id):
            raise
        return {"batch_id": batch_id}
    finally:
        if not committed:
            for path in paths:
                path.unlink(missing_ok=True)
    background_tasks.add_task(_run_batch, request.app.state.job_limit, db.get_bind(), jobs)
    return {"batch_id": batch_id}


@router.post("/upload-async", status_code=status.HTTP_202_ACCEPTED)
async def upload_document_async(
    request: Request,
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
    template_id: str = Form("auto"),
    provider: str = Form("auto"),
    db: Session = Depends(get_db),
    runtime_byok: RuntimeBYOK | None = Depends(extract_runtime_byok),
) -> dict[str, Any]:
    """异步上传文档：立即返回任务 ID，后台分步执行渲染、自动分类、提取与校验。"""
    req_tpl_id, template = _upload_template(db, template_id)
    _, (doc_id, saved_path, content_type, original_name) = await _stage_upload(
        db, file, template, provider, []
    )
    db.commit()

    _set_job_progress(doc_id, "rendering", 10, "Queued for processing", db=db)
    background_tasks.add_task(
        _limited_job,
        request.app.state.job_limit,
        db.get_bind(),
        doc_id,
        saved_path,
        content_type,
        original_name,
        req_tpl_id,
        provider,
        runtime_byok,
    )

    return {
        "document_id": doc_id,
        "filename": original_name,
        "status": "processing",
        "stage": "rendering",
        "progress": 10,
    }


@router.get("/{document_id}/status")
def get_document_job_status(
    document_id: str,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """查询异步解析任务的分步实时进度（前端轮询用）。"""
    stmt = (
        select(Document)
        .options(joinedload(Document.template))
        .where(Document.id == document_id)
    )
    doc = db.scalar(stmt)
    if not doc:
        raise HTTPException(status_code=404, detail="文档记录不存在")

    return _job_status(doc)


def _job_status(doc):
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
        # 进程重启 / 多 worker 场景：回退到数据库中的权威进度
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
        parsed = parse_and_render_document(doc_id, saved_path, "application/pdf")
        doc.page_count = parsed.page_count
        doc.pages_meta = parsed.pages_meta

        extraction_res = extract_document_fields(
            template=template,
            parsed=parsed,
            provider=provider,
            demo_sample_key=sample_key,
            lang=lang,
            runtime_byok=runtime_byok,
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
        doc.error_message = _safe_error(exc)
        db.commit()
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
            runtime_byok=runtime_byok,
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
        doc.error_message = _safe_error(exc)
        db.commit()
        raise HTTPException(status_code=422, detail=_safe_error(exc)) from exc

    return _load_document_detail(db, doc.id)


def _find_missing_required_fields(
    template: Template | None,
    fields: list[dict[str, Any]],
) -> list[str]:
    """按模板 Schema 检查必填字段与必填明细列，返回缺失项中文说明列表。"""
    if template is None or not template.fields_schema:
        return []

    by_key = {str(f.get("key", "")): f for f in fields if isinstance(f, dict)}
    missing: list[str] = []

    for schema_field in template.fields_schema:
        if not isinstance(schema_field, dict):
            continue
        key = str(schema_field.get("key") or "")
        if not key:
            continue
        label = str(schema_field.get("label") or key)
        ftype = str(schema_field.get("field_type") or "text")
        is_required = bool(schema_field.get("required", False))
        val = by_key.get(key, {}).get("value")

        if ftype == "table":
            rows = val if isinstance(val, list) else []
            if is_required and len(rows) == 0:
                missing.append(f"必填明细「{label}」为空")
                continue

            col_defs = schema_field.get("columns") or []
            req_cols = [
                (str(c.get("key")), str(c.get("label") or c.get("key")))
                for c in col_defs
                if isinstance(c, dict) and c.get("key") and c.get("required")
            ]
            if req_cols and rows:
                for row_idx, row in enumerate(rows, start=1):
                    if not isinstance(row, dict):
                        continue
                    for ck, clabel in req_cols:
                        cell_val = row.get(ck)
                        if cell_val is None or str(cell_val).strip() == "":
                            missing.append(f"「{label}」第 {row_idx} 行必填列「{clabel}」缺失")
        elif is_required:
            if val is None or str(val).strip() == "":
                missing.append(f"必填字段「{label}」缺失")

    return missing


@router.patch("/{document_id}/review", response_model=DocumentDetailOut)
def submit_document_review(
    document_id: str,
    payload: ReviewSubmitRequest,
    db: Session = Depends(get_db),
) -> Document:
    """保存人工校对结果、实时计算字段级 Diff 与 AI 准确率，并推进审核状态流转。"""
    doc = _load_document_detail(db, document_id)
    if doc.status == "failed":
        raise HTTPException(409, "提取失败，请重新提取成功后再审核")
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

    # 已批准文档处于锁定状态，必须先执行 reopen 解锁后才允许修改或重新流转
    if doc.status == "approved":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="该文档已批准锁定，如需修改请先执行「重新解锁」(reopen)",
        )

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

        is_modified = _normalize_comparable_value(new_val) != _normalize_comparable_value(ai_val)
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
            summary_old = _summarize_diff_value(ai_val)
            summary_new = _summarize_diff_value(new_val)
            # 仅当值真正发生变化时更新 edited_at，保留先前未变动的修改时间
            edited_at = (
                prev_diff["edited_at"]
                if prev_diff and str(prev_diff.get("new_value", "")) == str(summary_new)
                else now_iso
            )
            next_diff_records.append(
                {
                    "key": key,
                    "label": ai_item.get("label", key),
                    "old_value": summary_old,
                    "new_value": summary_new,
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

    if payload.action == "approve":
        missing_required = _find_missing_required_fields(doc.template, next_reviewed_fields)
        rules = doc.template.validation_rules if doc.template else []
        final_validations = evaluate_validation_rules(rules, next_reviewed_fields)
        blocking_errors = [
            vr
            for vr in final_validations
            if not vr.get("passed") and vr.get("severity", "error") == "error"
        ]
        all_reasons = [
            *missing_required,
            *[
                str(vr.get("message_zh") or vr.get("name_zh") or vr.get("rule_id"))
                for vr in blocking_errors
            ],
        ]
        if all_reasons:
            reasons = "；".join(all_reasons)
            raise HTTPException(
                status_code=422,
                detail=f"无法批准：存在 {len(all_reasons)} 项未解决的阻断异常（{reasons}）",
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
    if doc.status == "failed":
        raise HTTPException(409, "提取失败，请先重新提取")
    if doc.status == "approved":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="该文档已批准锁定，如需重置请先执行「重新解锁」(reopen)",
        )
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
    runtime_byok: RuntimeBYOK | None = Depends(extract_runtime_byok),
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
            runtime_byok=runtime_byok,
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
    pages_dir = storage_root() / "pages" / doc.id

    db.delete(doc)
    db.commit()
    _ASYNC_JOB_PROGRESS.pop(document_id, None)

    if file_path.exists():
        file_path.unlink(missing_ok=True)
    if pages_dir.exists():
        shutil.rmtree(pages_dir, ignore_errors=True)
