"""Excel / CSV / JSON 导出与 Webhook 推送集成用例。"""

from __future__ import annotations

from contextlib import contextmanager
from io import BytesIO
from typing import Any, Iterator

from openpyxl import load_workbook

from support import client_session, demo_document, review_payload


@contextmanager
def prepared_pair(client) -> Iterator[tuple[dict[str, Any], dict[str, Any]]]:
    """准备一份已审核（含 1 条人工 Diff）的发票 + 一份英文简历。"""
    with (
        demo_document(client, "invoice") as invoice,
        demo_document(client, "resume", lang="en") as resume,
    ):
        client.patch(
            f"/api/documents/{invoice['id']}/review",
            json=review_payload(invoice, {"tax_amount": "768.00"}, action="approve", note="核对无误"),
        )
        yield invoice, resume


def test_export_blocks_unapproved_documents_by_default() -> None:
    """默认正式导出禁止混入未批准文档，防止草稿误交付。"""
    with client_session() as client, prepared_pair(client) as (invoice, resume):
        res = client.post(
            "/api/exports/download",
            json={"document_ids": [invoice["id"], resume["id"]], "format": "xlsx"},
        )

        assert res.status_code == 409
        assert "尚未批准" in res.json()["detail"]


def test_approved_only_xlsx_export_marks_approved_scope() -> None:
    with client_session() as client, prepared_pair(client) as (invoice, _resume):
        res = client.post(
            "/api/exports/download",
            json={"document_ids": [invoice["id"]], "format": "xlsx"},
        )

        assert res.status_code == 200
        assert res.headers.get("X-DocPulse-Export-Scope") == "approved"
        assert "docpulse_approved_export_" in (res.headers.get("Content-Disposition") or "")
        workbook = load_workbook(BytesIO(res.content))
        assert workbook.sheetnames == ["Extracted_Data", "Diff_Audit_Trail", "Line_Items"]
        assert workbook["Extracted_Data"].max_row == 2
        assert workbook["Extracted_Data"]["E2"].value == "Approved"


def test_xlsx_export_contains_three_sheets() -> None:
    with client_session() as client, prepared_pair(client) as (invoice, resume):
        res = client.post(
            "/api/exports/download",
            json={
                "document_ids": [invoice["id"], resume["id"]],
                "format": "xlsx",
                "allow_draft": True,
            },
        )

        assert res.status_code == 200
        assert res.headers.get("X-DocPulse-Export-Scope") == "draft"
        assert "docpulse_draft_export_" in (res.headers.get("Content-Disposition") or "")
        workbook = load_workbook(BytesIO(res.content))
        assert workbook.sheetnames == ["Extracted_Data", "Diff_Audit_Trail", "Line_Items"]
        assert workbook["Extracted_Data"].max_row == 3  # 1 表头 + 2 文档
        assert workbook["Diff_Audit_Trail"].max_row == 2  # 1 表头 + 1 条 Diff
        assert workbook["Line_Items"].max_row == 4  # 1 表头 + 3 行发票明细


def test_csv_export_is_utf8_bom_encoded() -> None:
    with client_session() as client, prepared_pair(client) as (invoice, resume):
        res = client.post(
            "/api/exports/download",
            json={
                "document_ids": [invoice["id"], resume["id"]],
                "format": "csv",
                "allow_draft": True,
            },
        )

        assert res.status_code == 200
        assert res.content.startswith(b"\xef\xbb\xbf")


def test_json_export_reports_document_count() -> None:
    with client_session() as client, prepared_pair(client) as (invoice, resume):
        res = client.post(
            "/api/exports/download",
            json={
                "document_ids": [invoice["id"], resume["id"]],
                "format": "json",
                "allow_draft": True,
            },
        )

        assert res.status_code == 200
        body = res.json()
        assert body["count"] == 2
        assert body["export_scope"] == "draft"
        assert body["contains_unapproved_drafts"] is True
        assert len(body["documents"]) == 2


def test_export_rejects_empty_document_list() -> None:
    with client_session() as client:
        res = client.post("/api/exports/download", json={"document_ids": [], "format": "json"})

        assert res.status_code == 422


def test_export_unknown_documents_returns_404() -> None:
    with client_session() as client:
        res = client.post(
            "/api/exports/download",
            json={"document_ids": ["doc_missing"], "format": "json"},
        )

        assert res.status_code == 404


def test_webhook_preview_uses_standard_event_name() -> None:
    with client_session() as client, prepared_pair(client) as (invoice, _resume):
        res = client.get(f"/api/exports/webhook-preview/{invoice['id']}")

        assert res.status_code == 200
        assert res.json()["event"] == "document.extraction.ready"


def test_simulated_webhook_push_is_logged() -> None:
    with client_session() as client, prepared_pair(client) as (invoice, _resume):
        push = client.post(
            "/api/exports/webhook",
            json={
                "document_id": invoice["id"],
                "target_url": "mock://erp.enterprise.local/api/v1/documents",
                "simulate": True,
            },
        )

        assert push.status_code == 200
        log = push.json()
        assert log["success"] is True
        assert log["status_code"] == 200

        logs = client.get(f"/api/exports/webhook-logs?document_id={invoice['id']}")

        assert logs.status_code == 200
        assert any(item["id"] == log["id"] for item in logs.json())
