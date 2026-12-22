#!/usr/bin/env python3
"""Check the read-side eeBUS field mapping against the published SemReg catalog."""

import json
import re
from pathlib import Path


API = Path(__file__).resolve().parents[1] / "api" / "v1"
MAPPING = API / "mappings" / "eebus-inbound-v1.json"
KIND_BY_CONVERSION = {
    "number": "quantity",
    "percent": "quantity",
    "watt_hour": "quantity",
    "negative_watt_hour_magnitude": "quantity",
    "symbol": "symbol",
    "text": "text",
    "boolean": "boolean",
}
UNIT_PAIRS = {
    "number": {
        ("A", "unit.ampere"),
        ("Hz", "unit.hertz"),
        ("V", "unit.volt"),
        ("W", "unit.watt"),
        ("m", "unit.metre"),
    },
    "percent": {("%", "unit.ratio")},
    "watt_hour": {("Wh", "unit.joule")},
    "negative_watt_hour_magnitude": {("Wh", "unit.joule")},
}


# Graph EN-4: what a consumption-positive source value becomes, by sign reference.
CONSUME_POSITIVE = {
    "evse.relation.connector_supply": "unchanged",
    "infrastructure.relation.feeder_circuit": "unchanged",
    "infrastructure.relation.grid_connection_feeder": "unchanged",
    "pv.relation.inverter_array": "negated",
    "storage.relation.interface_supply": "unchanged",
}


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def require(condition, message):
    if not condition:
        raise ValueError(message)


def validate_resources(mapping, elements, catalog):
    entities = mapping["entity_resources"]
    derived = mapping["derived_resources"]
    resources = (*entities.values(), *derived.values())
    for resource in resources:
        entry = elements.get(resource["kind"], {})
        require(
            entry.get("element_kind") == "resource_kind"
            and entry["attributes"]["anchor_class"] == resource["anchor_class"],
            f"unknown resource or anchor class: {resource['kind']}",
        )

    for link in mapping["relations"]:
        entry = elements.get(link["element"], {})
        require(entry.get("element_kind") == "relation", f"unknown relation: {link['element']}")
        attrs = entry["attributes"]
        basis = {"gate_rule": "gate_rule", "configuration_only": "configuration"}.get(link["state"])
        require(
            basis in attrs["basis_classes"] and link["from"] in attrs["from_kinds"]
            and link["to"] in attrs["to_kinds"],
            f"relation endpoints or basis differ from the catalog: {link['element']}",
        )

    identity = mapping["identity"]
    schemes = {item["id"] for item in catalog["identification_schemes"]}
    require(set(identity["token_schemes"]) <= schemes, "undeclared identity scheme")
    require(
        set(identity["identity_root_rank"]) <= {item["kind"] for item in resources},
        "identity root is not in the mapping",
    )
    require(
        identity["native_peer_identifier_role"] == "transport_and_source_scope",
        "transport peer identifier is not an asset match claim",
    )


def validate_rows(mapping, elements, fields):
    targets = {key: value["kind"] for key, value in mapping["derived_resources"].items()}
    targets["vehicle"] = mapping["entity_resources"]["EV"]["kind"]
    seen = set()
    for row in mapping["rows"]:
        label = f"{row['entity']} {row['field']}"
        entity = mapping["entity_resources"].get(row["entity"], {})
        if row["entity"] == "any":
            require(row["target"] == "connector", f"{label}: wildcard is connector-scoped")
        else:
            require(entity, f"{label}: unknown native entity")
        kind = entity.get("kind") if row["target"] == "self" else targets.get(row["target"])
        require(row["resource_kind"] == kind, f"{label}: resource does not match target")
        key = (row["entity"], row["field"], row.get("fact"))
        require(key not in seen, f"{label}: duplicate row")
        seen.add(key)
        if row["conversion"] == "member":
            require("fact" not in row and row.get("native_member"), f"{label}: invalid native member")
            continue
        require(row["conversion"] != "negative_watt_hour_magnitude",
                f"{label}: signed magnitude needs qualified aggregate evidence")
        validate_fact(row, label, kind, elements, fields)


