"""Check the section 30.1 excerpt against the accepted catalog and pack declarations."""

from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import sys
import unittest


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import validate_element_catalog_v1 as validator  # noqa: E402

API = ROOT / "api" / "v1"
CATALOG = API / "element-catalog-v1.json"
EVSE_CURVE_DURATION = "evse.coordination.curve.duration"
EXAMPLE_FIELDS = {
    EVSE_CURVE_DURATION,
    "pv.accuracy.ratio_maximum",
    "pv.energy.generated",
    "pv.limit.active_power",
    "pv.status.operating",
    "storage.setpoint.active",
}
NOT_APPLICABLE = {"state": "not_applicable"}
UNBOUNDED = {"state": "unbounded"}
UNKNOWN = {"state": "unknown"}


def load(path):
    return json.loads((API / path).read_bytes())


def ref_key(ref):
    return ref["pack"]["id"], ref["pack"]["version"], ref["id"], ref["version"]


def definition_ref(element_ref):
    return {
        "pack": element_ref["owner"]["pack"],
        "id": element_ref["id"],
        "version": element_ref["version"],
    }


def endpoint(bounds, name, *, inclusive):
    if name not in bounds:
        return UNKNOWN
    value = bounds[name]
    if value is None:
        return UNBOUNDED
    return {"state": "declared", "value": value, "inclusive": inclusive}


