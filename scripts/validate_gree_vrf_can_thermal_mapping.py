#!/usr/bin/env python3
"""Check the partial Gree correspondence and its page against the local v1 contracts."""

import hashlib
import importlib.util
import json
import re
import unicodedata
from copy import deepcopy
from fractions import Fraction
from pathlib import Path

_GRAPH_SPEC = importlib.util.spec_from_file_location(
    "mapping_gate_graph_rules", Path(__file__).resolve().parent / "mapping_gate_graph_rules.py"
)
graph_rules = importlib.util.module_from_spec(_GRAPH_SPEC)
_GRAPH_SPEC.loader.exec_module(graph_rules)

API = Path(__file__).resolve().parents[1] / "api/v1"
MAPPING = API / "mappings/gree-vrf-can-thermal-v1.json"
THERMAL = API / "packs/thermal-hvac-acceptance-vectors.json"
CATALOG = API / "element-catalog-v1.json"
CLASSES = {"indoor", "outdoor", "hot_water", "water_tank"}
CONVERSIONS = {
    "celsius_to_kelvin": ("℃", "unit.kelvin"),
    "percent_to_ratio": ("%", "unit.ratio"),
    "positive_capacity": ("‰", None),
    "kilopascal_to_pascal": ("kPa", "unit.pascal"),
    "enumeration_to_symbol": (None, None),
    "bit_to_symbol": (None, None),
}
# The outdoor unit coordinate that alone supplies system values.
MASTER_OUTDOOR_UNIT = "08"


NATIVE_SECTION = "native_contract:protocols/gree/vrf-canbus.md#what-one-interface-establishes"
UNSTATED = "native_owner_token_stability:unknown_until_the_native_owner_states_it"
NO_SCHEME = "identification_scheme:none_listed_for_family"
ZONE = "resource.zone"
GENERATOR = "resource.heat_generator"
TERMINAL = "resource.terminal_unit"
SYSTEM = "resource.thermal_system"
CIRCUIT = "resource.refrigerant_circuit"
AIR_SUPPLY = "thermal.relation.air_supply"
ZONE_EVIDENCE = "evidence.configuration.gree_zone"
# A unit coordinate is the seven-bit native address as two lowercase hex digits. It is
# matched literally and never normalised, so a malformed string identifies no unit.
UNIT_COORDINATE = re.compile(r"[0-7][0-9a-f]")
GREE_SLOT = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:@-]*")
# Section 6.3: an address, coordinate, display text or ordered position is never an anchor.
NEVER_IDENTITY = [
    "interface_instance",
    "unit_coordinate",
    "slot_position",
    "display_label",
    "opaque_partition",
    "device_class",
]
IDENTITY = {
    "allocator": "gateway",
    "native_observation_is_allocation": False,
    "resolution": "operator_configuration_names_the_slot",
    "kinds": {
        ZONE: {"associations": ["humidity_sensor_zone", "wired_remote_humidity_zone", "zones"]},
        GENERATOR: {"associations": ["module_anchor"]},
        TERMINAL: {"associations": ["equipment_anchor"]},
        SYSTEM: {"associations": ["system"]},
        CIRCUIT: {"associations": ["refrigerant_circuit"]},
    },
    "never_identity": NEVER_IDENTITY,
    "native_questions": [
        {"question": "one_system_per_bus", "grade": "Unknown"},
        {"question": "outdoor_module_belongs_to_system", "grade": "Unknown"},
        {"question": "indoor_unit_relation_to_system_and_refrigerant_circuit", "grade": "Unknown"},
        {"question": "stable_unit_token_and_canonical_form", "grade": "Unknown"},
        {"question": "unit_supplying_system_aggregates", "grade": "Hypothesis"},
    ],
    "system_membership": "unknown",
    "circuit_membership": "unknown",
    "stable_unit_token": "unknown",
}


def _resource(kind, anchor_class, subject):
    return {
        "kind": kind,
        "anchor_class": anchor_class,
        "anchor_basis": "operator_slot",
        "anchor_source": "operator_label",
        "identification_scheme": "none_listed",
        "parent_kind": None,
        "evidence": [
            NATIVE_SECTION,
            UNSTATED,
            NO_SCHEME,
            f"catalog_subject:{subject}",
            "operator_configuration:slot_declared_by_the_installer",
        ],
    }


