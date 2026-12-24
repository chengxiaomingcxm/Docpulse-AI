"""SQLAlchemy ORM 数据模型定义。"""

from datetime import datetime, timezone
from typing import Any
from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    JSON,
    String,
    Text,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class Template(Base):
    """文档提取模板：定义某类单据需要提取的字段 Schema 与提示词。"""

    __tablename__ = "templates"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    category: Mapped[str] = mapped_column(String(64), nullable=False, default="general")
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    # 字段定义列表: [{ key, label, field_type, required, description, example, columns? }]
    fields_schema: Mapped[list[dict[str, Any]]] = mapped_column(JSON, nullable=False, default=list)
    # 确定性跨字段业务校验规则列表: [{ id, type, name_zh, name_en, severity, ... }]
    validation_rules: Mapped[list[dict[str, Any]]] = mapped_column(JSON, nullable=False, default=list)
    system_prompt: Mapped[str] = mapped_column(Text, nullable=False, default="")
    is_builtin: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )

    documents: Mapped[list["Document"]] = relationship(
        back_populates="template", cascade="all, delete-orphan"
    )


class Document(Base):
    """文档任务记录：保存上传原件、页面渲染信息及审核状态流转。"""

    __tablename__ = "documents"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    template_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("templates.id", ondelete="CASCADE"), nullable=False
    )
    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    content_type: Mapped[str] = mapped_column(String(100), nullable=False)
    file_path: Mapped[str] = mapped_column(String(500), nullable=False)
    file_size: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    page_count: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    # 渲染后的每页静态图片路径与尺寸: [{ page, image_url, width, height }]
    pages_meta: Mapped[list[dict[str, Any]]] = mapped_column(JSON, nullable=False, default=list)

    # 状态: pending | processing | reviewing | approved | rejected | failed
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending")
    provider: Mapped[str] = mapped_column(String(32), nullable=False, default="demo")
    model_name: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)

    # 性能与成本观测指标
    processing_ms: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    prompt_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    completion_tokens: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    is_demo_sample: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    # 异步任务分步进度：落库以便进程重启或多 worker 部署后仍可查询
    job_stage: Mapped[str] = mapped_column(String(32), nullable=False, default="")
    job_progress: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    # 自动单据类型识别与路由元数据
    auto_classified: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    classification_confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    classification_reason: Mapped[str | None] = mapped_column(String(255), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    template: Mapped["Template"] = relationship(back_populates="documents")
    extraction: Mapped["Extraction | None"] = relationship(
        back_populates="document", uselist=False, cascade="all, delete-orphan"
    )


class Extraction(Base):
    """结构化提取结果与人工 Diff 校对记录。"""

    __tablename__ = "extractions"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    document_id: Mapped[str] = mapped_column(
        String(64),
        ForeignKey("documents.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    )
    # AI 原始输出字段列表: [{ key, label, value, confidence, page, bbox: [ymin, xmin, ymax, xmax] }]
    ai_fields: Mapped[list[dict[str, Any]]] = mapped_column(JSON, nullable=False, default=list)
    # 人工校对后的最终字段列表（结构与 ai_fields 对齐，附带 reviewed/modified 标记）
    reviewed_fields: Mapped[list[dict[str, Any]]] = mapped_column(JSON, nullable=False, default=list)
    # 字段级 Diff 摘要: [{ key, label, old_value, new_value, edited_at }]
    diff_records: Mapped[list[dict[str, Any]]] = mapped_column(JSON, nullable=False, default=list)

    # 质量指标（用于 ROI 看板展示）
    total_fields: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    modified_fields_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    low_confidence_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    accuracy_score: Mapped[float] = mapped_column(Float, nullable=False, default=1.0)
    reviewer_note: Mapped[str] = mapped_column(Text, nullable=False, default="")

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )

    document: Mapped["Document"] = relationship(back_populates="extraction")


class WebhookLog(Base):
    """Webhook 推送集成日志（用于演示对接企业 ERP/CRM/多维表格）。"""

    __tablename__ = "webhook_logs"

    id: Mapped[str] = mapped_column(String(64), primary_key=True)
    document_id: Mapped[str] = mapped_column(String(64), nullable=False)
    target_url: Mapped[str] = mapped_column(String(500), nullable=False)
    status_code: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    success: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    response_excerpt: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class BatchItem(Base):
    """Keep the registration even after deletion to prevent replay."""
    __tablename__ = "batch_items"

    batch_id: Mapped[str] = mapped_column(String(32), primary_key=True)
    position: Mapped[int] = mapped_column(Integer, primary_key=True)
    document_id: Mapped[str] = mapped_column(String(36), unique=True)
    starts: Mapped[int] = mapped_column(Integer, default=0)
    gemini_requests: Mapped[int] = mapped_column(Integer, default=0)
