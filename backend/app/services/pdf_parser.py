"""文档解析服务：负责 PDF/图片逐页高清渲染、电子文本层提取与精确 BBox 坐标匹配。"""

from __future__ import annotations

import logging
import re
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pypdfium2 as pdfium
import pypdfium2.raw as pdfium_c
from PIL import Image, ImageOps

from app.config import PAGES_DIR, account_root

logger = logging.getLogger(__name__)

# pypdfium2 官方明确说明不支持多线程并发访问原生 PDFium 库（即使处理不同文档），
# 因此使用进程内共享锁串行化所有 PDFium 原生对象生命周期；PNG 写盘在锁外逐页流式执行。
_PDFIUM_LOCK = threading.Lock()


@dataclass
class ParsedLine:
    """电子 PDF 中的单行可见文本及其 0-1000 归一化坐标。"""

    page: int
    text: str
    bbox: list[float]  # [ymin, xmin, ymax, xmax]


@dataclass
class _VisibleGlyph:
    """单个经过 CropBox 可见性过滤后的字形及其原始文本空间与渲染坐标信息。"""

    char: str
    raw_loose: tuple[float, float, float, float]  # (l, b, r, t) 未旋转 PDF 文本空间
    norm_bbox: list[float]  # [ymin, xmin, ymax, xmax] 旋转后渲染 PNG 的 0..1000 坐标
    preceded_by_space: bool = False


@dataclass
class _VisibleSpan:
    """同一 PDF 文本基线上连续的可见字形片段（同时携带未旋转文本空间框与渲染归一化框）。"""

    chars: list[str]
    char_bboxes: list[list[float] | None]
    raw_bbox: tuple[float, float, float, float]  # (l, b, r, t) 用于阅读顺序与分栏判定
    norm_bbox: list[float]  # 用于渲染 PNG 高亮


@dataclass
class _LogicalLine:
    """未旋转文本空间中的单栏连续逻辑行。"""

    text: str
    chars: list[str]
    char_bboxes: list[list[float] | None]
    raw_bbox: tuple[float, float, float, float]  # (l, b, r, t)
    norm_bbox: list[float]


@dataclass
class _TextSegment:
    """
    单个视觉栏/段落块内的连续可见文本及逐字符渲染坐标映射。
    不同栏的文本不会拼接到同一个 _TextSegment 中，从而防止字面、跨行与锚点搜索产生跨栏合框。
    """

    text: str
    char_bboxes: list[list[float] | None]
    lines: list[ParsedLine] = field(default_factory=list)


@dataclass
class _PageLayout:
    """
    单页按文字阅读方向重建后的可见文本与分栏块模型。
    full_text_by_page、parsed.lines 与 locate_text_in_pdf 共用同一份可见文本模型：
    - 裁剪框外不可见字形在提取阶段即被丢弃；
    - 字符与坐标均来自同一 PDFium 内部字符索引；
    - 行内/行间阅读顺序沿未旋转文字方向重建（兼容 0/90/180/270 旋转与逆序内容流），
      高亮框独立映射到旋转后的渲染 PNG 坐标系；
    - 不同栏/远距文本块隔离为独立 _TextSegment，禁止跨栏拼接误命中。
    """

    page: int
    text: str
    segments: list[_TextSegment] = field(default_factory=list)


@dataclass
class ParsedDocument:
    """文档预处理结果。"""

    page_count: int
    pages_meta: list[dict[str, Any]] = field(default_factory=list)
    page_image_paths: list[Path] = field(default_factory=list)
    full_text_by_page: dict[int, str] = field(default_factory=dict)
    lines: list[ParsedLine] = field(default_factory=list)
    page_layouts: dict[int, _PageLayout] = field(default_factory=dict)
    has_text_layer: bool = False
    is_pdf: bool = False
    source_path: Path | None = None


