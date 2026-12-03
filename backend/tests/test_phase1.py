"""Phase 1 端到端集成测试：商业样本生成、PDF/图片渲染、BBox 坐标精确定位与上传/清理接口。"""

from io import BytesIO
from pathlib import Path

from fastapi.testclient import TestClient
from PIL import Image

from app.main import app


def test_phase1_pipeline() -> None:
    created_ids: list[str] = []

    with TestClient(app) as client:
        # 1. 验证商业样本目录
        res_cat = client.get("/api/documents/demo-catalog")
        assert res_cat.status_code == 200
        catalog = res_cat.json()
        assert {item["key"] for item in catalog} == {"invoice", "contract", "resume"}

        # 2. 一键加载并校验 3 套商业样本（含双页合同跨页定位校验）
        expected_pages = {"invoice": 1, "contract": 2, "resume": 1}
        for key, exp_pages in expected_pages.items():
            res = client.post(f"/api/documents/demo/{key}?provider=demo")
            assert res.status_code == 201, f"{key} failed: {res.text}"
            doc = res.json()
            created_ids.append(doc["id"])

            assert doc["status"] == "reviewing"
            assert doc["page_count"] == exp_pages
            assert len(doc["pages_meta"]) == exp_pages

            # 验证静态渲染图 HTTP 可访问
            for meta in doc["pages_meta"]:
                img_res = client.get(meta["image_url"])
                assert img_res.status_code == 200, f"Image not served: {meta['image_url']}"
                assert img_res.headers["content-type"] == "image/png"

            ext = doc["extraction"]
            assert ext is not None
            expected_fields = 10 if key == "invoice" else 9
            assert ext["total_fields"] == expected_fields
            assert ext["low_confidence_count"] >= 1

            # 校验几乎所有字段都精准命中了原文 BBox 坐标
            located_count = sum(1 for f in ext["ai_fields"] if f["bbox"] is not None)
            assert located_count >= 8, f"{key} located too few bboxes: {located_count}"

            if key == "contract":
                fields_map = {f["key"]: f for f in ext["ai_fields"]}
                assert fields_map["delivery_deadline"]["page"] == 2
                assert fields_map["delivery_deadline"]["bbox"] is not None
                assert fields_map["liability_clause"]["page"] == 2
                assert fields_map["liability_clause"]["bbox"] is not None

            print(
                f"  [OK] demo/{key}: {doc['page_count']} page(s), "
                f"{located_count}/{ext['total_fields']} fields grounded with BBox, "
                f"low_conf={ext['low_confidence_count']}"
            )

        # 3. 测试真实文件上传（上传一张 PNG 图片 + demo 模式兜底）
        img = Image.new("RGB", (800, 600), color=(248, 250, 252))
        buf = BytesIO()
        img.save(buf, format="PNG")
        buf.seek(0)

        res_upload = client.post(
            "/api/documents/upload",
            files={"file": ("test_receipt.png", buf, "image/png")},
            data={"template_id": "tpl_invoice_cn", "provider": "demo"},
        )
        assert res_upload.status_code == 201, res_upload.text
        up_doc = res_upload.json()
        created_ids.append(up_doc["id"])
        assert up_doc["page_count"] == 1
        assert up_doc["extraction"]["total_fields"] == 10
        print(f"  [OK] upload PNG: id={up_doc['id']}, status={up_doc['status']}")

        # 4. 测试重新提取接口
        res_re = client.post(
            f"/api/documents/{up_doc['id']}/re-extract",
            json={"provider": "demo"},
        )
        assert res_re.status_code == 200
        print(f"  [OK] re-extract: id={up_doc['id']}")

        # 5. 清理测试产生的文档记录与磁盘文件
        for doc_id in created_ids:
            del_res = client.delete(f"/api/documents/{doc_id}")
            assert del_res.status_code == 204
            assert not (Path("storage/pages") / doc_id).exists()

    print("Phase 1 pipeline test PASSED!")


if __name__ == "__main__":
    test_phase1_pipeline()
