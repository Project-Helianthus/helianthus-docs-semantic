"""Guard the documented succession rules pending SemReg implementation."""

import unittest
from pathlib import Path

API = Path(__file__).resolve().parents[1] / "api/v1"
SUCCESSION = (
    "\n### 2.5 Restoring a withdrawn subject under a successor source\n",
    "\n## 3. Qualification\n",
)
STAGING = (
    "\n### 2.4 Staging and committing related host publications\n",
    "\n### 2.5 Restoring a withdrawn subject under a successor source\n",
)
LIFECYCLE = ("\n### 6.7 Resource lifecycle\n", "\n### 6.8 Rules\n")

# Each rule pairs required contract text with a regression the guard must reject.
STAGING_RULES = (
    (
        "Withdraw withdraws each resource",
        "One commit for the home explicitly changes each resource that the source owns there "
        "from `current` to `withdrawn`, with a new revision "
        "([graph section 6.7](graph.md#67-resource-lifecycle)), and retires the source epoch.",
        "One commit for the home retires the source epoch.",
    ),
)
SUCCESSION_RULES = (
    (
        "granted active handle",
        "An active publishing handle whose source is granted the home can publish",
        "Any publishing handle can publish",
    ),
    (
        "whole commit refused",
        "If one fails, it refuses the whole commit.",
        "If one fails, it skips that record.",
    ),
    (
        "accepted state decides the release",
        "**The accepted state** decides condition 1, the recorded values in condition 2 and "
        "the state of the resource in every home in condition 4. The commit cannot supply "
        "these itself.",
        "The commit can supply the withdrawal itself.",
    ),
    (
        "prospective state decides the identity basis",
        "**The prospective state** decides condition 3 and the anchor-key check in condition "
        "4. It is the accepted state with the complete commit applied.",
        "The accepted state also decides condition 3.",
    ),
    (
        "first binding in the restoration commit",
        "The successor can therefore publish its first binding and qualified link in the "
        "restoration commit.",
        "The successor publishes its binding and qualified link in an earlier commit.",
    ),
    (
        "owner withdrawn",
        "The accepted snapshot then has the resource as `withdrawn`, and the owner has no "
        "current source epoch there.",
        "The accepted snapshot then has the resource as `withdrawn`.",
    ),
    (
        "accepted Withdraw required",
        "The recorded owner's `Withdraw` was accepted for the home.",
        "The recorded owner's records ended in the home.",
    ),
    (
        "Withdraw withdraws each resource",
        "That commit withdraws each resource the owner still has `current` there and retires "
        "its source epoch.",
        "That commit retires its source epoch.",
    ),
    (
        "epoch retirement withdraws nothing",
        "Retiring the epoch alone does not withdraw a resource.",
        "Retiring the epoch also withdraws its resources.",
    ),
    (
        "only Withdraw leaves no current epoch",
        "Only an accepted `Withdraw` can leave a host-owned source without a current epoch.",
        "An ordinary `PublicationBatch` can also leave a host-owned source without a current "
        "epoch.",
    ),
    (
        "SemReg owns the lifecycle",
        "SemReg assigns the source epoch and the driver generation, and only SemReg forms a "
        "source retirement or a generation fence.",
        "The publisher can assign the source epoch and form a source retirement.",
    ),
    (
        "publishing port refuses lifecycle fields",
        "`Publish` and `Stage` refuse an input batch that sets any of these fields with "
        "`stale_driver_generation`. This includes a retirement paired with a replacement "
        "descriptor. The owner then keeps its epoch and its subject.",
        "`Publish` and `Stage` accept a retirement paired with a replacement descriptor.",
    ),
    (
        "no public replacement method",
        "This section adds no method that replaces an epoch.",
        "The publishing handle has a method that replaces an epoch.",
    ),
    (
        "kernel admits a same-source replacement",
        "**A kernel epoch replacement is not a withdrawal.** The kernel admits an internal "
        "batch that retires a source's old epoch and supplies the same source's new current "
        "descriptor",
        "The kernel refuses every batch that retires a source epoch",
    ),
    (
        "only SemReg forms the kernel batch",
        "For a host-owned source, only SemReg can form that batch.",
        "For a host-owned source, the publisher can submit that batch.",
    ),
    (
        "replacement keeps validation and revisions",
        "The normal validation applies. The replacement alone leaves each resource and its "
        "revision unchanged",
        "The replacement withdraws each resource",
    ),
    (
        "replacement releases nothing",
        "It does not release ownership or transfer the subject to another source.",
        "It releases the subject to another source.",
    ),
    (
        "not a withdrawal",
        "A closed or fenced handle, a stopped process, a removed grant, a stale value or "
        "an unresolved commit outcome is not a withdrawal.",
        "A closed or fenced handle is a withdrawal.",
    ),
    (
        "Withdraw names only its own records",
        "`Withdraw` explicitly withdraws only the records of its own source.",
        "`Withdraw` also explicitly withdraws the records of other sources.",
    ),
    (
        "dependency closure crosses sources",
        "The kernel then applies its existing dependency closure to the same prospective "
        "commit. It withdraws each inferred candidate whose input no longer resolves, and "
        "the candidates that depend on it, whichever source published them",
        "The inferred candidates of other sources remain current.",
    ),
    (
        "dependent peer fact does not block",
        "An inferred fact that another source computed from an observation of the earlier "
        "source therefore ends in that commit and does not block it.",
        "An inferred fact that another source computed from an observation of the earlier "
        "source blocks that commit.",
    ),
    (
        "closure grants nothing",
        "The closure gives no source a right to withdraw a record of another source.",
        "The closure lets a source withdraw a record of another source.",
    ),
    (
        "references checked after the closure",
        "The host checks [RES-8](graph.md#68-rules) against the records that remain after "
        "the closure.",
        "The host checks [RES-8](graph.md#68-rules) before the closure.",
    ),
    (
        "peer record blocks the withdrawal",
        "Another source of the home can hold a current record that does not depend on the "
        "withdrawn records but names a resource of the earlier source, for example a relation "
        "with a `configuration` basis. While such a record remains, the commit for that home "
        "is refused with `dangling_reference`.",
        "The commit is accepted while such a record remains.",
    ),
    (
        "blocked withdrawal changes nothing",
        "The refusal changes nothing, and the closure is discarded with it: the earlier "
        "source keeps its epoch and its resources, the other source keeps all its records, "
        "inferred facts included, and the successor is still refused.",
        "The refusal still withdraws the inferred facts of the other source.",
    ),
    (
        "peer withdraws its own record",
        "The source that published the remaining record withdraws it explicitly, or ends "
        "through its own `Withdraw`. The earlier source then resumes `Withdraw`. Neither the "
        "host nor the successor removes the remaining record for that source.",
        "The host removes the remaining record for that source.",
    ),
    (
        "relation in another home does not block",
        "A relation held in another home does not block the withdrawal.",
        "A relation held in another home blocks the withdrawal.",
    ),
    (
        "graph contract decides coherence",
        "Its coherence in a cut follows the complete rules of "
        "[graph section 11.3](graph.md#113-graph-cut-and-coherence), which this section does "
        "not change.",
        "While the resource is `withdrawn`, the relation is `stale`.",
    ),
    (
        "conflict survives the withdrawal",
        "The withdrawal alone does not decide it: a relation that those rules put in "
        "`conflict` stays in `conflict`, even if its target is withdrawn or in no member of "
        "the cut.",
        "The withdrawal alone decides it, also for a relation in `conflict`.",
    ),
    (
        "same subject",
        "The upsert has the same `ResourceID`, kind and anchor.",
        "The upsert has the same `ResourceID`.",
    ),
    (
        "successor's own current binding",
        "For a `native_identity` or `native_slot` anchor, the resource's origin names a "
        "current binding of the successor, and that binding has a `qualified` identity link.",
        "For a `native_identity` or `native_slot` anchor, the resource's origin names a "
        "retired binding of the earlier source.",
    ),
    (
        "native identity names the resource",
        "For a `native_identity` anchor, the link names the resource itself and carries "
        "its anchor key (RES-7).",
        "For a `native_identity` anchor, the link names the resource or its anchor parent "
        "chain.",
    ),
    (
        "parent does not identify the unit",
        "A link to a parent does not identify the unit, even when the upsert repeats the "
        "recorded anchor.",
        "A link to a parent identifies the unit.",
    ),
    (
        "slot chain stops at a native identity",
        "up to and including the nearest `native_identity` resource.",
        "up to its root.",
    ),
    (
        "linked native identity has its key",
        "A link that names a `native_identity` resource carries that resource's anchor key.",
        "A link that names a `native_identity` resource can omit the key.",
    ),
    (
        "component link has the unit key",
        "When the chain reaches a `native_identity` resource, a link that names a resource "
        "below it, the component itself included, also carries that key.",
        "A link that names the component itself needs no key.",
    ),
    (
        "replaced unit has other components",
        "The same position in a replaced unit is another component",
        "The same position in a replaced unit is the same component",
    ),
    (
        "operator basis",
        "For an `operator_slot` anchor, the origin is an operator origin with its "
        "authority and audit evidence.",
        "For an `operator_slot` anchor, any origin is accepted.",
    ),
    (
        "subject free",
        "The resource is `current` in no other home and `retired` in none, and no other "
        "current resource of the home has its anchor key.",
        "The resource is `current` in no other home.",
    ),
    (
        "last home only",
        "This home is the resource's last home: the one where the accepted state most "
        "recently had it `current`.",
        "Another home can hold the resource as `withdrawn`.",
    ),
    (
        "former home not restorable",
        "A `withdrawn` record that a move left in a former home cannot be restored by a "
        "successor, whether or not the owner in the last home has withdrawn.",
        "A `withdrawn` record that a move left in a former home can be restored by a "
        "successor.",
    ),
    (
        "resource record only",
        "The guarantee covers the resource record and its change to `current`, nothing else.",
        "The guarantee covers every record of the earlier source.",
    ),
    (
        "move back is a move",
        "A move to another home, a former home included, keeps the rules of",
        "A move to another home keeps the rules of",
    ),
    (
        "losing staged proposal",
        "Its proposal staged before that commit is refused with `revision_conflict`, and a "
        "new one with `duplicate_identity`.",
        "Its proposal staged before that commit is refused with `duplicate_identity`, and a "
        "new one with `duplicate_identity`.",
    ),
    (
        "refusal invisible",
        "**After a refusal** no part of the refused commit is visible, including records "
        "that were valid by themselves.",
        "**After a refusal** the valid records of the commit are visible.",
    ),
    (
        "old sample never current",
        "It is never served as current.",
        "It is served as current until its deadline.",
    ),
    (
        "one current source",
        "observations become visible in one step, and only the successor is their current "
        "source.",
        "observations become visible, and both sources are current.",
    ),
    (
        "revision continues",
        "The resource takes the revision after the withdrawn one.",
        "The resource restarts at revision 1.",
    ),
    (
        "last home recovers",
        "The host restores the state of each resource, its recorded owner and its last home "
        "together.",
        "The host restores the state of each resource and its recorded owner together.",
    ),
    (
        "unwithdrawn owner after restart",
        "In both cases the source is still the active owner, and the successor is refused.",
        "In both cases the successor is admitted after the restart.",
    ),
    (
        "recovery withdraws a current resource",
        "That commit changes a `current` resource to `withdrawn` and retires the source "
        "epoch. After it is accepted, the host publishes the successor.",
        "That commit retires the source epoch. The host then publishes the successor.",
    ),
    (
        "blocked withdrawal recovers",
        "That record and the owner are restored as they were. If the other source no longer "
        "runs, the host grants it the home again, opens it and withdraws the record.",
        "The restart drops that record.",
    ),
    (
        "accepted restoration recovers",
        "Recovery restores the whole commit with the successor as owner.",
        "Recovery restores the earlier source as owner.",
    ),
    (
        "refused restoration recovers the accepted state",
        "Recovery restores the last accepted state, without any record of the attempt. If "
        "the resource is `withdrawn` there, the successor can publish again.",
        "Recovery restores the withdrawn state. The successor can publish again.",
    ),
    (
        "accepted competitor survives a refusal",
        "If another successor's restoration was accepted first, the resource stays `current` "
        "at its accepted revision under that source, and the refused source meets an active "
        "owner.",
        "If another successor's restoration was accepted first, the resource is `withdrawn`.",
    ),
    (
        "first binding conformance",
        "The successor has no binding or link in the home before its restoration commit, and "
        "that commit succeeds.",
        "The successor has a binding and link in the home before its restoration commit.",
    ),
    (
        "publishing port lifecycle conformance",
        "Let that owner then submit, through `Publish` and through `Stage`, a batch that "
        "retires its own epoch, once without and once with a replacement descriptor. Each "
        "batch is refused with `stale_driver_generation`, and the epoch stays current. The "
        "successor is still refused until the owner's `Withdraw` is accepted.",
        "Let that owner then replace its epoch in one published batch: the batch succeeds.",
    ),
    (
        "kernel replacement conformance",
        "Check the kernel rule separately, with an internal batch applied to the kernel and "
        "not submitted through a publishing handle. The batch retires a source's epoch and "
        "supplies the same source's new current descriptor. It succeeds, and a `current` and "
        "a `withdrawn` resource each keep their state and revision.",
        "The kernel refuses the replacement.",
    ),
    (
        "owner restoration conformance",
        "In a separate run, let that owner restore the circuit while its epoch is current: "
        "the commit succeeds.",
        "In a separate run, let that owner restore the circuit while its epoch is current: "
        "the commit is refused.",
    ),
    (
        "current resource recovery conformance",
        "reopen while the circuit is still `current` under its owner, and complete the "
        "owner's `Withdraw`: the circuit is `withdrawn` at its next revision, and the "
        "successor then succeeds.",
        "reopen while the circuit is still `current` under its owner: the successor succeeds.",
    ),
    (
        "dependent peer fact conformance",
        "let a second granted source hold an inferred fact computed from an observation of "
        "the owner. The owner's `Withdraw` succeeds, the snapshot that has the circuit "
        "`withdrawn` does not have the inferred fact as current, and the successor then "
        "succeeds.",
        "let a second granted source hold an inferred fact computed from an observation of "
        "the owner. The owner's `Withdraw` is refused.",
    ),
    (
        "peer record conformance",
        "Repeat with the inferred fact and a `configuration` relation of the second source to "
        "the circuit. The owner's `Withdraw` is refused, the inferred fact, the relation and "
        "the circuit stay current, and the successor is refused, before and after a reopen. "
        "After the second source withdraws the relation, the owner's `Withdraw` and the "
        "successor succeed.",
        "The owner's `Withdraw` succeeds and removes the relation.",
    ),
    (
        "former home conformance",
        "a successor granted only the first home is refused, before and after a reopen. It is "
        "still refused there after `Withdraw` completes in the second home, and a successor "
        "granted the second home then succeeds in the second home.",
        "a successor granted only the first home succeeds.",
    ),
    (
        "competing successors conformance",
        "commit one, refuse the other and reopen: the circuit is still `current` at revision "
        "6 under the accepted source.",
        "commit one, refuse the other and reopen: the circuit is `withdrawn`.",
    ),
    (
        "native identity conformance",
        "a link only to its parent, a link without a key and a link with another key are "
        "each refused, and a link to the child with its anchor key succeeds.",
        "a link only to its parent succeeds.",
    ),
    (
        "component position conformance",
        "A link directly to that `native_slot` resource is refused without the child's anchor "
        "key or with another key, and succeeds with the child's key.",
        "A link directly to that `native_slot` resource succeeds.",
    ),
)
LIFECYCLE_RULES = (
    (
        "last home only",
        "the home is granted to the successor and is the last one where the resource was "
        "`current`,",
        "the home is granted to the successor,",
    ),
    (
        "native identity basis",
        "For a `native_identity` anchor that basis is a qualified link to the resource "
        "itself with its anchor key. A link to its parent is not enough.",
        "A qualified link to its parent is enough.",
    ),
    (
        "component basis",
        "For a `native_slot` component of a `native_identity` unit, the link carries the "
        "anchor key of that unit, also when it names the component directly.",
        "For a `native_slot` component, a link to the component is enough.",
    ),
    (
        "takeover refused",
        "A source that presents a resource of another, active owner is attempting a "
        "takeover, and the host refuses it.",
        "A source that presents a resource whose owner is active is attempting a takeover, "
        "and the host refuses it.",
    ),
    (
        "active owner restores its own resource",
        "An active owner can restore its own withdrawn resource, which is not a takeover.",
        "The rule also applies to the owner.",
    ),
    (
        "retirement final",
        "No source, the owner included, restores a `retired` resource (RES-4).",
        "The owner can restore a `retired` resource.",
    ),
)
# Statements that would forbid the kernel's epoch replacement by the same source.
BLANKET_RETIREMENT_BANS = (
    "Only `Withdraw` ends the source epoch",
    "`PublicationBatch` that carries a source retirement",
)
# Statements that would let a publisher submit the kernel's epoch replacement.
PUBLISHER_REPLACEMENT_PROMISES = (
    "Replacement by the same source is allowed",
    "Let the owner then replace its epoch",
    "does not supply the new current descriptor, published directly or staged",
)
# Coherence values that only graph section 11.3 assigns. A condition for one of them
# in this section would be a second definition that can hide a conflict.
GRAPH_COHERENCE_VALUES = ("`coherent`", "`stale`", "`dangling`", "`outside_cut`", "`excluded`")
# The start of each refused attempt, in table order, with its error.
REFUSALS = (
    ("A source without a grant", "`invalid_value`"),
    ("A replaced or withdrawn handle", "`stale_driver_generation`"),
    ("`source:plant.b` presents the circuit while", "`duplicate_identity`"),
    ("`source:plant.a` withdrew only the circuit", "`duplicate_identity`"),
    ("The circuit moved from `asset:heating` to another home", "`duplicate_identity`"),
    ("The circuit is `retired`", "`duplicate_identity`"),
    ("The kind or the anchor differs", "`identity_drift`"),
    ("The successor's native binding has no qualified link", "`identity_not_qualified`"),
    ("A withdrawn resource has a `native_identity` anchor", "`identity_not_qualified`"),
    ("A withdrawn component has a `native_slot` anchor", "`identity_not_qualified`"),
)


