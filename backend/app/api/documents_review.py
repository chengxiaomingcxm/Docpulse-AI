"""人工校对、必填与业务规则审核门槛、状态流转与重置路由。"""

from __future__ import annotations

import copy
from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.api.documents_common import _load_document_detail
from app.database import get_db
from app.models import Document, Template
from app.schemas import DocumentDetailOut, ReviewSubmitRequest
from app.services.validator import evaluate_validation_rules

router = APIRouter(prefix="/api/documents", tags=["文档任务"])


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
    """保存人工校对结果、实时计算字段级 Diff 与人工一致率，并推进审核状态流转。"""
    doc = _load_document_detail(db, document_id)
    if doc.status == "failed":
        raise HTTPException(409, "提取失败，请重新提取成功后再审核")
    ext = doc.extraction
    if ext is None:
        raise HTTPException(status_code=400, detail="该文档尚无提取结果，无法执行人工校对")

    now = datetime.now(timezone.utc)
    now_iso = now.isoformat()

    if payload.action == "reopen":
        doc.status = "reviewing"
        doc.reviewed_at = None
        if payload.reviewer_note is not None:
            ext.reviewer_note = payload.reviewer_note.strip()
        db.commit()
        return _load_document_detail(db, doc.id)

    if doc.status == "approved":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="该文档已批准锁定，如需修改请先执行「重新解锁」(reopen)",
        )

    prev_reviewed_by_key = {item["key"]: item for item in (ext.reviewed_fields or [])}
    prev_diff_by_key = {item["key"]: item for item in (ext.diff_records or [])}
    patch_by_key = {item.key: item for item in payload.fields}

    next_reviewed_fields: list[dict[str, Any]] = []
    next_diff_records: list[dict[str, Any]] = []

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
