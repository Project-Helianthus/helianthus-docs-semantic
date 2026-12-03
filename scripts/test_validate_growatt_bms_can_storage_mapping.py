#!/usr/bin/env python3
"""Mutation controls for the low-voltage BMS CAN storage mapping gate."""
import copy
import importlib.util
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location(
    "can_storage_gate",
    ROOT / "scripts/validate_growatt_bms_can_storage_mapping.py",
)
gate = importlib.util.module_from_spec(SPEC)
sys.modules[SPEC.name] = gate
SPEC.loader.exec_module(gate)


def reject(change, error):
    """Apply one mutation and require the named refusal."""
    document = copy.deepcopy(gate.load())
    change(document)
    try:
        gate.validate_contract(document)
    except ValueError as exc:
        if error not in str(exc):
            raise AssertionError(f"{error}: {exc}") from exc
    else:
        raise AssertionError(f"{error} accepted")
    print(f"{error}: REJECTED")


def reject_path(path, error):
    """Require a path that is missing or not a gate to be refused."""
    try:
        gate.validate_file(path)
    except ValueError as exc:
        if error not in str(exc):
            raise AssertionError(f"{error}: {exc}") from exc
    else:
        raise AssertionError(f"{error} accepted")
    print(f"{error}: REJECTED")


def row(document, profile, source):
    """Return one profile field."""
    found = document["profiles"]
    profile_row = next(item for item in found if item["id"] == profile)
    return next(item for item in profile_row["fields"] if item["source"] == source)


def set_member(profile, source, member, value):
    """Replace one member of one field."""
    def change(document):
        row(document, profile, source)[member] = value
    return change


def test_missing_and_malformed():
    """A missing path and a malformed document are refused before mapping.

    The inputs live in a fresh temporary directory, so a clean checkout runs the check.
    """
    with tempfile.TemporaryDirectory() as scratch:
        reject_path(Path(scratch) / "missing-can-storage-gate.json", "missing gate")
        malformed = Path(scratch) / "malformed-can-storage-gate.json"
        malformed.write_text("{", encoding="utf-8")
        reject_path(malformed, "malformed gate")


def test_positive():
    """The published gate, its page and its worked conversions agree."""
    gate.validate_file(gate.PATH)
    print("published-gate: PASS")


def test_header_and_identity():
    """Each header and identity member is refused when it changes alone."""
    reject(lambda document: document.update(contract="other"), "contract")
    reject(lambda document: document.update(mapping_id="other"), "mapping_id")
    reject(lambda document: document.update(status="draft"), "status")
    reject(lambda document: document["pack"].update(id="helianthus.pack.other"), "id")
    reject(lambda document: document["pack"].update(version="1.2.0"), "version")
    reject(lambda document: document["native_contract"]["qualification"].update(outbound_allowed=True), "qualification")
    reject(lambda document: document["native_contract"].update(admission="open"), "native_contract")
    reject(lambda document: document["identity"]["asset_id"].update(required=False), "asset_id")
    reject(lambda document: document["identity"]["asset_id"].update(source="unit"), "asset_id")
    reject(lambda document: document["identity"]["asset_id"].update(non_secret=False), "asset_id")
    reject(lambda document: document["identity"]["asset_id"].update(forbidden_derivations=["vendor"]), "asset_id")
    reject(lambda document: document["identity"]["source_id"].update(distinct_from="profile"), "source_id")
    reject(lambda document: document["identity"]["source_id"].update(required=False), "source_id")
    reject(lambda document: document["identity"]["source_id"].update(source="unit"), "source_id")
    reject(lambda document: document["identity"]["source_id"].update(non_secret=False), "source_id")
    reject(lambda document: document["identity"]["source_id"].update(forbidden_derivations=["vendor"]), "source_id")
    reject(lambda document: document["identity"]["binding_id"].update(stable_inputs=["asset_id"]), "binding_id")
    reject(lambda document: document["identity"]["binding_id"].update(required=False), "binding_id")
    reject(lambda document: document["identity"]["binding_id"].update(source="unit"), "binding_id")
    reject(lambda document: document["identity"]["binding_id"].update(non_secret=False), "binding_id")
    reject(lambda document: document["identity"]["resources"]["pack"].update(dimension="storage.dimension.cell"), "resources")
    reject(lambda document: document["identity"]["resources"]["pack"].update(source="asset_id"), "resources")
    reject(lambda document: document["identity"]["resources"]["pack"].update(required=False), "resources")
    reject(lambda document: document["identity"].update(native_identity_evidence=["interface"]), "native_identity_evidence")
    reject(lambda document: document["identity"].update(failure="continue"), "failure")
    reject(lambda document: document["lifecycle"].update(admission="best_effort"), "lifecycle")
    reject(lambda document: document.update(unsupported=["other"]), "unsupported")


