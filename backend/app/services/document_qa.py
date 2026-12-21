"""单文档带视觉 BBox 溯源的 AI 问答引擎（Ask AI / Grounded Document Q&A）。

支持全部 5 种 Model-Agnostic / BYOK 引擎：
- OpenAI Vision (GPT-4o / GPT-4o-mini)
- Google Gemini Vision (gemini-2.5-flash)
- Anthropic Claude Vision (Messages API via httpx)
- Custom / Self-Hosted OpenAI-Compatible (Ollama / vLLM / Azure / optional low-cost)
- Built-in Zero-Key Demo Engine（中英商业样本意图问答 + 任意电子 PDF 原文检索 + 防幻觉拒答）
"""

from __future__ import annotations

import json
import re
import time
from dataclasses import dataclass, field
from typing import Any

from app.config import settings
from app.models import Document
from app.services.extractor import (
    _encode_image_base64,
    _safe_parse_json,
    _sanitize_bbox,
    resolve_provider,
)
from app.services.pdf_parser import ParsedDocument, locate_text_in_pdf
from app.services.runtime_byok import RuntimeBYOK


@dataclass
class QAResult:
    """单次带溯源文档问答结果。"""

    answer: str
    grounded: bool = True
    citations: list[dict[str, Any]] = field(default_factory=list)
    suggested_followups: list[str] = field(default_factory=list)
    provider: str = "demo"
    model_name: str = "builtin-demo-qa"
    processing_ms: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0


def answer_document_question(
    doc: Document,
    parsed: ParsedDocument,
    question: str,
    history: list[dict[str, str]] | None = None,
    provider: str = "auto",
    lang: str = "en",
    runtime_byok: RuntimeBYOK | None = None,
) -> QAResult:
    """统一文档问答入口：自动路由引擎、解析引用并执行 pypdfium2 精确 BBox 坐标回溯。"""
    chosen = resolve_provider(provider, parsed, runtime_byok=runtime_byok)
    started = time.perf_counter()
    clean_history = (history or [])[-6:]

    if chosen == "openai":
        res = _ask_with_openai(doc, parsed, question, clean_history, lang, runtime_byok=runtime_byok)
    elif chosen == "gemini":
        res = _ask_with_gemini(doc, parsed, question, clean_history, lang, runtime_byok=runtime_byok)
    elif chosen == "claude":
        res = _ask_with_claude(doc, parsed, question, clean_history, lang, runtime_byok=runtime_byok)
    elif chosen == "custom":
        res = _ask_with_custom(doc, parsed, question, clean_history, lang, runtime_byok=runtime_byok)
    else:
        res = _ask_with_demo(doc, parsed, question, lang)

    res.processing_ms = max(1, int((time.perf_counter() - started) * 1000))
    return res


def _build_extracted_context(doc: Document) -> str:
    """将当前已提取并校对过的结构化字段拼接为辅助上下文，便于 AI 识别人工 Diff 与提取误差。"""
    if not doc.extraction:
        return ""
    ai_map = {
        str(f.get("key", "")): f for f in (doc.extraction.ai_fields or []) if isinstance(f, dict)
    }
    reviewed = doc.extraction.reviewed_fields or doc.extraction.ai_fields or []
    lines: list[str] = []
    for item in reviewed:
        key = str(item.get("key", ""))
        label = str(item.get("label", key))
        val = item.get("value", "")
        conf = item.get("confidence", 1.0)
        ai_val = ai_map.get(key, {}).get("value", val)
        diff_note = f" (AI original was: {ai_val})" if str(ai_val) != str(val) else ""
        lines.append(f"- {label} (`{key}`): {val} [conf={conf}, page={item.get('page', 1)}]{diff_note}")
    return "\n".join(lines)


def _build_document_text(parsed: ParsedDocument) -> str:
    """按页组织文档纯文本，超长时做安全截断。"""
    chunks: list[str] = []
    for pno, text in sorted(parsed.full_text_by_page.items()):
        chunks.append(f"=== Page {pno} ===\n{text}")
    combined = "\n\n".join(chunks)
    if len(combined) > 28000:
        combined = combined[:28000] + "\n...[truncated]..."
    return combined


def _build_qa_prompt(
    doc: Document,
    parsed: ParsedDocument,
    question: str,
    history: list[dict[str, str]],
    lang: str,
) -> str:
    """构建带严格防幻觉与逐字引用要求的 Prompt。"""
    reply_lang = "Simplified Chinese (简体中文)" if lang == "zh" else "English"
    extracted_ctx = _build_extracted_context(doc)
    doc_text = _build_document_text(parsed) if parsed.has_text_layer else "(Scanned/Image document — inspect the provided page images carefully.)"

    hist_block = ""
    if history:
        hist_lines = [f"{m['role'].upper()}: {m['content']}" for m in history]
        hist_block = "Recent Conversation:\n" + "\n".join(hist_lines) + "\n\n"

    return f"""You are DocPulse AI, an enterprise Grounded Document Q&A Assistant.
Answer the user's question strictly based on the uploaded document "{doc.filename}" ({parsed.page_count} page(s)).

Strict Grounding & Anti-Hallucination Rules:
1. Respond in {reply_lang}. Be concise, structured, and executive-ready.
2. NEVER fabricate or assume facts not supported by the document. If the document does NOT contain the answer, set "grounded": false, state clearly that the information is not found in this document, and return an empty "citations" array.
3. For every factual claim supported by the document, include a citation in "citations" with an EXACT verbatim contiguous "quote" copied directly from the source text (do not paraphrase quotes) so our engine can draw visual bounding boxes on the PDF.
4. Also compare against the extracted fields below if the user asks about discrepancies or verification.
5. Use 1-5 citations, each quote 2-180 characters long.
6. Provide 2 short, practical follow-up questions in "suggested_followups" in {reply_lang}.

Extracted Structured Fields Context:
{extracted_ctx or "(none)"}

Document Source Text:
{doc_text}

{hist_block}User Question:
{question}

Return STRICT JSON ONLY with this exact schema:
{{
  "answer": "Concise grounded answer referencing key facts clearly.",
  "grounded": true,
  "citations": [
    {{
      "page": 1,
      "quote": "exact verbatim snippet from the document",
      "label": "Short 2-5 word citation title",
      "bbox": null
    }}
  ],
  "suggested_followups": ["Follow-up question 1?", "Follow-up question 2?"]
}}"""


