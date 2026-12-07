"""PDF 解析器深度回归测试（零 pytest 依赖，兼容 pytest 与 tests/run_all.py 离线运行器）。

覆盖：
- 并发渲染串行化
- 非对称 CropBox 在 0/90/180/270 四种旋转下的像素级对齐
- 非零 MediaBox 原点在 0/90/180/270 四种旋转下的像素级对齐
- 整行区外拒绝 + 可见重复命中选择
- 同一行部分裁剪（左半裁掉）绝不泄露隐藏前缀
- 跨栏无关锚点绝不横向合框
- 内容流逆序写入按视觉阅读顺序重建并支持跨行完整定位
- 候选优先级保护（完整跨行引用不被短关键词抢占）与同行重复不跨栏合框
- 第 2 页解析异常清空半成品（上传 + QA 双路径）
- 空白页安全渲染
"""

from __future__ import annotations

import logging
import tempfile
import uuid
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

import pypdfium2 as pdfium
from PIL import Image
from reportlab.pdfgen import canvas
from reportlab.pdfbase.pdfmetrics import stringWidth

from app.services import pdf_parser


@contextmanager
def _isolated_workspace():
    """提供临时目录并隔离 pdf_parser.PAGES_DIR，避免污染应用 storage/pages。"""
    with tempfile.TemporaryDirectory(prefix="docpulse_pdf_test_") as tmp:
        tmp_path = Path(tmp)
        with patch.object(pdf_parser, "PAGES_DIR", tmp_path / "pages"):
            yield tmp_path


class _MemoryLogHandler(logging.Handler):
    def __init__(self) -> None:
        super().__init__(level=logging.ERROR)
        self.messages: list[str] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.messages.append(self.format(record))


def _ink_norm_bbox(img_path: Path) -> list[float]:
    """扫描渲染 PNG 中的实际非白墨迹像素，返回 0-1000 归一化 [ymin, xmin, ymax, xmax]。"""
    with Image.open(img_path) as img:
        rgb = img.convert("RGB")
        w, h = rgb.size
        px = rgb.load()
        xs: list[int] = []
        ys: list[int] = []
        for y in range(h):
            for x in range(w):
                r, g, b = px[x, y]
                if r < 240 or g < 240 or b < 240:
                    xs.append(x)
                    ys.append(y)
    assert xs and ys, f"No visible ink pixels found in {img_path}"
    return [
        round(min(ys) / h * 1000.0, 1),
        round(min(xs) / w * 1000.0, 1),
        round(max(ys) / h * 1000.0, 1),
        round(max(xs) / w * 1000.0, 1),
    ]


def _make_pdf(
    path: Path,
    draw_pages: list,
    *,
    pagesize: tuple[int, int] = (400, 400),
    cropbox: tuple[int, int, int, int] | None = None,
    rotation: int = 0,
    mediabox_origin: tuple[int, int] = (0, 0),
) -> None:
    c = canvas.Canvas(str(path), pagesize=pagesize)
    for draw_fn in draw_pages:
        c.setPageSize(pagesize)
        if cropbox is not None:
            c.setCropBox(cropbox)
        if rotation:
            c.setPageRotation(rotation)
        draw_fn(c)
        c.showPage()
    c.save()

    if mediabox_origin != (0, 0):
        # 通过 PDFium 原生 API 修改 MediaBox 并规范重建交叉引用表
        pdf_doc = pdfium.PdfDocument(path)
        try:
            for page in pdf_doc:
                try:
                    page.set_mediabox(
                        mediabox_origin[0],
                        mediabox_origin[1],
                        pagesize[0],
                        pagesize[1],
                    )
                finally:
                    page.close()
            rewritten = path.with_suffix(".rewritten.pdf")
            pdf_doc.save(rewritten)
        finally:
            pdf_doc.close()
        rewritten.replace(path)


def test_concurrent_pdf_rendering_is_serialized_safely() -> None:
    with _isolated_workspace() as tmp_path:
        pdfs: list[Path] = []
        for i in range(4):
            p = tmp_path / f"concurrent_{i}.pdf"
            _make_pdf(p, [lambda c, idx=i: c.drawString(40, 320, f"Concurrent Doc Text {idx}")])
            pdfs.append(p)

        def _run(idx: int) -> pdf_parser.ParsedDocument:
            doc_id = f"conc-{uuid.uuid4().hex[:8]}-{idx}"
            return pdf_parser.parse_and_render_document(doc_id, pdfs[idx], "application/pdf")

        with ThreadPoolExecutor(max_workers=4) as pool:
            results = list(pool.map(_run, range(4)))

        assert len(results) == 4
        for idx, res in enumerate(results):
            assert res.page_count == 1
            assert res.has_text_layer is True
            assert f"Concurrent Doc Text {idx}" in res.full_text_by_page[1]


