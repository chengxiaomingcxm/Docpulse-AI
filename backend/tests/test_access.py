"""Account isolation covers API resources and the page images shown in review."""
from support import png_bytes


def test_accounts_cannot_read_each_others_documents(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from app import access
    from app.main import app

    a, b = ("alice", "a" * 32), ("bob", "b" * 32)
    monkeypatch.setattr(access, "STORAGE_DIR", tmp_path)
    monkeypatch.setattr(access.settings, "docpulse_users", dict([a, b]))
    with TestClient(app) as client:
        assert client.get("/api/documents").status_code == 401
        assert client.get("/api/documents", auth=("alice", b[1])).status_code == 401
        response = client.post("/api/documents/upload", auth=a,
                               files={"file": ("input.png", png_bytes(), "image/png")},
                               data={"template_id": "tpl_invoice_cn", "provider": "demo"})
        assert response.status_code == 201, response.text
        uid = response.json()["id"]
        url = f"/api/documents/{uid}"
        page = f"/static/pages/{uid}/page_1.png"
        try:
            assert (tmp_path / "account_alice" / "uploads" / f"{uid}.png").is_file()
            assert (tmp_path / "account_alice" / "pages" / uid / "page_1.png").is_file()
            assert not (tmp_path / "account_bob" / "pages" / uid).exists()
            assert client.get(page, auth=a).status_code == 200
            assert client.get(page, auth=b).status_code == 404
            assert client.get(url, auth=b).status_code == 404
            assert client.delete(url, auth=b).status_code == 404
            assert client.get(url, auth=a).status_code == 200
            assert uid not in client.get("/api/documents", auth=b).text
        finally:
            client.delete(url, auth=a)


def test_account_migration_and_background_render(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient
    from app import access
    from app.main import app
    from app.database import SessionLocal
    from app.models import Document

    auth = ("ship", "s" * 32)
    monkeypatch.setattr(access, "STORAGE_DIR", tmp_path)
    monkeypatch.setattr(access.settings, "docpulse_users", dict([auth]))
    folder = tmp_path / "account_ship"
    with TestClient(app) as client:
        res = client.post("/api/documents/upload-async", auth=auth,
                          files={"file": ("scan.png", png_bytes(), "image/png")},
                          data={"template_id": "tpl_bill_of_lading", "provider": "demo"})
        uid = res.json()["document_id"]
        assert (folder / "pages" / uid / "page_1.png").exists()
        for kind, filename in [("pages", uid), ("uploads", uid + ".png")]:
            (tmp_path / kind).mkdir()
            (folder / kind / filename).rename(tmp_path / kind / filename)
        with SessionLocal(bind=app.state.account_engines["ship"]) as db:
            db.get(Document, uid).file_path = str(tmp_path / "uploads" / (uid + ".png"))
            db.commit()
    with TestClient(app) as client:
        assert client.get(f"/static/pages/{uid}/page_1.png", auth=auth).status_code == 200
        assert (folder / "uploads" / (uid + ".png")).exists()
        assert not (tmp_path / "pages" / uid).exists()
        assert client.delete(f"/api/documents/{uid}", auth=auth).is_success
        assert not (folder / "pages" / uid).exists()

def test_railway_visitors_are_isolated(monkeypatch):
    from fastapi.testclient import TestClient
    from app import access
    from app.main import app

    monkeypatch.setattr(access, "PUBLIC_DEMO", True)
    base = "https://custom-demo.example.com"
    with TestClient(app, base_url=base) as client:
        health = client.get("/api/health").json()
        assert health["template_count"] == 4
        assert health["public_demo"] is True
        # 跨源写操作应被拦截为 403
        blocked = client.post("/api/documents/upload-async", headers={"Origin": "https://evil.example.com"},
                              files={"file": ("scan.png", png_bytes(), "image/png")},
                              data={"template_id": "tpl_bill_of_lading", "provider": "demo"})
        assert blocked.status_code == 403
        # 同源写操作允许通过，无需硬编码特定 Railway 域名
        result = client.post("/api/documents/upload-async", headers={"Origin": base},
                             files={"file": ("scan.png", png_bytes(), "image/png")},
                             data={"template_id": "tpl_bill_of_lading", "provider": "demo"})
        assert result.status_code == 202
        path = "/api/documents/" + result.json()["document_id"]
        assert client.get(path).json()["status"] == "reviewing"
        client.cookies.clear()
        assert client.get(path).status_code == 404
        assert client.get("/api/documents").json() == []


def test_public_demo_accepts_https_behind_reverse_proxy(monkeypatch):
    from fastapi.testclient import TestClient
    from app import access
    from app.main import app

    monkeypatch.setattr(access, "PUBLIC_DEMO", True)
    # 模拟容器内收到反向代理转发的 http 请求 + X-Forwarded-Proto: https + 自定义域名
    with TestClient(app, base_url="http://docpulse.custom.dev") as client:
        ok = client.post(
            "/api/documents/upload-async",
            headers={
                "Origin": "https://docpulse.custom.dev",
                "X-Forwarded-Proto": "https",
            },
            files={"file": ("scan.png", png_bytes(), "image/png")},
            data={"template_id": "tpl_bill_of_lading", "provider": "demo"},
        )
        assert ok.status_code == 202

        blocked = client.post(
            "/api/documents/upload-async",
            headers={
                "Origin": "https://evil.example.com",
                "X-Forwarded-Proto": "https",
            },
            files={"file": ("scan.png", png_bytes(), "image/png")},
            data={"template_id": "tpl_bill_of_lading", "provider": "demo"},
        )
        assert blocked.status_code == 403
