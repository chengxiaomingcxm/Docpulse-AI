"""商业增强能力：行级 BBox、财务勾稽、自动分类、异步进度、BYOK 路由与 HMAC 签名。"""

from __future__ import annotations

from support import (
    client_session,
    demo_document,
    review_payload,
    uploaded_sample,
    validation_map,
)

SSRF_TARGETS = [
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


def _empty_parsed_document():
    from app.services.pdf_parser import ParsedDocument

    return ParsedDocument(
        page_count=1,
        pages_meta=[],
        page_image_paths=[],
        lines=[],
        full_text_by_page={1: "sample"},
        has_text_layer=True,
    )


def test_runtime_byok_overrides_auto_routing() -> None:
    from app.services.extractor import resolve_provider
    from app.services.runtime_byok import RuntimeBYOK

    byok = RuntimeBYOK(provider="openai", api_key="sk-test-ephemeral-key")

    assert resolve_provider("auto", _empty_parsed_document(), runtime_byok=byok) == "openai"


def test_runtime_byok_keeps_explicit_provider() -> None:
    from app.services.extractor import resolve_provider
    from app.services.runtime_byok import RuntimeBYOK

    byok = RuntimeBYOK(provider="openai", api_key="sk-test-ephemeral-key")

    assert resolve_provider("demo", _empty_parsed_document(), runtime_byok=byok) == "demo"


def test_invoice_line_items_are_grounded() -> None:
    with client_session() as client, demo_document(client, "invoice", lang="en") as doc:
        raw = next(
            field for field in doc["extraction"]["reviewed_fields"] if field["key"] == "line_items"
        )

        rows = raw["value"]
        assert isinstance(rows, list)
        assert len(rows) == 3
        assert all(row.get("_bbox") is not None for row in rows)


def test_invoice_math_fails_then_passes_after_human_fix() -> None:
    with client_session() as client, demo_document(client, "invoice", lang="en") as doc:
        before = validation_map(doc)
        assert before["invoice_math_total"]["passed"] is False
        assert before["invoice_math_total"]["delta"] == "+60.00"
        assert before["invoice_line_items_sum"]["passed"] is True

        fixed = client.patch(
            f"/api/documents/{doc['id']}/review",
            json=review_payload(doc, {"tax_amount": "1024.00"}),
        ).json()

        after = validation_map(fixed)
        assert after["invoice_math_total"]["passed"] is True
        assert after["invoice_line_items_sum"]["passed"] is True


def test_auto_classify_routes_invoice() -> None:
    with client_session() as client, uploaded_sample(client, "invoice") as doc:
        assert doc["auto_classified"] is True
        assert doc["template_id"] == "tpl_invoice_cn"
        assert (doc["classification_confidence"] or 0) >= 0.70


def test_auto_classify_routes_contract() -> None:
    with client_session() as client, uploaded_sample(client, "contract") as doc:
        assert doc["auto_classified"] is True
        assert doc["template_id"] == "tpl_contract_cn"
        assert (doc["classification_confidence"] or 0) >= 0.70


def test_auto_classify_routes_resume() -> None:
    with client_session() as client, uploaded_sample(client, "resume") as doc:
        assert doc["auto_classified"] is True
        assert doc["template_id"] == "tpl_resume_cn"
        assert (doc["classification_confidence"] or 0) >= 0.70



def test_async_upload_reports_completed_progress() -> None:
    from app.services.demo_samples import ensure_demo_sample_pdf

    pdf_path = ensure_demo_sample_pdf("invoice", lang="en")
    with client_session() as client:
        with open(pdf_path, "rb") as fp:
            res = client.post(
                "/api/documents/upload-async",
                data={"template_id": "auto", "provider": "demo"},
                files={"file": (pdf_path.name, fp, "application/pdf")},
            )
        assert res.status_code == 202, res.text

        document_id = res.json()["document_id"]
        try:
            status = client.get(f"/api/documents/{document_id}/status")

            assert status.status_code == 200
            body = status.json()
            assert body["status"] == "reviewing"
            assert body["stage"] == "completed"
            assert body["progress"] == 100
            assert body["auto_classified"] is True
        finally:
            client.delete(f"/api/documents/{document_id}")


def test_webhook_signature_and_retry_use_supplied_secret() -> None:
    with client_session() as client, demo_document(client, "invoice", lang="en") as doc:
        push = client.post(
            "/api/exports/webhook",
            json={
                "document_id": doc["id"],
                "target_url": "mock://erp.test/ingest",
                "simulate": True,
                "signing_secret": "whsec_unit_test_secret",
            },
        )

        assert push.status_code == 200, push.text
        log = push.json()
        assert log["success"] is True
        assert log["signature_header"].startswith("t=")
        assert ",v1=" in log["signature_header"]

        retry_body = client.post(
            f"/api/exports/webhook/{log['id']}/retry",
            json={"signing_secret": "whsec_body_secret"},
        )
        retry_header = client.post(
            f"/api/exports/webhook/{log['id']}/retry",
            headers={"X-DocPulse-Signing-Secret": "whsec_header_secret"},
        )

        assert retry_body.status_code == 200, retry_body.text
        assert retry_header.status_code == 200, retry_header.text
        assert retry_body.json()["id"] != log["id"]
        # 不同密钥必须产生不同签名，证明密钥确实参与了 HMAC 计算
        assert retry_body.json()["signature_header"] != retry_header.json()["signature_header"]


def test_webhook_blocks_ssrf_targets() -> None:
    with client_session() as client, demo_document(client, "invoice") as doc:
        for target in SSRF_TARGETS:
            res = client.post(
                "/api/exports/webhook",
                json={"document_id": doc["id"], "target_url": target, "simulate": False},
            )

            assert res.status_code == 400, f"未拦截 SSRF 目标 {target}: {res.status_code}"


def test_byok_base_url_blocks_ssrf_targets() -> None:
    with client_session() as client:
        for target in SSRF_TARGETS:
            res = client.post(
                "/api/documents/demo/invoice?provider=demo",
                headers={
                    "X-BYOK-Provider": "custom",
                    "X-BYOK-Base-Url": target,
                    "X-BYOK-Model": "local-test",
                },
            )

            assert res.status_code == 400, f"未拦截 BYOK SSRF 目标 {target}: {res.status_code}"


def test_async_job_progress_is_persisted_to_the_document_row() -> None:
    """进度不能只存在内存字典里：落库后清理终态缓存，避免内存无限增长。"""
    from app.api.documents import _ASYNC_JOB_PROGRESS
    from app.database import SessionLocal
    from app.models import Document
    from app.services.demo_samples import ensure_demo_sample_pdf

    pdf_path = ensure_demo_sample_pdf("invoice", lang="en")
    with client_session() as client:
        with open(pdf_path, "rb") as fp:
            res = client.post(
                "/api/documents/upload-async",
                data={"template_id": "auto", "provider": "demo"},
                files={"file": (pdf_path.name, fp, "application/pdf")},
            )
        document_id = res.json()["document_id"]
        try:
            assert document_id not in _ASYNC_JOB_PROGRESS
            with SessionLocal() as db:
                row = db.get(Document, document_id)

                assert row is not None
                assert row.job_stage == "completed"
                assert row.job_progress == 100
        finally:
            client.delete(f"/api/documents/{document_id}")


def test_async_status_falls_back_to_db_when_memory_cache_is_cleared() -> None:
    """多 worker 或进程重启清空内存缓存时，/status 仍能从数据库读取权威中间进度。"""
    from app.api.documents import _ASYNC_JOB_PROGRESS
    from app.database import SessionLocal
    from app.models import Document

    with client_session() as client, demo_document(client, "invoice", lang="en") as doc:
        document_id = doc["id"]
        with SessionLocal() as db:
            row = db.get(Document, document_id)
            assert row is not None
            row.status = "processing"
            row.job_stage = "extracting"
            row.job_progress = 72
            db.commit()

        _ASYNC_JOB_PROGRESS.clear()
        status = client.get(f"/api/documents/{document_id}/status")

        assert status.status_code == 200
        body = status.json()
        assert body["status"] == "processing"
        assert body["stage"] == "extracting"
        assert body["progress"] == 72