def alternate(member, current):
    """A different value for one field member."""
    if member == "disposition":
        return "mapped" if current != "mapped" else "waiting"
    if member == "emitted":
        return not current
    if member == "grade":
        return "Unknown" if current != "Unknown" else "Proven"
    if member == "qualifiers":
        return [] if current else [{"name": "bank", "role": "other"}]
    if member == "conversion":
        return None if current else {"rule": "other"}
    if member == "loss":
        return [] if current else [{"kind": "policy", "reversible": False}]
    if current:
        return None
    return "other"


def set_package_member(index, member, value):
    """Replace one member of one package E row."""
    def change(document):
        document["package_e_elements"][index][member] = value
    return change


def flip(profile, source, member):
    """Replace one member with a different value."""
    def change(document):
        field = row(document, profile, source)
        field[member] = alternate(member, field[member])
    return change


def test_profile_and_field_members():
    """Each profile id and each field-key member is refused when it changes alone."""
    reject(lambda document: document["profiles"][0].update(id="other"), "profile")
    reject(lambda document: document["profiles"][0].update(selector="other"), "profile")
    reject(lambda document: document["profiles"][0]["fields"].pop(), "source")
    samples = (
        ("v1_04", "pack_voltage"),
        ("v1_04", "charge_voltage_limit"),
        ("v1_04", "remaining_capacity"),
    )
    members = (
        "source", "frame", "native_unit", "element", "dimension", "qualifiers",
        "conversion", "disposition", "grade", "subject_kind", "measurement_point",
        "loss", "emitted", "package_e", "reason",
    )
    for profile, source in samples:
        for member in members:
            reject(flip(profile, source, member), member)
    reject(set_member("v1_04", "cell_voltage", "qualifiers", [{"name": "bank", "role": "caller_resolved_bank"}]), "qualifiers")
    reject(set_member("link", "cell_voltage", "qualifiers", [{"name": "slot", "role": "module_source"}]), "qualifiers")
    reject(set_member("pcs_parallel", "summary_current", "qualifiers", []), "qualifiers")


