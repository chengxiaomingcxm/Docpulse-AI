"""多模态与文本混合提取引擎：统一封装 Gemini、DeepSeek 与内置 Demo 模式。"""

from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass, field
from typing import Any

from app.config import settings
from app.models import Template
from app.services.pdf_parser import ParsedDocument, locate_text_in_pdf


@dataclass
class ExtractionResult:
    """单次提取执行结果。"""

    provider: str
    model_name: str
    fields: list[dict[str, Any]] = field(default_factory=list)
    processing_ms: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0


LOW_CONFIDENCE_THRESHOLD = 0.80


def resolve_provider(requested: str, parsed: ParsedDocument) -> str:
    """根据用户请求与当前 Key 配置自动选择最合适的提取引擎。"""
    req = (requested or "auto").strip().lower()
    if req in ("gemini", "deepseek", "demo"):
        return req

    # auto 模式：优先 Gemini 视觉；若未配 Gemini 但配了 DeepSeek 且文档有文本层则用 DeepSeek；否则走 Demo
    if settings.gemini_configured:
        return "gemini"
    if settings.deepseek_configured and parsed.has_text_layer:
        return "deepseek"
    return "demo"


def extract_document_fields(
    template: Template,
    parsed: ParsedDocument,
    provider: str = "auto",
    demo_sample_key: str | None = None,
    lang: str = "zh",
) -> ExtractionResult:
    """统一文档字段提取入口。"""
    chosen = resolve_provider(provider, parsed)
    started = time.perf_counter()

    if chosen == "gemini":
        result = _extract_with_gemini(template, parsed)
    elif chosen == "deepseek":
        result = _extract_with_deepseek(template, parsed)
    else:
        result = _extract_with_demo(
            template, parsed, demo_sample_key=demo_sample_key, lang=lang
        )

    result.processing_ms = max(1, int((time.perf_counter() - started) * 1000))
    return result


def _build_schema_instructions(template: Template) -> str:
    """将模板的 fields_schema 转化为清晰的提示词清单。"""
    lines = []
    for item in template.fields_schema:
        req_tag = "必填" if item.get("required") else "选填"
        lines.append(
            f"- key: `{item['key']}` | 名称: {item['label']} | 类型: {item.get('field_type', 'text')} "
            f"| {req_tag} | 说明: {item.get('description', '')} | 示例: {item.get('example', '')}"
        )
    return "\n".join(lines)


def _safe_parse_json(raw_text: str) -> dict[str, Any]:
    """容错解析模型输出的 JSON（兼容 markdown ```json 包裹）。"""
    text = (raw_text or "").strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)
    try:
        data = json.loads(text)
        if isinstance(data, dict):
            return data
        if isinstance(data, list):
            return {"fields": data}
    except json.JSONDecodeError:
        match = re.search(r"\{[\s\S]*\}", text)
        if match:
            try:
                data = json.loads(match.group(0))
                if isinstance(data, dict):
                    return data
            except json.JSONDecodeError:
                pass
    raise ValueError(f"模型返回的不是合法 JSON 格式：{text[:200]}")


def _sanitize_bbox(bbox: Any) -> list[float] | None:
    """校验并规范化 0-1000 坐标框 [ymin, xmin, ymax, xmax]。"""
    if not isinstance(bbox, (list, tuple)) or len(bbox) != 4:
        return None
    try:
        vals = [float(v) for v in bbox]
    except (TypeError, ValueError):
        return None
    ymin, xmin, ymax, xmax = vals
    # 若模型误输出了 0~1 小数坐标，自动放大到 0~1000
    if max(vals) <= 1.0 and max(vals) > 0:
        ymin, xmin, ymax, xmax = ymin * 1000, xmin * 1000, ymax * 1000, xmax * 1000
    ymin = round(max(0.0, min(1000.0, ymin)), 1)
    xmin = round(max(0.0, min(1000.0, xmin)), 1)
    ymax = round(max(0.0, min(1000.0, ymax)), 1)
    xmax = round(max(0.0, min(1000.0, xmax)), 1)
    if ymax <= ymin or xmax <= xmin:
        return None
    return [ymin, xmin, ymax, xmax]


