"""数据导出（Excel / CSV / JSON）与企业 Webhook 推送集成接口。"""

from __future__ import annotations

import csv
import hashlib
import hmac
import io
import json
import time
import uuid
from datetime import datetime, timezone
from typing import Any, Literal

import httpx
from fastapi import APIRouter, Body, Depends, Header, HTTPException, Query
from fastapi.responses import StreamingResponse
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.database import get_db
from app.services.ledger import BOL_EN, build_ledger
from app.models import Document, WebhookLog
from app.services.url_security import validate_outbound_url


router = APIRouter(prefix="/api/exports", tags=["导出与集成"])


class ExportDownloadRequest(BaseModel):
    """单份或批量导出请求。"""

    document_ids: list[str] = Field(..., min_length=1)
    lang: Literal["zh", "en"] = "zh"
    format: Literal["ledger", "xlsx", "csv", "json"] = "xlsx"
    include_audit: bool = True
    allow_draft: bool = Field(
        default=False,
        description="是否允许导出未批准的草稿文档；默认仅允许正式导出已批准文档",
    )


class WebhookPushRequest(BaseModel):
    """Webhook 推送请求（支持 HMAC-SHA256 签名防篡改）。"""

    document_id: str
    target_url: str = Field(..., min_length=4, max_length=500)
    simulate: bool = False
    signing_secret: str = Field(default="", max_length=256)


class WebhookRetryRequest(BaseModel):
    """Webhook 重试请求体（通过 Body 传递签名密钥，避免落入 URL/网关访问日志）。"""

    signing_secret: str = Field(default="", max_length=256)


class WebhookLogOut(BaseModel):
    """Webhook 推送日志响应。"""

    model_config = ConfigDict(from_attributes=True)

    id: str
    document_id: str
    target_url: str
    status_code: int
    success: bool
    response_excerpt: str
    signature_header: str = ""
    created_at: datetime


def _ensure_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


def _load_documents_for_export(db: Session, document_ids: list[str]) -> list[Document]:
    stmt = (
        select(Document)
        .options(joinedload(Document.template), joinedload(Document.extraction))
        .where(Document.id.in_(document_ids))
        .order_by(Document.created_at.desc())
    )
    docs = list(db.scalars(stmt).all())
    if not docs:
        raise HTTPException(status_code=404, detail="未找到可导出的文档记录")
    return docs


def _build_document_payload(doc: Document) -> dict[str, Any]:
    """构建标准结构化输出 Payload（用于 JSON 导出与 Webhook 推送）。"""
    ext = doc.extraction
    fields_list = (ext.reviewed_fields if ext else []) or []
    fields_dict = {item["key"]: item.get("value", "") for item in fields_list}
    return {
        "document_id": doc.id,
        "filename": doc.filename,
        "template_id": doc.template_id,
        "template_name": doc.template.name if doc.template else doc.template_id,
        "status": doc.status,
        "delivery_state": "approved" if doc.status == "approved" else "draft",
        "provider": doc.provider,
        "model_name": doc.model_name,
        "page_count": doc.page_count,
        "accuracy_score": ext.accuracy_score if ext else None,
        "modified_fields_count": ext.modified_fields_count if ext else 0,
        "reviewer_note": ext.reviewer_note if ext else "",
        "created_at": _ensure_utc(doc.created_at).isoformat() if doc.created_at else None,
        "reviewed_at": _ensure_utc(doc.reviewed_at).isoformat() if doc.reviewed_at else None,
        "data": fields_dict,
        "fields_detail": fields_list,
        "diff_records": ext.diff_records if ext else [],
    }


def _format_cell_value(val: Any) -> Any:
    """将扁平值或 table 行数组转换为适合主表单元格展示的干净文本。"""
    if isinstance(val, list):
        count = len(val)
        return f"{count} item(s) — see Line_Items sheet" if count > 0 else ""
    if isinstance(val, dict):
        return json.dumps(val, ensure_ascii=False)
    return "" if val is None else val


