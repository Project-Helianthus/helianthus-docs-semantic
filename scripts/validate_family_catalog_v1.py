#!/usr/bin/env python3
"""Check that the family-catalog/v1 contract page states its exact vocabularies."""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PAGE = ROOT / "api/v1/family-catalog-v1.md"

CONTRACT = "helianthus.semreg.family-catalog/v1"
MEMBERS = ["contract", "semantic_docs_pin", "states", "families"]
FAMILY_MEMBERS = [
    "family_id", "name", "native_owner", "semantic_pack", "further_semantic_packs",
    "state", "composition", "composition_verified", "verification", "module",
    "version", "reason", "evidence",
]
OPTIONAL_MEMBERS = {"further_semantic_packs", "module", "version"}
SEMANTIC_PACK_ROW = (
    "| `semantic_pack` | string | Exact `PackRef` of the accepted capability pack"
    " the family maps to, or empty. |"
)
FAMILY_ROW_RULES = [
    "Every member except `further_semantic_packs`, `module` and `version` is required",
]
PACKS_SECTION = "Packs of a row"
PACK_RULES = [
    "`further_semantic_packs` is an array of exact `PackRef` strings, in the same form as"
    " `semantic_pack`, with no fixed count: a row names every accepted pack it maps to",
    "Its entries are unique, and no entry equals `semantic_pack`",
    "It is allowed only when `semantic_pack` is non-empty",
    "It is omitted when the family has no further pack",
    "A present empty array is rejected",
    "Canonical order is ascending byte order of the `PackRef` strings",
    "The entries are sorted in canonical order and `semantic_pack` sorts before every entry",
    "No pack is primary: `semantic_pack` is the first in canonical order",
    "for every accepted mapping gate of a family, the row's packs (`semantic_pack`"
    " and every entry of `further_semantic_packs`) include the gate's pack",
]
ASSOCIATION_RULES = [
    "an accepted mapping gate names its pack but no `family_id`",
    "A gate is associated with a family by three inputs together: the native owner,",
    "the registered `family_id`,",
    "and the profile, selector or source binding that the gate documents for that family",
    "A gate may associate with several families, and a family with several gates",
    "A pack that two families both declare supplies no evidence of an association",
]
INCLUSION_RULES = [
    "for each association, exactly one declaration matches the native owner and the `family_id`",
    "its packs include the gate's exact versioned `PackRef`",
    "A missing declaration,",
    "a repeated declaration,",
    "a declaration of the same `family_id` under another native owner,",
    "a declaration of another family of the same native owner,",
    "a missing pack,",
    "and the same pack at another version each fail the check",
    "A common pack alone is insufficient",
]
SCOPE_RULES = [
    "where a gate names no single pack, the packs that own the gate's accepted facts are"
    " each required",
    "a separate qualified source binding of the same family adds the pack that binding names",
    "Additional valid families, and additional valid packs on a family, are allowed",
    "The check reads pack membership only: it does not reorder packs and it states no"
    " qualification, composition or verification",
    "so canonical order, `state` and `composition` stay as this page defines them",
    "a mapping with only a partial or candidate disposition, such as the partial Gree VRF"
    " read-only correspondence or the candidate eBUS companion mapping, supplies no"
    " required pack association",
    "A row with an empty `native_owner`, such as the local infrastructure row, carries no"
    " native gate association and no gate pack is required of it",
]
PACK_FORBIDDEN = [
    "1 through 4",
    "The bound follows from the five accepted capability packs",
]
STATUS_RULES = [
    "The SemReg decoder on its main branch has since adopted them",
    "implements the mapping-gate cross-check",
    "the revision above is the earlier comparison base, not the revision of that adoption",
    "The SemReg decoder on its main branch accepts it",
]
STATUS_FORBIDDEN = [
    "adopt them separately",
    "until the SemReg fixture, decoder and mapping-gate cross-check adopt it",
]
UNRESOLVED_FORBIDDEN = [
    "adopt the members and vocabularies revised in place above",
    "names its pack but no `family_id`",
    "is for the SemReg cross-check to state",
    "this page does not decide it",
]
FALSIFIER_RULES = [
    "a row is accepted whose packs leave out the pack of an accepted mapping gate of its family",
    "a gate is associated with a family by a shared pack alone, or by a native owner or a"
    " `family_id` alone",
    "a check accepts a missing or repeated declaration of an associated family, or a"
    " declaration that holds the gate's pack only at another version",
]
VALIDATION_SECTION = "Validation and limits"
VALIDATION_RULES = [
    "including the association and the exact pack inclusion rule of"
    " [Packs of a row](#packs-of-a-row)",
    "they do not read the SemReg fixture, the exported declarations or the mapping inventory",
    "The page check confirms that the wording of the rule is present and has not been reversed",
    "It does not run the cross-check against any declaration; that is the SemReg conformance"
    " test below",
    "this repository holds no copy of its inventory and imports nothing from SemReg at run time",
    "It reads three separate inputs, and none of them stands in for another",
    "The local infrastructure fixture: the one row in SemReg's own catalog fixture, with an"
    " empty `native_owner`",
    "The exported registered driver declarations: the native owner, `family_id` and complete"
    " ordered pack list of every family",
    "The independent accepted mapping inventory: the gates, their native owners, the"
    " associations that bind each gate to a registered family, and the pack each gate requires",
    "The test first checks that inventory against a reviewed list of associations",
    "it then applies the inclusion rule to the declarations",
    "The inventory is owned and checked in SemReg. This page does not restate it",
    "The conformance test establishes pack membership of the declarations only",
]
SEMREG_TESTS = "https://github.com/Project-Helianthus/helianthus-semreg/blob/main/semreg/v1/catalog/"
VALIDATION_LINKS = [
    SEMREG_TESTS + "mapping_gate_coverage_test.go",
    SEMREG_TESTS + "testdata/mapping-gates/README.md",
    SEMREG_TESTS + "testdata/mapping-gates/factory-descriptors.json",
    SEMREG_TESTS + "testdata/mapping-gates/accepted-mappings.json",
    "https://github.com/Project-Helianthus/helianthus-semreg/pull/321",
]
SEMREG_REFERENCE = re.compile(r"helianthus-semreg/(?:blob|tree)/([^/\s)]+)")
STATE_SECTION = "State"
STATE_RULES = [
    "A state value keeps its meaning: `unsupported` and `rejected` forbid a value,"
    " and `unknown` stays distinct from a known capability",
    "An already promoted element retains its actual candidate state, `unknown` included",
    "A candidate state, `unsupported` and `rejected` included, is never by itself a promotion veto",
    "a known SemReg element whose candidate becomes `unsupported` with no value validates as"
    " promoted when its value-presence requirements hold",
    "the separate capability and projection rules stay",
    "A `qualified` row has the reason `declared_by_specification` and at least one evidence"
    " entry of kind `specification`",
]
STATE_FORBIDDEN = [
    "forbid a value and promotion",
    "cannot be promoted or satisfy a capability",
]
CONSUMER_RULES = [
    "a missing required family is rejected, and a valid additional family that the list does"
    " not name is admitted",
    "an unknown member of a Family object, which stays rejected",
    "with no fixed count",
]
EVIDENCE_MEMBERS = ["owner", "kind", "locator", "statement"]
STATES = ["candidate", "qualified", "unsupported", "unknown", "rejected"]
COMPOSITIONS = ["composed", "composed_legacy", "provider_local", "not_composed"]
VERIFICATIONS = ["tested_on_hardware", "not_tested_on_hardware"]
REASONS = [
    "declared_by_specification", "specification_conflict", "semantic_mapping_unknown",
    "unknown_pending_normative_source", "no_producer",
]
RULES = [
    "`candidate`, `qualified`, `unsupported`, `unknown`, `rejected`, with the semantics",
    "no other member is allowed at any object level",
    "a repeated member name in any object is rejected",
    "Trailing data after the document is rejected",
    "It MUST equal the `Qualification` set below exactly",
    "MUST have `composition_verified=false` and MUST NOT carry `module` or `version`",
    "Any `composition` other than `not_composed` requires `composition_verified=true`"
    " and both `module` and `version`",
    "`composition_verified=true` requires both `module` and `version`",
    "A `hardware_test_record` entry cites a public hardware test record in a project repository",
    "it never raises or lowers qualification, promotion or an operation",
    "The row carries at least one `hardware_test_record` evidence entry",
    "`Project-Helianthus/<repository>@<revision>` pins an immutable revision",
    "`Project-Helianthus/<repository>#<number>` names an issue or pull request thread",
    "new contract version",
    "insufficient evidence remains `unknown` or `candidate`",
    "is not excluded from scope",
    "is not fabricated",
]
SECTIONS = ["Unresolved questions", "Falsifiers"]