def _normalize_fields_output(
    template: Template,
    raw_fields: list[dict[str, Any]],
    parsed: ParsedDocument,
    refine_bbox_from_pdf: bool = True,
) -> list[dict[str, Any]]:
    """
    将模型输出对齐到模板 fields_schema 顺序，并执行混合坐标精修：
    - 若文档为电子版 PDF，优先用原文摘录 (quote) 或字段值做 PyMuPDF 字符级坐标精修；
    - 若未命中或为扫描件/图片，则保留模型视觉输出的归一化 BBox。
    """
    by_key = {
        str(item.get("key", "")).strip(): item
        for item in raw_fields
        if isinstance(item, dict) and item.get("key")
    }

    normalized: list[dict[str, Any]] = []
    for schema_field in template.fields_schema:
        key = schema_field["key"]
        raw = by_key.get(key, {})

        value = raw.get("value", "")
        if value is None:
            value = ""
        elif not isinstance(value, (str, int, float)):
            value = json.dumps(value, ensure_ascii=False)

        try:
            confidence = float(raw.get("confidence", 0.5 if not value else 0.9))
        except (TypeError, ValueError):
            confidence = 0.75
        confidence = round(max(0.0, min(1.0, confidence)), 2)

        try:
            page = int(raw.get("page", 1) or 1)
        except (TypeError, ValueError):
            page = 1
        page = max(1, min(parsed.page_count, page))

        bbox = _sanitize_bbox(raw.get("bbox"))
        quote = str(raw.get("quote", "") or "").strip()

        # 电子版 PDF 精确回溯原文坐标
        if refine_bbox_from_pdf and parsed.has_text_layer and (quote or str(value).strip()):
            located = locate_text_in_pdf(
                parsed,
                candidates=[quote, str(value)],
                preferred_page=page,
            )
            if located is not None:
                page, bbox = located

        normalized.append(
            {
                "key": key,
                "label": schema_field["label"],
                "field_type": schema_field.get("field_type", "text"),
                "value": value,
                "confidence": confidence,
                "page": page,
                "bbox": bbox,
                "reviewed": False,
                "modified": False,
            }
        )
    return normalized


def _extract_with_gemini(template: Template, parsed: ParsedDocument) -> ExtractionResult:
    """使用 Google Gemini 多模态视觉模型提取结构化字段与 2D 边界框坐标。"""
    if not settings.gemini_configured:
        raise RuntimeError(
            "尚未配置 GEMINI_API_KEY。请在 backend/.env 中填写后再调用 Gemini 引擎，或先切换为「内置演示模式」。"
        )

    from google import genai
    from google.genai import types
    from PIL import Image

    client = genai.Client(api_key=settings.gemini_api_key.strip())

    schema_desc = _build_schema_instructions(template)
    prompt = f"""{template.system_prompt or "你是一位专业的企业文档结构化提取专家。"}

请阅读下面按顺序提供的文档页面图像（共 {parsed.page_count} 页，第 1 张为第 1 页，以此类推），提取所有目标字段并返回严格 JSON。

目标字段 Schema：
{schema_desc}

输出要求（必须严格遵守）：
1. 返回 JSON 对象，顶层格式为 {{"fields": [...]}}。
2. 每个元素包含字段：
   - "key": 对应 Schema 的英文 key
   - "value": 提取出的标准化值（若文档中确实不存在请填空字符串 ""）
   - "quote": 文档中该字段对应的原始连续文本摘录（用于精确定位）
   - "confidence": 0.0 到 1.0 之间的置信度（清晰明确给 0.90~0.99，模糊/推断/缺失请低于 0.78）
   - "page": 所在页码（从 1 开始的整数）
   - "bbox": 该字段值在对应页面图像上的 2D 边界框 [ymin, xmin, ymax, xmax]，归一化到 0~1000 整数坐标；若字段缺失则填 null。
3. 只输出 JSON，不要输出任何额外解释文本。"""

    contents: list[Any] = [prompt]
    images_to_close: list[Image.Image] = []
    try:
        for img_path in parsed.page_image_paths:
            img = Image.open(img_path)
            images_to_close.append(img)
            contents.append(img)

        response = client.models.generate_content(
            model=settings.gemini_model,
            contents=contents,
            config=types.GenerateContentConfig(
                temperature=0.1,
                response_mime_type="application/json",
            ),
        )
    finally:
        for img in images_to_close:
            img.close()

    parsed_json = _safe_parse_json(response.text or "{}")
    raw_fields = parsed_json.get("fields", [])
    fields = _normalize_fields_output(
        template, raw_fields, parsed, refine_bbox_from_pdf=True
    )

    usage = getattr(response, "usage_metadata", None)
    prompt_tokens = int(getattr(usage, "prompt_token_count", 0) or 0)
    completion_tokens = int(getattr(usage, "candidates_token_count", 0) or 0)

    return ExtractionResult(
        provider="gemini",
        model_name=settings.gemini_model,
        fields=fields,
        prompt_tokens=prompt_tokens,
        completion_tokens=completion_tokens,
    )


