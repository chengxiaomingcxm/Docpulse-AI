"""真实文件上传、重新提取、删除清理与非法输入用例。"""

from __future__ import annotations

from support import client_session, demo_document, page_dir, png_bytes


def test_png_upload_runs_demo_extraction() -> None:
    with client_session() as client:
        res = client.post(
            "/api/documents/upload",
            files={"file": ("test_receipt.png", png_bytes(), "image/png")},
            data={"template_id": "tpl_invoice_cn", "provider": "demo"},
        )
        assert res.status_code == 201, res.text

        doc = res.json()
        try:
            assert doc["page_count"] == 1
            assert doc["extraction"]["total_fields"] == 10
            assert doc["status"] == "reviewing"
            # 真实图片在 demo 模式下不得回填模板示例值、假明细行或伪造坐标
            for field in doc["extraction"]["ai_fields"]:
                assert field["bbox"] is None
                if field["field_type"] == "table":
                    assert field["value"] == []
                else:
                    assert field["value"] == ""
                assert field["confidence"] == 0.0
        finally:
            client.delete(f"/api/documents/{doc['id']}")


def test_real_upload_auto_provider_fails_without_configured_model(monkeypatch) -> None:
    """无可用模型时，真实上传的 auto 模式不得静默回退到 demo 示例值。"""
    from app.config import settings

    monkeypatch.setattr(settings, "openai_api_key", "")
    monkeypatch.setattr(settings, "gemini_api_key", "")
    monkeypatch.setattr(settings, "anthropic_api_key", "")
    monkeypatch.setattr(settings, "custom_llm_api_key", "")
    monkeypatch.setattr(settings, "custom_llm_base_url", "")
    monkeypatch.setattr(settings, "deepseek_api_key", "")

    with client_session() as client:
        res = client.post(
            "/api/documents/upload",
            files={"file": ("real_invoice.png", png_bytes(), "image/png")},
            data={"template_id": "tpl_invoice_cn", "provider": "auto"},
        )
        assert res.status_code == 422
        assert "未配置可用的 AI 提取模型" in res.json()["detail"]


def test_upload_rejects_unsupported_extension() -> None:
    with client_session() as client:
        res = client.post(
            "/api/documents/upload",
            files={"file": ("notes.txt", b"hello", "text/plain")},
            data={"template_id": "tpl_invoice_cn", "provider": "demo"},
        )

        assert res.status_code == 400
        assert "不支持" in res.json()["detail"]


def test_upload_rejects_empty_file() -> None:
    with client_session() as client:
        res = client.post(
            "/api/documents/upload",
            files={"file": ("empty.png", b"", "image/png")},
            data={"template_id": "tpl_invoice_cn", "provider": "demo"},
        )

        assert res.status_code == 400


def test_re_extract_keeps_field_count() -> None:
    with client_session() as client:
        res = client.post(
            "/api/documents/upload",
            files={"file": ("test_receipt.png", png_bytes(), "image/png")},
            data={"template_id": "tpl_invoice_cn", "provider": "demo"},
        )
        doc = res.json()
        try:
            again = client.post(
                f"/api/documents/{doc['id']}/re-extract", json={"provider": "demo"}
            )

            assert again.status_code == 200, again.text
            assert again.json()["extraction"]["total_fields"] == 10
            assert again.json()["extraction"]["modified_fields_count"] == 0
        finally:
            client.delete(f"/api/documents/{doc['id']}")


def test_delete_removes_rendered_pages() -> None:
    with client_session() as client, demo_document(client, "contract") as doc:
        document_id = doc["id"]
        assert page_dir(document_id).exists()

        res = client.delete(f"/api/documents/{document_id}")

        assert res.status_code == 204
        assert not page_dir(document_id).exists()


def test_delete_unknown_document_returns_404() -> None:
    with client_session() as client:
        assert client.delete("/api/documents/doc_missing").status_code == 404
