#!/usr/bin/env python3
import re
import unittest
from pathlib import Path

import validate_family_catalog_v1 as v

TEXT = v.PAGE.read_text(encoding="utf-8")


def mutate(old, new):
    assert old in TEXT, old
    return TEXT.replace(old, new, 1)


class FamilyCatalogPageTest(unittest.TestCase):
    def rejected(self, text):
        self.assertTrue(v.check(text))

    def test_page_passes(self):
        self.assertEqual(v.check(TEXT), [])

    def test_reason_removed_or_added(self):
        self.rejected(mutate("| `no_producer` |", "| `other_reason` |"))
        self.rejected(mutate("| `no_producer` |", "| `extra_reason` | x |\n| `no_producer` |"))

    def test_invented_composition_rejected(self):
        self.rejected(mutate("| `not_composed` | No", "| `invented` | x |\n| `not_composed` | No"))

    def test_composition_removed(self):
        self.rejected(mutate("| `provider_local` |", "| `x` |"))

    def test_document_member_added_or_removed(self):
        self.rejected(mutate("| `families` |", "| `extra_member` | string | x |\n| `families` |"))
        self.rejected(mutate("| `contract` |", "| `contract_x` |"))

    def test_family_id_row_deleted(self):
        lines = [l for l in TEXT.splitlines(keepends=True) if not l.startswith("| `family_id` |")]
        self.assertNotEqual("".join(lines), TEXT)
        self.rejected("".join(lines))

    def test_evidence_member_deleted(self):
        lines = [l for l in TEXT.splitlines(keepends=True) if not l.startswith("| `locator` |")]
        self.rejected("".join(lines))

    def test_not_composed_rule_reversed(self):
        self.rejected(mutate("MUST have `composition_verified=false`", "MAY have `composition_verified=true`"))

    def test_not_composed_evidence_prohibition_deleted(self):
        self.rejected(mutate("MUST NOT carry\n  `module` or `version`", "MAY carry\n  `module` or `version`"))

    def test_module_and_version_rule_deleted(self):
        self.rejected(mutate("`composition_verified=true` and both `module` and `version`", "`composition_verified=true`"))
        self.rejected(mutate("`composition_verified=true` requires both `module` and `version`", "`composition_verified=true` requires a module"))

    def test_owner_forms_deleted(self):
        self.rejected(mutate("names an issue or pull request thread", "names a thread"))

    def test_trailing_data_rule_deleted(self):
        self.rejected(mutate("Trailing data after the document is rejected", "Trailing data is fine"))

    def test_unknown_member_rule_deleted(self):
        self.rejected(mutate("no other member is allowed at any object level", "other members are fine"))

    def test_sections_required(self):
        self.rejected(mutate("## Falsifiers", "## Other"))
        self.rejected(mutate("## Unresolved questions", "## Other"))

    def test_state_and_intake_rules(self):
        self.rejected(mutate("`unknown`, `rejected`, with", "`unknown`, with"))
        self.rejected(mutate("is not fabricated", "is fine"))


def mutate_once(old, new):
    assert TEXT.count(old) == 1, old
    return TEXT.replace(old, new, 1)