TEMPLATE_NAMES_EN = {
    "tpl_invoice_cn": "Commercial Invoice / Receipt",
    "tpl_contract_cn": "Commercial Contract Key Clauses",
    "tpl_resume_cn": "Candidate Resume Parser",
    "tpl_bill_of_lading": "Ocean Bill of Lading",
}
FIELD_LABELS_EN = {
    **BOL_EN,
    "invoice_number": "Invoice Number",
    "issue_date": "Issue Date",
    "buyer_name": "Buyer / Bill To",
    "buyer_tax_id": "Buyer Tax ID / EIN",
    "seller_name": "Seller / Vendor",
    "item_summary": "Primary Line Item",
    "amount_excl_tax": "Subtotal (Excl. Tax)",
    "tax_amount": "Tax Amount",
    "total_amount": "Total Amount Due",
    "line_items": "Line Items Table",
    "contract_title": "Contract Title",
    "contract_no": "Contract Number",
    "party_a": "Client (Party A)",
    "party_b": "Vendor (Party B)",
    "contract_amount": "Total Contract Value",
    "effective_date": "Effective Date",
    "delivery_deadline": "Delivery Deadline",
    "payment_terms": "Payment Terms & Schedule",
    "liability_clause": "Liability & Governing Law",
    "candidate_name": "Candidate Name",
    "target_role": "Target Role",
    "phone": "Phone Number",
    "email": "Email Address",
    "years_experience": "Years of Experience",
    "education": "Highest Education",
    "latest_company": "Latest Company & Title",
    "core_skills": "Core Technical Skills",
    "expected_salary": "Expected Compensation",
}


def _export_label(doc, item, lang, fallback):
    if lang == "en" and doc.template_id in TEMPLATE_NAMES_EN:
        return FIELD_LABELS_EN.get(item.get("key"), fallback)
    return fallback


def _collect_table_rows(docs: list[Document], lang="zh") -> tuple[list[str], list[list[Any]]]:
    """汇总所有待导出文档中的 table 明细行，返回 (动态子列 key 列表, 明细行数据)。"""
    sub_cols: list[str] = []
    rows_out: list[tuple[Document, str, int, dict[str, Any]]] = []

    for doc in docs:
        ext = doc.extraction
        for item in (ext.reviewed_fields if ext else []) or []:
            if item.get("field_type") == "table" and isinstance(item.get("value"), list):
                field_label = str(item.get("label") or item.get("key") or "line_items")
                for idx, row in enumerate(item["value"], start=1):
                    if not isinstance(row, dict):
                        continue
                    for k in row.keys():
                        if not str(k).startswith("_") and k not in sub_cols:
                            sub_cols.append(str(k))
                    rows_out.append((doc, _export_label(doc, item, lang, field_label), idx, row))

    if not rows_out:
        return [], []

    matrix: list[list[Any]] = []
    for doc, field_label, row_idx, row in rows_out:
        matrix.append(
            [
                doc.id,
                doc.filename,
                field_label,
                row_idx,
                *[row.get(col, "") for col in sub_cols],
            ]
        )
    return sub_cols, matrix


def _collect_field_columns(docs: list[Document], lang="zh") -> list[tuple[str, str]]:
    """汇总所有待导出文档涉及的字段列（保持首次出现顺序），返回 [(key, label)]。"""
    seen: dict[str, str] = {}
    for doc in docs:
        ext = doc.extraction
        for item in (ext.reviewed_fields if ext else []) or []:
            k = str(item.get("key", ""))
            if k and k not in seen:
                seen[k] = _export_label(doc, item, lang, str(item.get("label") or k))
    return list(seen.items())


