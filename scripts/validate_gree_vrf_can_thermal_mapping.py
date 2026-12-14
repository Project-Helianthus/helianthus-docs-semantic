#!/usr/bin/env python3
"""Check the partial Gree correspondence against the local v1 contracts."""

import hashlib
import json
import re
from copy import deepcopy
from fractions import Fraction
from pathlib import Path

API = Path(__file__).resolve().parents[1] / "api/v1"
MAPPING = API / "mappings/gree-vrf-can-thermal-v1.json"
THERMAL = API / "packs/thermal-hvac-acceptance-vectors.json"
CATALOG = API / "element-catalog-v1.json"
CLASSES = {"indoor", "outdoor", "hot_water", "water_tank"}
CONVERSIONS = {
    "celsius_to_kelvin": ("℃", "unit.kelvin"),
    "percent_to_ratio": ("%", "unit.ratio"),
    "positive_capacity": ("‰", None),
}


def load(path):
    return json.loads(path.read_text(encoding="utf-8"))


def validate_target(row, field, units, key):
    target = row["target"]
    if units is None or units != (row["point"]["unit"], target.get("unit")):
        raise ValueError(f"{key}: conversion unit mismatch")
    if field["kind"] == "quantity":
        if target.get("unit") != field["unit"] or "symbol" in target:
            raise ValueError(f"{key}: invalid quantity target")
    elif (
        field["kind"] != "symbol"
        or "unit" in target
        or target.get("symbol") not in field["symbols"]
    ):
        raise ValueError(f"{key}: invalid symbol target")


def validate_mapping(mapping, thermal, catalog):
    """Return the existing thermal field contracts used by the mapping."""
    pack = {"id": "helianthus.pack.thermal", "version": "1.0.0"}
    if (
        mapping["id"] != "thermal.mapping.gree.vrf"
        or mapping["family"] != "gree-vrf-can"
        or mapping["status"] != "partial_read_only"
        or mapping["pack"] != pack
        or thermal["pack"] != pack
    ):
        raise ValueError("expected the partial Gree correspondence for thermal 1.0.0")
    fields = {field["id"]: field for field in thermal["definitions"]["fields"]}
    # Catalog IDs are scoped by owner, pack and element version.
    pack_owner = {"kind": "pack", "pack": pack}
    core_owner = {"kind": "core", "contract": thermal["kernel_contract"]}
    members = {
        (entry["ref"]["owner"]["kind"], entry["element_kind"], entry["ref"]["id"]): entry
        for entry in catalog["elements"]
        if entry["ref"]["version"] == pack["version"]
        and entry["ref"]["owner"] in (pack_owner, core_owner)
        and entry["disposition"] == "member"
    }

    points = set()
    for row in mapping["rows"]:
        point = row["point"]
        key = (point["type"], point["coordinate"], point["kind"])
        if key in points:
            raise ValueError(f"{key}: duplicate point")
        points.add(key)
        target = row["target"]
        fact, dimension, resource = (target[name] for name in ("fact", "dimension", "resource"))
        field = fields.get(fact)
        fact_entry = members.get(("pack", "fact", fact))
        dimension_entry = members.get(("pack", "dimension", dimension))
        resource_entry = members.get(("core", "resource_kind", resource))
        if field is None or fact_entry is None or dimension_entry is None or resource_entry is None:
            raise ValueError(f"{key}: unknown thermal target")
        attrs = fact_entry["attributes"]
        subject = attrs["subject"]
        if (
            field["dimension"] != dimension
            or attrs["value_kind"] != field["kind"]
            or subject["status"] != "resolved"
            or subject["dimension"] != dimension_entry["ref"]
            or subject["kind"] != resource
            or dimension_entry["attributes"]["resource_kind"] != resource
        ):
            raise ValueError(f"{key}: target subject, dimension or kind mismatch")

        validate_target(row, field, CONVERSIONS.get(row["conversion"]), key)
    if len(points) != 5:
        raise ValueError("expected five distinct managed points")
    return fields


def bound(field, side):
    limit = field["bounds"][side]
    return Fraction(int(limit["coefficient"])) * Fraction(10) ** limit["exponent10"]


def project(row, record, scope, placement, field):
    """Evaluate one synthetic record with an already resolved placement."""
    point = row["point"]
    member = "point.{}.{}.{}.{}.{}".format(
        scope["family"], scope["unit"], point["type"], point["coordinate"], point["kind"]
    )
    if (
        record is None
        or scope["family"] not in {"data", "addressed_data"}
        or not scope["receive_generation"]
        or record.get("interface_instance") != scope["interface_instance"]
        or record.get("member") != member
        or record.get("receive_generation") != scope["receive_generation"]
    ):
        return None

    body = record.get("body") or {}
    raw = body.get("raw")
    device_class = body.get("device_class")
    value = body.get("value", "")
    if (
        body.get("validity") != "good"
        or body.get("label_only") is not False
        or body.get("conflict")
        or device_class not in CLASSES
        or point["device_class"] not in (None, device_class)
        or body.get("unit") != point["unit"]
        or not body.get("received_at")
        or not isinstance(raw, list)
        or len(raw) != point["width"]
        or any(type(byte) is not int or not 0 <= byte <= 255 for byte in raw)
        or not isinstance(value, str)
        or not re.fullmatch(r"-?[0-9]+(?:/[1-9][0-9]*)?", value)
    ):
        return None
    association = placement.get(row["association"], {})
    if not association.get("subject") or not association.get("basis") or association.get("priority") is None:
        return None

    number = Fraction(value)
    target = row["target"]
    conversion = row["conversion"]
    if conversion == "positive_capacity":
        if number <= 0:
            return None
        result = target["symbol"]
    else:
        if conversion == "celsius_to_kelvin":
            result = number + Fraction("273.15")
        else:
            result = number / 100
        if not bound(field, "minimum") <= result <= bound(field, "maximum"):
            return None

    provenance = deepcopy(row["provenance"])
    certificate = provenance.get("certification")
    if certificate:
        digest = hashlib.sha256(certificate["statement"].encode("utf-8")).hexdigest()
        certificate["digest"] = f"sha256:{digest}"
    return {
        "target": dict(target),
        "subject": association["subject"],
        "value": result,
        "provenance": provenance,
        "native_record": deepcopy(record),
        "association": dict(association),
    }


def main():
    mapping = load(MAPPING)
    validate_mapping(mapping, load(THERMAL)["catalog"], load(CATALOG))
    print("Gree VRF thermal correspondence: 5 managed point targets checked")


if __name__ == "__main__":
    main()
