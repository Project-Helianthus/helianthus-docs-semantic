"""Focused guard for conditional native calls (driver contract 8.6).

These checks pin the admission, scope, refusal and replay rules and every example
with its callback count, and include reversed cases that must be rejected.
"""

import re
import unittest
from pathlib import Path

DOCUMENT = Path(__file__).resolve().parents[1] / "api/v1/driver-contract.md"
HEADING = "### 8.6 Native calls that depend on a captured graph cut\n"
EXAMPLES = "#### Conditional call examples\n"


def section(text):
    return text.split(HEADING, 1)[1].split("\n## 9. ", 1)[0]


def normalize(text):
    return re.sub(r"\s+", " ", text)


def examples(body):
    lines = body.split(EXAMPLES, 1)[1].splitlines()
    rows = [line.strip("|").split("|") for line in lines if line.startswith("|")]
    return [tuple(cell.strip() for cell in row) for row in rows[2:]]


# Rule name -> (required statement, reversed statement that must be rejected).
RULES = {
    "same members and snapshots": (
        "the same member assets, each with the same snapshot identifier",
        "the same commit position"),
    "effective scope": (
        "This is the session scope of `SemanticInput(scope)`, narrowed by the "
        "asset filter of the capture.",
        "This is the asset filter of the capture."),
    "scope is checked against the capture": (
        "At admission, it checks the stated identifier and scope against its "
        "record of the named capture. The caller cannot establish the scope by "
        "stating it.",
        "At admission, it uses the scope that the caller states."),
    "pair that the capture did not return": (
        "If either value differs from the record, or the runtime has no record "
        "of the capture, the cut is unverifiable and the call is refused",
        "If either value differs from the record, the stated values are used"),
    "capture without a filter": (
        "A capture without an asset filter has the whole session scope, and an "
        "asset outside that scope is not part of the comparison.",
        "A capture without an asset filter covers the whole installation."),
    "whole installation": (
        "Only when neither the session nor the filter selects assets is the "
        "scope the whole installation.",
        "The scope is always the whole installation."),
    "committed state": (
        "It does not use the newest captured or retained cut, and it needs no "
        "capture of the new state.",
        "It uses the newest captured cut."),
    "members at admission": (
        "The compared member vector has exactly the members that a capture of "
        "the effective scope would have at the admission decision.",
        "The compared member vector has every asset with a committed snapshot."),
    "omitted asset with a committed snapshot": (
        "An asset that such a capture would omit as `source_unavailable` or "
        "`publication_withheld` is not a member, even if it has a committed "
        "snapshot.",
        "An omitted asset is a member when it has a committed snapshot."),
    "findings keep a member": (
        "An `excluded` or `ungraphed` asset stays a member.",
        "An `excluded` or `ungraphed` asset is not a member."),
    "omissions are not copied from the capture": (
        "The runtime does not reuse the omission list of the named capture.",
        "The runtime reuses the omission list of the named capture."),
    "asset omitted both times": (
        "An asset that is omitted both times does not change the cut.",
        "An asset that is omitted both times changes the cut."),
    "asset omitted once": (
        "An asset with a committed snapshot that is omitted only at the capture "
        "or only at admission changes the cut, also without a new commit.",
        "An asset changes the cut only through a new commit."),
    "omissions are part of the decision": (
        "no change of them takes effect between the comparison and the claim",
        "they can change between the comparison and the claim"),
    "unknown omission": (
        "If the runtime cannot establish whether an asset is omitted, the cut is "
        "unverifiable. It is also unverifiable while the durable outcome of a "
        "commit in an omitted in-scope asset is uncertain.",
        "If the runtime cannot establish whether an asset is omitted, the asset "
        "is left out."),
    "commit position": (
        "The commit position can advance while every member of the scope keeps "
        "its snapshot, for example after a commit in another asset. The cut is "
        "then unchanged.",
        "A newer commit position means a changed cut."),
    "one admission point": (
        "Typed and manual native calls have one admission point in the runtime, "
        "immediately before the callback is invoked.",
        "Typed and manual native calls are admitted during `Prepare`."),
    "indivisible decision": (
        "one indivisible decision there establishes all of the following and "
        "then claims the call",
        "separate checks establish the following after the call is claimed"),
    "nothing between checks and claim": (
        "No commit in the scope and no withdrawal or replacement of the "
        "registration takes effect between these checks and the claim.",
        "A commit can take effect between these checks and the claim."),
    "live registration stays required": (
        "a matching cut does not make a replaced registration valid",
        "a matching cut makes a replaced registration valid"),
    "replay response is kept": (
        "When the manual contract has a replay response for the request, the "
        "caller gets that response. The condition is not evaluated for the "
        "repeat, and nothing is dispatched again.",
        "The condition is evaluated again for a repeat."),
    "no check refuses a repeat for its cut": (
        "No early check and no admission decision refuses a repeat because of "
        "its cut.",
        "A repeat with a changed cut is refused with `revision_conflict`."),
    "refused call leaves no replay": (
        "A call that was refused before dispatch left no replay response, so "
        "the same request is then checked as a new action.",
        "A repeat of a refused call returns the refusal."),
    "changed cut": (
        "Refused with `revision_conflict`, stated as a changed cut.",
        "Admitted with a warning."),
    "unverifiable cut": (
        "Refused with `revision_conflict`, stated as a cut that could not be "
        "verified. It is not reported as changed.",
        "Refused with `revision_conflict`, stated as a changed cut as well."),
    "refusal has no effect": (
        "The prepared call stays unused. There is no receipt, no outcome, no "
        "recorded dispatch and no stored replay result, and neither callback is "
        "invoked.",
        "The prepared call is used and a receipt is recorded."),
    "refusal differs from a callback error": (
        "The call returns the refusal as not admitted, with nothing dispatched.",
        "The call returns the refusal as its outcome."),
    "later publication": (
        "It neither cancels an admitted call nor changes its outcome to a "
        "refusal",
        "It cancels an admitted call"),
    "publication does not wait": (
        "No commit waits for the callback or its I/O.",
        "A commit waits for the callback."),
    "calls without the condition": (
        "A native call without the condition behaves as before. A newer commit "
        "alone does not refuse it.",
        "Every native call has the condition."),
}

