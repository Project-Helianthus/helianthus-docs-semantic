"""Offline examples and rejection cases for the documented Gree correspondence."""

import hashlib
import unittest
from copy import deepcopy
from fractions import Fraction

from validate_gree_vrf_can_thermal_mapping import (
    CATALOG,
    MAPPING,
    THERMAL,
    load,
    project,
    validate_mapping,
)

# Decoded native values and their distinct raw bytes are synthetic.
EXAMPLES = (
    ("20.0000", "20", "indoor", [123], "23", "℃", "zones", "296.15"),
    ("73.0000", "20", "indoor", [230, 0], "230/10", "℃", "zones", "296.15"),
    ("20.0009", "20", "indoor", [156], "56", "%", "humidity_sensor_zone", "0.56"),
    ("20.0018", "20", "indoor", [142], "42", "%", "wired_remote_humidity_zone", "0.42"),
    ("31.0085", "09", "outdoor", [1, 0], "1", "‰", "module_anchor",
     "thermal.status.heat_generator_operation.active"),
)
TARGETS = (
    ("thermal.measurement.air_temperature", "unit", "unit.kelvin"),
    ("thermal.setpoint.temperature_setpoint", "unit", "unit.kelvin"),
    ("thermal.measurement.humidity", "unit", "unit.ratio"),
    ("thermal.measurement.humidity", "unit", "unit.ratio"),
    ("thermal.status.heat_generator_operation", "symbol",
     "thermal.status.heat_generator_operation.active"),
)
CERTIFICATES = {
    3: "Gree VRF wired remote 20:18 measures the zone where the installer declares it located",
    4: "Gree VRF module 31:85 above zero establishes module operation",
}


