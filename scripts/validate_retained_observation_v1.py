#!/usr/bin/env python3
"""Validate the machine-significant retained-observation v1 contract."""
from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
KERNEL = ROOT / "api/v1/kernel.md"
ACCEPTANCE = ROOT / "api/v1/acceptance.md"
SERIALIZATION = ROOT / "api/v1/serialization.md"
FIXTURE = ROOT / "api/v1/retained-observation-acceptance.json"

AXES = ["candidate_id", "candidate_revision", "jcs_key", "binding_id", "source_epoch_id", "driver_generation"]
SCENARIO_COUNTS = {'positive': 21, 'negative': 20, 'total': 41}
EXPECTED = {
    "RO-POS-001": ("positive", "generation_fence", {"current_removed", "original_candidate_byte_identical", "retained_visible_before_original_deadline", "fenced_non_actionable", "matching_fenced_binding_and_fence_path"}),
    "RO-POS-002": ("positive", "source_retirement", {"current_removed", "original_candidate_byte_identical", "retained_visible_before_original_deadline", "retired_non_actionable", "matching_retired_binding_and_source_path"}),
    "RO-POS-003": ("positive", "same_id_replacement", {"current_replacement_visible", "retained_prior_visible", "identity_axes_distinguish_instances", "canonical_tuple_order"}),
    "RO-POS-004": ("positive", "withdraw_retained_id", {"all_matching_retained_id_instances_removed", "no_dangling_current_lookup", "current_unrelated_unchanged"}),
    "RO-POS-005": ("positive", "evaluate_after_original_deadline", {"retained_absent_from_current_view", "retained_absent_from_readback_view", "snapshot_bytes_unchanged", "no_publication_required"}),
    "RO-POS-006": ("positive", "successive_fences", {"multiple_revisions_retained", "bounded_at_40", "canonical_tuple_order", "individual_original_deadlines"}),
    "RO-POS-007": ("positive", "fence_then_source_retirement", {"original_candidate_and_removal_byte_identical", "fence_preserved", "binding_monotonically_retired", "retained_visible_until_original_deadline", "non_actionable"}),
    "RO-POS-008": ("positive", "multiple_fences_then_source_retirement", {"all_fenced_bindings_monotonically_retired", "all_original_fences_and_removals_preserved", "canonical_tuple_order", "current_facts_advance_independently"}),
    "RO-POS-009": ("positive", "replay_source_retirement", {"identical_batch_returns_prior_snapshot", "no_revision_advance", "no_retained_rewrite"}),
    "RO-NEG-001": ("negative", "validate_retained_copy", {"reject", "error_id:invalid_value", "state_unchanged"}),
    "RO-NEG-002": ("negative", "select_retained", {"reject", "error_id:route_selection_forbidden", "state_unchanged"}),
    "RO-NEG-003": ("negative", "admit_or_confirm_from_retained", {"reject", "error_id:precondition_failed", "state_unchanged"}),
    "RO-NEG-004": ("negative", "incomplete_fence_transition", {"reject", "error_id:generation_transition_incomplete", "current_and_retained_state_unchanged"}),
    "RO-NEG-005": ("negative", "validate_retained_tombstone_path", {"reject", "error_id:dangling_reference", "current_and_retained_state_unchanged"}),
    "RO-NEG-006": ("negative", "validate_retained_tombstone_path", {"reject", "error_id:dangling_reference", "current_and_retained_state_unchanged"}),
    "RO-NEG-007": ("negative", "retire_foreign_source", {"reject", "error_id:stale_source_epoch", "current_and_retained_state_unchanged"}),
    "RO-NEG-008": ("negative", "retire_foreign_epoch", {"reject", "error_id:stale_source_epoch", "current_and_retained_state_unchanged"}),
    "RO-NEG-009": ("negative", "retire_foreign_generation", {"reject", "error_id:stale_driver_generation", "current_and_retained_state_unchanged"}),
    "RO-NEG-010": ("negative", "retire_already_retired_epoch", {"reject", "error_id:stale_source_epoch", "current_and_retained_state_unchanged"}),
}