def section(text: str, heading: str) -> str:
    match = re.search(rf"^#+ {re.escape(heading)}\n(.*?)(?=^#+ |\Z)", text, flags=re.M | re.S)
    return match.group(1) if match else ""


def table_values(text: str, heading: str) -> list[str]:
    """Return the first-column code values of the table under a heading."""
    return re.findall(r"^\| `([^`]+)` \|", section(text, heading), flags=re.M)


def missing(text: str, rules: list[str]) -> list[str]:
    """Return the rules not stated in the whitespace-normalized text."""
    flat = " ".join(text.split())
    return [rule for rule in rules if rule not in flat]


def check_packs(text: str) -> list[str]:
    """Check the semantic_pack row and the rules for further_semantic_packs."""
    family_row = section(text, "Family row")
    errors = [] if SEMANTIC_PACK_ROW in family_row.splitlines() else ["semantic_pack row differs from the contract"]
    errors += [f"family row statement missing: {rule}" for rule in missing(family_row, FAMILY_ROW_RULES)]
    packs = section(text, PACKS_SECTION)
    for rules in (PACK_RULES, ASSOCIATION_RULES, INCLUSION_RULES, SCOPE_RULES):
        errors += [f"packs-of-a-row statement missing: {rule}" for rule in missing(packs, rules)]
    errors += [f"packs-of-a-row statement restored: {rule}" for rule in present(packs, PACK_FORBIDDEN)]
    return errors