def _rect_to_norm(
    rect: tuple[float, float, float, float],
    page_bbox: tuple[float, float, float, float],
    rotation: int,
) -> list[float] | None:
    """
    将 PDFium 未旋转页面坐标系（左下角原点）的矩形 (l, b, r, t)：
    1. 与实际可见渲染框 page_bbox (bx0, by0, bx1, by1) 求交集，丢弃零面积/不可见区域；
    2. 映射为未旋转左上角归一化坐标 [0, 1]；
    3. 按页面旋转角度 (0/90/180/270) 变换为与渲染 PNG 完全对齐的 0-1000 [ymin, xmin, ymax, xmax]。
    """
    bx0, by0, bx1, by1 = page_bbox
    bw = bx1 - bx0
    bh = by1 - by0
    if bw <= 0 or bh <= 0:
        return None

    l, b, r, t = rect
    ix0 = max(bx0, min(l, r))
    iy0 = max(by0, min(b, t))
    ix1 = min(bx1, max(l, r))
    iy1 = min(by1, max(b, t))
    if ix1 <= ix0 or iy1 <= iy0:
        return None

    u0 = (ix0 - bx0) / bw
    u1 = (ix1 - bx0) / bw
    v0 = (by1 - iy1) / bh
    v1 = (by1 - iy0) / bh

    rot = int(rotation or 0) % 360
    if rot == 0:
        ymin, xmin, ymax, xmax = v0, u0, v1, u1
    elif rot == 90:
        ymin, xmin, ymax, xmax = u0, 1.0 - v1, u1, 1.0 - v0
    elif rot == 180:
        ymin, xmin, ymax, xmax = 1.0 - v1, 1.0 - u1, 1.0 - v0, 1.0 - u0
    elif rot == 270:
        ymin, xmin, ymax, xmax = 1.0 - u1, v0, 1.0 - u0, v1
    else:
        ymin, xmin, ymax, xmax = v0, u0, v1, u1

    return [
        round(max(0.0, min(1000.0, ymin * 1000.0)), 1),
        round(max(0.0, min(1000.0, xmin * 1000.0)), 1),
        round(max(0.0, min(1000.0, ymax * 1000.0)), 1),
        round(max(0.0, min(1000.0, xmax * 1000.0)), 1),
    ]


def _merge_norm_bboxes(bboxes: list[list[float]]) -> list[float]:
    """合并多个可见归一化矩形框。"""
    return [
        round(min(b[0] for b in bboxes), 1),
        round(min(b[1] for b in bboxes), 1),
        round(max(b[2] for b in bboxes), 1),
        round(max(b[3] for b in bboxes), 1),
    ]


def _merge_raw_bboxes(
    bboxes: list[tuple[float, float, float, float]],
) -> tuple[float, float, float, float]:
    """合并多个未旋转 PDF 文本空间矩形框 (l, b, r, t)。"""
    return (
        min(b[0] for b in bboxes),
        min(b[1] for b in bboxes),
        max(b[2] for b in bboxes),
        max(b[3] for b in bboxes),
    )


def _pad_bbox(norm: list[float], pad: float = 2.5) -> list[float]:
    """给归一化高亮框四周增加极轻微留白，视觉观感更舒适。"""
    return [
        round(max(0.0, norm[0] - pad), 1),
        round(max(0.0, norm[1] - pad), 1),
        round(min(1000.0, norm[2] + pad), 1),
        round(min(1000.0, norm[3] + pad), 1),
    ]


def _finalize_glyph_run(glyphs: list[_VisibleGlyph]) -> _VisibleSpan | None:
    """将连续的同基线可见字形封装为一个 _VisibleSpan，保留词间空格。"""
    if not glyphs:
        return None
    chars: list[str] = []
    char_bboxes: list[list[float] | None] = []
    raw_boxes: list[tuple[float, float, float, float]] = []
    norm_boxes: list[list[float]] = []

    for idx, g in enumerate(glyphs):
        if idx > 0:
            prev = glyphs[idx - 1]
            prev_l, prev_b, prev_r, prev_t = prev.raw_loose
            curr_l, curr_b, curr_r, curr_t = g.raw_loose
            char_h = max(prev_t - prev_b, curr_t - curr_b, 1.0)
            gap = curr_l - prev_r
            if g.preceded_by_space or gap > char_h * 0.22:
                chars.append(" ")
                char_bboxes.append(None)
        chars.append(g.char)
        char_bboxes.append(g.norm_bbox)
        raw_boxes.append(g.raw_loose)
        norm_boxes.append(g.norm_bbox)

    if not norm_boxes:
        return None
    return _VisibleSpan(
        chars=chars,
        char_bboxes=char_bboxes,
        raw_bbox=_merge_raw_bboxes(raw_boxes),
        norm_bbox=_merge_norm_bboxes(norm_boxes),
    )