# Exact synthetic controls are independent of the fixture. Each row contains
# input values in CAPACITY_FIELDS order, then (result, H, C, recovery_blocked).
CAPACITY_FIELDS = ('history', 'current', 'upserts', 'same_binding_replacements', 'inferred', 'expiry_candidates', 'clock', 'fences', 'future_fence_tuples', 'mode', 'replay', 'earlier_error')
CAPACITY_CONTROLS = {
    'RO-CAP-boundary': (
        (20, 20, 0, 0, 0, 0, 'comparable', 0, 1, 'publish', False, ''),
        ('accept', 20, 20, False)),
    'RO-CAP-excess': (
        (21, 20, 0, 0, 0, 0, 'comparable', 0, 1, 'publish', False, ''),
        ('bounds_exceeded', 21, 20, True)),
    'RO-CAP-first_twenty': (
        (0, 0, 20, 0, 0, 0, 'comparable', 0, 1, 'publish', False, ''),
        ('accept', 0, 20, False)),
    'RO-CAP-second_twenty': (
        (20, 0, 20, 0, 0, 0, 'comparable', 0, 1, 'publish', False, ''),
        ('accept', 20, 20, False)),
    'RO-CAP-second_fence': (
        (40, 0, 0, 0, 0, 0, 'comparable', 2, 0, 'publish', False, ''),
        ('accept', 40, 0, False)),
    'RO-CAP-third_twenty': (
        (40, 0, 20, 0, 0, 0, 'comparable', 0, 1, 'publish', False, ''),
        ('bounds_exceeded', 40, 20, False)),
    'RO-CAP-refresh': (
        (20, 20, 20, 20, 0, 0, 'comparable', 0, 1, 'publish', False, ''),
        ('accept', 20, 20, False)),
    'RO-CAP-inferred': (
        (20, 20, 0, 0, 20, 0, 'comparable', 0, 1, 'publish', False, ''),
        ('accept', 20, 20, False)),
    'RO-CAP-mixed_paths': (
        (20, 10, 10, 0, 0, 0, 'comparable', 0, 2, 'publish', False, ''),
        ('accept', 20, 20, False)),
    'RO-CAP-expiry': (
        (40, 0, 20, 0, 0, 20, 'comparable', 0, 1, 'publish', False, ''),
        ('accept', 20, 20, False)),
    'RO-CAP-unknown_clock': (
        (40, 0, 20, 0, 0, 20, 'unknown', 0, 1, 'publish', False, ''),
        ('bounds_exceeded', 40, 20, False)),
    'RO-CAP-expired_current_reserved': (
        (21, 20, 0, 0, 0, 0, 'comparable', 0, 1, 'publish', False, ''),
        ('bounds_exceeded', 21, 20, True)),
    'RO-CAP-legacy_import': (
        (30, 20, 0, 0, 0, 0, 'unknown', 0, 1, 'restore', False, ''),
        ('import', 30, 20, True)),
    'RO-CAP-legacy_refusal': (
        (30, 20, 1, 0, 0, 0, 'unknown', 0, 1, 'publish', False, ''),
        ('bounds_exceeded', 30, 21, True)),
    'RO-CAP-legacy_expiry_recovery': (
        (30, 20, 0, 0, 0, 10, 'comparable', 0, 1, 'publish', False, ''),
        ('accept', 20, 20, False)),
    'RO-CAP-replay': (
        (40, 0, 20, 0, 0, 0, 'comparable', 0, 1, 'publish', True, ''),
        ('prior_result', 40, 20, False)),
    'RO-CAP-precedence': (
        (40, 0, 20, 0, 0, 0, 'comparable', 0, 1, 'publish', False, 'invalid_time'),
        ('invalid_time', 40, 20, False)),
    'RO-CAP-fence_boundary': (
        (0, 20, 0, 0, 0, 0, 'comparable', 127, 1, 'publish', False, ''),
        ('accept', 0, 20, False)),
    'RO-CAP-fence_excess': (
        (0, 0, 20, 0, 0, 0, 'comparable', 128, 1, 'publish', False, ''),
        ('bounds_exceeded', 0, 20, False)),
    'RO-CAP-invalid_fence_restore': (
        (0, 20, 0, 0, 0, 0, 'unknown', 128, 1, 'restore', False, ''),
        ('bounds_exceeded', 0, 0, False)),
    'RO-CAP-invalid_empty_fence_restore': (
        (0, 0, 0, 0, 0, 0, 'unknown', 128, 1, 'restore', False, ''),
        ('bounds_exceeded', 0, 0, False)),
    'RO-CAP-empty_generation_fence_reservation': (
        (0, 0, 0, 0, 0, 0, 'comparable', 128, 1, 'publish', False, ''),
        ('bounds_exceeded', 0, 0, False)),
}
NON_ADVANCE = ["state", "revisions", "sequence", "replay", "claims", "evidence_ownership"]
CAPACITY_CASES = {
    ident: {
        "id": ident,
        "polarity": "positive" if outcome[0] in ("accept", "import", "prior_result") else "negative",
        "operation": "bounded_admission",
        "input": dict(zip(CAPACITY_FIELDS, values)),
        "expect": dict(zip(("result", "H", "C", "recovery_blocked"), outcome),
                       unchanged=[] if outcome[0] in ("accept", "import") else NON_ADVANCE),
    }
    for ident, (values, outcome) in CAPACITY_CONTROLS.items()
}
# Existing live tuples differ from proposed tuples when admitting a generation.
# Proposed restore input may be structurally invalid; it never becomes committed.
for ident, row in CAPACITY_CASES.items():
    row['input']['current_unfenced_tuples'] = (
        1 if row['input']['current'] or ident == 'RO-CAP-invalid_empty_fence_restore' else 0)

