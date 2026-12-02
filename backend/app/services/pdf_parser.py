"""文档解析服务：负责 PDF/图片逐页高清渲染、电子文本层提取与精确 BBox 坐标匹配。"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pymupdf as fitz
from PIL import Image, ImageOps

from app.config import PAGES_DIR


@dataclass
class ParsedLine:
    """电子 PDF 中的单行文本及其 0-1000 归一化坐标。"""

    page: int
    text: str
    bbox: list[float]  # [ymin, xmin, ymax, xmax]


@dataclass
class ParsedDocument:
    """文档预处理结果。"""

    page_count: int
    pages_meta: list[dict[str, Any]] = field(default_factory=list)
    page_image_paths: list[Path] = field(default_factory=list)
    full_text_by_page: dict[int, str] = field(default_factory=dict)
    lines: list[ParsedLine] = field(default_factory=list)
    has_text_layer: bool = False
    is_pdf: bool = False
    source_path: Path | None = None


def _normalize_rect(rect: fitz.Rect, page_width: float, page_height: float) -> list[float]:
    """将 PyMuPDF 的 [x0, y0, x1, y1] 转换为统一的 0-1000 [ymin, xmin, ymax, xmax]。"""
    if page_width <= 0 or page_height <= 0:
        return [0.0, 0.0, 0.0, 0.0]
    ymin = max(0.0, min(1000.0, (rect.y0 / page_height) * 1000.0))
    xmin = max(0.0, min(1000.0, (rect.x0 / page_width) * 1000.0))
    ymax = max(0.0, min(1000.0, (rect.y1 / page_height) * 1000.0))
    xmax = max(0.0, min(1000.0, (rect.x1 / page_width) * 1000.0))
    return [round(ymin, 1), round(xmin, 1), round(ymax, 1), round(xmax, 1)]


def parse_and_render_document(doc_id: str, file_path: Path, content_type: str) -> ParsedDocument:
    """将上传的 PDF 或图片渲染为标准 PNG 页面图，并提取电子文本层坐标。"""
    out_dir = PAGES_DIR / doc_id
    out_dir.mkdir(parents=True, exist_ok=True)

    is_pdf = content_type == "application/pdf" or file_path.suffix.lower() == ".pdf"
    if is_pdf:
        return _parse_pdf(doc_id, file_path, out_dir)
    return _parse_image(doc_id, file_path, out_dir)


def _parse_pdf(doc_id: str, file_path: Path, out_dir: Path) -> ParsedDocument:
    """使用 PyMuPDF 渲染 PDF 每页并提取文本与行坐标。"""
    parsed = ParsedDocument(page_count=0, is_pdf=True, source_path=file_path)

    with fitz.open(file_path) as pdf:
        parsed.page_count = len(pdf)
        total_chars = 0

        for idx, page in enumerate(pdf):
            page_num = idx + 1
            # 2.0x 缩放约 144 DPI，兼顾高清阅读清晰度与模型推理速度
            pix = page.get_pixmap(matrix=fitz.Matrix(2.0, 2.0), alpha=False)
            img_path = out_dir / f"page_{page_num}.png"
            pix.save(str(img_path))

            parsed.page_image_paths.append(img_path)
            parsed.pages_meta.append(
                {
                    "page": page_num,
                    "image_url": f"/static/pages/{doc_id}/page_{page_num}.png",
                    "width": pix.width,
                    "height": pix.height,
                }
            )

            # 提取文本层与行级坐标
            page_text = page.get_text("text").strip()
            parsed.full_text_by_page[page_num] = page_text
            total_chars += len(page_text)

            page_rect = page.rect
            text_dict = page.get_text("dict")
            for block in text_dict.get("blocks", []):
                if block.get("type") != 0:
                    continue
                for line in block.get("lines", []):
                    spans_text = "".join(s.get("text", "") for s in line.get("spans", [])).strip()
                    if not spans_text:
                        continue
                    bbox_raw = line.get("bbox")
                    if bbox_raw and len(bbox_raw) == 4:
                        norm = _normalize_rect(
                            fitz.Rect(bbox_raw), page_rect.width, page_rect.height
                        )
                        parsed.lines.append(
                            ParsedLine(page=page_num, text=spans_text, bbox=norm)
                        )

        parsed.has_text_layer = total_chars >= 15

    return parsed


def load_parsed_document_for_qa(
    doc_id: str,
    file_path: Path,
    content_type: str,
    pages_meta: list[dict[str, Any]],
) -> ParsedDocument:
    """
    轻量加载已有文档的文本层与行级坐标（不重复渲染 PNG 页面图），供 Ask AI 问答与视觉引用溯源使用。
    """
    out_dir = PAGES_DIR / doc_id
    page_image_paths: list[Path] = []
    for meta in pages_meta:
        pno = int(meta.get("page", 1) or 1)
        candidate = out_dir / f"page_{pno}.png"
        if candidate.exists():
            page_image_paths.append(candidate)

    is_pdf = content_type == "application/pdf" or file_path.suffix.lower() == ".pdf"
    parsed = ParsedDocument(
        page_count=max(1, len(pages_meta)),
        pages_meta=pages_meta,
        page_image_paths=page_image_paths,
        is_pdf=is_pdf,
        source_path=file_path if file_path.exists() else None,
    )

    if not is_pdf or not file_path.exists():
        return parsed

    try:
        with fitz.open(file_path) as pdf:
            parsed.page_count = len(pdf)
            total_chars = 0
            for idx, page in enumerate(pdf):
                page_num = idx + 1
                page_text = page.get_text("text").strip()
                parsed.full_text_by_page[page_num] = page_text
                total_chars += len(page_text)

                page_rect = page.rect
                text_dict = page.get_text("dict")
                for block in text_dict.get("blocks", []):
                    if block.get("type") != 0:
                        continue
                    for line in block.get("lines", []):
                        spans_text = "".join(
                            s.get("text", "") for s in line.get("spans", [])
                        ).strip()
                        if not spans_text:
                            continue
                        bbox_raw = line.get("bbox")
                        if bbox_raw and len(bbox_raw) == 4:
                            norm = _normalize_rect(
                                fitz.Rect(bbox_raw), page_rect.width, page_rect.height
                            )
                            parsed.lines.append(
                                ParsedLine(page=page_num, text=spans_text, bbox=norm)
                            )
            parsed.has_text_layer = total_chars >= 15
    except Exception:
        pass

    return parsed


def _parse_image(doc_id: str, file_path: Path, out_dir: Path) -> ParsedDocument:
    """标准化处理图片文件（自动纠偏 EXIF 旋转并输出 PNG）。"""
    img_path = out_dir / "page_1.png"
    with Image.open(file_path) as raw_img:
        img = ImageOps.exif_transpose(raw_img).convert("RGB")
        # 若超大图则等比压缩到最大边 2048px，保证前端缩放流畅与 API 成本可控
        max_side = 2048
        if max(img.width, img.height) > max_side:
            img.thumbnail((max_side, max_side), Image.Resampling.LANCZOS)
        img.save(img_path, format="PNG")
        width, height = img.size

    return ParsedDocument(
        page_count=1,
        pages_meta=[
            {
                "page": 1,
                "image_url": f"/static/pages/{doc_id}/page_1.png",
                "width": width,
                "height": height,
            }
        ],
        page_image_paths=[img_path],
        full_text_by_page={},
        lines=[],
        has_text_layer=False,
        is_pdf=False,
        source_path=file_path,
    )


def _compact_str(text: str) -> str:
    """去除空白与常见标点符号，便于做鲁棒子串匹配。"""
    return re.sub(r"[\s￥¥,，。:：;；()（）\[\]【】\-_/·]+", "", str(text)).lower()


def _merge_rects(rects: list[fitz.Rect]) -> fitz.Rect:
    """合并同一位置相邻的多个矩形框。"""
    merged = fitz.Rect(rects[0])
    for r in rects[1:]:
        merged.include_rect(r)
    return merged


def locate_text_in_pdf(
    parsed: ParsedDocument,
    candidates: list[str],
    preferred_page: int | None = None,
) -> tuple[int, list[float]] | None:
    """
    在电子版 PDF 中精准查找文本对应的 (page, [ymin, xmin, ymax, xmax]) 坐标。
    优先使用 PyMuPDF 字符级 search_for；若跨行或格式变化则回退到行级模糊匹配。
    """
    if not parsed.is_pdf or not parsed.has_text_layer or not parsed.source_path:
        return None

    clean_candidates = [str(c).strip() for c in candidates if c and str(c).strip()]
    if not clean_candidates:
        return None

    # 决定页面搜索顺序（若模型给出了建议页码，优先在该页查找）
    page_order = list(range(1, parsed.page_count + 1))
    if preferred_page and 1 <= preferred_page <= parsed.page_count:
        page_order.remove(preferred_page)
        page_order.insert(0, preferred_page)

    # 策略 1：PyMuPDF 字符级精准搜索（毫秒级，定位最贴合原文）
    try:
        with fitz.open(parsed.source_path) as pdf:
            for query in clean_candidates:
                # 太短的纯数字容易误命中页码，长度 >= 2 才做字符级精确搜索
                if len(query) < 2:
                    continue
                for pno in page_order:
                    page = pdf[pno - 1]
                    hits = page.search_for(query)
                    if hits:
                        rect = hits[0] if len(hits) == 1 else _merge_rects(hits[:2])
                        # 如果前两个命中框距离太远（说明是文档不同处重复出现），仅取第一个
                        if len(hits) > 1 and abs(hits[1].y0 - hits[0].y0) > 25:
                            rect = hits[0]
                        norm = _normalize_rect(rect, page.rect.width, page.rect.height)
                        # 给高亮框四周增加极轻微留白，视觉观感更舒适
                        padded = [
                            round(max(0.0, norm[0] - 2.5), 1),
                            round(max(0.0, norm[1] - 2.5), 1),
                            round(min(1000.0, norm[2] + 2.5), 1),
                            round(min(1000.0, norm[3] + 2.5), 1),
                        ]
                        return pno, padded
    except Exception:
        pass

    # 策略 2：归一化行级子串匹配（适配金额去逗号、日期格式转换或局部摘录）
    for query in clean_candidates:
        q_compact = _compact_str(query)
        if len(q_compact) < 2:
            continue
        ordered_lines = sorted(
            parsed.lines,
            key=lambda item: (0 if item.page == preferred_page else 1, item.page),
        )
        for line in ordered_lines:
            l_compact = _compact_str(line.text)
            if not l_compact:
                continue
            if q_compact in l_compact or (len(l_compact) >= 6 and l_compact in q_compact):
                return line.page, line.bbox

    # 策略 3：跨行长条款处理——按标点拆分或取多段短锚点进行字符级/行级精准回溯
    sub_queries: list[str] = []
    for query in clean_candidates:
        # 先按分号/逗号拆分子句
        for clause in re.split(r"[；;，,。]", query):
            clause = clause.strip()
            if len(clause) >= 4:
                sub_queries.append(clause)
        # 再提取固定长度滑动锚点（适配任意位置折行）
        if len(query) >= 10:
            sub_queries.extend([query[:8], query[4:12], query[-8:]])

    if sub_queries:
        try:
            with fitz.open(parsed.source_path) as pdf:
                for pno in page_order:
                    page = pdf[pno - 1]
                    matched_rects: list[fitz.Rect] = []
                    for sub in sub_queries:
                        hits = page.search_for(sub)
                        if hits:
                            matched_rects.append(hits[0])
                    if matched_rects:
                        # 仅合并纵向距离接近（同一段落内）的命中框
                        anchor_rect = matched_rects[0]
                        nearby = [
                            r for r in matched_rects if abs(r.y0 - anchor_rect.y0) <= 60
                        ]
                        merged = _merge_rects(nearby)
                        norm = _normalize_rect(merged, page.rect.width, page.rect.height)
                        padded = [
                            round(max(0.0, norm[0] - 2.5), 1),
                            round(max(0.0, norm[1] - 2.5), 1),
                            round(min(1000.0, norm[2] + 2.5), 1),
                            round(min(1000.0, norm[3] + 2.5), 1),
                        ]
                        return pno, padded
        except Exception:
            pass

        ordered_lines = sorted(
            parsed.lines,
            key=lambda item: (0 if item.page == preferred_page else 1, item.page),
        )
        for sub in sub_queries:
            s_compact = _compact_str(sub)
            if len(s_compact) < 4:
                continue
            for line in ordered_lines:
                if s_compact in _compact_str(line.text):
                    return line.page, line.bbox

    return None