def _extract_visible_spans_from_textpage(
    textpage: Any,
    page_bbox: tuple[float, float, float, float],
    rotation: int,
) -> list[_VisibleSpan]:
    """
    直接遍历 PDFium 内部字符索引（0..count_chars()-1）：
    - 用 FPDFText_GetUnicode 与 get_charbox 保证字符与几何框 100% 一一对应；
    - 丢弃与可见 CropBox 无正面积交集的字形（部分裁剪行不会泄露不可见前缀/后缀）；
    - 按未旋转 PDF 文本方向（+x 行内，-y 行间）切分为连续可见片段。
    """
    count = textpage.count_chars()
    if count <= 0:
        return []

    spans: list[_VisibleSpan] = []
    current_run: list[_VisibleGlyph] = []
    pending_space = False
    i = 0

    def _flush() -> None:
        nonlocal current_run, pending_space
        span = _finalize_glyph_run(current_run)
        if span is not None:
            spans.append(span)
        current_run = []
        pending_space = False

    while i < count:
        code = int(pdfium_c.FPDFText_GetUnicode(textpage.raw, i))
        step = 1
        ch = ""

        # 处理 UTF-16 代理对（如 Emoji 或扩展 CJK 字符）
        if 0xD800 <= code <= 0xDBFF and i + 1 < count:
            low = int(pdfium_c.FPDFText_GetUnicode(textpage.raw, i + 1))
            if 0xDC00 <= low <= 0xDFFF:
                ch = chr(0x10000 + ((code - 0xD800) << 10) + (low - 0xDC00))
                step = 2
        elif code > 0:
            ch = chr(code)

        if not ch or ch == "\x00":
            i += step
            continue

        if ch in ("\r", "\n"):
            _flush()
            i += step
            continue

        if ch.isspace():
            if current_run:
                pending_space = True
            i += step
            continue

        tight = textpage.get_charbox(i, loose=False)
        loose = textpage.get_charbox(i, loose=True)
        tight_valid = (max(tight[0], tight[2]) > min(tight[0], tight[2])) and (
            max(tight[1], tight[3]) > min(tight[1], tight[3])
        )
        geom_rect = tight if tight_valid else loose
        norm = _rect_to_norm(geom_rect, page_bbox, rotation)

        if norm is None:
            _flush()
            i += step
            continue

        if current_run:
            prev = current_run[-1]
            prev_l, prev_b, prev_r, prev_t = prev.raw_loose
            curr_l, curr_b, curr_r, curr_t = loose
            prev_h = max(prev_t - prev_b, 1.0)
            curr_h = max(curr_t - curr_b, 1.0)
            min_h = min(prev_h, curr_h)
            max_h = max(prev_h, curr_h)
            prev_cy = (prev_b + prev_t) * 0.5
            curr_cy = (curr_b + curr_t) * 0.5
            gap = curr_l - prev_r

            same_baseline = abs(curr_cy - prev_cy) <= min_h * 0.55 and (max_h / min_h) <= 1.6
            forward_x = curr_l >= prev_l - min_h * 0.25
            # 保留潜在栏沟，待比较相邻行后再决定是否拼接。
            within_run_gap = gap <= max(max_h, 10.0)

            if not (same_baseline and forward_x and within_run_gap):
                _flush()

        current_run.append(
            _VisibleGlyph(
                char=ch,
                raw_loose=loose,
                norm_bbox=norm,
                preceded_by_space=pending_space if current_run else False,
            )
        )
        pending_space = False
        i += step

    _flush()
    return spans


