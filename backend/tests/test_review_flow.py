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


def test_approve_is_blocked_when_validation_errors_remain() -> None:
    """内置发票样本默认税额为 788.00（勾稽异常），未修正前服务端必须拒绝批准。"""
    with client_session() as client, demo_document(client, "invoice") as doc:
        res = client.patch(
            f"/api/documents/{doc['id']}/review",
            json=review_payload(doc, action="approve"),
        )

        assert res.status_code == 422
        assert "无法批准" in res.json()["detail"]


def test_approved_document_cannot_be_edited_or_reset_before_reopen() -> None:
    """已批准文档处于锁定状态，未 reopen 前禁止保存修改、重复批准或重置。"""
    with client_session() as client, demo_document(client, "invoice") as doc:
        approve_res = client.patch(
            f"/api/documents/{doc['id']}/review",
            json=review_payload(doc, {"tax_amount": "768.00"}, action="approve"),
        )
        assert approve_res.status_code == 200, approve_res.text

        save_res = client.patch(
            f"/api/documents/{doc['id']}/review",
            json=review_payload(doc, {"tax_amount": "700.00"}, action="save_draft"),
        )
        assert save_res.status_code == 409
        assert "解锁" in save_res.json()["detail"]

        reset_res = client.post(f"/api/documents/{doc['id']}/reset-review")
        assert reset_res.status_code == 409

        reopen_res = client.patch(
            f"/api/documents/{doc['id']}/review",
            json={"fields": [], "action": "reopen", "reviewer_note": "解锁复核"},
        )
        assert reopen_res.status_code == 200

        after_reopen = client.patch(
            f"/api/documents/{doc['id']}/review",
            json=review_payload(doc, {"tax_amount": "768.00"}, action="save_draft"),
        )
        assert after_reopen.status_code == 200


def test_approve_is_blocked_when_required_field_is_missing() -> None:
    """即使所有金额字段均清空（math_sum 跳过），必填字段缺失时服务端仍必须返回 422 拒绝批准。"""
    with client_session() as client, demo_document(client, "invoice") as doc:
        res = client.patch(
            f"/api/documents/{doc['id']}/review",
            json=review_payload(
                doc,
                {
                    "invoice_number": "",
                    "amount_excl_tax": "",
                    "tax_amount": "",
                    "total_amount": "",
                },
                action="approve",
            ),
        )

        assert res.status_code == 422
        assert "必填字段" in res.json()["detail"]


def test_approved_document_cannot_re_extract_before_reopen() -> None:
    """已批准锁定文档禁止直接重新提取，必须先执行 reopen 解锁。"""
    with client_session() as client, demo_document(client, "invoice") as doc:
        approve_res = client.patch(
            f"/api/documents/{doc['id']}/review",
            json=review_payload(doc, {"tax_amount": "768.00"}, action="approve"),
        )
        assert approve_res.status_code == 200, approve_res.text

        blocked = client.post(
            f"/api/documents/{doc['id']}/re-extract",
            json={"provider": "demo"},
        )
        assert blocked.status_code == 409
        assert "解锁" in blocked.json()["detail"]

        reopen_res = client.patch(
            f"/api/documents/{doc['id']}/review",
            json={"fields": [], "action": "reopen", "reviewer_note": "解锁后重提"},
        )
        assert reopen_res.status_code == 200

        allowed = client.post(
            f"/api/documents/{doc['id']}/re-extract",
            json={"provider": "demo"},
        )
        assert allowed.status_code == 200, allowed.text