def test_asymmetric_cropbox_all_four_rotations_match_rendered_ink() -> None:
    with _isolated_workspace() as tmp_path:
        for rotation in (0, 90, 180, 270):
            pdf_path = tmp_path / f"rot_{rotation}.pdf"
            _make_pdf(
                pdf_path,
                [
                    lambda c: (
                        c.setFont("Helvetica", 12),
                        c.drawString(80, 150, "TARGET_BOX_VERIFY"),
                    )
                ],
                pagesize=(400, 300),
                cropbox=(40, 20, 280, 220),
                rotation=rotation,
            )

            parsed = pdf_parser.parse_and_render_document(
                f"rot-{rotation}", pdf_path, "application/pdf"
            )
            assert parsed.has_text_layer is True
            assert "TARGET_BOX_VERIFY" in parsed.full_text_by_page[1]

            ink = _ink_norm_bbox(parsed.page_image_paths[0])
            located = pdf_parser.locate_text_in_pdf(
                parsed, ["TARGET_BOX_VERIFY"], preferred_page=1
            )
            assert located is not None, f"rotation={rotation}"
            pno, bbox = located
            assert pno == 1
            for edge_idx, (got, expected) in enumerate(zip(bbox, ink)):
                assert abs(got - expected) <= 8.0, (
                    f"rotation={rotation}, edge={edge_idx}: got={bbox}, ink={ink}"
                )


def test_nonzero_mediabox_origin_all_rotations_match_rendered_ink() -> None:
    with _isolated_workspace() as tmp_path:
        for rotation in (0, 90, 180, 270):
            pdf_path = tmp_path / f"nonzero_mb_{rotation}.pdf"
            _make_pdf(
                pdf_path,
                [
                    lambda c: (
                        c.setFont("Helvetica", 12),
                        c.drawString(140, 220, "NONZERO_ORIGIN_TEXT"),
                    )
                ],
                pagesize=(450, 440),
                cropbox=(100, 120, 320, 300),
                rotation=rotation,
                mediabox_origin=(50, 40),
            )

            parsed = pdf_parser.parse_and_render_document(
                f"nz-{rotation}", pdf_path, "application/pdf"
            )
            ink = _ink_norm_bbox(parsed.page_image_paths[0])
            located = pdf_parser.locate_text_in_pdf(
                parsed, ["NONZERO_ORIGIN_TEXT"], preferred_page=1
            )
            assert located is not None, f"nonzero_mb rotation={rotation}"
            _, bbox = located
            for edge_idx, (got, expected) in enumerate(zip(bbox, ink)):
                assert abs(got - expected) <= 8.0, (
                    f"nonzero_mb rotation={rotation}, edge={edge_idx}: got={bbox}, ink={ink}"
                )


def test_outside_cropbox_text_is_rejected_and_visible_duplicate_is_selected() -> None:
    with _isolated_workspace() as tmp_path:
        pdf_path = tmp_path / "outside_crop.pdf"

        def _draw(c: canvas.Canvas) -> None:
            c.setFont("Helvetica", 12)
            # 完全位于 CropBox (100, 100, 300, 300) 上方（y=350 > 300），渲染图中不可见
            c.drawString(120, 350, "INVISIBLE_HEADER_ONLY")
            c.drawString(120, 330, "DUPLICATE_MARKER")
            # 位于可见 CropBox 内部
            c.drawString(120, 180, "DUPLICATE_MARKER")

        _make_pdf(pdf_path, [_draw], pagesize=(400, 400), cropbox=(100, 100, 300, 300))
        parsed = pdf_parser.parse_and_render_document(
            "outside-crop", pdf_path, "application/pdf"
        )

        assert parsed.has_text_layer is True
        assert (
            pdf_parser.locate_text_in_pdf(parsed, ["INVISIBLE_HEADER_ONLY"], preferred_page=1)
            is None
        )
        assert all("INVISIBLE_HEADER_ONLY" not in ln.text for ln in parsed.lines)

        ink = _ink_norm_bbox(parsed.page_image_paths[0])
        located = pdf_parser.locate_text_in_pdf(parsed, ["DUPLICATE_MARKER"], preferred_page=1)
        assert located is not None
        _, bbox = located
        for got, expected in zip(bbox, ink):
            assert abs(got - expected) <= 8.0, f"got={bbox}, ink={ink}"