def _build_page_layout(
    page_num: int,
    spans: list[_VisibleSpan],
) -> tuple[_PageLayout, list[ParsedLine]]:
    """
    沿未旋转 PDF 文字阅读方向（从上到下 -t，从左到右 l）重建逻辑行与分栏块：
    1. 同基线且横向间距紧凑的 span 合并为同一逻辑行；超过栏沟阈值的左右栏保持分离；
    2. 上下相邻且属于同一栏的逻辑行聚合成独立 _TextSegment（段落/栏块），
       避免旋转页面倒序与同高度左右栏被拼成同一句。
    """
    if not spans:
        return _PageLayout(page=page_num, text="", segments=[]), []

    # 在未旋转 PDF 文本空间中按行顶由高到低（-t）、行左由小到大（l）排序
    sorted_spans = sorted(spans, key=lambda s: (-s.raw_bbox[3], s.raw_bbox[0]))

    # 第一步：将同一未旋转基线上的 span 分到同一水平带
    raw_rows: list[list[_VisibleSpan]] = []
    for span in sorted_spans:
        sl, sb, sr, st = span.raw_bbox
        sh = max(st - sb, 1.0)
        placed = False

        for row in raw_rows:
            row_b = min(item.raw_bbox[1] for item in row)
            row_t = max(item.raw_bbox[3] for item in row)
            row_h = max(row_t - row_b, 1.0)
            overlap_y = min(row_t, st) - max(row_b, sb)
            min_h = min(row_h, sh)
            max_h = max(row_h, sh)
            if overlap_y >= min_h * 0.5 and (max_h / min_h) <= 1.65:
                # 防止水平重叠元素（如印章盖在标题上方）混入同一行
                has_x_overlap = any(
                    min(item.raw_bbox[2], sr) > max(item.raw_bbox[0], sl) + 1.0
                    for item in row
                )
                if not has_x_overlap:
                    row.append(span)
                    placed = True
                    break
        if not placed:
            raw_rows.append([span])

    raw_rows.sort(
        key=lambda row: (
            -max(item.raw_bbox[3] for item in row),
            min(item.raw_bbox[0] for item in row),
        )
    )

    # 第二步：同一横向空白在相邻行重复出现时，即使较窄也视为栏沟。
    for row in raw_rows:
        row.sort(key=lambda item: item.raw_bbox[0])
    row_gaps = [
        [
            (left.raw_bbox[2], right.raw_bbox[0])
            for left, right in zip(row, row[1:])
        ]
        for row in raw_rows
    ]
    logical_lines: list[_LogicalLine] = []
    for row_idx, row in enumerate(raw_rows):
        adjacent_gaps = (
            row_gaps[max(0, row_idx - 1):row_idx]
            + row_gaps[row_idx + 1:row_idx + 2]
        )
        clusters: list[list[_VisibleSpan]] = [[row[0]]]
        for span in row[1:]:
            prev_span = clusters[-1][-1]
            prev_h = max(prev_span.raw_bbox[3] - prev_span.raw_bbox[1], 1.0)
            curr_h = max(span.raw_bbox[3] - span.raw_bbox[1], 1.0)
            line_h = max(prev_h, curr_h)
            gap_left = prev_span.raw_bbox[2]
            gap_right = span.raw_bbox[0]
            gap = gap_right - gap_left
            repeated_gutter = gap >= line_h and any(
                abs(other_right - gap_right) <= line_h * 0.5
                and min(other_right, gap_right) - max(other_left, gap_left) >= line_h
                for gaps in adjacent_gaps
                for other_left, other_right in gaps
            )
            if gap <= max(line_h * 3.2, 36.0) and not repeated_gutter:
                clusters[-1].append(span)
            else:
                clusters.append([span])

        for cluster in clusters:
            line_chars: list[str] = []
            line_bboxes: list[list[float] | None] = []
            for idx, sp in enumerate(cluster):
                if idx > 0:
                    line_chars.append(" ")
                    line_bboxes.append(None)
                line_chars.extend(sp.chars)
                line_bboxes.extend(sp.char_bboxes)
            line_text = "".join(line_chars).strip()
            if not line_text:
                continue
            logical_lines.append(
                _LogicalLine(
                    text=line_text,
                    chars=line_chars,
                    char_bboxes=line_bboxes,
                    raw_bbox=_merge_raw_bboxes([sp.raw_bbox for sp in cluster]),
                    norm_bbox=_merge_norm_bboxes([sp.norm_bbox for sp in cluster]),
                )
            )

    # 第三步：将属于同一栏且上下相邻的逻辑行聚合为独立的 _TextSegment 块
    raw_blocks: list[list[_LogicalLine]] = []
    for line in logical_lines:
        ll, lb, lr, lt = line.raw_bbox
        lh = max(lt - lb, 1.0)
        best_block: list[_LogicalLine] | None = None
        best_vgap = float("inf")

        for block in raw_blocks:
            last = block[-1]
            pl, pb, pr, pt = last.raw_bbox
            ph = max(pt - pb, 1.0)
            line_h = max(ph, lh)
            # 在未旋转 PDF 空间中，下方行的顶边 lt 小于等于上方行的底边 pb（允许极轻微行框交叠）
            vgap = pb - lt
            if not (-line_h * 0.4 <= vgap <= line_h * 2.8):
                continue
            # 同栏判定：与该块横向区间有重叠，或左边缘紧凑对齐
            block_l = min(item.raw_bbox[0] for item in block)
            block_r = max(item.raw_bbox[2] for item in block)
            x_overlap = min(block_r, lr) > max(block_l, ll)
            left_aligned = abs(ll - block_l) <= max(line_h * 3.0, 36.0)
            if (x_overlap or left_aligned) and vgap < best_vgap:
                best_vgap = vgap
                best_block = block

        if best_block is not None:
            best_block.append(line)
        else:
            raw_blocks.append([line])

    # 按块首行在阅读空间的位置排序（由上到下、由左到右）
    raw_blocks.sort(key=lambda blk: (-blk[0].raw_bbox[3], blk[0].raw_bbox[0]))

    segments: list[_TextSegment] = []
    parsed_lines: list[ParsedLine] = []
    segment_texts: list[str] = []

    for blk in raw_blocks:
        seg_chars: list[str] = []
        seg_bboxes: list[list[float] | None] = []
        seg_parsed_lines: list[ParsedLine] = []
        for line in blk:
            pl_obj = ParsedLine(page=page_num, text=line.text, bbox=line.norm_bbox)
            seg_parsed_lines.append(pl_obj)
            parsed_lines.append(pl_obj)
            if seg_chars:
                seg_chars.append("\n")
                seg_bboxes.append(None)
            seg_chars.extend(line.chars)
            seg_bboxes.extend(line.char_bboxes)
        seg_text = "".join(seg_chars)
        segments.append(
            _TextSegment(text=seg_text, char_bboxes=seg_bboxes, lines=seg_parsed_lines)
        )
        segment_texts.append(seg_text)

    layout = _PageLayout(
        page=page_num,
        text="\n".join(segment_texts),
        segments=segments,
    )
    return layout, parsed_lines


