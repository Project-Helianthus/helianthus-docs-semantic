"""Check the section 30.1 excerpt against the accepted catalog and pack declarations."""

from copy import deepcopy
from hashlib import sha256
import json
from pathlib import Path
import unittest


API = Path(__file__).resolve().parents[1] / "api" / "v1"
CATALOG = API / "element-catalog-v1.json"
EXAMPLE_FIELDS = {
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


def endpoint(bounds, name):
    if name not in bounds:
        return UNKNOWN
    value = bounds[name]
    return UNBOUNDED if value is None else {"state": "declared", "value": value}


class CatalogFieldMetadataContract(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.example = load("examples/catalog-field-metadata-read.json")
        pv = load("packs/pv-inverter-acceptance-vectors.json")
        storage = load("packs/storage-bms-contract-tables.json")
        cls.declarations = {
            ref_key(field["ref"]): field for field in pv["catalog"]["definitions"]["fields"]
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
            row["minimum"] = endpoint(field.get("bounds", {}), "minimum")
            row["maximum"] = endpoint(field.get("bounds", {}), "maximum")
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
            }}),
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


if __name__ == "__main__":
    unittest.main()
