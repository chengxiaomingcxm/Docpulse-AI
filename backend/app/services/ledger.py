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


BOL_EN = {
    "bl_number": "B/L Number", "shipper": "Shipper", "consignee": "Consignee",
    "notify_party": "Notify Party", "vessel": "Vessel Name", "voyage": "Voyage No.",
    "port_of_loading": "Port of Loading (POL)", "port_of_discharge": "Port of Discharge (POD)",
    "container_numbers": "Container Numbers", "container_count": "Container Count",
    "package_count": "Package Count", "package_unit": "Package Unit",
    "gross_weight_kg": "Gross Weight (kg)", "volume_cbm": "Volume (CBM)",
    "goods_description": "Goods Description", "shipped_date": "Shipped on Board Date",
}


def build_ledger(docs, draft, lang="zh"):
    def tr(zh, en):
        return en if lang == "en" else zh

    headers = {k: tr(v, BOL_EN.get(k, k)) for k, v in BOL_FIELDS.items()}
    book = Workbook()
    sheet = book.active
    sheet.title = tr("提单台账草稿", "Draft B-L Ledger") if draft else tr("已批准提单台账", "Approved B-L Ledger")
    issues = book.create_sheet(tr("复核记录", "Review Log"))
    issues.append([tr("文件", "Source File"), tr("问题", "Issue"), tr("处理", "Action")])
    sheet.append([*headers.values(), tr("文件", "Source File"), tr("状态", "Status")])
    seen = set()
    units = set()
    for doc in docs:
        if doc.template_id != "tpl_bill_of_lading" or not doc.extraction or doc.status not in ("approved", "reviewing"):
            append_text(issues, [doc.filename, tr("非提单或无有效结果", "Not a B/L or no usable result"), tr("已排除", "Excluded")])
            continue
        fields = {f["key"]: f.get("value") for f in (doc.extraction.reviewed_fields or [])}
        bl = str(fields.get("bl_number") or "").strip().upper()
        if not bl or bl in seen:
            append_text(issues, [doc.filename, tr("缺少提单号", "Missing B/L number") if not bl else tr("重复提单号 ", "Duplicate B/L number: ") + bl, tr("已排除", "Excluded")])
            continue
        seen.add(bl)
        if doc.extraction.low_confidence_count:
            append_text(issues, [doc.filename, tr("含低置信度字段", "Low-confidence fields"), tr("请复核", "Review required")])
        for key in ("container_count", "package_count", "gross_weight_kg", "volume_cbm"):
            fields[key], suffix = parse_quantity(fields.get(key), key)
            if key == "package_count":
                inferred = UNITS.get(suffix, "")
            if key == "gross_weight_kg" and suffix in ("TON", "TONS"):
                append_text(issues, [doc.filename, tr("TON 按公吨折算", "TON treated as metric tons"), tr("请确认吨制", "Verify weight units")])
            if fields[key] is None:
                append_text(issues, [doc.filename, headers[key] + tr("缺失或格式异常", " missing or invalid"), tr("该项未计入", "Value excluded")])
        unit = str(fields.get("package_unit") or "").strip().upper().rstrip(".")
        unit = UNITS.get(unit, unit) or inferred
        if inferred and inferred != unit:
            append_text(issues, [doc.filename, tr("包装单位冲突", "Conflicting package units"), tr("请核对", "Verify units")])
            unit = ""
        if not unit:
            append_text(issues, [doc.filename, tr("包装单位未知", "Unknown package unit"), tr("计入未注明单位组", "Grouped under Unspecified")])
            unit = tr("未注明单位", "Unspecified")
        fields["package_unit"] = unit
        units.add(unit)
        containers = fields.get("container_numbers")
        if not containers_match(containers, fields["container_count"]):
            append_text(issues, [doc.filename, tr("柜号缺失、重复或数量与柜数不符", "Missing, duplicate or mismatched container IDs"), tr("核对续页，柜数按单据计入", "Check continuation pages. Declared count used.")])
        if isinstance(containers, list):
            fields["container_numbers"] = ", ".join(map(str, containers))
        status = tr("已批准", "Approved") if doc.status == "approved" else tr("待复核", "Pending Review")
        append_text(sheet, [*[str(v) if isinstance(v, (list, dict)) else v for v in
                              (fields.get(k) for k in BOL_FIELDS)], doc.filename, status])
    if not seen:
        raise HTTPException(422, tr("没有可汇总的海运提单，请选择海运提单模板并核对提单号", "No eligible bills of lading. Check the template and B/L number."))
    end = sheet.max_row
    sheet.auto_filter.ref = sheet.dimensions
    sheet.append([tr(f"合计 {len(seen)} 票（仅有效数值）", f"Total: {len(seen)} B/Ls (valid values only)")])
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
        append_text(sheet, [tr("包装合计", "Package total")])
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
            ws.column_dimensions[get_column_letter(i)].width = (54 if ws == issues else 40 if i in (1, 9, 17) else 26)
        for line in [ws[1], *(list(ws.iter_rows(min_row=end+1)) if ws == sheet else [])]:
            for cell in line:
                cell.font = Font(bold=True, color="FFFFFF")
                cell.fill = PatternFill("solid", fgColor="134E63" if cell.row == 1 else "087F73")
    data = io.BytesIO()
    book.save(data)
    data.seek(0)
    return data
