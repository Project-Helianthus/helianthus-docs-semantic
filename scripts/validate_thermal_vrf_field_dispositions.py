#!/usr/bin/env python3
"""Check that the Gree VRF candidate dispositions cover their declared scope."""

import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
PACKS = ROOT / "api/v1/packs"
REVIEW = PACKS / "thermal-vrf-field-dispositions-v1.json"
THERMAL = PACKS / "thermal-hvac-acceptance-vectors.json"

REVIEWED_POINTS = {
    "1f:00.bit0", "6f:00.bit0", "21:00", "71:00", "21:01", "71:01",
    "21:02", "21:03", "71:02", "71:03", "1e:00.bit0", "1f:00.bit4",
    "20:09", "20:50", "21:51", "28:89", "14:04", "14:0c", "14:10",
    "31:85", "31:87", "31:91", "31:93", "20:51", "20:52", "20:53", "20:54",
    "32:50", "32:51", "32:52", "32:53", "32:54", "32:55", "32:56", "32:57", "32:58",
}
MAPPED_DISPOSITIONS = {"existing_binding", "existing_shape"}

# Reviewed point-to-field subset of the native owner's pinned ReadRows.
BINDINGS = {
    "21:00": "thermal.mode.terminal_unit",
    "1e:00.bit0": "thermal.status.terminal_unit_fault",
    "1f:00.bit4": "thermal.status.terminal_unit_operation",
    "20:09": "thermal.measurement.humidity",
    "20:50": "thermal.measurement.outdoor_air_temperature",
    "21:51": "thermal.mode.system",
    "31:91": "thermal.measurement.refrigerant_high_side_pressure",
    "31:93": "thermal.measurement.refrigerant_low_side_pressure",
    "20:51": "thermal.measurement.refrigerant_condensing_temperature",
    "20:52": "thermal.measurement.refrigerant_evaporating_temperature",
}



def validate_review(review, thermal):
    """Check coverage and keep native-only evidence out of canonical fields."""
    catalog = thermal["catalog"]
    if review["pack"] != {key: catalog["pack"][key] for key in ("id", "version")}:
        raise ValueError("review must name the accepted thermal pack")
    accepted_fields = {field["id"] for field in catalog["definitions"]["fields"]}
    assigned = set()
    for row in review["rows"]:
        points = row["points"]
        if not points or assigned.intersection(points) or len(set(points)) != len(points):
            raise ValueError("overlapping or empty native point group")
        assigned.update(points)
        validate_disposition(row, accepted_fields)
        validate_native_binding(row)
    if assigned != REVIEWED_POINTS:
        raise ValueError("native point coverage differs from the review scope")


def validate_disposition(row, accepted_fields):
    """A target needs an accepted field; withheld native evidence has no target."""
    disposition = row["disposition"]
    fields = row["fields"]
    if not isinstance(row["reason"], str) or not row["reason"].strip():
        raise ValueError("disposition must name its evidence or loss")
    if disposition == "native_evidence":
        if fields:
            raise ValueError("native evidence cannot claim a semantic field")
    elif disposition in MAPPED_DISPOSITIONS:
        if not fields or set(fields) - accepted_fields:
            raise ValueError("existing thermal field required")
    else:
        raise ValueError("unknown field disposition")


def validate_native_binding(row):
    """Match the reviewed native bindings and retain their settings side."""
    points = row["points"]
    expected = [BINDINGS[point] for point in points if point in BINDINGS]
    if row["disposition"] == "existing_binding":
        if len(expected) != len(points) or row["fields"] != expected:
            raise ValueError("review disagrees with the pinned native binding")
    elif expected:
        raise ValueError("missing existing native binding in the review")
    settings = ["71:00", "6f:00.bit0"] if points == ["21:00"] else []
    if row.get("native_setting_targets", []) != settings:
        raise ValueError("native setting association differs from the pinned binding")


def main():
    """Load the committed review and thermal pack and report validation."""
    try:
        validate_review(json.loads(REVIEW.read_text()), json.loads(THERMAL.read_text()))
    except (OSError, KeyError, TypeError, ValueError) as error:
        print(f"VRF field disposition: {error}", file=sys.stderr)
        return 1
    print(f"VRF field dispositions: {len(REVIEWED_POINTS)} native points covered")
    return 0


if __name__ == "__main__":
    sys.exit(main())
