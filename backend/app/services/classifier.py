"""文档类型自动识别与模板智能路由引擎（Auto-Classify & Route）。

支持两种模式：
1. LLM 视觉/文本零样本分类（当服务端或前端临时 BYOK 配置了真实模型 Key 时）
2. 零 Key 极速启发式多语言特征打分器（毫秒级识别发票/合同/简历/运单及用户自定义模板）
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any

from app.config import settings
from app.models import Template
from app.services.extractor import _encode_image_base64, _safe_parse_json, resolve_provider
from app.services.pdf_parser import ParsedDocument
from app.services.runtime_byok import RuntimeBYOK


@dataclass
class ClassificationResult:
    """自动分类路由结果。"""

    template_id: str
    template_name: str
    confidence: float
    reason: str
    method: str  # "llm" | "heuristic"


# 内置场景多语言强特征词典（支持中英文混合单据）
CATEGORY_KEYWORDS: dict[str, list[tuple[str, float]]] = {
    "finance": [
        ("发票", 4.0),
        ("invoice", 4.0),
        ("价税合计", 3.5),
        ("税额", 2.5),
        ("sales tax", 3.0),
        ("vat", 2.5),
        ("subtotal", 2.5),
        ("total due", 3.0),
        ("bill to", 2.5),
        ("购买方", 2.5),
        ("销售方", 2.5),
        ("receipt", 2.5),
        ("收据", 2.5),
        ("tax id", 2.0),
        ("纳税人识别号", 3.0),
    ],
    "legal": [
        ("合同", 3.5),
        ("协议", 3.0),
        ("agreement", 4.0),
        ("contract", 3.5),
        ("甲方", 3.5),
        ("乙方", 3.5),
        ("party a", 3.0),
        ("party b", 3.0),
        ("违约金", 3.0),
        ("arbitration", 3.0),
        ("liability", 2.5),
        ("effective date", 2.5),
        ("签署", 2.0),
        ("msa", 3.0),
        ("terms and conditions", 2.5),
    ],
    "hr": [
        ("简历", 4.5),
        ("resume", 4.5),
        ("curriculum vitae", 4.0),
        ("工作经历", 3.5),
        ("work experience", 3.5),
        ("education", 2.5),
        ("学历", 2.5),
        ("求职意向", 3.5),
        ("核心技能", 2.5),
        ("skills", 2.0),
        ("candidate", 2.5),
        ("期望薪资", 3.0),
        ("github", 1.5),
    ],
    "logistics": [
        ("运单", 4.0),
        ("bill of lading", 4.5),
        ("waybill", 4.0),
        ("awb", 3.5),
        ("consignee", 3.5),
        ("shipper", 3.0),
        ("集装箱", 3.5),
        ("提单", 4.0),
        ("port of loading", 3.5),
        ("customs", 2.5),
        ("报关", 3.5),
    ],
}


def classify_document_template(
    parsed: ParsedDocument,
    templates: list[Template],
    filename: str = "",
    provider: str = "auto",
    runtime_byok: RuntimeBYOK | None = None,
) -> ClassificationResult:
    """根据文档首页内容与文件名，自动选择最匹配的提取模板。"""
    if not templates:
        raise ValueError("当前系统没有任何可用的提取模板")

    if len(templates) == 1:
        tpl = templates[0]
        return ClassificationResult(
            template_id=tpl.id,
            template_name=tpl.name,
            confidence=1.0,
            reason="Only one template available in workspace",
            method="heuristic",
        )

    chosen = resolve_provider(provider, parsed, runtime_byok=runtime_byok)
    if chosen in ("openai", "gemini", "claude", "custom"):
        try:
            return _classify_with_llm(parsed, templates, filename, chosen, runtime_byok)
        except Exception:
            # LLM 分类异常时平滑降级到启发式分类，确保不阻断上传主流程
            pass

    return _classify_heuristic(parsed, templates, filename)


def _classify_heuristic(
    parsed: ParsedDocument,
    templates: list[Template],
    filename: str = "",
) -> ClassificationResult:
    """基于文档首页文本、文件名和模板 Schema 的多语言加权打分器。"""
    first_page_text = parsed.full_text_by_page.get(1, "") if parsed.full_text_by_page else ""
    sample_text = f"{filename}\n{first_page_text[:4000]}".lower()

    best_tpl = templates[0]
    best_score = -1.0
    best_hits: list[str] = []
    scores: list[float] = []

    for tpl in templates:
        score = 0.0
        hits: list[str] = []

        # 1. 按分类词典打分
        cat_kws = CATEGORY_KEYWORDS.get((tpl.category or "").lower(), [])
        for kw, weight in cat_kws:
            if kw in sample_text:
                score += weight
                if len(hits) < 4:
                    hits.append(kw)

        # 2. 按模板名称与字段 label 关键词打分（照顾用户自定义模板）
        for field_def in tpl.fields_schema or []:
            lbl = str(field_def.get("label") or "").strip().lower()
            if len(lbl) >= 2 and lbl in sample_text:
                score += 1.5
                if len(hits) < 4 and lbl not in hits:
                    hits.append(lbl)

        # 3. 文件名弱提示加权
        fname_l = filename.lower()
        is_bol = re.search(r"(?<![a-z])(?:bill[\W_]*of[\W_]*lading|waybill|bol|[mh]?bl|awb)(?![a-z])", fname_l)
        if tpl.category == "finance" and not is_bol and any(w in fname_l for w in ("inv", "发票", "receipt", "bill")):
            score += 3.0
        elif tpl.category == "legal" and any(w in fname_l for w in ("contract", "msa", "agreement", "合同", "协议")):
            score += 3.0
        elif tpl.category == "hr" and any(w in fname_l for w in ("resume", "cv", "简历")):
            score += 3.0
        elif tpl.category == "logistics" and (is_bol or "运单" in fname_l or "提单" in fname_l):
            score += 3.0

        scores.append(score)
        if score > best_score:
            best_score = score
            best_tpl = tpl
            best_hits = hits

    sorted_scores = sorted(scores, reverse=True)
    second_score = sorted_scores[1] if len(sorted_scores) > 1 else 0.0

    if best_score <= 0:
        confidence = 0.55
        reason = f"Defaulted to {best_tpl.name} (no strong text cues on page 1)"
    else:
        margin = best_score - second_score
        confidence = round(min(0.99, max(0.68, 0.72 + margin * 0.035 + min(best_score, 12) * 0.012)), 2)
        kw_str = ", ".join(best_hits[:3]) if best_hits else best_tpl.category
        reason = f"Matched cues: {kw_str}"

    return ClassificationResult(
        template_id=best_tpl.id,
        template_name=best_tpl.name,
        confidence=confidence,
        reason=reason,
        method="heuristic",
    )


def _classify_with_llm(
    parsed: ParsedDocument,
    templates: list[Template],
    filename: str,
    provider: str,
    runtime_byok: RuntimeBYOK | None = None,
) -> ClassificationResult:
    """使用当前已激活的真实 LLM（支持视觉或文本）对文档首页执行快速模板路由。"""
    tpl_catalog = "\n".join(
        f"- id: `{t.id}` | name: {t.name} | category: {t.category} | desc: {t.description[:120]}"
        for t in templates
    )
    valid_ids = {t.id: t for t in templates}

    prompt = f"""You are a document routing classifier. Choose the single best extraction template for this document.

