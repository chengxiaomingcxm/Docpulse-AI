"""确定性跨字段业务规则与财务勾稽校验引擎（Validation Engine）。

用于将“AI 概率提取”与“确定性业务规则兜底”结合，实时检测：
1. math_sum: 多字段求和勾稽（如 amount_excl_tax + tax_amount == total_amount）
2. table_sum: 多行明细表指定列求和 == 汇总字段（如 sum(line_items.amount) == amount_excl_tax）
3. date_order: 日期先后逻辑（如 delivery_deadline >= effective_date）
4. regex: 字段格式校验（如邮箱、税号正则）
"""

from __future__ import annotations

import math
import re
from datetime import datetime
from typing import Any, Literal

NumberFormat = Literal["auto", "us", "eu"]
AmountParseStatus = Literal["ok", "missing", "invalid"]

_CURRENCY_PREFIX_RE = re.compile(
    r"^(?:(?:RMB|CNY|USD|EUR|GBP|HKD|JPY|SGD|AUD|CAD|CHF)\s*|[¥$€£￥]\s*)+",
    re.IGNORECASE,
)
_CURRENCY_SUFFIX_RE = re.compile(
    r"(?:\s*(?:RMB|CNY|USD|EUR|GBP|HKD|JPY|SGD|AUD|CAD|CHF|元|万元|人民币|[¥$€£￥]))+$",
    re.IGNORECASE,
)
_US_THOUSANDS_INT_RE = re.compile(r"^\d{1,3}(?:,\d{3})+$")
_US_THOUSANDS_DEC_RE = re.compile(r"^\d{1,3}(?:,\d{3})+\.\d+$")
_EU_THOUSANDS_INT_RE = re.compile(r"^\d{1,3}(?:\.\d{3})+$")
_EU_THOUSANDS_DEC_RE = re.compile(r"^\d{1,3}(?:\.\d{3})+,\d+$")
_EU_SIMPLE_DEC_RE = re.compile(r"^\d+,\d{1,2}$")
_PLAIN_DEC_RE = re.compile(r"^\d+(?:\.\d+)?$")