def _extract_with_deepseek(template: Template, parsed: ParsedDocument) -> ExtractionResult:
    """使用 DeepSeek 抽取电子 PDF 文本结构化字段，并结合 PyMuPDF 反查精确原文坐标。"""
    if not settings.deepseek_configured:
        raise RuntimeError(
            "尚未配置 DEEPSEEK_API_KEY。请在 backend/.env 中填写后再调用 DeepSeek 引擎，或先切换为「内置演示模式」。"
        )
    if not parsed.has_text_layer:
        raise RuntimeError(
            "当前上传的是纯图片或无文本层的扫描件 PDF，DeepSeek 为纯文本模型无法直接识图。请切换为「Gemini 多模态引擎」进行视觉提取与坐标定位。"
        )

    from openai import OpenAI

    client = OpenAI(
        api_key=settings.deepseek_api_key.strip(),
        base_url=settings.deepseek_base_url.strip(),
    )

    doc_text_chunks = []
    for pno, text in sorted(parsed.full_text_by_page.items()):
        doc_text_chunks.append(f"=== 第 {pno} 页 ===\n{text}")
    combined_text = "\n\n".join(doc_text_chunks)

    schema_desc = _build_schema_instructions(template)
    system_msg = (
        f"{template.system_prompt or '你是专业的企业文档结构化信息提取助手。'}\n"
        "请严格按照要求输出 JSON 对象，包含顶层键 fields。"
    )
    user_msg = f"""请从以下文档原文中提取目标字段，并给出每个字段的原文精确摘录 quote 以便系统自动高亮定位。

目标字段 Schema：
{schema_desc}

返回 JSON 格式：
{{
  "fields": [
    {{
      "key": "字段key",
      "value": "标准化提取值",
      "quote": "原文中与该字段值完全一致的连续片段（不要改写，用于坐标高亮匹配）",
      "confidence": 0.95,
      "page": 1
    }}
  ]
}}

文档原文：
{combined_text}"""

    completion = client.chat.completions.create(
        model=settings.deepseek_model,
        messages=[
            {"role": "system", "content": system_msg},
            {"role": "user", "content": user_msg},
        ],
        temperature=0.1,
        response_format={"type": "json_object"},
    )

    content = completion.choices[0].message.content or "{}"
    parsed_json = _safe_parse_json(content)
    raw_fields = parsed_json.get("fields", [])
    fields = _normalize_fields_output(
        template, raw_fields, parsed, refine_bbox_from_pdf=True
    )

    usage = getattr(completion, "usage", None)
    prompt_tokens = int(getattr(usage, "prompt_tokens", 0) or 0)
    completion_tokens = int(getattr(usage, "completion_tokens", 0) or 0)

    return ExtractionResult(
        provider="deepseek",
        model_name=settings.deepseek_model,
        fields=fields,
        prompt_tokens=prompt_tokens,
        completion_tokens=completion_tokens,
    )


