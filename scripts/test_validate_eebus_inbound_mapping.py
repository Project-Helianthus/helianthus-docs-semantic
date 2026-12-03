#!/usr/bin/env python3
"""Exercise the source-specific eeBUS inbound mapping gate."""

import unittest

from validate_eebus_inbound_mapping import API, MAPPING, read_json, validate


class EEBusInboundMappingTest(unittest.TestCase):
    def setUp(self):
        self.mapping = read_json(MAPPING)
        self.catalog = read_json(API / "element-catalog-v1.json")
        self.metadata = read_json(API / "pack-metadata-v1.json")

    def validate(self):
        validate(self.mapping, self.catalog, self.metadata)

    def test_published_mapping(self):
        self.validate()

    def test_inverter_cannot_receive_pv_system_aggregate(self):
        row = next(row for row in self.mapping["rows"] if row.get("fact") == "pv.vapd.ac_power_total")
        row.update(entity="Inverter", resource_kind="resource.inverter", dimension="pv.dimension.inverter")
        with self.assertRaisesRegex(ValueError, "pv.vapd.ac_power_total cannot be placed on resource.inverter"):
            self.validate()

    def test_uninstantiated_storage_sign_reference_cannot_be_claimed(self):
        row = next(row for row in self.mapping["rows"] if row.get("fact") == "storage.system.ac_power")
        row["sign_reference"] = "native_orientation_resolved"
        with self.assertRaisesRegex(ValueError, "missing sign-reference gap"):
            self.validate()

    def test_aggregate_energy_requires_consume(self):
        self.mapping["qualified_aggregate_energy"]["positive_energy_direction"] = "produce"
        with self.assertRaisesRegex(ValueError, "aggregate energy requires consume"):
            self.validate()

    def test_aggregate_discharge_requires_signed_native_magnitude(self):
        row = next(row for row in self.mapping["qualified_aggregate_energy"]["rows"] if row["field"] == "energyDischarged")
        row["conversion"] = "watt_hour"
        with self.assertRaisesRegex(ValueError, "invalid aggregate energy operands"):
            self.validate()

    def test_unqualified_discharge_cannot_use_signed_magnitude(self):
        row = next(row for row in self.mapping["rows"] if row.get("fact") == "storage.system.energy_discharged")
        row["conversion"] = "negative_watt_hour_magnitude"
        with self.assertRaisesRegex(ValueError, "signed magnitude needs qualified aggregate evidence"):
            self.validate()

    def test_managed_aggregate_energy_cannot_fall_back_to_normalized_row(self):
        for entity, field in (("PVSystem", "yieldTotal"),
                              ("BatterySystem", "energyCharged"),
                              ("BatterySystem", "energyDischarged")):
            with self.subTest(field=field):
                self.mapping = read_json(MAPPING)
                row = next(row for row in self.mapping["rows"] if (row["entity"], row["field"]) == (entity, field))
                row.pop("input")
                with self.assertRaisesRegex(ValueError, "cannot fall back to a normalized row"):
                    self.validate()

    def test_qualified_yield_is_system_scoped(self):
        row = next(row for row in self.mapping["qualified_aggregate_energy"]["rows"] if row["field"] == "yieldTotal")
        row.update(resource_kind="resource.inverter", dimension="pv.dimension.inverter")
        with self.assertRaisesRegex(ValueError, "invalid aggregate energy subject"):
            self.validate()

    def test_configuration_only_grid_meter_relation_cannot_be_inferred(self):
        link = next(link for link in self.mapping["relations"] if link["element"] == "infrastructure.relation.grid_connection_meter")
        link["state"] = "gate_rule"
        with self.assertRaisesRegex(ValueError, "relation endpoints or basis differ from the catalog"):
            self.validate()


if __name__ == "__main__":
    unittest.main()