class CatalogFieldMetadataContract(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.example = load("examples/catalog-field-metadata-read.json")
        evse = load("packs/evse-acceptance-vectors.json")
        pv = load("packs/pv-inverter-acceptance-vectors.json")
        storage = load("packs/storage-bms-contract-tables.json")
        cls.declarations = {
            ref_key(field["ref"]): field
            for pack in (evse, pv) for field in pack["catalog"]["definitions"]["fields"]
        }
        storage_specs = {field["id"]: field for field in storage["field_specs"]}
        cls.declarations.update({
            ref_key(ref): storage_specs[ref["id"]]
            for ref in storage["definition_index"]["fields"]
        })
        elements = load(CATALOG.name)["elements"]
        cls.elements = {
            ref_key(definition_ref(element["ref"])): element for element in elements
            if element["ref"]["owner"]["kind"] == "pack"
        }
        packs = load("pack-metadata-v1.json")["packs"]
        cls.units = {
            ref_key(field["ref"]): field["canonical_unit"]
            for pack in packs for field in pack["fields"]
        }
        cls.operations = {
            ref_key(operation["ref"]): operation
            for pack in packs for operation in pack["operations"]
        }

    def expected_row(self, key):
        field = self.declarations[key]
        element = self.elements[key]
        kind = field["kind"]
        unit = self.units[key]
        self.assertEqual(element["element_kind"], "fact")
        self.assertEqual(element["attributes"]["value_kind"], kind)
        self.assertEqual(unit["id"] if unit else None, field.get("unit"))
        row = {
            "definition": definition_ref(element["ref"]),
            "value_kind": kind,
            "unit": NOT_APPLICABLE,
            "minimum": NOT_APPLICABLE,
            "maximum": NOT_APPLICABLE,
            "symbols": NOT_APPLICABLE,
        }
        if kind == "quantity":
            row["unit"] = {"state": "declared", "ref": unit}
            bounds = field.get("bounds", {})
            # The EVSE pack requires positive curve duration. The PV bounds are closed.
            row["minimum"] = endpoint(
                bounds, "minimum", inclusive=field["id"] != EVSE_CURVE_DURATION
            )
            row["maximum"] = endpoint(bounds, "maximum", inclusive=True)
        elif kind in {"symbol", "symbols"}:
            pairs = [symbol.rsplit(".", 1) for symbol in field["symbols"]]
            row["symbols"] = {
                "state": "declared",
                "values": [{"namespace": namespace, "token": token}
                           for namespace, token in sorted(pairs)],
            }
        return row

    def check_fields(self, rows):
        keys = [ref_key(row["definition"]) for row in rows]
        expected = sorted(key for key in self.declarations if key[2] in EXAMPLE_FIELDS)
        self.assertEqual(keys, expected)
        for key, row in zip(keys, rows):
            # Compare JSON token types as well as values, including Decimal exponent integers.
            self.assertEqual(json.dumps(row, sort_keys=True),
                             json.dumps(self.expected_row(key), sort_keys=True))

    def test_digest_identifies_only_the_catalog_document(self):
        self.assertEqual(set(self.example), {"digest", "field_metadata"})
        self.assertEqual(self.example["digest"], "sha256:" + sha256(CATALOG.read_bytes()).hexdigest())

    def test_excerpt_matches_exact_pack_declarations(self):
        self.check_fields(self.example["field_metadata"])

    def test_declared_bounds_require_correct_boolean_inclusivity(self):
        cases = (
            ("pv.energy.generated", "minimum", True),
            ("pv.energy.generated", "maximum", True),
            (EVSE_CURVE_DURATION, "minimum", False),
        )
        for field_id, member, inclusive in cases:
            with self.subTest(field=field_id, bound=member):
                rows = deepcopy(self.example["field_metadata"])
                row = next((row for row in rows if row["definition"]["id"] == field_id), None)
                self.assertIsNotNone(row)
                bound = row[member]
                self.assertIs(bound.get("inclusive"), inclusive)

                bound["inclusive"] = not inclusive
                with self.assertRaises(AssertionError):
                    self.check_fields(rows)

                bound["inclusive"] = int(inclusive)
                with self.assertRaises(AssertionError):
                    self.check_fields(rows)

                del bound["inclusive"]
                with self.assertRaises(AssertionError):
                    self.check_fields(rows)

    def test_argument_and_parameters_join_through_the_existing_operation_references(self):
        rows = {ref_key(row["definition"]): row for row in self.example["field_metadata"]}
        cases = (
            ("pv.operation.set_active_power_limit", "argument"),
            ("storage.operation.set_ac_power", "parameters"),
        )
        for operation_id, member in cases:
            with self.subTest(operation=operation_id, member=member):
                key, = (key for key in self.operations if key[2] == operation_id)
                pack = self.operations[key]
                element = self.elements[key]
                self.assertEqual(element["element_kind"], "operation")
                graph = element["attributes"]
                self.assertEqual(definition_ref(graph["argument"]), pack["argument"])
                self.assertEqual([definition_ref(ref) for ref in graph.get("parameters", [])],
                                 pack.get("parameters", []))
                refs = [pack["argument"]] if member == "argument" else pack["parameters"]
                expected_field = (
                    "pv.limit.active_power" if member == "argument" else "storage.setpoint.active"
                )
                ref, = (ref for ref in refs if ref["id"] == expected_field)
                self.assertEqual(rows[ref_key(ref)], self.expected_row(ref_key(ref)))

    def test_each_field_and_unit_reference_component_is_required_for_an_exact_join(self):
        mutations = (
            (("pack", "id"), "helianthus.pack.storage"),
            (("pack", "version"), "1.1.0"),
            (("id",), "pv.limit.active_power"),
            (("version",), "1.1.0"),
        )
        for target in ("definition", "unit"):
            for path, replacement in mutations:
                with self.subTest(target=target, component=path):
                    rows = deepcopy(self.example["field_metadata"])
                    energy = next(row for row in rows
                                  if row["definition"]["id"] == "pv.energy.generated")
                    ref = energy["definition"] if target == "definition" else energy["unit"]["ref"]
                    owner = ref["pack"] if len(path) == 2 else ref
                    if target == "unit" and path == ("id",):
                        replacement = "unit.watt"
                    owner[path[-1]] = replacement
                    with self.assertRaises(AssertionError):
                        self.check_fields(rows)

    def test_unknown_inapplicable_unbounded_and_declared_are_not_interchangeable(self):
        cases = (
            ("pv.accuracy.ratio_maximum", "unit", NOT_APPLICABLE),
            ("pv.accuracy.ratio_maximum", "maximum", UNKNOWN),
            ("pv.energy.generated", "minimum", UNBOUNDED),
            ("pv.energy.generated", "maximum", {"state": "declared", "value": {
                "coefficient": "36", "exponent10": 16,
            }, "inclusive": True}),
            ("pv.status.operating", "symbols", {"state": "declared", "values": [
                {"namespace": "pv.status.operating", "token": "generating"},
            ]}),
            ("storage.setpoint.active", "unit", UNKNOWN),
            ("storage.setpoint.active", "value_kind", "quantity"),
        )
        for field_id, member, replacement in cases:
            with self.subTest(field=field_id, member=member):
                rows = deepcopy(self.example["field_metadata"])
                row = next(row for row in rows if row["definition"]["id"] == field_id)
                row[member] = replacement
                with self.assertRaises(AssertionError):
                    self.check_fields(rows)

    def test_excerpt_rejects_duplicate_out_of_order_or_missing_example_rows(self):
        rows = self.example["field_metadata"]
        for malformed in (rows + rows[:1], rows[::-1], rows[1:]):
            with self.assertRaises(AssertionError):
                self.check_fields(malformed)

    def test_symbol_vocabulary_requires_exact_namespace_token_and_order(self):
        changes = (("namespace", "pv.status.derating"), ("token", "running"))
        for member, replacement in changes:
            with self.subTest(member=member):
                rows = deepcopy(self.example["field_metadata"])
                symbol = next(row for row in rows if row["value_kind"] == "symbol")
                symbol["symbols"]["values"][0][member] = replacement
                with self.assertRaises(AssertionError):
                    self.check_fields(rows)

        rows = deepcopy(self.example["field_metadata"])
        symbol = next(row for row in rows if row["value_kind"] == "symbol")
        symbol["symbols"]["values"].reverse()
        with self.assertRaises(AssertionError):
            self.check_fields(rows)


class CatalogSubjectRules(unittest.TestCase):
    """Class-level plane bounds and unresolved subjects of the catalog validator."""

    @classmethod
    def setUpClass(cls):
        cls.catalog = load(CATALOG.name)
        cls.inputs = validator.load_inputs()

    def entry(self, catalog, ident):
        entry, = (item for item in catalog["elements"] if item["ref"]["id"] == ident)
        return entry

    def class_bound_findings(self, ident, planes):
        catalog = deepcopy(self.catalog)
        self.entry(catalog, ident)["planes"] = planes
        return [finding for finding in validator.check_rules(catalog, self.inputs)
                if ident in finding.entry and "its class-level subject" in finding.detail]

    def test_class_level_entries_stay_inside_their_planes(self):
        cases = (
            ("energy.direct_control.power", ("physical", "hydraulic")),
            ("equipment.identification.brand_name", ("physical", "hydraulic")),
            ("equipment.service.unit", ("physical", "hydraulic", "provenance")),
            ("equipment.capability.read.resource", ("physical", "hydraulic")),
        )
        for ident, refused in cases:
            for plane in refused:
                with self.subTest(entry=ident, plane=plane):
                    findings = self.class_bound_findings(ident, [plane])
                    self.assertEqual([(item.error, item.rule) for item in findings],
                                     [("membership_missing", "CAT-4")])

    def test_published_class_level_planes_are_admitted(self):
        cases = (
            ("energy.direct_control.power", ["control", "diagnostic", "energy", "provenance"]),
            ("equipment.service.unit", ["control", "diagnostic", "energy"]),
            ("equipment.capability.read.resource", ["control", "diagnostic", "energy", "provenance"]),
        )
        for ident, planes in cases:
            with self.subTest(entry=ident):
                self.assertEqual(self.class_bound_findings(ident, planes), [])

    def extension_findings(self, owner, subject):
        catalog = deepcopy(self.catalog)
        ident = "native.synthetic.extension"
        catalog["elements"].append({
            "ref": {"owner": owner, "id": ident, "version": "1.0.0"},
            "element_kind": "fact", "disposition": "unknown", "planes": [],
            "reason": "not_admitted",
            "tracking": "https://github.com/Project-Helianthus/helianthus-docs-semantic/issues/496",
            "admission": {"arm": "eebus", "evidence": ["https://example.org/specifications/synthetic-1"]},
            "attributes": {"value_kind": "text", "subject": subject,
                           "aggregation": "not_applicable", "direction": "not_applicable"},
        })
        catalog["elements"].sort(key=validator.order_key)
        return validator.validate(catalog, self.inputs)

    def test_native_extension_fact_keeps_an_unresolved_subject(self):
        owner = {"kind": "native", "repository": "https://github.com/Project-Helianthus/helianthus-docs-example"}
        self.assertEqual(self.extension_findings(owner, {"status": "unresolved"}), [])

    def test_only_a_native_owner_may_leave_out_the_qualifier_dimension(self):
        owners = (
            {"kind": "core", "contract": "helianthus.semantic.kernel/v1"},
            {"kind": "pack", "pack": {"id": "helianthus.pack.pv", "version": "1.0.0"}},
        )
        for owner in owners:
            with self.subTest(owner=owner["kind"]):
                details = [item.detail for item in self.extension_findings(owner, {"status": "unresolved"})]
                self.assertIn("unresolved fact names no qualifier dimension", details)

    def test_native_extension_fact_cannot_name_a_resource_dimension(self):
        owner = {"kind": "native", "repository": "https://github.com/Project-Helianthus/helianthus-docs-example"}
        dimension = self.entry(self.catalog, "pv.dimension.inverter")["ref"]
        findings = self.extension_findings(owner, {"status": "unresolved", "qualifier_dimension": dimension})
        self.assertIn("unresolved fact names no qualifier dimension", [item.detail for item in findings])


class MeasurementTypeFactKey(unittest.TestCase):
    def test_pv_page_keeps_measurement_type_in_the_fact_key(self):
        page = " ".join((API / "packs/pv-inverter-v1.md").read_text(encoding="utf-8").split())
        self.assertIn("`pv.dimension.measurement_type` is a qualifier dimension, not a resource dimension. "
                      "The fact key of each fact it qualifies carries it beside the resource dimension", page)
        self.assertNotIn("not a fact-key dimension", page)


if __name__ == "__main__":
    unittest.main()