# 内置商业样本的预设演示提取结果：
# 故意在每份样本中设置 1~2 个低置信度字段（<0.80）或轻微识别瑕疵，
# 以便客户在演示模式下能直观体验“低置信度预警 + 原文高亮定位 + 人工 Diff 修正”的完整闭环。
DEMO_SAMPLE_PRESETS: dict[str, list[dict[str, Any]]] = {
    "invoice": [
        {"key": "invoice_number", "value": "25442000000189324102", "quote": "25442000000189324102", "confidence": 0.99, "page": 1},
        {"key": "issue_date", "value": "2026-10-18", "quote": "2026-10-18", "confidence": 0.98, "page": 1},
        {"key": "buyer_name", "value": "星辰云帆科技有限公司", "quote": "星辰云帆科技有限公司", "confidence": 0.97, "page": 1},
        {"key": "buyer_tax_id", "value": "91440300MA5F8K219X", "quote": "91440300MA5F8K219X", "confidence": 0.96, "page": 1},
        {"key": "seller_name", "value": "智汇云计算服务有限公司", "quote": "智汇云计算服务有限公司", "confidence": 0.98, "page": 1},
        {"key": "item_summary", "value": "*信息技术服务*企业级AI算力月度订阅费", "quote": "*信息技术服务*企业级AI算力月度订阅费", "confidence": 0.92, "page": 1},
        {"key": "amount_excl_tax", "value": "12800.00", "quote": "12800.00", "confidence": 0.97, "page": 1},
        # 故意设低置信度 + 轻微误差（原票面为 768.00，AI 误判为 788.00），用于展示人工 Diff 纠错闭环
        {"key": "tax_amount", "value": "788.00", "quote": "768.00", "confidence": 0.64, "page": 1},
        {"key": "total_amount", "value": "13568.00", "quote": "13568.00", "confidence": 0.72, "page": 1},
    ],
    "contract": [
        {"key": "contract_title", "value": "企业级智能文档处理系统定制开发协议", "quote": "企业级智能文档处理系统定制开发协议", "confidence": 0.99, "page": 1},
        {"key": "contract_no", "value": "HT-2026-AI-0089", "quote": "HT-2026-AI-0089", "confidence": 0.98, "page": 1},
        {"key": "party_a", "value": "华东供应链管理集团有限公司", "quote": "华东供应链管理集团有限公司", "confidence": 0.97, "page": 1},
        {"key": "party_b", "value": "深瞳数科软件工作室", "quote": "深瞳数科软件工作室", "confidence": 0.97, "page": 1},
        {"key": "contract_amount", "value": "168000.00", "quote": "168000.00", "confidence": 0.95, "page": 1},
        {"key": "effective_date", "value": "2026-11-01", "quote": "2026-11-01", "confidence": 0.96, "page": 1},
        # 位于第 2 页：点击此字段可展示跨页自动跳转 + 高亮定位！
        {"key": "delivery_deadline", "value": "2027-01-15", "quote": "2027-01-15", "confidence": 0.94, "page": 2},
        {"key": "payment_terms", "value": "签约后5个工作日内支付40%，上线验收支付40%，质保期满支付20%", "quote": "签约后5个工作日内支付40%", "confidence": 0.76, "page": 1},
        # 位于第 2 页且设低置信度（原文为 0.1%，AI 误判为 0.5%），展示跨页 Diff 复核
        {"key": "liability_clause", "value": "每逾期一日按合同总额0.5%支付违约金；争议提交甲方所在地人民法院诉讼解决", "quote": "每逾期一日按合同总额0.1%支付违约金", "confidence": 0.61, "page": 2},
    ],
    "resume": [
        {"key": "candidate_name", "value": "林知远", "quote": "林知远", "confidence": 0.99, "page": 1},
        {"key": "target_role", "value": "高级 AI 全栈开发工程师", "quote": "高级 AI 全栈开发工程师", "confidence": 0.98, "page": 1},
        {"key": "phone", "value": "138-0013-8826", "quote": "138-0013-8826", "confidence": 0.99, "page": 1},
        {"key": "email", "value": "linzhiyuan.dev@example.com", "quote": "linzhiyuan.dev@example.com", "confidence": 0.98, "page": 1},
        # 故意设低置信度（原文 6 年，AI 估算成 5）
        {"key": "years_experience", "value": "5", "quote": "6年全栈与AI应用研发经验", "confidence": 0.68, "page": 1},
        {"key": "education", "value": "浙江大学 · 计算机科学与技术 · 硕士", "quote": "浙江大学 · 计算机科学与技术 · 硕士", "confidence": 0.97, "page": 1},
        {"key": "latest_company", "value": "极光智能科技有限公司 · 资深后端研发", "quote": "极光智能科技有限公司 · 资深后端研发", "confidence": 0.95, "page": 1},
        {"key": "core_skills", "value": "Python, FastAPI, TypeScript, React, LLM Agent, RAG, PostgreSQL", "quote": "Python, FastAPI, TypeScript, React, LLM Agent, RAG, PostgreSQL", "confidence": 0.94, "page": 1},
        {"key": "expected_salary", "value": "35K-42K · 15薪", "quote": "35K-42K · 15薪", "confidence": 0.74, "page": 1},
    ],
}