def test_partially_cropped_line_excludes_hidden_prefix() -> None:
    with _isolated_workspace() as tmp_path:
        pdf_path = tmp_path / "partial_crop_line.pdf"

        def _draw(c: canvas.Canvas) -> None:
            c.setFont("Helvetica", 12)
            # "HIDDEN PREFIX" 从 x=20 延伸至 x≈112.7（落在 CropBox x=118 左侧外）；
            # "visible target clause" 从 x≈122.7 开始，完全落在 CropBox 可见区内
            c.drawString(20, 200, "HIDDEN PREFIX   visible target clause")

        _make_pdf(pdf_path, [_draw], pagesize=(600, 400), cropbox=(118, 100, 580, 300))
        parsed = pdf_parser.parse_and_render_document(
            "partial-crop", pdf_path, "application/pdf"
        )

        assert parsed.has_text_layer is True
        page_text = parsed.full_text_by_page[1]
        assert "HIDDEN" not in page_text
        assert "PREFIX" not in page_text
        assert "visible target clause" in page_text
        assert all("HIDDEN" not in ln.text and "PREFIX" not in ln.text for ln in parsed.lines)

        # 搜索被裁掉的隐藏前缀、无标点/带标点包含隐藏前缀的完整短语均不得命中
        assert pdf_parser.locate_text_in_pdf(parsed, ["HIDDEN PREFIX"], preferred_page=1) is None
        assert (
            pdf_parser.locate_text_in_pdf(
                parsed, ["HIDDEN PREFIX visible target clause"], preferred_page=1
            )
            is None
        )
        assert (
            pdf_parser.locate_text_in_pdf(
                parsed, ["HIDDEN PREFIX, visible target clause"], preferred_page=1
            )
            is None
        )

        # 搜索可见后半段应精确命中且与渲染墨迹一致
        ink = _ink_norm_bbox(parsed.page_image_paths[0])
        located = pdf_parser.locate_text_in_pdf(
            parsed, ["visible target clause"], preferred_page=1
        )
        assert located is not None
        _, bbox = located
        for got, expected in zip(bbox, ink):
            assert abs(got - expected) <= 8.0, f"got={bbox}, ink={ink}"


def test_cross_column_unrelated_anchors_are_not_merged() -> None:
    with _isolated_workspace() as tmp_path:
        # 场景 1：同一高度的左右两栏（防止布局模型以空格拼接导致字面搜索跨栏合框）
        same_y_pdf = tmp_path / "cross_column_same_y.pdf"

        def _draw_same_y(c: canvas.Canvas) -> None:
            c.setFont("Helvetica", 11)
            c.drawString(40, 300, "PAYMENT TERMS")
            c.drawString(260, 300, "DELIVERY SCHEDULE")

        _make_pdf(same_y_pdf, [_draw_same_y], pagesize=(400, 400))
        parsed_same = pdf_parser.parse_and_render_document(
            "cross-col-same-y", same_y_pdf, "application/pdf"
        )
        assert (
            pdf_parser.locate_text_in_pdf(
                parsed_same, ["PAYMENT TERMS DELIVERY SCHEDULE"], preferred_page=1
            )
            is None
        )
        assert (
            pdf_parser.locate_text_in_pdf(
                parsed_same, ["PAYMENT TERMS, DELIVERY SCHEDULE"], preferred_page=1
            )
            is None
        )
        # 单栏内自身文本仍可精准定位且不越界到右栏
        left_hit = pdf_parser.locate_text_in_pdf(parsed_same, ["PAYMENT TERMS"], preferred_page=1)
        assert left_hit is not None
        assert left_hit[1][3] < 450.0

        # 场景 2：错开高度的左右两栏（带标点查询不得跨栏合框，也不得冒充整句命中）
        staggered_pdf = tmp_path / "cross_column_staggered.pdf"

        def _draw_staggered(c: canvas.Canvas) -> None:
            c.setFont("Helvetica", 11)
            c.drawString(40, 300, "PAYMENT TERMS")
            c.drawString(260, 288, "DELIVERY SCHEDULE")

        _make_pdf(staggered_pdf, [_draw_staggered], pagesize=(400, 400))
        parsed_stag = pdf_parser.parse_and_render_document(
            "cross-col-stag", staggered_pdf, "application/pdf"
        )
        assert (
            pdf_parser.locate_text_in_pdf(
                parsed_stag, ["PAYMENT TERMS, DELIVERY SCHEDULE"], preferred_page=1
            )
            is None
        )