def read_pdf_creator_and_first_page_text(file_path: Path) -> tuple[str, str]:
    """在共享锁保护下读取 PDF 元数据 Creator 与首页可见文本，供样本缓存版本校验使用。"""
    with _PDFIUM_LOCK:
        pdf_doc = pdfium.PdfDocument(file_path)
        try:
            creator = str(pdf_doc.get_metadata_value("Creator") or "")
            if len(pdf_doc) == 0:
                return creator, ""
            layout, _ = _extract_single_page_layout_from_doc(pdf_doc, 0)
            return creator, layout.text
        finally:
            pdf_doc.close()


def _get_pdf_page_count_locked(file_path: Path) -> int:
    """在锁内获取 PDF 页数并立即释放原生句柄。"""
    with _PDFIUM_LOCK:
        pdf_doc = pdfium.PdfDocument(file_path)
        try:
            return len(pdf_doc)
        finally:
            pdf_doc.close()


def _render_single_page_locked(file_path: Path, page_idx: int) -> Image.Image:
    """
    在锁内渲染单页为独立 RGB PIL Image 并立即释放 PDFium 原生位图/页/文档句柄。
    每次仅驻留一页解码图像，避免多页大文档导致内存线性膨胀。
    """
    with _PDFIUM_LOCK:
        pdf_doc = pdfium.PdfDocument(file_path)
        page = None
        bitmap = None
        try:
            page = pdf_doc[page_idx]
            # 2.0x 缩放约 144 DPI，兼顾高清阅读清晰度与模型推理速度
            bitmap = page.render(scale=2.0)
            return bitmap.to_pil().convert("RGB")
        finally:
            if bitmap is not None:
                bitmap.close()
            if page is not None:
                page.close()
            pdf_doc.close()


def _extract_single_page_layout_from_doc(
    pdf_doc: pdfium.PdfDocument,
    page_idx: int,
) -> tuple[_PageLayout, list[ParsedLine]]:
    """从已打开的 PdfDocument 提取单页阅读顺序可见布局与行坐标（调用方须持有 _PDFIUM_LOCK）。"""
    page = pdf_doc[page_idx]
    textpage = None
    try:
        page_bbox = page.get_bbox()
        rotation = page.get_rotation()
        textpage = page.get_textpage()
        spans = _extract_visible_spans_from_textpage(textpage, page_bbox, rotation)
        return _build_page_layout(page_idx + 1, spans)
    finally:
        if textpage is not None:
            textpage.close()
        page.close()


def _extract_pdf_text_and_lines(
    file_path: Path,
    parsed: ParsedDocument,
    *,
    doc_id: str,
    stage: str,
) -> None:
    """
    在共享锁内逐页提取 PDF 阅读顺序可见文本层、分栏块与行级坐标。
    若任意页面提取失败，记录阶段与页码堆栈并清空已累积的半成品文本，避免污染后续推理。
    """
    current_page = 0
    try:
        with _PDFIUM_LOCK:
            pdf_doc = pdfium.PdfDocument(file_path)
            try:
                parsed.page_count = len(pdf_doc)
                total_chars = 0
                for idx in range(parsed.page_count):
                    current_page = idx + 1
                    layout, page_lines = _extract_single_page_layout_from_doc(pdf_doc, idx)
                    parsed.page_layouts[current_page] = layout
                    parsed.full_text_by_page[current_page] = layout.text
                    parsed.lines.extend(page_lines)
                    total_chars += len(layout.text)
                parsed.has_text_layer = total_chars >= 15
            finally:
                pdf_doc.close()
    except Exception:
        logger.exception(
            "PDF 文本层解析失败，已清空半成品文本并降级为无文本层模式: stage=%s, doc_id=%s, page=%d, path=%s",
            stage,
            doc_id,
            current_page,
            file_path,
        )
        parsed.page_layouts.clear()
        parsed.full_text_by_page.clear()
        parsed.lines.clear()
        parsed.has_text_layer = False


