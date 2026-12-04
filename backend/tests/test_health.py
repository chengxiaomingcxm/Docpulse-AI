"""健康检查、内置模板种子与列表接口的冒烟用例。"""

from __future__ import annotations

from support import client_session


def test_health_reports_ok_and_seeded_templates() -> None:
    with client_session() as client:
        res = client.get("/api/health")

        assert res.status_code == 200
        body = res.json()
        assert body["status"] == "ok"
        assert body["template_count"] >= 3


def test_health_exposes_every_ai_provider() -> None:
    with client_session() as client:
        providers = client.get("/api/health").json()["providers"]

        assert {"openai", "gemini", "claude", "custom", "demo"} <= set(providers)
        # 每个 provider 都要报告 configured / model / capability 三个字段
        for name, meta in providers.items():
            assert {"configured", "model", "capability"} <= set(meta), name


def test_builtin_templates_are_seeded() -> None:
    with client_session() as client:
        res = client.get("/api/templates")

        assert res.status_code == 200
        template_ids = {item["id"] for item in res.json()}
        assert {"tpl_invoice_cn", "tpl_contract_cn", "tpl_resume_cn"} <= template_ids


def test_documents_list_returns_json_array() -> None:
    with client_session() as client:
        res = client.get("/api/documents")

        assert res.status_code == 200
        assert isinstance(res.json(), list)


def test_demo_catalog_lists_three_business_samples() -> None:
    with client_session() as client:
        res = client.get("/api/documents/demo-catalog")

        assert res.status_code == 200
        assert {item["key"] for item in res.json()} == {"invoice", "contract", "resume"}


def test_unknown_document_returns_404() -> None:
    with client_session() as client:
        res = client.get("/api/documents/doc_does_not_exist")

        assert res.status_code == 404