def test_repeated_narrow_gutters_prevent_cross_column_matches() -> None:
    with _isolated_workspace() as tmp_path:
        left = "PAYMENT TERMS"
        right = "DELIVERY SCHEDULE"
        for gap in (24, 40):
            pdf_path = tmp_path / f"narrow-gutter-{gap}.pdf"
            right_x = 40 + stringWidth(left, "Helvetica", 12) + gap

            def draw(c: canvas.Canvas) -> None:
                c.setFont("Helvetica", 12)
                c.drawString(40, 260, left)
                c.drawString(right_x, 260, right)
                for y in (240, 220):
                    c.drawString(40, y, "Left column details")
                    c.drawString(right_x, y, "Right column details")

            _make_pdf(pdf_path, [draw])
            parsed = pdf_parser.parse_and_render_document(
                f"gutter-{gap}", pdf_path, "application/pdf"
            )
            assert len(parsed.page_layouts[1].segments) == 2
            assert pdf_parser.locate_text_in_pdf(parsed, [f"{left} {right}"]) is None
            assert pdf_parser.locate_text_in_pdf(parsed, [f"{left}, {right}"]) is None
            for title in (left, right):
                assert pdf_parser.locate_text_in_pdf(parsed, [title]) is not None


def test_all_short_and_repeated_clauses_are_required() -> None:
    with _isolated_workspace() as tmp_path:
        pdf_path = tmp_path / "required-clauses.pdf"

        def draw(c: canvas.Canvas) -> None:
            c.drawString(60, 200, "NO,")
            c.drawString(120, 200, "payment due, delivery scheduled")

        _make_pdf(pdf_path, [draw], cropbox=(100, 100, 400, 300))
        parsed = pdf_parser.parse_and_render_document("clauses", pdf_path, "application/pdf")
        assert parsed.full_text_by_page[1] == "payment due, delivery scheduled"
        for quote in (
            "NO, payment due, delivery scheduled",
            "payment due, payment due, delivery scheduled",
        ):
            assert pdf_parser.locate_text_in_pdf(parsed, [quote]) is None
        assert pdf_parser.locate_text_in_pdf(
            parsed, ["payment due, delivery scheduled"]
        ) is not None


def test_rotated_two_line_reading_order_and_full_quote_bbox() -> None:
    with _isolated_workspace() as tmp_path:
        for rotation in (0, 90, 180, 270):
            pdf_path = tmp_path / f"rot_two_lines_{rotation}.pdf"

            def _draw(c: canvas.Canvas) -> None:
                c.setFont("Helvetica", 11)
                c.drawString(60, 190, "First sentence on top line")
                c.drawString(60, 172, "second sentence below it")

            _make_pdf(
                pdf_path,
                [_draw],
                pagesize=(400, 300),
                cropbox=(40, 40, 320, 240),
                rotation=rotation,
            )
            parsed = pdf_parser.parse_and_render_document(
                f"rot-2l-{rotation}", pdf_path, "application/pdf"
            )
            page_text = parsed.full_text_by_page[1]
            assert page_text.index("First sentence on top line") < page_text.index(
                "second sentence below it"
            ), f"rotation={rotation}, page_text={page_text!r}"

            ink = _ink_norm_bbox(parsed.page_image_paths[0])
            located = pdf_parser.locate_text_in_pdf(
                parsed,
                ["First sentence on top line second sentence below it"],
                preferred_page=1,
            )
            assert located is not None, f"rotation={rotation} missed full two-line quote"
            _, bbox = located
            for edge_idx, (got, expected) in enumerate(zip(bbox, ink)):
                assert abs(got - expected) <= 8.0, (
                    f"rotation={rotation}, edge={edge_idx}: got={bbox}, ink={ink}"
                )


def test_reverse_content_stream_reconstructs_visual_reading_order() -> None:
    with _isolated_workspace() as tmp_path:
        pdf_path = tmp_path / "reverse_stream.pdf"

        def _draw(c: canvas.Canvas) -> None:
            c.setFont("Helvetica", 11)
            # 先写入页面下方的第二行，再写入页面上方的第一行（逆序内容流）
            c.drawString(40, 280, "deliverables and source code shall become")
            c.drawString(40, 298, "Upon receipt of full payment, all custom")

        _make_pdf(pdf_path, [_draw], pagesize=(400, 400))
        parsed = pdf_parser.parse_and_render_document(
            "rev-stream", pdf_path, "application/pdf"
        )

        page_text = parsed.full_text_by_page[1]
        assert page_text.index("Upon receipt") < page_text.index("deliverables and source code")

        ink = _ink_norm_bbox(parsed.page_image_paths[0])
        located = pdf_parser.locate_text_in_pdf(
            parsed,
            ["Upon receipt of full payment, all custom deliverables and source code shall become"],
            preferred_page=1,
        )
        assert located is not None
        _, bbox = located
        # 必须覆盖全部两行（与整段两行墨迹吻合）
        for got, expected in zip(bbox, ink):
            assert abs(got - expected) <= 8.0, f"got={bbox}, ink={ink}"


