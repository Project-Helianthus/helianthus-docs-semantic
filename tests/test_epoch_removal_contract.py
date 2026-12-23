#!/usr/bin/env python3
"""Check the ended-record removal vectors against a model of the kernel rule.

The model is written from the sections of api/v1/kernel.md and not read from the
vector file. It is not a publication kernel or a host; it keeps the vectors and
the published rule from drifting apart. Each rule of the model can be switched
off, and the vectors must then notice.
"""
from __future__ import annotations

import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
API = ROOT / "api/v1"
FIXTURE = json.loads((API / "epoch-removal-acceptance.json").read_text(encoding="utf-8"))
ROWS = {row["id"]: row for row in FIXTURE["scenarios"]}


def flat(name):
    return " ".join((API / name).read_text(encoding="utf-8").split())


def holds(holder, off):
    """Whether one record holds what it names."""
    kind, state = holder["kind"], holder["state"]
    if kind in off:
        return False
    if kind == "retained_observation":
        return state == "unexpired" or (state == "unknown" and "unknown_expiry" not in off)
    if kind in ("service", "capability"):
        return state != "withdrawn" or "withdrawn_holds_nothing" in off
    if kind == "resource":
        return state == "current" or "withdrawn_holds_nothing" in off
    return True


def epoch_key(row, off):
    return (None if "source_id" in off else row["source_id"],
            None if "source_epoch_id" in off else row["source_epoch_id"])


def removal(data, off=frozenset()):
    holders = [row for row in data["holders"] if holds(row, off)]
    held_epochs = {epoch_key(row, off) for row in holders}
    held_bindings = {row.get("binding_id") for row in holders}
    epochs, bindings = [], []
    for epoch in data["epochs"]:
        ended_now = epoch["ended_by_this_batch"] and "same_batch" not in off
        if epoch["state"] == "retired" and not ended_now and epoch_key(epoch, off) not in held_epochs:
            epochs.append({"source_id": epoch["source_id"], "source_epoch_id": epoch["source_epoch_id"]})
    gone = {(row["source_id"], row["source_epoch_id"]) for row in epochs}
    current = {(row["source_id"], row["source_epoch_id"]) for row in data["epochs"] if row["state"] == "current"}
    for binding in data["bindings"]:
        place = (binding["source_id"], binding["source_epoch_id"])
        ended = binding["state"] != "current" or binding["link"] == "withdrawn"
        ended_now = binding["ended_by_this_batch"] and "same_batch" not in off
        alone = place in current or "whole_epoch" in off
        held = binding["binding_id"] in held_bindings or ("binding_id" in off and bool(held_bindings - {None}))
        if place in gone or (alone and ended and not ended_now and not held):
            bindings.append(binding["binding_id"])
    return {"removed_epochs": epochs, "removed_bindings": bindings}


def repeated_restart(data, off=frozenset()):
    """Count the sources of one asset over restarts that replace the epoch."""
    held, admitted, most = set(), 0, 0
    for start in range(1, data["starts"] + 1):
        previous = start - 1 or None
        kept = set(held)
        if data["retained_within_retention"] and previous:
            kept.add(previous)
        if data["resource_published_once"] and start > 1:
            kept.add(1)
        if "removal" in off:
            kept = set(range(1, start))
        sources = kept | {start} | ({previous} if previous else set())
        if len(sources) > data["source_limit"]:
            return {"admitted_starts": admitted, "most_sources": most, "error_id": "bounds_exceeded"}
        held, admitted, most = kept, start, max(most, len(sources))
    return {"admitted_starts": admitted, "most_sources": most, "error_id": None}


def late_batch(data):
    batch = data["batch"]
    if data["refusing_party"] == "host":
        error = None if batch["host_generation"] == data["open_host_generation"] else "stale_source_epoch"
    elif batch["source_epoch_id"] != data["current_source_epoch_id"] and not batch["carries_descriptor"]:
        error = "stale_source_epoch"
    elif batch["expected_semantic_revision"] != data["asset_semantic_revision"]:
        error = "revision_conflict"
    else:
        error = None
    return {"error_id": error, "state_unchanged": error is not None}


def apply(state, entry, retain_for, now):
    """Replace the current epoch; each epoch leaves one retained observation."""
    observed = dict(state["observed"])
    if state["current"]:
        observed[state["current"]] = now
    observed = {epoch: since for epoch, since in observed.items() if now - since < retain_for}
    keep = set(observed) | ({state["current"]} if state["current"] else set())
    return {"current": entry["source_epoch_id"], "observed": observed, "epochs": sorted(keep | {entry["source_epoch_id"]})}