def test_conversions_and_package_e():
    """The four unit-rule conversions and each package E element are refused when altered."""
    reject(lambda document: row(document, "v1_04", "pack_voltage").update(element="storage.energy.charged"), "element")
    soc = ("v1_04", "state_of_charge")
    reject(lambda document: row(document, *soc)["conversion"]["factor"].update(coefficient="2"), "conversion")
    reject(lambda document: row(document, *soc)["conversion"]["offset"].update(coefficient="1"), "conversion")
    temperature = ("v1_04", "maximum_cell_temperature")
    reject(lambda document: row(document, *temperature)["conversion"]["offset"].update(coefficient="0"), "conversion")
    saved = copy.deepcopy(gate.UNIT_CONVERSION)
    gate.UNIT_CONVERSION[("kWh", "unit.joule")]["factor"]["coefficient"] = "1"
    try:
        reject(lambda document: None, "kilowatt_hour_times_3600000")
    finally:
        gate.UNIT_CONVERSION.clear()
        gate.UNIT_CONVERSION.update(saved)
    saved = copy.deepcopy(gate.UNIT_CONVERSION)
    gate.UNIT_CONVERSION[("Ah", "unit.ampere_hour")]["factor"]["coefficient"] = "1000"
    try:
        reject(lambda document: None, "ampere_hour_unchanged")
    finally:
        gate.UNIT_CONVERSION.clear()
        gate.UNIT_CONVERSION.update(saved)
    saved = copy.deepcopy(gate.UNIT_CONVERSION)
    gate.UNIT_CONVERSION[("%", "unit.ratio")]["factor"]["exponent10"] = 0
    try:
        reject(lambda document: None, "percent_over_100")
    finally:
        gate.UNIT_CONVERSION.clear()
        gate.UNIT_CONVERSION.update(saved)
    saved = copy.deepcopy(gate.UNIT_CONVERSION)
    gate.UNIT_CONVERSION[("degC", "unit.kelvin")]["offset"]["coefficient"] = "0"
    try:
        reject(lambda document: None, "celsius_plus_273_15")
    finally:
        gate.UNIT_CONVERSION.clear()
        gate.UNIT_CONVERSION.update(saved)
    reject(lambda document: document["package_e_elements"].pop(), "package_e_elements")
    for index, item in enumerate(gate.load()["package_e_elements"]):
        reject(set_package_member(index, "element", item["element"] + "_other"), "package_e_elements")
        reject(set_package_member(index, "concern", "other"), "package_e_elements")
        reject(set_package_member(index, "dimension", "module"), "package_e_elements")
    reject(lambda document: document["field_rules"][0].update(target="storage.pack.power"), "field_rules")
    reject(lambda document: document["graph"]["resources"][0].update(kind="resource.not_a_catalog_kind"), "kind_not_member")
    reject(lambda document: document.update(plane="physical"), "plane_membership_stated")
    reject(lambda document: document["graph"]["resources"][0].update(planes=["physical"]), "plane_membership_stated")


def test_module_source_is_not_pack():
    """A module-sourced state of charge is withheld, and publishing it as the pack's is refused."""
    field = row(gate.load(), "link", "fine_state_of_charge")
    if field["emitted"] or field["disposition"] != "not_admitted" or field["dimension"] != "module":
        raise AssertionError("link fine_state_of_charge is published as the pack's state of charge")
    if field["reason"] != "module_report_is_not_the_pack":
        raise AssertionError("link fine_state_of_charge reason")
    print("link fine_state_of_charge withheld: PASS")

    def as_pack(document):
        found = row(document, "link", "fine_state_of_charge")
        found.update(
            element="storage.state.soc", dimension="pack", disposition="mapped",
            subject_kind="resource.battery_pack", measurement_point="pack_as_a_whole",
            emitted=True, reason=None,
        )
    reject(as_pack, "module_source_emitted_as_pack")
    reject(set_member("link", "maximum_cell_voltage", "emitted", True), "module_source_emitted_as_pack")


def test_waiting_current_limit_stays_off_the_pack_fact():
    """A current-limit wait holds only while that fact is absent or on another dimension.

    For storage.limit.charge_current and storage.limit.discharge_current:
    renaming the catalog id leaves the interface row waiting; a cell catalog
    dimension leaves it waiting; an interface catalog dimension refuses the
    native source; a pack row dimension refuses that same source.
    """
    document = gate.load()
    cases = (
        ("storage.limit.charge_current", "charge_current_limit"),
        ("storage.limit.discharge_current", "discharge_current_limit"),
    )
    for element_id, source in cases:
        catalog = copy.deepcopy(gate.catalog_document())
        found = next(item for item in catalog["elements"] if item["ref"]["id"] == element_id)
        found["attributes"]["subject"]["dimension"]["id"] = "storage.dimension.interface"
        try:
            gate.validate_contract(document, catalog)
        except RuntimeError as exc:
            if str(exc) != source:
                raise AssertionError(f"{source}: {exc}") from exc
        else:
            raise AssertionError(f"{source} accepted on the interface dimension")
        print(f"{source} same dimension: REJECTED")

        catalog = copy.deepcopy(gate.catalog_document())
        found = next(item for item in catalog["elements"] if item["ref"]["id"] == element_id)
        found["ref"]["id"] = element_id + "_other"
        gate.validate_contract(document, catalog)
        print(f"{element_id} absent: PASS")

        catalog = copy.deepcopy(gate.catalog_document())
        found = next(item for item in catalog["elements"] if item["ref"]["id"] == element_id)
        found["attributes"]["subject"]["dimension"]["id"] = "storage.dimension.cell"
        gate.validate_contract(document, catalog)
        print(f"{element_id} on cell: PASS")

        saved = gate.ROWS
        gate.ROWS = tuple(
            row[:5] + ("pack",) + row[6:] if row[0] == "v1_04" and row[1] == source else row
            for row in saved
        )
        try:
            gate.validate_contract(document)
        except RuntimeError as exc:
            if str(exc) != source:
                raise AssertionError(f"{source} row dimension: {exc}") from exc
        else:
            raise AssertionError(f"{source} accepted on the pack row dimension")
        finally:
            gate.ROWS = saved
        print(f"{source} pack row: REJECTED")