def _normalize_citations(
    raw_citations: Any,
    parsed: ParsedDocument,
) -> list[dict[str, Any]]:
    """对模型或演示引擎输出的 citations 进行去重、规范化，并用 pypdfium2 反查精确字符级 BBox。"""
    if not isinstance(raw_citations, list):
        return []

    normalized: list[dict[str, Any]] = []
    seen_quotes: set[str] = set()

    for item in raw_citations[:5]:
        if not isinstance(item, dict):
            continue
        quote = str(item.get("quote", "") or "").strip()
        label = str(item.get("label", "") or "").strip()
        if not quote and not item.get("bbox"):
            continue

        dedup_key = quote.lower()
        if dedup_key and dedup_key in seen_quotes:
            continue
        if dedup_key:
            seen_quotes.add(dedup_key)

        try:
            page = int(item.get("page", 1) or 1)
        except (TypeError, ValueError):
            page = 1
        page = max(1, min(parsed.page_count, page))

        bbox = _sanitize_bbox(item.get("bbox"))
        if parsed.has_text_layer and quote:
            located = locate_text_in_pdf(
                parsed,
                candidates=[quote],
                preferred_page=page,
            )
            if located is not None:
                page, bbox = located

        normalized.append(
            {
                "index": len(normalized) + 1,
                "page": page,
                "quote": quote[:180],
                "bbox": bbox,
                "label": label or f"Source {len(normalized) + 1}",
            }
        )

    return normalized


def _verified_citations(raw: Any, parsed: ParsedDocument) -> list[dict[str, Any]]:
    """Verify every quote. Partial success could leave unsupported claims visible."""
    if not parsed.has_text_layer or not isinstance(raw, list) or not 1 <= len(raw) <= 5:
        return []
    verified = []
    for item in raw:
        if not isinstance(item, dict) or not isinstance(item.get("quote"), str):
            return []
        quote = item["quote"].strip()
        page = item.get("page")
        if not 2 <= len(quote) <= 180 or type(page) is not int or not 1 <= page <= parsed.page_count:
            return []
        hit = locate_text_in_pdf(parsed, [quote], preferred_page=page, full_quote_only=True)
        if hit is None or hit[0] != page:
            return []
        verified.append({
            "index": len(verified) + 1, "page": page, "quote": quote,
            "bbox": hit[1], "label": str(item.get("label") or f"Source {len(verified) + 1}"),
        })
    return verified


def _parse_qa_payload(
    raw_text: str,
    parsed: ParsedDocument,
    provider: str,
    model_name: str,
    prompt_tokens: int,
    completion_tokens: int,
    lang: str = "en",
) -> QAResult:
    """解析 LLM JSON 响应并封装为标准 QAResult。"""
    try:
        data = _safe_parse_json(raw_text)
    except ValueError:
        data = {}
    answer = data.get("answer")
    answer = answer.strip() if isinstance(answer, str) else ""
    citations = []
    if answer and data.get("grounded") is True:
        citations = _verified_citations(data.get("citations"), parsed)
    followups_raw = data.get("suggested_followups", [])
    followups = [
        str(q).strip()
        for q in (followups_raw if isinstance(followups_raw, list) else [])
        if str(q).strip()
    ][:3]

    if not citations:
        followups = []
        answer = (
            "无法从文档文字核实回答，请查看原文或上传可搜索的 PDF。"
            if lang == "zh" else
            "I could not verify the answer against document text. Please check the original or upload a searchable PDF."
        )

    return QAResult(
        answer=answer,
        grounded=bool(citations),
        citations=citations,
        suggested_followups=followups,
        provider=provider,
        model_name=model_name,
        prompt_tokens=prompt_tokens,
        completion_tokens=completion_tokens,
    )