class FurtherSemanticPacksTest(unittest.TestCase):
    def rejected(self, text):
        self.assertTrue(v.check(text))

    def test_member_list_names_further_packs_after_semantic_pack(self):
        self.assertEqual(v.FAMILY_MEMBERS, [
            "family_id", "name", "native_owner", "semantic_pack",
            "further_semantic_packs", "state", "composition",
            "composition_verified", "verification", "module", "version",
            "reason", "evidence",
        ])

    def test_further_packs_row_deleted_renamed_or_moved(self):
        row = next(line for line in TEXT.splitlines(keepends=True) if line.startswith("| `further_semantic_packs` |"))
        self.rejected(mutate_once(row, ""))
        self.rejected(mutate_once("| `further_semantic_packs` |", "| `further_semantic_pack` |"))
        self.rejected(mutate_once(row, "").replace("| `semantic_pack` |", row + "| `semantic_pack` |", 1))

    def test_semantic_pack_row_kept(self):
        self.rejected(mutate_once(
            "Exact `PackRef` of the accepted capability pack the family maps to, or empty.",
            "The primary pack of the family.",
        ))

    def test_optional_member_rule(self):
        self.rejected(mutate_once("Every member except `further_semantic_packs`, `module` and `version` is\nrequired", "All members are\nrequired"))

    def test_no_list_bound(self):
        self.assertNotIn("1 through 4", TEXT)
        self.rejected(mutate_once("with no fixed count: a row names", "1 through 4 exact packs: a row names"))
        self.rejected(mutate_once("with no fixed count: a row names", "with no fixed count: a row names"
                                  " (The bound follows from the five accepted capability packs.) a row names"))

    def test_uniqueness_and_semantic_pack_exclusion(self):
        self.rejected(mutate_once("Its entries are unique", "Its entries may repeat"))
        self.rejected(mutate_once("no entry equals `semantic_pack`", "an entry may equal `semantic_pack`"))

    def test_requires_non_empty_semantic_pack(self):
        self.rejected(mutate_once("allowed only when `semantic_pack` is non-empty", "allowed with an empty `semantic_pack`"))

    def test_omitted_when_empty(self):
        self.rejected(mutate_once("It is omitted when the family has no further pack", "It may be empty"))
        self.rejected(mutate_once("A present empty array is rejected", "A present empty array is accepted"))

    def test_canonical_order(self):
        self.rejected(mutate_once("ascending byte order", "any order"))
        self.rejected(mutate_once("`semantic_pack` sorts before every entry", "`semantic_pack` may sort anywhere"))

    def test_no_primary_pack(self):
        self.rejected(mutate_once("No pack is primary", "`semantic_pack` is primary"))

    def test_mapping_gate_cross_check(self):
        self.rejected(mutate_once("include the gate's pack", "may omit the gate's pack"))
        self.rejected(mutate_once("for every accepted mapping gate", "for some accepted mapping gate"))

    def test_rules_bound_to_their_section(self):
        self.rejected(mutate_once("## Packs of a row", "## Other"))


def mutate_flat(old, new):
    """Replace one wording that may wrap across lines; it must occur exactly once."""
    pattern = re.compile(r"\s+".join(re.escape(word) for word in old.split()))
    assert len(pattern.findall(TEXT)) == 1, old
    return pattern.sub(lambda _: new, TEXT, count=1)


