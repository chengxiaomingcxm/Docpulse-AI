"""Phase 5 后端测试：ROI 看板统计、模板/引擎分布与高频 Diff 纠错洞察。"""

from fastapi.testclient import TestClient

from app.main import app


def test_phase5_analytics() -> None:
    created_ids: list[str] = []
    with TestClient(app) as client:
        try:
            d1 = client.post("/api/documents/demo/invoice?provider=demo&lang=zh").json()
            d2 = client.post("/api/documents/demo/contract?provider=demo&lang=zh").json()
            created_ids.extend([d1["id"], d2["id"]])

            # 修正 d1 的 tax_amount 并审核通过 + 模拟推送 1 次 Webhook
            patch_fields = [
                {
                    "key": f["key"],
                    "value": "768.00" if f["key"] == "tax_amount" else f["value"],
                    "reviewed": True,
                }
                for f in d1["extraction"]["reviewed_fields"]
            ]
            client.patch(
                f"/api/documents/{d1['id']}/review",
                json={"fields": patch_fields, "action": "approve", "reviewer_note": "ok"},
            )
            client.post(
                "/api/exports/webhook",
                json={
                    "document_id": d1["id"],
                    "target_url": "mock://erp.test/ingest",
                    "simulate": True,
                },
            )

            res = client.get("/api/analytics/overview?lang=zh")
            assert res.status_code == 200, res.text
            data = res.json()
            assert data["total_documents"] >= 2
            assert data["approved_documents"] >= 1
            assert data["total_pages"] >= 3
            assert data["total_human_edits"] >= 1
            assert data["estimated_minutes_saved"] > 0
            assert data["webhook_deliveries_success"] >= 1
            assert len(data["by_template"]) >= 2
            assert len(data["by_provider"]) >= 1
            assert any(f["field_key"] == "tax_amount" for f in data["top_edited_fields"])
            print(
                f"  [OK] Analytics overview: docs={data['total_documents']}, "
                f"acc={data['avg_accuracy_pct']}%, saved={data['estimated_minutes_saved']}min, "
                f"top_edited={data['top_edited_fields'][0]['field_key']}"
            )
        finally:
            for doc_id in created_ids:
                client.delete(f"/api/documents/{doc_id}")

    print("Phase 5 analytics test PASSED!")


if __name__ == "__main__":
    test_phase5_analytics()
