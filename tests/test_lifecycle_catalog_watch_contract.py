"""Focused guard for the lifecycle catalog watch contract (driver contract 2.2).

The section is a contract pending implementation. These checks pin its
machine-significant rules so a later edit cannot remove or reverse them, and
include negative cases that must be rejected.
"""

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOCUMENT = ROOT / "api/v1/driver-contract.md"
HEADING = "### 2.2 Coherent lifecycle catalog reads and publication notifications"
SIGNATURE = "func (s *Site) WatchLifecycleCatalog() (life.Catalog, <-chan struct{})"


def section(text):
    start = text.index(HEADING)
    end = text.index("\n## 3. ", start)
    return text[start:end]


def normalize(text):
    return re.sub(r"\s+", " ", text)


def table_row(body, label):
    for line in body.splitlines():
        if line.startswith("| " + label + " |"):
            return normalize(line)
    return ""


# Each rule is (name, predicate over the normalized section body).
RULES = [
    ("signature", lambda b: SIGNATURE in b),
    ("pending implementation",
     lambda b: "contract pending implementation" in b),
    ("no returned error or arguments",
     lambda b: "takes no reference, context or option, and returns no error" in b),
    ("catalog fields",
     lambda b: all(f"| `{f}` |" in b for f in ("Revision", "Drivers", "EventCursor"))),
    ("full identities ordered bytewise",
     lambda b: "full `InstanceID`" in b and "ordered bytewise" in b),
    ("detached copy", lambda b: "The value is detached" in b),
    ("revision is not a desired-state precondition",
     lambda b: "It is not a desired-state precondition" in b
     and "`SetDesired`" in b),
    ("application publication separate",
     lambda b: "not the embedding application's own publication" in b),
    ("no store write or reconciler wait",
     lambda b: "no store write, no store read, no wait for a reconciler" in b),
    ("view visible before wake",
     lambda b: "visible to `WatchLifecycleCatalog` before any signal" in b),
    ("coalescing",
     lambda b: "Publications may coalesce" in b
     and "A reader never counts wakes" in b),
    ("single-use signal",
     lambda b: "Each signal is single-use" in b
     and "never reuses a closed channel" in b
     and "never sends a value on it" in b),
    ("no missed change",
     lambda b: "no publication falls between them" in b
     and "no instant at which a change is missed" in b),
    ("eventless publication wakes",
     lambda b: "whether or not the publication carried an event" in b),
    ("nil signal ends watching",
     lambda b: "A nil signal means that watching has ended" in b),
    ("no fabrication",
     lambda b: "adds no event, no failure, no status, no refusal reason" in b),
    ("per-reference watch distinct",
     lambda b: "#### Per-reference Watch stays distinct" in b
     and "`Watch(ref)` keeps its behavior" in b),
    ("gap-only publication wakes",
     lambda b: "marks a gap in the event window without appending an event "
     "is still a publication of a changed view, and it closes the signal" in b),
    ("cursor after gap is resumable",
     lambda b: "is a cursor the retained event window reaches" in b
     and "never carries the cursor that the gap invalidated" in b),
    ("event cursor never names an invalidated cursor",
     lambda b: "| `EventCursor` | The cursor of the newest lifecycle event emitted "
     "at or before this view, provided the retained event window still reaches "
     "it. After a publication that marked a gap, it is instead a cursor the "
     "retained event window reaches" in b
     and "even when that cursor belongs to the newest event emitted" in b),
    ("overtaken sample is resynchronized not a defect",
     lambda b: "a later publication, possibly a second gap, landed between the "
     "sample and the event read" in b
     and "the reader resynchronizes again from the new catalog" in b
     and "Only when the new catalog shows the same revision and `EventCursor` "
     "as the sample" in b
     and "treat the unreachable cursor as a defect of the view" in b
     and "never by whether the earlier sample's signal has closed" in b
     and "even when the earlier signal has closed" in b
     and "A nil signal on that second call means that watching has ended" in b),
    ("deferred other-revision publication closes signal",
     lambda b: "closes the signal when it finally publishes a view other than "
     "the one the sample shows" in b),
    ("same-revision retry optional wake",
     lambda b: "may leave the signal open or close it" in b
     and "both conform" in b),
    ("other-revision retry must wake",
     lambda b: "must close the signal" in b),
    ("unpublished view exempt from revision equality",
     lambda b: "has the same content, except for the unpublished view" in b
     and "Before the service has published a view, the read returns an empty "
     "view with `Revision` zero" in b
     and "does not treat that unpublished view and a later view of revision "
     "zero as equal content" in b
     and "the first view, even one of revision zero, must close the signal" in b),
    ("withheld view only at startup",
     lambda b: "When startup fails on a read-only or unavailable store, the "
     "service publishes its own withheld view" in b
     and "after a successful startup yields no withheld view" in b
     and "the last published view stays, so its entries can still be `RUNNING`" in b
     and "no evidence that control is available" in b),
]

