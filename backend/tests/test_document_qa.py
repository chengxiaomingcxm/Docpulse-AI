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
