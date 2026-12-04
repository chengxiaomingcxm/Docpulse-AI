"""人工 Diff 校对、准确率计算与审核状态机用例。"""

from __future__ import annotations

from support import client_session, demo_document, review_payload


def test_save_draft_records_one_diff() -> None:
    with client_session() as client, demo_document(client, "invoice") as doc:
        res = client.patch(
            f"/api/documents/{doc['id']}/review",
            json=review_payload(
                doc,
                {"tax_amount": "768.00"},
                note="已核对税额原件，修正 788 -> 768",
            ),
        )

        assert res.status_code == 200, res.text
        detail = res.json()
        extraction = detail["extraction"]
        assert detail["status"] == "reviewing"
        assert extraction["modified_fields_count"] == 1
        assert extraction["diff_records"][0]["key"] == "tax_amount"
        assert extraction["diff_records"][0]["old_value"] == "788.00"
        assert extraction["diff_records"][0]["new_value"] == "768.00"
        assert extraction["reviewer_note"] == "已核对税额原件，修正 788 -> 768"


def test_accuracy_score_drops_with_edits() -> None:
    with client_session() as client, demo_document(client, "invoice") as doc:
        detail = client.patch(
            f"/api/documents/{doc['id']}/review",
            json=review_payload(doc, {"tax_amount": "768.00"}),
        ).json()

        extraction = detail["extraction"]
        total = extraction["total_fields"]
        assert total == 10
        expected = (total - 1) / total
        assert abs(extraction["accuracy_score"] - expected) < 0.001


def test_approve_locks_every_field() -> None:
    with client_session() as client, demo_document(client, "invoice") as doc:
        detail = client.patch(
            f"/api/documents/{doc['id']}/review",
            json=review_payload(doc, {"tax_amount": "768.00"}, action="approve"),
        ).json()

        assert detail["status"] == "approved"
        assert detail["reviewed_at"] is not None
        assert all(field["reviewed"] for field in detail["extraction"]["reviewed_fields"])


def test_reject_marks_document_rejected() -> None:
    with client_session() as client, demo_document(client, "invoice") as doc:
        detail = client.patch(
            f"/api/documents/{doc['id']}/review",
            json=review_payload(doc, action="reject", reviewed=False, note="票据不清晰"),
        ).json()

        assert detail["status"] == "rejected"
        assert detail["reviewed_at"] is not None
        assert detail["extraction"]["reviewer_note"] == "票据不清晰"


def test_reopen_unlocks_approved_document() -> None:
    with client_session() as client, demo_document(client, "invoice") as doc:
        client.patch(
            f"/api/documents/{doc['id']}/review",
            json=review_payload(doc, {"tax_amount": "768.00"}, action="approve"),
        )

        res = client.patch(
            f"/api/documents/{doc['id']}/review",
            json={"fields": [], "action": "reopen", "reviewer_note": "二次抽检"},
        )

        assert res.status_code == 200
        detail = res.json()
        assert detail["status"] == "reviewing"
        assert detail["reviewed_at"] is None


def test_reset_restores_ai_values() -> None:
    with client_session() as client, demo_document(client, "invoice") as doc:
        client.patch(
            f"/api/documents/{doc['id']}/review",
            json=review_payload(doc, {"tax_amount": "768.00"}),
        )

        res = client.post(f"/api/documents/{doc['id']}/reset-review")

        assert res.status_code == 200
        extraction = res.json()["extraction"]
        assert extraction["modified_fields_count"] == 0
        assert extraction["diff_records"] == []
        assert extraction["accuracy_score"] == 1.0


def test_invalid_review_action_is_rejected() -> None:
    with client_session() as client, demo_document(client, "invoice") as doc:
        res = client.patch(
            f"/api/documents/{doc['id']}/review",
            json={"fields": [], "action": "delete_everything"},
        )

        assert res.status_code == 422
