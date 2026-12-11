#!/usr/bin/env python3
"""Compare each contract vector's canonical outcome with an independent expectation.

The expectation map below is written from the rules of api/v1/driver-contract.md
and not read from the vector files. A vector file is accepted only when its
identifiers are exactly the required set and every canonical `expected` member is
equal to the expectation. Explanatory text is kept outside the compared outcome.
The native-reader rules are also required in the published native registry
item of that page. HTML comments and fenced examples are not that item. A
comment is not a bullet or a heading: one that repeats the registry marker,
or that hides a heading, leaves the published item where it is. A comment
that begins a line below the item's content column closes the item, so later
lines indented with the item stay outside it; stripping that comment first
must not pull them back in. A comment indented into the item, or one that
starts mid-line, does not close it. A column-zero `+` or `*` bullet ends the
item the same way a `-` bullet does, and a tab after that marker is the same
end as a space. An indented code block inside the item is not contract prose. A
Markdown heading ends the item when rendered GFM closes the list item there:
an ATX heading indented less than the item's content, or a setext underline
indented less than that content. Indent is a column count, and a tab advances
to the next multiple of four, so one tab keeps a rule inside a two-space item.
A heading indented with the item stays inside it, including a setext underline
at the content column after an unindented line. An ATX heading is recognized
after that content indent is removed, so four spaces still head a two-space
item and end its paragraph; rules resumed at column zero are outside the item.
An unindented thematic break ends the item on that line; a lazy continuation
above the break stays inside it. An indented code block does not reopen a
paragraph that a heading closed, so rules resumed at column zero after that
code block are outside the item. An indented thematic break does not reopen
that paragraph either, so rules resumed at column zero after the break are
outside the item. An unindented line of equals signs, or a standalone `--`,
after a lazy continuation stays in the item with that continuation. The NativeReader
sentences are the ones in that item: an earlier sentence that begins the same
way is not those sentences. A source line break does not change the rule,
including a break before `rate`. A copy of that clause earlier in the page,
inside an HTML comment, or inside a fenced example is not the published clause.
A fence marker inside an HTML comment is not a fence. The
consumer-rate clause stays: a consumer calls the reader at its own rate. A
wait for the driver's acquisition schedule does not replace or qualify that
clause, and extending it with a wait for the next device sample reverses it.
A fixture that matches this map does not pass once those sentences are removed.
Behaviour rules that have an executable form (retry normalization, path-node
allocation, composition evidence, the kernel Quality promotion wording) are
recomputed here as well. The retained-observation examples exercise a
synthetic capture and read and require the corresponding driver-contract rules.
"""
from __future__ import annotations

import copy
import hashlib
import json
import re
import struct
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import validate_family_catalog_v1 as family  # noqa: E402
import validate_kernel_v1 as kernel  # noqa: E402

LEGACY_DOMAIN = "helianthus.semgraph.resource/v1"
PATH_DOMAIN = "helianthus.semgraph.path-node/v1"
P1 = "resource:00000000000000000000000000000001"
P2 = "resource:00000000000000000000000000000002"
IDA = {"scheme": "scheme.ieee.eui48", "issuer": "", "token": "0A1B2C3D4E5F"}
IDB = {"scheme": "scheme.ieee.eui48", "issuer": "", "token": "0A1B2C3D4E60"}
BASE_KEY = {"installation": "inst-a", "driver_kind": "driver-x", "instance_key": "i1", "node_kind": "resource.bridge"}


def policy(budget=0, initial="0s", maximum="0s", jitter=0, enabled=False, p_initial="0s", p_maximum="0s"):
    return {"Budget": budget, "InitialDelay": initial, "MaxDelay": maximum, "JitterRatio": jitter,
            "Persistent": {"Enabled": enabled, "InitialDelay": p_initial, "MaxDelay": p_maximum}}


def retry(normalized):
    return {"outcome": "normalized retry policy", "normalized": normalized}


def compose(outcome, composition, verified, module, version, accepted):
    return {"outcome": outcome, "composition": composition, "composition_verified": verified,
            "module": module, "version": version, "accepted": accepted}


def early(outcome, handled, code, err, parsed):
    return {"outcome": outcome, "handled": handled, "exitCode": code, "err": err, "configuration_parsed": parsed}


def typed(outcome, accepted, **more):
    return dict({"outcome": outcome, "accepted": accepted}, **more)