def kept_state(data, clock_at_replay=False):
    retain_for, entries = int(data["retain_for_ns"]), data["entries"]

    def replay(state, tail, later):
        for entry in tail:
            now = int(data["clock_at_replay_ns"] if later else entry["evaluated_at_ns"])
            state = apply(state, entry, retain_for, now)
        return state

    empty = {"current": None, "observed": {}, "epochs": []}
    full = replay(empty, entries, False)
    equal = all(
        replay(json.loads(json.dumps(replay(empty, entries[:cut], False))), entries[cut:], clock_at_replay) == full
        for cut in range(len(entries) + 1)
    )
    return {"equal_at_every_kept_point": equal, "final_source_epoch_ids": full["epochs"]}


MODELS = {
    "apply_next_batch": removal,
    "repeated_restart": repeated_restart,
    "late_batch": late_batch,
    "restart_from_kept_state": kept_state,
}


class EpochRemovalVectors(unittest.TestCase):
    def test_header_and_counts(self):
        self.assertEqual(FIXTURE["contract"], "helianthus.semantic.epoch-removal.acceptance/v1")
        self.assertEqual(FIXTURE["kernel_contract"], "helianthus.semantic.kernel/v1")
        rows = FIXTURE["scenarios"]
        self.assertEqual(len(ROWS), len(rows))
        counts = {polarity: sum(row["polarity"] == polarity for row in rows) for polarity in ("positive", "negative")}
        self.assertEqual(FIXTURE["scenario_counts"], {**counts, "total": len(rows)})

    def test_every_vector_matches_the_rule(self):
        for ident, row in ROWS.items():
            with self.subTest(ident):
                self.assertEqual(MODELS[row["operation"]](row["input"]), row["expect"])

    def test_late_batch_vector_names_the_host(self):
        row = ROWS["ER-NEG-002"]
        self.assertEqual(row["input"]["refusing_party"], "host")
        self.assertEqual(row["expect"], {"error_id": "stale_source_epoch", "state_unchanged": True})

    def test_vectors_notice_each_rule_that_is_switched_off(self):
        rules = (
            "retained_observation", "unknown_expiry", "resource", "relation", "relation_absence",
            "fact_candidate", "service", "capability", "withdrawn_holds_nothing", "same_batch",
            "whole_epoch", "source_id", "source_epoch_id", "binding_id",
        )
        rows = [row for row in ROWS.values() if row["operation"] == "apply_next_batch"]
        for rule in rules:
            with self.subTest(rule):
                self.assertTrue(any(removal(row["input"], {rule}) != row["expect"] for row in rows))

    def test_restart_vectors_notice_missing_removal(self):
        row = ROWS["ER-POS-024"]
        self.assertEqual(repeated_restart(row["input"], {"removal"}),
                         {"admitted_starts": 32, "most_sources": 32, "error_id": "bounds_exceeded"})

    def test_kept_state_differs_when_replay_reads_a_new_clock(self):
        row = ROWS["ER-POS-027"]
        self.assertFalse(kept_state(row["input"], clock_at_replay=True)["equal_at_every_kept_point"])


class PublishedRule(unittest.TestCase):
    def test_kernel_states_the_rule_the_party_and_the_equality(self):
        kernel = flat("kernel.md")
        for text in (
            "an ended record leaves the snapshot when nothing current and no observation within its "
            "retention refers to it.",
            "The host refuses a late batch of a removed epoch with `stale_source_epoch`.",
            "The state after a restart from kept state therefore equals the state after a replay of all entries",
            "A batch never removes a record that the same batch ended.",
            "Limits are 32 sources, 128 bindings, 128 identity links, 4096 fact envelopes",
            "New publication after a restart uses a new source epoch unless sequence continuity is proved.",
        ):
            with self.subTest(text):
                self.assertIn(text, kernel)
        for text in ("retired descriptors remain resolvable", "retained while their source epochs remain relevant"):
            with self.subTest(text):
                self.assertNotIn(text, kernel)

    def test_pages_point_to_the_one_rule(self):
        self.assertIn("kernel.md#removal-of-ended-records", flat("graph.md"))
        acceptance = flat("acceptance.md")
        self.assertIn("epoch-removal-acceptance.json", acceptance)
        self.assertNotIn("resolvable non-actionable fenced/retired tombstones", acceptance)

    def test_driver_contract_keeps_the_cause_without_a_retry(self):
        driver = flat("driver-contract.md")
        for text in (
            "The host keeps the class and cause of the last failure when it schedules no retry.",
            "A start or a running instance that ends in `FAILED` states them",
            "When the host schedules a retry for a start error that supplies `DetailedFailure`, it includes the "
            "`Class` and `Cause` from `FailureDetail()` in the instance's retry status.",
            "carries it into the retry status, whose reason is `RETRY_SCHEDULED`.",
        ):
            with self.subTest(text):
                self.assertIn(text, driver)
        for text in ("Proposed optional failure reporting", "without reading the detail"):
            with self.subTest(text):
                self.assertNotIn(text, driver)


if __name__ == "__main__":
    unittest.main()
