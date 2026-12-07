"""商业演示样本生成器：支持中英双语（zh/en），使用 ReportLab 生成高仿真发票、双页合同与简历 PDF。"""

from __future__ import annotations

import logging
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Any

from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.cidfonts import UnicodeCIDFont
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas

from app.config import STORAGE_DIR
from app.services.pdf_parser import read_pdf_creator_and_first_page_text

logger = logging.getLogger(__name__)
SAMPLE_GENERATOR_CREATOR = "DocPulse-AI-ReportLab-v3"


SAMPLES_DIR = STORAGE_DIR / "samples"
SAMPLES_DIR.mkdir(parents=True, exist_ok=True)


DEMO_CATALOG_BY_LANG: dict[str, dict[str, dict[str, Any]]] = {
    "zh": {
        "invoice": {
            "key": "invoice",
            "title": "增值税电子普通发票（财务报销）",
            "subtitle": "含 1 处低置信度税额识别误差，体验人工 Diff 纠错与高亮联动",
            "template_id": "tpl_invoice_cn",
            "filename": "增值税电子普通发票_星辰云帆.pdf",
            "badge": "财务场景 · 1页",
        },
        "contract": {
            "key": "contract",
            "title": "AI 系统定制开发协议（商业合同）",
            "subtitle": "2 页正式商务合同，体验跨页自动跳转定位与违约条款复核",
            "template_id": "tpl_contract_cn",
            "filename": "企业AI系统定制开发协议_HT2026.pdf",
            "badge": "法务场景 · 2页",
        },
        "resume": {
            "key": "resume",
            "title": "资深 AI 全栈工程师简历（HR 招聘）",
            "subtitle": "非标排版技术简历，快速提取结构化人才档案并核对工作年限",
            "template_id": "tpl_resume_cn",
            "filename": "候选人简历_林知远_AI全栈.pdf",
            "badge": "HR场景 · 1页",
        },
    },
    "en": {
        "invoice": {
            "key": "invoice",
            "title": "Commercial SaaS Invoice (Finance AP)",
            "subtitle": "Includes a flagged low-confidence tax field to test visual grounding & human Diff review",
            "template_id": "tpl_invoice_cn",
            "filename": "Invoice_INV-2026-88412_Northstar.pdf",
            "badge": "Finance · 1 Page",
        },
        "contract": {
            "key": "contract",
            "title": "Master AI Development Agreement (Legal)",
            "subtitle": "2-page commercial MSA showcasing cross-page jump highlighting & liability clause review",
            "template_id": "tpl_contract_cn",
            "filename": "MSA_Agreement_PacificLogistics_2026.pdf",
            "badge": "Legal · 2 Pages",
        },
        "resume": {
            "key": "resume",
            "title": "Senior AI Full-Stack Resume (Recruiting)",
            "subtitle": "Unstructured candidate resume parsed into normalized ATS fields with source highlights",
            "template_id": "tpl_resume_cn",
            "filename": "Resume_Alex_Mercer_AI_Engineer.pdf",
            "badge": "HR · 1 Page",
        },
    },
}

# 兼容旧引用
DEMO_CATALOG = DEMO_CATALOG_BY_LANG["zh"]


def get_demo_catalog(lang: str = "zh") -> dict[str, dict[str, Any]]:
    """按语言返回商业样本目录。"""
    return DEMO_CATALOG_BY_LANG["en" if lang == "en" else "zh"]


def _find_chinese_font_paths() -> list[str]:
    """按优先级返回系统存在的候选中文字体路径（兼容 Windows 与常见 Linux 发行版）。"""
    candidates = [
        Path("C:/Windows/Fonts/msyh.ttc"),
        Path("C:/Windows/Fonts/simhei.ttf"),
        Path("C:/Windows/Fonts/Deng.ttf"),
        Path("C:/Windows/Fonts/simsun.ttc"),
        Path("/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"),
        Path("/usr/share/fonts/truetype/wqy/wqy-microhei.ttc"),
    ]
    return [str(path) for path in candidates if path.exists()]


@dataclass(frozen=True)
class _Rect:
    """左上角原点矩形框（兼容原坐标体系）。"""

    x0: float
    y0: float
    x1: float
    y1: float


@lru_cache(maxsize=1)
def _register_font() -> str:
    """依次尝试注册系统候选中文字体，全部失败时回退内建 CID 字体。"""
    for font_path in _find_chinese_font_paths():
        try:
            pdfmetrics.registerFont(TTFont("zh", font_path, subfontIndex=0))
            logger.info("样本生成器已注册中文字体: %s", font_path)
            return "zh"
        except Exception:
            logger.warning("中文字体注册失败，尝试下一个候选: %s", font_path, exc_info=True)
    pdfmetrics.registerFont(UnicodeCIDFont("STSong-Light"))
    logger.info("样本生成器回退使用内建 CID 字体: STSong-Light")
    return "STSong-Light"