EXPECTED = {
    "composition.json": {
        "K-RETRY-ZERO": retry(policy(0, "1s", "1s", 0.2)),
        "K-RETRY-BUDGET-NEGATIVE": retry(policy(0, "2s", "4s", 0.1)),
        "K-RETRY-INITIAL-NONPOSITIVE": retry(policy(2, "1s", "1s", 0.1)),
        "K-RETRY-MAX-BELOW-INITIAL": retry(policy(2, "5s", "5s", 0.1)),
        "K-RETRY-JITTER-ZERO": retry(policy(1, "1s", "8s", 0.2)),
        "K-RETRY-JITTER-NEGATIVE": retry(policy(1, "1s", "8s", 0)),
        "K-RETRY-JITTER-ABOVE": retry(policy(1, "1s", "8s", 0.5)),
        "K-RETRY-JITTER-KEPT": retry(policy(1, "1s", "8s", 0.5)),
        "K-RETRY-PERSISTENT-ENABLED": retry(policy(1, "1s", "8s", 0.3, True, "1s", "1s")),
        "K-RETRY-PERSISTENT-MAX-BELOW": retry(policy(1, "1s", "8s", 0.3, True, "3s", "3s")),
        "K-RETRY-PERSISTENT-DISABLED": retry(policy(1, "1s", "8s", 0.3, False, "-1s", "0s")),
        "K-CONFIG-HANDOFF": {
            "outcome": "per-instance secret reference handoff",
            "instances": [{"Instance": "i-a", "Enabled": True, "SecretRef": "ref-a"},
                          {"Instance": "i-b", "Enabled": True, "SecretRef": ""}],
            "host_resolves_secret": False, "neighbour_reference_shared": False, "operands_decoded_by": "factory"},
        "K-EARLY-HANDLED-EXIT": early("handled exit before flags", True, 3, None, False),
        "K-EARLY-HANDLED-ERROR": early("handled error before flags", True, 1, "present", False),
        "K-EARLY-NOT-HANDLED": early("not handled continues", False, 0, None, True),
        "K-EARLY-NONPARTICIPATING": {
            "outcome": "nonparticipating factory is not called", "factory_implements_interface": False,
            "called": False, "error": None},
        "K-COMPOSE-CLAIMED": compose("claimed composition with module and version", "composed", True,
                                     "synthetic.module", "1.0.0", True),
        "K-COMPOSE-MISSING-MODULE": compose("missing module rejected", "composed", True, None, "1.0.0", False),
        "K-COMPOSE-MISSING-VERSION": compose("missing version rejected", "composed", True,
                                             "synthetic.module", None, False),
        "K-COMPOSE-NOT-COMPOSED": compose("not_composed carries neither", "not_composed", False, None, None, True),
        "K-COMPOSE-NOT-COMPOSED-CARRIES": compose("not_composed carrying module rejected", "not_composed", False,
                                                  "synthetic.module", None, False),
        "K-VERIFICATION-HARDWARE": {
            "outcome": "tested_on_hardware needs a hardware test record", "verification": "tested_on_hardware",
            "evidence_kinds": ["specification"], "accepted": False},
        "K-CALENDAR-GUARD": {
            "outcome": "immutable acquisition with same-calendar guard",
            "reference": "one observed time and civil year, month and day",
            "check_same_calendar": "ok", "check_other_calendar_or_civil_day": "error"},
        "K-LINK-NODE-SLOT": {
            "outcome": "link node slot selects the reserved key", "slot": "uplink",
            "key": "configured parent plus slot anchor in installation, driver and instance scope",
            "transport_ownership_changed": False, "exclusive_claim_matching_changed": False,
            "empty_slot": "normal configured-link key construction"},
    },
    "identity.json": {
        "I-TWO-LIFECYCLES": {
            "outcome": "equal sorted node ids, link keys, endpoints, types, aliases and source links",
            "varied": ["factory order", "discovery order", "clocks", "generations"],
            "compared": "canonical graph results after reopening durable state",
            "excluded": ["cut digests", "timestamps", "leases"]},
        "I-THREE-INSTANCES": {
            "outcome": "three same-kind instances keep three disjoint node sets under their instance keys",
            "instances": 3, "shared_nodes": 0},
        "I-SHARED-EBUS": {
            "outcome": "two direct links and a shared bus keep one shared bus node",
            "shared_bus_nodes": 1, "direct_links": 2},
        "I-CHANGED-SERIAL": {
            "outcome": "a changed serial is a new unbound claim", "new_claim": "unbound", "old_reference": "kept",
            "history": "kept", "replacement_inferred": False, "rebind": "only a person"},
        "I-ABSENT-TARGET": {
            "outcome": "the same To is kept while the target is absent and on its return", "to": "unchanged",
            "complete_cut": "dangling", "partial_cut": "outside-cut",
            "on_return": "same key resolves with every retained claim and basis", "phantom_resource": False},
        "I-TWO-PUBLISHERS": {
            "outcome": "two publishers keep separate bases", "claims": 2,
            "after_first_withdrawn": {"remaining_claims": 1, "basis": "second publisher's"},
            "after_target_return": {"remaining_claims": 1, "basis": "second publisher's"}},
        "I-ALLOC-LEGACY-SLOT": {
            "outcome": "legacy slot id preserved", "domain": LEGACY_DOMAIN,
            "fields": ["resource.zone", "slot", P1, "zone-1"], "id": "resource:a0b7d12925ca145e10e3670e018086ce"},
        "I-ALLOC-LEGACY-KEY": {
            "outcome": "legacy native key id preserved", "domain": LEGACY_DOMAIN, "kind": "resource.equipment",
            "identity": IDA, "id": "resource:eb2e2bec29873eff6599e98733aaa17e"},
        "I-ALLOC-PATH-SLOT": {
            "outcome": "path-node slot id", "domain": PATH_DOMAIN,
            "key": dict(BASE_KEY, anchor={"tag": "slot", "parent": "", "slot": "primary"}),
            "id": "resource:70dc2ac7d92d82c2e1f254a5c532541d"},
        "I-ALLOC-PATH-KEY": {
            "outcome": "path-node key id", "domain": PATH_DOMAIN,
            "key": dict(BASE_KEY, anchor={"tag": "key", "identity": IDA}),
            "id": "resource:ee5fba45d9c4a6dfd8dad3236f362e93"},
        "I-ALLOC-INJECTIVE": {
            "outcome": "field boundaries cannot shift",
            "first": {"fields": ["a", "bc", "i1", "resource.bridge", "slot", "", "primary"],
                      "id": "resource:cba8c8d09199dde66a1cb714962a26ed"},
            "second": {"fields": ["ab", "c", "i1", "resource.bridge", "slot", "", "primary"],
                       "id": "resource:247e6998a2c167a928e81ca4c1b6facb"},
            "equal": False},
        "I-ALLOC-VARY": {
            "outcome": "every key field changes the id", "domain": PATH_DOMAIN,
            "base": dict(BASE_KEY, anchor={"tag": "slot", "parent": P1, "slot": "primary"},
                         id="resource:c26c0b683e132c9f0c564d4ad4513cf2"),
            "variants": [
                {"field": "installation", "value": "inst-b", "id": "resource:97c451ded54fdd490ebab2c1b4749cf2"},
                {"field": "driver_kind", "value": "driver-y", "id": "resource:1b53bf34dc9352a6afccea5c05ce34b0"},
                {"field": "instance_key", "value": "i2", "id": "resource:78bf3f7cd8944dce824e9655373a7970"},
                {"field": "node_kind", "value": "resource.link", "id": "resource:cd978b53e338794ad8dee422d892d828"},
                {"field": "parent", "value": "resource:00000000000000000000000000000002", "id": "resource:eca0387b619acfda72959460a3c38e41"},
                {"field": "slot", "value": "secondary", "id": "resource:169a3c1f6fbf49027d2ab9db12a2dfa0"},
                {"field": "anchor_tag", "value": "key with identity token 0A1B2C3D4E5F", "id": "resource:ee5fba45d9c4a6dfd8dad3236f362e93"},
                {"field": "digest", "value": "key with identity token 0A1B2C3D4E60", "id": "resource:0ad6658796b5672a89c7b900b716b268"},
            ],
            "all_distinct": True},
        "I-ALLOC-DOMAIN": {
            "outcome": "the two domains never collide", "fields": ["resource.bridge", "slot", "", "primary"],
            "legacy_id": "resource:0da424d548559cf247de0e155e51a59a",
            "path_node_id": "resource:2d3eb89ad2eb726c88d1ee4482c4ffb9", "equal": False},
    },
    "sources.json": {
        "S-THREE-PATHS": {
            "outcome": "one element with three paths, each a source link with priority, path, resolution and availability",
            "paths": 3, "data_from": "highest current source", "averaged": False},
        "S-TIE": {
            "outcome": "the most recent receipt wins a tie, and indistinguishable receipts use source-key order",
            "replay_refreshes_receipt": False, "unrelated_device_clocks_compared": False},
        "S-PRIORITY-TIE-ZERO": {
            "outcome": "typed priority-tie finding below the winner", "priority_tie": 0,
            "sources": ["lower-a", "lower-b"], "sample_values": None, "steps": None,
            "incomparable_marker": None, "winner": "unchanged"},
        "S-WITHIN-STEP": {
            "outcome": "a difference within the larger step is no finding", "difference": "0.4 K",
            "steps": ["0.5 K", "0.1 K"], "finding": None},
        "S-OVER-STEP": {
            "outcome": "a difference over the larger step is a finding and does not change the winner",
            "difference": "0.8 K", "steps": ["0.5 K", "0.1 K"],
            "finding": "disagreement with sources, values and steps", "winner": "unchanged"},
        "S-MISSING-WINNER": {
            "outcome": "the element shows unknown with no substitution by a lower source",
            "winner_state": "unknown", "lower_source_used": False},
        "S-STOPPED": {
            "outcome": "a stopped generation keeps the source and its last value visible as stale; the mirror is not authoritative",
            "state": "stale", "highest_source": "unchanged", "mirror_authoritative": False},
        "S-WITHDRAWAL": {
            "outcome": "withdrawal of the declaration removes the source from current contention",
            "contention": "removed", "sample_withdrawn_in_same_commit": True},
        "S-OWNER": {
            "outcome": "the command is routed to the setting owner only: no broadcast and not to the latest reader",
            "routed_to": "setting owner", "broadcast": False, "latest_reader": False,
            "no_owner_route": "nothing sent"},
        "S-INCOMPARABLE": {
            "outcome": "a pre-change mirror sample against a fresh sample is incomparable, not disagreement",
            "finding": "incomparable", "disagreement": False},
        "S-SLOTS": {
            "outcome": "two slots of one definition on one subject are two elements, each with its own source, candidate and route from one publisher commit",
            "elements": 2, "contend": False, "commits": 1},
    },
    "joins.json": {
        "J-ORDER": {"outcome": "opposite publication orders give the same join", "orders": "opposite",
                    "joins_equal": True},
        "J-NO-PROOF": {"outcome": "no proof leaves the join unapplied", "joined": False, "reason": "no proof",
                       "status": "unapplied"},
        "J-MATCH": {"outcome": "a matching proof joins and the certified survivor is the representative",
                    "joined": True, "representative": "certified survivor", "member_references_resolvable": True},
        "J-AMBIGUOUS": {"outcome": "ambiguous proof is unapplied with a finding", "joined": False,
                        "finding": "ambiguous"},
        "J-REPLAY": {"outcome": "a replay of the same certification changes nothing", "state_changed": False},
        "J-MFR-SERIAL": {
            "outcome": "a complete, equal, unambiguous manufacturer and serial pair resolves as one resource",
            "members": 2, "resources": 1, "scheme_id_used": False,
            "admitted_by": "session publisher with ownership stamp"},
        "J-MFR-SERIAL-MISSING": {"outcome": "a missing component infers no identity", "resources": 2,
                                 "reason": "kept"},
        "J-MFR-SERIAL-AMBIGUOUS": {"outcome": "an ambiguous serial infers no identity", "resources": 2,
                                   "reason": "kept"},
        "J-BINDING-LINK": {
            "outcome": "the configured binding association changes neither identity membership nor routes",
            "binding_resolves_to": "operator-selected resource", "unrelated_links": "survive",
            "certification": False,
            "withdrawals_with_pending": {"withdrawn_association": "disappears",
                                         "other_qualified_association": "pending until its eligible carry"},
            "redeclared_withdrawn_binding": {"link": "stays withdrawn", "proposed": False,
                                             "carried_by": "next eligible successor binding"}},
    },
    "consumers.json": {
        "C-NO-TRANSPORT": {
            "outcome": "a no transport publisher with a virtual node, typed links and an operator-declared observation keeping its Origin evidence",
            "transport": None, "virtual_node": "durable key", "typed_link_to_foreign_node": True,
            "foreign_to_foreign_link": "retained in the runtime overlay, resolved with no fabricated resource, kernel validation not relaxed",
            "origin_evidence": "kept", "start_output_receives": ["SemanticInput", "ScopedOperations"]},
        "C-DERIVED": {"outcome": "a derived value carries its lineage and is never presented as measured",
                      "origin": "derived", "lineage": "kept", "presented_as_measured": False},
        "C-CYCLE": {"outcome": "a formula cycle is rejected", "accepted": False, "reason": "cycle"},
        "C-REMOTE": {"outcome": "a remote read keeps (BridgeID, ID) and provenance under local publisher ownership",
                     "identity": "(BridgeID, ID)", "discovery_is_authority": False},
        "C-DONOR": {"outcome": "a consumer does not mutate a donor snapshot", "donor_snapshot_changed": False},
        "C-COLLIDE": {"outcome": "the same local id on two bridges does not collide", "bridges": 2,
                      "collision": False},
        "C-LOOP": {"outcome": "reflected origins and loops are rejected", "accepted": False},
        "C-ROUNDTRIP": {"outcome": "a serialized GraphQL round trip preserves the record", "preserved": True},
        "C-RESUME-ABA": {
            "outcome": "A to B to A returns both transitions, distinct from endpoint coalescing",
            "transitions": 2, "coalesced_to_endpoint": False, "order": "commit order"},
        "C-CROSS-ASSET": {
            "outcome": "a virtual total of two assets resolves each foreign input at its exact revision",
            "inputs": 2, "resolved_at": "exact revision", "local_candidate_lookup": False},
        "C-REMOTE-CUT": {"outcome": "every page belongs to one cut", "mixed_revision_view": False,
                         "advance_between_pages": "fails"},
        "C-REMOTE-RESYNC": {"outcome": "an expired or unavailable resume position is an explicit resync",
                            "resync": "explicit", "silent_mixed_cut": False},
        "C-LENS-SUM": {
            "outcome": "a phase-only sum on the same captured cut returns the exact typed value with the observed aggregate",
            "cut": "same", "sum": "typed value"},
        "C-LENS-PARTIAL": {
            "outcome": "a partial cut keeps its lens members and paging with a separate sum absence",
            "lens_result": "members and paging kept", "early_reason_return": False,
            "sum": "absence reason", "cut": "same"},
        "C-LENS-OUTSIDE": {"outcome": "an outside-scope request is refused", "accepted": False,
                           "scope_widened": False, "revision_switched": False},
        "C-INVOKE-CALLBOUND": {
            "outcome": "a call-bound invocation has no absolute deadline and cannot be serialized or replayed",
            "absolute_deadline": None, "serializable": False, "replayable": False,
            "timeout_dropped_opts_in": False},
        "C-INVOKE-FINITE": {"outcome": "ordinary invocation keeps the finite request and caller deadline rules",
                            "deadline": "finite"},
        "C-COMPOUND-PARTIAL": {
            "outcome": "a compound result reports partial with ordered steps", "partial": True, "steps": "ordered",
            "non_attempted_step": {"delivery": None, "acknowledgement": None, "readback": None},
            "native_coordinates_exposed": False},
        "C-EXECUTOR-REGISTER": {
            "outcome": "registration alone cannot authorize a send and an old unregister cannot remove its successor",
            "send_before_route_committed": False, "foreign_duplicate_or_retired": "refused",
            "stale_unregister_removes_successor": False},
        "C-NATIVE-RESUME": {
            "outcome": "unavailable history resyncs and an unavailable pinned cut returns revision_conflict",
            "history_unavailable": "resync", "pinned_cut_unavailable": "revision_conflict"},
        "C-NATIVE-READER": {
            "outcome": "a registered reader returns the driver's retained value with its time, starts, schedules or "
                       "sends no bus request, and the number of reader calls at each capture and each read through a "
                       "cut is independent of the driver's own acquisition",
            "retained": "driver's retained value with its time",
            "bus_request": "starts, schedules or sends none",
            "reader_calls": "each capture and each read through a cut, independent of the driver's own acquisition"},
        "C-NATIVE-OBSERVATION-PINNED": {
            "outcome": "the pinned read keeps the captured zero and receive metadata across driver and caller edits",
            "status": "current",
            "observation": {
                "encoded": [48],
                "raw": [0],
                "verification": "observed",
                "received_at": {"unix_nanoseconds": "100", "clock_id": "clock.synthetic", "uncertainty_ns": "3"},
                "freshness": "fresh",
                "age_ns": "0",
                "revision": "7",
                "derived": False,
                "name": "synthetic-native-point",
            },
            "reread_matches": True,
        },
        "C-NATIVE-OBSERVATION-STALE": {
            "outcome": "stale suppresses both payloads while retaining metadata",
            "status": "stale",
            "observation": {
                "verification": "observed", "freshness": "stale", "age_ns": "90000000000",
                "revision": "7", "derived": True,
            },
        },
        "C-NATIVE-OBSERVATION-EXPIRED": {
            "outcome": "expired reports stale while retaining expired freshness and suppressing both payloads",
            "status": "stale",
            "observation": {"freshness": "expired", "age_ns": "180000000000", "revision": "7"},
        },
        "C-NATIVE-OBSERVATION-ABSENT": {
            "outcome": "explicit absence returns absent with no payload or timing",
            "status": "absent",
            "observation": {"absent": True},
        },
        "C-NATIVE-OBSERVATION-REPLACED": {
            "outcome": "an older cut cannot read a successor at the same native key",
            "status": "unavailable",
            "instance_state": "replaced",
        },
    },
    "namespaces.json": {
        "N-CUT": {
            "outcome": "the same keys, membership, schema, value, ordering, errors, scope, redaction, action effects and terminal outcome of an accepted invocation through GraphQL and MCP",
            "surfaces": ["GraphQL", "MCP"], "same_cut_and_principal": True},
        "N-OWNER": {"outcome": "a conflicting owner of a namespace is rejected", "accepted": False},
    },
    "limits.json": {
        "L-QUERY": {"outcome": "the queried limit wins over the specification's", "applies": "queried limit",
                    "origin": "device query at first population"},
        "L-SPEC": {"outcome": "with no query the specification's limit applies", "applies": "specification's limit",
                   "origin": "specification clause"},
    },
    "structure.json": {
        "G-POS-SUBJ-CLASS-1": typed("a fact on a class-level dimension about an inverter accepted", True),
        "G-NEG-SUBJ-CLASS-1": typed("a resource of an undeclared class rejected with a reason", False,
                                    reason="undeclared class"),
        "G-POS-QUAL-1": typed("a declared qualifier accepted", True),
        "G-NEG-QUAL-1": typed("an undeclared qualifier rejected with a reason", False,
                              reason="undeclared qualifier"),
        "G-POS-PARAM-OMIT-1": typed("an intent with only its arguments accepted: optional omitted", True),
        "G-NEG-PARAM-REPEAT-1": typed("a repeated parameter rejected with a reason", False,
                                      reason="repeated parameter"),
        "G-NEG-PARAM-UNDECLARED-1": typed("an undeclared field rejected with a reason", False,
                                          reason="undeclared field"),
        "G-NEG-EVENT-PACK-1": typed("a foreign-pack payload fails the contract", False),
        "G-NEG-EVENT-RELATION-1": typed("a foreign-pack relation fails the contract", False),
        "G-POS-RELEASE-1": typed("the declared boolean false alone accepted under the release case: false alone",
                                 True),
        "G-NEG-RELEASE-MIXED-1": typed("a request carrying release and set arguments rejected: mixed case", False),
        "K-POS-026": typed(
            "A PV release accepts boolean false under the existing argument field ID and has no predicate.",
            True),
        "K-POS-027": typed(
            "An acknowledged EVSE release is unverified and reads nothing back.",
            True, execution_outcome='acknowledged_unverified'),
        "K-NEG-066": typed(
            "A release does not accept true.",
            False, error_id='invalid_value'),
        "K-NEG-067": typed(
            "Numeric zero is not boolean false.",
            False, error_id='invalid_value'),
        "K-NEG-068": typed(
            "A release cannot mix the numeric set and boolean release arguments.",
            False, error_id='invalid_value'),
        "K-NEG-069": typed(
            "A release cannot carry a fact predicate.",
            False, error_id='invalid_value'),
        "K-NEG-070": typed(
            "A numeric set intent requires its complete fact predicate.",
            False, error_id='invalid_value'),
        "K-NEG-071": typed(
            "A release record cannot carry readback even if the relation is inconclusive.",
            False, error_id='invalid_outcome'),
        "K-NEG-072": typed(
            "A release cannot report applied.",
            False, error_id='invalid_outcome'),
        "K-NEG-073": typed(
            "A release cannot report conflict.",
            False, error_id='invalid_outcome'),
        "K-NEG-074": typed(
            "A release cannot report no effect.",
            False, error_id='invalid_outcome'),
    },
}

