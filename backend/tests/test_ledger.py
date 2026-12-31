from types import SimpleNamespace
from openpyxl import load_workbook
from app.services.ledger import build_ledger


def test_ledger():
    def document(bl):
        fields = dict(
            bl_number=bl,
            gross_weight_kg="1.25 MT",
            volume_cbm="20 CBM",
            package_count="1,200",
            package_unit="CTN",
            container_count="2",
        )
        ext = SimpleNamespace(
            reviewed_fields=[dict(key=k, value=v) for k, v in fields.items()],
            low_confidence_count=0,
        )
        return SimpleNamespace(
            template_id="tpl_bill_of_lading", status="reviewing", filename="=1+2", extraction=ext
        )

    docs = [document(str(i)) for i in range(5)]
    wb = load_workbook(build_ledger(docs + [docs[0], document("")], True))
    ws = wb.active
    assert ws["Q2"].data_type == "s"
    assert ws["K2"].value == 1200
    assert ws["J2"].value == 2
    assert ws["M2"].value == 1250
    assert ws["N2"].value == 20
    assert "SUM(M2:M6)" in ws["M7"].value
    assert ws["L8"].value == "CTNS"
    issues = list(wb["复核记录"].values)[1:]
    assert sum("柜号缺失" in row[1] for row in issues) == 5
    assert sum(row[2] == "已排除" for row in issues) == 2


def test_real_units():
    from app.services.ledger import number

    assert number("120 CTNS.", "package_count") == 120
    assert number("2 CONTAINERS", "container_count") == 2
    assert number("12,500 KGS.", "gross_weight_kg") == 12500
    assert number("1.25 TONS", "gross_weight_kg") == 1250
    assert number("28.5 CU.M", "volume_cbm") == 28.5
    assert number("28.5 KG", "volume_cbm") is None


def test_ledger_endpoint_and_failed_retry():
    from io import BytesIO
    from unittest.mock import patch
    from support import client_session, png_bytes, review_payload, delete_document

    with client_session() as client:
        response = client.post(
            "/api/documents/upload",
            data={"provider": "demo", "template_id": "auto"},
            files={"file": ("Bill_of_Lading_001.jpg", png_bytes(), "image/jpeg")},
        )
        assert response.status_code == 201
        doc = response.json()
        doc_id = doc["id"]
        path = "/api/documents/" + doc_id
        try:
            assert doc["template_id"] == "tpl_bill_of_lading"
            payload = review_payload(doc, {"bl_number": "TEST01", "package_count": "120"})
            assert client.patch(path + "/review", json=payload).status_code == 200
            request = {"format": "ledger", "document_ids": [doc_id]}
            assert client.post("/api/exports/download", json=request).status_code == 409
            result = client.post("/api/exports/download", json={**request, "allow_draft": True})
            assert result.headers["X-DocPulse-Export-Scope"] == "draft"
            sheet = load_workbook(BytesIO(result.content)).active
            assert sheet["L2"].value == "未注明单位"
            assert "SUMIFS(" in sheet["K4"].value
            assert sheet["K2"].value == 120
            with patch(
                "app.services.pipeline.extract_document_fields",
                side_effect=ValueError("Authorization: Bearer secretABC key=hiddenKey"),
            ):
                assert (
                    client.post(path + "/re-extract", json={"provider": "demo"}).status_code == 422
                )
            error = client.get(path).json()["error_message"]
            assert "secretABC" not in error and "hiddenKey" not in error
            item = next(d for d in client.get("/api/documents").json() if d["id"] == doc_id)
            assert item["status"] == "failed" and not item["has_results"]
            assert client.patch(path + "/review", json={"action": "approve"}).status_code == 409
            assert client.post(path + "/reset-review").status_code == 409
        finally:
            delete_document(client, doc_id)


def test_bol_checks():
    from app.seed import BUILTIN_TEMPLATES
    from app.services.validator import evaluate_validation_rules
    rules = next(t for t in BUILTIN_TEMPLATES if t["id"] == "tpl_bill_of_lading")["validation_rules"]
    fields = dict(bl_number=" ", package_count="45 CTNS", package_unit="托", gross_weight_kg="12 lb", volume_cbm="???")
    failed = [r for r in evaluate_validation_rules(rules, [dict(key=k, value=v) for k,v in fields.items()]) if not r["passed"]]
    assert {r["involved_keys"][0] for r in failed} == {"bl_number", "package_count", "gross_weight_kg", "volume_cbm"}


def test_ledger_reordered(monkeypatch):
    from app.services import ledger
    monkeypatch.setattr(ledger, "BOL_FIELDS", {"hs_code":"HS Code", **ledger.BOL_FIELDS})
    ext = SimpleNamespace(reviewed_fields=[dict(key="bl_number", value="ABC")], low_confidence_count=0)
    doc = SimpleNamespace(template_id="tpl_bill_of_lading", status="approved", filename="test", extraction=ext)
    sheet = load_workbook(ledger.build_ledger([doc], False)).active
    assert "SUM(N2:N2)" in sheet["N3"].value
    assert "SUMIFS(L2:L2,M2:M2,M4)" in sheet["L4"].value