class MappingGateAssociationTest(unittest.TestCase):
    """Each case removes or reverses one input or outcome of the association rule.

    Association inputs and the wording mutation each one catches:
      native owner              -> dropped from the three inputs, or a lone input suffices
      registered family_id      -> dropped from the three inputs, or a lone input suffices
      profile/selector/binding  -> dropped from the three inputs
    Inclusion outcomes and the wording mutation each one catches:
      declaration count         -> "exactly one" relaxed, missing or repeated declaration accepted
      other owner, same id      -> that failure removed or turned into a pass
      same owner, other family  -> that failure removed or turned into a pass
      pack identifier           -> missing pack accepted, or a common pack alone suffices
      pack version              -> another version accepted, or a version-free reference
    """

    def rejected(self, text):
        self.assertTrue(v.check(text))

    def test_page_states_every_rule(self):
        self.assertEqual(v.check_packs(TEXT), [])
        self.assertEqual(v.check_adoption(TEXT), [])

    def test_gate_has_no_family_id(self):
        self.rejected(mutate_flat("an accepted mapping gate names its pack but no `family_id`", "an accepted mapping gate names its family"))

    def test_each_association_input_is_required(self):
        self.rejected(mutate_flat("by three inputs together: the native owner,", "by two inputs together: the native owner,"))
        self.rejected(mutate_flat("the native owner, the registered `family_id`,", "the registered `family_id`,"))
        self.rejected(mutate_flat("the registered `family_id`, and the profile", "and the profile"))
        self.rejected(mutate_flat(
            "and the profile, selector or source binding that the gate documents for that family",
            "and nothing else about that family"))

    def test_one_input_alone_is_not_an_association(self):
        self.rejected(mutate_flat("by three inputs together", "by any one of three inputs"))
        self.rejected(mutate_flat("by three inputs together", "by the native owner alone"))
        self.rejected(mutate_flat("by three inputs together", "by the `family_id` alone"))

    def test_shared_pack_is_no_association(self):
        self.rejected(mutate_flat("supplies no evidence of an association", "supplies evidence of an association"))
        self.rejected(mutate_flat("A pack that two families both declare supplies no evidence of an association.", ""))

    def test_many_to_many_association_kept(self):
        self.rejected(mutate_flat("A gate may associate with several families, and a family with several gates", "A gate associates with one family"))

    def test_exactly_one_declaration_by_owner_and_family(self):
        self.rejected(mutate_flat("exactly one declaration matches the native owner and the `family_id`", "at least one declaration matches the `family_id`"))
        self.rejected(mutate_flat("matches the native owner and the `family_id`", "matches the native owner"))
        self.rejected(mutate_flat("matches the native owner and the `family_id`", "matches the `family_id`"))

    def test_pack_inclusion_is_exact_and_versioned(self):
        self.rejected(mutate_flat("include the gate's exact versioned `PackRef`", "include a pack of the gate's identifier"))
        self.rejected(mutate_flat("include the gate's exact versioned `PackRef`", "include the gate's pack at any version"))
        self.rejected(mutate_flat("A common pack alone is insufficient", "A common pack is sufficient"))

    def test_each_failure_case_kept(self):
        for case in (
            "A missing declaration,",
            "a repeated declaration,",
            "a declaration of the same `family_id` under another native owner,",
            "a declaration of another family of the same native owner,",
            "a missing pack,",
        ):
            with self.subTest(case=case):
                self.rejected(mutate_flat(case, ""))
        self.rejected(mutate_flat("and the same pack at another version each fail the check", "and the same pack at another version is accepted"))
        self.rejected(mutate_flat("each fail the check", "each pass the check"))

    def test_derived_requirement_kept(self):
        self.rejected(mutate_flat("the packs that own the gate's accepted facts are each required", "one of the packs that own the gate's accepted facts is required"))
        self.rejected(mutate_flat("adds the pack that binding names", "adds no pack"))

    def test_additional_families_and_packs_allowed(self):
        self.rejected(mutate_flat("Additional valid families, and additional valid packs on a family, are allowed", "An additional family or pack is rejected"))

    def test_page_check_does_not_reorder_or_qualify(self):
        self.rejected(mutate_flat("it does not reorder packs and it states no qualification, composition or verification", "it reorders packs and states a qualification"))
        self.rejected(mutate_flat("so canonical order, `state` and `composition` stay as this page defines them", "so the check defines order and `state`"))

    def test_partial_and_candidate_mappings_add_no_pack(self):
        self.rejected(mutate_flat("supplies no required pack association", "supplies a required pack association"))
        self.rejected(mutate_flat("such as the partial Gree VRF read-only correspondence or the candidate eBUS companion mapping,", ""))

    def test_local_row_has_no_native_association(self):
        self.rejected(mutate_flat("carries no native gate association and no gate pack is required of it", "carries every native gate association"))
        self.rejected(mutate_flat("such as the local infrastructure row,", ""))

    def test_association_wording_bound_to_its_section(self):
        self.rejected(mutate_once("## Packs of a row", "## Other"))

    def test_falsifiers_kept(self):
        self.rejected(mutate_flat("a gate is associated with a family by a shared pack alone", "a gate is associated by its pack"))
        self.rejected(mutate_flat("or a declaration that holds the gate's pack only at another version", ""))