def test_qualified_observations():
    """Refuse drift in frame selection, signed derivation and frame-scoped symbols."""
    mutations = (
        (("profile",), "pcs_standard"),
        (("dimension",), "storage.dimension.interface"),
        (("retain_native",), False),
        (("retain_native",), 1),
        (("pack_power", "target"), "storage.pack.current"),
        (("pack_power", "frame"), "0x311"),
        (("pack_power", "inputs", 0), "output_port_voltage"),
        (("pack_power", "inputs", 1), "discharge_current_limit"),
        (("pack_power", "input_scope"), "latest_available"),
        (("pack_power", "missing_input"), "substitute_zero"),
        (("pack_power", "operation"), "add"),
        (("pack_power", "unit"), "unit.ampere"),
        (("pack_power", "sign"), "discharge_positive"),
        (("pack_power", "origin"), "native_observation"),
        (("pack_power", "evidence"), "one_input"),
        (("operating", "target"), "storage.status.protection"),
        (("operating", "frame"), "0x312"),
        (("operating", "source"), "system_state"),
        (("operating", "mask"), "0x000F"),
        (("operating", "mapping_basis"), "inferred"),
        (("operating", "symbols", "0"), "storage.status.operating.standby"),
        (("operating", "symbols", "1"), "storage.status.operating.active"),
        (("operating", "symbols", "2"), None),
        (("operating", "symbols", "3"), None),
        (("conditions", "frame"), "0x313"),
        (("conditions", "named_bits_order"), "0_to_7"),
        (("conditions", "set_when"), "any_bit_set"),
        (("conditions", "clear_when"), "admitted_or_missing_frame"),
        (("conditions", "clear_scope"), "until_next_frame"),
        (("conditions", "protection", "target"), "storage.status.alarm"),
        (("conditions", "protection", "set"), "storage.status.protection.clear"),
        (("conditions", "protection", "clear"), "storage.status.protection.active"),
        (("conditions", "protection", "named_bits_by_byte", "0", 0), None),
        (("conditions", "protection", "named_bits_by_byte", "1", 7), "other protection"),
        (("conditions", "warning", "target"), "storage.status.alarm"),
        (("conditions", "warning", "set"), "storage.status.warning.clear"),
        (("conditions", "warning", "clear"), "storage.status.warning.present"),
        (("conditions", "warning", "named_bits_by_byte", "2", 2), "other warning"),
        (("conditions", "warning", "named_bits_by_byte", "3", 7), None),
    )

    def replace(document, path, value):
        parent = document["qualified_observations"]
        for key in path[:-1]:
            parent = parent[key]
        parent[path[-1]] = value

    for path, value in mutations:
        reject(lambda document: replace(document, path, value), "qualified_observations")
    print(f"qualified observations: all {len(mutations)} record mutations rejected")


def test_qualified_native_evidence():
    """The qualified frames cite the named native edition and its evidence pages."""
    evidence = gate.load()["qualified_observations"].get("native_evidence")
    assert evidence is not None, "qualified observations lack native evidence"
    assert evidence["revision"] == "V1.04 Rev_04"
    assert evidence["frame_pages"] == {"0x311": 4, "0x312": 5, "0x313": 6}
    reject(lambda document: document["qualified_observations"].pop("native_evidence"), "qualified_observations")
    for key, value in (
        ("contract", ""),
        ("revision", "V1.08"),
        ("revision_source", ""),
        ("frame_pages", {"0x311": 4, "0x313": 6}),
    ):
        reject(lambda document: document["qualified_observations"]["native_evidence"].update({key: value}),
               "qualified_observations")


