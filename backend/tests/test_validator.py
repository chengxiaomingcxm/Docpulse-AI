"""金额解析与业务规则勾稽校验器的回归测试（同时兼容 pytest 与零依赖离线运行器 run_all.py）。"""

from __future__ import annotations

import math

from app.services.validator import evaluate_validation_rules, parse_amount


def _field(key: str, value, label: str | None = None) -> dict:
    return {
        "key": key,
        "label": label or key,
        "field_type": "table" if isinstance(value, list) else "currency",
        "value": value,
    }


TABLE_SUM_RULE = {
    "id": "line_items_sum",
    "type": "table_sum",
    "name_zh": "明细汇总勾稽",
    "name_en": "Line items sum",
    "table_key": "line_items",
    "column_key": "amount",
    "target_key": "subtotal",
}

MATH_SUM_RULE = {
    "id": "invoice_math_total",
    "type": "math_sum",
    "name_zh": "价税合计勾稽",
    "name_en": "Invoice math",
    "left_keys": ["subtotal", "tax_amount"],
    "right_key": "total_amount",
}


def test_parse_amount_valid_formats() -> None:
    cases = [
        ("100.00", 100.0),
        ("¥1,234.56", 1234.56),
        ("$1,234,567.89", 1234567.89),
        ("(20.00)", -20.0),
        ("¥(20.00)", -20.0),
        ("($1,234.56)", -1234.56),
        ("（1.234,56）", -1234.56),
        ("1.234,56", 1234.56),
        ("1.234.567,89", 1234567.89),
        ("20,50", 20.5),
        ("1,000", 1000.0),
        ("-35.25", -35.25),
        ("−35.25", -35.25),
        ("1 234.56 USD", 1234.56),
        (0, 0.0),
        (-12.5, -12.5),
    ]
    for raw, expected in cases:
        status, value = parse_amount(raw)
        assert status == "ok", f"expected ok for {raw!r}, got {status}"
        assert value is not None and math.isclose(value, expected, abs_tol=1e-6), (
            f"for {raw!r}: expected {expected}, got {value}"
        )


def test_parse_amount_detects_missing_values() -> None:
    for raw in (None, "", "   "):
        status, value = parse_amount(raw)
        assert status == "missing", f"expected missing for {raw!r}, got {status}"
        assert value is None


def test_parse_amount_rejects_invalid_formats() -> None:
    for raw in (
        "待确认",
        "N/A",
        "(20.00",
        "(-20.00)",
        "1,23,45",
        "100.00 待定",
        "12,3456",
        True,
    ):
        status, value = parse_amount(raw)
        assert status == "invalid", f"expected invalid for {raw!r}, got {status}"
        assert value is None


def test_parse_amount_honours_explicit_number_format() -> None:
    assert parse_amount("1.234", number_format="eu") == ("ok", 1234.0)
    assert parse_amount("1.234", number_format="us") == ("ok", 1.234)
    assert parse_amount("1.234,56", number_format="us") == ("invalid", None)
    assert parse_amount("1,234.56", number_format="eu") == ("invalid", None)


def test_table_sum_missing_line_item_amount_does_not_false_pass() -> None:
    """核心回归：第一行 100.00，第二行留空，小计 100.00 必须判定失败并定位到第 2 行。"""
    fields = [
        _field("line_items", [{"amount": "100.00"}, {"amount": ""}], "费用明细"),
        _field("subtotal", "100.00", "小计"),
    ]
    results = evaluate_validation_rules([TABLE_SUM_RULE], fields)
    assert len(results) == 1
    res = results[0]
    assert res["passed"] is False
    assert res["issue_code"] == "missing_value"
    assert "第 2 行" in res["message_zh"]
    assert "row 2" in res["message_en"]
    assert res["row_issues"] == [
        {"row_index": 2, "column_key": "amount", "reason": "missing", "raw_value": ""}
    ]


def test_table_sum_invalid_line_item_amount_does_not_false_pass() -> None:
    """核心回归：第二行填「待确认」，小计 100.00 必须判定格式无效并定位到第 2 行。"""
    fields = [
        _field("line_items", [{"amount": "100.00"}, {"amount": "待确认"}], "费用明细"),
        _field("subtotal", "100.00", "小计"),
    ]
    results = evaluate_validation_rules([TABLE_SUM_RULE], fields)
    assert len(results) == 1
    res = results[0]
    assert res["passed"] is False
    assert res["issue_code"] == "invalid_format"
    assert "第 2 行" in res["message_zh"]
    assert "待确认" in res["message_zh"]
    assert res["row_issues"] == [
        {"row_index": 2, "column_key": "amount", "reason": "invalid", "raw_value": "待确认"}
    ]


def test_table_sum_supports_credit_note_parentheses_and_eu_format() -> None:
    fields = [
        _field("line_items", [{"amount": "1.234,56"}, {"amount": "(20,00)"}], "费用明细"),
        _field("subtotal", "1.214,56", "小计"),
    ]
    results = evaluate_validation_rules([TABLE_SUM_RULE], fields)
    assert len(results) == 1
    assert results[0]["passed"] is True


def test_table_sum_mismatch_reports_issue_code_and_delta() -> None:
    fields = [
        _field("line_items", [{"amount": "100.00"}, {"amount": "20.00"}], "费用明细"),
        _field("subtotal", "100.00", "小计"),
    ]
    results = evaluate_validation_rules([TABLE_SUM_RULE], fields)
    assert results[0]["passed"] is False
    assert results[0]["issue_code"] == "sum_mismatch"
    assert results[0]["delta"] == "+20.00"


def test_math_sum_invalid_component_fails_instead_of_skipping() -> None:
    fields = [
        _field("subtotal", "待确认", "不含税金额"),
        _field("tax_amount", "240.00", "税额"),
        _field("total_amount", "1240.00", "价税合计"),
    ]
    results = evaluate_validation_rules([MATH_SUM_RULE], fields)
    assert len(results) == 1
    assert results[0]["passed"] is False
    assert results[0]["issue_code"] == "invalid_format"
    assert "不含税金额" in results[0]["message_zh"]


def test_math_sum_missing_component_fails_when_other_fields_present() -> None:
    fields = [
        _field("subtotal", "", "不含税金额"),
        _field("tax_amount", "240.00", "税额"),
        _field("total_amount", "1240.00", "价税合计"),
    ]
    results = evaluate_validation_rules([MATH_SUM_RULE], fields)
    assert len(results) == 1
    assert results[0]["passed"] is False
    assert results[0]["issue_code"] == "missing_value"


def test_math_sum_all_missing_fields_skip_rule() -> None:
    fields = [
        _field("subtotal", ""),
        _field("tax_amount", ""),
        _field("total_amount", ""),
    ]
    assert evaluate_validation_rules([MATH_SUM_RULE], fields) == []


def test_math_sum_handles_parentheses_negative_red_invoice() -> None:
    fields = [
        _field("subtotal", "(1,000.00)"),
        _field("tax_amount", "(60.00)"),
        _field("total_amount", "(1,060.00)"),
    ]
    results = evaluate_validation_rules([MATH_SUM_RULE], fields)
    assert len(results) == 1
    assert results[0]["passed"] is True