def _selector(name, *evidence):
    return {
        "selector": name,
        "classification": "provenance",
        "evidence": [*evidence, "graph:6.3:selector_is_provenance_until_native_owner_states_otherwise"],
    }


GRAPH = {
    "resources": [
        _resource(ZONE, "function", "thermal.dimension.zone"),
        _resource(GENERATOR, "equipment", "thermal.dimension.heat_generator"),
        _resource(TERMINAL, "equipment", "thermal.dimension.terminal_unit"),
        _resource(SYSTEM, "function", "thermal.dimension.system"),
        _resource(CIRCUIT, "function", "thermal.dimension.refrigerant_circuit"),
    ],
    "relations": [{
        "definition": AIR_SUPPLY,
        "basis_class": "configuration",
        "from_kind": TERMINAL,
        "to_kind": ZONE,
        "evidence": [f"operator_configuration:{ZONE_EVIDENCE}", "managed_driver:greeRecords:decoded_indoor_class"],
        "validity_scope": {
            "profile": "gree-vrf-can",
            "version": "native.can/v1",
            "rule_scope": "each_valid_explicit_unit_zone_declaration_for_a_configured_unit_decoded_as_indoor",
        },
        "absence_sides": [],
    }],
    "relayed": [],
    "joins": [],
    "aggregates": [],
    "selectors": [
        _selector("interface_instance", NATIVE_SECTION, "graph:6.3:an_interface_name_is_never_an_anchor"),
        _selector("unit_coordinate", NATIVE_SECTION, "native_contract:unit7_is_a_coordinate_never_an_identity_anchor"),
        _selector("device_class", NATIVE_SECTION, "native_contract:class_admits_the_point_and_names_no_unit"),
        _selector("receive_generation", NATIVE_SECTION, "graph:6.3:generation_never_rewrites_a_resource"),
    ],
}
FAULT_FACT = "thermal.status.terminal_unit_fault"
# The managed read table maps the general indoor fault bit alone to the terminal unit.
TERMINAL_FAULT = {
    "native_name": "indoor_unit_fault",
    "dictionary_label": "IDUTotalSta",
    "point": {
        "type": "1e",
        "coordinate": "0000",
        "kind": "bit",
        "bit": 0,
        "width": 1,
        "unit": None,
        "device_class": "indoor",
    },
    "signal": {"set": "Error", "clear": "Normal"},
    "association": "equipment_anchor",
    "target": {
        "fact": FAULT_FACT,
        "resource": TERMINAL,
        "dimension": "thermal.dimension.terminal_unit",
    },
    "conversion": "bit_to_fault_symbol",
    "symbols": {"set": f"{FAULT_FACT}.present", "clear": f"{FAULT_FACT}.clear"},
    "provenance": {"origin": "OriginNativeObservation", "assertion": "AssertionObserved"},
    "never_derived_from": [
        "system_fault_with_shutdown",
        "system_fault_without_shutdown",
        "system_fault_unrecoverable",
        "system_fault_recoverable",
        "other_bits_of_the_container",
    ],
    "never_targets": [ZONE, "thermal.status.fault", "thermal.status.heat_generator_fault"],
}
DEFAULT_REASON = "native_owner_has_not_stated_the_relation_observable"
REASONS = {
    "thermal.relation.circuit_zone": "circuit_membership_not_established_by_one_interface",
    "thermal.relation.refrigerant_circuit_member": "outdoor_module_to_refrigerant_circuit_not_established",
    "thermal.relation.system_member": "system_membership_not_established_by_one_interface",
}


def _read_row(point, device_class, subject, fact, conversion, symbols="", requires=()):
    """One row of the managed read table; symbols are value=suffix pairs of the fact."""
    kind = "bit" if point.endswith("b") else "byte"
    return (
        (point[:2], "00" + point[3:5], kind),
        {
            "device_class": device_class,
            "resource": f"resource.{subject}",
            "fact": fact,
            "conversion": conversion,
            "symbols": {value: f"{fact}.{suffix}" for value, suffix in (p.split("=") for p in symbols.split())},
            "requires": list(requires),
        },
    )