ROWS = ("Empty view", "Initial publication", "Deferred publication",
        "Read-only view or unavailable control state",
        "Shutdown of the watch", "No fabrication")


def failures(body):
    body = normalize(body)
    return [name for name, check in RULES if not check(body)]


class LifecycleCatalogWatchContract(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.text = DOCUMENT.read_text()
        cls.body = section(cls.text)

    def test_every_rule_is_present(self):
        self.assertEqual(failures(self.body), [])

    def test_table_covers_required_situations(self):
        for row in ROWS:
            self.assertTrue(table_row(self.body, row), row)

    def test_same_revision_retry_has_one_consistent_rule(self):
        body = normalize(self.body)
        deferred = table_row(self.body, "Deferred publication")
        self.assertIn("may leave the signal open or close it", deferred)
        self.assertNotIn("leaves the signal open, as in", deferred)
        # No sentence may require the signal to stay open for a same-revision
        # retry while another allows it to close.
        self.assertNotIn("closes nothing required", body)
        self.assertNotRegex(body, r"retry[^.|]*republishes the sampled revision "
                                  r"leaves the signal open")

    def test_initial_publication_without_event_wakes(self):
        row = table_row(self.body, "Initial publication")
        self.assertIn("closes the signal", row)
        self.assertIn("no event", row)

    def test_shutdown_is_wake_not_publication(self):
        row = table_row(self.body, "Shutdown of the watch")
        self.assertIn("a wake and not a publication", row)
        self.assertIn("nil signal", row)

    def test_existing_headings_are_kept(self):
        for heading in ("## 3. Qualification",):
            self.assertIn("\n" + heading, self.text)
        self.assertEqual(self.text.count(HEADING), 1)

    def test_negative_removed_or_reversed_rules_are_rejected(self):
        mutations = {
            "nil signal ends watching": ("A nil signal means that watching has "
                                         "ended", "A nil signal means nothing"),
            "no missed change": ("no publication falls between them",
                                 "a publication may fall between them"),
            "eventless publication wakes": (
                "whether or not the publication carried an event",
                "only when the publication carried an event"),
            "detached copy": ("The value is detached", "The value is shared"),
            "no store write or reconciler wait": (
                "no store write, no store read, no wait for a reconciler",
                "a store write and a wait for a reconciler"),
            "same-revision retry optional wake": (
                "may leave the signal open or close it",
                "leaves the signal open"),
            "gap-only publication wakes": (
                "and it closes the signal. The `EventCursor`",
                "and it leaves the signal open. The `EventCursor`"),
            "cursor after gap is resumable": (
                "never carries the cursor that the gap invalidated",
                "may carry the cursor that the gap invalidated"),
            "event cursor never names an invalidated cursor": (
                "provided the retained event window still reaches it",
                "whether or not the retained event window reaches it"),
            "overtaken sample is resynchronized not a defect": (
                "the reader resynchronizes again from the new catalog",
                "the reader treats the view as defective"),
            "overtaken sample is resynchronized not a defect (closed signal)": (
                "never by whether the earlier sample's signal has closed",
                "by whether the earlier sample's signal has closed"),
            "overtaken sample is resynchronized not a defect (same sample)": (
                "even when the earlier signal has closed",
                "unless the earlier signal has closed"),
            "overtaken sample is resynchronized not a defect (nil signal)": (
                "A nil signal on that second call means that watching has ended",
                "A nil signal on that second call means a defect"),
            "single-use signal": ("The host never reuses a closed channel",
                                  "The host may reuse a closed channel"),
            "deferred other-revision publication closes signal": (
                "closes the signal when it finally publishes a view other than "
                "the one the sample shows",
                "leaves the signal open when it finally publishes a view other "
                "than the one the sample shows"),
            "other-revision retry must wake": ("must close the signal",
                                               "need not close the signal"),
            "unpublished view exempt from revision equality": (
                "has the same content, except for the unpublished view",
                "has the same content"),
            "unpublished view exempt from revision equality (first view)": (
                "even one of revision zero", "of another revision"),
            "withheld view only at startup": (
                "after a successful startup yields no withheld view",
                "after a successful startup yields a withheld view"),
            "withheld view only at startup (no evidence)": (
                "no evidence that control is available",
                "evidence that control is available"),
        }
        for name, (old, new) in mutations.items():
            with self.subTest(rule=name):
                self.assertIn(old, normalize(self.body))
                mutated = normalize(self.body).replace(old, new)
                self.assertIn(name.split(" (")[0], failures(mutated))

    def test_negative_missing_section_is_rejected(self):
        self.assertTrue(failures(""))

    def test_negative_conflicting_same_revision_text_is_detected(self):
        conflicting = normalize(self.body).replace(
            "may leave the signal open or close it as a spurious wake",
            "leaves the signal open")
        self.assertRegex(conflicting, r"republishes the sampled revision "
                                      r"leaves the signal open")


if __name__ == "__main__":
    unittest.main()
