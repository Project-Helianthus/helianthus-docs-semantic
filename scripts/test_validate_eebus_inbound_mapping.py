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

    def test_configuration_only_grid_meter_relation_cannot_be_inferred(self):
        link = next(link for link in self.mapping["relations"] if link["element"] == "infrastructure.relation.grid_connection_meter")
        link["state"] = "gate_rule"
        with self.assertRaisesRegex(ValueError, "relation endpoints or basis differ from the catalog"):
            self.validate()


if __name__ == "__main__":
    unittest.main()
