"""文档级 Ask AI：带 BBox 溯源的问答、跨页引用与防幻觉拒答。"""

from __future__ import annotations

from support import client_session, demo_document


def test_invoice_question_is_answered_with_citations() -> None:
    with client_session() as client, demo_document(client, "invoice", provider="demo", lang="en") as doc:
        res = client.post(
            f"/api/documents/{doc['id']}/ask",
            json={
                "question": "Is there any tax calculation discrepancy?",
                "provider": "auto",
                "lang": "en",
            },
        )

        assert res.status_code == 200, res.text
        answer = res.json()
        assert answer["grounded"] is True
        assert "1,024.00" in answer["answer"] or "1024.00" in answer["answer"]
        assert len(answer["citations"]) >= 2
        assert any(citation["bbox"] is not None for citation in answer["citations"])


def test_off_document_question_is_abstained() -> None:
    with client_session() as client, demo_document(client, "invoice", provider="demo", lang="en") as doc:
        res = client.post(
            f"/api/documents/{doc['id']}/ask",
            json={
                "question": "What is the Martian rover launch date?",
                "provider": "demo",
                "lang": "en",
            },
        )

        assert res.status_code == 200
        answer = res.json()
        assert answer["grounded"] is False
        assert answer["citations"] == []


def test_contract_question_cites_second_page() -> None:
    with client_session() as client, demo_document(client, "contract", provider="demo", lang="en") as doc:
        res = client.post(
            f"/api/documents/{doc['id']}/ask",
            json={
                "question": "What is the liquidated damages cap & governing law?",
                "provider": "demo",
                "lang": "en",
            },
        )

        assert res.status_code == 200
        answer = res.json()
        assert answer["grounded"] is True
        assert any(
            citation["page"] == 2 and citation["bbox"] is not None
            for citation in answer["citations"]
        )


def test_empty_question_is_rejected() -> None:
    with client_session() as client, demo_document(client, "invoice") as doc:
        res = client.post(f"/api/documents/{doc['id']}/ask", json={"question": ""})

        assert res.status_code == 422

def test_uploaded_invoice_never_uses_sample_answers() -> None:
    from io import BytesIO

    from reportlab.pdfgen import canvas

    with client_session() as client:
        for filename, seller in [
            ("Invoice_INV-2026-88412_Northstar.pdf", "Independent Vendor"),
            ("ordinary.pdf", "ACME Cloud Solutions"),
        ]:
            buffer = BytesIO()
            pdf = canvas.Canvas(buffer)
            pdf.drawString(72, 720, seller)
            pdf.drawString(72, 690, "Total amount due: $99.00")
            pdf.save()
            data = buffer.getvalue()
            upload = client.post(
                "/api/documents/upload",
                files={"file": (filename, data, "application/pdf")},
                data={"template_id": "tpl_invoice_cn", "provider": "demo"},
            )
            assert upload.status_code == 201, upload.text
            path = f"/api/documents/{upload.json()['id']}"
            try:
                response = client.post(
                    f"{path}/ask",
                    json={"question": "What is the total amount due?", "provider": "demo", "lang": "en"},
                )
                assert response.status_code == 200, response.text
                answer = response.json()
                assert "13,824" not in answer["answer"], answer["answer"]
                assert "$99.00" in answer["answer"]
                assert any("$99.00" in c["quote"] for c in answer["citations"])
            finally:
                client.delete(path)