DEMO_SAMPLE_PRESETS_EN: dict[str, list[dict[str, Any]]] = {
    "invoice": [
        {"key": "invoice_number", "value": "INV-2026-88412", "quote": "INV-2026-88412", "confidence": 0.99, "page": 1},
        {"key": "issue_date", "value": "2026-10-18", "quote": "2026-10-18", "confidence": 0.98, "page": 1},
        {"key": "buyer_name", "value": "Northstar Retail Group LLC", "quote": "Northstar Retail Group LLC", "confidence": 0.98, "page": 1},
        {"key": "buyer_tax_id", "value": "US-82-4791035", "quote": "US-82-4791035", "confidence": 0.96, "page": 1},
        {"key": "seller_name", "value": "ACME CLOUD SOLUTIONS INC.", "quote": "ACME CLOUD SOLUTIONS INC.", "confidence": 0.99, "page": 1},
        {"key": "item_summary", "value": "Enterprise AI Compute Cluster - Monthly Subscription", "quote": "Enterprise AI Compute Cluster - Monthly Subscription", "confidence": 0.95, "page": 1},
        {"key": "amount_excl_tax", "value": "12800.00", "quote": "12800.00", "confidence": 0.97, "page": 1},
        # 故意设置低置信度与细微偏差（原文 1024.00，AI 误识为 1084.00）用于英文演示人工 Diff 纠偏
        {"key": "tax_amount", "value": "1084.00", "quote": "1024.00", "confidence": 0.63, "page": 1},
        {"key": "total_amount", "value": "13824.00", "quote": "13824.00", "confidence": 0.74, "page": 1},
    ],
    "contract": [
        {"key": "contract_title", "value": "Master AI Document Automation Agreement", "quote": "Master AI Document Automation Agreement", "confidence": 0.99, "page": 1},
        {"key": "contract_no", "value": "MSA-2026-AI-089", "quote": "MSA-2026-AI-089", "confidence": 0.98, "page": 1},
        {"key": "party_a", "value": "Pacific Logistics Corporation", "quote": "Pacific Logistics Corporation", "confidence": 0.97, "page": 1},
        {"key": "party_b", "value": "DeepSight AI Studio LLC", "quote": "DeepSight AI Studio LLC", "confidence": 0.98, "page": 1},
        {"key": "contract_amount", "value": "168000.00", "quote": "168000.00", "confidence": 0.96, "page": 1},
        {"key": "effective_date", "value": "2026-11-01", "quote": "2026-11-01", "confidence": 0.97, "page": 1},
        {"key": "delivery_deadline", "value": "2027-01-15", "quote": "2027-01-15", "confidence": 0.95, "page": 2},
        {"key": "payment_terms", "value": "40% upfront within 5 business days of signing, 40% upon UAT acceptance, and 20% after 90-day warranty.", "quote": "40% upfront within 5 business days of signing", "confidence": 0.77, "page": 1},
        # 第 2 页低置信度（原文 0.1%，AI 误判为 0.5%）
        {"key": "liability_clause", "value": "0.5% of total contract value per delayed day, capped at 10%; binding arbitration in Seattle, Washington under AAA rules.", "quote": "0.1% of total contract value per delayed day", "confidence": 0.62, "page": 2},
    ],
    "resume": [
        {"key": "candidate_name", "value": "Alex Mercer", "quote": "Alex Mercer", "confidence": 0.99, "page": 1},
        {"key": "target_role", "value": "Senior AI Full-Stack Engineer", "quote": "Senior AI Full-Stack Engineer", "confidence": 0.98, "page": 1},
        {"key": "phone", "value": "+1 (415) 890-4421", "quote": "+1 (415) 890-4421", "confidence": 0.99, "page": 1},
        {"key": "email", "value": "alex.mercer.dev@example.com", "quote": "alex.mercer.dev@example.com", "confidence": 0.99, "page": 1},
        # 低置信度演示（原文 7 years，AI 估算成 6）
        {"key": "years_experience", "value": "6", "quote": "7 years of full-stack & applied AI experience", "confidence": 0.67, "page": 1},
        {"key": "education", "value": "Carnegie Mellon University - M.S. in Computer Science", "quote": "Carnegie Mellon University - M.S. in Computer Science", "confidence": 0.97, "page": 1},
        {"key": "latest_company", "value": "Aurora Intelligent Systems - Staff AI Engineer", "quote": "Aurora Intelligent Systems - Staff AI Engineer", "confidence": 0.96, "page": 1},
        {"key": "core_skills", "value": "Python, FastAPI, TypeScript, React, Gemini Vision, DeepSeek, PostgreSQL, Docker", "quote": "Python, FastAPI, TypeScript, React, Gemini Vision, DeepSeek, PostgreSQL, Docker", "confidence": 0.95, "page": 1},
        {"key": "expected_salary", "value": "$165K - $185K USD", "quote": "$165K - $185K USD", "confidence": 0.75, "page": 1},
    ],
}


