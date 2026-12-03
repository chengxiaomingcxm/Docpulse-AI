"""确定性跨字段业务规则与财务勾稽校验引擎（Validation Engine）。

用于将“AI 概率提取”与“确定性业务规则兜底”结合，实时检测：
1. math_sum: 多字段求和勾稽（如 amount_excl_tax + tax_amount == total_amount）
2. table_sum: 多行明细表指定列求和 == 汇总字段（如 sum(line_items.amount) == amount_excl_tax）
3. date_order: 日期先后逻辑（如 delivery_deadline >= effective_date）
4. regex: 字段格式校验（如邮箱、税号正则）
"""

from __future__ import annotations

import re
from datetime import datetime
from typing import Any


def _parse_number(val: Any) -> float | None:
    """容错解析金额/数字字符串（自动剥离货币符号、千分位逗号和空格）。"""
    if val is None or val == "":
        return None
    if isinstance(val, (int, float)):
        return float(val)
    text = str(val).strip()
    if not text:
        return None
    cleaned = re.sub(r"[¥$€£,\s]", "", text)
    # 兼容末尾单位或括号
    match = re.search(r"-?\d+(?:\.\d+)?", cleaned)
    if not match:
        return None
    try:
        return float(match.group(0))
    except ValueError:
        return None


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

        if rule_type == "math_sum":
            left_keys = [str(k) for k in (rule.get("left_keys") or [])]
            right_key = str(rule.get("right_key") or "")
            tolerance = float(rule.get("tolerance", 0.02))
            involved = [k for k in [*left_keys, right_key] if k]

            left_vals = [_parse_number(by_key.get(k, {}).get("value")) for k in left_keys]
            right_val = _parse_number(by_key.get(right_key, {}).get("value"))

            if any(v is None for v in left_vals) or right_val is None:
                continue

            left_sum = round(sum(v for v in left_vals if v is not None), 2)
            right_num = round(right_val, 2)
            delta = round(left_sum - right_num, 2)
            passed = abs(delta) <= tolerance

            expr_left = " + ".join(f"{v:.2f}" for v in left_vals if v is not None)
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
            target_val = _parse_number(by_key.get(target_key, {}).get("value"))
            if not isinstance(rows, list) or len(rows) == 0 or target_val is None:
                continue

            row_nums: list[float] = []
            for row in rows:
                if isinstance(row, dict):
                    num = _parse_number(row.get(column_key))
                    if num is not None:
                        row_nums.append(num)
            if not row_nums:
                continue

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
                    "message_zh": (
                        f"格式校验通过：{val}" if passed else f"格式不符合预期规范：{val}"
                    ),
                    "message_en": (
                        f"Format valid: {val}" if passed else f"Format check failed: {val}"
                    ),
                }
            )

    return results
