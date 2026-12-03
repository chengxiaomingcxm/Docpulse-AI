"""Phase 7 商业增强功能验收测试：
1. 前端临时 BYOK 请求头透传与路由优先级
2. 多行明细表（Line Items）提取、行级 BBox 定位、人工编辑增删行与 Excel 3 Sheet 导出
3. 跨字段确定性业务规则与财务勾稽校验（异常告警 -> 修正后瞬间通过）
4. 自动单据分类与模板路由（Auto-Classify & Route: template_id="auto"）
"""

from io import BytesIO
from fastapi.testclient import TestClient
from openpyxl import load_workbook

from app.main import app
from app.services.demo_samples import ensure_demo_sample_pdf
from app.services.extractor import resolve_provider
from app.services.pdf_parser import ParsedDocument
from app.services.runtime_byok import RuntimeBYOK


def test_phase7_pro_features() -> None:
    created_ids: list[str] = []

    # 1. 验证运行时 BYOK 路由优先级（无需落库或修改 env）
    dummy_parsed = ParsedDocument(
        page_count=1,
        pages_meta=[],
        page_image_paths=[],
        lines=[],
        full_text_by_page={1: "sample"},
        has_text_layer=True,
    )
    byok = RuntimeBYOK(provider="openai", api_key="sk-test-ephemeral-key")
    assert resolve_provider("auto", dummy_parsed, runtime_byok=byok) == "openai"
    assert resolve_provider("demo", dummy_parsed, runtime_byok=byok) == "demo"
    print("  [OK] Runtime BYOK routing priority verified")

    with TestClient(app) as client:
        try:
            # 2. 验证发票多行明细表（Line Items）+ 财务勾稽校验（先告警，修正后全通过）
            r_inv = client.post("/api/documents/demo/invoice?provider=demo&lang=en")
            assert r_inv.status_code == 201, r_inv.text
            inv_doc = r_inv.json()
            created_ids.append(inv_doc["id"])

            fields = inv_doc["extraction"]["reviewed_fields"]
            fields_map = {f["key"]: f for f in fields}
            assert "line_items" in fields_map
            line_items = fields_map["line_items"]["value"]
            assert isinstance(line_items, list) and len(line_items) == 3
            assert all(row.get("_bbox") is not None for row in line_items), "Every line item should be grounded with _bbox"

            # 初始状态：tax_amount=1084.00，财务勾稽应失败（差额 +60.00），明细合计应通过
            v_map = {v["rule_id"]: v for v in inv_doc["validation_results"]}
            assert v_map["invoice_math_total"]["passed"] is False
            assert v_map["invoice_math_total"]["delta"] == "+60.00"
            assert v_map["invoice_line_items_sum"]["passed"] is True
            print("  [OK] Invoice Line Items (3 rows grounded) & initial math mismatch (+60.00) verified")

            # 人工修正 tax_amount=1024.00，验证财务勾稽立即变绿通过
            patch_fields = [
                {
                    "key": f["key"],
                    "value": "1024.00" if f["key"] == "tax_amount" else f["value"],
                    "reviewed": True,
                }
                for f in fields
            ]
            r_fixed = client.patch(
                f"/api/documents/{inv_doc['id']}/review",
                json={"fields": patch_fields, "action": "save_draft", "reviewer_note": "Fixed tax"},
            )
            assert r_fixed.status_code == 200, r_fixed.text
            v_fixed = {v["rule_id"]: v for v in r_fixed.json()["validation_results"]}
            assert v_fixed["invoice_math_total"]["passed"] is True
            assert v_fixed["invoice_line_items_sum"]["passed"] is True
            print("  [OK] Math cross-check turned GREEN after human fix")

            # 导出 Excel 验证 3 个 Sheet 及 Line_Items 明细行
            r_xlsx = client.post(
                "/api/exports/download",
                json={"document_ids": [inv_doc["id"]], "format": "xlsx", "include_audit": True},
            )
            assert r_xlsx.status_code == 200
            wb = load_workbook(BytesIO(r_xlsx.content))
            assert "Line_Items" in wb.sheetnames
            assert wb["Line_Items"].max_row == 4  # 表头 + 3 行明细
            print("  [OK] Multi-sheet Excel Line_Items export verified")

            # 3. 验证自动单据类型识别与模板路由（Auto-Classify: template_id="auto"）
            for sample_key, expected_tpl in [
                ("invoice", "tpl_invoice_cn"),
                ("contract", "tpl_contract_cn"),
                ("resume", "tpl_resume_cn"),
            ]:
                pdf_path = ensure_demo_sample_pdf(sample_key, lang="en")
                with open(pdf_path, "rb") as fp:
                    r_up = client.post(
                        "/api/documents/upload",
                        data={"template_id": "auto", "provider": "demo"},
                        files={"file": (pdf_path.name, fp, "application/pdf")},
                    )
                assert r_up.status_code == 201, f"Auto-classify upload failed for {sample_key}: {r_up.text}"
                up_doc = r_up.json()
                created_ids.append(up_doc["id"])
                assert up_doc["auto_classified"] is True
                assert up_doc["template_id"] == expected_tpl, (
                    f"Expected {expected_tpl} for {sample_key}, got {up_doc['template_id']}"
                )
                assert (up_doc["classification_confidence"] or 0) >= 0.70
                print(
                    f"  [OK] Auto-Classify {sample_key} -> {up_doc['template_id']} "
                    f"({int((up_doc['classification_confidence'] or 0) * 100)}%, {up_doc['classification_reason']})"
                )

            # 4. 验证异步分步上传 (/upload-async + /status)
            inv_pdf = ensure_demo_sample_pdf("invoice", lang="en")
            with open(inv_pdf, "rb") as fp:
                r_async = client.post(
                    "/api/documents/upload-async",
                    data={"template_id": "auto", "provider": "demo"},
                    files={"file": (inv_pdf.name, fp, "application/pdf")},
                )
            assert r_async.status_code == 202, r_async.text
            async_doc_id = r_async.json()["document_id"]
            created_ids.append(async_doc_id)

            r_st = client.get(f"/api/documents/{async_doc_id}/status")
            assert r_st.status_code == 200, r_st.text
            st_data = r_st.json()
            assert st_data["status"] == "reviewing"
            assert st_data["stage"] == "completed"
            assert st_data["progress"] == 100
            assert st_data["auto_classified"] is True
            print("  [OK] Async upload (/upload-async) & step progress (/status) verified")

            # 5. 验证 Webhook HMAC-SHA256 签名与安全重试（Body / Header 传参，不走 URL Query）
            r_wh = client.post(
                "/api/exports/webhook",
                json={
                    "document_id": inv_doc["id"],
                    "target_url": "mock://erp.test/ingest",
                    "simulate": True,
                    "signing_secret": "whsec_unit_test_secret",
                },
            )
            assert r_wh.status_code == 200, r_wh.text
            wh_log = r_wh.json()
            assert wh_log["success"] is True
            assert wh_log["signature_header"].startswith("t=") and ",v1=" in wh_log["signature_header"]

            r_retry = client.post(
                f"/api/exports/webhook/{wh_log['id']}/retry",
                json={"signing_secret": "whsec_unit_test_secret"},
            )
            assert r_retry.status_code == 200, r_retry.text
            retry_log = r_retry.json()
            assert retry_log["id"] != wh_log["id"]
            assert retry_log["success"] is True
            assert ",v1=" in retry_log["signature_header"]

            # 也验证 Header 方式传递 signing_secret
            r_retry_hdr = client.post(
                f"/api/exports/webhook/{wh_log['id']}/retry",
                headers={"X-DocPulse-Signing-Secret": "whsec_header_secret"},
            )
            assert r_retry_hdr.status_code == 200, r_retry_hdr.text
            print("  [OK] Webhook HMAC-SHA256 signature & Body/Header retry verified")

            # 6. 验证 SSRF 防护（拦截回环、内网、云元数据与 IPv4-mapped IPv6）
            ssrf_urls = [
                "http://127.0.0.1:8000/admin",
                "http://localhost:11434/v1",
                "http://169.254.169.254/latest/meta-data/",
                "http://100.100.100.200/latest/meta-data/",
                "http://10.0.0.1/internal",
                "http://192.168.1.10/erp",
                "http://[::1]:8000/secret",
                "http://[::ffff:169.254.169.254]/latest/meta-data/",
                "http://metadata.google.internal/computeMetadata/v1/",
            ]
            for bad_url in ssrf_urls:
                # 6a. Webhook target_url SSRF 拦截
                r_bad_wh = client.post(
                    "/api/exports/webhook",
                    json={
                        "document_id": inv_doc["id"],
                        "target_url": bad_url,
                        "simulate": False,
                    },
                )
                assert r_bad_wh.status_code == 400, (
                    f"Expected 400 SSRF block for webhook {bad_url}, got {r_bad_wh.status_code}"
                )

                # 6b. X-BYOK-Base-Url SSRF 拦截
                r_bad_byok = client.post(
                    "/api/documents/demo/invoice?provider=demo",
                    headers={
                        "X-BYOK-Provider": "custom",
                        "X-BYOK-Base-Url": bad_url,
                        "X-BYOK-Model": "local-test",
                    },
                )
                assert r_bad_byok.status_code == 400, (
                    f"Expected 400 SSRF block for BYOK {bad_url}, got {r_bad_byok.status_code}"
                )
            print(f"  [OK] SSRF protection blocked all {len(ssrf_urls)} restricted Webhook & BYOK targets")

        finally:
            for doc_id in created_ids:
                client.delete(f"/api/documents/{doc_id}")

    print("Phase 7 Pro Features test PASSED!")


if __name__ == "__main__":
    test_phase7_pro_features()