class ValidationAndAdoptionWordingTest(unittest.TestCase):
    """Cases for the validation wording, the three inputs and the adoption statements."""

    def rejected(self, text):
        self.assertTrue(v.check(text))

    def test_page_check_is_distinct_from_the_conformance_test(self):
        self.rejected(mutate_flat("The page check confirms that the wording of the rule is present and has not been reversed", "The page check runs the cross-check"))
        self.rejected(mutate_flat("It does not run the cross-check against any declaration; that is the SemReg conformance test below", "It runs the cross-check against every declaration"))
        self.rejected(mutate_flat("they do not read the SemReg fixture, the exported declarations or the mapping inventory", "they read the SemReg fixture"))

    def test_no_copy_and_no_runtime_dependency(self):
        self.rejected(mutate_flat("this repository holds no copy of its inventory and imports nothing from SemReg at run time", "this repository holds a copy of its inventory"))

    def test_validator_holds_no_owner_inventory(self):
        source = Path(v.__file__).read_text(encoding="utf-8")
        for name in ("growatt", "huawei", "tesla", "smartlogger", "sdongle", "eebus-inbound", "wc3_24_44_3"):
            self.assertNotIn(name, source.replace("eBUS", ""))
        for statement in ("import semreg", "from semreg", "subprocess", "urllib", "socket"):
            self.assertNotIn(statement, source)

    def test_three_inputs_kept_distinct(self):
        self.rejected(mutate_flat("It reads three separate inputs, and none of them stands in for another", "It reads one input"))
        for label in (
            "The local infrastructure fixture:",
            "The exported registered driver declarations:",
            "The independent accepted mapping inventory:",
        ):
            with self.subTest(label=label):
                self.rejected(mutate_flat(label, "The input:"))

    def test_local_fixture_is_the_empty_owner_row(self):
        self.rejected(mutate_flat("fixture, with an empty `native_owner`", "fixture, with a native owner"))

    def test_exported_declarations_carry_owner_family_and_ordered_packs(self):
        self.rejected(mutate_flat("the native owner, `family_id` and complete ordered pack list of every family", "the family name of every family"))

    def test_inventory_is_checked_first_and_owned_by_semreg(self):
        self.rejected(mutate_flat("The test first checks that inventory against a reviewed list of associations", "The test trusts that inventory"))
        self.rejected(mutate_flat("it then applies the inclusion rule to the declarations", "it then skips the declarations"))
        self.rejected(mutate_flat("The inventory is owned and checked in SemReg. This page does not restate it", "This page restates the inventory"))

    def test_conformance_proves_membership_only(self):
        self.rejected(mutate_flat("The conformance test establishes pack membership of the declarations only", "The conformance test qualifies the families"))

    def test_each_public_reference_required(self):
        for link in v.VALIDATION_LINKS:
            with self.subTest(link=link):
                self.rejected(TEXT.replace(link, "https://example.invalid/missing"))

    def test_reference_pinned_to_a_revision_rejected(self):
        for link in v.VALIDATION_LINKS[:4]:
            with self.subTest(link=link):
                self.rejected(TEXT.replace(link, link.replace("/blob/main/", "/blob/pinned-ref/")))

    def test_pull_request_reference_kept(self):
        self.assertIn("helianthus-semreg/pull/321", TEXT)
        self.rejected(TEXT.replace("helianthus-semreg/pull/321", "helianthus-semreg/pull/1"))

    def test_stale_adoption_statements_rejected_when_restored(self):
        self.rejected(mutate_flat("The SemReg decoder on its main branch has since adopted them", "The SemReg decoder and fixture adopt them separately"))
        self.rejected(mutate_flat("The SemReg decoder on its main branch accepts it", "The SemReg decoder rejects it as an unknown member until the SemReg fixture, decoder and mapping-gate cross-check adopt it"))
        self.rejected(mutate_flat("implements the mapping-gate cross-check", "will implement the mapping-gate cross-check"))
        self.rejected(mutate_flat("the revision above is the earlier comparison base, not the revision of that adoption", "the revision above is the revision of that adoption"))

    def test_superseded_open_questions_rejected_when_restored(self):
        for question in (
            "- An accepted mapping gate names its pack but no `family_id`; how a gate is associated is for the SemReg cross-check to state.",
            "- The SemReg decoder and fixture adopt the members and vocabularies revised in place above in a separate change.",
            "- How a gate is associated is open; this page does not decide it.",
        ):
            with self.subTest(question=question):
                self.rejected(mutate_once("## Falsifiers", question + "\n\n## Falsifiers"))

    def test_stale_validation_limit_rejected_when_restored(self):
        self.rejected(TEXT.rstrip("\n") + "\nThe cross-check belongs to the SemReg validator, which reads the fixture; this page does not decide it.\n")


ACCEPTED = {f"pack.{name}/1.0.0" for name in ("a", "b", "c", "d", "e", "f", "g")}


def pack_row(*packs):
    row = {"semantic_pack": packs[0]}
    if packs[1:]:
        row["further_semantic_packs"] = list(packs[1:])
    return row