def parse_amount(
    val: Any,
    number_format: NumberFormat = "auto",
) -> tuple[AmountParseStatus, float | None]:
    """严格解析金额字符串，显式区分有效值、缺失与格式无效。

    支持：
    - 会计括号负数：(20.00)、($1,234.56)、¥(20.00)、（1.234,56）
    - 美式/中式千分位与小数：1,234.56、1,000、¥12,800.00
    - 欧陆千分位与小数：1.234,56、1.234.567,89、20,50
    - 显式前缀符号 +/- 以及 Unicode 负号 −
    """
    if val is None:
        return "missing", None
    if isinstance(val, bool):
        return "invalid", None
    if isinstance(val, (int, float)):
        num = float(val)
        return ("ok", num) if math.isfinite(num) else ("invalid", None)

    text = str(val).strip()
    if not text:
        return "missing", None

    # 统一全角括号、Unicode 减号与常见空白
    normalized = (
        text.replace("（", "(")
        .replace("）", ")")
        .replace("\u2212", "-")
        .replace("\u00a0", " ")
        .strip()
    )

    # 先剥离外层货币符号与单位
    normalized = _CURRENCY_PREFIX_RE.sub("", normalized).strip()
    normalized = _CURRENCY_SUFFIX_RE.sub("", normalized).strip()

    is_negative = False
    if normalized.startswith("(") or normalized.endswith(")"):
        if not (normalized.startswith("(") and normalized.endswith(")")):
            return "invalid", None
        inner = normalized[1:-1].strip()
        if not inner:
            return "invalid", None
        is_negative = True
        normalized = _CURRENCY_PREFIX_RE.sub("", inner).strip()
        normalized = _CURRENCY_SUFFIX_RE.sub("", normalized).strip()

    if normalized.startswith("-"):
        if is_negative:
            return "invalid", None
        is_negative = True
        normalized = normalized[1:].strip()
    elif normalized.startswith("+"):
        if is_negative:
            return "invalid", None
        normalized = normalized[1:].strip()

    # 再次剥离符号后紧跟的货币符号（如 -$20.00）
    normalized = _CURRENCY_PREFIX_RE.sub("", normalized).strip()
    normalized = _CURRENCY_SUFFIX_RE.sub("", normalized).strip()

    # 允许数字内部使用空格或撇号作为千分位分隔符，但不允许夹杂其他非数字字符
    compact = re.sub(r"[\s']", "", normalized)
    if not compact or not re.fullmatch(r"[\d.,]+", compact):
        return "invalid", None

    fmt = number_format if number_format in ("auto", "us", "eu") else "auto"
    has_comma = "," in compact
    has_dot = "." in compact

    numeric_str: str | None = None
    if has_comma and has_dot:
        last_comma = compact.rfind(",")
        last_dot = compact.rfind(".")
        if last_comma > last_dot:
            # 欧陆格式：1.234,56
            if fmt == "us" or not _EU_THOUSANDS_DEC_RE.fullmatch(compact):
                return "invalid", None
            numeric_str = compact.replace(".", "").replace(",", ".")
        else:
            # 美式/中式格式：1,234.56
            if fmt == "eu" or not _US_THOUSANDS_DEC_RE.fullmatch(compact):
                return "invalid", None
            numeric_str = compact.replace(",", "")
    elif has_comma:
        if fmt == "eu":
            if compact.count(",") != 1 or not re.fullmatch(r"^\d+,\d+$", compact):
                return "invalid", None
            numeric_str = compact.replace(",", ".")
        elif fmt == "us":
            if not _US_THOUSANDS_INT_RE.fullmatch(compact):
                return "invalid", None
            numeric_str = compact.replace(",", "")
        else:
            if _US_THOUSANDS_INT_RE.fullmatch(compact):
                numeric_str = compact.replace(",", "")
            elif _EU_SIMPLE_DEC_RE.fullmatch(compact):
                numeric_str = compact.replace(",", ".")
            else:
                return "invalid", None
    elif has_dot:
        if compact.count(".") > 1:
            if fmt == "us" or not _EU_THOUSANDS_INT_RE.fullmatch(compact):
                return "invalid", None
            numeric_str = compact.replace(".", "")
        elif fmt == "eu" and _EU_THOUSANDS_INT_RE.fullmatch(compact):
            numeric_str = compact.replace(".", "")
        elif _PLAIN_DEC_RE.fullmatch(compact):
            numeric_str = compact
        else:
            return "invalid", None
    else:
        if _PLAIN_DEC_RE.fullmatch(compact):
            numeric_str = compact
        else:
            return "invalid", None

    try:
        parsed = float(numeric_str)
    except ValueError:
        return "invalid", None
    if not math.isfinite(parsed):
        return "invalid", None

    if is_negative:
        parsed = -parsed
    return "ok", parsed


def _parse_number(val: Any, number_format: NumberFormat = "auto") -> float | None:
    """兼容旧调用方：解析成功返回 float，缺失或非法返回 None。"""
    status, num = parse_amount(val, number_format=number_format)
    return num if status == "ok" else None


def _parse_date(val: Any) -> datetime | None:
    """解析 YYYY-MM-DD / YYYY/MM/DD / YYYY.MM.DD 日期。"""
    if not val:
        return None
    text = str(val).strip()
    m = re.search(r"(\d{4})[-/.](\d{1,2})[-/.](\d{1,2})", text)
    if not m:
        return None
    try:
        return datetime(int(m.group(1)), int(m.group(2)), int(m.group(3)))
    except ValueError:
        return None


def _field_display_name(by_key: dict[str, dict[str, Any]], key: str) -> str:
    label = str(by_key.get(key, {}).get("label") or "").strip()
    return label or key