def present(text: str, statements: list[str]) -> list[str]:
    """Return the statements found in the whitespace-normalized text."""
    flat = " ".join(text.split())
    return [statement for statement in statements if statement in flat]


def check_adoption(text: str) -> list[str]:
    """Check the adoption statements, the gate wording of the closing sections and the links."""
    head = text.split("\n## ", 1)[0]
    errors = [f"status statement missing: {rule}" for rule in missing(head, STATUS_RULES)]
    errors += [f"status statement restored: {rule}" for rule in present(head, STATUS_FORBIDDEN)]
    unresolved = section(text, "Unresolved questions")
    errors += [f"unresolved question restored: {rule}" for rule in present(unresolved, UNRESOLVED_FORBIDDEN)]
    falsifiers = section(text, "Falsifiers")
    errors += [f"falsifier missing: {rule}" for rule in missing(falsifiers, FALSIFIER_RULES)]
    validation = section(text, VALIDATION_SECTION)
    errors += [f"validation statement missing: {rule}" for rule in missing(validation, VALIDATION_RULES)]
    errors += [f"validation statement restored: {rule}" for rule in present(validation, UNRESOLVED_FORBIDDEN[1:])]
    errors += [f"SemReg reference missing: {link}" for link in VALIDATION_LINKS if link not in validation]
    errors += [
        f"SemReg reference is pinned to {ref}, not the main branch"
        for ref in SEMREG_REFERENCE.findall(validation) if ref != "main"
    ]
    return errors


