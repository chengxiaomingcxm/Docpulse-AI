from io import BytesIO
from openpyxl import load_workbook
from support import client_session, demo_document, review_payload


def test_english_invoice_export_after_tax_edit():
    with client_session() as client, demo_document(client, "invoice", lang="en") as doc:
        saved = client.patch(
            f"/api/documents/{doc['id']}/review",
            json=review_payload(doc, {"tax_amount": "768.00"}),
        )
        assert saved.status_code == 200
        response = client.post("/api/exports/download", json={
            "document_ids": [doc["id"]], "format": "xlsx", "lang": "en", "allow_draft": True,
        })
        book = load_workbook(BytesIO(response.content))
        headers, row = list(book["Extracted_Data"].values)
        assert float(row[headers.index("Tax Amount")]) == 768
        assert row[2] == "Commercial Invoice / Receipt"
        assert book["Diff_Audit_Trail"]["D2"].value == "Tax Amount"
        assert book["Line_Items"]["C2"].value == "Line Items Table"
