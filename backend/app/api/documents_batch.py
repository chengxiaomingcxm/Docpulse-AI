"""文档异步单文件上传、批量并发上传与进度轮询路由。"""

from __future__ import annotations

import asyncio
import re
from typing import Any

from fastapi import APIRouter, BackgroundTasks, Depends, File, Form, HTTPException, Request, UploadFile, status
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from app.api.documents_common import (
    _job_status,
    _limited_job,
    _set_job_progress,
    _stage_upload,
    _upload_template,
)
from app.database import SessionLocal, get_db
from app.models import BatchItem, Document
from app.services.gemini import request_counter
from app.services.runtime_byok import RuntimeBYOK, extract_runtime_byok

router = APIRouter(prefix="/api/documents", tags=["文档任务"])


@router.get("/session/start")
def start_session() -> dict[str, bool]:
    return {"ready": True}


def _batch_rows(db: Session, batch_id: str) -> list[BatchItem]:
    return list(
        db.scalars(
            select(BatchItem)
            .where(BatchItem.batch_id == batch_id)
            .order_by(BatchItem.position)
        ).all()
    )


@router.get("/batch/{batch_id}/progress")
def batch_progress(batch_id: str, db: Session = Depends(get_db)) -> list[dict[str, Any]]:
    rows = _batch_rows(db, batch_id)
    if not rows:
        raise HTTPException(404, "未找到批次，请确认文件是否传完或演示会话是否已过期")
    return [
        dict(_job_status(doc), starts=row.starts, gemini_requests=row.gemini_requests)
        for row, doc in db.execute(
            select(BatchItem, Document)
            .join(Document, Document.id == BatchItem.document_id)
            .options(joinedload(Document.template))
            .where(BatchItem.batch_id == batch_id)
            .order_by(BatchItem.position)
        )
    ]


async def _batch_job(limit: Any, engine: Any, doc_id: str, *args: Any) -> None:
    with SessionLocal(bind=engine) as db:
        claimed = db.execute(
            update(BatchItem)
            .where(BatchItem.document_id == doc_id, BatchItem.starts == 0)
            .values(starts=1)
        )
        db.commit()
        if not claimed.rowcount:
            return

    def count_request() -> None:
        with SessionLocal(bind=engine) as db:
            db.execute(
                update(BatchItem)
                .where(BatchItem.document_id == doc_id)
                .values(gemini_requests=BatchItem.gemini_requests + 1)
            )
            db.commit()

    token = request_counter.set(count_request)
    try:
        await _limited_job(limit, engine, doc_id, *args)
    finally:
        request_counter.reset(token)


async def _run_batch(limit: Any, engine: Any, jobs: list[tuple[Any, ...]]) -> None:
    await asyncio.gather(*(_batch_job(limit, engine, *job) for job in jobs))


@router.post("/batch/{batch_id}", status_code=202)
async def upload_batch(
    batch_id: str,
    request: Request,
    background_tasks: BackgroundTasks,
    files: list[UploadFile] = File(...),
    template_id: str = Form("auto"),
    provider: str = Form("auto"),
    db: Session = Depends(get_db),
    runtime_byok: RuntimeBYOK | None = Depends(extract_runtime_byok),
) -> dict[str, str]:
    if not re.fullmatch("[0-9a-f]{32}", batch_id) or not 1 <= len(files) <= 50:
        raise HTTPException(400, "批次编号无效或文件超过 50 份")
    if _batch_rows(db, batch_id):
        return {"batch_id": batch_id}
    req_tpl_id, template = _upload_template(db, template_id)
    paths: list[Any] = []
    jobs: list[tuple[Any, ...]] = []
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
