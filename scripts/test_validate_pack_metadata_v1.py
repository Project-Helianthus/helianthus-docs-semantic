#!/usr/bin/env python3
"""Negative and query-isolation controls for pack metadata v1."""
import copy, importlib.util, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("pack_metadata", ROOT / "scripts" / "validate_pack_metadata_v1.py")
module = importlib.util.module_from_spec(SPEC); sys.modules[SPEC.name] = module; SPEC.loader.exec_module(module)
SCHEMA_SPEC = importlib.util.spec_from_file_location("pack_metadata_schema", ROOT / "scripts" / "validate_pack_metadata_schema_v1.py")
schema_module = importlib.util.module_from_spec(SCHEMA_SPEC); sys.modules[SCHEMA_SPEC.name] = schema_module; SCHEMA_SPEC.loader.exec_module(schema_module)
def rejects(document):
    try: module.validate(document)
    except ValueError as error:
        if "metadata differs" not in str(error): raise AssertionError(error)
    else: raise AssertionError("mutation accepted")
def schema_rejects(document):
    try: schema_module.validate_document(document)
    except ValueError: return
    raise AssertionError("raw schema mutation accepted")
RELEASE_IDS = {"pv.operation.set_active_power_limit", "evse.operation.set_allocated_current"}


def operations(document):
    return (item for pack in document["packs"] for item in pack["operations"])


def check_release_metadata(baseline):
    catalog = module.load(module.element_catalog.CATALOG)
    declared = {entry["ref"]["id"]: entry["attributes"]["release"] for entry in catalog["elements"]
                if "release" in entry["attributes"]}
    published = {item["ref"]["id"]: item["release"] for item in operations(baseline) if "release" in item}
    assert set(declared) == set(published) == RELEASE_IDS
    assert published == declared
    schema_module.validate_document(baseline)
    for ident in sorted(RELEASE_IDS):
        assert published[ident]["argument"]["value"] is False
        for mutate in (
            lambda item: item["release"]["argument"].update(value=True),
            lambda item: item["release"]["argument"].update(value=0),
            lambda item: item["release"]["argument"].update(value_kind="quantity"),
            lambda item: item["release"]["argument"].pop("value"),
            lambda item: item["release"]["argument"].pop("value_kind"),
            lambda item: item["release"]["argument"].update(extra=False),
            lambda item: item["release"].pop("argument"),
            lambda item: item["release"].update(effect={}),
        ):
            candidate = copy.deepcopy(baseline)
            mutate(next(item for item in operations(candidate) if item["ref"]["id"] == ident))
            rejects(candidate)
            schema_rejects(candidate)
        candidate = copy.deepcopy(baseline)
        next(item for item in operations(candidate) if item["ref"]["id"] == ident).pop("release")
        rejects(candidate)
    candidate = copy.deepcopy(baseline)
    next(item for item in operations(candidate) if item["ref"]["id"] not in RELEASE_IDS)["release"] = published[sorted(RELEASE_IDS)[0]]
    rejects(candidate)
    # Exercise the type-sensitive const independently of the boolean type check.
    assert schema_module.validate(False, {"const": False}, {}) is None
    try:
        schema_module.validate(0, {"const": False}, {})
    except ValueError as error:
        assert str(error) == "$: const"
    else:
        raise AssertionError("numeric zero matched the boolean const")
    print("PV and EVSE release literals: catalog parity and closed-shape mutations PASS")