for ident in ('RO-CAP-invalid_fence_restore', 'RO-CAP-invalid_empty_fence_restore'):
    CAPACITY_CASES[ident]['operation'] = 'structural_restore'
    CAPACITY_CASES[ident]['expect']['unchanged'] = ['empty_state', 'revisions', 'sequence', 'replay', 'claims', 'evidence_ownership']

CAPACITY_CASES['RO-CAP-refresh']["input"]['refresh_repetitions'] = 3
CAPACITY_CASES['RO-CAP-mixed_paths']["input"]['path_groups'] = [
    {'count': 10, 'candidate_id': 'candidate:meter:voltage', 'candidate_revision': '7', 'jcs_key': '{"field":"voltage"}', 'binding_id': 'binding:meter:a', 'source_id': 'source:meter', 'source_epoch_id': 'epoch:meter:1', 'driver_generation': '4'},
    {'count': 10, 'candidate_id': 'candidate:other:voltage', 'candidate_revision': '7', 'jcs_key': '{"field":"voltage"}', 'binding_id': 'binding:meter:b', 'source_id': 'source:other', 'source_epoch_id': 'epoch:meter:2', 'driver_generation': '1'},
]
CAPACITY_CASES['RO-CAP-expired_current_reserved']["input"]['currently_expired_observed'] = 20
CAPACITY_CASES['RO-CAP-fence_boundary']["input"]['path_groups'] = [
    {'count': 10, 'candidate_id': 'candidate:meter:voltage', 'candidate_revision': '7', 'jcs_key': '{"field":"voltage"}', 'binding_id': 'binding:meter:a', 'source_id': 'source:meter', 'source_epoch_id': 'epoch:meter:1', 'driver_generation': '4'},
    {'count': 10, 'candidate_id': 'candidate:other:voltage', 'candidate_revision': '7', 'jcs_key': '{"field":"voltage"}', 'binding_id': 'binding:meter:b', 'source_id': 'source:meter', 'source_epoch_id': 'epoch:meter:1', 'driver_generation': '4'},
]

CLAUSES = (
    "Require `H+C<=L`.",
    "Zero selects 40. An explicit value from 1 through 4096 selects that capacity.",
    "Out-of-range values reject kernel and managed host construction with\n`bounds_exceeded`.",
    "C includes every current observed instance even if presently evaluated expired:",
    "existing retained fences plus\nall distinct unfenced `(source_id,source_epoch_id,driver_generation)` tuples",
    "Import\nis not publication admission of new debt.",
    "Fence-only overcommit is structurally invalid under the existing cursor bound.",
    "A capacity-admitted generation can be fenced without capacity-induced failure.",
    "new debt is refused, and ordinary admission remains blocked while overcommitted.",
    "An identical accepted replay returns its prior result before new admission checks;",
    "Managed\nstartup MUST await the outcome of every required initial publication before",
    "A snapshot with more than the former 32 retained instances cannot be rolled back",
    "`retained` is separately sorted by retained-instance identity.",
    "an expired record is absent even when no later publication\noccurred.",
    "MUST NOT expose an unevaluated\n`Snapshot` as current state.",
    "`(candidate_id,candidate_revision,JCS(key),binding_id,source_epoch_id,driver_generation)`",
    "snapshot can represent up to 4096 retained instances per asset",
    "it removes the current candidate and every matching retained\ninstance.",
    "Retained-path validation is separate from current-fact validation.",
    "For `removal=source_retirement`, the binding and matching source descriptor MUST\nbe `retired` for the copied source ID and source epoch ID.",
    "Binding tombstone state is monotonic: `current -> fenced -> retired` or\n`current -> retired`.",
    "including its original `Removal=generation_fence`, and preserves the matching\ngeneration fence.",
    "A later distinct batch that retires an already retired epoch is\n`stale_source_epoch`.",
)