class _PageCanvas:
    """将左上角原点的绘图指令转换为 ReportLab Canvas（左下角原点）。"""

    def __init__(self, c: canvas.Canvas, width: float, height: float) -> None:
        self._c = c
        self.width = width
        self.height = height

    def _y(self, y: float) -> float:
        return self.height - y

    def draw_rect(
        self,
        rect: _Rect,
        color: tuple[float, float, float] | None = None,
        fill: tuple[float, float, float] | None = None,
        width: float = 1.0,
    ) -> None:
        has_stroke = 1 if color is not None else 0
        has_fill = 1 if fill is not None else 0
        if color is not None:
            self._c.setStrokeColorRGB(*color)
            self._c.setLineWidth(width)
        if fill is not None:
            self._c.setFillColorRGB(*fill)
        self._c.rect(
            rect.x0,
            self._y(rect.y1),
            rect.x1 - rect.x0,
            rect.y1 - rect.y0,
            stroke=has_stroke,
            fill=has_fill,
        )

    def draw_line(
        self,
        p1: tuple[float, float],
        p2: tuple[float, float],
        color: tuple[float, float, float] = (0.0, 0.0, 0.0),
        width: float = 1.0,
    ) -> None:
        self._c.setStrokeColorRGB(*color)
        self._c.setLineWidth(width)
        self._c.line(p1[0], self._y(p1[1]), p2[0], self._y(p2[1]))

    def draw_oval(
        self,
        rect: _Rect,
        color: tuple[float, float, float] | None = None,
        fill: tuple[float, float, float] | None = None,
        width: float = 1.0,
    ) -> None:
        has_stroke = 1 if color is not None else 0
        has_fill = 1 if fill is not None else 0
        if color is not None:
            self._c.setStrokeColorRGB(*color)
            self._c.setLineWidth(width)
        if fill is not None:
            self._c.setFillColorRGB(*fill)
        self._c.ellipse(
            rect.x0,
            self._y(rect.y1),
            rect.x1,
            self._y(rect.y0),
            stroke=has_stroke,
            fill=has_fill,
        )

    def insert_text(
        self,
        pos: tuple[float, float],
        text: str,
        fontname: str = "Helvetica",
        fontsize: float = 10.0,
        color: tuple[float, float, float] = (0.0, 0.0, 0.0),
    ) -> None:
        self._c.setFont(fontname, fontsize)
        self._c.setFillColorRGB(*color)
        self._c.drawString(pos[0], self._y(pos[1]), text)

    def insert_textbox(
        self,
        rect: _Rect,
        text: str,
        fontname: str = "Helvetica",
        fontsize: float = 10.0,
        color: tuple[float, float, float] = (0.0, 0.0, 0.0),
        lineheight: float = 1.5,
    ) -> None:
        max_width = max(10.0, rect.x1 - rect.x0)
        wrapped_lines: list[str] = []
        for paragraph in text.split("\n"):
            if not paragraph:
                wrapped_lines.append("")
                continue
            current = ""
            # 英文/数字串保持整词不拆断，中文及标点逐字断行，适配中英混排
            tokens = re.findall(r"[A-Za-z0-9_.\-+/$%,:;]+|\s+|.", paragraph)
            for token in tokens:
                if not current and token.isspace():
                    continue
                candidate = current + token
                if pdfmetrics.stringWidth(candidate, fontname, fontsize) <= max_width:
                    current = candidate
                else:
                    if current.rstrip():
                        wrapped_lines.append(current.rstrip())
                    if token.isspace():
                        current = ""
                    elif pdfmetrics.stringWidth(token, fontname, fontsize) > max_width:
                        chunk = ""
                        for ch in token:
                            if pdfmetrics.stringWidth(chunk + ch, fontname, fontsize) <= max_width:
                                chunk += ch
                            else:
                                if chunk:
                                    wrapped_lines.append(chunk)
                                chunk = ch
                        current = chunk
                    else:
                        current = token
            if current.rstrip():
                wrapped_lines.append(current.rstrip())

        try:
            raw_descent = pdfmetrics.getDescent(fontname, fontsize)
            descent = abs(float(raw_descent)) if raw_descent is not None else fontsize * 0.2
        except Exception:
            descent = fontsize * 0.2

        step = fontsize * lineheight
        y = rect.y0 + fontsize
        self._c.setFont(fontname, fontsize)
        self._c.setFillColorRGB(*color)
        for idx, line in enumerate(wrapped_lines):
            if y + descent > rect.y1:
                logger.warning(
                    "演示样本文本框高度溢出，截断剩余 %d 行: rect=%s, preview=%r",
                    len(wrapped_lines) - idx,
                    rect,
                    line[:30],
                )
                break
            self._c.drawString(rect.x0, self._y(y), line)
            y += step


class _PdfDoc:
    """轻量多页 ReportLab 文档封装。"""

    def __init__(self, out_path: Path) -> None:
        self._out_path = out_path
        self._c = canvas.Canvas(str(out_path))
        self._c.setCreator(SAMPLE_GENERATOR_CREATOR)
        self._page_count = 0

    def new_page(self, width: float = 595.0, height: float = 842.0) -> _PageCanvas:
        if self._page_count > 0:
            self._c.showPage()
        self._c.setPageSize((width, height))
        self._page_count += 1
        return _PageCanvas(self._c, width, height)

    def save(self, _out_path: Path | None = None) -> None:
        self._c.save()

    def close(self) -> None:
        pass


def ensure_demo_sample_pdf(sample_key: str, lang: str = "zh") -> Path:
    """确保指定语言的商业样本 PDF 存在（不存在时自动生成）。"""
    norm_lang = "en" if lang == "en" else "zh"
    catalog = get_demo_catalog(norm_lang)
    if sample_key not in catalog:
        raise ValueError(f"Unsupported sample key: {sample_key}")

    info = catalog[sample_key]
    out_path = SAMPLES_DIR / info["filename"]
    # 检查版本标记与发票明细完整性，避免旧版缓存遮蔽样本生成器改动
    needs_regen = not (out_path.exists() and out_path.stat().st_size > 1000)
    if not needs_regen:
        try:
            creator, p1_text = read_pdf_creator_and_first_page_text(out_path)
            if creator != SAMPLE_GENERATOR_CREATOR:
                needs_regen = True
            elif sample_key == "invoice":
                marker = "High-Speed Object Storage" if norm_lang == "en" else "高速对象存储服务"
                if marker not in p1_text:
                    needs_regen = True
        except Exception:
            needs_regen = True
    if not needs_regen:
        return out_path

    if norm_lang == "en":
        if sample_key == "invoice":
            _generate_invoice_pdf_en(out_path)
        elif sample_key == "contract":
            _generate_contract_pdf_en(out_path)
        elif sample_key == "resume":
            _generate_resume_pdf_en(out_path)
    else:
        if sample_key == "invoice":
            _generate_invoice_pdf_zh(out_path)
        elif sample_key == "contract":
            _generate_contract_pdf_zh(out_path)
        elif sample_key == "resume":
            _generate_resume_pdf_zh(out_path)

    return out_path


# =====================================================================
# 中文商业样本生成器
# =====================================================================