class RowModelTest(unittest.TestCase):
    def test_six_accepted_packs_accepted(self):
        names = sorted(ACCEPTED)[:6]
        self.assertEqual(v.check_row_packs(pack_row(*names), ACCEPTED), [])

    def test_pack_rules_kept(self):
        a, b, c = sorted(ACCEPTED)[:3]
        self.assertTrue(v.check_row_packs({"semantic_pack": a, "further_semantic_packs": []}, ACCEPTED))
        self.assertTrue(v.check_row_packs(pack_row(a, b, b), ACCEPTED))
        self.assertTrue(v.check_row_packs(pack_row(a, a), ACCEPTED))
        self.assertTrue(v.check_row_packs(pack_row(a, c, b), ACCEPTED))
        self.assertTrue(v.check_row_packs(pack_row(b, a), ACCEPTED))
        self.assertTrue(v.check_row_packs({"semantic_pack": "", "further_semantic_packs": [a]}, ACCEPTED))
        self.assertTrue(v.check_row_packs(pack_row(a, "pack.unknown/1.0.0"), ACCEPTED))

    def test_verification_qualification_and_composition(self):
        spec = {"kind": "specification"}
        record = {"kind": "hardware_test_record"}
        base = {
            "state": "qualified", "reason": "declared_by_specification", "evidence": [spec],
            "composition": "composed", "composition_verified": True, "module": "m", "version": "1",
            "verification": "not_tested_on_hardware",
        }
        self.assertEqual(v.check_row_state(base), [])
        self.assertEqual(v.check_row_state(dict(base, verification="tested_on_hardware", evidence=[spec, record])), [])
        self.assertTrue(v.check_row_state(dict(base, verification="tested_on_hardware")))
        self.assertTrue(v.check_row_state(dict(base, verification="seen")))
        self.assertTrue(v.check_row_state(dict(base, reason="semantic_mapping_unknown")))
        self.assertTrue(v.check_row_state(dict(base, evidence=[record])))
        self.assertTrue(v.check_row_state(dict(base, module="")))
        self.assertTrue(v.check_row_state(dict(base, version="")))
        self.assertTrue(v.check_row_state(dict(base, composition_verified=False)))
        unclaimed = dict(base, composition="not_composed", composition_verified=False, module="", version="")
        self.assertEqual(v.check_row_state(unclaimed), [])
        self.assertTrue(v.check_row_state(dict(unclaimed, module="m")))
        self.assertTrue(v.check_row_state(dict(unclaimed, version="1")))
        self.assertTrue(v.check_row_state(dict(unclaimed, composition_verified=True)))


def family_row(name):
    row = {member: "x" for member in v.FAMILY_MEMBERS if member not in v.OPTIONAL_MEMBERS}
    row["family_id"] = name
    return row


class ConsumerRuleTest(unittest.TestCase):
    def test_unlisted_valid_family_accepted(self):
        document = {"families": [family_row("one"), family_row("two"), family_row("extra")]}
        self.assertEqual(v.check_catalog(document, ["one", "two"]), [])

    def test_missing_required_family_rejected(self):
        self.assertTrue(v.check_catalog({"families": [family_row("one")]}, ["one", "two"]))

    def test_unknown_object_member_rejected(self):
        row = dict(family_row("one"), invented="x")
        self.assertTrue(v.check_catalog({"families": [row]}, ["one"]))

    def test_missing_required_member_rejected(self):
        row = family_row("one")
        del row["verification"]
        self.assertTrue(v.check_catalog({"families": [row]}, ["one"]))


class StateTextTest(unittest.TestCase):
    def rejected(self, text):
        self.assertTrue(v.check(text))

    def test_old_state_bans_rejected_when_restored(self):
        self.rejected(mutate_once("`unsupported` and `rejected` forbid a\nvalue, and `unknown` stays distinct from a known capability.",
                                  "`unsupported` and `rejected` forbid a value and promotion."))
        self.rejected(mutate_once("An already promoted\nelement retains its actual candidate state, `unknown` included.",
                                  "An `unknown` candidate cannot be promoted or satisfy a capability."))

    def test_promotion_statements_deleted(self):
        self.rejected(mutate_once("is never by itself a promotion\nveto", "is a promotion\nveto"))
        self.rejected(mutate_once("validates as promoted when its value-presence requirements hold", "is not promoted"))
        self.rejected(mutate_once("and the\nseparate capability and projection rules stay", "and nothing else applies"))

    def test_qualified_rule_deleted(self):
        self.rejected(mutate_once("has the reason `declared_by_specification` and at least one\nevidence entry of kind `specification`", "needs evidence"))

    def test_consumer_rule_deleted(self):
        self.rejected(mutate_once("a valid additional family that the\nlist does not name is admitted", "an unlisted family is rejected"))
        self.rejected(mutate_once("an unknown member of a Family\nobject, which stays rejected", "an unknown member is fine"))

    def test_verification_rules_deleted(self):
        self.rejected(mutate_once("it never raises or lowers qualification, promotion or an\noperation", "it gates an operation"))
        self.rejected(mutate_once("| `tested_on_hardware` |", "| `seen_on_one_device` |"))
        self.rejected(mutate_once("The row carries at least one `hardware_test_record` evidence entry", "The row carries any evidence"))


if __name__ == "__main__":
    unittest.main()