def validate_capacity(row: dict) -> None:
    """Check synthetic proposed-state arithmetic, not runtime admission."""
    if row != CAPACITY_CASES[row["id"]]:
        raise ValueError(f"bounded admission control differs: {row['id']}")
    x, expected = row["input"], row["expect"]
    if row['operation'] == 'structural_restore':
        # Each distinct fence and live tuple needs a distinct cursor. Rejection
        # leaves an empty destination, not an imported recovery-blocked asset.
        if x['mode'] != 'restore' or x['fences'] + x['current_unfenced_tuples'] <= 128:
            raise ValueError('structural restore control must exceed cursor capacity')
        if (expected['result'], expected['H'], expected['C'], expected['recovery_blocked']) != ('bounds_exceeded', 0, 0, False):
            raise ValueError('invalid restore must preserve the empty destination')
        return
    if x['fences'] + x['current_unfenced_tuples'] > 128:
        raise ValueError('committed prior state exceeds cursor capacity')
    h = x["history"] - (x["expiry_candidates"] if x["clock"] == "comparable" else 0)
    c = x["current"] + x["upserts"] - x["same_binding_replacements"]
    if "path_groups" in x:
        groups = x["path_groups"]
        if sum(group["count"] for group in groups) != c:
            raise ValueError("mixed-path current count differs")
        tuples = {(group["source_id"], group["source_epoch_id"], group["driver_generation"]) for group in groups}
        identities = {
            tuple(f"{group[axis]}:{ordinal}" if axis == "candidate_id" else group[axis]
                  for axis in AXES)
            for group in groups for ordinal in range(group["count"])
        }
        if len(tuples) != x["future_fence_tuples"] or len(identities) != c:
            raise ValueError("mixed-path identity or fence reservations differ")
    over = h + c > 40 or x["fences"] + x["future_fence_tuples"] > 128
    result = ("prior_result" if x["replay"] else x["earlier_error"] or
              ("import" if x["mode"] == "restore" else "bounds_exceeded" if over else "accept"))
    if (expected["H"], expected["C"], expected["result"], expected["recovery_blocked"]) != (h, c, result, over if x["mode"] == "restore" else h + x["current"] > 40 or x["fences"] + x["current_unfenced_tuples"] > 128):
        raise ValueError("bounded admission arithmetic differs")