@router.post("/download")
def export_documents(
    payload: ExportDownloadRequest,
    db: Session = Depends(get_db),
) -> StreamingResponse:
    """单份或批量导出提取结果为 Excel (.xlsx) / CSV / JSON 文件。

    默认仅允许导出已批准（approved）文档作为正式交付；
    若需导出未批准草稿，必须显式传 allow_draft=True，并在文件名、响应头与数据内容中明确标记草稿状态。
    """
    docs = _load_documents_for_export(db, payload.document_ids)
    unapproved_docs = [doc for doc in docs if doc.status != "approved"]
    if unapproved_docs and not payload.allow_draft:
        names = "、".join(doc.filename for doc in unapproved_docs[:3])
        extra = f" 等 {len(unapproved_docs)} 份文档" if len(unapproved_docs) > 3 else ""
        raise HTTPException(
            status_code=409,
            detail=(
                f"正式导出仅支持已批准文档，以下文档尚未批准：{names}{extra}。"
                "请先完成审核批准，或显式选择「导出草稿」(allow_draft=true)。"
            ),
        )

    export_scope = "draft" if unapproved_docs else "approved"
    file_prefix = "docpulse_draft_export" if export_scope == "draft" else "docpulse_approved_export"
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")

    if payload.format == "ledger":
        if len(docs) != len(set(payload.document_ids)):
            raise HTTPException(404, "部分单据不存在，请刷新后重试")
        return StreamingResponse(
            build_ledger(docs, bool(unapproved_docs), payload.lang),
            media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            headers={"X-DocPulse-Export-Scope": export_scope, "Content-Disposition": f'attachment; filename="BL_{export_scope}_{timestamp}.xlsx"'},
        )

    if payload.format == "json":
        body = {
            "exported_at": datetime.now(timezone.utc).isoformat(),
            "export_scope": export_scope,
            "contains_unapproved_drafts": bool(unapproved_docs),
            "count": len(docs),
            "documents": [_build_document_payload(doc) for doc in docs],
        }
        raw = json.dumps(body, ensure_ascii=False, indent=2).encode("utf-8")
        return StreamingResponse(
            io.BytesIO(raw),
            media_type="application/json; charset=utf-8",
            headers={
                "Content-Disposition": f'attachment; filename="{file_prefix}_{timestamp}.json"',
                "X-DocPulse-Export-Scope": export_scope,
            },
        )

    def template_name(doc):
        if payload.lang == "en" and doc.template_id in TEMPLATE_NAMES_EN:
            return TEMPLATE_NAMES_EN[doc.template_id]
        return doc.template.name if doc.template else doc.template_id

    field_cols = _collect_field_columns(docs, payload.lang)
    if payload.format == "csv":
        buf = io.StringIO()
        writer = csv.writer(buf)
        headers = [
            "Document ID",
            "Filename",
            "Template",
            "Status",
            "Delivery State",
            "Human Agreement (%)",
            "Human Edits",
            *[f"{label} ({key})" for key, label in field_cols],
            "Reviewer Note",
        ]
        writer.writerow(headers)

        for doc in docs:
            ext = doc.extraction
            val_map = {
                item["key"]: item.get("value", "")
                for item in ((ext.reviewed_fields if ext else []) or [])
            }
            acc_pct = f"{ext.accuracy_score:.1%}" if ext and ext.accuracy_score is not None and doc.status != "failed" else ""
            delivery_state = "Approved" if doc.status == "approved" else "Draft (Unapproved)"
            writer.writerow(
                [
                    doc.id,
                    doc.filename,
                    template_name(doc),
                    doc.status,
                    delivery_state,
                    acc_pct,
                    ext.modified_fields_count if ext else 0,
                    *[
                        _format_cell_value(val_map.get(key, ""))
                        for key, _ in field_cols
                    ],
                    ext.reviewer_note if ext else "",
                ]
            )

        # 使用 UTF-8 with BOM 防止 Windows Excel 直接打开 CSV 出现中文乱码
        raw_bytes = buf.getvalue().encode("utf-8-sig")
        return StreamingResponse(
            io.BytesIO(raw_bytes),
            media_type="text/csv; charset=utf-8",
            headers={
                "Content-Disposition": f'attachment; filename="{file_prefix}_{timestamp}.csv"',
                "X-DocPulse-Export-Scope": export_scope,
            },
        )

    # Excel (.xlsx)：专业商业级多 Sheet 导出（结构化数据表 + 人工 Diff 审计表 + 明细行表）
    wb = Workbook()
    ws = wb.active
    assert ws is not None
    ws.title = "Extracted_Data"

    header_fill = PatternFill(start_color="1E293B", end_color="1E293B", fill_type="solid")
    header_font = Font(color="FFFFFF", bold=True, size=10)
    zebra_fill = PatternFill(start_color="F8FAFC", end_color="F8FAFC", fill_type="solid")

    headers = [
        "Document ID",
        "Filename",
        "Template",
        "Status",
        "Delivery State",
        "Engine",
        "Human Agreement",
        "Human Edits",
        *[label for _, label in field_cols],
        "Reviewer Note",
    ]
    ws.append(headers)
    for col_idx in range(1, len(headers) + 1):
        cell = ws.cell(row=1, column=col_idx)
        cell.fill = header_fill
        cell.font = header_font
        cell.alignment = Alignment(horizontal="left", vertical="center")
    ws.row_dimensions[1].height = 24
    ws.freeze_panes = "A2"

    for row_idx, doc in enumerate(docs, start=2):
        ext = doc.extraction
        val_map = {
            item["key"]: item.get("value", "")
            for item in ((ext.reviewed_fields if ext else []) or [])
        }
        acc_str = f"{ext.accuracy_score:.1%}" if ext and ext.accuracy_score is not None and doc.status != "failed" else ""
        delivery_state = "Approved" if doc.status == "approved" else "Draft (Unapproved)"
        row_values = [
            doc.id,
            doc.filename,
            template_name(doc),
            doc.status,
            delivery_state,
            doc.provider,
            acc_str,
            ext.modified_fields_count if ext else 0,
            *[
                _format_cell_value(val_map.get(key, ""))
                for key, _ in field_cols
            ],
            ext.reviewer_note if ext else "",
        ]
        ws.append(row_values)
        if row_idx % 2 == 1:
            for col_idx in range(1, len(headers) + 1):
                ws.cell(row=row_idx, column=col_idx).fill = zebra_fill

    # 自适应列宽
    for col_idx in range(1, len(headers) + 1):
        col_letter = get_column_letter(col_idx)
        max_len = max(
            len(str(ws.cell(row=r, column=col_idx).value or ""))
            for r in range(1, ws.max_row + 1)
        )
        ws.column_dimensions[col_letter].width = min(42, max(13, max_len + 4))

    # Sheet 2：人工 Diff 变更审计日志
    if payload.include_audit:
        ws_audit = wb.create_sheet(title="Diff_Audit_Trail")
        audit_headers = [
            "Document ID",
            "Filename",
            "Field Key",
            "Field Label",
            "AI Original Value",
            "Human Corrected Value",
            "Edited At (UTC)",
        ]
        ws_audit.append(audit_headers)
        for col_idx in range(1, len(audit_headers) + 1):
            cell = ws_audit.cell(row=1, column=col_idx)
            cell.fill = PatternFill(start_color="4C1D95", end_color="4C1D95", fill_type="solid")
            cell.font = header_font
            cell.alignment = Alignment(horizontal="left", vertical="center")
        ws_audit.row_dimensions[1].height = 24
        ws_audit.freeze_panes = "A2"

        for doc in docs:
            ext = doc.extraction
            for diff in (ext.diff_records if ext else []) or []:
                ws_audit.append(
                    [
                        doc.id,
                        doc.filename,
                        diff.get("key", ""),
                        _export_label(doc, diff, payload.lang, diff.get("label", "")),
                        _format_cell_value(diff.get("old_value", "")),
                        _format_cell_value(diff.get("new_value", "")),
                        diff.get("edited_at", ""),
                    ]
                )

        for col_idx in range(1, len(audit_headers) + 1):
            col_letter = get_column_letter(col_idx)
            max_len = max(
                len(str(ws_audit.cell(row=r, column=col_idx).value or ""))
                for r in range(1, ws_audit.max_row + 1)
            )
            ws_audit.column_dimensions[col_letter].width = min(46, max(16, max_len + 4))

    # Sheet 3（按需）：多行商品/费用明细表（Line_Items）
    sub_cols, table_matrix = _collect_table_rows(docs, payload.lang)
    if table_matrix:
        ws_items = wb.create_sheet(title="Line_Items")
        item_headers = [
            "Document ID",
            "Filename",
            "Table Field",
            "Row #",
            *[c.replace("_", " ").title() for c in sub_cols],
        ]
        ws_items.append(item_headers)
        for col_idx in range(1, len(item_headers) + 1):
            cell = ws_items.cell(row=1, column=col_idx)
            cell.fill = PatternFill(start_color="0F766E", end_color="0F766E", fill_type="solid")
            cell.font = header_font
            cell.alignment = Alignment(horizontal="left", vertical="center")
        ws_items.row_dimensions[1].height = 24
        ws_items.freeze_panes = "A2"

        for r_idx, row_vals in enumerate(table_matrix, start=2):
            ws_items.append(row_vals)
            if r_idx % 2 == 1:
                for col_idx in range(1, len(item_headers) + 1):
                    ws_items.cell(row=r_idx, column=col_idx).fill = zebra_fill

        for col_idx in range(1, len(item_headers) + 1):
            col_letter = get_column_letter(col_idx)
            max_len = max(
                len(str(ws_items.cell(row=r, column=col_idx).value or ""))
                for r in range(1, ws_items.max_row + 1)
            )
            ws_items.column_dimensions[col_letter].width = min(48, max(12, max_len + 4))

    out_stream = io.BytesIO()
    wb.save(out_stream)
    out_stream.seek(0)

    return StreamingResponse(
        out_stream,
        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        headers={
            "Content-Disposition": f'attachment; filename="{file_prefix}_{timestamp}.xlsx"',
            "X-DocPulse-Export-Scope": export_scope,
        },
    )