def section(text, bounds):
    heading, next_heading = bounds
    _, found, remainder = text.partition(heading)
    body, end, _ = remainder.partition(next_heading)
    return body if found and end else ""


def missing_rules(body, rules):
    joined = " ".join(body.split())
    return [name for name, required, _ in rules if required not in joined]


def refusal_rows(body):
    _, _, table = body.partition("| Attempt | Why it is not a succession | Error |\n")
    rows = []
    for line in table.splitlines()[1:]:
        if not line.startswith("|"):
            break
        attempt, _, error = (cell.strip() for cell in line.strip("|").split("|"))
        rows.append((attempt, error))
    return rows


class SuccessorPublicationContract(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        driver = (API / "driver-contract.md").read_text(encoding="utf-8")
        graph = (API / "graph.md").read_text(encoding="utf-8")
        cls.succession = section(driver, SUCCESSION)
        cls.contracts = (
            (section(driver, STAGING), STAGING_RULES),
            (cls.succession, SUCCESSION_RULES),
            (section(graph, LIFECYCLE), LIFECYCLE_RULES),
        )

    def test_rules_are_present(self):
        for body, rules in self.contracts:
            self.assertEqual(missing_rules(body, rules), [])

    def test_reversed_rules_are_rejected(self):
        for body, rules in self.contracts:
            joined = " ".join(body.split())
            for name, required, reversed_rule in rules:
                with self.subTest(rule=name):
                    self.assertIn(required, joined)
                    mutated = joined.replace(required, reversed_rule)
                    self.assertEqual(missing_rules(mutated, rules), [name])

    def test_no_blanket_ban_on_epoch_retirement(self):
        joined = " ".join(self.succession.split())
        for ban in BLANKET_RETIREMENT_BANS:
            with self.subTest(ban=ban):
                self.assertNotIn(ban, joined)

    def test_no_publisher_submitted_epoch_replacement(self):
        joined = " ".join(self.succession.split())
        for promise in PUBLISHER_REPLACEMENT_PROMISES:
            with self.subTest(promise=promise):
                self.assertNotIn(promise, joined)

    def test_no_second_definition_of_relation_coherence(self):
        self.assertTrue(self.succession)
        for value in GRAPH_COHERENCE_VALUES:
            with self.subTest(value=value):
                self.assertNotIn(value, self.succession)

    def test_each_refused_attempt_has_its_error(self):
        rows = refusal_rows(self.succession)
        self.assertEqual([error for _, error in rows], [error for _, error in REFUSALS])
        for (attempt, _), (start, _) in zip(rows, REFUSALS):
            self.assertTrue(attempt.startswith(start), attempt)


if __name__ == "__main__":
    unittest.main()