def _generate_invoice_pdf_zh(out_path: Path) -> None:
    """生成高仿真中文增值税电子普通发票 PDF（横向票面）。"""
    doc = _PdfDoc(out_path)
    page = doc.new_page(width=842, height=520)
    font = _register_font()

    page.draw_rect(_Rect(0, 0, 842, 520), color=None, fill=(0.996, 0.992, 0.984))
    red = (0.76, 0.22, 0.18)
    ink = (0.12, 0.14, 0.18)
    muted = (0.42, 0.45, 0.50)

    page.insert_text((260, 56), "电子发票（普通发票）", fontname=font, fontsize=22, color=red)
    page.draw_line((255, 65), (505, 65), color=red, width=1.4)
    page.draw_line((255, 69), (505, 69), color=red, width=0.8)
    page.draw_oval(_Rect(348, 22, 418, 52), color=red, width=1.1)
    page.insert_text((360, 41), "全国统一", fontname=font, fontsize=8, color=red)

    page.insert_text((575, 42), "发票号码：", fontname=font, fontsize=10.5, color=red)
    page.insert_text((635, 42), "25442000000189324102", fontname=font, fontsize=10.5, color=ink)
    page.insert_text((575, 64), "开票日期：", fontname=font, fontsize=10.5, color=red)
    page.insert_text((635, 64), "2026-10-18", fontname=font, fontsize=10.5, color=ink)

    page.draw_rect(_Rect(38, 86, 804, 452), color=red, width=1.3)
    page.draw_line((38, 174), (804, 174), color=red, width=1.0)
    page.draw_line((421, 86), (421, 174), color=red, width=1.0)
    page.draw_line((70, 86), (70, 174), color=red, width=0.8)
    page.draw_line((453, 86), (453, 174), color=red, width=0.8)

    page.insert_text((48, 118), "购", fontname=font, fontsize=11, color=red)
    page.insert_text((48, 138), "买", fontname=font, fontsize=11, color=red)
    page.insert_text((48, 158), "方", fontname=font, fontsize=11, color=red)
    page.insert_text((82, 115), "名称：", fontname=font, fontsize=10.5, color=red)
    page.insert_text((120, 115), "星辰云帆科技有限公司", fontname=font, fontsize=11, color=ink)
    page.insert_text((82, 145), "统一社会信用代码/纳税人识别号：", fontname=font, fontsize=9.5, color=red)
    page.insert_text((242, 145), "91440300MA5F8K219X", fontname=font, fontsize=10.5, color=ink)

    page.insert_text((431, 118), "销", fontname=font, fontsize=11, color=red)
    page.insert_text((431, 138), "售", fontname=font, fontsize=11, color=red)
    page.insert_text((431, 158), "方", fontname=font, fontsize=11, color=red)
    page.insert_text((465, 115), "名称：", fontname=font, fontsize=10.5, color=red)
    page.insert_text((503, 115), "智汇云计算服务有限公司", fontname=font, fontsize=11, color=ink)
    page.insert_text((465, 145), "统一社会信用代码/纳税人识别号：", fontname=font, fontsize=9.5, color=red)
    page.insert_text((625, 145), "91310115MA1K40882Q", fontname=font, fontsize=10.5, color=ink)

    page.draw_line((38, 202), (804, 202), color=red, width=0.8)
    for x, label in [
        (50, "项目名称"), (315, "规格型号"), (400, "单位"), (455, "数量"),
        (525, "单价"), (605, "金额"), (685, "税率"), (735, "税额"),
    ]:
        page.insert_text((x, 192), label, fontname=font, fontsize=9.8, color=red)

    # 3 行真实业务商品明细（合计 9800 + 1800 + 1200 = 12800.00，6% 税额合计 768.00）
    zh_line_items = [
        ("*信息技术服务*企业级AI算力月度订阅费", "GPU-Pro-80G", "套", "1", "9800.00", "9800.00", "6%", "588.00"),
        ("*信息技术服务*高速对象存储服务", "OSS-NVMe-2TB", "TB", "2", "900.00", "1800.00", "6%", "108.00"),
        ("*信息技术服务*7×24专属SLA技术支持", "SLA-Enterprise", "项", "1", "1200.00", "1200.00", "6%", "72.00"),
    ]
    for idx, (desc, spec, unit, qty, up, amt, rate, tax) in enumerate(zh_line_items):
        y = 228 + idx * 28
        page.insert_text((50, y), desc, fontname=font, fontsize=10.0, color=ink)
        page.insert_text((315, y), spec, fontname=font, fontsize=9.5, color=muted)
        page.insert_text((405, y), unit, fontname=font, fontsize=9.5, color=ink)
        page.insert_text((462, y), qty, fontname=font, fontsize=9.5, color=ink)
        page.insert_text((520, y), up, fontname=font, fontsize=9.5, color=ink)
        page.insert_text((600, y), amt, fontname=font, fontsize=10.0, color=ink)
        page.insert_text((688, y), rate, fontname=font, fontsize=9.5, color=ink)
        page.insert_text((735, y), tax, fontname=font, fontsize=10.0, color=ink)

    page.draw_line((38, 336), (804, 336), color=red, width=0.9)
    page.insert_text((130, 326), "合        计", fontname=font, fontsize=10.5, color=red)
    page.insert_text((588, 326), "¥ 12800.00", fontname=font, fontsize=11, color=ink)
    page.insert_text((722, 326), "¥ 768.00", fontname=font, fontsize=11, color=ink)

    page.draw_line((38, 376), (804, 376), color=red, width=1.0)
    page.draw_line((210, 336), (210, 376), color=red, width=0.8)
    page.insert_text((72, 360), "价税合计（大写）", fontname=font, fontsize=10.5, color=red)
    page.insert_text((230, 360), "壹万叁仟伍佰陆拾捌元整", fontname=font, fontsize=11.5, color=ink)
    page.insert_text((555, 360), "（小写）", fontname=font, fontsize=10.5, color=red)
    page.insert_text((612, 360), "¥ 13568.00", fontname=font, fontsize=12.5, color=ink)

    page.draw_line((70, 376), (70, 452), color=red, width=0.8)
    page.insert_text((48, 408), "备", fontname=font, fontsize=10.5, color=red)
    page.insert_text((48, 430), "注", fontname=font, fontsize=10.5, color=red)
    page.insert_text(
        (85, 405),
        "订单编号：ORD-20261018-7712  |  计费周期：2026-10-01 至 2026-10-31",
        fontname=font, fontsize=9.5, color=muted,
    )
    page.insert_text(
        (85, 428),
        "收款银行：招商银行上海浦东支行 1219 0883 2110 901",
        fontname=font, fontsize=9.5, color=muted,
    )
    page.insert_text((50, 478), "开票人：周明远", fontname=font, fontsize=10, color=ink)
    page.insert_text((590, 478), "DocPulse AI 演示商业样本", fontname=font, fontsize=9, color=muted)
    doc.save(out_path)
    doc.close()