STEMS = {
    "I-TWO-LIFECYCLES": "equal sorted", "I-THREE-INSTANCES": "three same-kind", "I-SHARED-EBUS": "two direct",
    "I-CHANGED-SERIAL": "unbound", "I-ABSENT-TARGET": "same To", "I-TWO-PUBLISHERS": "separate bases",
    "S-THREE-PATHS": "three paths", "S-TIE": "source-key order", "S-WITHIN-STEP": "within the larger step",
    "S-OVER-STEP": "does not change the winner", "S-MISSING-WINNER": "no substitution", "S-STOPPED": "stale",
    "S-WITHDRAWAL": "contention", "S-OWNER": "no broadcast", "S-INCOMPARABLE": "incomparable",
    "S-SLOTS": "two slots",
    "J-ORDER": "opposite", "J-NO-PROOF": "unapplied", "J-MATCH": "certified survivor", "J-AMBIGUOUS": "ambiguous",
    "J-REPLAY": "replay", "J-MFR-SERIAL": "one resource",
    "J-BINDING-LINK": "neither identity membership nor routes",
    "C-NO-TRANSPORT": "no transport", "C-DERIVED": "lineage", "C-CYCLE": "cycle", "C-REMOTE": "BridgeID",
    "C-DONOR": "donor snapshot", "C-COLLIDE": "does not collide", "C-LOOP": "reflected",
    "C-ROUNDTRIP": "round trip", "C-RESUME-ABA": "both transitions", "C-CROSS-ASSET": "exact revision",
    "C-REMOTE-CUT": "one cut", "C-REMOTE-RESYNC": "explicit resync",
    "N-CUT": "redaction", "N-OWNER": "conflicting owner",
    "L-QUERY": "queried limit", "L-SPEC": "specification's limit",
    "G-POS-SUBJ-CLASS-1": "inverter accepted", "G-NEG-SUBJ-CLASS-1": "undeclared class",
    "G-POS-QUAL-1": "declared qualifier", "G-NEG-QUAL-1": "undeclared qualifier",
    "G-POS-PARAM-OMIT-1": "optional omitted", "G-NEG-PARAM-REPEAT-1": "repeated parameter",
    "G-NEG-PARAM-UNDECLARED-1": "undeclared field", "G-NEG-EVENT-PACK-1": "foreign-pack payload",
    "G-NEG-EVENT-RELATION-1": "foreign-pack relation", "G-POS-RELEASE-1": "false alone",
    "G-NEG-RELEASE-MIXED-1": "mixed case",
}
EXTRA_STEMS = {"N-CUT": ["action effects", "outcome"]}


def read_json(path):
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError(f"duplicate member: {key}")
            result[key] = value
        return result
    return json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique)


def compare(name, vectors, expected):
    """Return the differences between one vector file and its expectation."""
    errors = []
    if not isinstance(vectors, list):
        return [f"{name}: not an array"]
    seen = {}
    for vector in vectors:
        if not isinstance(vector, dict) or not isinstance(vector.get("id"), str):
            errors.append(f"{name}: vector without an id")
            continue
        if vector["id"] in seen:
            errors.append(f"{name}: duplicate id {vector['id']}")
        seen[vector["id"]] = vector
        if not isinstance(vector.get("explanation"), str):
            errors.append(f"{name}: {vector['id']}: explanation missing")
    errors += [f"{name}: missing id {i}" for i in sorted(set(expected) - set(seen))]
    errors += [f"{name}: unexpected id {i}" for i in sorted(set(seen) - set(expected))]
    for ident in sorted(set(expected) & set(seen)):
        if seen[ident].get("expected") != expected[ident]:
            errors.append(f"{name}: {ident}: expected outcome differs")
    return errors


def secs(text):
    return float(text[:-1])


def normalize_retry(raw):
    out = copy.deepcopy(raw)
    out["Budget"] = max(raw["Budget"], 0)
    initial = secs(raw["InitialDelay"])
    initial = 1.0 if initial <= 0 else initial
    maximum = max(secs(raw["MaxDelay"]), initial)
    jitter = raw["JitterRatio"]
    jitter = 0.2 if jitter == 0 else 0 if jitter < 0 else min(jitter, 0.5)
    out.update(InitialDelay=f"{initial:g}s", MaxDelay=f"{maximum:g}s", JitterRatio=jitter)
    if raw["Persistent"]["Enabled"]:
        p_initial = secs(raw["Persistent"]["InitialDelay"])
        p_initial = 1.0 if p_initial <= 0 else p_initial
        p_maximum = max(secs(raw["Persistent"]["MaxDelay"]), p_initial)
        out["Persistent"].update(InitialDelay=f"{p_initial:g}s", MaxDelay=f"{p_maximum:g}s")
    return out