def validate_fact(row, label, kind, elements, fields):
    fact = row["fact"]
    entry = elements.get(fact, {})
    require(
        entry.get("element_kind") == "fact" and entry.get("disposition") == "member",
        f"{label}: {fact} is not a catalog member fact",
    )
    attrs = entry["attributes"]
    subject = attrs["subject"]
    require(
        subject.get("kind") == kind and subject["dimension"]["id"] == row["dimension"],
        f"{label}: {fact} cannot be placed on {kind} with dimension {row['dimension']}",
    )
    conversion = row["conversion"]
    known_kind = KIND_BY_CONVERSION.get(conversion)
    require(known_kind == attrs["value_kind"], f"{label}: incompatible conversion")
    if known_kind == "quantity":
        units = row["native_unit"], row["canonical_unit"]
        require(units in UNIT_PAIRS[conversion], f"{label}: unsupported unit conversion")
        unit = fields[fact]["canonical_unit"]["id"]
        require(unit == row["canonical_unit"], f"{label}: unit differs from pack metadata")
    if attrs["direction"] == "signed":
        require(row.get("consume_positive") == CONSUME_POSITIVE.get(attrs["sign_reference"]["id"]),
                f"{label}: consume-positive source is not converted to the element direction")
    else:
        require("consume_positive" not in row, f"{label}: direction rule on a fact that is not signed")


def validate_aggregate_energy(mapping, elements, fields):
    qualified = mapping["qualified_aggregate_energy"]
    require(qualified["input"] == "managed_native_observation", "qualified aggregate energy input differs")
    require(qualified["positive_energy_direction"] == "consume", "aggregate energy requires consume")
    expected = {
        ("PVSystem", "yieldTotal"): ("visualizationOfAggregatedPhotovoltaicData", 3, "pv.energy.generated",
                                     "negative_watt_hour_magnitude", "non_positive"),
        ("BatterySystem", "energyCharged"): ("visualizationOfAggregatedBatteryData", 2, "storage.system.energy_charged",
                                             "watt_hour", "non_negative"),
        ("BatterySystem", "energyDischarged"): ("visualizationOfAggregatedBatteryData", 3, "storage.system.energy_discharged",
                                                "negative_watt_hour_magnitude", "non_positive"),
    }
    for row in mapping["rows"]:
        if (row["entity"], row["field"]) in expected:
            require(row.get("input") == "normalized_observation",
                    "managed native aggregate energy cannot fall back to a normalized row")
    for row in qualified["rows"]:
        key = row["entity"], row["field"]
        operands = row["use_case"], row["scenario"], row["fact"], row["conversion"], row["native_accepted_domain"]
        require(expected.pop(key, None) == operands, f"invalid aggregate energy operands: {key}")
        kind = mapping["entity_resources"][row["entity"]]["kind"]
        require(row["resource_kind"] == kind and row["target"] == "self", f"invalid aggregate energy subject: {key}")
        validate_fact(row, " ".join(key), kind, elements, fields)
    require(not expected, "missing aggregate energy rows")


def validate(mapping, catalog, metadata):
    require(mapping["contract"] == "helianthus.semantic.mapping.eebus.inbound/v1", "unknown mapping contract")
    require(re.fullmatch(r"[a-f0-9]{40}", mapping["source"]["revision"]), "source revision must be pinned")
    elements = {entry["ref"]["id"]: entry for entry in catalog["elements"]}
    fields = {field["ref"]["id"]: field for pack in metadata["packs"] for field in pack["fields"]}
    validate_resources(mapping, elements, catalog)
    validate_rows(mapping, elements, fields)
    validate_aggregate_energy(mapping, elements, fields)


def main():
    try:
        mapping = read_json(MAPPING)
        validate(mapping, read_json(API / "element-catalog-v1.json"), read_json(API / "pack-metadata-v1.json"))
    except (OSError, ValueError, KeyError, TypeError) as error:
        print(f"eeBUS inbound mapping: {error}")
        return 1
    print(f"eeBUS inbound mapping: PASS; {len(mapping['rows'])} rows")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