def _generate_contract_pdf_zh(out_path: Path) -> None:
    """生成 2 页企业级中文商业定制开发合同 PDF。"""
    doc = _PdfDoc(out_path)
    ink = (0.10, 0.12, 0.16)
    accent = (0.18, 0.28, 0.56)
    muted = (0.45, 0.48, 0.54)

    p1 = doc.new_page(width=595, height=842)
    font1 = _register_font()
    p1.insert_text((405, 58), "合同编号：HT-2026-AI-0089", fontname=font1, fontsize=10, color=muted)
    p1.insert_text((88, 120), "企业级智能文档处理系统定制开发协议", fontname=font1, fontsize=20, color=accent)
    p1.draw_line((60, 138), (535, 138), color=accent, width=1.6)

    p1.draw_rect(_Rect(60, 160, 535, 290), color=(0.82, 0.85, 0.90), fill=(0.97, 0.98, 0.995), width=1.0)
    p1.insert_text((78, 190), "甲方（委托方）：华东供应链管理集团有限公司", fontname=font1, fontsize=11.5, color=ink)
    p1.insert_text((78, 214), "注册地址：上海市浦东新区世纪大道 1200 号 18 层", fontname=font1, fontsize=10, color=muted)
    p1.insert_text((78, 246), "乙方（受托方）：深瞳数科软件工作室", fontname=font1, fontsize=11.5, color=ink)
    p1.insert_text((78, 270), "联系地址：杭州市余杭区未来科技城科创园 B 座 602", fontname=font1, fontsize=10, color=muted)
    p1.insert_text((60, 326), "签署生效日期：2026-11-01", fontname=font1, fontsize=11, color=ink)

    p1.insert_text((60, 368), "一、项目背景与开发范围", fontname=font1, fontsize=13, color=accent)
    p1.insert_textbox(
        _Rect(60, 382, 535, 475),
        "甲方委托乙方开发一套支持财务发票、物流报关单及商务合同自动结构化提取与人工校对的 Web 软件系统。"
        "乙方需交付完整前后端源代码、Docker 私有化部署脚本、API 接口文档及不少于 3 套行业提取模板。",
        fontname=font1, fontsize=10.5, color=ink, lineheight=1.55,
    )

    p1.insert_text((60, 496), "二、合同总价与付款方式", fontname=font1, fontsize=13, color=accent)
    p1.insert_text((60, 526), "1. 本项目含税合同总金额为人民币 168000.00 元（大写：壹拾陆万捌仟元整）。", fontname=font1, fontsize=11, color=ink)
    p1.insert_textbox(
        _Rect(60, 542, 535, 650),
        "2. 付款方式与节点比例：签约后5个工作日内支付40%，上线验收支付40%，质保期满支付20%。\n"
        "3. 乙方应在收到甲方每笔款项前 3 个工作日内开具合法有效的增值税发票。",
        fontname=font1, fontsize=10.5, color=ink, lineheight=1.6,
    )

    p1.insert_text((60, 672), "三、知识产权与保密约定", fontname=font1, fontsize=13, color=accent)
    p1.insert_textbox(
        _Rect(60, 686, 535, 770),
        "甲方付清全部合同款项后，本项目定制开发的全部软件著作权及业务数据归甲方所有。"
        "双方对合作期间获知的商业机密、单据样本与 API 凭证负有严格保密义务，保密期限为协议终止后 3 年。",
        fontname=font1, fontsize=10.5, color=ink, lineheight=1.55,
    )
    p1.insert_text((270, 810), "第 1 页 / 共 2 页", fontname=font1, fontsize=9.5, color=muted)

    p2 = doc.new_page(width=595, height=842)
    font2 = _register_font()
    p2.insert_text((405, 52), "合同编号：HT-2026-AI-0089", fontname=font2, fontsize=9.5, color=muted)
    p2.draw_line((60, 66), (535, 66), color=(0.85, 0.87, 0.90), width=0.8)

    p2.insert_text((60, 110), "四、交付周期与验收标准", fontname=font2, fontsize=13, color=accent)
    p2.insert_text((60, 140), "1. 最终交付截止日期：2027-01-15（含生产环境私有化部署与操作培训）。", fontname=font2, fontsize=11, color=ink)
    p2.insert_textbox(
        _Rect(60, 158, 535, 260),
        "2. 验收指标：标准发票与合同核心字段 AI 首次提取准确率不低于 92%，单页平均提取耗时不超过 5 秒，"
        "人工 Diff 校对及 Excel/Webhook 导出流程完整闭环无阻塞性缺陷。\n"
        "3. 免费质保期：自甲方签署《终验确认单》之日起 6 个月。",
        fontname=font2, fontsize=10.5, color=ink, lineheight=1.6,
    )

    p2.insert_text((60, 290), "五、违约责任与争议解决", fontname=font2, fontsize=13, color=accent)
    p2.insert_textbox(
        _Rect(60, 306, 535, 478),
        "1. 除不可抗力或甲方需求变更外，乙方未能按期交付的，每逾期一日按合同总额0.1%支付违约金，累计不超过合同总额的 10%。\n"
        "2. 甲方无正当理由逾期付款的，每逾期一日按应付款项的 0.1% 支付滞纳金。\n"
        "3. 凡因本协议引起的任何争议，双方应友好协商解决；协商不成的，争议提交甲方所在地人民法院诉讼解决。",
        fontname=font2, fontsize=10.5, color=ink, lineheight=1.55,
    )

    p2.draw_rect(_Rect(60, 495, 535, 670), color=(0.82, 0.85, 0.90), width=0.9)
    p2.draw_line((297, 495), (297, 670), color=(0.82, 0.85, 0.90), width=0.9)
    p2.insert_text((80, 528), "甲方（盖章）：华东供应链管理集团有限公司", fontname=font2, fontsize=10.5, color=ink)
    p2.insert_text((80, 575), "授权代表签字：陈志华", fontname=font2, fontsize=10.5, color=ink)
    p2.insert_text((80, 622), "签署日期：2026-11-01", fontname=font2, fontsize=10, color=muted)
    p2.insert_text((316, 528), "乙方（盖章）：深瞳数科软件工作室", fontname=font2, fontsize=10.5, color=ink)
    p2.insert_text((316, 575), "授权代表签字：赵启明", fontname=font2, fontsize=10.5, color=ink)
    p2.insert_text((316, 622), "签署日期：2026-11-01", fontname=font2, fontsize=10, color=muted)
    p2.insert_text((270, 810), "第 2 页 / 共 2 页", fontname=font2, fontsize=9.5, color=muted)
    doc.save(out_path)
    doc.close()