# Case, result, state of the prepared call, callback invocations.
EXPECTED_EXAMPLES = [
    ("No commit since the capture", "Admitted", "Used", "1"),
    ("Only `asset:garage` has a new commit, and the commit position advanced",
     "Admitted", "Used", "1"),
    ("`asset:heating` is committed as `S5`, and nobody captured it",
     "Refused: changed", "Unused", "0"),
    ("The session scope is `asset:heating`, the capture has no asset filter, and "
     "`asset:garage` joined after the capture", "Admitted", "Used", "1"),
    ("Neither the session nor the capture selects assets, and `asset:garage` "
     "joined after the capture", "Refused: changed", "Unused", "0"),
    ("The scope is `asset:heating` and `asset:garage`, the capture omitted "
     "`asset:garage` as `source_unavailable` although it has a committed "
     "snapshot, and it is still unavailable", "Admitted", "Used", "1"),
    ("The scope and the capture are the same as in the previous case, and "
     "`asset:garage` is available again without a new commit",
     "Refused: changed", "Unused", "0"),
    ("The scope is `asset:heating` and `asset:garage`, the capture returned both, "
     "and `asset:garage` became unavailable without a new commit",
     "Refused: changed", "Unused", "0"),
    ("The durable outcome of a commit in `asset:heating` is uncertain",
     "Refused: could not be verified", "Unused", "0"),
    ("The condition gives an identifier without a scope",
     "Refused: could not be verified", "Unused", "0"),
    ("The capture covered the whole installation and returned only "
     "`asset:heating`, the condition states its identifier with the scope "
     "`asset:heating`, and `asset:garage` joined after the capture",
     "Refused: could not be verified", "Unused", "0"),
    ("The method registration was replaced, and `S4` is still current",
     "Unavailable, as in section 8.5", "Unused", "0"),
    ("`S5` is committed after admission, while the callback runs",
     "The call continues, and the commit does not wait", "Used", "1"),
    ("The callback returns an error, also one named `revision_conflict`",
     "Outcome of an admitted call, with the error", "Used", "1"),
    ("A confirmed manual mutation was admitted and led to `S5`, its response was "
     "lost, and the same request is repeated with the same idempotency key and "
     "expected cut", "The manual replay response of the first call",
     "As in section 8.5", "0"),
    ("`S5` is committed before a call without the condition",
     "Admitted", "Used", "1"),
]


def failures(body):
    text = normalize(body)
    return [name for name, (rule, _) in RULES.items() if rule not in text]


class ConditionalNativeCallContract(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.body = section(DOCUMENT.read_text(encoding="utf-8"))

    def test_every_rule_is_present(self):
        self.assertEqual(failures(self.body), [])

    def test_negative_reversed_rules_are_rejected(self):
        text = normalize(self.body)
        for name, (rule, reversed_rule) in RULES.items():
            with self.subTest(rule=name):
                self.assertIn(rule, text)
                self.assertIn(name, failures(text.replace(rule, reversed_rule)))

    def test_every_example_has_its_result_and_count(self):
        self.assertEqual(examples(self.body), EXPECTED_EXAMPLES)

    def test_negative_reversed_callback_counts_are_rejected(self):
        for line in self.body.split(EXAMPLES, 1)[1].splitlines():
            count = re.search(r"\| ([01]) \|$", line)
            if count is None:
                continue
            with self.subTest(case=line):
                changed = f"| {1 - int(count[1])} |"
                mutated = self.body.replace(line, line[:count.start()] + changed)
                self.assertNotEqual(examples(mutated), EXPECTED_EXAMPLES)


if __name__ == "__main__":
    unittest.main()