# Transcribed from ReadRows of the managed driver (driver/rows/gree/read.go), with the
# conditions that its evaluation adds. A trailing "b" marks a bit point.
AIR = "thermal.measurement.air_temperature"
CONDENSING = "thermal.measurement.refrigerant_condensing_temperature"
EVAPORATING = "thermal.measurement.refrigerant_evaporating_temperature"
READ_ROWS = dict((
    _read_row("21:00", "indoor", "terminal_unit", "thermal.mode.terminal_unit", "enumeration_to_symbol",
              "1=cool 2=dry 3=fan_only 4=heat", ["indoor_power_state"]),
    _read_row("1e:00b", "indoor", "terminal_unit", FAULT_FACT, "bit_to_fault_symbol", "0=clear 1=present"),
    _read_row("1f:04b", "indoor", "terminal_unit", "thermal.status.terminal_unit_operation", "bit_to_symbol",
              "0=idle 1=active"),
    _read_row("20:00", "indoor", "zone", AIR, "celsius_to_kelvin"),
    _read_row("73:00", "indoor", "zone", "thermal.setpoint.temperature_setpoint", "celsius_to_kelvin"),
    _read_row("20:09", None, "zone", "thermal.measurement.humidity", "percent_to_ratio"),
    _read_row("20:18", None, "zone", "thermal.measurement.humidity", "percent_to_ratio"),
    _read_row("21:51", "outdoor", "thermal_system", "thermal.mode.system", "enumeration_to_symbol",
              "1=off 2=cool 3=dry 4=fan_only 5=heat", ["master_outdoor_unit"]),
    _read_row("1f:51b", "outdoor", "thermal_system", "thermal.status.operation", "bit_to_symbol",
              "0=idle 1=active", ["master_outdoor_unit"]),
    _read_row("1e:51b", "outdoor", "thermal_system", "thermal.status.fault", "bit_to_symbol",
              "0=clear 1=present", ["master_outdoor_unit", "non_halt_flag"]),
    _read_row("1e:8ab", "outdoor", "heat_generator", "thermal.status.heat_generator_fault", "bit_to_symbol",
              "0=clear 1=present", ["non_halt_flag"]),
    _read_row("31:85", "outdoor", "heat_generator", "thermal.status.heat_generator_operation", "positive_capacity"),
    _read_row("31:91", "outdoor", "refrigerant_circuit", "thermal.measurement.refrigerant_high_side_pressure",
              "kilopascal_to_pascal"),
    _read_row("31:93", "outdoor", "refrigerant_circuit", "thermal.measurement.refrigerant_low_side_pressure",
              "kilopascal_to_pascal"),
    _read_row("20:50", "outdoor", "thermal_system", "thermal.measurement.outdoor_air_temperature",
              "celsius_to_kelvin", requires=["master_outdoor_unit"]),
    _read_row("20:51", "outdoor", "refrigerant_circuit", CONDENSING, "celsius_to_kelvin",
              requires=["master_outdoor_unit"]),
    _read_row("20:52", "outdoor", "refrigerant_circuit", EVAPORATING, "celsius_to_kelvin",
              requires=["master_outdoor_unit"]),
    _read_row("20:69", "outdoor", "refrigerant_circuit", CONDENSING, "celsius_to_kelvin"),
    _read_row("20:6a", "outdoor", "refrigerant_circuit", EVAPORATING, "celsius_to_kelvin"),
))
_WATER = "exact water sensor to DHW subject association"
_VALVE = "terminal-unit valve subject and ratio scale"
_SHAFT = "compressor: statement that operating frequency in Hz is shaft rotation rate"
_POWER = "electrical power: exact measurement point and flow direction"
_ENERGY = "electrical energy: exact counter scope, period, and reset behavior"
# The byte points for which the managed driver names why it derives no fact.
POINTS_WITHOUT_FACT = [
    {"type": point[:2], "coordinate": "00" + point[3:], "kind": "byte", "reason": reason}
    for reason, points in (
        (_WATER, "20:0e 20:0f 20:10 20:11"),
        (_VALVE, "78:59 78:5b 78:5d"),
        (_SHAFT, "28:89 28:b3 28:c1"),
        (_POWER, "14:04 14:14"),
        (_ENERGY, "14:06 14:08 14:0a 14:0c 14:10"),
    )
    for point in points.split()
]
OTHER_POINTS_REASON = "no established semantic binding"


