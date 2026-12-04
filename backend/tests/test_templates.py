"""自定义提取模板 CRUD 用例。"""

from __future__ import annotations

from typing import Any

from support import client_session

WAYBILL_TEMPLATE: dict[str, Any] = {
    "name": "跨境物流运单",
    "category": "logistics",
    "description": "提取运单号、起运港、目的港、毛重与运费",
    "system_prompt": "提取国际物流运单关键信息",
    "fields_schema": [
        {
            "key": "waybill_no",
            "label": "运单号",
            "field_type": "text",
            "required": True,
            "description": "国际运单编号",
            "example": "AWB-99812031",
        },
        {
            "key": "freight_fee",
            "label": "运费金额",
            "field_type": "currency",
            "required": True,
            "description": "总运费",
            "example": "2450.00",
        },
    ],
}


def _create_template(client) -> str:
    res = client.post("/api/templates", json=WAYBILL_TEMPLATE)
    assert res.status_code == 201, res.text
    return res.json()["id"]


def test_create_template_persists_schema() -> None:
    with client_session() as client:
        template_id = _create_template(client)
        try:
            detail = client.get(f"/api/templates/{template_id}").json()

            assert detail["name"] == "跨境物流运单"
            assert detail["category"] == "logistics"
            assert detail["is_builtin"] is False
            assert [f["key"] for f in detail["fields_schema"]] == ["waybill_no", "freight_fee"]
        finally:
            client.delete(f"/api/templates/{template_id}")


def test_created_template_appears_in_list() -> None:
    with client_session() as client:
        template_id = _create_template(client)
        try:
            ids = {item["id"] for item in client.get("/api/templates").json()}
            assert template_id in ids
        finally:
            client.delete(f"/api/templates/{template_id}")


def test_update_template_changes_name_and_description() -> None:
    with client_session() as client:
        template_id = _create_template(client)
        try:
            res = client.put(
                f"/api/templates/{template_id}",
                json={"name": "跨境运单（海运）", "description": "仅海运场景"},
            )

            assert res.status_code == 200
            detail = res.json()
            assert detail["name"] == "跨境运单（海运）"
            assert detail["description"] == "仅海运场景"
        finally:
            client.delete(f"/api/templates/{template_id}")


def test_delete_template_removes_it() -> None:
    with client_session() as client:
        template_id = _create_template(client)

        assert client.delete(f"/api/templates/{template_id}").status_code == 204
        assert client.get(f"/api/templates/{template_id}").status_code == 404


def test_builtin_template_cannot_be_deleted() -> None:
    with client_session() as client:
        res = client.delete("/api/templates/tpl_invoice_cn")

        assert res.status_code == 400
        assert "内置" in res.json()["detail"]


def test_create_template_requires_at_least_one_field() -> None:
    with client_session() as client:
        res = client.post("/api/templates", json={**WAYBILL_TEMPLATE, "fields_schema": []})

        assert res.status_code == 422