def test_candidate_priority_preserves_crossline_quote_and_avoids_cross_column_merge() -> None:
    with _isolated_workspace() as tmp_path:
        pdf_path = tmp_path / "crossline_priority.pdf"

        def _draw(c: canvas.Canvas) -> None:
            c.setFont("Helvetica", 11)
            c.drawString(40, 340, "Upon receipt of full payment, all custom")
            c.drawString(40, 324, "deliverables and source code shall become")
            # 同行两处重复词（左右分栏）
            c.drawString(40, 200, "REPEAT_TOKEN")
            c.drawString(260, 200, "REPEAT_TOKEN")

        _make_pdf(pdf_path, [_draw], pagesize=(400, 400))
        parsed = pdf_parser.parse_and_render_document(
            "cross-prio", pdf_path, "application/pdf"
        )

        # 高优先级为折行完整引用，次要候选为其中的短关键词；不能被短关键词抢占
        cross = pdf_parser.locate_text_in_pdf(
            parsed,
            ["all custom deliverables and source code", "deliverables"],
            preferred_page=1,
        )
        assert cross is not None
        _, cross_bbox = cross
        assert (cross_bbox[2] - cross_bbox[0]) >= 45.0

        # 同行重复命中仅返回左栏首个完整命中，不横跨中间空白合框
        dup = pdf_parser.locate_text_in_pdf(parsed, ["REPEAT_TOKEN"], preferred_page=1)
        assert dup is not None
        _, dup_bbox = dup
        assert dup_bbox[3] < 450.0


def test_second_page_failure_clears_partial_text_in_upload_and_qa() -> None:
    with _isolated_workspace() as tmp_path:
        two_page_pdf = tmp_path / "two_pages.pdf"
        _make_pdf(
            two_page_pdf,
            [
                lambda c: c.drawString(40, 320, "Page One Accumulated Valid Text Content"),
                lambda c: c.drawString(40, 320, "Page Two Second Page Text Content"),
            ],
        )

        real_extract = pdf_parser._extract_single_page_layout_from_doc

        def _fail_on_page_2(pdf_doc, page_idx: int):
            if page_idx == 1:
                raise RuntimeError("simulated failure on page 2")
            return real_extract(pdf_doc, page_idx)

        handler = _MemoryLogHandler()
        pdf_parser.logger.addHandler(handler)
        try:
            with patch.object(
                pdf_parser, "_extract_single_page_layout_from_doc", side_effect=_fail_on_page_2
            ):
                # 1. 上传路径：第 1 页成功累积文本后第 2 页失败 -> 清空半成品并记录 page=2
                degraded_upload = pdf_parser.parse_and_render_document(
                    "fail-p2-upload", two_page_pdf, "application/pdf"
                )
                assert degraded_upload.page_count == 2
                assert len(degraded_upload.page_image_paths) == 2
                assert degraded_upload.has_text_layer is False
                assert degraded_upload.full_text_by_page == {}
                assert degraded_upload.lines == []
                assert degraded_upload.page_layouts == {}
                assert any("stage=upload" in m and "page=2" in m for m in handler.messages)

                # 2. QA 路径：第 2 页失败 -> 清空第 1 页已累积文本并记录 stage=qa, page=2
                handler.messages.clear()
                degraded_qa = pdf_parser.load_parsed_document_for_qa(
                    "fail-p2-upload",
                    two_page_pdf,
                    "application/pdf",
                    degraded_upload.pages_meta,
                )
                assert degraded_qa.has_text_layer is False
                assert degraded_qa.full_text_by_page == {}
                assert degraded_qa.lines == []
                assert degraded_qa.page_layouts == {}
                assert any("stage=qa" in m and "page=2" in m for m in handler.messages)
        finally:
            pdf_parser.logger.removeHandler(handler)


def test_blank_pdf_renders_cleanly_without_text_layer() -> None:
    with _isolated_workspace() as tmp_path:
        blank_path = tmp_path / "blank.pdf"
        _make_pdf(blank_path, [lambda c: None])
        blank_parsed = pdf_parser.parse_and_render_document(
            "blank-1", blank_path, "application/pdf"
        )
        assert blank_parsed.page_count == 1
        assert blank_parsed.has_text_layer is False
        assert pdf_parser.locate_text_in_pdf(blank_parsed, ["anything"]) is None