def _ask_with_openai(
    doc: Document,
    parsed: ParsedDocument,
    question: str,
    history: list[dict[str, str]],
    lang: str,
    runtime_byok: RuntimeBYOK | None = None,
) -> QAResult:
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
            "OPENAI_API_KEY is not configured. Configure a session key via BYOK Settings, add it to backend/.env, or switch to Built-in Demo Mode."
        )

    from openai import OpenAI

    client = OpenAI(
        api_key=api_key,
        base_url=base_url,
    )
    prompt = _build_qa_prompt(doc, parsed, question, history, lang)
    user_content: list[dict[str, Any]] = [{"type": "text", "text": prompt}]

    # 若无文本层（扫描件/图片），附带页面图像执行多模态视觉问答
    if not parsed.has_text_layer:
        for img_path in parsed.page_image_paths[:5]:
            mime_type, b64 = _encode_image_base64(img_path)
            user_content.append(
                {
                    "type": "image_url",
                    "image_url": {"url": f"data:{mime_type};base64,{b64}", "detail": "high"},
                }
            )

    completion = client.chat.completions.create(
        model=model_name,
        messages=[{"role": "user", "content": user_content}],
        temperature=0.1,
        response_format={"type": "json_object"},
    )
    content = completion.choices[0].message.content or "{}"
    usage = getattr(completion, "usage", None)
    return _parse_qa_payload(
        content,
        parsed,
        lang=lang,
        provider="openai",
        model_name=model_name,
        prompt_tokens=int(getattr(usage, "prompt_tokens", 0) or 0),
        completion_tokens=int(getattr(usage, "completion_tokens", 0) or 0),
    )


def _ask_with_gemini(
    doc: Document,
    parsed: ParsedDocument,
    question: str,
    history: list[dict[str, str]],
    lang: str,
    runtime_byok: RuntimeBYOK | None = None,
) -> QAResult:
    use_runtime = runtime_byok is not None and runtime_byok.has_provider("gemini")
    api_key = runtime_byok.api_key if use_runtime and runtime_byok else settings.gemini_api_key.strip()
    model_name = (
        (runtime_byok.model if use_runtime and runtime_byok and runtime_byok.model else None)
        or settings.gemini_model
    )
    if not api_key:
        raise RuntimeError(
            "GEMINI_API_KEY is not configured. Configure a session key via BYOK Settings, add it to backend/.env, or switch to Built-in Demo Mode."
        )

    from google import genai
    from google.genai import types
    from PIL import Image

    client = genai.Client(api_key=api_key)
    prompt = _build_qa_prompt(doc, parsed, question, history, lang)
    contents: list[Any] = [prompt]
    images_to_close: list[Image.Image] = []

    try:
        if not parsed.has_text_layer:
            for img_path in parsed.page_image_paths[:5]:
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

    usage = getattr(response, "usage_metadata", None)
    return _parse_qa_payload(
        response.text or "{}",
        parsed,
        lang=lang,
        provider="gemini",
        model_name=model_name,
        prompt_tokens=int(getattr(usage, "prompt_token_count", 0) or 0),
        completion_tokens=int(getattr(usage, "candidates_token_count", 0) or 0),
    )


