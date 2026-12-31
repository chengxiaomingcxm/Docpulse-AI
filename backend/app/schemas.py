"""Pydantic 请求与响应数据契约。"""

from datetime import datetime
from typing import Any, Literal
from pydantic import BaseModel, ConfigDict, Field


FieldType = Literal["text", "number", "currency", "date", "email", "phone", "list", "table"]
DocumentStatus = Literal["pending", "processing", "reviewing", "approved", "rejected", "failed"]
ProviderType = Literal["openai", "gemini", "claude", "custom", "demo"]


class TemplateFieldSchema(BaseModel):
    """单个提取字段的 Schema 定义。"""

    key: str = Field(..., min_length=1, max_length=64, description="字段英文唯一键")
    label: str = Field(..., min_length=1, max_length=64, description="字段中文展示名")
    field_type: FieldType = Field(default="text", description="字段数据类型")
    required: bool = Field(default=False, description="是否必填")
    description: str = Field(default="", description="给 AI 的提取规则说明")
    example: str = Field(default="", description="示例值")
    # 当 field_type == "table" 时，定义明细表子列 [{ key, label, type }]
    columns: list[dict[str, Any]] | None = Field(default=None, description="表格子列定义")


class TemplateCreate(BaseModel):
    """创建提取模板请求。"""

    name: str = Field(..., min_length=1, max_length=120)
    category: str = Field(default="custom", max_length=64)
    description: str = Field(default="")
    fields_schema: list[TemplateFieldSchema] = Field(..., min_length=1)
    validation_rules: list[dict[str, Any]] = Field(default_factory=list)
    system_prompt: str = Field(default="")


class TemplateUpdate(BaseModel):
    """更新提取模板请求。"""

    name: str | None = Field(default=None, min_length=1, max_length=120)
    category: str | None = Field(default=None, max_length=64)
    description: str | None = None
    fields_schema: list[TemplateFieldSchema] | None = None
    validation_rules: list[dict[str, Any]] | None = None
    system_prompt: str | None = None


class TemplateOut(BaseModel):
    """模板响应结构。"""

    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    category: str
    description: str
    fields_schema: list[dict[str, Any]]
    validation_rules: list[dict[str, Any]] = Field(default_factory=list)
    system_prompt: str
    is_builtin: bool
    created_at: datetime
    updated_at: datetime


class ExtractedFieldItem(BaseModel):
    """单个提取出的结构化字段（含置信度与 0-1000 归一化坐标框）。"""

    key: str
    label: str
    field_type: str = "text"
    value: Any = ""
    confidence: float = Field(default=0.95, ge=0.0, le=1.0)
    page: int = Field(default=1, ge=1)
    # [ymin, xmin, ymax, xmax]，归一化到 0~1000 坐标系，无定位时为 None
    bbox: list[float] | None = None
    reviewed: bool = False
    modified: bool = False


class DiffRecordItem(BaseModel):
    """字段级人工修改 Diff 记录。"""

    key: str
    label: str
    old_value: Any
    new_value: Any
    edited_at: str


class PageMetaItem(BaseModel):
    """文档单页图片元数据。"""

    page: int
    image_url: str
    width: int
    height: int


class ExtractionOut(BaseModel):
    """文档提取结果响应。"""

    model_config = ConfigDict(from_attributes=True)

    id: str
    document_id: str
    ai_fields: list[dict[str, Any]]
    reviewed_fields: list[dict[str, Any]]
    diff_records: list[dict[str, Any]]
    total_fields: int
    modified_fields_count: int
    low_confidence_count: int
    accuracy_score: float
    reviewer_note: str
    created_at: datetime
    updated_at: datetime


class ValidationResultItem(BaseModel):
    """单条确定性业务规则校验结果。"""

    rule_id: str
    type: str
    name_zh: str
    name_en: str
    passed: bool
    severity: str = "error"
    involved_keys: list[str] = Field(default_factory=list)
    delta: str | None = None
    issue_code: str | None = None
    row_issues: list[dict[str, Any]] = Field(default_factory=list)
    message_zh: str
    message_en: str