def test_qualified_symbol_losses():
    """Each status crosswalk declares loss and cannot claim symbol-only recovery."""
    for path in (("operating",), ("conditions", "protection"), ("conditions", "warning")):
        def crosswalk(document):
            rule = document["qualified_observations"]
            for key in path:
                rule = rule[key]
            return rule

        losses = crosswalk(gate.load()).get("loss")
        assert losses and losses[0]["kind"] == "symbol", f"{path} lacks symbol loss"
        assert losses[0]["reversible"] is False
        reject(lambda document: crosswalk(document).pop("loss"), "qualified_observations")
        for key, value in (("kind", "unit"), ("reversible", True), ("reversible", 0), ("description", "")):
            reject(lambda document: crosswalk(document)["loss"][0].update({key: value}), "qualified_observations")


def test_qualified_observation_catalog_target():
    """The signed product must still target a pack quantity in the live catalog."""
    document = gate.load()
    for path, value in (
        (("value_kind",), "symbol"),
        (("subject", "kind"), "resource.storage_interface"),
        (("subject", "dimension", "id"), "storage.dimension.interface"),
    ):
        catalog = gate.catalog_document()
        fact = next(item for item in catalog["elements"] if item["ref"]["id"] == "storage.pack.power")
        parent = fact["attributes"]
        for key in path[:-1]:
            parent = parent[key]
        parent[path[-1]] = value
        try:
            gate.validate_contract(document, catalog)
        except ValueError as exc:
            if str(exc) != "qualified_observation_target":
                raise
        else:
            raise AssertionError(f"catalog target drift accepted at {path}")
    print("qualified observation catalog target drift: REJECTED")


def test_page_rows_follow_record():
    """Refuse drift in the page's native citations, fields or named bits."""
    original = gate.DOC.read_text(encoding="utf-8")
    evidence = gate.load()["qualified_observations"]["native_evidence"]
    drifts = (
        (evidence["contract"], "https://example.invalid/native-contract"),
        (evidence["revision_source"], "https://example.invalid/revision-source"),
        ("| `percent_over_100` | `not_admitted` | Hypothesis |", "| `percent_over_100` | `mapped` | Hypothesis |"),
        ("| `pack_voltage` | `0x313` | `storage.pack.voltage` |", "| `pack_voltage` | `0x313` | `storage.pack.current` |"),
        ("| `minimum_cell_voltage` | `0x1806` | `storage.cell.voltage_minimum` | `cell` | slot=module_source | `millivolt_to_volt` |",
         "| `minimum_cell_voltage` | `0x1806` | `storage.cell.voltage_minimum` | `cell` | slot=module_source | `identity` |"),
        ("| Warning | 2 | discharge over-current, charge over-current, reserved,",
         "| Warning | 2 | discharge over-current, reserved, charge over-current,"),
    )
    with tempfile.TemporaryDirectory() as scratch:
        for before, after in drifts:
            if before not in original:
                raise AssertionError(f"page fixture row missing: {before}")
            page = Path(scratch) / "page.md"
            page.write_text(original.replace(before, after, 1), encoding="utf-8")
            saved = gate.DOC
            gate.DOC = page
            try:
                gate.check_page(gate.load())
            except ValueError as exc:
                if "page" not in str(exc):
                    raise AssertionError(f"page: {exc}") from exc
            else:
                raise AssertionError(f"page drift accepted: {after}")
            finally:
                gate.DOC = saved
    print("page drift: REJECTED")


def main():
    test_missing_and_malformed()
    test_positive()
    test_header_and_identity()
    test_profile_and_field_members()
    test_conversions_and_package_e()
    test_module_source_is_not_pack()
    test_waiting_current_limit_stays_off_the_pack_fact()
    test_qualified_observations()
    test_qualified_native_evidence()
    test_qualified_symbol_losses()
    test_qualified_observation_catalog_target()
    test_page_rows_follow_record()
    print("can storage mapping mutations: PASS")


if __name__ == "__main__":
    main()
