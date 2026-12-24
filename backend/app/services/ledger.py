import io
from fastapi import HTTPException
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill
from openpyxl.utils import get_column_letter
from app.seed import BOL_FIELDS
from app.services.bol import containers_match


from app.services.quantities import UNITS, parse_quantity, number as number


def append_text(sheet, values):
    sheet.append(values)
    for cell in sheet[sheet.max_row]:
        if cell.data_type == "f":
            cell.data_type = "s"


def build_ledger(docs, draft):
    book = Workbook()
    sheet = book.active
    sheet.title = "提单台账草稿" if draft else "已批准提单台账"
    issues = book.create_sheet("复核记录")
    issues.append(["文件", "问题", "处理"])
    sheet.append([*BOL_FIELDS.values(), "文件", "状态"])
    seen = set()
    units = set()
    for doc in docs:
        if doc.template_id != "tpl_bill_of_lading" or not doc.extraction or doc.status not in ("approved", "reviewing"):
            append_text(issues, [doc.filename, "非提单或无有效结果", "已排除"])
            continue
        fields = {f["key"]: f.get("value") for f in (doc.extraction.reviewed_fields or [])}
        bl = str(fields.get("bl_number") or "").strip().upper()
        if not bl or bl in seen:
            append_text(issues, [doc.filename, "缺少提单号" if not bl else "重复提单号 " + bl, "已排除"])
            continue
        seen.add(bl)
        if doc.extraction.low_confidence_count:
            append_text(issues, [doc.filename, "含低置信度字段", "请复核"])
        for key in ("container_count", "package_count", "gross_weight_kg", "volume_cbm"):
            fields[key], suffix = parse_quantity(fields.get(key), key)
            if key == "package_count":
                inferred = UNITS.get(suffix, "")
            if key == "gross_weight_kg" and suffix in ("TON", "TONS"):
                append_text(issues, [doc.filename, "TON 按公吨折算", "请确认吨制"])
            if fields[key] is None:
                append_text(issues, [doc.filename, BOL_FIELDS[key] + "缺失或格式异常", "该项未计入"])
        unit = str(fields.get("package_unit") or "").strip().upper().rstrip(".")
        unit = UNITS.get(unit, unit) or inferred
        if inferred and inferred != unit:
            append_text(issues, [doc.filename, "包装单位冲突", "请核对"])
            unit = ""
        if not unit:
            append_text(issues, [doc.filename, "包装单位未知", "计入未注明单位组"])
            unit = "未注明单位"
        fields["package_unit"] = unit
        units.add(unit)
        containers = fields.get("container_numbers")
        if not containers_match(containers, fields["container_count"]):
            append_text(issues, [doc.filename, "柜号缺失、重复或数量与柜数不符", "核对续页，柜数按单据计入"])
        if isinstance(containers, list):
            fields["container_numbers"] = ", ".join(map(str, containers))
        status = "已批准" if doc.status == "approved" else "待复核"
        append_text(sheet, [*[str(v) if isinstance(v, (list, dict)) else v for v in
                              (fields.get(k) for k in BOL_FIELDS)], doc.filename, status])
    if not seen:
        raise HTTPException(422, "没有可汇总的海运提单，请选择海运提单模板并核对提单号")
    end = sheet.max_row
    sheet.auto_filter.ref = sheet.dimensions
    sheet.append([f"合计 {len(seen)} 票（仅有效数值）"])
    columns = {key: get_column_letter(i) for i, key in enumerate(BOL_FIELDS, 1)}
    totals = ("container_count", "gross_weight_kg", "volume_cbm")
    for key in totals:
        col = columns[key]
        area = f"{col}2:{col}{end}"
        sheet[f"{col}{end+1}"] = f'=IF(COUNT({area}),SUM({area}),"")'
    qty, unit_col = columns["package_count"], columns["package_unit"]
    counts, labels = f"{qty}2:{qty}{end}", f"{unit_col}2:{unit_col}{end}"
    for unit in sorted(units):
        row = sheet.max_row + 1
        append_text(sheet, ["包装合计"])
        label = f"{unit_col}{row}"
        sheet[label] = unit
        sheet[label].data_type = "s"
        sheet[f"{qty}{row}"] = (
            f'=IF(SUMPRODUCT(({labels}={label})*ISNUMBER({counts})),'
            f'SUMIFS({counts},{labels},{label}),"")'
        )
    for key in (*totals, "package_count"):
        for cell in sheet[columns[key]][1:]:
            cell.number_format = "#,##0" if key.endswith("_count") else "#,##0.00#"
    for ws in book:
        ws.freeze_panes = "B2"
        for i in range(1, ws.max_column + 1):
            ws.column_dimensions[get_column_letter(i)].width = 32 if i == 1 or ws == issues else 22
        for line in [ws[1], *(list(ws.iter_rows(min_row=end+1)) if ws == sheet else [])]:
            for cell in line:
                cell.font = Font(bold=True, color="FFFFFF")
                cell.fill = PatternFill("solid", fgColor="134E63" if cell.row == 1 else "087F73")
    data = io.BytesIO()
    book.save(data)
    data.seek(0)
    return data
