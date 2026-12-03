"""Regression cases for the Gree VRF thermal candidate review."""

import json
import unittest

from validate_thermal_vrf_field_dispositions import REVIEW, THERMAL, validate_review


class FieldDispositionTest(unittest.TestCase):
    def setUp(self):
        self.review = json.loads(REVIEW.read_text())
        self.thermal = json.loads(THERMAL.read_text())

    def test_committed_review(self):
        validate_review(self.review, self.thermal)

    def test_missing_native_point(self):
        self.review["rows"].pop()
        with self.assertRaisesRegex(ValueError, "coverage"):
            validate_review(self.review, self.thermal)

    def test_duplicate_native_point(self):
        self.review["rows"].append(self.review["rows"][0])
        with self.assertRaisesRegex(ValueError, "overlapping"):
            validate_review(self.review, self.thermal)

    def test_unknown_thermal_field(self):
        self.review["rows"][0]["fields"] = ["thermal.measurement.nonexistent"]
        with self.assertRaisesRegex(ValueError, "existing thermal field"):
            validate_review(self.review, self.thermal)

    def test_native_evidence_cannot_claim_field(self):
        native = next(row for row in self.review["rows"] if row["disposition"] == "native_evidence")
        native["fields"] = ["thermal.measurement.thermal_power"]
        with self.assertRaisesRegex(ValueError, "cannot claim"):
            validate_review(self.review, self.thermal)


    def test_existing_binding_cannot_use_unrelated_field(self):
        mode = next(row for row in self.review["rows"] if row["points"] == ["21:00"])
        mode["fields"] = ["thermal.mode.system"]
        with self.assertRaisesRegex(ValueError, "pinned native binding"):
            validate_review(self.review, self.thermal)

    def test_mode_binding_keeps_native_setting_association(self):
        mode = next(row for row in self.review["rows"] if row["points"] == ["21:00"])
        del mode["native_setting_targets"]
        with self.assertRaisesRegex(ValueError, "setting association"):
            validate_review(self.review, self.thermal)


if __name__ == "__main__":
    unittest.main()