def _extract_with_demo(
    template: Template,
    parsed: ParsedDocument,
    demo_sample_key: str | None = None,
    lang: str = "zh",
) -> ExtractionResult:
    """内置演示引擎：为中英商业样本提供毫秒级真实坐标定位演示，也支持自定义上传文档的规则兜底提取。"""
    presets = DEMO_SAMPLE_PRESETS_EN if lang == "en" else DEMO_SAMPLE_PRESETS
    if demo_sample_key and demo_sample_key in presets:
        raw_fields = presets[demo_sample_key]
        fields = _normalize_fields_output(
            template, raw_fields, parsed, refine_bbox_from_pdf=True
        )
        return ExtractionResult(
            provider="demo",
            model_name="builtin-demo-engine",
            fields=fields,
            prompt_tokens=620,
            completion_tokens=280,
        )

    # 若用户在 Demo 模式下上传了非内置文件，尝试基于文本关键词匹配或生成可读演示数据
    raw_fields: list[dict[str, Any]] = []
    for idx, schema_field in enumerate(template.fields_schema):
        key = schema_field["key"]
        label = schema_field["label"]
        example = schema_field.get("example", "")
        matched_val = ""
        matched_quote = ""
        matched_page = 1
        conf = 0.72

        if parsed.has_text_layer:
            # 简单尝试按“字段名：值”格式在文档行中提取
            for line in parsed.lines:
                if label in line.text:
                    parts = re.split(r"[:：]", line.text, maxsplit=1)
                    if len(parts) == 2 and parts[1].strip():
                        matched_val = parts[1].strip()
                        matched_quote = matched_val
                        matched_page = line.page
                        conf = 0.88
                        break

        if not matched_val:
            matched_val = example or f"[演示模式未匹配:{label}]"
            conf = 0.62

        # 无坐标时给一个错落分布的示意框，方便演示交互
        fallback_y = min(860.0, 120.0 + idx * 75.0)
        raw_fields.append(
            {
                "key": key,
                "value": matched_val,
                "quote": matched_quote,
                "confidence": conf,
                "page": matched_page,
                "bbox": [fallback_y, 110.0, fallback_y + 38.0, 620.0],
            }
        )

    fields = _normalize_fields_output(
        template, raw_fields, parsed, refine_bbox_from_pdf=True
    )
    return ExtractionResult(
        provider="demo",
        model_name="builtin-demo-engine",
        fields=fields,
        prompt_tokens=450,
        completion_tokens=210,
    )