def load(path):
    """Read a JSON file, rejecting a repeated member as the shared checker does."""
    return graph_rules.load_json(path)


def same(left, right):
    """Equal in value and type, so 0 never stands for false."""
    return json.dumps(left, sort_keys=True) == json.dumps(right, sort_keys=True)


def relation_dispositions(catalog):
    """Track every catalog relation that can name a published kind."""
    published = {resource["kind"] for resource in GRAPH["resources"]}
    rows = []
    for element in catalog["elements"]:
        if element["element_kind"] != "relation" or element["disposition"] != "member":
            continue
        name = element["ref"]["id"]
        attributes = element["attributes"]
        kinds = sorted(published & {*attributes["from_kinds"], *attributes["to_kinds"]})
        if kinds:
            row = {
                "definition": name,
                "published_kinds": kinds,
                "outcome": "unknown_not_absent",
                "reason": REASONS.get(name, DEFAULT_REASON),
            }
            if name == AIR_SUPPLY:
                row.update(
                    outcome="configured_if_declared",
                    reason="decoded_indoor_unit_with_explicit_zone_declaration",
                    otherwise="unknown_not_absent",
                )
            rows.append(row)
    return sorted(rows, key=lambda row: row["definition"])


def validate_graph(mapping, catalog):
    """Require the graph member and check it against section 15 and the catalog."""
    if "graph" not in mapping:
        raise ValueError("graph: member is required")
    failures = graph_rules.check(mapping, catalog)
    if failures:
        raise ValueError("graph: " + "; ".join(f"{error} {path}" for error, path in failures))
    graph = mapping["graph"]
    kinds = {resource["kind"] for resource in graph["resources"]}
    homes = {
        association: kind
        for kind, entry in IDENTITY["kinds"].items()
        for association in entry["associations"]
    }
    for row in mapping["rows"]:
        resource = row["target"]["resource"]
        if resource not in kinds:
            raise ValueError(f"{resource}: target resource is not published by the graph")
        if homes.get(row["association"]) != resource:
            raise ValueError(f"{row['association']}: association does not resolve to {resource}")
    if any(entry["classification"] != "provenance" for entry in graph["selectors"]):
        raise ValueError("graph: a selector is identity evidence only when its native owner says so")
    if not same(graph, GRAPH):
        raise ValueError("graph: differs from the published Gree resource and relation hand-off")
    if not same(mapping.get("identity"), IDENTITY):
        raise ValueError("identity: differs from the published identity basis and resolution")
    if not same(mapping.get("relation_dispositions"), relation_dispositions(catalog)):
        raise ValueError("relation_dispositions: differs from the configured air-supply and unknown dispositions")


def _encodable(text):
    try:
        text.encode("utf-8")
    except UnicodeEncodeError:
        return False
    return True


def resolve_resource(mapping, association, declaration):
    """Return the anchor an installer declaration names for an association, else None.

    The gateway allocates the ResourceID from this anchor. A native observation
    (interface, unit coordinate, slot position, display label) is retained as
    evidence and never enters the key. A declared parent would state a system or
    circuit membership this gate does not publish, so it supplies no resource.
    """
    homes = {
        name: kind
        for kind, entry in mapping["identity"]["kinds"].items()
        for name in entry["associations"]
    }
    kind = homes.get(association)
    slot = declaration.get("operator_slot")
    if (
        kind is None
        or declaration.get("kind") != kind
        or declaration.get("parent") is not None
        or not isinstance(slot, str)
        or not _encodable(slot)
        or not 0 < len(slot.encode("utf-8")) <= 128
        or unicodedata.normalize("NFC", slot) != slot
        or any(unicodedata.category(char) == "Cc" for char in slot)
    ):
        return None
    return {
        "kind": kind,
        "anchor_basis": "operator_slot",
        "anchor_source": "operator_label",
        "parent": None,
        "slot": slot,
        "key": (kind, None, slot),
        "system_membership": "unknown",
        "native_evidence": deepcopy(declaration.get("native") or {}),
    }


