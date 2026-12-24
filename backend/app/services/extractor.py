"""Model-Agnostic 多模态与文本混合提取引擎：统一封装 OpenAI、Gemini、Claude、Custom/Self-Hosted 与内置 Demo 模式。"""

from __future__ import annotations

import base64
import json
import mimetypes
import re
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from app.config import settings
from app.models import Template
from app.services.pdf_parser import ParsedDocument, locate_text_in_pdf
from app.services.runtime_byok import RuntimeBYOK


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


def resolve_provider(
    requested: str,
    parsed: ParsedDocument,
    runtime_byok: RuntimeBYOK | None = None,
    allow_demo_fallback: bool = True,
) -> str:
    """根据用户请求、前端临时 BYOK 与服务端 Key 配置自动选择最合适的提取引擎。

    当 allow_demo_fallback=False（真实业务文件上传的 auto 模式）且没有任何可用模型时，
    不再静默降级为 demo 引擎，而是显式报错要求配置模型。
    """
    req = (requested or "auto").strip().lower()
    # 向下兼容旧版 deepseek 参数，自动映射到 custom OpenAI-Compatible 引擎
    if req == "deepseek":
        return "custom"
    if req in ("openai", "gemini", "claude", "custom", "demo"):
        return req

    # auto 模式优先级：前端临时 BYOK -> 服务端多模态引擎 -> 服务端自定义引擎 -> Demo（仅允许回退时）
    if runtime_byok and runtime_byok.is_active:
        if runtime_byok.provider != "custom" or parsed.has_text_layer:
            return runtime_byok.provider
    if settings.openai_configured:
        return "openai"
    if settings.gemini_configured:
        return "gemini"
    if settings.claude_configured:
        return "claude"
    if settings.custom_configured and parsed.has_text_layer:
        return "custom"
    if allow_demo_fallback:
        return "demo"

    raise ValueError(
        "当前未配置可用的 AI 提取模型，无法对真实上传文件执行自动提取。"
        "请先配置服务端模型 Key 或在页面右上角设置 BYOK API Key；如需免配置体验请使用内置商业样本。"
    )


def extract_document_fields(
    template: Template,
    parsed: ParsedDocument,
    provider: str = "auto",
    demo_sample_key: str | None = None,
    lang: str = "zh",
    runtime_byok: RuntimeBYOK | None = None,
    allow_demo_fallback: bool | None = None,
) -> ExtractionResult:
    """统一文档字段提取入口。"""
    effective_fallback = (
        allow_demo_fallback if allow_demo_fallback is not None else bool(demo_sample_key)
    )
    chosen = resolve_provider(
        provider,
        parsed,
        runtime_byok=runtime_byok,
        allow_demo_fallback=effective_fallback,
    )
    started = time.perf_counter()

    if chosen == "openai":
        result = _extract_with_openai(template, parsed, runtime_byok=runtime_byok)
    elif chosen == "gemini":
        result = _extract_with_gemini(template, parsed, runtime_byok=runtime_byok)
    elif chosen == "claude":
        result = _extract_with_claude(template, parsed, runtime_byok=runtime_byok)
    elif chosen == "custom":
        result = _extract_with_custom(template, parsed, runtime_byok=runtime_byok)
    else:
        result = _extract_with_demo(
            template, parsed, demo_sample_key=demo_sample_key, lang=lang
        )

    result.processing_ms = max(1, int((time.perf_counter() - started) * 1000))
    return result


def _encode_image_base64(image_path: str | Path) -> tuple[str, str]:
    """将本地页面图像编码为 Base64 字符串及对应 MIME 类型。"""
    path = Path(image_path)
    mime_type, _ = mimetypes.guess_type(path.name)
    mime_type = mime_type or "image/png"
    b64 = base64.b64encode(path.read_bytes()).decode("ascii")
    return mime_type, b64


