"""Phase 0 后端冒烟测试：验证建表、内置模板种子数据与核心 API。"""

from fastapi.testclient import TestClient

from app.main import app


def test_phase0_smoke() -> None:
    with TestClient(app) as client:
        res_health = client.get("/api/health")
        assert res_health.status_code == 200
        health_data = res_health.json()
        assert health_data["status"] == "ok"
        assert health_data["template_count"] >= 3
        assert "openai" in health_data["providers"]
        assert "gemini" in health_data["providers"]
        assert "claude" in health_data["providers"]
        assert "custom" in health_data["providers"]
        assert "demo" in health_data["providers"]

        res_tpl = client.get("/api/templates")
        assert res_tpl.status_code == 200
        templates = res_tpl.json()
        tpl_ids = {t["id"] for t in templates}
        assert {"tpl_invoice_cn", "tpl_contract_cn", "tpl_resume_cn"}.issubset(tpl_ids)

        res_docs = client.get("/api/documents")
        assert res_docs.status_code == 200
        assert isinstance(res_docs.json(), list)

    print("Phase 0 smoke test PASSED!")


if __name__ == "__main__":
    test_phase0_smoke()