class DocumentListItem(BaseModel):
    """文档列表项摘要。"""

    model_config = ConfigDict(from_attributes=True)

    id: str
    template_id: str
    template_name: str = ""
    filename: str
    content_type: str
    file_size: int
    page_count: int
    status: str
    provider: str
    model_name: str
    processing_ms: int
    is_demo_sample: bool
    auto_classified: bool = False
    classification_confidence: float | None = None
    classification_reason: str | None = None
    has_results: bool = False
    low_confidence_count: int = 0
    modified_fields_count: int = 0
    accuracy_score: float | None = None
    created_at: datetime
    reviewed_at: datetime | None = None


class DocumentDetailOut(BaseModel):
    """文档详情（包含页面元数据、模板定义、业务校验结果与完整提取结果）。"""

    model_config = ConfigDict(from_attributes=True)

    id: str
    template_id: str
    template: TemplateOut | None = None
    filename: str
    content_type: str
    file_size: int
    page_count: int
    pages_meta: list[dict[str, Any]]
    status: str
    provider: str
    model_name: str
    error_message: str | None = None
    processing_ms: int
    prompt_tokens: int
    completion_tokens: int
    is_demo_sample: bool
    auto_classified: bool = False
    classification_confidence: float | None = None
    classification_reason: str | None = None
    created_at: datetime
    updated_at: datetime
    reviewed_at: datetime | None = None
    extraction: ExtractionOut | None = None
    validation_results: list[ValidationResultItem] = Field(default_factory=list)


class SystemStatusOut(BaseModel):
    """系统健康状态与模型可用性。"""

    status: str
    app_name: str
    providers: dict[str, dict[str, Any]]
    template_count: int
    document_count: int
    public_demo: bool = False


class DemoSampleInfo(BaseModel):
    """内置商业演示样本元信息。"""

    key: str
    title: str
    subtitle: str
    template_id: str
    filename: str
    badge: str


class ReExtractRequest(BaseModel):
    """重新提取请求参数。"""

    provider: Literal["auto", "openai", "gemini", "claude", "custom", "deepseek", "demo"] = "auto"
    template_id: str | None = None


class ReviewFieldPatch(BaseModel):
    """人工校对单个字段提交项。"""

    key: str
    value: Any = ""
    reviewed: bool = False


class ReviewSubmitRequest(BaseModel):
    """保存草稿 / 审核通过 / 驳回 / 重新解锁请求。"""

    fields: list[ReviewFieldPatch] = Field(default_factory=list)
    action: Literal["save_draft", "approve", "reject", "reopen"] = "save_draft"
    reviewer_note: str = Field(default="", max_length=2000)


class QACitationItem(BaseModel):
    """AI 问答回答中的单条原文视觉溯源引用。"""

    index: int
    page: int = Field(default=1, ge=1)
    quote: str = ""
    bbox: list[float] | None = None
    label: str = ""


class QAHistoryMessage(BaseModel):
    """多轮对话上下文消息。"""

    role: Literal["user", "assistant"]
    content: str = Field(..., min_length=1, max_length=4000)


class DocumentAskRequest(BaseModel):
    """单文档带溯源 AI 问答请求。"""

    question: str = Field(..., min_length=1, max_length=2000)
    history: list[QAHistoryMessage] = Field(default_factory=list)
    provider: Literal["auto", "openai", "gemini", "claude", "custom", "deepseek", "demo"] = "auto"
    lang: Literal["en", "zh"] = "en"


class DocumentAskResponse(BaseModel):
    """单文档带溯源 AI 问答响应。"""

    answer: str
    grounded: bool = True
    citations: list[QACitationItem] = Field(default_factory=list)
    suggested_followups: list[str] = Field(default_factory=list)
    provider: str
    model_name: str
    processing_ms: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0


