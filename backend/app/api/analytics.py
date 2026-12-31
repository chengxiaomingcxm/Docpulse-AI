"""ROI 质量、效率与成本观测分析接口。"""

from __future__ import annotations

from collections import defaultdict
from typing import Any

from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session, joinedload

from app.database import get_db
from app.models import Document, WebhookLog
from app.services.demo_samples import get_demo_catalog


router = APIRouter(prefix="/api/analytics", tags=["数据看板"])

# 行业通用人工录入基准：平均每个结构化字段人工录入+核对耗时约 22 秒
SECONDS_SAVED_PER_FIELD = 22.0
# 综合估算参考费率（按主流轻量多模态模型均值约 $0.35 / 1M tokens）
EST_USD_PER_MILLION_TOKENS = 0.35


class TemplateBreakdownItem(BaseModel):
    template_id: str
    template_name: str
    doc_count: int
    approved_count: int
    avg_accuracy_pct: float | None = None
    total_edits: int


class ProviderBreakdownItem(BaseModel):
    provider: str
    doc_count: int
    avg_latency_ms: int
    total_tokens: int


class TopEditedFieldItem(BaseModel):
    field_key: str
    field_label: str
    edit_count: int
    sample_old: str
    sample_new: str


class AnalyticsOverviewOut(BaseModel):
    total_documents: int
    demo_documents: int = 0
    real_documents: int = 0
    approved_documents: int
    reviewing_documents: int
    rejected_documents: int
    total_pages: int
    total_fields_extracted: int
    total_human_edits: int
    avg_accuracy_pct: float | None = None
    avg_latency_ms: int
    total_tokens: int
    estimated_cost_usd: float
    estimated_minutes_saved: float
    webhook_deliveries_success: int
    by_template: list[TemplateBreakdownItem]
    by_provider: list[ProviderBreakdownItem]
    top_edited_fields: list[TopEditedFieldItem]