def _generate_resume_pdf_zh(out_path: Path) -> None:
    """生成高颜值现代风格中文技术简历 PDF。"""
    doc = _PdfDoc(out_path)
    page = doc.new_page(width=595, height=842)
    font = _register_font()
    navy = (0.11, 0.19, 0.36)
    slate = (0.16, 0.20, 0.26)
    muted = (0.42, 0.46, 0.52)

    page.draw_rect(_Rect(0, 0, 595, 138), color=None, fill=navy)
    page.insert_text((48, 56), "林知远", fontname=font, fontsize=26, color=(1, 1, 1))
    page.insert_text((146, 54), "求职意向：高级 AI 全栈开发工程师", fontname=font, fontsize=13, color=(0.82, 0.90, 1.0))
    page.insert_text((48, 92), "电话：138-0013-8826      邮箱：linzhiyuan.dev@example.com", fontname=font, fontsize=10.5, color=(0.92, 0.95, 1.0))
    page.insert_text((48, 114), "期望薪资：35K-42K · 15薪      所在城市：杭州 / 支持远程", fontname=font, fontsize=10.5, color=(0.82, 0.88, 0.98))

    page.insert_text((48, 178), "个人简介", fontname=font, fontsize=13.5, color=navy)
    page.draw_line((48, 186), (547, 186), color=(0.82, 0.86, 0.92), width=1.0)
    page.insert_textbox(
        _Rect(48, 196, 547, 265),
        "拥有 6年全栈与AI应用研发经验，专注于大语言模型工程化落地、多模态文档理解（IDP）、企业级 RAG 检索增强与 B 端 SaaS 产品交付。"
        "具备从 0 到 1 主导架构设计、前后端开发及私有化部署交付的完整实战经历。",
        fontname=font, fontsize=10.5, color=slate, lineheight=1.55,
    )

    page.insert_text((48, 286), "教育背景", fontname=font, fontsize=13.5, color=navy)
    page.draw_line((48, 294), (547, 294), color=(0.82, 0.86, 0.92), width=1.0)
    page.insert_text((48, 320), "浙江大学 · 计算机科学与技术 · 硕士", fontname=font, fontsize=11.5, color=slate)
    page.insert_text((438, 320), "2017.09 - 2020.06", fontname=font, fontsize=10, color=muted)
    page.insert_text((48, 342), "研究方向：自然语言处理与文档信息抽取，发表 CCF-B 类会议论文 2 篇。", fontname=font, fontsize=10, color=muted)

    page.insert_text((48, 386), "核心技术栈", fontname=font, fontsize=13.5, color=navy)
    page.draw_line((48, 394), (547, 394), color=(0.82, 0.86, 0.92), width=1.0)
    page.draw_rect(_Rect(48, 406, 547, 452), color=(0.86, 0.89, 0.95), fill=(0.96, 0.975, 1.0), width=0.8)
    page.insert_text((60, 434), "Python, FastAPI, TypeScript, React, LLM Agent, RAG, PostgreSQL", fontname=font, fontsize=11, color=navy)

    page.insert_text((48, 492), "工作经历", fontname=font, fontsize=13.5, color=navy)
    page.draw_line((48, 500), (547, 500), color=(0.82, 0.86, 0.92), width=1.0)
    page.insert_text((48, 526), "极光智能科技有限公司 · 资深后端研发", fontname=font, fontsize=11.5, color=slate)
    page.insert_text((438, 526), "2023.03 - 至今", fontname=font, fontsize=10, color=muted)
    page.insert_textbox(
        _Rect(48, 538, 547, 645),
        "• 主导企业财税单据智能识别平台建设，结合多模态大模型与人工复核工作台，将财务审单效率提升 4.5 倍。\n"
        "• 设计统一模型路由层，动态调度 Gemini 视觉模型与 DeepSeek 文本推理，综合 API 成本降低 58%。\n"
        "• 落地自动化评估与人工 Diff 回流体系，关键字段提取准确率从 84% 提升至 96.5%。",
        fontname=font, fontsize=10.2, color=slate, lineheight=1.55,
    )

    page.insert_text((48, 658), "云桥数据科技股份有限公司 · 全栈开发工程师", fontname=font, fontsize=11.5, color=slate)
    page.insert_text((438, 658), "2020.07 - 2023.02", fontname=font, fontsize=10, color=muted)
    page.insert_textbox(
        _Rect(48, 670, 547, 775),
        "• 负责政企合同管理系统前后端核心模块开发，基于 React + TypeScript 实现复杂表单联动与 PDF 批注功能。\n"
        "• 优化后台批量任务队列与 Excel 导出服务，支持万级单据秒级异步导出与 ERP Webhook 推送。",
        fontname=font, fontsize=10.2, color=slate, lineheight=1.55,
    )
    page.insert_text((48, 808), "DocPulse AI 演示商业样本 · 候选人简历", fontname=font, fontsize=9, color=muted)
    doc.save(out_path)
    doc.close()


