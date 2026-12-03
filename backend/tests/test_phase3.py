"""Phase 3 人工 Diff 校对与审核状态流转集成测试。"""

from fastapi.testclient import TestClient

from app.main import app


def test_phase3_review_and_diff() -> None:
    with TestClient(app) as client:
        # 1. 创建一份中文发票演示文档（税额 AI 初始值为 788.00，实际票面 768.00）
        res = client.post("/api/documents/demo/invoice?provider=demo&lang=zh")
        assert res.status_code == 201
        doc = res.json()
        doc_id = doc["id"]

        try:
            # 2. 保存草稿：修正 tax_amount 为 768.00
            patch_fields = [
                {
                    "key": f["key"],
                    "value": "768.00" if f["key"] == "tax_amount" else f["value"],
                    "reviewed": f["key"] == "tax_amount",
                }
                for f in doc["extraction"]["reviewed_fields"]
            ]
            r_draft = client.patch(
                f"/api/documents/{doc_id}/review",
                json={
                    "fields": patch_fields,
                    "action": "save_draft",
                    "reviewer_note": "已核对税额原件，修正 788 -> 768",
                },
            )
            assert r_draft.status_code == 200, r_draft.text
            d_draft = r_draft.json()
            ext = d_draft["extraction"]
            assert d_draft["status"] == "reviewing"
            assert ext["modified_fields_count"] == 1
            total_f = ext["total_fields"]
            assert abs(ext["accuracy_score"] - (total_f - 1) / total_f) < 0.001
            assert len(ext["diff_records"]) == 1
            assert ext["diff_records"][0]["key"] == "tax_amount"
            assert ext["diff_records"][0]["old_value"] == "788.00"
            assert ext["diff_records"][0]["new_value"] == "768.00"
            assert ext["reviewer_note"] == "已核对税额原件，修正 788 -> 768"

            # 3. 审核通过（approve）
            r_approve = client.patch(
                f"/api/documents/{doc_id}/review",
                json={
                    "fields": patch_fields,
                    "action": "approve",
                    "reviewer_note": "复核无误，允许入库",
                },
            )
            assert r_approve.status_code == 200
            d_app = r_approve.json()
            assert d_app["status"] == "approved"
            assert d_app["reviewed_at"] is not None
            assert all(f["reviewed"] for f in d_app["extraction"]["reviewed_fields"])

            # 4. 重新解锁编辑（reopen）
            r_reopen = client.patch(
                f"/api/documents/{doc_id}/review",
                json={"fields": [], "action": "reopen", "reviewer_note": "二次抽检"},
            )
            assert r_reopen.status_code == 200
            assert r_reopen.json()["status"] == "reviewing"

            # 5. 一键重置为 AI 原始值
            r_reset = client.post(f"/api/documents/{doc_id}/reset-review")
            assert r_reset.status_code == 200
            d_reset = r_reset.json()
            assert d_reset["extraction"]["modified_fields_count"] == 0
            assert len(d_reset["extraction"]["diff_records"]) == 0
            assert d_reset["extraction"]["accuracy_score"] == 1.0
        finally:
            client.delete(f"/api/documents/{doc_id}")

    print("Phase 3 review & Diff test PASSED!")


if __name__ == "__main__":
    test_phase3_review_and_diff()