def evaluate_validation_rules(
    validation_rules: list[dict[str, Any]] | None,
    fields: list[dict[str, Any]] | None,
) -> list[dict[str, Any]]:
    """执行模板配置的业务校验规则，返回结构化校验结果列表。"""
    if not validation_rules or not fields:
        return []

    by_key = {str(f.get("key", "")): f for f in fields if isinstance(f, dict)}
    results: list[dict[str, Any]] = []

    for idx, rule in enumerate(validation_rules):
        if not isinstance(rule, dict):
            continue
        rule_id = str(rule.get("id") or f"rule_{idx + 1}")
        rule_type = str(rule.get("type") or "").strip().lower()
        severity = str(rule.get("severity") or "error")
        name_zh = str(rule.get("name_zh") or rule.get("name") or rule_id)
        name_en = str(rule.get("name_en") or rule.get("name") or rule_id)
        raw_fmt = str(rule.get("number_format") or "auto").strip().lower()
        number_format: NumberFormat = (
            raw_fmt if raw_fmt in ("auto", "us", "eu") else "auto"  # type: ignore[assignment]
        )

        if rule_type == "bol":
            from app.services.quantities import parse_quantity, UNITS
            key = rule["field_key"]
            val = str(by_key.get(key, {}).get("value") or "").strip()
            involved = [key]
            passed = bool(val)
            if key == "container_numbers":
                from app.services.bol import containers_match
                involved.append("container_count")
                passed = containers_match(val, by_key.get("container_count", {}).get("value"))
            elif key != "bl_number":
                qty, suffix = parse_quantity(val, key)
                passed = not val or qty is not None
                if key == "package_count":
                    involved.append("package_unit")
                    unit = str(by_key.get("package_unit", {}).get("value") or "").strip().upper().rstrip(".")
                    if suffix and unit and UNITS.get(unit, unit) != UNITS.get(suffix):
                        passed = False
            results.append(dict(rule_id=rule_id, type=rule_type, severity=severity, passed=passed,
                                name_zh=name_zh, name_en=name_en, involved_keys=involved,
                                message_zh="通过" if passed else name_zh, message_en="OK" if passed else name_en,
                                delta=None, row_issues=[]))
        elif rule_type == "math_sum":
            left_keys = [str(k) for k in (rule.get("left_keys") or [])]
            right_key = str(rule.get("right_key") or "")
            tolerance = float(rule.get("tolerance", 0.02))
            involved = [k for k in [*left_keys, right_key] if k]
            if not involved:
                continue

            parsed_items: list[tuple[str, AmountParseStatus, float | None, Any]] = []
            for k in involved:
                raw_val = by_key.get(k, {}).get("value")
                st, num = parse_amount(raw_val, number_format=number_format)
                parsed_items.append((k, st, num, raw_val))

            # 若所有参与字段均为空，跳过该规则（未填写金额场景）
            if all(st == "missing" for _, st, _, _ in parsed_items):
                continue

            missing_keys = [k for k, st, _, _ in parsed_items if st == "missing"]
            invalid_items = [
                (k, str(raw)) for k, st, _, raw in parsed_items if st == "invalid"
            ]

            if missing_keys or invalid_items:
                zh_parts: list[str] = []
                en_parts: list[str] = []
                if missing_keys:
                    zh_labels = "、".join(_field_display_name(by_key, k) for k in missing_keys)
                    en_labels = ", ".join(missing_keys)
                    zh_parts.append(f"金额缺失（{zh_labels}）")
                    en_parts.append(f"missing amount ({en_labels})")
                if invalid_items:
                    zh_inv = "、".join(
                        f"{_field_display_name(by_key, k)}=\"{raw}\"" for k, raw in invalid_items
                    )
                    en_inv = ", ".join(f'{k}="{raw}"' for k, raw in invalid_items)
                    zh_parts.append(f"金额格式无效（{zh_inv}）")
                    en_parts.append(f"invalid amount format ({en_inv})")

                issue_code = (
                    "missing_and_invalid"
                    if (missing_keys and invalid_items)
                    else ("missing_value" if missing_keys else "invalid_format")
                )
                results.append(
                    {
                        "rule_id": rule_id,
                        "type": rule_type,
                        "name_zh": name_zh,
                        "name_en": name_en,
                        "passed": False,
                        "severity": severity,
                        "involved_keys": involved,
                        "delta": None,
                        "issue_code": issue_code,
                        "row_issues": [],
                        "message_zh": f"金额勾稽无法完成：{'；'.join(zh_parts)}",
                        "message_en": f"Math check failed: {'; '.join(en_parts)}",
                    }
                )
                continue

            left_vals = [num for _, _, num, _ in parsed_items[: len(left_keys)] if num is not None]
            right_val = parsed_items[-1][2]
            assert right_val is not None

            left_sum = round(sum(left_vals), 2)
            right_num = round(right_val, 2)
            delta = round(left_sum - right_num, 2)
            passed = abs(delta) <= tolerance

            expr_left = " + ".join(f"{v:.2f}" for v in left_vals)
            sign_delta = f"+{delta:.2f}" if delta > 0 else f"{delta:.2f}"

            results.append(
                {
                    "rule_id": rule_id,
                    "type": rule_type,
                    "name_zh": name_zh,
                    "name_en": name_en,
                    "passed": passed,
                    "severity": severity,
                    "involved_keys": involved,
                    "delta": None if passed else sign_delta,
                    "issue_code": None if passed else "sum_mismatch",
                    "row_issues": [],
                    "message_zh": (
                        f"勾稽通过：{expr_left} = {right_num:.2f}"
                        if passed
                        else f"财务勾稽异常：{expr_left} = {left_sum:.2f} ≠ {right_num:.2f}（差额 {sign_delta}）"
                    ),
                    "message_en": (
                        f"Balanced: {expr_left} = {right_num:.2f}"
                        if passed
                        else f"Math mismatch: {expr_left} = {left_sum:.2f} ≠ {right_num:.2f} (delta {sign_delta})"
                    ),
                }
            )

        elif rule_type == "table_sum":
            table_key = str(rule.get("table_key") or "")
            column_key = str(rule.get("column_key") or "")
            target_key = str(rule.get("target_key") or "")
            tolerance = float(rule.get("tolerance", 0.02))
            involved = [k for k in [table_key, target_key] if k]

            rows = by_key.get(table_key, {}).get("value")
            target_raw = by_key.get(target_key, {}).get("value")
            target_status, target_val = parse_amount(target_raw, number_format=number_format)

            has_rows = isinstance(rows, list) and len(rows) > 0
            if not has_rows and target_status == "missing":
                continue

            if not has_rows:
                # 汇总金额已填写但明细表为空，同样不能跳过
                results.append(
                    {
                        "rule_id": rule_id,
                        "type": rule_type,
                        "name_zh": name_zh,
                        "name_en": name_en,
                        "passed": False,
                        "severity": severity,
                        "involved_keys": involved,
                        "delta": None,
                        "issue_code": "missing_value",
                        "row_issues": [],
                        "message_zh": f"明细校验失败：{_field_display_name(by_key, table_key)}为空，无法与{_field_display_name(by_key, target_key)}勾稽",
                        "message_en": f"Line items check failed: {table_key} is empty and cannot reconcile with {target_key}",
                    }
                )
                continue

            row_nums: list[float] = []
            missing_rows: list[int] = []
            invalid_rows: list[tuple[int, str]] = []
            row_issues: list[dict[str, Any]] = []

            for row_idx, row in enumerate(rows, start=1):
                if not isinstance(row, dict):
                    invalid_rows.append((row_idx, str(row)))
                    row_issues.append(
                        {
                            "row_index": row_idx,
                            "column_key": column_key,
                            "reason": "invalid",
                            "raw_value": str(row),
                        }
                    )
                    continue

                cell_raw = row.get(column_key)
                cell_status, cell_num = parse_amount(cell_raw, number_format=number_format)
                if cell_status == "ok" and cell_num is not None:
                    row_nums.append(cell_num)
                elif cell_status == "missing":
                    missing_rows.append(row_idx)
                    row_issues.append(
                        {
                            "row_index": row_idx,
                            "column_key": column_key,
                            "reason": "missing",
                            "raw_value": "",
                        }
                    )
                else:
                    invalid_rows.append((row_idx, str(cell_raw)))
                    row_issues.append(
                        {
                            "row_index": row_idx,
                            "column_key": column_key,
                            "reason": "invalid",
                            "raw_value": str(cell_raw),
                        }
                    )

            if missing_rows or invalid_rows or target_status != "ok":
                zh_parts = []
                en_parts = []
                if missing_rows:
                    row_str = "、".join(f"第 {r} 行" for r in missing_rows)
                    en_row_str = ", ".join(f"row {r}" for r in missing_rows)
                    zh_parts.append(f"{row_str}金额缺失")
                    en_parts.append(f"missing amount at {en_row_str}")
                if invalid_rows:
                    inv_str = "、".join(f'第 {r} 行（"{raw}"）' for r, raw in invalid_rows)
                    en_inv_str = ", ".join(f'row {r} ("{raw}")' for r, raw in invalid_rows)
                    zh_parts.append(f"{inv_str}格式无效")
                    en_parts.append(f"invalid format at {en_inv_str}")
                if target_status == "missing":
                    zh_parts.append(f"汇总字段「{_field_display_name(by_key, target_key)}」金额缺失")
                    en_parts.append(f"target field {target_key} is missing")
                elif target_status == "invalid":
                    zh_parts.append(
                        f'汇总字段「{_field_display_name(by_key, target_key)}」格式无效（"{target_raw}"）'
                    )
                    en_parts.append(f'target field {target_key} has invalid format ("{target_raw}")')

                has_missing = bool(missing_rows) or target_status == "missing"
                has_invalid = bool(invalid_rows) or target_status == "invalid"
                issue_code = (
                    "missing_and_invalid"
                    if (has_missing and has_invalid)
                    else ("missing_value" if has_missing else "invalid_format")
                )

                results.append(
                    {
                        "rule_id": rule_id,
                        "type": rule_type,
                        "name_zh": name_zh,
                        "name_en": name_en,
                        "passed": False,
                        "severity": severity,
                        "involved_keys": involved,
                        "delta": None,
                        "issue_code": issue_code,
                        "row_issues": row_issues,
                        "message_zh": f"明细校验失败：{'；'.join(zh_parts)}",
                        "message_en": f"Line items validation failed: {'; '.join(en_parts)}",
                    }
                )
                continue

            assert target_val is not None
            rows_sum = round(sum(row_nums), 2)
            target_num = round(target_val, 2)
            delta = round(rows_sum - target_num, 2)
            passed = abs(delta) <= tolerance
            sign_delta = f"+{delta:.2f}" if delta > 0 else f"{delta:.2f}"

            results.append(
                {
                    "rule_id": rule_id,
                    "type": rule_type,
                    "name_zh": name_zh,
                    "name_en": name_en,
                    "passed": passed,
                    "severity": severity,
                    "involved_keys": involved,
                    "delta": None if passed else sign_delta,
                    "issue_code": None if passed else "sum_mismatch",
                    "row_issues": [],
                    "message_zh": (
                        f"明细汇总一致：{len(row_nums)} 行明细合计 {rows_sum:.2f} = {target_num:.2f}"
                        if passed
                        else f"明细汇总偏差：{len(row_nums)} 行合计 {rows_sum:.2f} ≠ 汇总额 {target_num:.2f}（差额 {sign_delta}）"
                    ),
                    "message_en": (
                        f"Line items sum matched: {len(row_nums)} rows = {rows_sum:.2f}"
                        if passed
                        else f"Line items mismatch: {len(row_nums)} rows sum to {rows_sum:.2f} ≠ {target_num:.2f} (delta {sign_delta})"
                    ),
                }
            )

        elif rule_type == "date_order":
            start_key = str(rule.get("start_key") or "")
            end_key = str(rule.get("end_key") or "")
            involved = [k for k in [start_key, end_key] if k]

            start_dt = _parse_date(by_key.get(start_key, {}).get("value"))
            end_dt = _parse_date(by_key.get(end_key, {}).get("value"))
            if not start_dt or not end_dt:
                continue

            passed = end_dt >= start_dt
            s_str = start_dt.strftime("%Y-%m-%d")
            e_str = end_dt.strftime("%Y-%m-%d")
            days_diff = (end_dt - start_dt).days

            results.append(
                {
                    "rule_id": rule_id,
                    "type": rule_type,
                    "name_zh": name_zh,
                    "name_en": name_en,
                    "passed": passed,
                    "severity": severity,
                    "involved_keys": involved,
                    "delta": None if passed else f"{days_diff}d",
                    "issue_code": None if passed else "date_order_invalid",
                    "row_issues": [],
                    "message_zh": (
                        f"日期逻辑正常：{e_str} 晚于 {s_str}（周期 {days_diff} 天）"
                        if passed
                        else f"日期顺序异常：截止日 {e_str} 早于生效日 {s_str}"
                    ),
                    "message_en": (
                        f"Date order valid: {e_str} is {days_diff} days after {s_str}"
                        if passed
                        else f"Invalid date order: {e_str} is earlier than {s_str}"
                    ),
                }
            )

        elif rule_type == "regex":
            field_key = str(rule.get("field_key") or "")
            pattern = str(rule.get("pattern") or "")
            if not field_key or not pattern:
                continue
            val = str(by_key.get(field_key, {}).get("value") or "").strip()
            if not val:
                continue
            passed = bool(re.match(pattern, val))
            results.append(
                {
                    "rule_id": rule_id,
                    "type": rule_type,
                    "name_zh": name_zh,
                    "name_en": name_en,
                    "passed": passed,
                    "severity": severity,
                    "involved_keys": [field_key],
                    "delta": None,
                    "issue_code": None if passed else "regex_mismatch",
                    "row_issues": [],
                    "message_zh": (
                        f"格式校验通过：{val}" if passed else f"格式不符合预期规范：{val}"
                    ),
                    "message_en": (
                        f"Format valid: {val}" if passed else f"Format check failed: {val}"
                    ),
                }
            )

    return results