# =====================================================================
# 英文商业样本生成器（面向海外客户展示）
# =====================================================================

def _generate_invoice_pdf_en(out_path: Path) -> None:
    """生成现代欧美 SaaS 风格商业发票 PDF（1 页 A4）。"""
    doc = _PdfDoc(out_path)
    page = doc.new_page(width=595, height=842)
    font = "Helvetica"
    font_b = "Helvetica-Bold"

    navy = (0.09, 0.14, 0.27)
    accent = (0.24, 0.34, 0.85)
    ink = (0.12, 0.15, 0.20)
    muted = (0.45, 0.50, 0.57)

    # 顶部品牌栏
    page.draw_rect(_Rect(0, 0, 595, 118), color=None, fill=navy)
    page.insert_text((48, 52), "ACME CLOUD SOLUTIONS INC.", fontname=font_b, fontsize=18, color=(1, 1, 1))
    page.insert_text((48, 74), "548 Market Street, Suite 41200, San Francisco, CA 94104, USA", fontname=font, fontsize=9.5, color=(0.80, 0.85, 0.95))
    page.insert_text((48, 92), "billing@acmecloud.io  |  Tax ID: US-94-3819204", fontname=font, fontsize=9.5, color=(0.75, 0.82, 0.94))
    page.insert_text((435, 62), "INVOICE", fontname=font_b, fontsize=24, color=(0.68, 0.78, 1.0))

    # 发票元信息 + 客户信息
    page.insert_text((48, 154), "BILL TO", fontname=font_b, fontsize=9.5, color=accent)
    page.insert_text((48, 174), "Northstar Retail Group LLC", fontname=font_b, fontsize=13, color=ink)
    page.insert_text((48, 194), "Tax ID / EIN: US-82-4791035", fontname=font, fontsize=10, color=muted)
    page.insert_text((48, 212), "1200 Avenue of the Americas, New York, NY 10036", fontname=font, fontsize=9.5, color=muted)

    page.draw_rect(_Rect(350, 140, 547, 224), color=(0.86, 0.89, 0.94), fill=(0.97, 0.98, 1.0), width=0.9)
    page.insert_text((364, 162), "Invoice Number:", fontname=font, fontsize=9.5, color=muted)
    page.insert_text((448, 162), "INV-2026-88412", fontname=font_b, fontsize=10.5, color=ink)
    page.insert_text((364, 184), "Issue Date:", fontname=font, fontsize=9.5, color=muted)
    page.insert_text((448, 184), "2026-10-18", fontname=font_b, fontsize=10.5, color=ink)
    page.insert_text((364, 206), "Payment Terms:", fontname=font, fontsize=9.5, color=muted)
    page.insert_text((448, 206), "Net 30 Days", fontname=font, fontsize=10, color=ink)

    # 费用明细表
    page.draw_rect(_Rect(48, 260, 547, 290), color=None, fill=(0.94, 0.96, 0.99))
    page.insert_text((60, 279), "DESCRIPTION", fontname=font_b, fontsize=9.5, color=navy)
    page.insert_text((345, 279), "QTY", fontname=font_b, fontsize=9.5, color=navy)
    page.insert_text((405, 279), "UNIT PRICE", fontname=font_b, fontsize=9.5, color=navy)
    page.insert_text((482, 279), "AMOUNT", fontname=font_b, fontsize=9.5, color=navy)

    # 3 行欧美 SaaS 费用明细（9800 + 1800 + 1200 = 12800.00）
    en_line_items = [
        (
            "Enterprise AI Compute Cluster - Monthly Subscription",
            "Dedicated GPU inference nodes + 99.95% SLA (Oct 2026)",
            "1",
            "$9,800.00",
            "$9,800.00",
        ),
        (
            "High-Speed Object Storage (NVMe 2TB Tier)",
            "Encrypted document vault & cross-region backup",
            "2",
            "$900.00",
            "$1,800.00",
        ),
        (
            "24/7 Priority Enterprise SLA & Onboarding Support",
            "Dedicated Slack channel & custom ERP webhook integration",
            "1",
            "$1,200.00",
            "$1,200.00",
        ),
    ]
    for idx, (title, sub, qty, up, amt) in enumerate(en_line_items):
        y = 314 + idx * 44
        page.insert_text((60, y), title, fontname=font_b, fontsize=10.0, color=ink)
        page.insert_text((60, y + 14), sub, fontname=font, fontsize=8.8, color=muted)
        page.insert_text((352, y), qty, fontname=font, fontsize=10.0, color=ink)
        page.insert_text((408, y), up, fontname=font, fontsize=10.0, color=ink)
        page.insert_text((482, y), amt, fontname=font_b, fontsize=10.0, color=ink)
        page.draw_line((48, y + 24), (547, y + 24), color=(0.90, 0.92, 0.95), width=0.6)

    # 汇总金额区
    page.insert_text((350, 472), "Subtotal (Excl. Tax):", fontname=font, fontsize=10.5, color=muted)
    page.insert_text((472, 472), "12800.00", fontname=font_b, fontsize=11, color=ink)
    page.insert_text((350, 499), "Sales Tax (8.0%):", fontname=font, fontsize=10.5, color=muted)
    page.insert_text((472, 499), "1024.00", fontname=font_b, fontsize=11, color=ink)
    page.draw_line((350, 515), (547, 515), color=navy, width=1.2)
    page.draw_rect(_Rect(344, 523, 547, 559), color=None, fill=(0.93, 0.95, 1.0))
    page.insert_text((354, 546), "TOTAL DUE (USD):", fontname=font_b, fontsize=11, color=navy)
    page.insert_text((466, 546), "13824.00", fontname=font_b, fontsize=13, color=accent)

    # 汇款说明
    page.draw_rect(_Rect(48, 600, 547, 690), color=(0.88, 0.90, 0.94), fill=(0.985, 0.99, 0.995), width=0.8)
    page.insert_text((64, 624), "WIRE / ACH PAYMENT INSTRUCTIONS", fontname=font_b, fontsize=9.5, color=navy)
    page.insert_text((64, 646), "Bank: Silicon Valley Commercial Bank  |  Routing: 121140399  |  Account: 3300894122", fontname=font, fontsize=9.5, color=muted)
    page.insert_text((64, 666), "Please reference Invoice #INV-2026-88412 on all wire transfers.", fontname=font, fontsize=9.5, color=muted)

    page.insert_text((48, 804), "DocPulse AI International Commercial Demo Sample", fontname=font, fontsize=8.5, color=muted)
    doc.save(out_path)
    doc.close()