def digest_key(identity):
    text = json.dumps(identity, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
    return "sha256:" + hashlib.sha256(text.encode("utf-8")).hexdigest()


def legacy_id(fields):
    digest = hashlib.sha256(LEGACY_DOMAIN.encode("utf-8"))
    for field in fields:
        digest.update(b"\x00" + field.encode("utf-8"))
    return "resource:" + digest.hexdigest()[:32]


def path_id(fields):
    digest = hashlib.sha256(PATH_DOMAIN.encode("utf-8"))
    for field in fields:
        raw = field.encode("utf-8")
        digest.update(struct.pack(">I", len(raw)) + raw)
    return "resource:" + digest.hexdigest()[:32]


def key_fields(key):
    anchor = key["anchor"]
    head = [key["installation"], key["driver_kind"], key["instance_key"], key["node_kind"], anchor["tag"]]
    if anchor["tag"] == "slot":
        return head + [anchor["parent"], anchor["slot"]]
    return head + [digest_key(anchor["identity"])]


def vary(base, field, value):
    key = copy.deepcopy(base)
    anchor = key["anchor"]
    if field in ("installation", "driver_kind", "instance_key", "node_kind"):
        key[field] = value
    elif field == "parent":
        anchor["parent"] = P2
    elif field == "slot":
        anchor["slot"] = "secondary"
    elif field == "anchor_tag":
        key["anchor"] = {"tag": "key", "identity": IDA}
    else:
        key["anchor"] = {"tag": "key", "identity": IDB}
    return key


def allocation_errors(expected):
    """Recompute every allocation literal from the contract's encoding."""
    errors = []
    slot = expected["I-ALLOC-LEGACY-SLOT"]
    if legacy_id(slot["fields"]) != slot["id"]:
        errors.append("legacy slot id differs from the donor encoding")
    key = expected["I-ALLOC-LEGACY-KEY"]
    if legacy_id([key["kind"], "key", digest_key(key["identity"])]) != key["id"]:
        errors.append("legacy native key id differs from the donor encoding")
    for name in ("I-ALLOC-PATH-SLOT", "I-ALLOC-PATH-KEY"):
        if path_id(key_fields(expected[name]["key"])) != expected[name]["id"]:
            errors.append(f"{name} differs from the path-node encoding")
    pair = expected["I-ALLOC-INJECTIVE"]
    ids = [path_id(pair[side]["fields"]) for side in ("first", "second")]
    if ids != [pair["first"]["id"], pair["second"]["id"]] or ids[0] == ids[1]:
        errors.append("injective pair differs")
    vary_vector = expected["I-ALLOC-VARY"]
    base = {k: v for k, v in vary_vector["base"].items() if k != "id"}
    base_id = path_id(key_fields(base))
    changed = [path_id(key_fields(vary(base, v["field"], v["value"]))) for v in vary_vector["variants"]]
    if base_id != vary_vector["base"]["id"] or changed != [v["id"] for v in vary_vector["variants"]]:
        errors.append("variant ids differ from the path-node encoding")
    if len({base_id, *changed}) != 1 + len(changed):
        errors.append("a key field does not change the id")
    domain = expected["I-ALLOC-DOMAIN"]
    if domain["legacy_id"] != legacy_id(domain["fields"]) or domain["path_node_id"] != path_id(domain["fields"]):
        errors.append("domain vector differs")
    if domain["legacy_id"] == domain["path_node_id"]:
        errors.append("domains collide")
    return errors


def composition_errors(expected):
    """Recompute composition acceptance with the Family page's own row rules."""
    errors = []
    for name, vector in expected.items():
        if not name.startswith("K-COMPOSE-"):
            continue
        row = {"state": "candidate", "reason": "no_producer", "evidence": [], "verification": "not_tested_on_hardware",
               "composition": vector["composition"], "composition_verified": vector["composition_verified"],
               "module": vector["module"], "version": vector["version"]}
        if (family.check_row_state(row) == []) != vector["accepted"]:
            errors.append(f"{name}: acceptance differs from the Family row rules")
    hardware = expected["K-VERIFICATION-HARDWARE"]
    row = {"state": "candidate", "reason": "no_producer", "verification": hardware["verification"],
           "composition": "not_composed", "composition_verified": False,
           "evidence": [{"kind": kind} for kind in hardware["evidence_kinds"]]}
    if (family.check_row_state(row) == []) != hardware["accepted"]:
        errors.append("K-VERIFICATION-HARDWARE: acceptance differs from the Family row rules")
    return errors


def release_errors(structure):
    """Check the kernel vectors named by the structure table against its expectations."""
    vectors = {v["id"]: v for v in read_json(kernel.VECTORS)["vectors"]}
    operations = kernel.operation_metadata()
    errors = []
    for entry in structure:
        ident = entry["id"]
        if not ident.startswith(("K-POS-", "K-NEG-")):
            continue
        expected = entry["expected"]
        result = expected.get("error_id", expected.get("execution_outcome", "accept"))
        vector = vectors.get(ident)
        if vector is None:
            errors.append(f"{ident}: missing kernel release vector")
            continue
        expect = vector["expect"]
        if (expect["result"] != ("accept" if expected["accepted"] else "reject")
                or expect.get("error_id") != expected.get("error_id")
                or expect.get("outcome") != expected.get("execution_outcome")
                or kernel.release_vector_result(vector, operations) != result):
            errors.append(f"{ident}: kernel release result differs from {result}")
    return errors


def edit_observation(observation, edits):
    """Change the synthetic byte slices and receipt in place to expose aliasing."""
    for field in ("encoded", "raw"):
        observation[field][:] = edits[field]
    observation["received_at"].update(edits["received_at"])
    observation.update(age_ns=edits["age_ns"], revision=edits["revision"])


def retained_observation_result(scenario):
    """Evaluate one synthetic capture and read of the same native key."""
    held = copy.deepcopy(scenario["at_capture"])
    pinned = copy.deepcopy(held) if held.get("revision") is not None else None
    registration = scenario.get("registration_at_read")
    if registration is not None:
        if registration["generation"] != scenario["generation_at_capture"]:
            return {"status": "unavailable", "instance_state": registration["instance_state"]}
        held = registration["observation"]
    if "driver_update" in scenario:
        edit_observation(held, scenario["driver_update"])

    def read():
        observation = copy.deepcopy(pinned if pinned is not None else held)
        status = "current" if pinned is not None else "live_only"
        if observation.get("absent"):
            status = "absent"
        elif observation.get("freshness") in ("stale", "expired"):
            status = "stale"
            observation.pop("encoded", None)
            observation.pop("raw", None)
        return {"status": status, "observation": observation}

    first = read()
    if "caller_edit" not in scenario:
        return first
    before_edit = copy.deepcopy(first)
    edit_observation(first["observation"], scenario["caller_edit"])
    return dict(before_edit, reread_matches=read() == before_edit)


def executable_errors(files):
    """Recompute outcomes from the synthetic inputs."""
    errors = []
    expected = {k: v for table in EXPECTED.values() for k, v in table.items()}
    errors += allocation_errors(expected) + composition_errors(expected)
    if "structure.json" in files:
        errors += release_errors(files["structure.json"])
    for vector in files.get("composition.json", []):
        if vector.get("id", "").startswith("K-RETRY-"):
            if normalize_retry(vector.get("input", {})) != vector["expected"]["normalized"]:
                errors.append(f"{vector['id']}: normalization differs from the donor rules")
    for vector in files.get("consumers.json", []):
        if vector["id"].startswith("C-NATIVE-OBSERVATION-"):
            result = {key: value for key, value in vector["expected"].items() if key != "outcome"}
            try:
                actual = retained_observation_result(vector["input"])
            except (KeyError, TypeError) as error:
                errors.append(f"{vector['id']}: invalid synthetic observation input: {error}")
                continue
            if actual != result:
                errors.append(f"{vector['id']}: synthetic read differs from the expected outcome")
    return errors


QUALITY_HEADING = "### Type: Quality"
KERNEL_REQUIRED = [
    "none of them is by itself a veto on fact admission or on the promotion of an element",
    "validates as promoted when those value-presence requirements hold",
    "`unknown` may retain an observed opaque native symbol and stays native unknown, distinct from a known capability",
    "retains that actual candidate state rather than being suppressed or shown as good",
    "`unsupported`, `rejected` and `withdrawn` candidates have no value",
]
KERNEL_BANS = {
    "unsupported and rejected forbid promotion": "`unsupported` and `rejected` forbid a value and promotion.",
    "unknown cannot be promoted or satisfy a capability":
        "`unknown` may retain an observed opaque native symbol but cannot be promoted or satisfy a capability.",
    "promotion predicate": "`promotion=promoted` requires `qualification=qualified`, `validity` of `good` or"
                           " `suspect`, and `availability` of `available` or `degraded`.",
}


KERNEL_BAN_PARTS = ("forbid a value and promotion", "cannot be promoted or satisfy a capability",
                    "requires `qualification=qualified`")


def quality_section(text):
    start = text.index(QUALITY_HEADING)
    end = text.index("\n## ", start)
    return text[start:end]


def kernel_errors(text):
    """Check the kernel Quality section for both allowed outcomes and no old ban."""
    flat = " ".join(quality_section(text).split())
    errors = [f"kernel Quality statement missing: {rule}" for rule in KERNEL_REQUIRED if rule not in flat]
    errors += [f"kernel Quality ban restored: {name}" for name, ban in KERNEL_BANS.items() if ban in flat]
    errors += [f"kernel Quality ban restored: {part}" for part in KERNEL_BAN_PARTS if part in flat]
    return errors


NATIVE_ITEM_START = "- `Session.Native() NativeRegistry`"
NATIVE_READER_RULES = (
    "A `NativeReader` returns the driver's retained value of the member and performs no transport input or output",
    "it returns that value with its time and starts, schedules or sends no bus request",
    "The host may call a registered reader at each capture and at each read through a cut",
    "a consumer such as a metrics scrape may call it at its own rate",
    "A driver whose value needs a device exchange obtains it in its own schedule and registers a reader of the value it holds",
)
# A wait on the driver's acquisition reverses C-NATIVE-READER, and so does
# extending the consumer-rate clause with a wait for the next device sample.
# The driver's own exchange schedule is a different sentence and is not one
# of these phrases.
_DEVICE_SAMPLE_WAIT = "but the read blocks until the next device sample arrives"
NATIVE_READER_REVERSALS = (
    "wait for the driver's acquisition",
    "waits for the driver's acquisition",
    "waiting for the driver's acquisition",
    _DEVICE_SAMPLE_WAIT,
)
# Phrases of the native registry item. Each one sits inside a rule above.
# Counted on that bullet after comments are removed and whitespace is collapsed.
NATIVE_READER_ANCHORS = (
    "returns the driver's retained value of the member and performs no transport",
    "input or output",
    "returns that value with its time",
    "sends no bus request",
    "at each capture",
    "at each read through a cut",
    "at its own rate",
    "in its own schedule",
    "registers a reader of the value it holds",
)


_HTML_COMMENT = re.compile(r"<!--.*?-->", re.DOTALL)
_UNCLOSED_HTML_COMMENT = re.compile(r"<!--.*", re.DOTALL)
_ATX_HEADING = re.compile(r"[ ]{0,3}#{1,6}(?:[ \t]|$)")
_SETEXT_UNDERLINE = re.compile(r"[ ]{0,3}(?:=+|-+)[ \t]*$")
_THEMATIC_BREAK = re.compile(
    r"[ ]{0,3}(?:(?:\*[ \t]*){3,}|(?:-[ \t]*){3,}|(?:_[ \t]*){3,})$"
)
_CONSUMER_RATE_CLAUSE = re.compile(r"call\s+it\s+at\s+its\s+own\s+rate")
_READER_OPEN = "A `NativeReader`"
_READER_CLOSE = "registers a reader of the value it holds."


def strip_html_comments(text):
    """Drop HTML comments. An unclosed comment hides the rest of the document."""
    return _UNCLOSED_HTML_COMMENT.sub(" ", _HTML_COMMENT.sub(" ", text))


def strip_fenced_blocks(text):
    """Drop fenced Markdown examples. An unclosed fence hides the rest of the document."""
    lines = text.split("\n")
    kept = []
    index = 0
    while index < len(lines):
        opened = _fence_open(lines[index])
        if opened is None:
            kept.append(lines[index])
            index += 1
            continue
        char, length = opened
        index += 1
        while index < len(lines) and not _fence_close(lines[index], char, length):
            index += 1
        if index < len(lines):
            index += 1
    return "\n".join(kept)


RETAINED_OBSERVATION_HEADING = "### 8.2 Retained native observations"
RETAINED_OBSERVATION_RULES = {
    "measured zero": "A measured zero is an encoded value.",
    "known zero age": "A pointer to zero is a known age of zero.",
    "revision pin": "The tree pins a successful observation with a supplied revision at capture.",
    "receipt metadata": "Optional time of receipt of the held observation, with the original clock and uncertainty",
    "captured age": "Age captured with a pinned observation describes that capture.",
    "capture detachment": "At capture the tree detaches the observation, copying both byte slices and the pointed-to "
                          "receipt time, age and revision.",
    "read detachment": "It also detaches the result it hands to the caller.",
    "stale payload suppression": "A stale or expired observation returns `stale` with its metadata and suppresses "
                                 "both payloads.",
    "absent input": "Return it with a nil error and no payload, receipt time or held age.",
    "absent read": "An absent observation returns `absent`.",
    "replaced registration": "A live reader error or a withdrawn or replaced registration returns `unavailable` "
                             "with instance state.",
    "generation fence": "An older cut cannot read a successor's registration.",
}


def retained_observation_errors(text):
    """Check the rules in the visible retained-observation section."""
    visible = strip_fenced_blocks(strip_html_comments(text))
    _, heading, tail = visible.partition(f"\n{RETAINED_OBSERVATION_HEADING}\n")
    if not heading:
        return ["driver contract retained-observation section missing"]
    rules = " ".join(tail.partition("\n## ")[0].split())
    return [f"driver contract retained-observation rule missing: {name}"
            for name, clause in RETAINED_OBSERVATION_RULES.items() if clause not in rules]


def _fence_open(line):
    """Return the fence character and length when line opens a Markdown fence."""
    match = re.match(r"^[ ]*(`{3,}|~{3,})(.*)$", line)
    if match is None:
        return None
    token = match.group(1)
    info = match.group(2)
    if token[0] == "`" and "`" in info:
        return None
    return token[0], len(token)


def _fence_close(line, char, length):
    """Report whether line closes a fence of this character and minimum length."""
    return re.match(r"^[ ]*" + re.escape(char) + "{" + str(length) + r",}[ ]*$", line) is not None


def _is_atx_heading(line):
    """Report whether line is a Markdown ATX heading."""
    return _ATX_HEADING.match(line) is not None


def _leading_spaces(line):
    """Return the number of leading spaces on line."""
    count = 0
    for char in line:
        if char != " ":
            break
        count += 1
    return count


def _expand_tabs(line):
    """Expand tabs to spaces with column stops of four, as rendered GFM does."""
    expanded = []
    column = 0
    for char in line:
        if char == "\t":
            advance = 4 - (column % 4)
            expanded.append(" " * advance)
            column += advance
        else:
            expanded.append(char)
            column += 1
    return "".join(expanded)


def _list_content_indent(text, marker_index):
    """Return the content column of the bullet that starts at marker_index."""
    line_start = text.rfind("\n", 0, marker_index) + 1
    marker_column = marker_index - line_start
    padding = 0
    cursor = marker_index + 1
    while cursor < len(text) and text[cursor] == " " and padding < 4:
        padding += 1
        cursor += 1
    if padding == 0:
        padding = 1
    return marker_column + 1 + padding


def _contained_setext_underline(line, content_indent):
    """Report whether line is a setext underline inside the list item.

    GFM strips the item's content indent before it recognizes the underline, so
    an underline at that column stays in the item. One past three further spaces
    is an indented code line, not an underline.
    """
    spaces = _leading_spaces(line)
    if spaces < content_indent or spaces > content_indent + 3:
        return False
    return re.match(r"(?:=+|-+)[ \t]*$", line[spaces:]) is not None


def _is_thematic_break(line):
    """Report whether line is a GFM thematic break."""
    return _THEMATIC_BREAK.match(line) is not None


def _line_ends_list_item(line, next_line, content_indent, paragraph_open=False):
    """Report whether line closes the list item in rendered GFM.

    A heading indented to the item's content column is inside the item. An ATX
    heading indented less than that column is outside it. A setext underline
    indented less than that column can close the item. An underline at the
    content column is a heading inside the item, so the line before it does not
    end the item. A hyphen line that is a thematic break is not that underline:
    the break closes the item on its own line, and the line above it stays.
    An unindented equals line, or a hyphen line that is not a thematic break,
    is outside the item only when the paragraph is already closed. While the
    paragraph is open, that line and the lazy continuation above it stay
    inside the item. A standalone `--` is such a hyphen line.
    """
    if _leading_spaces(line) >= content_indent:
        return False
    if _is_atx_heading(line) or _is_thematic_break(line):
        return True
    if not line.strip() or not next_line or _SETEXT_UNDERLINE.match(next_line) is None:
        return False
    if _is_thematic_break(next_line):
        return False
    if _leading_spaces(next_line) >= content_indent:
        return False
    # A thematic break already returned. What remains is a setext underline
    # that does not interrupt an open paragraph, so the lazy line stays.
    if paragraph_open:
        return False
    return True


def _html_comment_spans(text):
    """Return spans of HTML comments, including one unclosed comment to the end."""
    spans = [match.span() for match in _HTML_COMMENT.finditer(text)]
    search_from = 0
    while True:
        opened = text.find("<!--", search_from)
        if opened < 0:
            break
        if any(start <= opened < end for start, end in spans):
            search_from = opened + 4
            continue
        spans.append((opened, len(text)))
        break
    return spans


def _mask_spans(text, spans):
    """Blank spans without moving any other character or any newline."""
    chars = list(text)
    for start, end in spans:
        for index in range(max(0, start), min(end, len(chars))):
            if chars[index] != "\n":
                chars[index] = " "
    return "".join(chars)


def _comment_masked(text):
    """Blank HTML comments, newlines included, without moving any offset.

    Rendered prose drops the comment, so a marker or a heading inside it is
    not a list boundary, and the comment's own line breaks are not a blank
    line. Later characters keep their indexes.
    """
    chars = list(text)
    for start, end in _html_comment_spans(text):
        for index in range(max(0, start), min(end, len(chars))):
            chars[index] = " "
    return "".join(chars)


def _next_column_zero_bullet(text, start):
    """Return the newline before the next column-zero bullet, or -1.

    A sibling item may use `-`, `+`, or `*`. A space or a tab after the marker
    starts the item; rendered GFM treats that tab as the required whitespace.
    A marker indented into the item is nested content, not the next item.
    """
    earliest = -1
    for marker in "-+*":
        for gap in (" ", "\t"):
            needle = "\n" + marker + gap
            found = text.find(needle, start + 1)
            if found >= 0 and (earliest < 0 or found < earliest):
                earliest = found
    return earliest


def _html_block_comment_closes_item(text, comment_at, content_indent):
    """Report whether an HTML comment at comment_at closes the list item.

    Rendered GFM starts an HTML block when `<!--` begins a line indented less
    than the item's content column, and that block ends the list. A comment
    indented into the item, or one that starts mid-line, stays inside.
    """
    if comment_at < 0 or comment_at >= len(text) or not text.startswith("<!--", comment_at):
        return False
    line_start = text.rfind("\n", 0, comment_at) + 1
    prefix = text[line_start:comment_at]
    if prefix.strip():
        return False
    indent = _leading_spaces(_expand_tabs(prefix))
    return indent < content_indent and indent <= 3


def _next_list_closing_html_comment(text, start, content_indent):
    """Return the newline before the next HTML comment that closes the item, or -1."""
    for match in _HTML_COMMENT.finditer(text, start):
        begin = match.start()
        if not _html_block_comment_closes_item(text, begin, content_indent):
            continue
        line_start = text.rfind("\n", 0, begin) + 1
        if line_start <= start:
            continue
        return line_start - 1
    return -1


def _list_closing_comments_as_breaks(text):
    """Turn an HTML comment that closes the registry list into a thematic break.

    Comment stripping deletes the block. A later line indented with the item
    would then look like a continuation. The break is not a comment, so it
    remains, and the list still ends there.
    """
    masked = _comment_masked(text)
    start = masked.find(NATIVE_ITEM_START)
    if start < 0:
        return text
    content_indent = _list_content_indent(masked, start)
    end = len(text)
    list_end = _next_column_zero_bullet(masked, start)
    if list_end >= 0:
        end = list_end
    spans = []
    for match in _HTML_COMMENT.finditer(text, start):
        begin, finish = match.span()
        if begin >= end:
            break
        if _html_block_comment_closes_item(text, begin, content_indent):
            spans.append((begin, finish))
    if not spans:
        return text
    parts = []
    cursor = 0
    for begin, finish in spans:
        parts.append(text[cursor:begin])
        parts.append("---")
        cursor = finish
    parts.append(text[cursor:])
    return "".join(parts)


def _fenced_spans(text):
    """Return spans of fenced blocks, including one unclosed fence to the end."""
    lines = text.split("\n")
    starts = []
    offset = 0
    for index, line in enumerate(lines):
        starts.append(offset)
        offset += len(line)
        if index != len(lines) - 1:
            offset += 1
    spans = []
    index = 0
    while index < len(lines):
        opened = _fence_open(lines[index])
        if opened is None:
            index += 1
            continue
        char, length = opened
        open_at = starts[index]
        index += 1
        while index < len(lines) and not _fence_close(lines[index], char, length):
            index += 1
        if index < len(lines):
            end = starts[index] + len(lines[index])
            index += 1
        else:
            end = len(text)
        spans.append((open_at, end))
    return spans


def native_registry_item(text):
    """Return the Session.Native registry bullet, or empty when it is absent.

    The bullet ends at the next column-zero `-`, `+`, or `*` item. An HTML
    comment is not one of those items and does not break the paragraph. A
    heading ends the bullet earlier when rendered GFM closes the list item
    there, so later reader rules are not part of the bullet. A heading
    indented with the bullet stays inside it.
    An indented ATX heading ends the open paragraph, including one whose four
    spaces remain a heading after a two-space content indent is removed, so a
    later line that is not indented back into the bullet is outside it. One tab
    is column four, so a rule indented that way stays inside a two-space bullet.
    A setext underline at the content column is a heading inside the bullet: the
    unindented line before it stays in the bullet. An unindented thematic break
    ends the bullet, and a lazy continuation above that break stays inside it.
    An indented code block after a heading stays in the bullet and does not
    reopen the paragraph, so a later column-zero line is outside the bullet.
    An indented thematic break after a heading stays in the bullet and does not
    reopen the paragraph, so a later column-zero line is outside the bullet.
    An unindented equals line, or a standalone `--`, after a lazy continuation
    stays in the bullet.
    A column-zero `-`, `+`, or `*` followed by a tab ends the bullet the same
    way a space does. An HTML comment that begins a line below the content
    column ends the bullet; one indented into the bullet, or starting mid-line,
    does not.
    """
    masked = _comment_masked(text)
    start = masked.find(NATIVE_ITEM_START)
    if start < 0:
        return ""
    content_indent = _list_content_indent(masked, start)
    end = len(masked)
    list_end = _next_column_zero_bullet(masked, start)
    if list_end >= 0:
        end = list_end
    comment_end = _next_list_closing_html_comment(text, start, content_indent)
    if 0 <= comment_end < end:
        end = comment_end
    paragraph_open = True
    line = masked.find("\n", start)
    while 0 <= line < end:
        next_break = masked.find("\n", line + 1)
        if next_break < 0 or next_break > end:
            heading_line = masked[line + 1:end]
            next_line = ""
            next_break = -1
        else:
            heading_line = masked[line + 1:next_break]
            further = masked.find("\n", next_break + 1)
            next_line_end = end if further < 0 or further > end else further
            next_line = masked[next_break + 1:next_line_end]
        expanded = _expand_tabs(heading_line)
        indent = _leading_spaces(expanded)
        if indent >= content_indent:
            content = expanded[content_indent:]
            if not heading_line.strip():
                paragraph_open = False
            elif (
                _contained_setext_underline(expanded, content_indent)
                or _is_atx_heading(content)
                or _is_thematic_break(content)
            ):
                paragraph_open = False
            elif not paragraph_open and _leading_spaces(content) >= 4:
                pass
            else:
                paragraph_open = True
        elif not heading_line.strip():
            paragraph_open = False
        elif _line_ends_list_item(heading_line, next_line, content_indent, paragraph_open):
            end = line
            break
        elif heading_line.strip() and not paragraph_open:
            end = line
            break
        line = next_break
    return text[start:end]


def published_contract(text):
    """Contract prose with comments and fenced examples removed."""
    return strip_fenced_blocks(strip_html_comments(text))


def _prose_without_indented_code(item, content_indent):
    """Drop indented code lines from a registry item.

    Four spaces past the bullet's content column, while no paragraph is open,
    is a code sample. The same indent inside an open paragraph stays prose.
    """
    lines = item.split("\n")
    kept = []
    paragraph_open = False
    for index, line in enumerate(lines):
        expanded = _expand_tabs(line)
        if not expanded.strip():
            kept.append(line)
            paragraph_open = False
            continue
        if index == 0:
            kept.append(line)
            paragraph_open = True
            continue
        indent = _leading_spaces(expanded)
        if indent >= content_indent:
            content = expanded[content_indent:]
            if (
                _contained_setext_underline(expanded, content_indent)
                or _is_atx_heading(content)
                or _is_thematic_break(content)
            ):
                kept.append(line)
                paragraph_open = False
                continue
            if not paragraph_open and _leading_spaces(content) >= 4:
                continue
            kept.append(line)
            paragraph_open = True
            continue
        kept.append(line)
        paragraph_open = True
    return "\n".join(kept)


def published_native_item(text):
    """Native registry bullet as published: comments, fences, and indented code removed.

    A column-zero HTML comment becomes a break before comments are stripped, so
    the following indented lines do not rejoin the bullet.
    """
    published = published_contract(_list_closing_comments_as_breaks(text))
    item = native_registry_item(published)
    if not item:
        return ""
    masked = _comment_masked(published)
    start = masked.find(NATIVE_ITEM_START)
    content_indent = _list_content_indent(masked, start) if start >= 0 else 2
    return " ".join(_prose_without_indented_code(item, content_indent).split())


def native_reader_span(text):
    """Return the source span of the NativeReader sentences in the registry item.

    An earlier sentence that begins with the same words is not this span.
    A sentence inside an HTML comment is not this span. The comment is masked
    and the indexes still refer to the original text.
    """
    masked = _comment_masked(text)
    item_at = masked.find(NATIVE_ITEM_START)
    if item_at < 0:
        return None
    item = native_registry_item(text)
    if not item:
        return None
    region = masked[item_at:item_at + len(item)]
    start_in = region.find(_READER_OPEN)
    if start_in < 0:
        return None
    end_in = region.find(_READER_CLOSE, start_in)
    if end_in < 0:
        return None
    return item_at + start_in, item_at + end_in + len(_READER_CLOSE)


def native_reader_errors(text):
    """Require the NativeReader rules in the published native registry item."""
    item = published_native_item(text)
    if "`ReadMember(NodeRef, MemberSpec, NativeReader) error`" not in item:
        return ["driver contract: NativeRegistry ReadMember item missing"]
    errors = [f"driver contract NativeReader rule missing: {rule}"
              for rule in NATIVE_READER_RULES if rule not in item]
    folded = item.lower()
    errors += [f"driver contract NativeReader rule reversed: {phrase}"
               for phrase in NATIVE_READER_REVERSALS if phrase in folded]
    return errors


def replace_consumer_rate(text, replacement):
    """Replace the published consumer-rate clause, or return text when absent.

    A copy inside an HTML comment or a fenced example is not the published
    clause, and neither is a copy earlier in the page, outside this bullet.
    A fence marker inside a comment does not open a fence. Whitespace
    inside the clause, including a line break before rate, is the same clause.
    """
    comment_free = _comment_masked(text)
    masked = _mask_spans(comment_free, _fenced_spans(comment_free))
    start = masked.find(NATIVE_ITEM_START)
    if start < 0:
        return text
    item = native_registry_item(masked)
    if not item:
        return text
    match = _CONSUMER_RATE_CLAUSE.search(masked, start, start + len(item))
    if match is None:
        return text
    return text[:match.start()] + replacement + text[match.end():]


def move_reader_rules_under_heading(text):
    """Move the registry item's NativeReader sentences under a heading that ends it."""
    span = native_reader_span(text)
    if span is None:
        return text
    start, _end = span
    return text[:start] + "\n\n## Native reader\n\n" + text[start:]


def move_reader_rules_under_indented_heading(text):
    """Move the NativeReader sentences under a heading indented into the item."""
    span = native_reader_span(text)
    if span is None:
        return text
    start, end = span
    item_at = text.rfind(NATIVE_ITEM_START, 0, start)
    content_indent = _list_content_indent(text, item_at) if item_at >= 0 else 2
    lines = text[start:end].split("\n")
    indented = []
    for line in lines:
        if line.strip() and _leading_spaces(line) < content_indent:
            indented.append(" " * content_indent + line)
        else:
            indented.append(line)
    heading = " " * content_indent + "## Native reader"
    return text[:start] + "\n\n" + heading + "\n\n" + "\n".join(indented) + text[end:]


def move_reader_rules_under_setext_heading(text):
    """Move the registry item's NativeReader sentences under a setext heading."""
    span = native_reader_span(text)
    if span is None:
        return text
    start, _end = span
    return text[:start] + "\n\nNative reader\n-------------\n\n" + text[start:]


def move_reader_rules_below_indented_heading(text):
    """Place an indented heading in the bullet and the reader rules at column zero.

    Rendered GFM keeps the heading in the item and leaves the column-zero rules
    outside it, because the heading has closed the item's paragraph.
    """
    span = native_reader_span(text)
    if span is None:
        return text
    start, end = span
    item_at = text.rfind(NATIVE_ITEM_START, 0, start)
    content_indent = _list_content_indent(text, item_at) if item_at >= 0 else 2
    lines = []
    for line in text[start:end].split("\n"):
        if line.startswith(" " * content_indent):
            lines.append(line[content_indent:])
        else:
            lines.append(line)
    heading = " " * content_indent + "## Native reader"
    return text[:start] + "\n\n" + heading + "\n\n" + "\n".join(lines) + text[end:]


def move_reader_rules_below_indented_code_sample(text):
    """Place a heading and an indented code sample in the bullet, rules at column zero.

    Rendered GFM keeps the heading and the code sample in the item. The code
    sample does not open a paragraph, so the column-zero rules stay outside.
    """
    moved = move_reader_rules_below_indented_heading(text)
    span = native_reader_span(text)
    if span is None:
        return text
    start, _end = span
    item_at = text.rfind(NATIVE_ITEM_START, 0, start)
    content_indent = _list_content_indent(text, item_at) if item_at >= 0 else 2
    heading = " " * content_indent + "## Native reader"
    code = " " * (content_indent + 4) + "sample()"
    needle = "\n" + heading + "\n\n"
    if needle not in moved:
        return text
    return moved.replace(needle, needle + code + "\n\n", 1)


def move_reader_rules_into_indented_code_block(text):
    """Move the reader sentences into an indented code block inside the item.

    Four spaces past the bullet content column is a code sample in rendered
    GFM once a blank line has closed the paragraph. For this two-space bullet
    that column is six spaces. The sample is not the registry paragraph.
    """
    span = native_reader_span(text)
    if span is None:
        return text
    start, end = span
    item_at = text.rfind(NATIVE_ITEM_START, 0, start + 1)
    content_indent = _list_content_indent(text, item_at) if item_at >= 0 else 2
    code_indent = " " * (content_indent + 4)
    lines = []
    for line in text[start:end].split("\n"):
        stripped = line.lstrip(" ")
        lines.append(code_indent + stripped if stripped else "")
    return text[:start] + "\n\n" + "\n".join(lines) + text[end:]


def move_reader_rules_under_other_bullet(text, marker):
    """Move the reader sentences into a sibling bullet that uses `marker`."""
    span = native_reader_span(text)
    if span is None:
        return text
    start, _end = span
    return text[:start] + "\n" + marker + " Native reader\n  " + text[start:]


def move_reader_rules_under_tabbed_bullet(text, marker):
    """Move the reader sentences under a column-zero bullet followed by a tab.

    Rendered GFM starts a new list item at that marker. A tab is the
    whitespace after the marker, the same as a space.
    """
    span = native_reader_span(text)
    if span is None:
        return text
    start, _end = span
    return text[:start] + "\n" + marker + "\tNative reader\n\t" + text[start:]


def move_reader_rules_below_column_zero_comment(text):
    """Place a column-zero HTML comment before the two-space reader rules.

    Rendered GFM closes the list at that comment. The indented rules that
    follow are outside the registry item. Stripping the comment first would
    make those rules look like a continuation.
    """
    span = native_reader_span(text)
    if span is None:
        return text
    start, end = span
    lines = []
    for line in text[start:end].split("\n"):
        if line.startswith("  ") or not line.strip():
            lines.append(line)
        else:
            lines.append("  " + line)
    return text[:start] + "\n<!-- editorial note -->\n" + "\n".join(lines) + text[end:]


def move_reader_rules_below_indented_thematic_break(text):
    """Place a heading and a two-space `* * *` in the bullet, rules on the next line.

    Rendered GFM keeps the heading and the break in the item. The break does
    not open a paragraph, so the column-zero rules stay outside. The rules
    follow the break on the next line; a blank line would close the paragraph
    for a different reason.
    """
    moved = move_reader_rules_below_indented_heading(text)
    span = native_reader_span(text)
    if span is None:
        return text
    start, _end = span
    item_at = text.rfind(NATIVE_ITEM_START, 0, start)
    content_indent = _list_content_indent(text, item_at) if item_at >= 0 else 2
    heading = " " * content_indent + "## Native reader"
    break_line = " " * content_indent + "* * *"
    needle = "\n" + heading + "\n\n"
    if needle not in moved:
        return text
    return moved.replace(needle, needle + break_line + "\n", 1)


def move_reader_rules_below_four_space_heading(text):
    """Place a four-space heading in a two-space bullet and the rules at column zero.

    Rendered GFM keeps that heading in the item, because four spaces is only two
    past the content column, and leaves the column-zero rules outside it.
    """
    span = native_reader_span(text)
    if span is None:
        return text
    start, end = span
    lines = [line.lstrip(" ") for line in text[start:end].split("\n")]
    return text[:start] + "\n\n    ## Native reader\n\n" + "\n".join(lines) + text[end:]


def indent_reader_rules_with_one_tab(text):
    """Place a two-space heading in the bullet and indent each rule line with one tab.

    Rendered GFM keeps those rules in the item: a tab advances to column four,
    which is past a two-space content column.
    """
    span = native_reader_span(text)
    if span is None:
        return text
    start, end = span
    lines = []
    for line in text[start:end].split("\n"):
        content = line[2:] if line.startswith("  ") else line.lstrip(" ")
        lines.append("\t" + content if content.strip() else content)
    return text[:start] + "\n\n  ## Native reader\n\n" + "\n".join(lines) + text[end:]


def append_equals_after_lazy_reader_line(text):
    """Unindent the final reader line and follow it with an unindented equals line.

    Rendered GFM keeps that lazy continuation inside the item. The equals line
    is not a heading that starts before it.
    """
    span = native_reader_span(text)
    if span is None:
        return text
    _start, end = span
    line_start = text.rfind("\n", 0, end) + 1
    line_end = text.find("\n", end)
    if line_end < 0:
        return text
    line = text[line_start:line_end]
    indent = _leading_spaces(line)
    if indent == 0:
        return text
    return text[:line_start] + line[indent:] + "\n===" + text[line_end:]


def append_two_hyphens_after_lazy_reader_line(text):
    """Unindent the final reader line and follow it with a standalone `--`.

    Rendered GFM keeps that lazy continuation inside the item. Two hyphens
    are not a thematic break and do not make the line a heading before it.
    """
    span = native_reader_span(text)
    if span is None:
        return text
    _start, end = span
    line_start = text.rfind("\n", 0, end) + 1
    line_end = text.find("\n", end)
    if line_end < 0:
        return text
    line = text[line_start:line_end]
    indent = _leading_spaces(line)
    if indent == 0:
        return text
    return text[:line_start] + line[indent:] + "\n--" + text[line_end:]


def unindent_final_reader_line_before_break(text):
    """Remove the final reader line's indent and put a thematic break under it."""
    span = native_reader_span(text)
    if span is None:
        return text
    _start, end = span
    line_start = text.rfind("\n", 0, end) + 1
    line_end = text.find("\n", end)
    if line_end < 0:
        return text
    line = text[line_start:line_end]
    indent = _leading_spaces(line)
    if indent == 0:
        return text
    return text[:line_start] + line[indent:] + "\n---" + text[line_end:]


def fence_native_registry_item(text):
    """Move the native registry bullet into a fenced Markdown example."""
    item = native_registry_item(text)
    if not item:
        return text
    return text.replace(item, "```markdown\n" + item + "\n```", 1)


def drop_native_reader_paragraph(text):
    """Remove the NativeReader sentences from the native registry item."""
    span = native_reader_span(text)
    if span is None:
        return text
    start, end = span
    return text[:start] + text[end:]


def hide_native_reader_paragraph(text):
    """Wrap the NativeReader sentences so a publisher drops them."""
    span = native_reader_span(text)
    if span is None:
        return text
    start, end = span
    return text[:start] + "<!-- " + text[start:end] + " -->" + text[end:]


def native_reader_mutation_escapes(text):
    """Return contract mutations that leave the native-reader check green."""
    escaped = []
    reverted = drop_native_reader_paragraph(text)
    if reverted == text or not native_reader_errors(reverted):
        escaped.append("NativeReader paragraph reverted")
    hidden = hide_native_reader_paragraph(text)
    if hidden == text or not native_reader_errors(hidden):
        escaped.append("NativeReader paragraph wrapped in an HTML comment")
    headed = move_reader_rules_under_heading(text)
    if headed == text or not native_reader_errors(headed):
        escaped.append("reader rules moved under a separate heading")
    setext = move_reader_rules_under_setext_heading(text)
    if setext == text or not native_reader_errors(setext):
        escaped.append("reader rules moved under a setext heading")
    column_zero = move_reader_rules_below_indented_heading(text)
    if column_zero == text or not native_reader_errors(column_zero):
        escaped.append("reader rules resumed at column zero under an indented heading")
    four_space = move_reader_rules_below_four_space_heading(text)
    if four_space == text or not native_reader_errors(four_space):
        escaped.append("reader rules resumed at column zero under a four-space heading")
    coded = move_reader_rules_below_indented_code_sample(text)
    if coded == text or not native_reader_errors(coded):
        escaped.append("reader rules resumed at column zero under an indented code sample")
    inside_code = move_reader_rules_into_indented_code_block(text)
    if inside_code == text or not native_reader_errors(inside_code):
        escaped.append("reader rules moved into an indented code block")
    for marker, label in (("+", "plus"), ("*", "star")):
        sibling = move_reader_rules_under_other_bullet(text, marker)
        if sibling == text or not native_reader_errors(sibling):
            escaped.append(f"reader rules moved under a {label} bullet")
        tabbed = move_reader_rules_under_tabbed_bullet(text, marker)
        if tabbed == text or not native_reader_errors(tabbed):
            escaped.append(f"reader rules moved under a {label} bullet followed by a tab")
    commented_rules = move_reader_rules_below_column_zero_comment(text)
    if commented_rules == text or not native_reader_errors(commented_rules):
        escaped.append("reader rules placed after a column-zero HTML comment")
    broken = move_reader_rules_below_indented_thematic_break(text)
    if broken == text or not native_reader_errors(broken):
        escaped.append("reader rules resumed at column zero under an indented thematic break")
    waited = replace_consumer_rate(text, "wait for the driver's acquisition schedule")
    if waited == text or not native_reader_errors(waited):
        escaped.append("consumer rate replaced by an acquisition wait")
    qualified = replace_consumer_rate(
        text, "call it at its own rate only after waiting for the driver's acquisition schedule")
    if qualified == text or not native_reader_errors(qualified):
        escaped.append("consumer rate kept but tied to an acquisition wait")
    blocked = replace_consumer_rate(
        text, "call it at its own rate " + _DEVICE_SAMPLE_WAIT)
    if blocked == text or not native_reader_errors(blocked):
        escaped.append("consumer rate extended with a wait for the next device sample")
    fenced = fence_native_registry_item(text)
    if fenced == text or not native_reader_errors(fenced):
        escaped.append("native registry item moved into a fenced example")
    visible = strip_html_comments(text)
    item = native_registry_item(visible)
    published = " ".join(item.split())
    for anchor in NATIVE_READER_ANCHORS:
        if published.count(anchor) != 1:
            escaped.append(f"NativeReader anchor not unique: {anchor}")
            continue
        if not item:
            escaped.append(f"NativeReader anchor removed: {anchor}")
            continue
        mutated = visible.replace(item, published.replace(anchor, "", 1), 1)
        if not native_reader_errors(mutated):
            escaped.append(f"NativeReader anchor removed: {anchor}")
    return escaped


def stem_errors():
    errors = []
    outcomes = {k: v["outcome"] for table in EXPECTED.values() for k, v in table.items()}
    for ident, stem in STEMS.items():
        if stem not in outcomes.get(ident, ""):
            errors.append(f"{ident}: stem missing from the expected outcome: {stem}")
    for ident, stems in EXTRA_STEMS.items():
        errors += [f"{ident}: stem missing: {s}" for s in stems if s not in outcomes[ident]]
    return errors


def run(directory, kernel_text, page_text, contract_text):
    errors = stem_errors()
    files = {}
    for name, expected in EXPECTED.items():
        try:
            files[name] = read_json(directory / name)
        except (OSError, ValueError) as error:
            errors.append(f"{name}: {error}")
            continue
        errors += compare(name, files[name], expected)
    if not errors:
        errors += executable_errors(files)
    errors += kernel_errors(kernel_text)
    errors += native_reader_errors(contract_text)
    errors += retained_observation_errors(contract_text)
    errors += [f"Family page: {e}" for e in family.check(page_text)]
    return errors


def load(directory):
    return {name: read_json(directory / name) for name in EXPECTED}


def release_mutation_failures():
    vectors = {v["id"]: v for v in read_json(kernel.VECTORS)["vectors"]}
    operations = kernel.operation_metadata()
    escaped = []

    def check_result(vector, expected, label):
        if kernel.release_vector_result(vector, operations) != expected:
            escaped.append(label)

    # Each component of both DefinitionRefs must participate in exact matching.
    for ident in ("K-POS-026", "K-POS-027"):
        for ref_name in ("kind", "rule"):
            for path, replacement in (
                (("pack", "id"), "helianthus.pack.other"),
                (("pack", "version"), "0.0.0"),
                (("id",), "other.definition"),
                (("version",), "0.0.0"),
            ):
                probe = copy.deepcopy(vectors[ident])
                intent = probe["input"] if ident == "K-POS-026" else probe["input"]["intent"]
                ref = intent["kind"] if ref_name == "kind" else intent["expected_effect"]["rule"]
                for segment in path[:-1]:
                    ref = ref[segment]
                ref[path[-1]] = replacement
                check_result(probe, "invalid_value", f"{ident}: {ref_name}.{'.'.join(path)}")

    for label, change in (
        ("wrong field ID", lambda i: i["arguments"][0].update(id="pv.limit.other")),
        ("no argument", lambda i: i["arguments"].clear()),
        ("extra parameter", lambda i: i["arguments"].append(
            {"id": "pv.parameter.other", "value": {"kind": "boolean", "boolean": False}})),
        ("missing rule", lambda i: i["expected_effect"].pop("rule")),
        ("null rule", lambda i: i["expected_effect"].update(rule=None)),
    ):
        probe = copy.deepcopy(vectors["K-POS-026"])
        change(probe["input"])
        check_result(probe, "invalid_value", label)

    set_probe = copy.deepcopy(vectors["K-NEG-070"])
    set_probe["input"]["expected_effect"] = vectors["K-NEG-069"]["input"]["expected_effect"]
    check_result(set_probe, "accept", "numeric set with complete predicate")
    for member in ("fact", "operator", "expected"):
        partial = copy.deepcopy(set_probe)
        partial["input"]["expected_effect"].pop(member)
        check_result(partial, "invalid_value", f"set without {member}")
        probe = copy.deepcopy(vectors["K-POS-026"])
        probe["input"]["expected_effect"][member] = None
        check_result(probe, "invalid_value", f"release with explicit null {member}")
    probe = copy.deepcopy(vectors["K-POS-026"])
    undeclared = next(item for item in operations if "release" not in item)
    probe["input"].update(kind=undeclared["ref"], expected_effect={"rule": undeclared["effect"]})
    probe["input"]["arguments"][0]["id"] = undeclared["argument"]["id"]
    check_result(probe, "invalid_value", "rule-only intent without a release declaration")
    probe = copy.deepcopy(vectors["K-POS-027"])
    probe["input"]["acknowledgement"] = "provisional"
    check_result(probe, "acknowledged_unverified", "provisional acknowledgement")
    probe["input"]["readback"] = None
    check_result(probe, "invalid_outcome", "explicit null readback")
    return escaped


def mutation_failures(files, kernel_text, page_text, contract_text):
    """Return the mutations that did not make the check fail."""
    escaped = []

    def vectors_with(name, ident, change):
        mutated = copy.deepcopy(files)
        for vector in mutated[name]:
            if vector["id"] == ident:
                change(vector)
        return mutated

    def fails(mutated):
        errors = []
        for name, expected in EXPECTED.items():
            errors += compare(name, mutated[name], expected)
        return bool(errors)

    cases = {
        "S-THREE-PATHS not three paths": vectors_with(
            "sources.json", "S-THREE-PATHS", lambda v: v["expected"].update(outcome="not three paths")),
        "S-OWNER no-broadcast stem in a broadcast sentence": vectors_with(
            "sources.json", "S-OWNER", lambda v: v["expected"].update(
                outcome="the command is routed with no broadcast stem, then broadcast to every reader")),
        "altered value": vectors_with("joins.json", "J-MATCH", lambda v: v["expected"].update(joined=False)),
        "missing member": vectors_with("limits.json", "L-QUERY", lambda v: v["expected"].pop("origin")),
        "altered status": vectors_with("structure.json", "G-POS-QUAL-1", lambda v: v["expected"].update(accepted=False)),
        "altered identity": vectors_with(
            "identity.json", "I-ALLOC-PATH-SLOT", lambda v: v["expected"].update(id="resource:" + "0" * 32)),
        "C-NATIVE-READER retained value": vectors_with(
            "consumers.json", "C-NATIVE-READER",
            lambda v: v["expected"].update(retained="a fresh device read")),
        "C-NATIVE-READER bus request": vectors_with(
            "consumers.json", "C-NATIVE-READER",
            lambda v: v["expected"].update(bus_request="sent")),
        "C-NATIVE-READER reader calls": vectors_with(
            "consumers.json", "C-NATIVE-READER",
            lambda v: v["expected"].update(reader_calls="only when the driver acquires")),
    }
    cases["missing id"] = {**files, "limits.json": files["limits.json"][:1]}
    cases["duplicate id"] = {**files, "limits.json": files["limits.json"] + files["limits.json"][:1]}
    escaped += [name for name, mutated in cases.items() if not fails(mutated)]
    if not executable_errors({"composition.json": [dict(v, expected=dict(v["expected"], normalized=policy(9)))
                                                   if v["id"] == "K-RETRY-ZERO" else v
                                                   for v in files["composition.json"]]}):
        escaped.append("retry normalization mutation")
    for name, ban in KERNEL_BANS.items():
        mutated = kernel_text.replace(QUALITY_HEADING, QUALITY_HEADING + "\n\n" + ban + "\n", 1)
        if not kernel_errors(mutated) or family.check(page_text):
            escaped.append(f"kernel ban restored on the kernel alone: {name}")
    return escaped + native_reader_mutation_escapes(contract_text) + release_mutation_failures()


def test_reverted_native_reader_paragraph_fails_checker():
    """The checker reads the contract; reverting the NativeReader sentences fails."""
    contract = (ROOT / "api/v1/driver-contract.md").read_text(encoding="utf-8")
    kernel_text = (ROOT / "api/v1/kernel.md").read_text(encoding="utf-8")
    page_text = (ROOT / "api/v1/family-catalog-v1.md").read_text(encoding="utf-8")
    assert native_reader_errors(contract) == []
    assert run(HERE, kernel_text, page_text, contract) == []
    reverted = drop_native_reader_paragraph(contract)
    assert reverted != contract
    errors = run(HERE, kernel_text, page_text, reverted)
    assert any(error.startswith("driver contract NativeReader rule missing:") for error in errors)
    hidden = hide_native_reader_paragraph(contract)
    assert hidden != contract
    assert "<!--" in hidden and _READER_OPEN in hidden
    assert native_reader_errors(hidden)
    assert any(error.startswith("driver contract NativeReader rule missing:")
               for error in native_reader_errors(hidden))
    assert native_reader_mutation_escapes(contract) == []


def test_consumer_rate_cannot_wait_for_acquisition():
    """Replacing or qualifying the consumer rate with an acquisition wait fails."""
    contract = (ROOT / "api/v1/driver-contract.md").read_text(encoding="utf-8")
    waited = replace_consumer_rate(contract, "wait for the driver's acquisition schedule")
    assert waited != contract
    errors = native_reader_errors(waited)
    assert any(error.startswith("driver contract NativeReader rule missing:") for error in errors)
    assert any(error.startswith("driver contract NativeReader rule reversed:") for error in errors)
    qualified = replace_consumer_rate(
        contract, "call it at its own rate only after waiting for the driver's acquisition schedule")
    assert qualified != contract
    qualified_errors = native_reader_errors(qualified)
    assert any(error.startswith("driver contract NativeReader rule reversed:") for error in qualified_errors)
    assert native_reader_mutation_escapes(contract) == []


def test_fenced_native_registry_item_is_unpublished():
    """Moving the registry bullet into a fenced example removes it from the published list."""
    contract = (ROOT / "api/v1/driver-contract.md").read_text(encoding="utf-8")
    item = native_registry_item(contract)
    assert item.startswith(NATIVE_ITEM_START)
    fenced = fence_native_registry_item(contract)
    assert fenced != contract
    assert "```markdown" in fenced
    assert published_native_item(fenced) == ""
    errors = native_reader_errors(fenced)
    assert "driver contract: NativeRegistry ReadMember item missing" in errors
    indented = contract.replace(item, "    ```markdown\n" + item + "\n    ```", 1)
    assert indented != contract
    assert published_native_item(indented) == ""
    assert "driver contract: NativeRegistry ReadMember item missing" in native_reader_errors(indented)
    assert native_reader_errors(contract) == []


def test_native_reader_line_break_keeps_published_anchor():
    """A line break that preserves the published sentence is not a missing anchor."""
    contract = (ROOT / "api/v1/driver-contract.md").read_text(encoding="utf-8")
    old = "performs no transport\n  input or output"
    new = "performs no transport input\n  or output"
    assert old in contract
    reflowed = contract.replace(old, new, 1)
    assert reflowed != contract
    assert published_native_item(reflowed) == published_native_item(contract)
    assert native_reader_errors(reflowed) == []
    assert native_reader_mutation_escapes(reflowed) == []


def test_reader_rules_under_separate_heading_fail_checker():
    """A heading ends the registry bullet, so reader rules under it are unpublished."""
    contract = (ROOT / "api/v1/driver-contract.md").read_text(encoding="utf-8")
    assert native_reader_errors(contract) == []
    moved = move_reader_rules_under_heading(contract)
    assert moved != contract
    assert "\n## Native reader\n" in moved
    assert _READER_OPEN in moved
    item = published_native_item(moved)
    assert "`ReadMember(NodeRef, MemberSpec, NativeReader) error`" in item
    assert _READER_OPEN not in item
    assert "## Native reader" not in item
    errors = native_reader_errors(moved)
    for rule in NATIVE_READER_RULES:
        assert f"driver contract NativeReader rule missing: {rule}" in errors
    assert native_reader_mutation_escapes(contract) == []


def test_consumer_rate_device_sample_wait_is_a_detected_mutation():
    """Extending the consumer-rate clause with a device-sample wait fails the check."""
    contract = (ROOT / "api/v1/driver-contract.md").read_text(encoding="utf-8")
    extended = replace_consumer_rate(contract, "call it at its own rate " + _DEVICE_SAMPLE_WAIT)
    assert extended != contract
    assert _DEVICE_SAMPLE_WAIT in extended
    item = published_native_item(extended)
    assert "a consumer such as a metrics scrape may call it at its own rate" in item
    errors = native_reader_errors(extended)
    assert f"driver contract NativeReader rule reversed: {_DEVICE_SAMPLE_WAIT}" in errors
    assert native_reader_mutation_escapes(contract) == []


def test_column_zero_rules_after_indented_heading_fail_checker():
    """An indented heading stays in the bullet; column-zero rules after it do not."""
    contract = (ROOT / "api/v1/driver-contract.md").read_text(encoding="utf-8")
    assert native_reader_errors(contract) == []
    moved = move_reader_rules_below_indented_heading(contract)
    assert moved != contract
    assert "\n  ## Native reader\n\nA `NativeReader`\n" in moved
    item = published_native_item(moved)
    assert "`ReadMember(NodeRef, MemberSpec, NativeReader) error`" in item
    assert _READER_OPEN not in item
    assert "Native reader" in item
    errors = native_reader_errors(moved)
    for rule in NATIVE_READER_RULES:
        assert f"driver contract NativeReader rule missing: {rule}" in errors
    assert native_reader_mutation_escapes(contract) == []


def test_thematic_break_keeps_lazy_reader_continuation():
    """A lazy continuation stays published when an unindented thematic break follows."""
    contract = (ROOT / "api/v1/driver-contract.md").read_text(encoding="utf-8")
    changed = unindent_final_reader_line_before_break(contract)
    assert changed != contract
    assert "\nit in its own schedule and registers a reader of the value it holds.\n---\n" in changed
    item = published_native_item(changed)
    for rule in NATIVE_READER_RULES:
        assert rule in item
    assert native_reader_errors(changed) == []
    assert native_reader_mutation_escapes(changed) == []


def test_html_comment_fence_does_not_mask_consumer_rate():
    """A fence marker inside an HTML comment does not mask the published rate clause."""
    contract = (ROOT / "api/v1/driver-contract.md").read_text(encoding="utf-8")
    comment = "<!--\n~~~\n-->\n"
    at = contract.find(NATIVE_ITEM_START)
    commented = contract[:at] + comment + contract[at:]
    assert "<!--\n~~~\n-->" in commented
    assert published_native_item(commented) == published_native_item(contract)
    assert native_reader_errors(commented) == []
    assert native_reader_mutation_escapes(commented) == []
    waited = replace_consumer_rate(commented, "wait for the driver's acquisition schedule")
    assert waited != commented
    assert comment in waited
    assert "wait for the driver's acquisition schedule" in published_native_item(waited)
    qualified = replace_consumer_rate(
        commented, "call it at its own rate only after waiting for the driver's acquisition schedule")
    assert "waiting for the driver's acquisition" in published_native_item(qualified)
    blocked = replace_consumer_rate(commented, "call it at its own rate " + _DEVICE_SAMPLE_WAIT)
    assert _DEVICE_SAMPLE_WAIT in published_native_item(blocked)


def test_indented_heading_keeps_native_reader_rules():
    """An ATX heading indented into the registry item does not end the item."""
    contract = (ROOT / "api/v1/driver-contract.md").read_text(encoding="utf-8")
    moved = move_reader_rules_under_indented_heading(contract)
    assert moved != contract
    assert "\n  ## Native reader\n" in moved
    item = published_native_item(moved)
    for rule in NATIVE_READER_RULES:
        assert rule in item
    assert native_reader_errors(moved) == []
    assert native_reader_mutation_escapes(moved) == []


def test_setext_heading_hides_native_reader_rules():
    """A setext heading outside the registry item unpublishes the reader rules."""
    contract = (ROOT / "api/v1/driver-contract.md").read_text(encoding="utf-8")
    assert native_reader_errors(contract) == []
    moved = move_reader_rules_under_setext_heading(contract)
    assert moved != contract
    assert "\nNative reader\n-------------\n" in moved
    item = published_native_item(moved)
    assert "`ReadMember(NodeRef, MemberSpec, NativeReader) error`" in item
    assert _READER_OPEN not in item
    errors = native_reader_errors(moved)
    for rule in NATIVE_READER_RULES:
        assert f"driver contract NativeReader rule missing: {rule}" in errors
    assert native_reader_mutation_escapes(contract) == []


def test_html_comment_does_not_hide_consumer_rate_clause():
    """A commented copy of the rate clause is not the published clause."""
    contract = (ROOT / "api/v1/driver-contract.md").read_text(encoding="utf-8")
    clause = "call it at its own rate"
    hidden = contract.replace(clause, "<!-- call it at its own\nrate -->\n  " + clause, 1)
    assert hidden != contract
    assert "<!-- call it at its own\nrate -->" in hidden
    assert published_native_item(hidden) == published_native_item(contract)
    assert native_reader_errors(hidden) == []
    assert native_reader_mutation_escapes(hidden) == []
    waited = replace_consumer_rate(hidden, "wait for the driver's acquisition schedule")
    assert "<!-- call it at its own\nrate -->" in waited
    assert clause not in waited
    waited_errors = native_reader_errors(waited)
    assert any(error.startswith("driver contract NativeReader rule missing:") for error in waited_errors)
    assert any(error.startswith("driver contract NativeReader rule reversed:") for error in waited_errors)


def test_indented_setext_underline_keeps_reader_rules():
    """An underline at the content column does not end the registry bullet.

    An unindented `Native reader` line and a two-space `===` leave the indented
    reader rules in the bullet. The same underline does not publish rules that
    continue outside the item.
    """
    contract = (ROOT / "api/v1/driver-contract.md").read_text(encoding="utf-8")
    assert native_reader_errors(contract) == []
    start = contract.find(_READER_OPEN)
    line_start = contract.rfind("\n", 0, start) + 1
    kept = contract[:line_start] + "Native reader\n  ===\n" + contract[line_start:]
    assert kept != contract
    assert "\nNative reader\n  ===\n" in kept
    item = published_native_item(kept)
    for rule in NATIVE_READER_RULES:
        assert rule in item
    assert native_reader_errors(kept) == []
    assert native_reader_mutation_escapes(kept) == []
    outside = contract[:start] + "\nNative reader\n  ===\n" + contract[start:]
    assert outside != kept
    errors = native_reader_errors(outside)
    for rule in NATIVE_READER_RULES:
        assert f"driver contract NativeReader rule missing: {rule}" in errors


def test_fenced_rate_example_is_not_the_published_clause():
    """An earlier fenced rate example does not take the consumer-rate edits."""
    contract = (ROOT / "api/v1/driver-contract.md").read_text(encoding="utf-8")
    example = "```\ncall it at its own\nrate\n```\n"
    at = contract.find(NATIVE_ITEM_START)
    disguised = contract[:at] + example + contract[at:]
    assert "```\ncall it at its own\nrate\n```" in disguised
    assert native_reader_errors(disguised) == []
    assert native_reader_mutation_escapes(disguised) == []
    replacements = (
        "wait for the driver's acquisition schedule",
        "call it at its own rate only after waiting for the driver's acquisition schedule",
        "call it at its own rate " + _DEVICE_SAMPLE_WAIT,
    )
    for replacement in replacements:
        edited = replace_consumer_rate(disguised, replacement)
        assert example in edited
        assert replacement in published_native_item(edited)
        assert native_reader_errors(edited)


def test_four_space_heading_leaves_column_zero_rules_outside():
    """A four-space ATX heading stays in a two-space bullet; column-zero rules do not."""
    contract = (ROOT / "api/v1/driver-contract.md").read_text(encoding="utf-8")
    assert native_reader_errors(contract) == []
    moved = move_reader_rules_below_four_space_heading(contract)
    assert moved != contract
    assert "\n    ## Native reader\n\nA `NativeReader`\n" in moved
    item = published_native_item(moved)
    assert "`ReadMember(NodeRef, MemberSpec, NativeReader) error`" in item
    assert "Native reader" in item
    assert _READER_OPEN not in item
    errors = native_reader_errors(moved)
    for rule in NATIVE_READER_RULES:
        assert f"driver contract NativeReader rule missing: {rule}" in errors
    assert native_reader_mutation_escapes(contract) == []


def test_tab_indented_rules_stay_under_two_space_heading():
    """One tab of indent keeps the reader rules inside a two-space heading."""
    contract = (ROOT / "api/v1/driver-contract.md").read_text(encoding="utf-8")
    moved = indent_reader_rules_with_one_tab(contract)
    assert moved != contract
    assert "\n  ## Native reader\n\n\tA `NativeReader`\n" in moved
    item = published_native_item(moved)
    for rule in NATIVE_READER_RULES:
        assert rule in item
    assert native_reader_errors(moved) == []


def test_earlier_rate_prose_is_not_the_registry_clause():
    """An earlier rate sentence is not the clause the consumer-rate mutations edit."""
    contract = (ROOT / "api/v1/driver-contract.md").read_text(encoding="utf-8")
    earlier = "call it at its own\nrate"
    at = contract.find(NATIVE_ITEM_START)
    prefixed = contract[:at] + earlier + "\n" + contract[at:]
    assert earlier in prefixed
    assert native_reader_errors(prefixed) == []
    assert native_reader_mutation_escapes(prefixed) == []
    replacements = (
        "wait for the driver's acquisition schedule",
        "call it at its own rate only after waiting for the driver's acquisition schedule",
        "call it at its own rate " + _DEVICE_SAMPLE_WAIT,
    )
    for replacement in replacements:
        edited = replace_consumer_rate(prefixed, replacement)
        assert earlier in edited
        assert replacement in published_native_item(edited)
        assert native_reader_errors(edited)


def test_column_zero_rules_after_indented_code_sample_fail_checker():
    """A six-space code sample does not publish column-zero rules after a heading."""
    contract = (ROOT / "api/v1/driver-contract.md").read_text(encoding="utf-8")
    assert native_reader_errors(contract) == []
    moved = move_reader_rules_below_indented_code_sample(contract)
    assert moved != contract
    assert "\n  ## Native reader\n\n      sample()\n\nA `NativeReader`\n" in moved
    assert "sample()" in native_registry_item(moved)
    item = published_native_item(moved)
    assert "`ReadMember(NodeRef, MemberSpec, NativeReader) error`" in item
    assert "sample()" not in item
    assert _READER_OPEN not in item
    errors = native_reader_errors(moved)
    for rule in NATIVE_READER_RULES:
        assert f"driver contract NativeReader rule missing: {rule}" in errors
    assert native_reader_mutation_escapes(contract) == []


def test_equals_line_keeps_lazy_reader_continuation():
    """An unindented equals line keeps the lazy continuation in the registry item."""
    contract = (ROOT / "api/v1/driver-contract.md").read_text(encoding="utf-8")
    changed = append_equals_after_lazy_reader_line(contract)
    assert changed != contract
    assert "\nit in its own schedule and registers a reader of the value it holds.\n===\n" in changed
    item = published_native_item(changed)
    for rule in NATIVE_READER_RULES:
        assert rule in item
    assert native_reader_errors(changed) == []
    assert native_reader_mutation_escapes(changed) == []


def test_two_hyphen_line_keeps_lazy_reader_continuation():
    """A standalone `--` keeps the lazy continuation in the registry item."""
    contract = (ROOT / "api/v1/driver-contract.md").read_text(encoding="utf-8")
    changed = append_two_hyphens_after_lazy_reader_line(contract)
    assert changed != contract
    assert "\nit in its own schedule and registers a reader of the value it holds.\n--\n" in changed
    item = published_native_item(changed)
    for rule in NATIVE_READER_RULES:
        assert rule in item
    assert native_reader_errors(changed) == []
    assert native_reader_mutation_escapes(changed) == []


def test_column_zero_rules_after_indented_thematic_break_fail_checker():
    """A two-space thematic break does not publish column-zero rules after a heading."""
    contract = (ROOT / "api/v1/driver-contract.md").read_text(encoding="utf-8")
    assert native_reader_errors(contract) == []
    moved = move_reader_rules_below_indented_thematic_break(contract)
    assert moved != contract
    assert "\n  ## Native reader\n\n  * * *\nA `NativeReader`\n" in moved
    item = published_native_item(moved)
    assert "`ReadMember(NodeRef, MemberSpec, NativeReader) error`" in item
    assert "* * *" in item
    assert _READER_OPEN not in item
    errors = native_reader_errors(moved)
    for rule in NATIVE_READER_RULES:
        assert f"driver contract NativeReader rule missing: {rule}" in errors
    assert native_reader_mutation_escapes(contract) == []


def test_earlier_native_reader_sentence_is_not_the_registry_span():
    """An earlier NativeReader sentence is not the registry item the heading checks move."""
    contract = (ROOT / "api/v1/driver-contract.md").read_text(encoding="utf-8")
    earlier = "A `NativeReader` is the function a driver registers.\n"
    at = contract.find(NATIVE_ITEM_START)
    prefixed = contract[:at] + earlier + contract[at:]
    assert earlier in prefixed
    assert published_native_item(prefixed) == published_native_item(contract)
    assert native_reader_errors(prefixed) == []
    assert native_reader_span(prefixed)[0] > at
    assert native_reader_mutation_escapes(prefixed) == []


def test_line_break_before_rate_reports_no_undetected_mutation():
    """A line break before rate leaves the published clause, and real edits still fail."""
    contract = (ROOT / "api/v1/driver-contract.md").read_text(encoding="utf-8")
    old = "call it at its own rate"
    wrapped = contract.replace(old, "call it at its own\n  rate", 1)
    assert wrapped != contract
    assert old not in wrapped
    assert published_native_item(wrapped) == published_native_item(contract)
    assert native_reader_errors(wrapped) == []
    assert native_reader_mutation_escapes(wrapped) == []
    waited = replace_consumer_rate(wrapped, "wait for the driver's acquisition schedule")
    assert waited != wrapped
    waited_errors = native_reader_errors(waited)
    assert any(error.startswith("driver contract NativeReader rule missing:") for error in waited_errors)
    assert any(error.startswith("driver contract NativeReader rule reversed:") for error in waited_errors)
    qualified = replace_consumer_rate(
        wrapped, "call it at its own rate only after waiting for the driver's acquisition schedule")
    assert qualified != wrapped
    qualified_errors = native_reader_errors(qualified)
    assert any(error.startswith("driver contract NativeReader rule reversed:") for error in qualified_errors)


def test_html_comment_registry_marker_does_not_spuriously_fail():
    """A commented copy of the registry marker above the bullet is not the item."""
    contract = (ROOT / "api/v1/driver-contract.md").read_text(encoding="utf-8")
    at = contract.find(NATIVE_ITEM_START)
    comment = "<!--\n" + NATIVE_ITEM_START + "\n-->\n"
    commented = contract[:at] + comment + contract[at:]
    assert commented != contract
    assert comment in commented
    assert published_native_item(commented) == published_native_item(contract)
    assert native_reader_errors(commented) == []
    assert native_reader_mutation_escapes(commented) == []


def test_html_comment_heading_does_not_truncate_reader_span():
    """A commented heading before the reader sentences does not hide their span."""
    contract = (ROOT / "api/v1/driver-contract.md").read_text(encoding="utf-8")
    start, _end = native_reader_span(contract)
    comment = "<!--\n## Internal note\n-->\n"
    commented = contract[:start] + comment + contract[start:]
    assert "## Internal note" in commented
    assert published_native_item(commented) == published_native_item(contract)
    assert native_reader_errors(commented) == []
    span = native_reader_span(commented)
    assert span is not None
    assert commented[span[0]:span[0] + len(_READER_OPEN)] == _READER_OPEN
    assert native_reader_mutation_escapes(commented) == []


def test_tabbed_plus_bullet_moves_reader_rules_out_of_the_item():
    """A column-zero plus bullet followed by a tab is the next item."""
    contract = (ROOT / "api/v1/driver-contract.md").read_text(encoding="utf-8")
    assert native_reader_errors(contract) == []
    moved = move_reader_rules_under_tabbed_bullet(contract, "+")
    assert moved != contract
    assert "\n+\tNative reader\n\tA `NativeReader`" in moved
    item = published_native_item(moved)
    assert "`ReadMember(NodeRef, MemberSpec, NativeReader) error`" in item
    assert _READER_OPEN not in item
    errors = native_reader_errors(moved)
    for rule in NATIVE_READER_RULES:
        assert f"driver contract NativeReader rule missing: {rule}" in errors
    assert native_reader_mutation_escapes(contract) == []


def test_column_zero_comment_before_indented_reader_rules_fails():
    """A column-zero HTML comment closes the list before indented reader rules."""
    contract = (ROOT / "api/v1/driver-contract.md").read_text(encoding="utf-8")
    assert native_reader_errors(contract) == []
    moved = move_reader_rules_below_column_zero_comment(contract)
    assert moved != contract
    assert "\n<!-- editorial note -->\n  A `NativeReader`\n" in moved
    item = published_native_item(moved)
    assert "`ReadMember(NodeRef, MemberSpec, NativeReader) error`" in item
    assert _READER_OPEN not in item
    assert "editorial note" not in item
    errors = native_reader_errors(moved)
    for rule in NATIVE_READER_RULES:
        assert f"driver contract NativeReader rule missing: {rule}" in errors
    assert native_reader_mutation_escapes(contract) == []


def test_other_bullet_moves_reader_rules_out_of_the_item():
    """A column-zero `+` or `*` bullet is the next item, so the reader rules leave."""
    contract = (ROOT / "api/v1/driver-contract.md").read_text(encoding="utf-8")
    assert native_reader_errors(contract) == []
    for marker in ("+", "*"):
        moved = move_reader_rules_under_other_bullet(contract, marker)
        assert moved != contract
        assert "\n" + marker + " Native reader\n  A `NativeReader`" in moved
        item = published_native_item(moved)
        assert "`ReadMember(NodeRef, MemberSpec, NativeReader) error`" in item
        assert _READER_OPEN not in item
        errors = native_reader_errors(moved)
        for rule in NATIVE_READER_RULES:
            assert f"driver contract NativeReader rule missing: {rule}" in errors
    assert native_reader_mutation_escapes(contract) == []


def test_reader_rules_inside_indented_code_block_fail_checker():
    """Reader rules in a six-space code block are not the registry paragraph."""
    contract = (ROOT / "api/v1/driver-contract.md").read_text(encoding="utf-8")
    assert native_reader_errors(contract) == []
    moved = move_reader_rules_into_indented_code_block(contract)
    assert moved != contract
    assert "\n\n      A `NativeReader`\n" in moved
    source_item = native_registry_item(moved)
    assert "      A `NativeReader`" in source_item
    item = published_native_item(moved)
    assert "`ReadMember(NodeRef, MemberSpec, NativeReader) error`" in item
    assert _READER_OPEN not in item
    errors = native_reader_errors(moved)
    for rule in NATIVE_READER_RULES:
        assert f"driver contract NativeReader rule missing: {rule}" in errors
    start = contract.find(_READER_OPEN)
    continued = contract[:start] + "\n      " + contract[start:]
    assert native_reader_errors(continued) == []
    assert native_reader_mutation_escapes(contract) == []


def test_retained_observation_contract_rejects_missing_or_reversed_rules():
    contract = (ROOT / "api/v1/driver-contract.md").read_text(encoding="utf-8")
    kernel_text = (ROOT / "api/v1/kernel.md").read_text(encoding="utf-8")
    page_text = (ROOT / "api/v1/family-catalog-v1.md").read_text(encoding="utf-8")
    assert run(HERE, kernel_text, page_text, contract) == []

    start = contract.index(RETAINED_OBSERVATION_HEADING)
    end = contract.index("\n## ", start)
    removed = contract[:start] + contract[end:]
    assert run(HERE, kernel_text, page_text, removed) == ["driver contract retained-observation section missing"]

    for rule, replacement in (
        ("measured zero", "A measured zero is absent."),
        ("known zero age", "A pointer to zero indicates unknown age."),
        ("revision pin", "The tree always rereads a supplied revision live."),
        ("receipt metadata", "Use the time of the read and its clock."),
        ("captured age", "Recalculate the age on every read of a pinned observation."),
        ("capture detachment", "The tree shares the callback's payloads and metadata at capture."),
        ("read detachment", "It hands the same snapshot to each caller."),
        ("stale payload suppression", "A stale or expired observation returns both retained payloads."),
        ("absent input", "Return an age of zero for an absent observation."),
        ("absent read", "An absent observation returns `unavailable`."),
        ("replaced registration", "Return the observation from a replacement registration."),
        ("generation fence", "An older cut can read a successor's registration."),
    ):
        pattern = r"\s+".join(re.escape(word) for word in RETAINED_OBSERVATION_RULES[rule].split())
        changed, count = re.subn(pattern, replacement, contract)
        assert count == 1, rule
        assert run(HERE, kernel_text, page_text, changed) == [f"driver contract retained-observation rule missing: {rule}"]


def test_retained_observation_vectors_reject_changed_inputs_or_outcomes():
    vectors = read_json(HERE / "consumers.json")
    expected = EXPECTED["consumers.json"]
    assert compare("consumers.json", vectors, expected) == []
    assert executable_errors({"consumers.json": vectors}) == []

    for suffix, change in (
        ("PINNED", lambda scenario: scenario["at_capture"].pop("revision")),
        ("STALE", lambda scenario: scenario["at_capture"].update(freshness="fresh")),
        ("EXPIRED", lambda scenario: scenario["at_capture"].update(freshness="fresh")),
        ("ABSENT", lambda scenario: scenario["at_capture"].update(absent=False)),
        ("REPLACED", lambda scenario: scenario["registration_at_read"].update(generation=4)),
    ):
        ident = f"C-NATIVE-OBSERVATION-{suffix}"
        changed = copy.deepcopy(vectors)
        vector = next(vector for vector in changed if vector["id"] == ident)
        change(vector["input"])
        assert executable_errors({"consumers.json": changed}) == [
            f"{ident}: synthetic read differs from the expected outcome"
        ]
        vector["expected"]["status"] = "dangling_reference"
        assert compare("consumers.json", changed, expected) == [f"consumers.json: {ident}: expected outcome differs"]
        assert compare("consumers.json", [row for row in vectors if row["id"] != ident], expected) == [
            f"consumers.json: missing id {ident}"
        ]


def main():
    kernel_text = (ROOT / "api/v1/kernel.md").read_text(encoding="utf-8")
    page_text = (ROOT / "api/v1/family-catalog-v1.md").read_text(encoding="utf-8")
    contract_text = (ROOT / "api/v1/driver-contract.md").read_text(encoding="utf-8")
    errors = run(HERE, kernel_text, page_text, contract_text)
    if not errors:
        errors += [f"mutation not detected: {m}"
                   for m in mutation_failures(load(HERE), kernel_text, page_text, contract_text)]
    for error in errors:
        print(error, file=sys.stderr)
    if errors:
        return 1
    print("contract vectors ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