def check_phase_current_metadata(baseline):
    for role in ("allocated", "recommended"):
        operation_id = f"evse.operation.set_{role}_current_phase"
        operation = next(item for item in operations(baseline) if item["ref"]["id"] == operation_id)
        current = f"evse.limit.{role}_current_phase"
        assert operation["argument"]["id"] == current + "_active"
        assert operation["service"]["id"] == "evse.service.phase"
        assert [item["id"] for item in operation["parameters"]] == [current]
        assert "release" not in operation
        for path, changed in (
            (("id",), "evse.limit.allocated_current"),
            (("version",), "9.9.9"),
            (("pack", "id"), "helianthus.pack.other"),
            (("pack", "version"), "9.9.9"),
        ):
            candidate = copy.deepcopy(baseline)
            parameter = next(item for item in operations(candidate)
                             if item["ref"]["id"] == operation_id)["parameters"][0]
            for component in path[:-1]:
                parameter = parameter[component]
            parameter[path[-1]] = changed
            rejects(candidate)
        candidate = copy.deepcopy(baseline)
        next(item for item in operations(candidate) if item["ref"]["id"] == operation_id).pop("parameters")
        rejects(candidate)
    print("phase current metadata: 10 parameter mutations rejected")


def check_coordination_metadata(baseline):
    cases = {
        "change_vehicle_power_curve": "key.series",
        "change_vehicle_tariff_description": "key.tariff",
        "change_vehicle_incentives": "key.tariff",
    }
    for name, root in cases.items():
        ident = "evse.operation." + name
        operation = next(item for item in operations(baseline) if item["ref"]["id"] == ident)
        assert operation["service"]["id"] == "evse.service.vehicle"
        assert operation["capability"]["id"] == "evse.capability." + name
        assert operation["effect"]["id"] == "evse.effect." + name
        assert "release" not in operation
        root_field = "evse.coordination." + root
        position = next(i for i, item in enumerate(operation["parameters"]) if item["id"] == root_field)
        for path, replacement in (
            (("pack", "id"), "wrong.pack"),
            (("pack", "version"), "0.0.0"),
            (("id",), "evse.coordination.key.time_slot"),
            (("version",), "0.0.0"),
        ):
            wrong = copy.deepcopy(baseline)
            changed = next(item for item in operations(wrong) if item["ref"]["id"] == ident)
            parameter = changed["parameters"][position]
            target = parameter["pack"] if path[0] == "pack" else parameter
            target[path[-1]] = replacement
            rejects(wrong)
    print("vehicle coordination metadata: 12 root-selector reference mutations rejected")


def check_event_metadata(baseline):
    """Each pack lists the events that the catalog gives it, by exact reference.

    Identity fields and the production mutation each case catches: pack id and
    pack version, an event attributed to another pack or pack version;
    definition id, an event under another name; definition version, an event
    under another version. A dropped, repeated or reordered event is caught too.
    """
    catalog = module.load(module.element_catalog.CATALOG)["elements"]
    expected = sorted(
        (entry["ref"]["owner"]["pack"]["id"], entry["ref"]["owner"]["pack"]["version"],
         entry["ref"]["id"], entry["ref"]["version"])
        for entry in catalog if entry["element_kind"] == "event"
    )
    exported = sorted(module.key(item) for pack in baseline["packs"] for item in pack["events"])
    assert exported == expected
    registry = module.Registry(baseline["packs"])
    assert all(registry.has_definition(item) for pack in baseline["packs"] for item in pack["events"])
    index = next(i for i, pack in enumerate(baseline["packs"]) if len(pack["events"]) > 1)
    for path, value in (
        (("pack", "id"), "helianthus.pack.other"),
        (("pack", "version"), "0.0.0"),
        (("id",), "wrong.event"),
        (("version",), "0.0.0"),
    ):
        candidate = copy.deepcopy(baseline)
        target = candidate["packs"][index]["events"][0]
        for segment in path[:-1]:
            target = target[segment]
        target[path[-1]] = value
        rejects(candidate)
    for mutate in (
        lambda events: events.pop(),
        lambda events: events.append(copy.deepcopy(events[-1])),
        lambda events: events.reverse(),
    ):
        candidate = copy.deepcopy(baseline)
        mutate(candidate["packs"][index]["events"])
        rejects(candidate)
    candidate = copy.deepcopy(baseline)
    candidate["packs"][index].pop("events")
    schema_rejects(candidate)
    print(f"event metadata: {len(expected)} events, 8 mutations REJECTED")