def _generate_contract_pdf_en(out_path: Path) -> None:
    """生成 2 页欧美标准英文 MSA 商业软件开发合同 PDF。"""
    doc = _PdfDoc(out_path)
    font = "Helvetica"
    font_b = "Helvetica-Bold"
    navy = (0.13, 0.22, 0.46)
    ink = (0.12, 0.14, 0.18)
    muted = (0.45, 0.48, 0.54)

    # Page 1
    p1 = doc.new_page(width=595, height=842)
    p1.insert_text((390, 52), "Contract No: MSA-2026-AI-089", fontname=font, fontsize=9.5, color=muted)
    p1.insert_text((58, 114), "Master AI Document Automation Agreement", fontname=font_b, fontsize=20, color=navy)
    p1.draw_line((58, 130), (537, 130), color=navy, width=1.6)

    p1.draw_rect(_Rect(58, 152, 537, 276), color=(0.83, 0.86, 0.91), fill=(0.97, 0.98, 0.995), width=1.0)
    p1.insert_text((74, 180), "Client (Party A): Pacific Logistics Corporation", fontname=font_b, fontsize=11.5, color=ink)
    p1.insert_text((74, 200), "Address: 800 Harbor Blvd, Seattle, WA 98101, United States", fontname=font, fontsize=9.5, color=muted)
    p1.insert_text((74, 234), "Vendor (Party B): DeepSight AI Studio LLC", fontname=font_b, fontsize=11.5, color=ink)
    p1.insert_text((74, 254), "Address: 210 Congress Ave, Austin, TX 78701, United States", fontname=font, fontsize=9.5, color=muted)

    p1.insert_text((58, 314), "Effective Date: 2026-11-01", fontname=font_b, fontsize=11, color=ink)

    p1.insert_text((58, 356), "1. Scope of Services", fontname=font_b, fontsize=13, color=navy)
    p1.insert_textbox(
        _Rect(58, 372, 537, 465),
        "Vendor agrees to design, build, and deploy a custom Intelligent Document Processing (IDP) web platform "
        "capable of multimodal extraction, visual bounding-box grounding, human-in-the-loop Diff verification, and "
        "automated ERP Webhook / Excel export for Client's freight invoices and commercial contracts.",
        fontname=font, fontsize=10.5, color=ink, lineheight=1.5,
    )

    p1.insert_text((58, 492), "2. Contract Value and Payment Schedule", fontname=font_b, fontsize=13, color=navy)
    p1.insert_text((58, 520), "2.1 Total Contract Amount: USD 168000.00 (One Hundred Sixty-Eight Thousand Dollars).", fontname=font_b, fontsize=10.8, color=ink)
    p1.insert_textbox(
        _Rect(58, 536, 537, 640),
        "2.2 Payment Terms: 40% upfront within 5 business days of signing, 40% upon UAT acceptance, and 20% after 90-day warranty.\n"
        "2.3 All invoices shall be settled via ACH or international wire transfer in US Dollars.",
        fontname=font, fontsize=10.5, color=ink, lineheight=1.55,
    )

    p1.insert_text((58, 666), "3. Intellectual Property & Confidentiality", fontname=font_b, fontsize=13, color=navy)
    p1.insert_textbox(
        _Rect(58, 682, 537, 765),
        "Upon receipt of full payment, all custom deliverables and source code created under this Agreement shall "
        "become the sole intellectual property of Client. Both parties agree to maintain strict confidentiality for 3 years.",
        fontname=font, fontsize=10.5, color=ink, lineheight=1.5,
    )
    p1.insert_text((262, 810), "Page 1 of 2", fontname=font, fontsize=9.5, color=muted)

    # Page 2
    p2 = doc.new_page(width=595, height=842)
    p2.insert_text((390, 52), "Contract No: MSA-2026-AI-089", fontname=font, fontsize=9.5, color=muted)
    p2.draw_line((58, 66), (537, 66), color=(0.86, 0.88, 0.91), width=0.8)

    p2.insert_text((58, 108), "4. Delivery Schedule & Acceptance", fontname=font_b, fontsize=13, color=navy)
    p2.insert_text((58, 136), "4.1 Final Delivery Deadline: 2027-01-15 (including Docker private deployment & team onboarding).", fontname=font_b, fontsize=10.8, color=ink)
    p2.insert_textbox(
        _Rect(58, 154, 537, 255),
        "4.2 Acceptance Criteria: Field extraction accuracy of at least 92% across benchmark invoice and contract sets, "
        "average single-page latency under 5 seconds, and zero critical defects in Diff audit trail and Excel exports.",
        fontname=font, fontsize=10.5, color=ink, lineheight=1.55,
    )

    p2.insert_text((58, 286), "5. Liability & Governing Law", fontname=font_b, fontsize=13, color=navy)
    p2.insert_textbox(
        _Rect(58, 304, 537, 465),
        "5.1 Liquidated Damages: 0.1% of total contract value per delayed day, capped at 10% of the total fee.\n"
        "5.2 Governing Law: Disputes shall be resolved by binding arbitration in Seattle, Washington under AAA rules.",
        fontname=font, fontsize=10.5, color=ink, lineheight=1.6,
    )

    p2.draw_rect(_Rect(58, 495, 537, 665), color=(0.83, 0.86, 0.91), width=0.9)
    p2.draw_line((297, 495), (297, 665), color=(0.83, 0.86, 0.91), width=0.9)
    p2.insert_text((76, 528), "CLIENT: Pacific Logistics Corporation", fontname=font_b, fontsize=10.2, color=ink)
    p2.insert_text((76, 574), "Authorized Signatory: Elena Vance, VP Ops", fontname=font, fontsize=10, color=ink)
    p2.insert_text((76, 618), "Date: 2026-11-01", fontname=font, fontsize=9.5, color=muted)

    p2.insert_text((314, 528), "VENDOR: DeepSight AI Studio LLC", fontname=font_b, fontsize=10.2, color=ink)
    p2.insert_text((314, 574), "Authorized Signatory: Marcus Chen, Founder", fontname=font, fontsize=10, color=ink)
    p2.insert_text((314, 618), "Date: 2026-11-01", fontname=font, fontsize=9.5, color=muted)
    p2.insert_text((262, 810), "Page 2 of 2", fontname=font, fontsize=9.5, color=muted)
    doc.save(out_path)
    doc.close()


