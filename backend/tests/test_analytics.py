"""ROI 看板统计：文档计数、人工纠错洞察与 Webhook 成功数。"""

from __future__ import annotations

from support import client_session, demo_document, review_payload


def test_overview_counts_documents_and_pages() -> None:
    with (
        client_session() as client,
        demo_document(client, "invoice") as invoice,
        demo_document(client, "contract") as contract,
    ):
        overview = client.get("/api/analytics/overview?lang=zh").json()

        assert invoice["id"]
        assert contract["id"]
        assert overview["total_documents"] >= 2
        assert overview["total_pages"] >= 3
        assert len(overview["by_template"]) >= 2
        assert len(overview["by_provider"]) >= 1


def test_overview_reports_human_edits_and_top_fields() -> None:
    with client_session() as client, demo_document(client, "invoice") as invoice:
        client.patch(
            f"/api/documents/{invoice['id']}/review",
            json=review_payload(invoice, {"tax_amount": "768.00"}, action="approve", note="ok"),
        )

        overview = client.get("/api/analytics/overview?lang=zh").json()

        assert overview["approved_documents"] >= 1
        assert overview["total_human_edits"] >= 1
        assert overview["estimated_minutes_saved"] > 0
        assert any(item["field_key"] == "tax_amount" for item in overview["top_edited_fields"])


def test_overview_counts_successful_webhook_deliveries() -> None:
    with client_session() as client, demo_document(client, "invoice") as invoice:
        client.post(
            "/api/exports/webhook",
            json={
                "document_id": invoice["id"],
                "target_url": "mock://erp.test/ingest",
                "simulate": True,
            },
        )

        overview = client.get("/api/analytics/overview").json()

        assert overview["webhook_deliveries_success"] >= 1


def test_overview_accepts_language_parameter() -> None:
    with client_session() as client:
        for lang in ("zh", "en"):
            res = client.get(f"/api/analytics/overview?lang={lang}")

            assert res.status_code == 200, lang
            assert "avg_accuracy_pct" in res.json()