def main():
    baseline = module.load(module.FIXTURE); module.validate(baseline); registry = module.Registry(baseline["packs"])
    check_event_metadata(baseline)
    check_release_metadata(baseline)
    check_phase_current_metadata(baseline)
    check_coordination_metadata(baseline)
    packs = registry.packs(); packs[0]["id"] = "mutated"; assert registry.packs()[0]["id"] != "mutated"
    field = baseline["packs"][0]["fields"][0]; unit = registry.canonical_unit(field["ref"])
    if unit: unit["id"] = "mutated"; assert registry.canonical_unit(field["ref"])["id"] != "mutated"
    typed_relation_probes = 0
    for pack in baseline["packs"]:
        services = {item["ref"]["id"]: item for item in pack["services"]}
        for capability in pack["capabilities"]:
            service = services[capability["service"]["id"]]
            matching = next((item for item in pack["fields"] if item["dimension"] == service["fact_key_dimension"]), None)
            if matching:
                assert registry.field_matches(matching["ref"], service["ref"], capability["ref"])
                for path, value in (
                    (("pack", "id"), "wrong.pack"),
                    (("pack", "version"), "0.0.0"),
                    (("id",), "wrong.definition"),
                    (("version",), "0.0.0"),
                ):
                    wrong = copy.deepcopy(matching["ref"])
                    target = wrong
                    for segment in path[:-1]: target = target[segment]
                    target[path[-1]] = value
                    assert not registry.field_matches(wrong, service["ref"], capability["ref"])
                    typed_relation_probes += 1
        for operation in pack["operations"]:
            assert registry.operation_matches(operation["ref"], operation["capability"], operation["service"], operation["argument"], operation["effect"])
            wrong = copy.deepcopy(operation["effect"]); wrong["id"] += ".wrong"
            assert not registry.operation_matches(operation["ref"], operation["capability"], operation["service"], operation["argument"], wrong)
    assert typed_relation_probes == 708
    print(f"FieldMatches typed-reference probes: {typed_relation_probes} REJECTED")
    unknown = copy.deepcopy(baseline["packs"][0]["definitions"][0]); unknown["version"] = "0.0.0"
    assert not registry.has_definition(unknown) and registry.canonical_unit(unknown) is None
    for name, mutate in (
        ("schema_missing_ref", lambda d: d["packs"][0]["fields"][0].pop("ref")),
        ("schema_malformed_ref", lambda d: d["packs"][0]["services"][0]["ref"].update(extra="forbidden")),
        ("schema_malformed_operation", lambda d: d["packs"][0]["operations"][0].pop("effect") if d["packs"][0]["operations"] else d["packs"][1]["operations"][0].pop("effect")),
        ("schema_extra_pack", lambda d: d["packs"].append(copy.deepcopy(d["packs"][0]))),
        ("schema_incorrect_pack", lambda d: d["packs"][0]["pack"].update(id="helianthus.pack.unknown")),
    ):
        candidate = copy.deepcopy(baseline); mutate(candidate); schema_rejects(candidate); print(f"{name}: REJECTED")
    for name, mutate in (
        ("wrong_version", lambda d: d["packs"][0]["definitions"][0].update(version="9.0.0")),
        ("wrong_unit", lambda d: next(field["canonical_unit"] for field in d["packs"][0]["fields"] if field["canonical_unit"]).update(id="unit.missing")),
        ("cross_pack", lambda d: d["packs"][0]["capabilities"][0]["service"].update(pack=d["packs"][1]["pack"])),
        ("duplicate", lambda d: d["packs"][0]["definitions"].append(copy.deepcopy(d["packs"][0]["definitions"][0]))),
        ("operation_shape", lambda d: d["packs"][0]["operations"] and d["packs"][0]["operations"][0].update(argument=d["packs"][0]["fields"][0]["ref"])),
        ("order", lambda d: d["packs"].reverse()),
    ):
        candidate = copy.deepcopy(baseline); mutate(candidate); rejects(candidate); print(f"{name}: REJECTED")
    print("deep_copy_queries: PASS")
if __name__ == "__main__": main()
