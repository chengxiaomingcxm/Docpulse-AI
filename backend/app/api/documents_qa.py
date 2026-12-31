"""单文档带视觉 BBox 溯源的 AI 问答路由（Grounded Document Q&A）。"""

from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from app.api.documents_common import _load_document_detail
from app.database import get_db
from app.schemas import DocumentAskRequest, DocumentAskResponse, QACitationItem
from app.services.document_qa import answer_document_question
from app.services.pdf_parser import load_parsed_document_for_qa
from app.services.runtime_byok import RuntimeBYOK, extract_runtime_byok

router = APIRouter(prefix="/api/documents", tags=["文档任务"])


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
