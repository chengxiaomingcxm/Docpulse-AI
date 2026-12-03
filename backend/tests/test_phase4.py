"""Phase 4 端到端测试：自定义模板 CRUD、Excel/CSV/JSON 批量导出与 Webhook 推送集成。"""

from io import BytesIO

from fastapi.testclient import TestClient
from openpyxl import load_workbook

from app.main import app


def test_phase4_templates_exports_webhook() -> None:
    created_doc_ids: list[str] = []
    created_tpl_id: str | None = None

    with TestClient(app) as client:
        try:
            # 1. 测试新建自定义模板（物流运单）
            r_tpl = client.post(
                "/api/templates",
                json={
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
                },
            )
            assert r_tpl.status_code == 201, r_tpl.text
            created_tpl_id = r_tpl.json()["id"]

            # 2. 创建 2 份文档并给第 1 份提交一条人工 Diff
            d1 = client.post("/api/documents/demo/invoice?provider=demo&lang=zh").json()
            d2 = client.post("/api/documents/demo/resume?provider=demo&lang=en").json()
            created_doc_ids.extend([d1["id"], d2["id"]])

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
                json={"fields": patch_fields, "action": "approve", "reviewer_note": "核对无误"},
            )

            # 3. 批量导出 Excel (.xlsx) 并校验双工作表内容
            r_xlsx = client.post(
                "/api/exports/download",
                json={"document_ids": created_doc_ids, "format": "xlsx", "include_audit": True},
            )
            assert r_xlsx.status_code == 200
            wb = load_workbook(BytesIO(r_xlsx.content))
            assert wb.sheetnames == ["Extracted_Data", "Diff_Audit_Trail", "Line_Items"]
            assert wb["Extracted_Data"].max_row == 3  # 1 表头 + 2 文档
            assert wb["Diff_Audit_Trail"].max_row == 2  # 1 表头 + 1 Diff
            assert wb["Line_Items"].max_row == 4  # 1 表头 + 3 发票明细行
            print("  [OK] Excel export verified (3 sheets: data + Diff audit + Line_Items)")

            # 4. 导出 CSV 与 JSON
            r_csv = client.post(
                "/api/exports/download",
                json={"document_ids": created_doc_ids, "format": "csv"},
            )
            assert r_csv.status_code == 200
            assert r_csv.content.startswith(b"\xef\xbb\xbf")  # UTF-8 BOM

            r_json = client.post(
                "/api/exports/download",
                json={"document_ids": created_doc_ids, "format": "json"},
            )
            assert r_json.status_code == 200
            assert r_json.json()["count"] == 2
            print("  [OK] CSV (UTF-8 BOM) & JSON export verified")

            # 5. Webhook 预览、模拟推送与日志查询
            r_prev = client.get(f"/api/exports/webhook-preview/{d1['id']}")
            assert r_prev.status_code == 200
            assert r_prev.json()["event"] == "document.extraction.ready"

            r_push = client.post(
                "/api/exports/webhook",
                json={
                    "document_id": d1["id"],
                    "target_url": "mock://erp.enterprise.local/api/v1/documents",
                    "simulate": True,
                },
            )
            assert r_push.status_code == 200
            push_log = r_push.json()
            assert push_log["success"] is True
            assert push_log["status_code"] == 200

            r_logs = client.get(f"/api/exports/webhook-logs?document_id={d1['id']}")
            assert r_logs.status_code == 200
            assert len(r_logs.json()) >= 1
            print("  [OK] Webhook preview, simulated push & logs verified")

        finally:
            for doc_id in created_doc_ids:
                client.delete(f"/api/documents/{doc_id}")
            if created_tpl_id:
                del_tpl = client.delete(f"/api/templates/{created_tpl_id}")
                assert del_tpl.status_code == 204

    print("Phase 4 backend test PASSED!")


if __name__ == "__main__":
    test_phase4_templates_exports_webhook()