def _build_schema_instructions(template: Template) -> str:
    """将模板的 fields_schema 转化为清晰的提示词清单（支持扁平字段与多行 table 明细表）。"""
    lines = []
    for item in template.fields_schema:
        req_tag = "必填" if item.get("required") else "选填"
        ftype = item.get("field_type", "text")
        if ftype == "table":
            cols = item.get("columns") or []
            col_desc = ", ".join(
                f"{c.get('key')}({c.get('label', c.get('key'))})" for c in cols
            )
            lines.append(
                f"- key: `{item['key']}` | 名称: {item['label']} | 类型: table (JSON 对象数组) "
                f"| {req_tag} | 列定义: [{col_desc}] | 说明: {item.get('description', '')} "
                f"| 注意: value 必须为对象数组，每行可附带 `_quote` 字段用于原文行级坐标定位"
            )
        else:
            lines.append(
                f"- key: `{item['key']}` | 名称: {item['label']} | 类型: {ftype} "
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
    - 若文档为电子版 PDF，优先用原文摘录 (quote) 或字段值做 pypdfium2 字符级坐标精修；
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
        ftype = schema_field.get("field_type", "text")
        raw = by_key.get(key, {})

        try:
            page = int(raw.get("page", 1) or 1)
        except (TypeError, ValueError):
            page = 1
        page = max(1, min(parsed.page_count, page))

        bbox = _sanitize_bbox(raw.get("bbox"))
        quote = str(raw.get("quote", "") or "").strip()

        if ftype == "table":
            raw_rows = raw.get("value", [])
            if isinstance(raw_rows, str):
                try:
                    raw_rows = json.loads(raw_rows)
                except Exception:
                    raw_rows = []
            if not isinstance(raw_rows, list):
                raw_rows = []

            col_defs = schema_field.get("columns") or []
            col_keys = [str(c.get("key")) for c in col_defs if isinstance(c, dict) and c.get("key")]

            clean_rows: list[dict[str, Any]] = []
            row_bboxes: list[list[float]] = []
            for row in raw_rows:
                if not isinstance(row, dict):
                    continue
                clean_row: dict[str, Any] = {}
                keys_to_copy = col_keys if col_keys else [k for k in row.keys() if not str(k).startswith("_")]
                for ck in keys_to_copy:
                    v = row.get(ck, "")
                    clean_row[ck] = "" if v is None else str(v)

                row_page = page
                try:
                    if row.get("_page"):
                        row_page = max(1, min(parsed.page_count, int(row["_page"])))
                except (TypeError, ValueError):
                    pass
                row_bbox = _sanitize_bbox(row.get("_bbox"))
                row_quote = str(row.get("_quote") or "").strip()

                if refine_bbox_from_pdf and parsed.has_text_layer:
                    candidates = [row_quote]
                    for ck in keys_to_copy[:2]:
                        if clean_row.get(ck):
                            candidates.append(str(clean_row[ck]))
                    located_row = locate_text_in_pdf(
                        parsed,
                        candidates=[c for c in candidates if c],
                        preferred_page=row_page,
                    )
                    if located_row is not None:
                        row_page, row_bbox = located_row

                clean_row["_page"] = row_page
                clean_row["_bbox"] = row_bbox
                if row_bbox:
                    row_bboxes.append(row_bbox)
                clean_rows.append(clean_row)

            # 整张表的默认高亮框取全部行 bbox 的外接并集
            if row_bboxes:
                bbox = [
                    round(min(b[0] for b in row_bboxes), 1),
                    round(min(b[1] for b in row_bboxes), 1),
                    round(max(b[2] for b in row_bboxes), 1),
                    round(max(b[3] for b in row_bboxes), 1),
                ]
                page = int(clean_rows[0].get("_page", page))

            try:
                confidence = float(raw.get("confidence", 0.92 if clean_rows else 0.65))
            except (TypeError, ValueError):
                confidence = 0.85
            confidence = round(max(0.0, min(1.0, confidence)), 2)

            normalized.append(
                {
                    "key": key,
                    "label": schema_field["label"],
                    "field_type": "table",
                    "value": clean_rows,
                    "confidence": confidence,
                    "page": page,
                    "bbox": bbox,
                    "reviewed": False,
                    "modified": False,
                }
            )
            continue

        value = raw.get("value", "")
        if value is None:
            value = ""
        elif key == "container_numbers" and isinstance(value, list):
            value = ", ".join(map(str, value))
        elif not isinstance(value, (str, int, float)):
            value = json.dumps(value, ensure_ascii=False)

        try:
            confidence = float(raw.get("confidence", 0.5 if not value else 0.9))
        except (TypeError, ValueError):
            confidence = 0.75
        confidence = round(max(0.0, min(1.0, confidence)), 2)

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
                "field_type": ftype,
                "value": value,
                "confidence": confidence,
                "page": page,
                "bbox": bbox,
                "reviewed": False,
                "modified": False,
            }
        )
    if getattr(template, "id", "") == "tpl_bill_of_lading":
        from app.services.bol import normalize_bol
        normalize_bol(normalized)
    return normalized