def check_state(text: str) -> list[str]:
    """Check the State section and the consumer rule against the old bans."""
    state = section(text, STATE_SECTION)
    errors = [f"state statement missing: {rule}" for rule in missing(state, STATE_RULES)]
    errors += [f"state statement restored: {rule}" for rule in present(state, STATE_FORBIDDEN)]
    errors += [f"consumer rule missing: {rule}" for rule in missing(section(text, "Family row"), CONSUMER_RULES)]
    return errors


def check_row_packs(row: dict, accepted: set[str]) -> list[str]:
    """Apply the pack rules of a Family row to one synthetic row."""
    primary = row.get("semantic_pack", "")
    packs = [primary] + list(row.get("further_semantic_packs", []))
    errors = [f"pack not accepted: {pack}" for pack in packs if pack and pack not in accepted]
    if "further_semantic_packs" in row:
        if not primary:
            errors.append("further packs follow an empty semantic_pack")
        if not row["further_semantic_packs"]:
            errors.append("further packs present but empty")
        if len(set(packs)) != len(packs):
            errors.append("pack repeated or equal to semantic_pack")
        if packs != sorted(packs):
            errors.append("packs not in canonical order")
    return errors


def check_row_state(row: dict) -> list[str]:
    """Apply the verification, qualification and composition rules to one row."""
    kinds = {entry.get("kind") for entry in row.get("evidence", [])}
    errors = []
    if row.get("verification") not in VERIFICATIONS:
        errors.append("verification outside its values")
    if row.get("verification") == "tested_on_hardware" and "hardware_test_record" not in kinds:
        errors.append("tested_on_hardware without hardware_test_record evidence")
    if row.get("state") == "qualified" and (
        row.get("reason") != "declared_by_specification" or "specification" not in kinds
    ):
        errors.append("qualified without declared_by_specification and specification evidence")
    claimed = row.get("composition") != "not_composed"
    both = bool(row.get("module")) and bool(row.get("version"))
    if claimed and not (row.get("composition_verified") is True and both):
        errors.append("claimed composition without verification, module and version")
    if not claimed and (row.get("composition_verified") is not False or row.get("module") or row.get("version")):
        errors.append("not_composed with verification, module or version")
    return errors


def check_catalog(document: dict, pinned: list[str]) -> list[str]:
    """Apply the consumer rule: pinned families required, additional valid families admitted."""
    rows = document.get("families", [])
    errors = [f"missing required family: {name}" for name in pinned if name not in [r.get("family_id") for r in rows]]
    for row in rows:
        required = set(FAMILY_MEMBERS) - OPTIONAL_MEMBERS
        errors += [f"unknown family member: {name}" for name in sorted(set(row) - set(FAMILY_MEMBERS))]
        errors += [f"missing family member: {name}" for name in sorted(required - set(row))]
    return errors


def check(text: str) -> list[str]:
    errors: list[str] = []
    if CONTRACT not in text:
        errors.append("contract identifier missing")
    tables = {
        "Document": MEMBERS,
        "Family row": FAMILY_MEMBERS,
        "Composition": COMPOSITIONS,
        "Verification": VERIFICATIONS,
        "Reason": REASONS,
    }
    for heading, expected in tables.items():
        if table_values(text, heading) != expected:
            errors.append(f"{heading} table differs from the contract")
    evidence = [v for v in table_values(text, "Evidence references") if v in EVIDENCE_MEMBERS]
    if evidence != EVIDENCE_MEMBERS:
        errors.append("evidence table differs from the contract")
    for state in STATES:
        if f"`{state}`" not in text:
            errors.append(f"state not named: {state}")
    flat = " ".join(text.split())
    for rule in RULES:
        if rule not in flat:
            errors.append(f"required statement missing: {rule}")
    errors.extend(check_packs(text))
    errors.extend(check_adoption(text))
    errors.extend(check_state(text))
    for heading in SECTIONS:
        if not section(text, heading).strip():
            errors.append(f"section missing or empty: {heading}")
    return errors


def main() -> int:
    errors = check(PAGE.read_text(encoding="utf-8"))
    for error in errors:
        print(error, file=sys.stderr)
    if errors:
        return 1
    print("family catalog v1 contract page ok")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
