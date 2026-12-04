"""内置商业样本加载、页面渲染与 BBox 坐标溯源用例。"""

from __future__ import annotations

from support import ai_fields, client_session, demo_document


def test_invoice_sample_renders_single_page() -> None:
    with client_session() as client, demo_document(client, "invoice") as doc:
        assert doc["status"] == "reviewing"
        assert doc["page_count"] == 1
        assert len(doc["pages_meta"]) == 1


def test_contract_sample_renders_two_pages() -> None:
    with client_session() as client, demo_document(client, "contract") as doc:
        assert doc["page_count"] == 2
        assert [meta["page"] for meta in doc["pages_meta"]] == [1, 2]


def test_resume_sample_renders_single_page() -> None:
    with client_session() as client, demo_document(client, "resume") as doc:
        assert doc["page_count"] == 1


def test_rendered_pages_are_served_as_png() -> None:
    with client_session() as client, demo_document(client, "contract") as doc:
        for meta in doc["pages_meta"]:
            img = client.get(meta["image_url"])

            assert img.status_code == 200, meta["image_url"]
            assert img.headers["content-type"] == "image/png"
            assert len(img.content) > 0


def test_invoice_extraction_grounds_most_fields_with_bbox() -> None:
    with client_session() as client, demo_document(client, "invoice") as doc:
        extraction = doc["extraction"]

        assert extraction is not None
        assert extraction["total_fields"] == 10
        assert extraction["low_confidence_count"] >= 1
        grounded = [f for f in extraction["ai_fields"] if f["bbox"] is not None]
        assert len(grounded) >= 8


def test_contract_second_page_fields_are_grounded() -> None:
    with client_session() as client, demo_document(client, "contract") as doc:
        fields = ai_fields(doc)

        for key in ("delivery_deadline", "liability_clause"):
            assert fields[key]["page"] == 2, key
            assert fields[key]["bbox"] is not None, key


def test_every_field_carries_confidence_and_page() -> None:
    with client_session() as client, demo_document(client, "resume") as doc:
        for field in doc["extraction"]["ai_fields"]:
            assert 0.0 <= field["confidence"] <= 1.0
            assert field["page"] >= 1
            assert field["key"]