Filename: {filename}
Candidate Templates:
{tpl_catalog}

Return strict JSON only:
{{
  "template_id": "<exact id from list above>",
  "confidence": 0.96,
  "reason": "<short 5-12 word reason>"
}}"""

    raw_text = "{}"
    first_img = parsed.page_image_paths[0] if parsed.page_image_paths else None

    if provider == "openai":
        from openai import OpenAI

        api_key = (
            runtime_byok.api_key
            if runtime_byok and runtime_byok.has_provider("openai")
            else settings.openai_api_key.strip()
        )
        base_url = (
            (runtime_byok.base_url if runtime_byok and runtime_byok.has_provider("openai") and runtime_byok.base_url else None)
            or settings.openai_base_url.strip()
            or "https://api.openai.com/v1"
        )
        model = (
            (runtime_byok.model if runtime_byok and runtime_byok.has_provider("openai") and runtime_byok.model else None)
            or settings.openai_model
        )
        client = OpenAI(api_key=api_key, base_url=base_url)
        content: list[dict[str, Any]] = [{"type": "text", "text": prompt}]
        if first_img:
            mime, b64 = _encode_image_base64(first_img)
            content.append(
                {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{b64}", "detail": "low"}}
            )
        comp = client.chat.completions.create(
            model=model,
            messages=[{"role": "user", "content": content}],
            temperature=0.0,
            response_format={"type": "json_object"},
        )
        raw_text = comp.choices[0].message.content or "{}"

    elif provider == "gemini":
        from app.services.gemini import gemini_client
        from google.genai import types
        from PIL import Image

        api_key = (
            runtime_byok.api_key
            if runtime_byok and runtime_byok.has_provider("gemini")
            else settings.gemini_api_key.strip()
        )
        model = (
            (runtime_byok.model if runtime_byok and runtime_byok.has_provider("gemini") and runtime_byok.model else None)
            or settings.gemini_model
        )
        client = gemini_client(api_key)
        contents: list[Any] = [prompt]
        img_obj = Image.open(first_img) if first_img else None
        try:
            if img_obj is not None:
                contents.append(img_obj)
            resp = client.models.generate_content(
                model=model,
                contents=contents,
                config=types.GenerateContentConfig(
                    temperature=0.0,
                    response_mime_type="application/json",
                ),
            )
            raw_text = resp.text or "{}"
        finally:
            if img_obj is not None:
                img_obj.close()

    elif provider == "claude":
        import httpx

        api_key = (
            runtime_byok.api_key
            if runtime_byok and runtime_byok.has_provider("claude")
            else settings.anthropic_api_key.strip()
        )
        base_url = (
            (runtime_byok.base_url if runtime_byok and runtime_byok.has_provider("claude") and runtime_byok.base_url else None)
            or settings.anthropic_base_url.rstrip("/")
            or "https://api.anthropic.com"
        )
        model = (
            (runtime_byok.model if runtime_byok and runtime_byok.has_provider("claude") and runtime_byok.model else None)
            or settings.anthropic_model
        )
        blocks: list[dict[str, Any]] = []
        if first_img:
            mime, b64 = _encode_image_base64(first_img)
            blocks.append(
                {"type": "image", "source": {"type": "base64", "media_type": mime, "data": b64}}
            )
        blocks.append({"type": "text", "text": prompt})
        resp = httpx.post(
            f"{base_url.rstrip('/')}/v1/messages",
            headers={
                "x-api-key": api_key,
                "anthropic-version": "2023-06-01",
                "content-type": "application/json",
            },
            json={
                "model": model,
                "max_tokens": 256,
                "temperature": 0.0,
                "messages": [{"role": "user", "content": blocks}],
            },
            timeout=30.0,
        )
        resp.raise_for_status()
        data = resp.json()
        raw_text = "\n".join(
            b.get("text", "") for b in data.get("content", []) if isinstance(b, dict) and b.get("type") == "text"
        )

    elif provider == "custom":
        from openai import OpenAI

        api_key = (
            (runtime_byok.api_key if runtime_byok and runtime_byok.has_provider("custom") else None)
            or settings.effective_custom_api_key
            or "not-required"
        )
        base_url = (
            (runtime_byok.base_url if runtime_byok and runtime_byok.has_provider("custom") and runtime_byok.base_url else None)
            or settings.effective_custom_base_url
        )
        model = (
            (runtime_byok.model if runtime_byok and runtime_byok.has_provider("custom") and runtime_byok.model else None)
            or settings.effective_custom_model
        )
        first_page = (parsed.full_text_by_page.get(1, "") if parsed.full_text_by_page else "")[:3000]
        client = OpenAI(api_key=api_key, base_url=base_url)
        comp = client.chat.completions.create(
            model=model,
            messages=[
                {"role": "user", "content": f"{prompt}\n\nDocument Page 1 Excerpt:\n{first_page}"}
            ],
            temperature=0.0,
            response_format={"type": "json_object"},
        )
        raw_text = comp.choices[0].message.content or "{}"

    parsed_json = _safe_parse_json(raw_text)
    tid = str(parsed_json.get("template_id") or "").strip()
    if tid not in valid_ids:
        raise ValueError(f"LLM returned unknown template_id: {tid}")

    tpl = valid_ids[tid]
    try:
        conf = round(max(0.5, min(0.99, float(parsed_json.get("confidence", 0.92)))), 2)
    except (TypeError, ValueError):
        conf = 0.92
    reason = str(parsed_json.get("reason") or f"AI routed to {tpl.name}").strip()[:140]

    return ClassificationResult(
        template_id=tpl.id,
        template_name=tpl.name,
        confidence=conf,
        reason=reason,
        method="llm",
    )