def _add_ocr(parsed: ParsedDocument):
    import os
    import json
    import subprocess

    if os.name != "nt" or os.getenv("DOCPULSE_OCR") != "1":
        return
    script = Path(__file__).with_name("windows_ocr.ps1")
    for image in parsed.page_image_paths:
        page = int(image.stem.split("_")[-1])
        if len(parsed.full_text_by_page.get(page, "").strip()) >= 15:
            continue
        cache = image.with_suffix(".ocr.json")
        try:
            if cache.exists() and cache.stat().st_mtime_ns >= image.stat().st_mtime_ns:
                rows = json.loads(cache.read_text("utf8"))
            else:
                result = subprocess.run(
                    [os.path.join(os.environ["SystemRoot"], "System32", "WindowsPowerShell", "v1.0", "powershell.exe"),
                     "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", "-File", str(script)],
                    env={"SystemRoot": os.environ["SystemRoot"], "TEMP": os.environ["TEMP"],
                         "USERPROFILE": os.environ["USERPROFILE"], "LOCALAPPDATA": os.environ["LOCALAPPDATA"],
                         "DOCPULSE_OCR_IMAGE": str(image.resolve())},
                    capture_output=True, timeout=35, check=True, creationflags=subprocess.CREATE_NO_WINDOW)
                rows = json.loads(result.stdout)
                cache.write_text(json.dumps(rows), "utf8")
            with Image.open(image) as im:
                size = [im.height, im.width] * 2
            segments = []
            for row in rows:
                words = row["words"]
                if not words:
                    continue
                boxes = [[1000 * x / dim for x, dim in zip(w["box"], size)] for w in words]
                text = " ".join(w["text"] for w in words)
                chars = []
                for word, box in zip(words, boxes):
                    chars.extend([box] * len(word["text"]) + [None])
                line = ParsedLine(page, text, _merge_norm_bboxes(boxes))
                segments.append(_TextSegment(text, chars[:-1], [line]))
            if segments:
                text = "\n".join(s.text for s in segments)
                parsed.full_text_by_page[page] = text
                parsed.page_layouts[page] = _PageLayout(page, text, segments)
                parsed.lines = [line for line in parsed.lines if line.page != page]
                parsed.lines.extend(s.lines[0] for s in segments)
                parsed.has_text_layer = True
        except (OSError, ValueError, subprocess.SubprocessError, KeyError, TypeError):
            logger.warning("Windows OCR unavailable for page %s, keeping original layout", page)


def parse_and_render_document(doc_id: str, file_path: Path, content_type: str) -> ParsedDocument:
    """将上传的 PDF 或图片渲染为标准 PNG 页面图，并提取电子文本层坐标。"""
    out_dir = (account_root.get() / "pages" if account_root.get() else PAGES_DIR) / doc_id
    out_dir.mkdir(parents=True, exist_ok=True)

    is_pdf = content_type == "application/pdf" or file_path.suffix.lower() == ".pdf"
    parsed = (_parse_pdf if is_pdf else _parse_image)(doc_id, file_path, out_dir)
    _add_ocr(parsed)
    return parsed


def _parse_pdf(doc_id: str, file_path: Path, out_dir: Path) -> ParsedDocument:
    """使用 pypdfium2 逐页流式渲染 PNG，并在锁内提取与可见区域对齐的文本层与行坐标。"""
    parsed = ParsedDocument(page_count=0, is_pdf=True, source_path=file_path)

    page_count = _get_pdf_page_count_locked(file_path)
    parsed.page_count = page_count

    for idx in range(page_count):
        page_num = idx + 1
        pil_image = _render_single_page_locked(file_path, idx)
        try:
            img_path = out_dir / f"page_{page_num}.png"
            pil_image.save(img_path, format="PNG")
            width, height = pil_image.size
        finally:
            pil_image.close()

        parsed.page_image_paths.append(img_path)
        parsed.pages_meta.append(
            {
                "page": page_num,
                "image_url": f"/static/pages/{doc_id}/page_{page_num}.png",
                "width": width,
                "height": height,
            }
        )

    _extract_pdf_text_and_lines(file_path, parsed, doc_id=doc_id, stage="upload")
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
    out_dir = (account_root.get() / "pages" if account_root.get() else PAGES_DIR) / doc_id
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

    if is_pdf and file_path.exists():
        _extract_pdf_text_and_lines(file_path, parsed, doc_id=doc_id, stage="qa")
    _add_ocr(parsed)
    return parsed