@router.get("/overview", response_model=AnalyticsOverviewOut)
def get_analytics_overview(
    lang: str | None = Query(default=None, pattern="^(zh|en)$"),
    db: Session = Depends(get_db),
) -> AnalyticsOverviewOut:
    """汇总全局（或按当前语言过滤演示样本后的）ROI、人工一致率与真实 API 成本数据。"""
    stmt = (
        select(Document)
        .options(joinedload(Document.template), joinedload(Document.extraction))
        .order_by(Document.created_at.desc())
    )
    all_docs = list(db.scalars(stmt).all())

    allowed_demo_names = (
        {meta["filename"] for meta in get_demo_catalog(lang).values()} if lang else None
    )
    docs = [
        d
        for d in all_docs
        if not (
            allowed_demo_names is not None
            and d.is_demo_sample
            and d.filename not in allowed_demo_names
        )
    ]

    total_docs = len(docs)
    demo_docs = sum(1 for d in docs if d.is_demo_sample or d.provider == "demo")
    real_docs = total_docs - demo_docs
    approved_docs = sum(1 for d in docs if d.status == "approved")
    reviewing_docs = sum(1 for d in docs if d.status == "reviewing")
    rejected_docs = sum(1 for d in docs if d.status == "rejected")
    total_pages = sum(d.page_count for d in docs)

    total_fields = 0
    total_edits = 0
    accuracy_values: list[float] = []
    latencies: list[int] = []
    total_tokens = 0

    tpl_buckets: dict[str, dict[str, Any]] = defaultdict(
        lambda: {
            "template_name": "",
            "doc_count": 0,
            "approved_count": 0,
            "acc_sum": 0.0,
            "acc_cnt": 0,
            "total_edits": 0,
        }
    )
    prov_buckets: dict[str, dict[str, Any]] = defaultdict(
        lambda: {"doc_count": 0, "latency_sum": 0, "tokens_sum": 0}
    )
    edited_field_stats: dict[str, dict[str, Any]] = {}

    doc_ids = {d.id for d in docs}
    for d in docs:
        is_demo = bool(d.is_demo_sample or d.provider == "demo")
        # Demo 引擎/演示样本不产生真实模型 Token 消耗，不计入总 Token 与估算费用
        tokens = 0 if is_demo else ((d.prompt_tokens or 0) + (d.completion_tokens or 0))
        total_tokens += tokens
        if d.processing_ms and d.processing_ms > 0:
            latencies.append(d.processing_ms)

        p_bucket = prov_buckets[d.provider or "unknown"]
        p_bucket["doc_count"] += 1
        p_bucket["latency_sum"] += d.processing_ms or 0
        p_bucket["tokens_sum"] += tokens

        t_bucket = tpl_buckets[d.template_id]
        t_bucket["template_name"] = d.template.name if d.template else d.template_id
        t_bucket["doc_count"] += 1
        if d.status == "approved":
            t_bucket["approved_count"] += 1

        ext = d.extraction
        if ext:
            total_fields += ext.total_fields or 0
            total_edits += ext.modified_fields_count or 0
            # 仅统计已审核通过文档的人工一致率，避免未校对文档默认 1.0 虚高均分
            if d.status == "approved":
                accuracy_values.append(float(ext.accuracy_score))
                t_bucket["acc_sum"] += float(ext.accuracy_score)
                t_bucket["acc_cnt"] += 1
            t_bucket["total_edits"] += ext.modified_fields_count or 0

            for diff in ext.diff_records or []:
                fk = str(diff.get("key", ""))
                if not fk:
                    continue
                if fk not in edited_field_stats:
                    edited_field_stats[fk] = {
                        "field_key": fk,
                        "field_label": str(diff.get("label") or fk),
                        "edit_count": 0,
                        "sample_old": str(diff.get("old_value", "")),
                        "sample_new": str(diff.get("new_value", "")),
                    }
                edited_field_stats[fk]["edit_count"] += 1

    avg_acc_pct = (
        round((sum(accuracy_values) / len(accuracy_values)) * 100.0, 1)
        if accuracy_values
        else None
    )
    avg_latency_ms = int(sum(latencies) / len(latencies)) if latencies else 0
    estimated_cost_usd = round((total_tokens / 1_000_000) * EST_USD_PER_MILLION_TOKENS, 4)
    estimated_minutes_saved = round(
        (total_fields * SECONDS_SAVED_PER_FIELD) / 60.0, 1
    )

    # Webhook 推送成功计数
    if doc_ids:
        wh_stmt = (
            select(func.count())
            .select_from(WebhookLog)
            .where(WebhookLog.success.is_(True), WebhookLog.document_id.in_(doc_ids))
        )
        webhook_success = db.scalar(wh_stmt) or 0
    else:
        webhook_success = 0

    by_template = [
        TemplateBreakdownItem(
            template_id=tid,
            template_name=b["template_name"],
            doc_count=b["doc_count"],
            approved_count=b["approved_count"],
            avg_accuracy_pct=round(
                (b["acc_sum"] / b["acc_cnt"]) * 100.0, 1
            )
            if b["acc_cnt"] > 0
            else None,
            total_edits=b["total_edits"],
        )
        for tid, b in sorted(
            tpl_buckets.items(), key=lambda kv: kv[1]["doc_count"], reverse=True
        )
    ]

    by_provider = [
        ProviderBreakdownItem(
            provider=prov,
            doc_count=b["doc_count"],
            avg_latency_ms=int(b["latency_sum"] / b["doc_count"])
            if b["doc_count"] > 0
            else 0,
            total_tokens=b["tokens_sum"],
        )
        for prov, b in sorted(
            prov_buckets.items(), key=lambda kv: kv[1]["doc_count"], reverse=True
        )
    ]

    top_edited_fields = [
        TopEditedFieldItem(**item)
        for item in sorted(
            edited_field_stats.values(), key=lambda x: x["edit_count"], reverse=True
        )[:8]
    ]

    return AnalyticsOverviewOut(
        total_documents=total_docs,
        demo_documents=demo_docs,
        real_documents=real_docs,
        approved_documents=approved_docs,
        reviewing_documents=reviewing_docs,
        rejected_documents=rejected_docs,
        total_pages=total_pages,
        total_fields_extracted=total_fields,
        total_human_edits=total_edits,
        avg_accuracy_pct=avg_acc_pct,
        avg_latency_ms=avg_latency_ms,
        total_tokens=total_tokens,
        estimated_cost_usd=estimated_cost_usd,
        estimated_minutes_saved=estimated_minutes_saved,
        webhook_deliveries_success=webhook_success,
        by_template=by_template,
        by_provider=by_provider,
        top_edited_fields=top_edited_fields,
    )