def _generate_resume_pdf_en(out_path: Path) -> None:
    """生成现代硅谷风格英文技术简历 PDF。"""
    doc = _PdfDoc(out_path)
    page = doc.new_page(width=595, height=842)
    font = "Helvetica"
    font_b = "Helvetica-Bold"
    navy = (0.11, 0.19, 0.36)
    slate = (0.16, 0.20, 0.26)
    muted = (0.42, 0.46, 0.52)

    page.draw_rect(_Rect(0, 0, 595, 136), color=None, fill=navy)
    page.insert_text((48, 52), "Alex Mercer", fontname=font_b, fontsize=25, color=(1, 1, 1))
    page.insert_text((48, 76), "Senior AI Full-Stack Engineer", fontname=font, fontsize=13, color=(0.78, 0.88, 1.0))
    page.insert_text((48, 102), "Phone: +1 (415) 890-4421    |    Email: alex.mercer.dev@example.com", fontname=font, fontsize=10, color=(0.92, 0.95, 1.0))
    page.insert_text((48, 120), "Expected Compensation: $165K - $185K USD    |    Location: San Francisco / Remote", fontname=font, fontsize=9.8, color=(0.80, 0.87, 0.98))

    page.insert_text((48, 174), "PROFESSIONAL SUMMARY", fontname=font_b, fontsize=12, color=navy)
    page.draw_line((48, 182), (547, 182), color=(0.82, 0.86, 0.92), width=1.0)
    page.insert_textbox(
        _Rect(48, 192, 547, 260),
        "Software engineer with 7 years of full-stack & applied AI experience building multimodal document automation "
        "(IDP), enterprise RAG pipelines, and human-in-the-loop verification platforms for FinTech and logistics teams.",
        fontname=font, fontsize=10.3, color=slate, lineheight=1.5,
    )

    page.insert_text((48, 282), "EDUCATION", fontname=font_b, fontsize=12, color=navy)
    page.draw_line((48, 290), (547, 290), color=(0.82, 0.86, 0.92), width=1.0)
    page.insert_text((48, 314), "Carnegie Mellon University - M.S. in Computer Science", fontname=font_b, fontsize=11, color=slate)
    page.insert_text((456, 314), "2017 - 2019", fontname=font, fontsize=10, color=muted)
    page.insert_text((48, 334), "Focus: Document Understanding, Information Extraction & Distributed Systems.", fontname=font, fontsize=9.8, color=muted)

    page.insert_text((48, 378), "CORE TECHNICAL SKILLS", fontname=font_b, fontsize=12, color=navy)
    page.draw_line((48, 386), (547, 386), color=(0.82, 0.86, 0.92), width=1.0)
    page.draw_rect(_Rect(48, 398, 547, 444), color=(0.86, 0.89, 0.95), fill=(0.96, 0.975, 1.0), width=0.8)
    page.insert_text((60, 425), "Python, FastAPI, TypeScript, React, OpenAI, Gemini, Claude, PostgreSQL, Docker", fontname=font_b, fontsize=10.2, color=navy)

    page.insert_text((48, 484), "WORK EXPERIENCE", fontname=font_b, fontsize=12, color=navy)
    page.draw_line((48, 492), (547, 492), color=(0.82, 0.86, 0.92), width=1.0)

    page.insert_text((48, 518), "Aurora Intelligent Systems - Staff AI Engineer", fontname=font_b, fontsize=11.2, color=slate)
    page.insert_text((438, 518), "2022 - Present", fontname=font, fontsize=10, color=muted)
    page.insert_textbox(
        _Rect(48, 530, 547, 640),
        "- Architected an enterprise AP invoice & contract extraction workbench, cutting manual data entry time by 78%.\n"
        "- Built a hybrid Gemini Vision + PDF text-layer grounding engine achieving 96.4% first-pass field accuracy.\n"
        "- Designed human Diff audit logs and ERP Webhook integrations processing 120K+ documents monthly.",
        fontname=font, fontsize=10, color=slate, lineheight=1.5,
    )

    page.insert_text((48, 658), "CloudBridge Labs - Senior Full-Stack Engineer", fontname=font_b, fontsize=11.2, color=slate)
    page.insert_text((444, 658), "2019 - 2022", fontname=font, fontsize=10, color=muted)
    page.insert_textbox(
        _Rect(48, 670, 547, 770),
        "- Led React + TypeScript frontend architecture for a B2B legal contract review SaaS used by 400+ companies.\n"
        "- Implemented async batch queues, role-based access control, and automated Excel/CSV reporting APIs.",
        fontname=font, fontsize=10, color=slate, lineheight=1.5,
    )

    page.insert_text((48, 808), "DocPulse AI International Demo Sample - Candidate Resume", fontname=font, fontsize=8.5, color=muted)
    doc.save(out_path)
    doc.close()