def _parse_image(doc_id: str, file_path: Path, out_dir: Path) -> ParsedDocument:
    """标准化处理图片文件（自动纠偏 EXIF 旋转并输出 PNG）。"""
    img_path = out_dir / "page_1.png"
    with Image.open(file_path) as raw_img:
        img = ImageOps.exif_transpose(raw_img).convert("RGB")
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
        page_layouts={},
        has_text_layer=False,
        is_pdf=False,
        source_path=file_path,
    )


def _compact_str(text: str) -> str:
    """去除空白与常见标点符号，便于做鲁棒子串匹配。"""
    return re.sub(r"[\s￥¥,，。:：;；()（）\[\]【】\-_/·]+", "", str(text)).lower()


def _build_crossline_regex(query: str) -> str | None:
    """
    构造允许跨行空白的正则：
    - 英文单词之间用 \\s+ 连接；
    - 中文字符之间允许 \\s*（适配中文长句任意位置折行）。
    """
    cleaned = query.strip()
    if not cleaned or len(cleaned) > 250:
        return None
    parts = [p for p in re.split(r"\s+", cleaned) if p]
    if not parts:
        return None

    token_patterns: list[str] = []
    for part in parts:
        if any(ord(ch) > 127 for ch in part):
            token_patterns.append(r"\s*".join(re.escape(ch) for ch in part))
        else:
            token_patterns.append(re.escape(part))
    return r"\s+".join(token_patterns)


def _build_candidate_anchors(query: str) -> list[str]:
    """
    为单个长引用候选生成必须全部按序命中的子句或首尾锚点列表：
    - 若按标点切出多个子句（>= 2），要求所有子句均在同一分栏段落内按序命中，
      防止带标点的隐藏前缀引用或跨栏拼接引用被误判为完整证据；
    - 若为无标点切分的长短语，使用首尾锚点 [prefix, suffix] 并要求两者全部按序命中。
    """
    clauses = [
        clause.strip()
        for clause in re.split(r"[；;，,。]", query)
        if clause.strip()
    ]
    if len(clauses) >= 2:
        return clauses

    if len(query) >= 16:
        prefix = query[:8].strip()
        suffix = query[-8:].strip()
        if len(prefix) >= 4 and len(suffix) >= 4 and prefix != suffix:
            return [prefix, suffix]
    return []


def _segment_span_bbox(segment: _TextSegment, start: int, end: int) -> list[float] | None:
    """汇总分栏块区间 [start, end) 内所有字符的精确可见归一化坐标。"""
    boxes = [b for b in segment.char_bboxes[start:end] if b is not None]
    if not boxes:
        return None
    return _merge_norm_bboxes(boxes)


def _find_first_layout_regex_hit(layout: _PageLayout, pattern: str) -> list[float] | None:
    """在单页各独立分栏块内依次查找首个正则命中（绝不跨栏匹配）。"""
    for segment in layout.segments:
        if not segment.text:
            continue
        for match in re.finditer(pattern, segment.text, flags=re.IGNORECASE):
            norm = _segment_span_bbox(segment, match.start(), match.end())
            if norm is not None:
                return norm
    return None


def _find_ordered_anchor_hit(layout: _PageLayout, anchors: list[str]) -> list[float] | None:
    """
    在单个分栏块（_TextSegment）内要求所有必要锚点按原文顺序命中且间距受控（<= 120 字符）。
    只要有任意必要子句/锚点缺失，即视为不构成完整引用并返回 None，绝不把后缀冒充整句。
    """
    if not anchors:
        return None

    for segment in layout.segments:
        if not segment.text:
            continue
        hits: list[tuple[int, int, list[float]]] = []
        cursor = 0
        all_matched = True
        for anchor in anchors:
            pattern = _build_crossline_regex(anchor) or re.escape(anchor)
            matched = False
            for match in re.finditer(pattern, segment.text[cursor:], flags=re.IGNORECASE):
                abs_start = cursor + match.start()
                abs_end = cursor + match.end()
                if hits and (abs_start - hits[-1][1]) > 120:
                    continue
                norm = _segment_span_bbox(segment, abs_start, abs_end)
                if norm is not None:
                    hits.append((abs_start, abs_end, norm))
                    cursor = abs_end
                    matched = True
                    break
            if not matched:
                all_matched = False
                break

        if all_matched and len(hits) == len(anchors):
            return _merge_norm_bboxes([h[2] for h in hits])

    return None