@router.get("/webhook-preview/{document_id}")
def preview_webhook_payload(
    document_id: str,
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """预览即将推送到企业 ERP / CRM / 飞书多维表格的标准 Webhook JSON Payload。"""
    docs = _load_documents_for_export(db, [document_id])
    return {
        "event": "document.extraction.ready",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "payload": _build_document_payload(docs[0]),
    }


DEFAULT_WEBHOOK_SIGNING_SECRET = "whsec_docpulse_demo_signing_key"


def _compute_webhook_signature(raw_body: bytes, timestamp: str, secret: str) -> str:
    """按 Stripe/现代 SaaS 规范计算 HMAC-SHA256 签名：sha256=HMAC(secret, f'{ts}.{body}')。"""
    signing_payload = f"{timestamp}.".encode("utf-8") + raw_body
    digest = hmac.new(secret.encode("utf-8"), signing_payload, hashlib.sha256).hexdigest()
    return f"t={timestamp},v1={digest}"


async def _execute_webhook_delivery(
    db: Session,
    doc: Document,
    target_url: str,
    simulate: bool,
    signing_secret: str = "",
) -> WebhookLogOut:
    """统一执行 Webhook 签名、投递与日志落库（供初次推送与失败重试复用）。"""
    url = target_url.strip()
    body = {
        "event": "document.extraction.ready",
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "payload": _build_document_payload(doc),
    }
    raw_body = json.dumps(body, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    ts = str(int(time.time()))
    effective_secret = (signing_secret or "").strip() or DEFAULT_WEBHOOK_SIGNING_SECRET
    sig_header = _compute_webhook_signature(raw_body, ts, effective_secret)

    is_mock_scheme = url.startswith("mock://")
    status_code = 0
    success = False
    excerpt = ""

    if simulate or is_mock_scheme:
        status_code = 200
        success = True
        excerpt = json.dumps(
            {
                "ok": True,
                "mode": "simulated",
                "signature_verified": True,
                "signature_header": f"{sig_header[:34]}...",
                "message": "ERP/CRM Webhook endpoint verified HMAC-SHA256 & accepted payload",
                "ingested_fields": len(body["payload"]["data"]),
                "document_id": doc.id,
            },
            ensure_ascii=False,
        )
    else:
        try:
            url = validate_outbound_url(url, field_name="Webhook target_url")
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        try:
            # 禁止自动跟随 302 重定向，防止通过外部跳转绕过 SSRF 校验
            async with httpx.AsyncClient(timeout=10.0, follow_redirects=False) as client:
                resp = await client.post(
                    url,
                    content=raw_body,
                    headers={
                        "Content-Type": "application/json",
                        "User-Agent": "DocPulse-AI-Webhook/1.0",
                        "X-DocPulse-Event": "document.extraction.ready",
                        "X-DocPulse-Timestamp": ts,
                        "X-DocPulse-Signature": sig_header,
                    },
                )
            status_code = resp.status_code
            success = 200 <= resp.status_code < 300
            excerpt = (resp.text or f"HTTP {resp.status_code}")[:400]
        except Exception as exc:
            status_code = 0
            success = False
            excerpt = f"Network error: {str(exc)[:300]}"

    log = WebhookLog(
        id=f"wh_{uuid.uuid4().hex[:10]}",
        document_id=doc.id,
        target_url=url,
        status_code=status_code,
        success=success,
        response_excerpt=excerpt,
    )
    db.add(log)
    db.commit()
    db.refresh(log)

    return WebhookLogOut(
        id=log.id,
        document_id=log.document_id,
        target_url=log.target_url,
        status_code=log.status_code,
        success=log.success,
        response_excerpt=log.response_excerpt,
        signature_header=sig_header,
        created_at=_ensure_utc(log.created_at),  # type: ignore[arg-type]
    )


@router.post("/webhook", response_model=WebhookLogOut)
async def push_document_webhook(
    req: WebhookPushRequest,
    db: Session = Depends(get_db),
) -> WebhookLogOut:
    """将结构化提取结果以 HMAC-SHA256 签名 JSON 推送至目标 Webhook URL。"""
    docs = _load_documents_for_export(db, [req.document_id])
    return await _execute_webhook_delivery(
        db=db,
        doc=docs[0],
        target_url=req.target_url,
        simulate=req.simulate,
        signing_secret=req.signing_secret,
    )


@router.post("/webhook/{log_id}/retry", response_model=WebhookLogOut)
async def retry_webhook_delivery(
    log_id: str,
    payload: WebhookRetryRequest | None = Body(default=None),
    x_docpulse_signing_secret: str | None = Header(default=None),
    db: Session = Depends(get_db),
) -> WebhookLogOut:
    """对历史 Webhook 投递记录执行一键重试（密钥仅从请求体或 Header 读取，不走 URL Query）。"""
    prev_log = db.get(WebhookLog, log_id)
    if not prev_log:
        raise HTTPException(status_code=404, detail="Webhook 日志记录不存在")
    docs = _load_documents_for_export(db, [prev_log.document_id])
    secret = (
        (payload.signing_secret if payload else "")
        or (x_docpulse_signing_secret or "")
    )
    return await _execute_webhook_delivery(
        db=db,
        doc=docs[0],
        target_url=prev_log.target_url,
        simulate=prev_log.target_url.startswith("mock://"),
        signing_secret=secret,
    )


@router.get("/webhook-logs", response_model=list[WebhookLogOut])
def list_webhook_logs(
    document_id: str | None = Query(default=None),
    limit: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
) -> list[WebhookLogOut]:
    """查询 Webhook 推送历史日志。"""
    stmt = select(WebhookLog).order_by(WebhookLog.created_at.desc()).limit(limit)
    if document_id:
        stmt = stmt.where(WebhookLog.document_id == document_id)
    logs = list(db.scalars(stmt).all())
    return [
        WebhookLogOut(
            id=item.id,
            document_id=item.document_id,
            target_url=item.target_url,
            status_code=item.status_code,
            success=item.success,
            response_excerpt=item.response_excerpt,
            created_at=_ensure_utc(item.created_at),  # type: ignore[arg-type]
        )
        for item in logs
    ]
