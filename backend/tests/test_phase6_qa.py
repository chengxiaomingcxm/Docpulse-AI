"""Phase 6 后端测试：验证单文档带视觉 BBox 溯源的 Ask AI 问答、跨页定位与防幻觉拒答机制。"""

from fastapi.testclient import TestClient

from app.main import app


def test_phase6_document_qa() -> None:
    with TestClient(app) as client:
        # 1. 加载英文发票样本并询问税额误差
        res_inv = client.post("/api/documents/demo/invoice?provider=demo&lang=en")
        assert res_inv.status_code == 201
        inv_id = res_inv.json()["id"]

        res_qa1 = client.post(
            f"/api/documents/{inv_id}/ask",
            json={
                "question": "Is there any tax calculation discrepancy?",
                "provider": "auto",
                "lang": "en",
            },
        )
        assert res_qa1.status_code == 200
        qa1 = res_qa1.json()
        assert qa1["grounded"] is True
        assert "1,024.00" in qa1["answer"] or "1024.00" in qa1["answer"]
        assert len(qa1["citations"]) >= 2
        assert any(c["bbox"] is not None for c in qa1["citations"])
        print(f"  [OK] Invoice Q&A grounded with {len(qa1['citations'])} BBox citations")

        # 2. 询问文档中完全不存在的问题 -> 验证防幻觉拒答
        res_qa2 = client.post(
            f"/api/documents/{inv_id}/ask",
            json={
                "question": "What is the Martian rover launch date?",
                "provider": "demo",
                "lang": "en",
            },
        )
        assert res_qa2.status_code == 200
        qa2 = res_qa2.json()
        assert qa2["grounded"] is False
        assert qa2["citations"] == []
        print("  [OK] Strict anti-hallucination abstention verified")

        # 3. 加载 2 页英文合同样本并跨页提问违约金条款 -> 验证定位到第 2 页
        res_con = client.post("/api/documents/demo/contract?provider=demo&lang=en")
        assert res_con.status_code == 201
        con_id = res_con.json()["id"]

        res_qa3 = client.post(
            f"/api/documents/{con_id}/ask",
            json={
                "question": "What is the liquidated damages cap & governing law?",
                "provider": "demo",
                "lang": "en",
            },
        )
        assert res_qa3.status_code == 200
        qa3 = res_qa3.json()
        assert qa3["grounded"] is True
        assert any(c["page"] == 2 and c["bbox"] is not None for c in qa3["citations"])
        print("  [OK] Cross-page Contract Q&A (Page 2 BBox grounding) verified")

        # 4. 清理测试产生的文档
        client.delete(f"/api/documents/{inv_id}")
        client.delete(f"/api/documents/{con_id}")

    print("Phase 6 Ask AI Q&A test PASSED!")


if __name__ == "__main__":
    test_phase6_document_qa()
