import re

from app.services.quantities import number

CONTAINER = re.compile(r"(?<![A-Z0-9])([A-Z]{4})[ -]?(\d{7})(?![A-Z0-9])")


def container_ids(value):
    return [a + b for a, b in CONTAINER.findall(str(value or "").upper())]


def containers_match(value, count):
    ids = container_ids(value)
    if not str(count if count is not None else "").strip():
        return not str(value or "").strip()
    n = number(count, "container_count")
    return n is not None and len(ids) == len(set(ids)) == n


def normalize_bol(fields):
    by_key = {f["key"]: f for f in fields}
    for key in ("shipper", "consignee", "notify_party"):
        field = by_key.get(key)
        if field and field["value"]:
            field["value"] = (
                re.split(
                    r"(?im)^\s*(?:ADD(?:RESS)?\.?|TEL|FAX|CONTACT PERSON|E-?MAIL|TAX ID)\s*[:：]|^\s*(?:NO\.\s*)?\d+\s+\w+\s+.*(?:AVE|ROAD|STREET|DISTRICT)",
                    str(field["value"]),
                    maxsplit=1,
                )[0].strip()
                or field["value"]
            )
    vessel, voyage = by_key.get("vessel"), by_key.get("voyage")
    if vessel and voyage:
        name = str(vessel["value"]).strip()
        trip = re.sub(r"(?i)^V(?:OY(?:AGE)?)?\.\s*", "", str(voyage["value"]).strip())
        match = re.fullmatch(r"(.+?)\s+(?:V(?:OY(?:AGE)?)?\.?\s*)?(\d{2,6}\s?[EWNS])", name, re.I)
        if match and (
            not trip or trip.replace(" ", "").upper() == match[2].replace(" ", "").upper()
        ):
            vessel["value"] = match[1].strip()
            if not trip:
                trip = match[2]
                for key in ("page", "bbox", "confidence"):
                    if key in vessel:
                        voyage[key] = vessel[key]
        voyage["value"] = trip
    field = by_key.get("container_numbers")
    if field:
        raw = str(field["value"])
        ids = container_ids(raw)
        if ids and not CONTAINER.sub("", raw.upper()).strip(" ,;，；/\n\t"):
            field["value"] = ", ".join(ids)