def locate_text_in_pdf(
    parsed: ParsedDocument,
    candidates: list[str],
    preferred_page: int | None = None,
    *,
    full_quote_only: bool = False,
) -> tuple[int, list[float]] | None:
    """
    在电子版 PDF 中精准查找文本对应的 (page, [ymin, xmin, ymax, xmax]) 坐标。
    全部搜索均在各独立分栏块（_PageLayout.segments）内执行：
    1. 严格保持候选优先级：对高优先级完整引用先依次尝试「字面精确」与「跨行空白归一化」匹配，
       两者均未命中再尝试后续次要候选；
    2. 同高度左右栏已隔离为独立分栏块，不会跨栏拼接或跨栏合框；
    3. 裁剪框外字形已在提取阶段排除，阶段 3 要求所有必要子句/首尾锚点在同一栏内按序命中，
       不会把可见后缀冒充包含隐藏前缀的完整引用；
    4. 阶段 4 仅在同一分栏块内执行归一化子串回退。
    """
    if not parsed.has_text_layer or (not parsed.is_pdf and not parsed.page_layouts):
        return None

    clean_candidates = [str(c).strip() for c in candidates if c and str(c).strip()]
    if not clean_candidates:
        return None

    page_order = list(range(1, parsed.page_count + 1))
    if preferred_page and 1 <= preferred_page <= parsed.page_count:
        page_order.remove(preferred_page)
        page_order.insert(0, preferred_page)

    if not parsed.page_layouts and parsed.source_path and parsed.source_path.exists():
        _extract_pdf_text_and_lines(parsed.source_path, parsed, doc_id="locate", stage="locate")
        if not parsed.has_text_layer:
            return None

    # 阶段 1 & 2（按候选优先级）：对每个候选先做字面精确，再做跨行空白归一化完整匹配
    for query in clean_candidates:
        if len(query) < 2:
            continue
        literal_pat = re.escape(query)
        cross_pat = _build_crossline_regex(query) if len(query) >= 4 else None

        for pno in page_order:
            layout = parsed.page_layouts.get(pno)
            if layout is None:
                continue
            norm = _find_first_layout_regex_hit(layout, literal_pat)
            if norm is not None:
                return pno, _pad_bbox(norm)

        if cross_pat:
            for pno in page_order:
                layout = parsed.page_layouts.get(pno)
                if layout is None:
                    continue
                norm = _find_first_layout_regex_hit(layout, cross_pat)
                if norm is not None:
                    return pno, _pad_bbox(norm)

    # 引用核验不能使用局部锚点或宽松子串回退。
    if full_quote_only:
        return None

    # 阶段 3：单栏段落内要求所有必要子句/首尾锚点按序命中
    for query in clean_candidates:
        anchors = _build_candidate_anchors(query)
        if not anchors:
            continue
        for pno in page_order:
            layout = parsed.page_layouts.get(pno)
            if layout is None:
                continue
            norm = _find_ordered_anchor_hit(layout, anchors)
            if norm is not None:
                return pno, _pad_bbox(norm)

    # 阶段 4：单分栏块内归一化子串回退（尊重分栏边界且不匹配未出现的隐藏前缀）
    for query in clean_candidates:
        q_compact = _compact_str(query)
        if len(q_compact) < 2:
            continue
        for pno in page_order:
            layout = parsed.page_layouts.get(pno)
            if layout is None:
                continue
            for segment in layout.segments:
                seg_compact = _compact_str(segment.text)
                if q_compact not in seg_compact:
                    continue
                # 若整句存在于该分栏块中，优先返回包含查询的单行，否则合并该块内命中的多行
                matched_lines = [
                    ln for ln in segment.lines if q_compact in _compact_str(ln.text)
                ]
                if matched_lines:
                    return pno, matched_lines[0].bbox
                covered_lines = [
                    ln
                    for ln in segment.lines
                    if len(_compact_str(ln.text)) >= 6 and _compact_str(ln.text) in q_compact
                ]
                if covered_lines:
                    return pno, _merge_norm_bboxes([ln.bbox for ln in covered_lines])

    return None