class GreeThermalMappingTest(unittest.TestCase):
    def setUp(self):
        self.mapping = load(MAPPING)
        self.thermal = load(THERMAL)["catalog"]
        self.catalog = load(CATALOG)
        self.fields = validate_mapping(self.mapping, self.thermal, self.catalog)
        self.placement = {
            "zones": {"subject": "supply-zone", "basis": "air-supply", "priority": 0},
            "humidity_sensor_zone": {"subject": "sensor-zone", "basis": "sensor-placement", "priority": 1},
            "wired_remote_humidity_zone": {"subject": "remote-zone", "basis": "remote-placement", "priority": 2},
            "module_anchor": {"subject": "outdoor-module", "basis": "module-placement", "priority": 3},
        }

    def inputs(self, index, family="data"):
        point, unit, cls, raw, native, native_unit, _, _ = EXAMPLES[index]
        scope = {
            "interface_instance": "example", "family": family, "unit": unit, "receive_generation": "2",
        }
        record = {
            "interface_instance": "example",
            "member": f"point.{family}.{unit}.{point}.byte",
            "receive_generation": "2",
            "body": {
                "device_class": cls,
                "raw": list(raw),
                "value": native,
                "unit": native_unit,
                "enumeration": "",
                "received_at": "1000",
                "label_only": False,
                "validity": "good",
            },
        }
        return record, scope

    def lookup(self, index, record, scope, placement=None):
        row = self.mapping["rows"][index]
        field = self.fields[row["target"]["fact"]]
        return project(row, record, scope, self.placement if placement is None else placement, field)

    def test_examples_keep_exact_target_subject_and_evidence(self):
        for index, example in enumerate(EXAMPLES):
            for family in ("data", "addressed_data"):
                with self.subTest(point=example[0], family=family):
                    record, scope = self.inputs(index, family)
                    result = self.lookup(index, record, scope)
                    fact, representation, token = TARGETS[index]
                    role = "heat_generator" if index == 4 else "zone"
                    self.assertEqual(result["target"], {
                        "fact": fact, "dimension": f"thermal.dimension.{role}",
                        "resource": f"resource.{role}", representation: token,
                    })
                    expected = example[-1] if representation == "symbol" else Fraction(example[-1])
                    self.assertEqual(result["value"], expected)
                    association = self.placement[example[-2]]
                    self.assertEqual(result["subject"], association["subject"])
                    self.assertEqual(result["association"], association)
                    self.assertEqual(result["native_record"], record)
                    self.assertIsNot(result["native_record"]["body"], record["body"])

                    if index in CERTIFICATES:
                        statement = CERTIFICATES[index]
                        digest = hashlib.sha256(statement.encode()).hexdigest()
                        self.assertEqual(result["provenance"], {
                            "origin": "OriginDeclared", "assertion": "AssertionInferred",
                            "certification": {
                                "owner": "driver.canbusreg", "contract": "native.can/v1",
                                "statement": statement, "digest": f"sha256:{digest}",
                            },
                        })
                    else:
                        self.assertEqual(result["provenance"], {
                            "origin": "OriginNativeObservation", "assertion": "AssertionObserved",
                        })

    def test_each_member_and_generation_component_must_match(self):
        record, scope = self.inputs(0)
        different_records = {
            "interface": {"interface_instance": "other"},
            "family": {"member": "point.addressed_data.20.20.0000.byte"},
            "unit": {"member": "point.data.21.20.0000.byte"},
            "type": {"member": "point.data.20.73.0000.byte"},
            "coordinate": {"member": "point.data.20.20.0009.byte"},
            "kind": {"member": "point.data.20.20.0000.bit"},
            "generation": {"receive_generation": "1"},
        }
        for component, change in different_records.items():
            with self.subTest(component=component):
                self.assertIsNone(self.lookup(0, {**record, **change}, scope))
        record["receive_generation"] = scope["receive_generation"] = None
        self.assertIsNone(self.lookup(0, record, scope))

    def test_missing_and_non_good_records_leave_unrelated_good_evidence(self):
        record, scope = self.inputs(1)
        other, other_scope = self.inputs(0)
        other_before = self.lookup(0, other, other_scope)
        cases = {
            "missing member": None,
            "incomplete width": {**record, "body": {**record["body"], "raw": [230]}},
            "raw only": {**record, "body": {k: v for k, v in record["body"].items() if k != "value"}},
            "invalid decode": {**record, "body": {**record["body"], "value": "230/0"}},
            "conflicting annotation": {**record, "body": {**record["body"], "conflict": "synthetic"}},
            "label only marker": {**record, "body": {**record["body"], "label_only": True}},
        }
        for status in ("absent", "invalid", "conflict", "label_only", "stale"):
            cases[status] = {**record, "body": {**record["body"], "validity": status}}
        for name, bad in cases.items():
            with self.subTest(name=name):
                before = deepcopy(bad)
                self.assertIsNone(self.lookup(1, bad, scope))
                self.assertEqual(bad, before)
                self.assertEqual(self.lookup(0, other, other_scope), other_before)

    def test_wrong_native_unit_or_class_and_unresolved_class(self):
        for index, field, invalid in ((0, "unit", "%"), (0, "device_class", "outdoor"),
                                      (2, "device_class", "unknown"), (4, "device_class", "indoor")):
            with self.subTest(index=index, field=field, invalid=invalid):
                record, scope = self.inputs(index)
                record["body"][field] = invalid
                self.assertIsNone(self.lookup(index, record, scope))

    def test_independent_humidity_associations(self):
        for sensor in (False, True):
            for remote in (False, True):
                placement = {"zones": self.placement["zones"]}
                for index, enabled in ((2, sensor), (3, remote)):
                    if enabled:
                        key = EXAMPLES[index][-2]
                        placement[key] = self.placement[key]
                for index, enabled in ((2, sensor), (3, remote)):
                    with self.subTest(sensor=sensor, remote=remote, index=index):
                        record, scope = self.inputs(index)
                        result = self.lookup(index, record, scope, placement)
                        if enabled:
                            self.assertEqual(result["subject"], self.placement[EXAMPLES[index][-2]]["subject"])
                        else:
                            self.assertIsNone(result)

    def test_incomplete_placement(self):
        for index in (0, 2, 4):
            record, scope = self.inputs(index)
            for field in ("subject", "basis", "priority"):
                with self.subTest(index=index, missing=field):
                    placement = deepcopy(self.placement)
                    del placement[EXAMPLES[index][-2]][field]
                    self.assertIsNone(self.lookup(index, record, scope, placement))

    def test_setpoint_above_pack_bound(self):
        record, scope = self.inputs(1)
        record["body"].update(value="151", raw=[230, 5])
        self.assertIsNone(self.lookup(1, record, scope))

    def test_capacity_is_a_positive_threshold(self):
        record, scope = self.inputs(4)
        record["body"].update(value="0", raw=[0, 0])
        self.assertIsNone(self.lookup(4, record, scope))
        record["body"].update(value="25", raw=[25, 0])
        self.assertEqual(self.lookup(4, record, scope)["value"], TARGETS[4][2])

    def test_invalid_semantic_targets(self):
        for index, field, value in (
            (0, "fact", "thermal.measurement.missing"),
            (0, "fact", "thermal.measurement.humidity"),
            (0, "resource", "resource.heat_generator"),
            (0, "dimension", "thermal.dimension.heat_generator"),
            (0, "unit", "unit.ratio"),
            (4, "symbol", "thermal.status.operation.active"),
        ):
            with self.subTest(field=field, value=value):
                mapping = deepcopy(self.mapping)
                mapping["rows"][index]["target"][field] = value
                with self.assertRaises(ValueError):
                    validate_mapping(mapping, self.thermal, self.catalog)

    def test_catalog_must_admit_each_target_component(self):
        for member in ("thermal.measurement.humidity", "thermal.dimension.zone", "resource.heat_generator"):
            with self.subTest(member=member):
                catalog = {**self.catalog, "elements": [
                    entry for entry in self.catalog["elements"] if entry["ref"]["id"] != member
                ]}
                with self.assertRaisesRegex(ValueError, "unknown thermal target"):
                    validate_mapping(self.mapping, self.thermal, catalog)


if __name__ == "__main__":
    unittest.main()