def main() -> None:
    kernel, acceptance, serialization = (path.read_text(encoding="utf-8") for path in (KERNEL, ACCEPTANCE, SERIALIZATION))
    for clause in CLAUSES:
        if kernel.count(clause) != 1:
            raise ValueError(f"retained contract clause missing or repeated: {clause!r}")
    for token in ("## Retained-observation falsifiers", "retained-observation-acceptance.json"):
        if token not in acceptance:
            raise ValueError(f"retained acceptance reference missing: {token!r}")
    if "EvaluationView.retained" not in serialization:
        raise ValueError("retained serialization order is missing")
    data = json.loads(FIXTURE.read_text(encoding="utf-8"))
    if data.get("contract") != "helianthus.semantic.retained-observation.acceptance/v1" or data.get("kernel_contract") != "helianthus.semantic.kernel/v1" or data.get("retained_contract") != "helianthus.semantic.retained-observation/v1":
        raise ValueError("retained fixture contract pin differs")
    if data.get("identity_axes") != AXES:
        raise ValueError("retained fixture identity axes differ")
    if data.get("scenario_counts") != SCENARIO_COUNTS:
        raise ValueError("retained fixture scenario counts differ")
    rows = data.get("scenarios")
    if not isinstance(rows, list) or len(rows) != len(EXPECTED) + len(CAPACITY_CASES):
        raise ValueError("retained scenario count differs")
    seen = set()
    for row in rows:
        if not isinstance(row, dict) or not {"id", "polarity", "operation", "expect"}.issubset(row):
            raise ValueError("retained scenario shape differs")
        ident = row["id"]
        if ident in seen or (ident not in EXPECTED and ident not in CAPACITY_CASES):
            raise ValueError(f"retained scenario id differs: {ident!r}")
        seen.add(ident)
        if ident in CAPACITY_CASES:
            validate_capacity(row)
            continue
        polarity, operation, outcome = EXPECTED[ident]
        if row["polarity"] != polarity or row["operation"] != operation or set(row["expect"]) != outcome or len(row["expect"]) != len(outcome):
            raise ValueError(f"retained scenario differs: {ident}")
    actual_counts = {
        "positive": sum(row["polarity"] == "positive" for row in rows),
        "negative": sum(row["polarity"] == "negative" for row in rows),
        "total": len(rows),
    }
    if actual_counts != SCENARIO_COUNTS:
        raise ValueError("retained scenario rows do not match declared counts")
    tombstone = next(row for row in rows if row["id"] == "RO-NEG-005")
    retirement_tombstone = next(row for row in rows if row["id"] == "RO-NEG-006")
    if tombstone.get("mutation") != "replace_matching_fenced_binding_or_fence_axis":
        raise ValueError("retained tombstone-path mutation differs")
    if retirement_tombstone.get("mutation") != "replace_matching_retired_source_descriptor_axis":
        raise ValueError("retained retirement-tombstone mutation differs")
    fence = next(row for row in rows if row["id"] == "RO-POS-001")["input"]
    retired = next(row for row in rows if row["id"] == "RO-POS-002")["input"]
    mismatch = tombstone["input"]
    for label, scenario, state, tombstone_key in (("fence", fence, "fenced", "fence"), ("retirement", retired, "retired", "source")):
        path, binding, marker = scenario.get("candidate_path", {}), scenario.get("binding", {}), scenario.get(tombstone_key, {})
        axes = ("source_id", "source_epoch_id") + (("driver_generation",) if tombstone_key == "fence" else ())
        if binding.get("state") != state or any(path.get(axis) != binding.get(axis) or path.get(axis) != marker.get(axis) for axis in axes) or path.get("binding_id") != binding.get("binding_id"):
            raise ValueError(f"retained {label} tombstone path differs")
    if mismatch.get("candidate_path", {}).get("driver_generation") == mismatch.get("binding", {}).get("driver_generation"):
        raise ValueError("retained mismatch control is not mismatched")
    retirement_mismatch = retirement_tombstone["input"]
    if retirement_mismatch.get("retained_removal") != "source_retirement" or retirement_mismatch.get("binding", {}).get("state") != "retired" or retirement_mismatch.get("source", {}).get("state") != "retired" or retirement_mismatch.get("candidate_path", {}).get("source_epoch_id") == retirement_mismatch.get("source", {}).get("source_epoch_id"):
        raise ValueError("retained retirement mismatch control is not concrete")
    sequence = next(row for row in rows if row["id"] == "RO-POS-007")["input"]
    retained, binding, fence_marker, source = (sequence.get(key, {}) for key in ("retained", "binding", "fence", "source"))
    path = retained.get("candidate_path", {})
    if retained.get("removal") != "generation_fence" or binding.get("state") != "retired" or source.get("state") != "retired" or any(path.get(axis) != binding.get(axis) or path.get(axis) != fence_marker.get(axis) for axis in ("source_id", "source_epoch_id", "driver_generation")) or path.get("source_id") != source.get("source_id") or path.get("source_epoch_id") != source.get("source_epoch_id"):
        raise ValueError("fence-then-retirement sequence is incomplete")
    multiple = next(row for row in rows if row["id"] == "RO-POS-008")["input"]
    if multiple.get("fenced_generations") != ["2", "4", "6"] or multiple.get("binding_states") != ["retired", "retired", "retired"] or multiple.get("retained_removals") != ["generation_fence", "generation_fence", "generation_fence"] or multiple.get("source_state") != "retired":
        raise ValueError("multiple-fence retirement sequence is incomplete")
    replay = next(row for row in rows if row["id"] == "RO-POS-009")["input"]
    if replay.get("source_id") != "source:meter" or replay.get("source_epoch_id") != "epoch:meter:1" or replay.get("driver_generation") != "6" or replay.get("sequence") != "19":
        raise ValueError("retirement replay tuple is incomplete")
    controls = {row["id"]: row["input"] for row in rows if row["id"] in {"RO-NEG-007", "RO-NEG-008", "RO-NEG-009", "RO-NEG-010"}}
    if controls["RO-NEG-007"].get("header_source_id") == controls["RO-NEG-007"].get("retirement_source_id") or controls["RO-NEG-008"].get("header_source_epoch_id") == controls["RO-NEG-008"].get("retirement_source_epoch_id") or controls["RO-NEG-009"].get("header_driver_generation") == controls["RO-NEG-009"].get("retirement_driver_generation") or not controls["RO-NEG-010"].get("new_batch_digest"):
        raise ValueError("retirement rejection controls are incomplete")
    print("Retained observation v1: PASS; " + str(actual_counts["total"]) + " normative falsifiers (" + str(actual_counts["positive"]) + " positive, " + str(actual_counts["negative"]) + " negative)")

if __name__ == "__main__":
    main()