def _ask_with_claude(
    doc: Document,
    parsed: ParsedDocument,
    question: str,
    history: list[dict[str, str]],
    lang: str,
    runtime_byok: RuntimeBYOK | None = None,
) -> QAResult:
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
            "ANTHROPIC_API_KEY is not configured. Configure a session key via BYOK Settings, add it to backend/.env, or switch to Built-in Demo Mode."
        )

    import httpx

    prompt = _build_qa_prompt(doc, parsed, question, history, lang)
    content_blocks: list[dict[str, Any]] = []
    if not parsed.has_text_layer:
        for img_path in parsed.page_image_paths[:5]:
            mime_type, b64 = _encode_image_base64(img_path)
            content_blocks.append(
                {
                    "type": "image",
                    "source": {"type": "base64", "media_type": mime_type, "data": b64},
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
            "max_tokens": 2048,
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
    usage = data.get("usage", {}) if isinstance(data, dict) else {}
    return _parse_qa_payload(
        "\n".join(text_parts) or "{}",
        parsed,
        lang=lang,
        provider="claude",
        model_name=model_name,
        prompt_tokens=int(usage.get("input_tokens", 0) or 0),
        completion_tokens=int(usage.get("output_tokens", 0) or 0),
    )


def _ask_with_custom(
    doc: Document,
    parsed: ParsedDocument,
    question: str,
    history: list[dict[str, str]],
    lang: str,
    runtime_byok: RuntimeBYOK | None = None,
) -> QAResult:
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
            "This file has no selectable text layer (scanned PDF or image). Please use a Vision-capable provider (OpenAI, Gemini, or Claude)."
        )

    from openai import OpenAI

    client = OpenAI(
        api_key=api_key,
        base_url=base_url,
    )
    prompt = _build_qa_prompt(doc, parsed, question, history, lang)
    completion = client.chat.completions.create(
        model=model_name,
        messages=[{"role": "user", "content": prompt}],
        temperature=0.1,
        response_format={"type": "json_object"},
    )
    content = completion.choices[0].message.content or "{}"
    usage = getattr(completion, "usage", None)
    return _parse_qa_payload(
        content,
        parsed,
        lang=lang,
        provider="custom",
        model_name=model_name,
        prompt_tokens=int(getattr(usage, "prompt_tokens", 0) or 0),
        completion_tokens=int(getattr(usage, "completion_tokens", 0) or 0),
    )


# =====================================================================
# Zero-Key Demo 问答引擎：覆盖中英商业样本 + 任意电子 PDF 检索 + 防幻觉拒答
# =====================================================================

def _detect_demo_doc_kind(doc: Document, parsed: ParsedDocument) -> tuple[str | None, str]:
    """识别是否为内置中/英文商业样本，返回 (sample_kind, doc_lang)。"""
    fname = (doc.filename or "").lower()
    full_text = " ".join(parsed.full_text_by_page.values()).lower()

    if "inv-2026-88412" in fname or "acme cloud solutions" in full_text:
        return "invoice", "en"
    if "msa_agreement_pacificlogistics" in fname or "msa-2026-ai-089" in full_text:
        return "contract", "en"
    if "alex_mercer" in fname or "alex.mercer.dev@example.com" in full_text:
        return "resume", "en"
    if "星辰云帆" in full_text or "25442000000189324102" in full_text:
        return "invoice", "zh"
    if "ht-2026-ai-0089" in full_text or "华东供应链管理集团" in full_text:
        return "contract", "zh"
    if "lin.zhiyuan@example.com" in full_text or "林知远" in full_text:
        return "resume", "zh"
    return None, "en"


def _has_any(text: str, keywords: list[str]) -> bool:
    return any(kw in text for kw in keywords)


def _ask_demo_commercial_sample(
    sample_kind: str,
    doc_lang: str,
    question: str,
    ui_lang: str,
) -> tuple[str, bool, list[dict[str, Any]], list[str]] | None:
    """为中英 3 类商业样本提供高精度、带逐字原文引用的演示问答。"""
    q = question.strip().lower()
    use_zh = ui_lang == "zh"

    # ---------------- 1. 英文 SaaS 发票 ----------------
    if sample_kind == "invoice" and doc_lang == "en":
        if _has_any(q, ["tax", "discrepancy", "rate", "error", "mismatch", "1084", "1024", "税", "差异", "核对", "金额", "total", "subtotal"]):
            ans = (
                "发票原件显示不含税小计为 **$12,800.00**，销售税率 **8.0%**，准确税额为 **$1,024.00**，应付总额为 **$13,824.00**。\n\n"
                "⚠️ **复核预警**：AI 首次提取的税额为 `1084.00`（置信度 63%），与原票 `1024.00` 存在 **$60.00 误差**，建议直接修正并锁定审批。"
                if use_zh
                else "The invoice lists a subtotal of **$12,800.00** with **8.0% Sales Tax = $1,024.00**, totaling **$13,824.00 USD**.\n\n"
                "⚠️ **Discrepancy Detected**: The initial AI extraction flagged `tax_amount` as `1084.00` (63% confidence), which is **$60.00 higher** than the verified source figure (`1024.00`). Recommend updating the field before approval."
            )
            cites = [
                {"page": 1, "quote": "Sales Tax (8.0%):", "label": "Tax Rate (8.0%)"},
                {"page": 1, "quote": "1024.00", "label": "Verified Tax Amount"},
                {"page": 1, "quote": "13824.00", "label": "Total Due (USD)"},
            ]
            followups = (
                ["银行汇款账号和付款账期是什么？", "总结这张发票的买方、卖方和采购服务内容。"]
                if use_zh
                else ["What are the wire payment instructions & terms?", "Summarize the buyer, vendor, and line item."]
            )
            return ans, True, cites, followups

        if _has_any(q, ["wire", "ach", "bank", "payment", "term", "routing", "account", "net 30", "汇款", "银行", "付款", "账期", "账户"]):
            ans = (
                "付款账期为 **Net 30 Days**（开票日期 `2026-10-18`）。\n"
                "- **收款银行**：Silicon Valley Commercial Bank\n"
                "- **Routing**：`121140399` | **Account**：`3300894122`\n"
                "- **汇款备注**：请在所有电汇转账中注明发票号 `#INV-2026-88412`。"
                if use_zh
                else "Payment terms are **Net 30 Days** from issue date `2026-10-18`.\n"
                "- **Bank**: Silicon Valley Commercial Bank\n"
                "- **Routing**: `121140399` | **Account**: `3300894122`\n"
                "- **Reference**: Include `Invoice #INV-2026-88412` on all wire/ACH transfers."
            )
            cites = [
                {"page": 1, "quote": "Net 30 Days", "label": "Payment Terms"},
                {"page": 1, "quote": "Bank: Silicon Valley Commercial Bank  |  Routing: 121140399  |  Account: 3300894122", "label": "Wire / ACH Details"},
                {"page": 1, "quote": "Please reference Invoice #INV-2026-88412 on all wire transfers.", "label": "Wire Reference"},
            ]
            followups = (
                ["这张发票的税额有没有识别误差？", "这张发票采购了什么服务？"]
                if use_zh
                else ["Is there any tax calculation discrepancy?", "What service and SLA are covered on this invoice?"]
            )
            return ans, True, cites, followups

        if _has_any(q, ["summary", "summarize", "who", "buyer", "seller", "vendor", "service", "item", "sla", "ein", "总结", "概览", "买方", "卖方", "服务", "明细"]):
            ans = (
                "**发票摘要**：\n"
                "- **卖方**：ACME CLOUD SOLUTIONS INC.（Tax ID: `US-94-3819204`）\n"
                "- **买方**：Northstar Retail Group LLC（EIN: `US-82-4791035`）\n"
                "- **服务明细**：Enterprise AI Compute Cluster - Monthly Subscription（含专属 GPU 节点与 99.95% SLA）\n"
                "- **应付总额**：`$13,824.00 USD`（Net 30 Days）。"
                if use_zh
                else "**Invoice Summary**:\n"
                "- **Vendor**: ACME CLOUD SOLUTIONS INC. (Tax ID: `US-94-3819204`)\n"
                "- **Bill To**: Northstar Retail Group LLC (EIN: `US-82-4791035`)\n"
                "- **Line Item**: Enterprise AI Compute Cluster - Monthly Subscription (Dedicated GPU inference nodes + 99.95% SLA)\n"
                "- **Total Due**: `$13,824.00 USD` (Net 30 Days)."
            )
            cites = [
                {"page": 1, "quote": "ACME CLOUD SOLUTIONS INC.", "label": "Vendor"},
                {"page": 1, "quote": "Northstar Retail Group LLC", "label": "Bill To"},
                {"page": 1, "quote": "Enterprise AI Compute Cluster - Monthly Subscription", "label": "Line Item"},
            ]
            followups = (
                ["检查一下税率和税额是否存在误差？", "电汇/ACH 付款账户信息是什么？"]
                if use_zh
                else ["Is there any tax calculation discrepancy?", "What are the wire payment instructions?"]
            )
            return ans, True, cites, followups

    # ---------------- 2. 英文 2 页 MSA 合同 ----------------
    if sample_kind == "contract" and doc_lang == "en":
        if _has_any(q, ["liability", "liquidated", "damage", "cap", "governing", "law", "arbitration", "dispute", "risk", "flag", "违约", "争议", "法律", "仲裁", "风险", "赔偿"]):
            ans = (
                "**违约金与争议解决条款（第 2 页 第 5 条）**：\n"
                "- **逾期违约金**：每逾期一日按合同总额的 **0.1%** 计收，最高不超过总费用的 **10%**。\n"
                "- **管辖法与仲裁**：争议提交**美国华盛顿州西雅图**依据 **AAA 规则**进行具有约束力的仲裁。\n\n"
                "⚠️ **风控提醒**：AI 初次提取将违约金比例误识为 `0.5%`（置信度 61%），实际原文为 `0.1%`，点击下方引用可一键跨页跳转到第 2 页核实。"
                if use_zh
                else "**Liability & Governing Law (Page 2, Section 5)**:\n"
                "- **Liquidated Damages**: **0.1%** of total contract value per delayed day, **capped at 10%** of the total fee.\n"
                "- **Dispute Resolution**: Binding arbitration in **Seattle, Washington** under **AAA rules**.\n\n"
                "⚠️ **Audit Alert**: Initial extraction misread the rate as `0.5%` (61% confidence) instead of the true `0.1%`. Click citation `[1]` below to jump straight to Page 2."
            )
            cites = [
                {"page": 2, "quote": "0.1% of total contract value per delayed day, capped at 10% of the total fee.", "label": "Liquidated Damages (P2)"},
                {"page": 2, "quote": "Disputes shall be resolved by binding arbitration in Seattle, Washington under AAA rules.", "label": "Governing Law (P2)"},
            ]
            followups = (
                ["付款里程碑和最终交付截止日期是什么？", "知识产权归属和保密期限怎么约定？"]
                if use_zh
                else ["Summarize payment milestones & delivery deadline.", "Who owns the IP and what is the confidentiality term?"]
            )
            return ans, True, cites, followups

        if _has_any(q, ["payment", "milestone", "amount", "value", "delivery", "deadline", "acceptance", "criteria", "schedule", "付款", "里程碑", "金额", "交付", "截止", "验收"]):
            ans = (
                "**合同金额、付款节奏与交付验收（跨第 1–2 页）**：\n"
                "- **合同总额**：**USD $168,000.00**（ACH 或国际电汇美元结算）。\n"
                "- **付款节点（第 1 页）**：签约后 5 个工作日内付 **40%** → UAT 验收通过付 **40%** → 90 天质保期满付 **20%**。\n"
                "- **最终交付日（第 2 页）**：**2027-01-15**（含 Docker 私有化部署与团队培训）。\n"
                "- **验收标准（第 2 页）**：字段准确率 ≥ 92%，单页平均延迟 < 5 秒，Diff 审计与 Excel 导出零严重缺陷。"
                if use_zh
                else "**Contract Value, Payment Milestones & Delivery (Pages 1–2)**:\n"
                "- **Total Value**: **USD $168,000.00** (settled via ACH or wire in USD).\n"
                "- **Payment Schedule (P1)**: **40%** upfront within 5 business days of signing, **40%** upon UAT acceptance, and **20%** after the 90-day warranty.\n"
                "- **Final Delivery Deadline (P2)**: **2027-01-15** (includes Docker private deployment & team onboarding).\n"
                "- **Acceptance Criteria (P2)**: ≥ 92% field accuracy, < 5s average per-page latency, and zero critical defects."
            )
            cites = [
                {"page": 1, "quote": "2.1 Total Contract Amount: USD 168000.00", "label": "Contract Value (P1)"},
                {"page": 1, "quote": "40% upfront within 5 business days of signing, 40% upon UAT acceptance, and 20% after 90-day warranty.", "label": "Payment Milestones (P1)"},
                {"page": 2, "quote": "4.1 Final Delivery Deadline: 2027-01-15", "label": "Delivery Deadline (P2)"},
            ]
            followups = (
                ["违约金上限和争议管辖法律是什么？", "知识产权和保密条款如何约定？"]
                if use_zh
                else ["What is the liquidated damages cap & governing law?", "Who owns the IP and what is the confidentiality term?"]
            )
            return ans, True, cites, followups

        if _has_any(q, ["ip", "intellectual", "property", "confidential", "nda", "sign", "party", "parties", "summary", "summarize", "知识产权", "保密", "签署", "双方", "总结", "概览"]):
            ans = (
                "**签约双方、知识产权与保密条款**：\n"
                "- **甲方（Client）**：Pacific Logistics Corporation（签署人：Elena Vance, VP Ops）\n"
                "- **乙方（Vendor）**：DeepSight AI Studio LLC（签署人：Marcus Chen, Founder）\n"
                "- **知识产权（第 1 页 第 3 条）**：全额付款完成后，所有定制交付物与源代码归**甲方独占所有**。\n"
                "- **保密义务**：双方须严格保密 **3 年**。"
                if use_zh
                else "**Parties, IP Ownership & Confidentiality**:\n"
                "- **Client (Party A)**: Pacific Logistics Corporation (Signatory: Elena Vance, VP Ops)\n"
                "- **Vendor (Party B)**: DeepSight AI Studio LLC (Signatory: Marcus Chen, Founder)\n"
                "- **IP Ownership (P1, Sec 3)**: Upon full payment, all custom deliverables and source code become the **sole intellectual property of Client**.\n"
                "- **Confidentiality**: Strict **3-year** mutual confidentiality obligation."
            )
            cites = [
                {"page": 1, "quote": "Client (Party A): Pacific Logistics Corporation", "label": "Client (P1)"},
                {"page": 1, "quote": "become the sole intellectual property of Client. Both parties agree to maintain strict confidentiality for 3 years.", "label": "IP & Confidentiality (P1)"},
                {"page": 2, "quote": "Authorized Signatory: Elena Vance, VP Ops", "label": "Signatory (P2)"},
            ]
            followups = (
                ["违约金上限和争议仲裁条款是什么？", "总结付款节点和交付截止日期。"]
                if use_zh
                else ["What is the liquidated damages cap & governing law?", "Summarize payment milestones & delivery deadline."]
            )
            return ans, True, cites, followups

    # ---------------- 3. 英文技术简历 ----------------
    if sample_kind == "resume" and doc_lang == "en":
        if _has_any(q, ["skill", "stack", "tech", "match", "fit", "experience", "year", "staff", "role", "ai", "技能", "技术栈", "匹配", "经验", "年限"]):
            ans = (
                "**候选人匹配度评估（Alex Mercer）**：\n"
                "- **工作年限**：**7 年**全栈与应用 AI 经验（现任 Aurora Intelligent Systems · Staff AI Engineer）。\n"
                "- **核心技术栈**：Python, FastAPI, TypeScript, React, OpenAI, Gemini, Claude, PostgreSQL, Docker。\n"
                "- **量化成果**：主导企业 AP 发票与合同提取平台，将人工录入耗时降低 **78%**，首次字段准确率达 **96.4%**，月处理 **120K+** 文档。"
                if use_zh
                else "**Candidate Fit Assessment (Alex Mercer)**:\n"
                "- **Experience**: **7 years** of full-stack & applied AI experience (currently **Staff AI Engineer** at Aurora Intelligent Systems).\n"
                "- **Core Stack**: Python, FastAPI, TypeScript, React, OpenAI, Gemini, Claude, PostgreSQL, Docker.\n"
                "- **Proven Impact**: Cut manual data entry time by **78%**, achieved **96.4%** first-pass accuracy, and built ERP Webhook pipelines handling **120K+ docs/month**."
            )
            cites = [
                {"page": 1, "quote": "Software engineer with 7 years of full-stack & applied AI experience", "label": "Experience"},
                {"page": 1, "quote": "Python, FastAPI, TypeScript, React, OpenAI, Gemini, Claude, PostgreSQL, Docker", "label": "Core Stack"},
                {"page": 1, "quote": "cutting manual data entry time by 78%.", "label": "Key Impact"},
            ]
            followups = (
                ["候选人的学历背景和期望薪资范围是多少？", "他在上一家公司负责了什么项目？"]
                if use_zh
                else ["What is the candidate's education and salary expectation?", "What did they build at CloudBridge Labs?"]
            )
            return ans, True, cites, followups

        if _has_any(q, ["salary", "compensation", "education", "degree", "school", "university", "cmu", "contact", "email", "location", "薪资", "期望", "学历", "学校", "联系"]):
            ans = (
                "**学历、期望薪资与联系方式**：\n"
                "- **最高学历**：Carnegie Mellon University — 计算机科学硕士（M.S. in Computer Science, 2017–2019）。\n"
                "- **期望薪资**：**$165K – $185K USD**（旧金山 / 远程）。\n"
                "- **联系方式**：`alex.mercer.dev@example.com` | `+1 (415) 890-4421`。"
                if use_zh
                else "**Education, Compensation & Contact**:\n"
                "- **Education**: **Carnegie Mellon University** — M.S. in Computer Science (2017–2019).\n"
                "- **Expected Compensation**: **$165K – $185K USD** (San Francisco / Remote).\n"
                "- **Contact**: `alex.mercer.dev@example.com` | `+1 (415) 890-4421`."
            )
            cites = [
                {"page": 1, "quote": "Carnegie Mellon University - M.S. in Computer Science", "label": "Education"},
                {"page": 1, "quote": "Expected Compensation: $165K - $185K USD", "label": "Compensation"},
                {"page": 1, "quote": "alex.mercer.dev@example.com", "label": "Contact Email"},
            ]
            followups = (
                ["总结他的核心技术栈和量化 AI 项目成果。", "他在 CloudBridge Labs 的经历是什么？"]
                if use_zh
                else ["Summarize core AI stack & measurable impact.", "What did they build at CloudBridge Labs?"]
            )
            return ans, True, cites, followups

    # ---------------- 4. 中文商业样本 ----------------
    if sample_kind == "invoice" and doc_lang == "zh":
        if _has_any(q, ["税", "误差", "差异", "金额", "价税", "合计", "tax", "total", "discrepancy", "amount"]):
            ans = (
                "发票原件显示不含税金额 **¥12,800.00**，税率 **6%**，准确税额为 **¥768.00**，价税合计 **¥13,568.00**。\n\n"
                "⚠️ **复核提醒**：AI 首次将税额误识为 `788.00`（低置信度 64%），与票面 `768.00` 相差 **¥20.00**，建议核对后修正。"
                if use_zh
                else "The invoice shows subtotal **¥12,800.00**, **6% tax = ¥768.00**, and total **¥13,568.00**.\n\n"
                "⚠️ **Discrepancy**: AI initially extracted tax as `788.00` (64% confidence) instead of `768.00` (**¥20.00** difference)."
            )
            cites = [
                {"page": 1, "quote": "768.00", "label": "票面税额"},
                {"page": 1, "quote": "13568.00", "label": "价税合计"},
            ]
            followups = ["总结这张发票的购买方、销售方与开票项目。"] if use_zh else ["Summarize buyer, seller, and line item."]
            return ans, True, cites, followups

    if sample_kind == "contract" and doc_lang == "zh":
        if _has_any(q, ["违约", "争议", "法院", "诉讼", "风险", "liability", "risk", "dispute"]):
            ans = (
                "**违约责任与争议解决（第 2 页）**：每逾期一日按合同总额 **0.1%** 支付违约金；争议提交甲方所在地人民法院诉讼解决。\n\n"
                "⚠️ **校对提醒**：AI 首次将违约金比例误识为 `0.5%`（置信度 61%），点击下方引用可一键跨页跳转到第 2 页核对原文。"
                if use_zh
                else "**Liability & Dispute Clause (Page 2)**: Liquidated damages are **0.1%** of total contract value per delayed day; disputes go to the People's Court at Party A's domicile.\n\n"
                "⚠️ **Audit Alert**: AI initially extracted `0.5%` (61% confidence) vs. `0.1%` in source text."
            )
            cites = [
                {"page": 2, "quote": "每逾期一日按合同总额0.1%支付违约金", "label": "违约金条款 (P2)"},
            ]
            followups = ["合同金额、付款节点和最终交付日期是什么？"] if use_zh else ["What are the payment terms and delivery deadline?"]
            return ans, True, cites, followups

        if _has_any(q, ["付款", "交付", "日期", "金额", "payment", "delivery", "deadline", "amount"]):
            ans = (
                "**合同金额与交付计划**：合同总价 **¥168,000.00**；签约后 5 个工作日内付 40%、上线验收付 40%、质保期满付 20%；最终交付截止日为 **2027-01-15**（位于第 2 页）。"
                if use_zh
                else "**Value & Schedule**: Total **¥168,000.00** (40% upfront / 40% upon acceptance / 20% after warranty); final delivery deadline **2027-01-15** (Page 2)."
            )
            cites = [
                {"page": 1, "quote": "签约后5个工作日内支付40%", "label": "付款条款 (P1)"},
                {"page": 2, "quote": "2027-01-15", "label": "交付截止日 (P2)"},
            ]
            followups = ["违约责任和争议解决方式是什么？"] if use_zh else ["What is the liquidated damages clause?"]
            return ans, True, cites, followups

    if sample_kind == "resume" and doc_lang == "zh":
        if _has_any(q, ["技能", "学历", "薪资", "经验", "总结", "skill", "salary", "education", "summary"]):
            ans = (
                "**候选人摘要（林知远）**：浙江大学软件工程硕士，拥有丰富 Python / FastAPI / TypeScript / React / LLM Agent 与 RAG 落地经验，曾将财务审单效率提升 4.5 倍。"
                if use_zh
                else "**Candidate Summary (Lin Zhiyuan)**: M.S. Software Engineering (Zhejiang University); experienced in Python, FastAPI, TypeScript, React, LLM Agent & RAG."
            )
            cites = [
                {"page": 1, "quote": "Python, FastAPI, TypeScript, React, LLM Agent, RAG, PostgreSQL", "label": "核心技能"},
            ]
            followups = ["他的工作经历里有哪些量化成果？"] if use_zh else ["What are his key measurable achievements?"]
            return ans, True, cites, followups

    return None


def _tokenize_query(text: str) -> list[str]:
    """抽取中英文有效检索词，过滤常见停用词。"""
    stopwords = {
        "the", "is", "are", "was", "were", "what", "which", "who", "when", "where",
        "how", "does", "do", "did", "can", "could", "would", "should", "this", "that",
        "these", "those", "for", "from", "with", "about", "into", "any", "and", "or",
        "in", "on", "of", "to", "a", "an", "be", "have", "has", "document", "doc",
        "pdf", "file", "please", "tell", "me", "show", "give",
        "什么", "多少", "哪些", "请问", "帮我", "查看", "总结", "一下", "这个", "这份", "文档", "里面", "有没有",
    }
    en_words = [w.lower() for w in re.findall(r"[a-zA-Z0-9][a-zA-Z0-9._%-]{1,}", text)]
    zh_chunks = re.findall(r"[\u4e00-\u9fff]{2,}", text)
    tokens: list[str] = []
    for w in en_words:
        if w not in stopwords and len(w) >= 2:
            tokens.append(w)
    for chunk in zh_chunks:
        if chunk in stopwords:
            continue
        tokens.append(chunk)
        # 2-gram 切分提升中文短句召回率
        if len(chunk) > 2:
            for i in range(len(chunk) - 1):
                bg = chunk[i : i + 2]
                if bg not in stopwords:
                    tokens.append(bg)
    return list(dict.fromkeys(tokens))


def _ask_with_demo(
    doc: Document,
    parsed: ParsedDocument,
    question: str,
    lang: str,
) -> QAResult:
    """内置免 Key 演示问答引擎：先命中商业样本专家规则，再走电子 PDF 文本检索，无依据时严格拒答。"""
    sample_kind, doc_lang = _detect_demo_doc_kind(doc, parsed)
    if sample_kind:
        matched = _ask_demo_commercial_sample(sample_kind, doc_lang, question, lang)
        if matched is not None:
            ans, grounded, raw_cites, followups = matched
            citations = _normalize_citations(raw_cites, parsed)
            return QAResult(
                answer=ans,
                grounded=grounded,
                citations=citations,
                suggested_followups=followups,
                provider="demo",
                model_name="builtin-demo-qa",
                prompt_tokens=380,
                completion_tokens=165,
            )

    # 通用电子 PDF 轻量行级检索（适配自由提问 & 用户在 Demo 模式下上传的自定义 PDF）
    tokens = _tokenize_query(question)
    generic_terms = {
        "date", "time", "name", "number", "info", "information", "detail", "details",
        "price", "cost", "value", "total", "list", "company", "address",
        "日期", "时间", "名称", "信息", "详情", "价格", "公司", "地址",
    }
    scored_lines: list[tuple[float, int, str, list[float]]] = []
    min_required_hits = 2 if len(tokens) >= 3 else 1
    if parsed.has_text_layer and tokens:
        for line in parsed.lines:
            line_low = line.text.lower()
            matched_tokens = [tok for tok in tokens if tok in line_low]
            if not matched_tokens or len(line.text.strip()) < 4:
                continue
            # 防止仅靠单个泛词（如 "date"）误命中无关问题（如 "Martian rover launch date"）
            strong_hits = sum(1 for tok in matched_tokens if tok not in generic_terms)
            if len(matched_tokens) < min_required_hits and strong_hits == 0:
                continue
            if len(tokens) >= 3 and len(matched_tokens) < 2 and strong_hits < 1:
                continue
            score = strong_hits * 1.5 + (len(matched_tokens) - strong_hits) * 0.5
            if score >= (1.5 if len(tokens) >= 3 else 0.5):
                scored_lines.append((score, -line.page, line.text.strip(), line.bbox))

    scored_lines.sort(key=lambda x: (x[0], len(x[2])), reverse=True)
    top_hits = scored_lines[:3]

    if top_hits:
        raw_cites = [
            {
                "page": -neg_page,
                "quote": text,
                "bbox": bbox,
                "label": f"Matched Line (P{-neg_page})",
            }
            for _score, neg_page, text, bbox in top_hits
        ]
        citations = _normalize_citations(raw_cites, parsed)
        snippets = "\n".join(f"- **[P{c['page']}]** {c['quote']}" for c in citations)
        if lang == "zh":
            ans = (
                f"根据文档原文检索，找到以下与您问题直接相关的条款与信息：\n{snippets}\n\n"
                "💡 点击下方溯源胶囊可在左侧原文中精准高亮定位；配置 BYOK API Key（OpenAI / Gemini / Claude / 私有化模型）后可解锁深度推理与自由多轮问答。"
            )
            followups = ["总结这份文档的核心字段与关键金额/日期。", "文档中是否存在需要人工复核的低置信度字段？"]
        else:
            ans = (
                f"Found the following directly relevant passages in **{doc.filename}**:\n{snippets}\n\n"
                "💡 Click any citation pill below to jump & highlight the exact line on the document. Configure a BYOK provider (OpenAI / Gemini / Claude / Self-Hosted) for full open-ended LLM reasoning."
            )
            followups = [
                "Summarize the key fields and dates in this document.",
                "Are there any low-confidence fields that need review?",
            ]
        return QAResult(
            answer=ans,
            grounded=True,
            citations=citations,
            suggested_followups=followups,
            provider="demo",
            model_name="builtin-demo-qa",
            prompt_tokens=310,
            completion_tokens=140,
        )

    # 严格防幻觉拒答（Strict Abstention）：文档中未检索到依据时明确说明
    if lang == "zh":
        ans = (
            f"在当前文档《{doc.filename}》中未找到与您问题相关的依据（已开启严格防幻觉拒答机制，拒绝编造文档外信息）。\n"
            "您可以尝试点击上方的推荐问题，或询问文档中实际包含的金额、税率、条款、日期或主体信息。"
        )
        followups = ["总结这份文档的核心信息。", "这份文档有哪些需要重点复核的细节？"]
    else:
        ans = (
            f"**Not found in this document**: No supporting evidence for your question was found in `{doc.filename}` (strict anti-hallucination grounding is enabled).\n"
            "Try one of the suggested questions above, or ask about specific amounts, dates, clauses, or entities present in the document."
        )
        followups = [
            "Summarize the key details of this document.",
            "Are there any discrepancies or risk clauses to review?",
        ]

    return QAResult(
        answer=ans,
        grounded=False,
        citations=[],
        suggested_followups=followups,
        provider="demo",
        model_name="builtin-demo-qa",
        prompt_tokens=220,
        completion_tokens=90,
    )
