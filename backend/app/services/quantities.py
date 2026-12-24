import re
from decimal import Decimal

UNITS = {
    alias: canonical
    for canonical, aliases in {
        "CTNS": "CTN CTNS CARTON CARTONS 箱 纸箱",
        "PKGS": "PKG PKGS PACKAGE PACKAGES 件",
        "PLTS": "PLT PLTS PALLET PALLETS 托 托盘",
        "DRUMS": "DRUM DRUMS 桶",
        "BAGS": "BAG BAGS 袋",
        "TANKS": "TANK TANKS",
    }.items()
    for alias in aliases.split()
}


def parse_quantity(value, key):
    match = re.fullmatch(r"(\d{1,3}(?:,\d{3})+|\d+)(\.\d+)?\s*([A-Z.³3\u4e00-\u9fff ]*)",
                         str(value).strip().upper())
    if not match:
        return None, ""
    n = Decimal(match[1].replace(",", "") + (match[2] or ""))
    unit = re.sub(r"[. ]", "", match[3])
    if key == "gross_weight_kg":
        if unit in ("MT", "T", "TON", "TONS", "TONNE", "TONNES", "METRICTONS", "吨"):
            return n * 1000, unit
        valid = unit in ("KG", "KGS", "KILOGRAM", "KILOGRAMS", "千克", "公斤")
    elif key == "volume_cbm":
        valid = unit in ("CBM", "M3", "M³", "CUM", "CUBICMETERS", "CUBICMETRES", "立方米")
    else:
        if n != int(n):
            return None, ""
        valid = unit in UNITS if key == "package_count" else unit in ("CONTAINER", "CONTAINERS", "柜")
    return (n, unit) if valid or not unit else (None, "")


def number(value, key):
    return parse_quantity(value, key)[0]