def resolve_air_supply(mapping, unit, device_class):
    """Evaluate synthetic unit-to-zone declarations within one configured instance.

    The class belongs to the configured unit. Endpoint keys stand for resource
    identities in this example. The driver validates the full instance
    configuration and the gateway allocates the public ResourceIDs.
    """
    if device_class != "indoor" or not isinstance(unit, dict):
        return []
    anchor = unit.get("anchor")
    declarations = unit.get("zones", [])
    if not isinstance(anchor, str) or not GREE_SLOT.fullmatch(anchor) or not isinstance(declarations, list):
        return []
    equipment = resolve_resource(mapping, "equipment_anchor", {"kind": TERMINAL, "operator_slot": anchor})
    if equipment is None:
        return []

    relations = []
    zones = set()
    for association in declarations:
        if not isinstance(association, dict):
            return []
        slot = association.get("zone")
        basis = association.get("basis")
        if (
            not isinstance(slot, str)
            or not GREE_SLOT.fullmatch(slot)
            or slot in zones
            or not isinstance(basis, str)
            or not basis
        ):
            return []
        zone = resolve_resource(mapping, "zones", {"kind": ZONE, "operator_slot": slot})
        if zone is None:
            return []
        zones.add(slot)
        relations.append({
            "definition": AIR_SUPPLY,
            "from": equipment["key"],
            "to": zone["key"],
            "basis_class": "configuration",
            "basis": {"kind": ZONE_EVIDENCE, "declaration": basis},
        })
    return relations


