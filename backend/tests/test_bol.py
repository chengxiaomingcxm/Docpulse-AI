from unittest.mock import patch

from app.services.bol import containers_match, normalize_bol
from app.services.gemini import gemini_client


def test_container_validation():
    assert containers_match("ABCU1234567, XYZU 7654321", "2 CONTAINERS")
    assert not containers_match("ABCU1234567, ABCU 1234567", 2)
    assert not containers_match("ABCU1234567", 2)
    assert not containers_match("", 1)
    assert not containers_match("ABCU1234567", None)


def test_voyage_and_company():
    fields = [
        dict(key=k, value=v)
        for k, v in {
            "vessel": "OCEAN WIND 042 E",
            "voyage": "",
            "shipper": "SEA LTD.\nADD: PORT ROAD",
            "container_numbers": "ABCU 0000001,XYZU0000002",
        }.items()
    ]
    normalize_bol(fields)
    assert [f["value"] for f in fields] == [
        "OCEAN WIND",
        "042 E",
        "SEA LTD.",
        "ABCU0000001, XYZU0000002",
    ]


def test_retry_budget():
    with patch("google.genai.Client") as client:
        gemini_client("test")
        retry = client.call_args.kwargs["http_options"].retry_options
        assert retry.attempts == 4 and retry.exp_base == 2
        assert retry.http_status_codes == [429, 503]
