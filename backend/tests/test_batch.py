from unittest.mock import patch
from importlib import import_module
from support import app, TestClient, png_bytes
from app import access
from app.services.gemini import gemini_client, request_counter


def test_expired_session_and_batch_replay():
    with patch.object(access, "PUBLIC_DEMO", True), TestClient(app, base_url="https://testserver") as c:
        c.cookies.set("__Host-docpulse", "expired")
        for _ in range(3):
            response = c.get("/api/templates")
            assert response.status_code == 409 and "set-cookie" not in response.headers
        assert c.get("/api/documents/session/start").headers.get("set-cookie")
        url = "/api/documents/batch/" + "a"*32
        files = [("files", (f"{i}.png", png_bytes(), "image/png")) for i in range(5)]
        data = {"template_id": "tpl_bill_of_lading", "provider": "demo"}
        assert c.post(url, files=files+[("files", ("bad.txt", b"x"))], data=data).status_code == 400
        assert c.get("/api/documents").json() == []
        assert c.post(url, files=files, data=data).status_code == 202
        rows = c.get(url+"/progress").json()
        assert [r["filename"] for r in rows] == [f"{i}.png" for i in range(5)]
        assert all(r["starts"] == 1 and r["stage"] == "completed" for r in rows)
        assert c.post(url, files=files, data=data).status_code == 202
        assert c.get(url+"/progress").json() == rows
        assert len(c.get("/api/documents").json()) == 5
        c.cookies.clear()
        assert c.get(url+"/progress").status_code == 404


def test_gemini_http_counter_includes_sdk_retries():
    calls = []
    token = request_counter.set(lambda: calls.append(1))
    try:
        with gemini_client("test") as client:
            transport = client._api_client._httpx_client
            http = import_module("httpx2" if "httpx2" in type(transport).__name__.lower() else "httpx")
            with patch.object(transport, "_transport_for_url", return_value=http.MockTransport(
                lambda req: http.Response(503, json={"error": {"message": "busy"}})
                if len(calls) == 1 else http.Response(200, json={"candidates": []})
            )), patch("time.sleep"):
                client.models.generate_content(model="gemini-test", contents="test")
        assert len(calls) == 2
    finally:
        request_counter.reset(token)