def validate_target(row, field, units, key):
    target = row["target"]
    if units is None or units != (row["point"]["unit"], target.get("unit")):
        raise ValueError(f"{key}: conversion unit mismatch")
    if field["kind"] == "quantity":
        if target.get("unit") != field["unit"] or "symbol" in target:
            raise ValueError(f"{key}: invalid quantity target")
        return
    if "symbols" in row:
        symbols = [*row["symbols"].values(), *([row["power_off_symbol"]] if "power_off_symbol" in row else [])]
        valid = "symbol" not in target and bool(row["symbols"])
    else:
        symbols = [target.get("symbol")]
        valid = True
    if (
        not valid
        or field["kind"] != "symbol"
        or "unit" in target
        or any(symbol not in field["symbols"] for symbol in symbols)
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
    validate_graph(mapping, catalog)
    validate_terminal_unit_fault(mapping, fields, catalog)
    validate_read_rows(mapping)
    return fields


def _point_key(point):
    return (point["type"], point["coordinate"], point["kind"])


def _stated(entry):
    """What one record entry states in the terms of the managed read table."""
    point, target = entry["point"], entry["target"]
    symbols = entry.get("symbols", {})
    if entry["conversion"] == "bit_to_fault_symbol":
        symbols = {"0": symbols.get("clear"), "1": symbols.get("set")}
    return {
        "device_class": point["device_class"],
        "resource": target["resource"],
        "fact": target["fact"],
        "conversion": entry["conversion"],
        "symbols": symbols,
        "requires": entry.get("requires", []),
    }


def validate_read_rows(mapping):
    """One record entry for each managed read row, and each named point without a fact."""
    entries = [*mapping["rows"], mapping["terminal_unit_fault"]]
    stated = {_point_key(entry["point"]): _stated(entry) for entry in entries}
    if len(stated) != len(entries) or set(stated) != set(READ_ROWS):
        differing = sorted(set(stated) ^ set(READ_ROWS))
        raise ValueError(f"rows: not one entry for each managed read row: {differing}")
    for key, expected in READ_ROWS.items():
        if not same(stated[key], expected):
            raise ValueError(f"{key}: differs from the managed read row")
    for entry in mapping["rows"]:
        point = entry["point"]
        if point["kind"] == "bit" and point.get("bit") != int(point["coordinate"], 16) % 8:
            raise ValueError(f"{_point_key(point)}: bit does not match the coordinate")
        off = entry.get("power_off_symbol")
        if off != ("thermal.mode.terminal_unit.off" if "indoor_power_state" in entry.get("requires", []) else None):
            raise ValueError(f"{_point_key(point)}: power-off symbol differs from the managed read row")
    if not same(mapping.get("points_without_fact"), POINTS_WITHOUT_FACT):
        raise ValueError("points_without_fact: differs from the points the managed driver names")
    if mapping.get("other_points_reason") != OTHER_POINTS_REASON:
        raise ValueError("other_points_reason: differs from the managed driver")


def _point_cell(point):
    return f"`{point['type']}:{point['coordinate'][2:]}` {point['kind']}"


def page_rows(mapping):
    """The table rows that the page must state for the record."""
    rows = []
    for entry in [*mapping["rows"], mapping["terminal_unit_fault"]]:
        stated = _stated(entry)
        unit = entry["target"].get("unit")
        if unit:
            values = f"`{stated['conversion']}` to `{unit}`"
        elif stated["symbols"]:
            values = ", ".join(f"{value} `{symbol.rsplit('.', 1)[1]}`" for value, symbol in stated["symbols"].items())
        else:
            values = f"above zero `{entry['target']['symbol'].rsplit('.', 1)[1]}`"
        cells = (
            _point_cell(entry["point"]),
            stated["device_class"] or "any decoded",
            f"`{stated['resource']}`",
            f"`{stated['fact']}`",
            values,
            ", ".join(f"`{name}`" for name in stated["requires"]) or "none",
        )
        rows.append("| " + " | ".join(cells) + " |")
    absent = [f"| {_point_cell(point)} | {point['reason']} |" for point in mapping["points_without_fact"]]
    return {"## Read rows": rows, "## Points without a fact": absent}


def validate_page(mapping, page):
    """Require the page's two tables to hold exactly the record's rows."""
    for heading, expected in page_rows(mapping).items():
        _, found, section = page.partition(f"\n{heading}\n")
        stated = [line for line in section.partition("\n## ")[0].splitlines() if line.startswith("| `")]
        if not found or sorted(stated) != sorted(expected):
            raise ValueError(f"page: {heading[3:]} differ from the record")


def _fault_members(catalog, target):
    """Return the catalog fact, dimension and resource kind a fault target names."""
    pack = {"id": "helianthus.pack.thermal", "version": "1.0.0"}
    owner = {"kind": "pack", "pack": pack}
    core = {"kind": "core", "contract": "helianthus.semantic.kernel/v1"}
    wanted = {
        ("fact", target["fact"]): ("fact", owner),
        ("dimension", target["dimension"]): ("dimension", owner),
        ("resource_kind", target["resource"]): ("resource", core),
    }
    found = {}
    for element in catalog["elements"]:
        ref = element["ref"]
        name, expected = wanted.get((element["element_kind"], ref["id"]), (None, None))
        if (
            name
            and element["disposition"] == "member"
            and ref["version"] == pack["version"]
            and ref["owner"] == expected
        ):
            found[name] = element
    return found.get("fact"), found.get("dimension"), found.get("resource")


def validate_terminal_unit_fault(mapping, fields, catalog):
    """Check the indoor fault bit against the pack field, catalog fact and graph kind."""
    entry = mapping.get("terminal_unit_fault")
    if not same(entry, TERMINAL_FAULT):
        raise ValueError("terminal_unit_fault: differs from the published indoor fault correspondence")
    point = entry["point"]
    key = (point["type"], point["coordinate"], point["kind"])
    if key in {(row["point"]["type"], row["point"]["coordinate"], row["point"]["kind"]) for row in mapping["rows"]}:
        raise ValueError(f"{key}: duplicate point")
    target = entry["target"]
    field = fields.get(target["fact"])
    fact, dimension, resource = _fault_members(catalog, target)
    if field is None or fact is None or dimension is None or resource is None:
        raise ValueError(f"{key}: unknown thermal target")
    subject = fact["attributes"]["subject"]
    symbols = [entry["symbols"]["clear"], entry["symbols"]["set"]]
    if (
        field["kind"] != "symbol"
        or field["dimension"] != target["dimension"]
        or sorted(field["symbols"]) != sorted(symbols)
        or fact["attributes"]["value_kind"] != "symbol"
        or subject["status"] != "resolved"
        or subject["dimension"] != dimension["ref"]
        or subject["kind"] != target["resource"]
        or dimension["attributes"]["resource_kind"] != target["resource"]
    ):
        raise ValueError(f"{key}: target subject, dimension or symbol mismatch")
    homes = {
        association: kind
        for kind, home in IDENTITY["kinds"].items()
        for association in home["associations"]
    }
    if homes.get(entry["association"]) != target["resource"]:
        raise ValueError(f"{entry['association']}: association does not resolve to {target['resource']}")


def bound(field, side):
    limit = field["bounds"][side]
    return Fraction(int(limit["coefficient"])) * Fraction(10) ** limit["exponent10"]


def _member(scope, point):
    return "point.{}.{}.{}.{}.{}".format(
        scope["family"], scope["unit"], point["type"], point["coordinate"], point["kind"]
    )


def _current_body(record, scope, point):
    """The body of a complete, good record of this point in the current scope, else None."""
    if (
        record is None
        or scope["family"] not in {"data", "addressed_data"}
        or not scope["receive_generation"]
        or record.get("interface_instance") != scope["interface_instance"]
        or record.get("member") != _member(scope, point)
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
        or (body.get("unit") or None) != point["unit"]
        or not body.get("received_at")
        or not isinstance(raw, list)
        or len(raw) != point["width"]
        or any(type(byte) is not int or not 0 <= byte <= 255 for byte in raw)
        or not isinstance(value, str)
        or not re.fullmatch(r"-?[0-9]+(?:/[1-9][0-9]*)?", value)
    ):
        return None
    if point["kind"] == "bit" and (value not in ("0", "1") or (raw[0] >> point["bit"]) & 1 != int(value)):
        return None
    return body


POWER_POINT = {
    "type": "1f", "coordinate": "0000", "kind": "bit", "bit": 0, "width": 1,
    "unit": None, "device_class": "indoor",
}


def _symbol(row, body, scope, companions):
    """The symbol of an enumeration or flag row with its conditions, else None."""
    requires = row.get("requires", [])
    value = body["value"]
    if "indoor_power_state" in requires:
        power = _current_body(companions.get("indoor_power_state"), scope, POWER_POINT)
        if power is None:
            return None
        if power["value"] == "0":
            return row["power_off_symbol"]
    if "non_halt_flag" in requires and value == "0":
        point = row["point"]
        coordinate = int(point["coordinate"], 16) + 1
        flag = {**point, "coordinate": f"{coordinate:04x}", "bit": coordinate % 8}
        other = _current_body(companions.get("non_halt_flag"), scope, flag)
        if other is None:
            return None
        value = other["value"]
    if not body.get("enumeration"):
        return None
    return row["symbols"].get(value)


def _value(row, body, scope, companions, field):
    """The semantic value of a current record: a symbol or a quantity inside the field bounds."""
    if "symbols" in row:
        return _symbol(row, body, scope, companions)
    number = Fraction(body["value"])
    conversion = row["conversion"]
    if conversion == "positive_capacity":
        return row["target"]["symbol"] if number > 0 else None
    if conversion == "celsius_to_kelvin":
        result = number + Fraction("273.15")
    elif conversion == "kilopascal_to_pascal":
        result = number * 1000
    else:
        result = number / 100
    if not bound(field, "minimum") <= result <= bound(field, "maximum"):
        return None
    return result


def project(row, record, scope, placement, field, companions=None):
    """Evaluate one synthetic record with an already resolved placement.

    companions holds the second record a condition names: the indoor power state
    or the non-halt fault flag, from the same unit and receive generation.
    """
    body = _current_body(record, scope, row["point"])
    if body is None:
        return None
    if "master_outdoor_unit" in row.get("requires", []) and scope["unit"] != MASTER_OUTDOOR_UNIT:
        return None
    association = placement.get(row["association"], {})
    if not association.get("subject") or not association.get("basis") or association.get("priority") is None:
        return None

    target = dict(row["target"])
    result = _value(row, body, scope, companions or {}, field)
    if result is None:
        return None
    if "symbols" in row:
        target["symbol"] = result

    provenance = deepcopy(row["provenance"])
    certificate = provenance.get("certification")
    if certificate:
        digest = hashlib.sha256(certificate["statement"].encode("utf-8")).hexdigest()
        certificate["digest"] = f"sha256:{digest}"
    return {
        "target": target,
        "subject": association["subject"],
        "value": result,
        "provenance": provenance,
        "native_record": deepcopy(record),
        "association": dict(association),
    }


def _usable_generation(value):
    """A receive generation is a non-blank string or a non-Boolean integer."""
    if isinstance(value, str):
        return bool(value.strip())
    return type(value) is int


def project_terminal_unit_fault(mapping, record, scope, equipment):
    """Evaluate one synthetic indoor fault record for one configured indoor unit.

    The equipment names the interface instance, the configured unit coordinate,
    its anchor, its class and the declared source priority. The interface
    instance and the coordinate must be the ones the observation came from, so a
    unit's record never reaches another unit's anchor, including a unit with the
    same coordinate on another interface. The subject is the terminal unit that anchor allocates. The
    bit is read alone: no other flag, zone or system source supplies this value.
    """
    entry = mapping["terminal_unit_fault"]
    point = entry["point"]
    if not isinstance(scope, dict):
        return None
    unit = scope.get("unit")
    generation = scope.get("receive_generation")
    interface = scope.get("interface_instance")
    if (
        not isinstance(record, dict)
        or not isinstance(equipment, dict)
        or not isinstance(scope.get("family"), str)
        or scope["family"] not in {"data", "addressed_data"}
        or not isinstance(unit, str)
        or not UNIT_COORDINATE.fullmatch(unit)
        or not _usable_generation(generation)
        or not _usable_generation(record.get("receive_generation"))
        or not isinstance(interface, str)
        or not interface
    ):
        return None
    member = "point.{}.{}.{}.{}.{}".format(
        scope["family"], unit, point["type"], point["coordinate"], point["kind"]
    )
    if (
        record.get("interface_instance") != interface
        or record.get("member") != member
        or record.get("receive_generation") != generation
    ):
        return None
    anchor = equipment.get("anchor")
    subject = resolve_resource(mapping, entry["association"], {"kind": TERMINAL, "operator_slot": anchor})
    if (
        subject is None
        or not isinstance(anchor, str)
        or not GREE_SLOT.fullmatch(anchor)
        or equipment.get("interface_instance") != interface
        or equipment.get("unit") != unit
        or equipment.get("class") != point["device_class"]
        or type(equipment.get("priority")) is not int
    ):
        return None

    body = record.get("body")
    if not isinstance(body, dict):
        return None
    raw = body.get("raw")
    label = body.get("enumeration")
    if (
        body.get("validity") != "good"
        or body.get("label_only") is not False
        or body.get("conflict")
        or body.get("device_class") != point["device_class"]
        or body.get("unit", "") != ""
        or not isinstance(body.get("received_at"), str)
        or not body["received_at"].strip()
        or not isinstance(raw, list)
        or len(raw) != point["width"]
        or any(type(byte) is not int or not 0 <= byte <= 255 for byte in raw)
        or body.get("value") not in ("0", "1")
        or (raw[0] >> point["bit"]) & 1 != int(body["value"])
        or label != entry["signal"]["set" if body["value"] == "1" else "clear"]
    ):
        return None
    token = entry["symbols"]["set" if body["value"] == "1" else "clear"]
    return {
        "target": {**entry["target"], "symbol": token},
        "subject": subject["key"],
        "value": token,
        "source_priority": equipment["priority"],
        "provenance": deepcopy(entry["provenance"]),
        "native_record": deepcopy(record),
        "association": entry["association"],
    }


def main():
    mapping = load(MAPPING)
    validate_mapping(mapping, load(THERMAL)["catalog"], load(CATALOG))
    validate_page(mapping, MAPPING.with_suffix(".md").read_text(encoding="utf-8"))
    print(
        f"Gree VRF thermal correspondence: {len(READ_ROWS)} managed read rows, "
        f"{len(POINTS_WITHOUT_FACT)} points without a fact, the page tables "
        "and configured air-supply graph checked"
    )


if __name__ == "__main__":
    main()
