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



def _model_result(changes=None, *, searchable=True):
    import json

    from app.services.document_qa import _parse_qa_payload
    from app.services.pdf_parser import ParsedDocument, _PageLayout, _TextSegment

    text = "Invoice total\nUSD 125.00"
    segment = _TextSegment(text, [[10, 20, 30, 40]] * len(text))
    parsed = ParsedDocument(
        page_count=2, is_pdf=True, has_text_layer=searchable,
        page_layouts={1: _PageLayout(1, text, [segment])} if searchable else {},
    )
    data = {"answer": "USD 125", "grounded": True,
            "citations": [{"quote": "Invoice total USD 125.00", "page": 1, "bbox": [1, 1, 2, 2]}]}
    data.update(changes or {})
    if data["grounded"] is None:
        del data["grounded"]
    return _parse_qa_payload(json.dumps(data), parsed, "custom", "test", 1, 2)


def test_model_quote_uses_document_coordinates() -> None:
    result = _model_result()
    assert result.grounded and result.answer == "USD 125"
    assert result.citations[0]["bbox"] == [7.5, 17.5, 32.5, 42.5]


def test_model_requires_explicit_boolean_true() -> None:
    for flag in (None, False, "false", "true", 1):
        result = _model_result({"grounded": flag})
        assert not result.grounded and not result.citations and "125" not in result.answer


def test_model_rejects_unverified_evidence() -> None:
    good = {"page": 1, "quote": "USD 125.00"}
    bad = {"page": 1, "quote": "USD 900.00", "bbox": [1, 2, 3, 4]}
    for evidence in ([], [bad], [good, bad], [dict(good, page=2)], [{}], [good] * 6):
        result = _model_result({"citations": evidence, "suggested_followups": ["USD 125"]})
        assert not result.grounded and not result.citations
        assert "125" not in result.answer and not result.suggested_followups


def test_model_cannot_verify_image_only_source() -> None:
    assert not _model_result(searchable=False).grounded