def _extract_with_gemini(
    template: Template,
    parsed: ParsedDocument,
    runtime_byok: RuntimeBYOK | None = None,
) -> ExtractionResult:
    """使用 Google Gemini 多模态视觉模型提取结构化字段与 2D 边界框坐标。"""
    use_runtime = runtime_byok is not None and runtime_byok.has_provider("gemini")
    api_key = runtime_byok.api_key if use_runtime and runtime_byok else settings.gemini_api_key.strip()
    model_name = (
        (runtime_byok.model if use_runtime and runtime_byok and runtime_byok.model else None)
        or settings.gemini_model
    )
    if not api_key:
        raise RuntimeError(
            "尚未配置 GEMINI_API_KEY。请在顶部 BYOK 弹窗临时填写或配置 backend/.env，或先切换为「内置演示模式」。"
        )

    from app.services.gemini import gemini_client
    from google.genai import types
    from PIL import Image

    client = gemini_client(api_key)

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
            model=model_name,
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
        model_name=model_name,
        fields=fields,
        prompt_tokens=prompt_tokens,
        completion_tokens=completion_tokens,
    )


def _extract_with_openai(
    template: Template,
    parsed: ParsedDocument,
    runtime_byok: RuntimeBYOK | None = None,
) -> ExtractionResult:
    """使用 OpenAI 多模态视觉模型提取结构化字段与 2D 边界框坐标。"""
    use_runtime = runtime_byok is not None and runtime_byok.has_provider("openai")
    api_key = runtime_byok.api_key if use_runtime and runtime_byok else settings.openai_api_key.strip()
    base_url = (
        (runtime_byok.base_url if use_runtime and runtime_byok and runtime_byok.base_url else None)
        or settings.openai_base_url.strip()
        or "https://api.openai.com/v1"
    )
    model_name = (
        (runtime_byok.model if use_runtime and runtime_byok and runtime_byok.model else None)
        or settings.openai_model
    )
    if not api_key:
        raise RuntimeError(
            "OPENAI_API_KEY is not configured. Enter a session key via BYOK Settings, add it to backend/.env, or switch to Built-in Demo Mode."
        )

    from openai import OpenAI

    client = OpenAI(
        api_key=api_key,
        base_url=base_url,
    )

    schema_desc = _build_schema_instructions(template)
    prompt = f"""{template.system_prompt or "You are an enterprise intelligent document extraction specialist."}

Inspect the provided document page images in order ({parsed.page_count} page(s) total, starting at page 1) and extract all target fields as strict JSON.

Target Field Schema:
{schema_desc}

Output Requirements (strictly enforced):
1. Return a JSON object with top-level key {{"fields": [...]}}.
2. Each item must contain:
   - "key": exact schema field key
   - "value": normalized extracted value (empty string "" if not present)
   - "quote": exact verbatim contiguous text snippet from the document for coordinate grounding
   - "confidence": float between 0.0 and 1.0 (0.90-0.99 if clear; < 0.78 if ambiguous/inferred/missing)
   - "page": 1-based page number
   - "bbox": 2D bounding box [ymin, xmin, ymax, xmax] normalized to 0-1000 integers, or null if missing
3. Output JSON only, with no extra commentary."""

    user_content: list[dict[str, Any]] = [{"type": "text", "text": prompt}]
    for img_path in parsed.page_image_paths:
        mime_type, b64 = _encode_image_base64(img_path)
        user_content.append(
            {
                "type": "image_url",
                "image_url": {"url": f"data:{mime_type};base64,{b64}", "detail": "high"},
            }
        )

    completion = client.chat.completions.create(
        model=model_name,
        messages=[
            {"role": "user", "content": user_content},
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
        provider="openai",
        model_name=model_name,
        fields=fields,
        prompt_tokens=prompt_tokens,
        completion_tokens=completion_tokens,
    )


def _extract_with_claude(
    template: Template,
    parsed: ParsedDocument,
    runtime_byok: RuntimeBYOK | None = None,
) -> ExtractionResult:
    """使用 Anthropic Claude Messages API 多模态视觉提取结构化字段（零额外 SDK 依赖，复用 httpx）。"""
    use_runtime = runtime_byok is not None and runtime_byok.has_provider("claude")
    api_key = runtime_byok.api_key if use_runtime and runtime_byok else settings.anthropic_api_key.strip()
    base_url = (
        (runtime_byok.base_url if use_runtime and runtime_byok and runtime_byok.base_url else None)
        or settings.anthropic_base_url.rstrip("/")
        or "https://api.anthropic.com"
    )
    model_name = (
        (runtime_byok.model if use_runtime and runtime_byok and runtime_byok.model else None)
        or settings.anthropic_model
    )
    if not api_key:
        raise RuntimeError(
            "ANTHROPIC_API_KEY is not configured. Enter a session key via BYOK Settings, add it to backend/.env, or switch to Built-in Demo Mode."
        )

    import httpx

    schema_desc = _build_schema_instructions(template)
    prompt = f"""{template.system_prompt or "You are an enterprise intelligent document extraction specialist."}

Inspect the provided document page images in order ({parsed.page_count} page(s) total, starting at page 1) and extract all target fields as strict JSON.

Target Field Schema:
{schema_desc}

Output Requirements (strictly enforced):
1. Return a JSON object with top-level key {{"fields": [...]}}.
2. Each item must contain:
   - "key": exact schema field key
   - "value": normalized extracted value (empty string "" if not present)
   - "quote": exact verbatim contiguous text snippet from the document for coordinate grounding
   - "confidence": float between 0.0 and 1.0 (0.90-0.99 if clear; < 0.78 if ambiguous/inferred/missing)
   - "page": 1-based page number
   - "bbox": 2D bounding box [ymin, xmin, ymax, xmax] normalized to 0-1000 integers, or null if missing
3. Output JSON only, with no markdown fences or extra text."""

    content_blocks: list[dict[str, Any]] = []
    for img_path in parsed.page_image_paths:
        mime_type, b64 = _encode_image_base64(img_path)
        content_blocks.append(
            {
                "type": "image",
                "source": {
                    "type": "base64",
                    "media_type": mime_type,
                    "data": b64,
                },
            }
        )
    content_blocks.append({"type": "text", "text": prompt})

    resp = httpx.post(
        f"{base_url.rstrip('/')}/v1/messages",
        headers={
            "x-api-key": api_key,
            "anthropic-version": "2023-06-01",
            "content-type": "application/json",
        },
        json={
            "model": model_name,
            "max_tokens": 4096,
            "temperature": 0.1,
            "messages": [{"role": "user", "content": content_blocks}],
        },
        timeout=90.0,
    )
    resp.raise_for_status()
    data = resp.json()

    text_parts = [
        block.get("text", "")
        for block in data.get("content", [])
        if isinstance(block, dict) and block.get("type") == "text"
    ]
    parsed_json = _safe_parse_json("\n".join(text_parts) or "{}")
    raw_fields = parsed_json.get("fields", [])
    fields = _normalize_fields_output(
        template, raw_fields, parsed, refine_bbox_from_pdf=True
    )

    usage = data.get("usage", {}) if isinstance(data, dict) else {}
    prompt_tokens = int(usage.get("input_tokens", 0) or 0)
    completion_tokens = int(usage.get("output_tokens", 0) or 0)

    return ExtractionResult(
        provider="claude",
        model_name=model_name,
        fields=fields,
        prompt_tokens=prompt_tokens,
        completion_tokens=completion_tokens,
    )


def _extract_with_custom(
    template: Template,
    parsed: ParsedDocument,
    runtime_byok: RuntimeBYOK | None = None,
) -> ExtractionResult:
    """使用自定义或私有化部署的 OpenAI-Compatible 引擎（如 Ollama / vLLM / Azure / 可选低成本模型）抽取电子 PDF 字段。"""
    use_runtime = runtime_byok is not None and runtime_byok.has_provider("custom")
    api_key = (
        (runtime_byok.api_key if use_runtime and runtime_byok else None)
        or settings.effective_custom_api_key
        or "not-required"
    )
    base_url = (
        (runtime_byok.base_url if use_runtime and runtime_byok and runtime_byok.base_url else None)
        or settings.effective_custom_base_url
    )
    model_name = (
        (runtime_byok.model if use_runtime and runtime_byok and runtime_byok.model else None)
        or settings.effective_custom_model
    )
    if not (use_runtime or settings.custom_configured):
        raise RuntimeError(
            "Custom / Self-Hosted LLM is not configured. Configure it in BYOK Settings, set CUSTOM_LLM_BASE_URL & CUSTOM_LLM_MODEL in backend/.env, or switch to Built-in Demo Mode."
        )
    if not parsed.has_text_layer:
        raise RuntimeError(
            "This file has no selectable text layer (scanned PDF or image). Please use a Vision-capable provider (OpenAI, Gemini, or Claude) for multimodal extraction."
        )

    from openai import OpenAI

    client = OpenAI(
        api_key=api_key,
        base_url=base_url,
    )

    doc_text_chunks = []
    for pno, text in sorted(parsed.full_text_by_page.items()):
        doc_text_chunks.append(f"=== Page {pno} ===\n{text}")
    combined_text = "\n\n".join(doc_text_chunks)

    schema_desc = _build_schema_instructions(template)
    system_msg = (
        f"{template.system_prompt or 'You are an enterprise structured document extraction assistant.'}\n"
        "Strictly return a JSON object with top-level key `fields`."
    )
    user_msg = f"""Extract the target fields from the document text below and provide the exact verbatim `quote` for each field so the workbench can highlight its coordinates.

Target Field Schema:
{schema_desc}

Return JSON format:
{{
  "fields": [
    {{
      "key": "field_key",
      "value": "normalized value",
      "quote": "exact contiguous snippet from source text (do not paraphrase)",
      "confidence": 0.95,
      "page": 1
    }}
  ]
}}

Document Text:
{combined_text}"""

    completion = client.chat.completions.create(
        model=model_name,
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
        provider="custom",
        model_name=model_name,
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
        # 故意设低置信度 + 轻微误差（原票面为 768.00，AI 误判为 788.00），用于展示人工 Diff 纠错与财务勾稽告警闭环
        {"key": "tax_amount", "value": "788.00", "quote": "768.00", "confidence": 0.64, "page": 1},
        {"key": "total_amount", "value": "13568.00", "quote": "13568.00", "confidence": 0.72, "page": 1},
        {
            "key": "line_items",
            "value": [
                {
                    "description": "*信息技术服务*企业级AI算力月度订阅费",
                    "qty": "1",
                    "unit_price": "9800.00",
                    "amount": "9800.00",
                    "_quote": "*信息技术服务*企业级AI算力月度订阅费",
                    "_page": 1,
                },
                {
                    "description": "*信息技术服务*高速对象存储服务",
                    "qty": "2",
                    "unit_price": "900.00",
                    "amount": "1800.00",
                    "_quote": "*信息技术服务*高速对象存储服务",
                    "_page": 1,
                },
                {
                    "description": "*信息技术服务*7×24专属SLA技术支持",
                    "qty": "1",
                    "unit_price": "1200.00",
                    "amount": "1200.00",
                    "_quote": "*信息技术服务*7×24专属SLA技术支持",
                    "_page": 1,
                },
            ],
            "quote": "*信息技术服务*企业级AI算力月度订阅费",
            "confidence": 0.94,
            "page": 1,
        },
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
        # 故意设置低置信度与细微偏差（原文 1024.00，AI 误识为 1084.00）用于英文演示人工 Diff 纠偏与财务勾稽告警
        {"key": "tax_amount", "value": "1084.00", "quote": "1024.00", "confidence": 0.63, "page": 1},
        {"key": "total_amount", "value": "13824.00", "quote": "13824.00", "confidence": 0.74, "page": 1},
        {
            "key": "line_items",
            "value": [
                {
                    "description": "Enterprise AI Compute Cluster - Monthly Subscription",
                    "qty": "1",
                    "unit_price": "9800.00",
                    "amount": "9800.00",
                    "_quote": "Enterprise AI Compute Cluster - Monthly Subscription",
                    "_page": 1,
                },
                {
                    "description": "High-Speed Object Storage (NVMe 2TB Tier)",
                    "qty": "2",
                    "unit_price": "900.00",
                    "amount": "1800.00",
                    "_quote": "High-Speed Object Storage (NVMe 2TB Tier)",
                    "_page": 1,
                },
                {
                    "description": "24/7 Priority Enterprise SLA & Onboarding Support",
                    "qty": "1",
                    "unit_price": "1200.00",
                    "amount": "1200.00",
                    "_quote": "24/7 Priority Enterprise SLA & Onboarding Support",
                    "_page": 1,
                },
            ],
            "quote": "Enterprise AI Compute Cluster - Monthly Subscription",
            "confidence": 0.95,
            "page": 1,
        },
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
        {"key": "core_skills", "value": "Python, FastAPI, TypeScript, React, OpenAI, Gemini, Claude, PostgreSQL, Docker", "quote": "Python, FastAPI, TypeScript, React, OpenAI, Gemini, Claude, PostgreSQL, Docker", "confidence": 0.95, "page": 1},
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

    # 非内置样本（真实上传文件）仅做保守文本层规则匹配：
    # 提取不到的字段严格置空（confidence=0.0, bbox=None），严禁回填模板示例值或伪造坐标。
    raw_fields: list[dict[str, Any]] = []
    for schema_field in template.fields_schema:
        key = schema_field["key"]
        label = schema_field["label"]
        ftype = schema_field.get("field_type", "text")

        if ftype == "table":
            raw_fields.append(
                {
                    "key": key,
                    "value": [],
                    "quote": "",
                    "confidence": 0.0,
                    "page": 1,
                    "bbox": None,
                }
            )
            continue

        matched_val = ""
        matched_quote = ""
        matched_page = 1
        conf = 0.0

        if parsed.has_text_layer:
            # 仅尝试按“字段名：值”格式在电子文本层中做真实匹配
            for line in parsed.lines:
                if label in line.text:
                    parts = re.split(r"[:：]", line.text, maxsplit=1)
                    if len(parts) == 2 and parts[1].strip():
                        matched_val = parts[1].strip()
                        matched_quote = matched_val
                        matched_page = line.page
                        conf = 0.85
                        break

        raw_fields.append(
            {
                "key": key,
                "value": matched_val,
                "quote": matched_quote,
                "confidence": conf,
                "page": matched_page,
                "bbox": None,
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
