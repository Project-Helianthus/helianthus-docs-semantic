"""Offline examples and rejection cases for the documented Gree correspondence."""

import hashlib
import json
import tempfile
import unittest
from copy import deepcopy
from fractions import Fraction
from pathlib import Path

from validate_gree_vrf_can_thermal_mapping import (
    CATALOG,
    GRAPH,
    IDENTITY,
    MAPPING,
    THERMAL,
    graph_rules,
    load,
    page_rows,
    project,
    project_terminal_unit_fault,
    relation_dispositions,
    resolve_air_supply,
    resolve_resource,
    validate_mapping,
    validate_page,
)

# Decoded native values and their distinct raw bytes are synthetic.
EXAMPLES = (
    ("20.0000", "20", "indoor", [123], "23", "℃", "zones", "296.15"),
    ("73.0000", "20", "indoor", [230, 0], "230/10", "℃", "zones", "296.15"),
    ("20.0009", "20", "indoor", [156], "56", "%", "humidity_sensor_zone", "0.56"),
    ("20.0018", "20", "indoor", [142], "42", "%", "wired_remote_humidity_zone", "0.42"),
    ("31.0085", "09", "outdoor", [1, 0], "1", "‰", "module_anchor",
     "thermal.status.heat_generator_operation.active"),
)
TARGETS = (
    ("thermal.measurement.air_temperature", "unit", "unit.kelvin"),
    ("thermal.setpoint.temperature_setpoint", "unit", "unit.kelvin"),
    ("thermal.measurement.humidity", "unit", "unit.ratio"),
    ("thermal.measurement.humidity", "unit", "unit.ratio"),
    ("thermal.status.heat_generator_operation", "symbol",
     "thermal.status.heat_generator_operation.active"),
)
CERTIFICATES = {
    3: "Gree VRF wired remote 20:18 measures the zone where the installer declares it located",
    4: "Gree VRF module 31:85 above zero establishes module operation",
}


class GreeThermalMappingTest(unittest.TestCase):
    def setUp(self):
        self.mapping = load(MAPPING)
        self.thermal = load(THERMAL)["catalog"]
        self.catalog = load(CATALOG)
        self.fields = validate_mapping(self.mapping, self.thermal, self.catalog)
        self.placement = {
            "zones": {"subject": "supply-zone", "basis": "air-supply", "priority": 0},
            "humidity_sensor_zone": {"subject": "sensor-zone", "basis": "sensor-placement", "priority": 1},
            "wired_remote_humidity_zone": {"subject": "remote-zone", "basis": "remote-placement", "priority": 2},
            "module_anchor": {"subject": "outdoor-module", "basis": "module-placement", "priority": 3},
        }

    def inputs(self, index, family="data"):
        point, unit, cls, raw, native, native_unit, _, _ = EXAMPLES[index]
        scope = {
            "interface_instance": "example", "family": family, "unit": unit, "receive_generation": "2",
        }
        record = {
            "interface_instance": "example",
            "member": f"point.{family}.{unit}.{point}.byte",
            "receive_generation": "2",
            "body": {
                "device_class": cls,
                "raw": list(raw),
                "value": native,
                "unit": native_unit,
                "enumeration": "",
                "received_at": "1000",
                "label_only": False,
                "validity": "good",
            },
        }
        return record, scope

    def lookup(self, index, record, scope, placement=None):
        row = self.mapping["rows"][index]
        field = self.fields[row["target"]["fact"]]
        return project(row, record, scope, self.placement if placement is None else placement, field)

    def test_examples_keep_exact_target_subject_and_evidence(self):
        for index, example in enumerate(EXAMPLES):
            for family in ("data", "addressed_data"):
                with self.subTest(point=example[0], family=family):
                    record, scope = self.inputs(index, family)
                    result = self.lookup(index, record, scope)
                    fact, representation, token = TARGETS[index]
                    role = "heat_generator" if index == 4 else "zone"
                    self.assertEqual(result["target"], {
                        "fact": fact, "dimension": f"thermal.dimension.{role}",
                        "resource": f"resource.{role}", representation: token,
                    })
                    expected = example[-1] if representation == "symbol" else Fraction(example[-1])
                    self.assertEqual(result["value"], expected)
                    association = self.placement[example[-2]]
                    self.assertEqual(result["subject"], association["subject"])
                    self.assertEqual(result["association"], association)
                    self.assertEqual(result["native_record"], record)
                    self.assertIsNot(result["native_record"]["body"], record["body"])

                    if index in CERTIFICATES:
                        statement = CERTIFICATES[index]
                        digest = hashlib.sha256(statement.encode()).hexdigest()
                        self.assertEqual(result["provenance"], {
                            "origin": "OriginDeclared", "assertion": "AssertionInferred",
                            "certification": {
                                "owner": "driver.canbusreg", "contract": "native.can/v1",
                                "statement": statement, "digest": f"sha256:{digest}",
                            },
                        })
                    else:
                        self.assertEqual(result["provenance"], {
                            "origin": "OriginNativeObservation", "assertion": "AssertionObserved",
                        })

    def test_each_member_and_generation_component_must_match(self):
        record, scope = self.inputs(0)
        different_records = {
            "interface": {"interface_instance": "other"},
            "family": {"member": "point.addressed_data.20.20.0000.byte"},
            "unit": {"member": "point.data.21.20.0000.byte"},
            "type": {"member": "point.data.20.73.0000.byte"},
            "coordinate": {"member": "point.data.20.20.0009.byte"},
            "kind": {"member": "point.data.20.20.0000.bit"},
            "generation": {"receive_generation": "1"},
        }
        for component, change in different_records.items():
            with self.subTest(component=component):
                self.assertIsNone(self.lookup(0, {**record, **change}, scope))
        record["receive_generation"] = scope["receive_generation"] = None
        self.assertIsNone(self.lookup(0, record, scope))

    def test_missing_and_non_good_records_leave_unrelated_good_evidence(self):
        record, scope = self.inputs(1)
        other, other_scope = self.inputs(0)
        other_before = self.lookup(0, other, other_scope)
        cases = {
            "missing member": None,
            "incomplete width": {**record, "body": {**record["body"], "raw": [230]}},
            "raw only": {**record, "body": {k: v for k, v in record["body"].items() if k != "value"}},
            "invalid decode": {**record, "body": {**record["body"], "value": "230/0"}},
            "conflicting annotation": {**record, "body": {**record["body"], "conflict": "synthetic"}},
            "label only marker": {**record, "body": {**record["body"], "label_only": True}},
        }
        for status in ("absent", "invalid", "conflict", "label_only", "stale"):
            cases[status] = {**record, "body": {**record["body"], "validity": status}}
        for name, bad in cases.items():
            with self.subTest(name=name):
                before = deepcopy(bad)
                self.assertIsNone(self.lookup(1, bad, scope))
                self.assertEqual(bad, before)
                self.assertEqual(self.lookup(0, other, other_scope), other_before)

    def test_wrong_native_unit_or_class_and_unresolved_class(self):
        for index, field, invalid in ((0, "unit", "%"), (0, "device_class", "outdoor"),
                                      (2, "device_class", "unknown"), (4, "device_class", "indoor")):
            with self.subTest(index=index, field=field, invalid=invalid):
                record, scope = self.inputs(index)
                record["body"][field] = invalid
                self.assertIsNone(self.lookup(index, record, scope))

    def test_independent_humidity_associations(self):
        for sensor in (False, True):
            for remote in (False, True):
                placement = {"zones": self.placement["zones"]}
                for index, enabled in ((2, sensor), (3, remote)):
                    if enabled:
                        key = EXAMPLES[index][-2]
                        placement[key] = self.placement[key]
                for index, enabled in ((2, sensor), (3, remote)):
                    with self.subTest(sensor=sensor, remote=remote, index=index):
                        record, scope = self.inputs(index)
                        result = self.lookup(index, record, scope, placement)
                        if enabled:
                            self.assertEqual(result["subject"], self.placement[EXAMPLES[index][-2]]["subject"])
                        else:
                            self.assertIsNone(result)

    def test_incomplete_placement(self):
        for index in (0, 2, 4):
            record, scope = self.inputs(index)
            for field in ("subject", "basis", "priority"):
                with self.subTest(index=index, missing=field):
                    placement = deepcopy(self.placement)
                    del placement[EXAMPLES[index][-2]][field]
                    self.assertIsNone(self.lookup(index, record, scope, placement))

    def test_setpoint_above_pack_bound(self):
        record, scope = self.inputs(1)
        record["body"].update(value="151", raw=[230, 5])
        self.assertIsNone(self.lookup(1, record, scope))

    def test_capacity_is_a_positive_threshold(self):
        record, scope = self.inputs(4)
        record["body"].update(value="0", raw=[0, 0])
        self.assertIsNone(self.lookup(4, record, scope))
        record["body"].update(value="25", raw=[25, 0])
        self.assertEqual(self.lookup(4, record, scope)["value"], TARGETS[4][2])

    def test_invalid_semantic_targets(self):
        for index, field, value in (
            (0, "fact", "thermal.measurement.missing"),
            (0, "fact", "thermal.measurement.humidity"),
            (0, "resource", "resource.heat_generator"),
            (0, "dimension", "thermal.dimension.heat_generator"),
            (0, "unit", "unit.ratio"),
            (4, "symbol", "thermal.status.operation.active"),
        ):
            with self.subTest(field=field, value=value):
                mapping = deepcopy(self.mapping)
                mapping["rows"][index]["target"][field] = value
                with self.assertRaises(ValueError):
                    validate_mapping(mapping, self.thermal, self.catalog)

    def test_catalog_must_admit_each_target_component(self):
        for member in ("thermal.measurement.humidity", "thermal.dimension.zone", "resource.heat_generator"):
            with self.subTest(member=member):
                catalog = {**self.catalog, "elements": [
                    entry for entry in self.catalog["elements"] if entry["ref"]["id"] != member
                ]}
                with self.assertRaisesRegex(ValueError, "unknown thermal target"):
                    validate_mapping(self.mapping, self.thermal, catalog)


EVIDENCE = ["synthetic:evidence"]
SCOPE = {"profile": "synthetic.profile", "version": "1", "rule_scope": "synthetic"}


def relation(definition, basis, from_kind, to_kind):
    return {
        "definition": definition, "basis_class": basis, "from_kind": from_kind, "to_kind": to_kind,
        "evidence": list(EVIDENCE), "validity_scope": dict(SCOPE), "absence_sides": [],
    }


def edit(document, path, value):
    """Set the member at a dotted path, with integer parts indexing lists."""
    parts = path.split(".")
    target = document
    for part in parts[:-1]:
        target = target[int(part)] if isinstance(target, list) else target[part]
    last = int(parts[-1]) if isinstance(target, list) else parts[-1]
    target[last] = value


class GreeResourceGraphTest(unittest.TestCase):
    def setUp(self):
        self.mapping = load(MAPPING)
        self.thermal = load(THERMAL)["catalog"]
        self.catalog = load(CATALOG)

    def rejected(self, mapping, pattern):
        with self.assertRaisesRegex(ValueError, pattern):
            validate_mapping(mapping, self.thermal, self.catalog)

    def mutated(self, path, value):
        mapping = deepcopy(self.mapping)
        edit(mapping, path, deepcopy(value))
        return mapping

    def test_graph_passes_the_shared_checker_against_the_current_catalog(self):
        self.assertEqual(graph_rules.check(self.mapping, self.catalog), [])
        self.assertEqual(self.mapping["graph"], GRAPH)
        self.assertEqual(self.mapping["identity"], IDENTITY)
        self.assertEqual(
            [resource["kind"] for resource in self.mapping["graph"]["resources"]],
            ["resource.zone", "resource.heat_generator", "resource.terminal_unit",
             "resource.thermal_system", "resource.refrigerant_circuit"],
        )

    def test_resources_keep_the_configured_basis_and_no_native_token(self):
        for resource in self.mapping["graph"]["resources"]:
            with self.subTest(kind=resource["kind"]):
                self.assertEqual(resource["anchor_basis"], "operator_slot")
                self.assertEqual(resource["anchor_source"], "operator_label")
                self.assertEqual(resource["identification_scheme"], "none_listed")
                self.assertIsNone(resource["parent_kind"])
        grades = {item["question"]: item["grade"] for item in self.mapping["identity"]["native_questions"]}
        self.assertEqual(grades["unit_supplying_system_aggregates"], "Hypothesis")
        self.assertEqual(
            {name for name, grade in grades.items() if grade == "Unknown"},
            {
                "one_system_per_bus",
                "outdoor_module_belongs_to_system",
                "indoor_unit_relation_to_system_and_refrigerant_circuit",
                "stable_unit_token_and_canonical_form",
            },
        )

    def test_the_native_evidence_is_cited_at_a_merged_revision_not_a_branch(self):
        # Catches a reference that reads the native section from a moving branch,
        # so the cited identity grades could change while this record stays.
        page = MAPPING.with_suffix(".md").read_text(encoding="utf-8")
        native = "github.com/Project-Helianthus/helianthus-docs-canbus/"
        links = [part.split(")")[0] for part in page.split(native)[1:]]
        self.assertTrue(links)
        for link in links:
            with self.subTest(link=link):
                self.assertFalse(link.startswith(("blob/main", "tree/main", "raw/main")))
        self.assertIn(native + "pull/75", page)

    def test_configured_air_supply_cites_a_dated_driver_merge(self):
        page = MAPPING.with_suffix(".md").read_text(encoding="utf-8")
        driver = "github.com/Project-Helianthus/helianthus-canbusreg/"
        self.assertNotRegex(page, driver + r"(?:blob|tree|raw)/main(?:[)\s/])")
        _, _, evidence = page.partition("- Configured air supply in the managed driver.")
        evidence = evidence.partition("\n- ")[0]
        self.assertRegex(evidence, r"\d{4}-\d{2}-\d{2} merge at \d{2}:\d{2}:\d{2} UTC")
        self.assertRegex(evidence, driver + r"pull/[1-9]\d*\)")

    def test_mapping_page_has_no_source_line_anchors(self):
        page = MAPPING.with_suffix(".md").read_text(encoding="utf-8")
        self.assertNotRegex(page, r"#L[0-9]+")

    def test_a_repeated_member_is_rejected_when_the_record_is_read(self):
        # Catches a loader where the last of two equal names silently replaces the first.
        text = MAPPING.read_text(encoding="utf-8")
        repeated = text.replace('"relations": [', '"relations": [], "relations": [', 1)
        repeated_graph = text.replace('"graph": {', '"graph": {"resources": [], ', 1)
        for name, body in (("relations", repeated), ("graph", repeated_graph)):
            with self.subTest(member=name):
                self.assertNotEqual(body, text)
                with tempfile.TemporaryDirectory() as directory:
                    path = Path(directory) / "mapping.json"
                    path.write_text(body, encoding="utf-8")
                    with self.assertRaisesRegex(ValueError, "duplicate JSON key"):
                        load(path)

    def test_a_number_never_stands_for_a_boolean_in_the_identity(self):
        # Catches a comparison where 0 equals false.
        mapping = self.mutated("identity.native_observation_is_allocation", 0)
        self.assertEqual(mapping["identity"]["native_observation_is_allocation"], False)
        self.rejected(mapping, "identity: differs")

    def test_absent_graph_is_required_even_though_the_shared_checker_only_reports_it(self):
        mapping = deepcopy(self.mapping)
        del mapping["graph"]
        self.assertEqual(graph_rules.check(mapping, self.catalog), [])
        self.rejected(mapping, "graph: member is required")

    def test_shared_checker_failures_are_rejected(self):
        cases = {
            "kind_not_member": ("graph.resources.0.kind", "resource.not_a_catalog_kind"),
            "anchor_class_mismatch": ("graph.resources.0.anchor_class", "equipment"),
            "anchor_source_not_allowed": ("graph.resources.1.anchor_source", "network_address"),
            "credential_source": ("graph.resources.1.anchor_source", "credential"),
            "unit_coordinate_source": ("graph.resources.1.anchor_source", "unit_coordinate"),
            "display_label_source": ("graph.resources.0.anchor_source", "display_label"),
            "slot_position_source": ("graph.resources.0.anchor_source", "slot_position"),
            "anchor_basis_mismatch": ("graph.resources.0.anchor_basis", "native_slot"),
            "plane_membership_stated": ("graph.resources.0.planes", ["physical"]),
            "invalid_value": ("graph.resources.1.evidence", []),
        }
        for error, (path, value) in cases.items():
            with self.subTest(error=error):
                self.rejected(self.mutated(path, value), "graph: ")
        for error in ("kind_not_member", "anchor_class_mismatch", "anchor_source_not_allowed"):
            path, value = cases[error]
            with self.subTest(reported=error):
                mapping = self.mutated(path, value)
                self.assertIn(error, {name for name, _ in graph_rules.check(mapping, self.catalog)})

    def test_a_native_token_claim_needs_a_listed_scheme(self):
        mapping = self.mutated("graph.resources.1.anchor_basis", "native_identity")
        mapping["graph"]["resources"][1]["anchor_source"] = "native_token"
        self.assertIn(
            ("scheme_not_listed", "$.graph.resources[1].identification_scheme"),
            graph_rules.check(mapping, self.catalog),
        )
        self.rejected(mapping, "scheme_not_listed")

    def test_a_missing_identity_for_a_row_target_is_rejected(self):
        mapping = deepcopy(self.mapping)
        del mapping["graph"]["resources"][1]
        self.assertEqual(graph_rules.check(mapping, self.catalog), [])
        self.rejected(mapping, "resource.heat_generator: target resource is not published")

    def test_a_reused_or_misplaced_identity_is_rejected(self):
        mapping = deepcopy(self.mapping)
        mapping["graph"]["resources"].append(deepcopy(mapping["graph"]["resources"][0]))
        self.assertIn(("duplicate_entry", "$.graph.resources[5]"), graph_rules.check(mapping, self.catalog))
        self.rejected(mapping, "duplicate_entry")
        # One association resolves to one kind; the module never resolves to a zone.
        self.rejected(self.mutated("rows.4.association", "zones"), "zones: association does not resolve")
        self.rejected(self.mutated("rows.0.association", "module_anchor"), "module_anchor: association does not resolve")
        reused = deepcopy(self.mapping)
        reused["identity"]["kinds"]["resource.heat_generator"]["associations"] = ["zones"]
        self.rejected(reused, "identity: differs")
        # A zone anchored below a thermal system would state a membership nothing establishes.
        self.rejected(self.mutated("graph.resources.0.parent_kind", "resource.thermal_system"), "graph: differs")
        self.rejected(self.mutated("graph.resources.1.parent_kind", "resource.refrigerant_circuit"), "graph: differs")

    def test_false_and_unstated_joins_are_rejected(self):
        base = {"kind": "resource.zone", "observations": ["humidity_sensor_zone", "wired_remote_humidity_zone"],
                "basis": "operator_declaration", "native_tokens": "not_exposed"}
        cases = (
            ("differing_tokens", {**base, "native_tokens": "differ"}, "false_join"),
            ("label_basis", {**base, "basis": "display_name"}, "join_basis_not_allowed"),
            ("position_basis", {**base, "basis": "native_position"}, "join_basis_not_allowed"),
            ("address_basis", {**base, "basis": "bus_address"}, "join_basis_not_allowed"),
            ("shared_zone", {"kind": "resource.terminal_unit", "observations": ["unit-a", "unit-b"],
                             "basis": "same_zone", "native_tokens": "not_exposed"}, "join_basis_not_allowed"),
            ("single_view", {**base, "observations": ["humidity_sensor_zone"]}, "invalid_value"),
            ("unpublished_kind", {**base, "kind": "resource.room"}, "kind_not_published"),
        )
        for name, join, error in cases:
            with self.subTest(name=name):
                mapping = self.mutated("graph.joins", [join])
                self.assertIn(error, {found for found, _ in graph_rules.check(mapping, self.catalog)})
                self.rejected(mapping, error)
        # A well-formed declaration is valid for the shared rules, yet this gate states none.
        mapping = self.mutated("graph.joins", [base])
        self.assertEqual(graph_rules.check(mapping, self.catalog), [])
        self.rejected(mapping, "graph: differs")

    def test_dangling_endpoints_are_rejected(self):
        cases = (
            ("system_to_tank", relation("thermal.relation.system_member", "configuration", "resource.thermal_system",
                                        "resource.water_tank"), "$.graph.relations[0].to_kind"),
            ("zone_to_room", relation("thermal.relation.zone_room", "configuration", "resource.zone", "resource.room"),
             "$.graph.relations[0].to_kind"),
            ("circuit_to_zone", relation("thermal.relation.circuit_zone", "configuration", "resource.thermal_circuit", "resource.zone"),
             "$.graph.relations[0].from_kind"),
            ("generator_to_compressor", relation("thermal.relation.generator_compressor", "configuration",
                                                 "resource.heat_generator", "resource.compressor"),
             "$.graph.relations[0].to_kind"),
        )
        for name, item, path in cases:
            with self.subTest(name=name):
                mapping = self.mutated("graph.relations", [item])
                self.assertIn(("dangling_endpoint", path), graph_rules.check(mapping, self.catalog))
                self.rejected(mapping, "dangling_endpoint")

    def test_air_supply_requires_both_endpoint_kinds_in_the_graph(self):
        for side, position in (("from", 2), ("to", 0)):
            with self.subTest(side=side):
                mapping = deepcopy(self.mapping)
                del mapping["graph"]["resources"][position]
                self.assertIn(
                    ("dangling_endpoint", f"$.graph.relations[0].{side}_kind"),
                    graph_rules.check(mapping, self.catalog),
                )
                self.rejected(mapping, "dangling_endpoint")

    def test_the_air_supply_rule_cannot_be_broadened_or_replaced(self):
        for member, value in (
            ("definition", "thermal.relation.fluid_supply"),
            ("basis_class", "native_observation"),
            ("from_kind", "resource.heat_generator"),
            ("to_kind", "resource.terminal_unit"),
            ("evidence", ["synthetic:temperature_alone"]),
            ("validity_scope.profile", "other-profile"),
            ("validity_scope.version", "other-version"),
            ("validity_scope.rule_scope", "any_observed_unit"),
            ("absence_sides", ["from"]),
        ):
            with self.subTest(member=member):
                self.rejected(self.mutated(f"graph.relations.0.{member}", value), "graph: ")
        self.rejected(self.mutated("graph.relations", []), "graph: differs")

    def test_fluid_supply_between_published_kinds_is_still_not_stated(self):
        item = relation("thermal.relation.fluid_supply", "configuration", "resource.heat_generator", "resource.zone")
        mapping = self.mutated("graph.relations", [*self.mapping["graph"]["relations"], item])
        self.assertEqual(graph_rules.check(mapping, self.catalog), [])
        self.rejected(mapping, "graph: differs")

    def test_relayed_aggregates_and_identity_selectors_are_not_stated(self):
        relayed = {"relaying_kind": "resource.heat_generator", "relayed_kind": "resource.zone",
                   "direct_anchor_key_source": "none"}
        self.rejected(self.mutated("graph.relayed", [relayed]), "graph: differs")
        aggregate = {"fact": "thermal.status.heat_generator_operation", "subject_kind": "resource.heat_generator",
                     "coverage": []}
        mapping = self.mutated("graph.aggregates", [aggregate])
        self.assertIn("not_an_aggregate", {name for name, _ in graph_rules.check(mapping, self.catalog)})
        self.rejected(mapping, "not_an_aggregate")
        for position in range(len(GRAPH["selectors"])):
            with self.subTest(position=position):
                mapping = self.mutated(f"graph.selectors.{position}.classification", "identity_evidence")
                self.assertEqual(graph_rules.check(mapping, self.catalog), [])
                self.rejected(mapping, "selector is identity evidence")
        self.rejected(self.mutated("graph.selectors", GRAPH["selectors"][:-1]), "graph: differs")

    def test_only_declared_air_supply_can_leave_unknown(self):
        rows = self.mapping["relation_dispositions"]
        self.assertEqual(rows, relation_dispositions(self.catalog))
        outcomes = {row["definition"]: row["outcome"] for row in rows}
        self.assertEqual(outcomes.pop("thermal.relation.air_supply"), "configured_if_declared")
        self.assertEqual(set(outcomes.values()), {"unknown_not_absent"})
        self.assertIn("thermal.relation.system_member", outcomes)
        self.assertIn("thermal.relation.refrigerant_circuit_member", outcomes)
        for position, row in enumerate(rows):
            if row["definition"] == "thermal.relation.air_supply":
                self.assertEqual(row["otherwise"], "unknown_not_absent")
                self.assertEqual(row["published_kinds"], ["resource.terminal_unit", "resource.zone"])
                self.rejected(self.mutated(f"relation_dispositions.{position}.otherwise", "absent"),
                              "relation_dispositions")
        self.rejected(self.mutated("relation_dispositions", rows[1:]), "relation_dispositions")
        self.rejected(self.mutated("relation_dispositions.0.outcome", "absent"), "relation_dispositions")
        self.rejected(self.mutated("relation_dispositions.0.published_kinds", []), "relation_dispositions")
        mapping = deepcopy(self.mapping)
        del mapping["relation_dispositions"]
        self.rejected(mapping, "relation_dispositions")

    def test_identity_statements_cannot_claim_what_native_evidence_leaves_unknown(self):
        for path, value in (
            ("identity.system_membership", "resolved"),
            ("identity.circuit_membership", "resolved"),
            ("identity.stable_unit_token", "known"),
            ("identity.native_observation_is_allocation", True),
            ("identity.allocator", "native_owner"),
            ("identity.never_identity", IDENTITY["never_identity"][:-1]),
            ("identity.native_questions.0.grade", "Proven"),
            ("identity.native_questions.4.grade", "Proven"),
        ):
            with self.subTest(path=path):
                self.rejected(self.mutated(path, value), "identity: differs")

    def test_the_five_conversions_and_sources_are_unchanged(self):
        rows = self.mapping["rows"][:5]
        self.assertEqual(
            [(row["point"]["type"], row["point"]["coordinate"], row["conversion"]) for row in rows],
            [("20", "0000", "celsius_to_kelvin"), ("73", "0000", "celsius_to_kelvin"),
             ("20", "0009", "percent_to_ratio"), ("20", "0018", "percent_to_ratio"),
             ("31", "0085", "positive_capacity")],
        )
        self.assertEqual(
            [row["association"] for row in rows],
            ["zones", "zones", "humidity_sensor_zone", "wired_remote_humidity_zone", "module_anchor"],
        )
        self.assertEqual([row["provenance"]["origin"] for row in rows],
                         ["OriginNativeObservation"] * 3 + ["OriginDeclared"] * 2)


NATIVE = {"interface_instance": "example", "unit": "8", "slot_index": "0", "display_label": "Zone A"}


class GreeResolutionTest(unittest.TestCase):
    """The key is (kind, parent, slot); native coordinates are evidence only."""

    def setUp(self):
        self.mapping = load(MAPPING)

    def declare(self, association="zones", **changes):
        declaration = {"kind": "resource.zone", "operator_slot": "living", "parent": None, "native": dict(NATIVE)}
        declaration.update(changes)
        return resolve_resource(self.mapping, association, declaration)

    def test_each_association_resolves_through_its_declared_slot(self):
        for association, kind in (
            ("zones", "resource.zone"),
            ("humidity_sensor_zone", "resource.zone"),
            ("wired_remote_humidity_zone", "resource.zone"),
            ("module_anchor", "resource.heat_generator"),
            ("equipment_anchor", "resource.terminal_unit"),
        ):
            with self.subTest(association=association):
                result = self.declare(association, kind=kind)
                self.assertEqual(result["key"], (kind, None, "living"))
                self.assertEqual(result["anchor_basis"], "operator_slot")
                self.assertEqual(result["system_membership"], "unknown")
                self.assertEqual(result["native_evidence"], NATIVE)

    def test_the_slot_alone_separates_resources_of_one_kind(self):
        # Catches a key built without the slot text.
        self.assertNotEqual(self.declare()["key"], self.declare(operator_slot="bedroom")["key"])
        self.assertEqual(self.declare()["key"], self.declare()["key"])

    def test_the_kind_alone_separates_equal_slot_text(self):
        # Catches a key built without the kind: one slot text can name a zone and a module.
        zone = self.declare()
        module = self.declare("module_anchor", kind="resource.heat_generator")
        self.assertNotEqual(zone["key"], module["key"])
        self.assertEqual(zone["key"][2], module["key"][2])

    def test_the_kind_must_match_the_association(self):
        # Catches a resolver that trusts the declaration's kind over the association.
        self.assertIsNone(self.declare("zones", kind="resource.heat_generator"))
        self.assertIsNone(self.declare("module_anchor", kind="resource.zone"))
        self.assertIsNone(self.declare("module_anchor"))
        self.assertIsNone(self.declare("unknown_association"))
        self.assertIsNone(self.declare(kind="resource.thermal_system"))

    def test_a_slot_that_cannot_be_encoded_supplies_no_resource(self):
        # Catches a lone surrogate raising instead of returning no resource.
        self.assertIsNone(self.declare(operator_slot=json.loads('"\\ud800"')))

    def test_a_declared_parent_supplies_no_resource(self):
        # Catches a resolver that accepts a system or circuit parent this gate does not publish.
        for parent in ("resource.thermal_system", "system-a", "", 0):
            with self.subTest(parent=parent):
                self.assertIsNone(self.declare(parent=parent))
                self.assertIsNone(self.declare("module_anchor", kind="resource.heat_generator", parent=parent))
                self.assertIsNone(self.declare("equipment_anchor", kind="resource.terminal_unit", parent=parent))

    def test_native_coordinates_never_enter_the_key(self):
        # Catches a key that includes the interface, unit coordinate, slot position or display label.
        baseline = self.declare()
        for field, value in (
            ("interface_instance", "other"), ("unit", "9"), ("slot_index", "3"), ("display_label", "Zone B"),
        ):
            with self.subTest(field=field):
                result = self.declare(native={**NATIVE, field: value})
                self.assertEqual(result["key"], baseline["key"])
                self.assertEqual(result["native_evidence"][field], value)

    def test_native_coordinates_alone_identify_nothing(self):
        # Catches a resolver that falls back to a coordinate, slot position or label.
        for field in NATIVE:
            with self.subTest(field=field):
                self.assertIsNone(self.declare(operator_slot=None, native={field: NATIVE[field]}))
        self.assertIsNone(self.declare(operator_slot=None, native=dict(NATIVE)))
        declaration = {"kind": "resource.zone", "native": dict(NATIVE)}
        self.assertIsNone(resolve_resource(self.mapping, "zones", declaration))

    def test_the_slot_follows_the_graph_text_limits(self):
        for name, slot in (
            ("empty", ""), ("too_long", "x" * 129), ("control", "a\nb"),
            ("not_nfc", "e\u0301"), ("not_text", 7),
        ):
            with self.subTest(name=name):
                self.assertIsNone(self.declare(operator_slot=slot))
        self.assertIsNotNone(self.declare(operator_slot="x" * 128))

    def test_two_humidity_sources_in_one_zone_share_the_resource_not_the_evidence(self):
        sensor = self.declare("humidity_sensor_zone", native={**NATIVE, "unit": "1"})
        remote = self.declare("wired_remote_humidity_zone", native={**NATIVE, "unit": "2"})
        self.assertEqual(sensor["key"], remote["key"])
        self.assertNotEqual(sensor["native_evidence"], remote["native_evidence"])


class GreeAirSupplyTest(unittest.TestCase):
    def setUp(self):
        self.mapping = load(MAPPING)
        self.zone = {"zone": "zone-a", "basis": "declared supply"}
        self.unit = {"anchor": "unit-a", "zones": [self.zone]}

    def resolve(self, unit, device_class="indoor"):
        return resolve_air_supply(self.mapping, unit, device_class)

    def test_explicit_declaration_uses_configured_resource_keys_and_evidence(self):
        self.assertEqual(self.resolve(self.unit), [{
            "definition": "thermal.relation.air_supply",
            "from": ("resource.terminal_unit", None, "unit-a"),
            "to": ("resource.zone", None, "zone-a"),
            "basis_class": "configuration",
            "basis": {"kind": "evidence.configuration.gree_zone", "declaration": "declared supply"},
        }])
        changed = {**self.zone, "basis": "updated declaration", "priority": 1, "setting_owner": True}
        link, = self.resolve({**self.unit, "zones": [changed]})
        self.assertEqual(link["basis"]["declaration"], "updated declaration")

    def test_edge_endpoints_vary_independently_and_equal_slots_keep_distinct_kinds(self):
        edge, = self.resolve(self.unit)
        other_unit, = self.resolve({**self.unit, "anchor": "unit-b",
                                    "zones": [{**self.zone, "priority": 1, "setting_owner": True}]})
        self.assertEqual(other_unit["from"], ("resource.terminal_unit", None, "unit-b"))
        self.assertEqual(other_unit["to"], edge["to"])
        equal_slot, = self.resolve({**self.unit, "zones": [{**self.zone, "zone": "unit-a"}]})
        self.assertEqual(equal_slot["from"], edge["from"])
        self.assertEqual(equal_slot["to"], ("resource.zone", None, "unit-a"))
        self.assertNotEqual(equal_slot["from"], equal_slot["to"])

    def test_missing_and_invalid_declarations_supply_no_edge(self):
        for unit in (
            None,
            {"anchor": "unit-a"},
            {"zones": [self.zone]},
            {**self.unit, "anchor": "invalid/anchor"},
            {**self.unit, "zones": None},
            {**self.unit, "zones": [None]},
            {**self.unit, "zones": [{"basis": "declared"}]},
            {**self.unit, "zones": [{**self.zone, "zone": "invalid/zone"}]},
            {**self.unit, "zones": [{"zone": "zone-a"}]},
            {**self.unit, "zones": [{**self.zone, "basis": ""}]},
            {**self.unit, "zones": [self.zone, {"zone": "zone-b"}]},
            {**self.unit, "zones": [self.zone, self.zone]},
        ):
            with self.subTest(unit=unit):
                self.assertEqual(self.resolve(unit), [])

    def test_only_a_decoded_indoor_unit_can_supply_an_edge(self):
        for device_class in (None, "outdoor", "hot_water", "water_tank"):
            with self.subTest(device_class=device_class):
                self.assertEqual(self.resolve(self.unit, device_class), [])

    def test_humidity_placement_can_resolve_the_same_zone_without_an_edge(self):
        link, = self.resolve(self.unit)
        for association in ("humidity_sensor_zone", "wired_remote_humidity_zone"):
            with self.subTest(association=association):
                humidity = {**self.zone, "priority": 1}
                unit = {"anchor": "unit-a", association: humidity}
                zone = resolve_resource(self.mapping, association, {
                    "kind": "resource.zone", "operator_slot": humidity["zone"],
                })
                self.assertEqual(zone["key"], link["to"])
                self.assertEqual(self.resolve(unit), [])

    def test_observations_and_selectors_cannot_fill_in_configuration(self):
        native = {
            "interface_instance": "example", "unit_coordinate": "8", "slot_position": 1,
            "display_label": "unit-a", "opaque_partition": "example",
            "module_state": "active", "temperature": "23",
        }
        self.assertEqual(self.resolve(native), [])
        self.assertEqual(self.resolve({**native, "anchor": "unit-a"}), [])
        self.assertEqual(self.resolve({**native, **self.unit}), self.resolve(self.unit))


FAULT_SET = {"raw": [1], "value": "1", "enumeration": "Error"}
FAULT_CLEAR = {"raw": [0], "value": "0", "enumeration": "Normal"}
FAULT_POINT = ("1e", "0000", "bit")


class GreeTerminalUnitFaultTest(unittest.TestCase):
    """The general indoor fault bit reaches the terminal unit alone."""

    def setUp(self):
        self.mapping = load(MAPPING)
        self.thermal = load(THERMAL)["catalog"]
        self.catalog = load(CATALOG)
        self.fields = validate_mapping(self.mapping, self.thermal, self.catalog)
        self.equipment = {
            "anchor": "unit-a", "interface_instance": "example", "unit": "08", "class": "indoor", "priority": 0,
        }

    def inputs(self, signal=FAULT_SET, family="data", unit="08", generation="2", **body):
        scope = {"interface_instance": "example", "family": family, "unit": unit, "receive_generation": generation}
        record = {
            "interface_instance": "example",
            "member": f"point.{family}.{unit}.1e.0000.bit",
            "receive_generation": generation,
            "body": {
                "device_class": "indoor", "unit": "", "received_at": "1000",
                "label_only": False, "validity": "good", **deepcopy(signal), **body,
            },
        }
        return record, scope

    def project(self, record, scope, equipment=None):
        return project_terminal_unit_fault(
            self.mapping, record, scope, self.equipment if equipment is None else equipment
        )

    def test_the_record_matches_the_native_dictionary_and_managed_factory_values(self):
        # The literals restate the native dictionary entry, the typed-point name and the
        # managed read table row, so a record edit alone cannot move the correspondence.
        entry = self.mapping["terminal_unit_fault"]
        self.assertEqual(entry["native_name"], "indoor_unit_fault")
        self.assertEqual(entry["dictionary_label"], "IDUTotalSta")
        self.assertEqual(entry["signal"], {"set": "Error", "clear": "Normal"})
        self.assertEqual(entry["point"], {
            "type": f"{0x1e:02x}", "coordinate": f"{0:04x}", "kind": "bit", "bit": 0,
            "width": 1, "unit": None, "device_class": "indoor",
        })
        self.assertEqual(entry["target"], {
            "fact": "thermal.status.terminal_unit_fault", "resource": "resource.terminal_unit",
            "dimension": "thermal.dimension.terminal_unit",
        })
        self.assertEqual(entry["symbols"], {
            "clear": "thermal.status.terminal_unit_fault.clear",
            "set": "thermal.status.terminal_unit_fault.present",
        })
        self.assertEqual(entry["association"], "equipment_anchor")
        self.assertEqual(entry["provenance"], {
            "origin": "OriginNativeObservation", "assertion": "AssertionObserved",
        })
        self.assertNotIn("certification", entry["provenance"])

    def test_the_pack_field_and_catalog_fact_state_the_same_two_symbols(self):
        field = self.fields["thermal.status.terminal_unit_fault"]
        self.assertEqual(field["kind"], "symbol")
        self.assertEqual(field["dimension"], "thermal.dimension.terminal_unit")
        self.assertEqual(field["symbols"], [
            "thermal.status.terminal_unit_fault.clear", "thermal.status.terminal_unit_fault.present",
        ])
        fact, = (
            element for element in self.catalog["elements"]
            if element["ref"]["id"] == "thermal.status.terminal_unit_fault" and element["element_kind"] == "fact"
        )
        self.assertEqual(fact["attributes"]["subject"]["kind"], "resource.terminal_unit")
        self.assertEqual(fact["attributes"]["value_kind"], "symbol")

    def test_set_and_clear_for_the_declared_indoor_unit(self):
        for family in ("data", "addressed_data"):
            for name, signal, symbol in (
                ("set", FAULT_SET, "present"), ("clear", FAULT_CLEAR, "clear"),
            ):
                with self.subTest(family=family, signal=name):
                    record, scope = self.inputs(signal, family)
                    result = self.project(record, scope)
                    token = f"thermal.status.terminal_unit_fault.{symbol}"
                    self.assertEqual(result["value"], token)
                    self.assertEqual(result["target"], {
                        "fact": "thermal.status.terminal_unit_fault",
                        "dimension": "thermal.dimension.terminal_unit",
                        "resource": "resource.terminal_unit", "symbol": token,
                    })
                    self.assertEqual(result["subject"], ("resource.terminal_unit", None, "unit-a"))
                    self.assertEqual(result["association"], "equipment_anchor")
                    self.assertEqual(result["provenance"], {
                        "origin": "OriginNativeObservation", "assertion": "AssertionObserved",
                    })
                    self.assertEqual(result["native_record"], record)
                    self.assertIsNot(result["native_record"]["body"], record["body"])

    def test_only_bit_zero_of_the_container_is_read(self):
        # Catches a decode that treats any non-zero container byte as a fault.
        record, scope = self.inputs(raw=[0xFE], value="0", enumeration="Normal")
        self.assertEqual(self.project(record, scope)["value"], "thermal.status.terminal_unit_fault.clear")
        record, scope = self.inputs(raw=[0xFF], value="1", enumeration="Error")
        self.assertEqual(self.project(record, scope)["value"], "thermal.status.terminal_unit_fault.present")
        # Catches a decoded value that the retained raw byte does not carry.
        for signal in (
            {"raw": [0xFE], "value": "1", "enumeration": "Error"},
            {"raw": [1], "value": "0", "enumeration": "Normal"},
        ):
            with self.subTest(signal=signal):
                record, scope = self.inputs(signal)
                self.assertIsNone(self.project(record, scope))

    def test_each_member_and_generation_component_must_match(self):
        # Fields: interface, family, unit, type, coordinate, kind, generation.
        # A production mutation that drops one comparison lets the matching case pass.
        record, scope = self.inputs()
        different = {
            "interface": {"interface_instance": "other"},
            "family": {"member": "point.addressed_data.08.1e.0000.bit"},
            "unit": {"member": "point.data.09.1e.0000.bit"},
            "type": {"member": "point.data.08.1d.0000.bit"},
            "coordinate": {"member": "point.data.08.1e.0001.bit"},
            "kind": {"member": "point.data.08.1e.0000.byte"},
            "generation": {"receive_generation": "1"},
        }
        for component, change in different.items():
            with self.subTest(component=component):
                self.assertIsNone(self.project({**record, **change}, scope))
        # Catches a missing family gate: record and scope agree, yet the family is not a data family.
        for family in ("container", "request", ""):
            with self.subTest(family=family):
                other, other_scope = self.inputs(family=family)
                self.assertIsNone(self.project(other, other_scope))
        record["receive_generation"] = scope["receive_generation"] = None
        self.assertIsNone(self.project(record, scope))

    def test_absent_stale_or_unusable_evidence_supplies_no_value(self):
        record, scope = self.inputs()
        cases = {
            "missing record": None,
            "missing value": {**record, "body": {k: v for k, v in record["body"].items() if k != "value"}},
            "missing label": {**record, "body": {k: v for k, v in record["body"].items() if k != "enumeration"}},
            "missing receipt": {**record, "body": {**record["body"], "received_at": ""}},
            "empty body": {**record, "body": {}},
            "no body": {k: v for k, v in record.items() if k != "body"},
            "wide raw": {**record, "body": {**record["body"], "raw": [1, 0]}},
            "empty raw": {**record, "body": {**record["body"], "raw": []}},
            "out of range raw": {**record, "body": {**record["body"], "raw": [256]}},
            "boolean raw": {**record, "body": {**record["body"], "raw": [True]}},
            "numeric decode": {**record, "body": {**record["body"], "value": "2"}},
            "boolean decode": {**record, "body": {**record["body"], "value": True}},
            "decode without sign": {**record, "body": {**record["body"], "value": "1/1"}},
            "wrong label": {**record, "body": {**record["body"], "enumeration": "Normal"}},
            "clear label on a set bit": {**record, "body": {**record["body"], "enumeration": "clear"}},
            "unit present": {**record, "body": {**record["body"], "unit": "℃"}},
            "conflict": {**record, "body": {**record["body"], "conflict": "synthetic"}},
            "label only": {**record, "body": {**record["body"], "label_only": True}},
        }
        for status in ("absent", "invalid", "conflict", "label_only", "stale", ""):
            cases[f"validity {status}"] = {**record, "body": {**record["body"], "validity": status}}
        for name, bad in cases.items():
            with self.subTest(name=name):
                before = deepcopy(bad)
                self.assertIsNone(self.project(bad, scope))
                self.assertEqual(bad, before)

    def test_wrong_or_unresolved_class_supplies_no_value(self):
        # Fields: the decoded class on the observation and the class of the configured unit.
        for device_class in ("outdoor", "hot_water", "water_tank", "unknown", "", None):
            with self.subTest(observation=device_class):
                record, scope = self.inputs(device_class=device_class)
                self.assertIsNone(self.project(record, scope))
            with self.subTest(configured=device_class):
                record, scope = self.inputs()
                self.assertIsNone(self.project(record, scope, {**self.equipment, "class": device_class}))
        record, scope = self.inputs()
        self.assertIsNone(self.project(record, scope, {k: v for k, v in self.equipment.items() if k != "class"}))

    def test_a_missing_or_invalid_equipment_anchor_supplies_no_value(self):
        record, scope = self.inputs()
        for name, equipment in (
            ("none", None),
            ("not a mapping", "unit-a"),
            ("empty", {}),
            ("class only", {"class": "indoor", "priority": 0}),
            ("empty anchor", {**self.equipment, "anchor": ""}),
            ("null anchor", {**self.equipment, "anchor": None}),
            ("numeric anchor", {**self.equipment, "anchor": 8}),
            ("separator", {**self.equipment, "anchor": "unit/a"}),
            ("leading dash", {**self.equipment, "anchor": "-unit"}),
            ("too long", {**self.equipment, "anchor": "x" * 129}),
        ):
            with self.subTest(name=name):
                self.assertIsNone(project_terminal_unit_fault(self.mapping, record, scope, equipment))
        # A unit coordinate or interface alone never stands for the anchor.
        native = {"class": "indoor", "priority": 0, "unit": "08", "interface_instance": "example"}
        self.assertIsNone(project_terminal_unit_fault(self.mapping, record, scope, native))

    def test_the_equipment_must_be_the_unit_that_reported(self):
        # Catches an observation from one unit reaching another unit's anchor.
        record, scope = self.inputs(unit="08")
        other = {**self.equipment, "anchor": "unit-b", "unit": "09"}
        self.assertIsNone(self.project(record, scope, other))
        other_record, other_scope = self.inputs(unit="09")
        self.assertIsNone(self.project(other_record, other_scope))
        self.assertEqual(self.project(other_record, other_scope, other)["subject"], ("resource.terminal_unit", None, "unit-b"))
        for unit in (None, "", 8, "8", "0x08"):
            with self.subTest(unit=unit):
                self.assertIsNone(self.project(record, scope, {**self.equipment, "unit": unit}))
        self.assertIsNone(self.project(record, scope, {k: v for k, v in self.equipment.items() if k != "unit"}))

    def test_the_equipment_must_be_on_the_interface_that_reported(self):
        # Catches interface A's observation reaching interface B's unit with the same coordinate.
        record, scope = self.inputs(unit="08")
        other = {**self.equipment, "anchor": "unit-b", "interface_instance": "other"}
        self.assertIsNone(self.project(record, scope, other))
        for interface in (None, "", 1):
            with self.subTest(interface=interface):
                self.assertIsNone(self.project(record, scope, {**self.equipment, "interface_instance": interface}))
        self.assertIsNone(
            self.project(record, scope, {k: v for k, v in self.equipment.items() if k != "interface_instance"})
        )
        other_record, other_scope = self.inputs(unit="08")
        other_record["interface_instance"] = other_scope["interface_instance"] = "other"
        self.assertEqual(self.project(other_record, other_scope, other)["subject"], ("resource.terminal_unit", None, "unit-b"))

    def test_a_malformed_family_or_boolean_generation_supplies_no_value(self):
        # Catches an unhashable family raising, and Boolean true standing for generation 1.
        record, scope = self.inputs()
        for family in (["data"], {"data": 1}, None, 1):
            with self.subTest(family=family):
                self.assertIsNone(self.project(record, {**scope, "family": family}))
        for observed, current in ((True, 1), (1, True), (True, True)):
            with self.subTest(observed=observed, current=current):
                bad = deepcopy(record)
                bad["receive_generation"] = observed
                self.assertIsNone(self.project(bad, {**scope, "receive_generation": current}))

    def test_a_blank_or_structured_generation_supplies_no_value(self):
        # Catches equal whitespace or object generations in the record and scope being accepted as current.
        record, scope = self.inputs()
        for generation in ("", " ", "\t\n", {}, {"n": 1}, [], [1], 1.5, None):
            with self.subTest(generation=generation):
                bad = deepcopy(record)
                bad["receive_generation"] = generation
                self.assertIsNone(self.project(bad, {**scope, "receive_generation": generation}))
        for generation in ("2", 2, 0):
            with self.subTest(generation=generation):
                good = deepcopy(record)
                good["receive_generation"] = generation
                self.assertIsNotNone(self.project(good, {**scope, "receive_generation": generation}))

    def test_an_unavailable_current_scope_supplies_no_value(self):
        # Catches an AttributeError when the current scope is absent or not an object.
        record, _ = self.inputs()
        for scope in (None, [], "scope", 1):
            with self.subTest(scope=scope):
                self.assertIsNone(self.project(record, scope))

    def test_an_unresolved_reporting_unit_supplies_no_value(self):
        # Catches None == None between the scope and an equipment declaration without a unit.
        record, scope = self.inputs()
        scope["unit"] = None
        record["member"] = "point.data.None.1e.0000.bit"
        undeclared = {k: v for k, v in self.equipment.items() if k != "unit"}
        for name, equipment in (
            ("no unit", undeclared), ("null unit", {**self.equipment, "unit": None}),
            ("empty unit", {**self.equipment, "unit": ""}),
        ):
            with self.subTest(name=name):
                self.assertIsNone(self.project(record, scope, equipment))
        scope["unit"] = ""
        record["member"] = "point.data..1e.0000.bit"
        self.assertIsNone(self.project(record, scope, {**self.equipment, "unit": ""}))

    def test_the_unit_coordinate_is_two_lowercase_hex_digits_in_the_seven_bit_range(self):
        # Catches a unit grammar broader than [0-7][0-9a-f], or one that normalises a malformed
        # string, when the record, scope and equipment all repeat the same string.
        for family in ("data", "addressed_data"):
            for unit in ("00", "08", "09", "1f", "7f"):
                with self.subTest(family=family, unit=unit):
                    record, scope = self.inputs(family=family, unit=unit)
                    result = self.project(record, scope, {**self.equipment, "unit": unit})
                    self.assertEqual(result["value"], "thermal.status.terminal_unit_fault.present")
            for unit in (
                "80", "ff", "7F", "0A", "1F", "8", "0", "008", "0x08", "+8", "-1", "not-an-address",
                "8.9", "08 ", " 08", "0 8", "08\n", "", " ", "\t", "０８", "٠٨", "unit-a", "g0",
            ):
                with self.subTest(family=family, unit=unit):
                    record, scope = self.inputs(family=family, unit=unit)
                    self.assertIsNone(self.project(record, scope, {**self.equipment, "unit": unit}))

    def test_a_blank_receipt_timestamp_supplies_no_value(self):
        record, scope = self.inputs()
        for received_at in (" ", "\t", " \n"):
            with self.subTest(received_at=received_at):
                self.assertIsNone(self.project({**record, "body": {**record["body"], "received_at": received_at}}, scope))

    def test_a_record_that_is_not_an_object_supplies_no_value(self):
        _, scope = self.inputs()
        for record in ([], ["x"], "record", 1, True):
            with self.subTest(record=record):
                self.assertIsNone(self.project(record, scope))

    def test_an_incomplete_scope_supplies_no_value(self):
        # Catches a scope without a component raising instead of withholding.
        record, scope = self.inputs()
        for key in ("interface_instance", "family", "unit", "receive_generation"):
            with self.subTest(missing=key):
                self.assertIsNone(self.project(record, {k: v for k, v in scope.items() if k != key}))

    def test_a_missing_source_priority_supplies_no_value(self):
        record, scope = self.inputs()
        for priority in (None, "0", 0.0, True):
            with self.subTest(priority=priority):
                self.assertIsNone(self.project(record, scope, {**self.equipment, "priority": priority}))
        self.assertIsNone(self.project(record, scope, {k: v for k, v in self.equipment.items() if k != "priority"}))
        self.assertIsNotNone(self.project(record, scope, {**self.equipment, "priority": 3}))

    def test_the_declared_source_priority_stays_with_the_projected_value(self):
        # Catches a projection that drops the priority the page requires callers to retain.
        record, scope = self.inputs()
        seen = {
            priority: self.project(record, scope, {**self.equipment, "priority": priority})
            for priority in (0, 3)
        }
        self.assertEqual(seen[0]["source_priority"], 0)
        self.assertEqual(seen[3]["source_priority"], 3)
        self.assertNotEqual(seen[0], seen[3])

    def test_a_missing_interface_instance_supplies_no_value(self):
        # Catches two absent interfaces matching each other as the current interface.
        record, scope = self.inputs()
        for interface in (None, "", 1, True):
            with self.subTest(interface=interface):
                self.assertIsNone(self.project({**record, "interface_instance": interface}, {**scope, "interface_instance": interface}))
        no_interface = {k: v for k, v in record.items() if k != "interface_instance"}
        self.assertIsNone(self.project(no_interface, {**scope, "interface_instance": None}))

    def test_a_receipt_must_be_a_nonempty_text(self):
        # Catches a Boolean or numeric stand-in for the receipt timestamp.
        record, scope = self.inputs()
        for received_at in (True, 1, 1000, ["1000"], {}, None):
            with self.subTest(received_at=received_at):
                self.assertIsNone(self.project({**record, "body": {**record["body"], "received_at": received_at}}, scope))

    def test_a_body_that_is_not_a_mapping_supplies_no_value(self):
        record, scope = self.inputs()
        for body in ([1], ["x"], "text", 1, True):
            with self.subTest(body=body):
                self.assertIsNone(self.project({**record, "body": body}, scope))

    def test_the_anchor_alone_names_the_subject(self):
        # Catches a subject built from the unit coordinate, the interface or the class.
        record, scope = self.inputs()
        base = self.project(record, scope)
        other_unit_record, other_unit_scope = self.inputs(unit="09")
        self.assertEqual(
            self.project(other_unit_record, other_unit_scope, {**self.equipment, "unit": "09"})["subject"],
            base["subject"],
        )
        other = self.project(record, scope, {**self.equipment, "anchor": "unit-b"})
        self.assertEqual(other["subject"], ("resource.terminal_unit", None, "unit-b"))
        self.assertNotEqual(other["subject"], base["subject"])
        same_text = self.project(record, scope, {**self.equipment, "anchor": "living"})
        zone = resolve_resource(self.mapping, "zones", {"kind": "resource.zone", "operator_slot": "living"})
        self.assertNotEqual(same_text["subject"], zone["key"])

    def test_other_error_flags_do_not_supply_this_value(self):
        # Each system fault flag carries its own coordinate; none is read as the indoor fault.
        for name, member in (
            ("system_fault_with_shutdown", "point.data.08.1e.0051.bit"),
            ("system_fault_without_shutdown", "point.data.08.1e.0052.bit"),
            ("system_fault_unrecoverable", "point.data.08.1d.0073.bit"),
            ("system_fault_recoverable", "point.data.08.1d.0074.bit"),
        ):
            with self.subTest(name=name):
                record, scope = self.inputs()
                record["member"] = member
                self.assertIsNone(self.project(record, scope))
        record, scope = self.inputs(FAULT_CLEAR)
        self.assertEqual(self.project(record, scope)["value"], "thermal.status.terminal_unit_fault.clear")

    def test_the_value_stays_on_the_terminal_unit_and_makes_no_zone_or_system_fact(self):
        record, scope = self.inputs()
        result = self.project(record, scope)
        self.assertEqual(result["target"]["resource"], "resource.terminal_unit")
        self.assertNotEqual(result["target"]["fact"], "thermal.status.fault")
        self.assertNotEqual(result["target"]["fact"], "thermal.status.heat_generator_fault")
        self.assertEqual(result["subject"][0], "resource.terminal_unit")
        self.assertEqual(self.mapping["terminal_unit_fault"]["association"], "equipment_anchor")
        # The fault supplies neither an air-supply edge nor a zone.
        self.assertEqual(resolve_air_supply(self.mapping, {"anchor": "unit-a"}, "indoor"), [])
        link, = resolve_air_supply(self.mapping, {"anchor": "unit-a", "zones": [{"zone": "zone-a", "basis": "x"}]}, "indoor")
        self.assertEqual(link["from"], result["subject"])
        self.assertNotEqual(link["to"], result["subject"])

    def test_the_earlier_correspondences_and_relations_are_unchanged(self):
        self.assertEqual(len(self.mapping["rows"]), 18)
        self.assertEqual(
            [row["point"]["type"] + ":" + row["point"]["coordinate"] for row in self.mapping["rows"][:5]],
            ["20:0000", "73:0000", "20:0009", "20:0018", "31:0085"],
        )
        self.assertNotIn(FAULT_POINT, {
            (row["point"]["type"], row["point"]["coordinate"], row["point"]["kind"]) for row in self.mapping["rows"]
        })
        self.assertEqual(self.mapping["graph"], GRAPH)
        self.assertEqual(self.mapping["identity"], IDENTITY)
        self.assertEqual(self.mapping["status"], "partial_read_only")

    def rejected(self, mapping, pattern, catalog=None):
        with self.assertRaisesRegex(ValueError, pattern):
            validate_mapping(mapping, self.thermal, self.catalog if catalog is None else catalog)

    def test_every_member_of_the_record_is_checked(self):
        # Each case changes one member; the validator must reject it.
        cases = {
            "native_name": "outdoor_unit_fault",
            "dictionary_label": "SysTotalSta",
            "point.type": "1d",
            "point.coordinate": "0051",
            "point.kind": "byte",
            "point.bit": 1,
            "point.width": 2,
            "point.unit": "%",
            "point.device_class": "outdoor",
            "signal.set": "Normal",
            "signal.clear": "Error",
            "association": "zones",
            "target.fact": "thermal.status.fault",
            "target.resource": "resource.zone",
            "target.dimension": "thermal.dimension.zone",
            "conversion": "positive_capacity",
            "symbols.set": "thermal.status.terminal_unit_fault.clear",
            "symbols.clear": "thermal.status.terminal_unit_fault.present",
            "provenance.origin": "OriginDeclared",
            "provenance.assertion": "AssertionInferred",
            "provenance.certification": {"owner": "driver.canbusreg"},
            "never_derived_from": [],
            "never_targets": ["resource.thermal_system"],
        }
        for path, value in cases.items():
            with self.subTest(path=path):
                mapping = deepcopy(self.mapping)
                edit(mapping, f"terminal_unit_fault.{path}", value)
                self.rejected(mapping, "terminal_unit_fault: differs")
        # A number never stands for a boolean-like member or the bit position.
        mapping = deepcopy(self.mapping)
        edit(mapping, "terminal_unit_fault.point.bit", False)
        self.rejected(mapping, "terminal_unit_fault: differs")
        mapping = deepcopy(self.mapping)
        mapping["terminal_unit_fault"]["aggregate"] = "system"
        self.rejected(mapping, "terminal_unit_fault: differs")
        mapping = deepcopy(self.mapping)
        del mapping["terminal_unit_fault"]
        self.rejected(mapping, "terminal_unit_fault: differs")

    def test_the_forbidden_sources_and_targets_stay_listed(self):
        entry = self.mapping["terminal_unit_fault"]
        self.assertEqual(set(entry["never_derived_from"]), {
            "system_fault_with_shutdown", "system_fault_without_shutdown",
            "system_fault_unrecoverable", "system_fault_recoverable", "other_bits_of_the_container",
        })
        self.assertEqual(set(entry["never_targets"]), {
            "resource.zone", "thermal.status.fault", "thermal.status.heat_generator_fault",
        })

    def test_the_pack_and_catalog_must_admit_the_fault_target(self):
        for member in ("thermal.status.terminal_unit_fault", "thermal.dimension.terminal_unit"):
            with self.subTest(member=member):
                catalog = {**self.catalog, "elements": [
                    entry for entry in self.catalog["elements"] if entry["ref"]["id"] != member
                ]}
                with self.assertRaises(ValueError):
                    validate_mapping(self.mapping, self.thermal, catalog)
        thermal = deepcopy(self.thermal)
        thermal["definitions"]["fields"] = [
            field for field in thermal["definitions"]["fields"] if field["id"] != "thermal.status.terminal_unit_fault"
        ]
        with self.assertRaisesRegex(ValueError, "unknown thermal target"):
            validate_mapping(self.mapping, thermal, self.catalog)

    def test_the_pack_field_must_keep_its_dimension_kind_and_symbols(self):
        for name, change in (
            ("dimension", {"dimension": "thermal.dimension.system"}),
            ("kind", {"kind": "quantity"}),
            ("symbols", {"symbols": ["thermal.status.terminal_unit_fault.present"]}),
            ("swapped symbol", {"symbols": [
                "thermal.status.terminal_unit_fault.clear", "thermal.status.terminal_unit_fault.alarm",
            ]}),
        ):
            with self.subTest(name=name):
                thermal = deepcopy(self.thermal)
                for field in thermal["definitions"]["fields"]:
                    if field["id"] == "thermal.status.terminal_unit_fault":
                        field.update(change)
                with self.assertRaisesRegex(ValueError, "target subject, dimension or symbol mismatch"):
                    validate_mapping(self.mapping, thermal, self.catalog)

    def test_the_catalog_fact_must_keep_its_subject(self):
        for path, value in (
            ("attributes.subject.kind", "resource.zone"),
            ("attributes.subject.status", "unresolved"),
            ("attributes.value_kind", "quantity"),
        ):
            with self.subTest(path=path):
                catalog = deepcopy(self.catalog)
                for element in catalog["elements"]:
                    if element["ref"]["id"] == "thermal.status.terminal_unit_fault" and element["element_kind"] == "fact":
                        edit(element, path, value)
                with self.assertRaises(ValueError):
                    validate_mapping(self.mapping, self.thermal, catalog)

    def test_the_catalog_resource_must_keep_its_core_owner(self):
        # Catches a resource kind re-owned by the thermal pack.
        catalog = deepcopy(self.catalog)
        for element in catalog["elements"]:
            if element["ref"]["id"] == "resource.terminal_unit" and element["element_kind"] == "resource_kind":
                edit(element, "ref.owner", {
                    "kind": "pack", "pack": {"id": "helianthus.pack.thermal", "version": "1.0.0"},
                })
        with self.assertRaises(ValueError):
            validate_mapping(self.mapping, self.thermal, catalog)

    def test_the_fault_point_cannot_repeat_an_earlier_point(self):
        mapping = deepcopy(self.mapping)
        mapping["rows"][0]["point"].update(type="1e", coordinate="0000", kind="bit")
        self.rejected(mapping, "duplicate point")

    def test_the_page_names_the_point_the_signal_and_dated_sources(self):
        page = MAPPING.with_suffix(".md").read_text(encoding="utf-8")
        _, _, section = page.partition("## Terminal-unit fault")
        section = section.partition("\n## ")[0]
        for text in (
            "`indoor_unit_fault`", "`IDUTotalSta`", "`1e:00` bit 0", "`thermal.status.terminal_unit_fault`",
            "`thermal.status.terminal_unit_fault.present`", "`thermal.status.terminal_unit_fault.clear`",
            "`equipment_anchor`", "`Error`", "`Normal`",
        ):
            with self.subTest(text=text):
                self.assertIn(text, section)
        self.assertRegex(page, r"helianthus-docs-canbus/pull/96\)")
        self.assertRegex(page, r"2026-12-15\s+merge at 02:56:43 UTC")
        self.assertRegex(page, r"helianthus-canbusreg/pull/306\)")
        # The terminal-unit driver reference is its own line, apart from the air-supply one.
        driver = [
            part for part in page.split("\n- ")
            if part.startswith("Terminal-unit fault in the managed driver.")
        ]
        self.assertEqual(len(driver), 1)
        for text in (
            "driver/rows/gree/read.go", "driver/rows/gree/testdata/reads.json",
            "driver/can_factory_gree_instance.go", "helianthus-canbusreg/pull/306)",
        ):
            with self.subTest(driver_reference=text):
                self.assertIn(text, driver[0])
        self.assertNotRegex(page, r"\b[0-9a-f]{40}\b")
        self.assertNotRegex(page, r"#L[0-9]+")


def _fact(name):
    return f"thermal.{name}"


class GreeManagedReadRowTest(unittest.TestCase):
    """The rows beyond the first five: their record entries, page rows and conditions."""

    def setUp(self):
        self.mapping = load(MAPPING)
        self.thermal = load(THERMAL)["catalog"]
        self.catalog = load(CATALOG)
        self.page = MAPPING.with_suffix(".md").read_text(encoding="utf-8")
        self.fields = validate_mapping(self.mapping, self.thermal, self.catalog)

    def row(self, point):
        kind, coordinate = point.split(":")
        found, = (
            row for row in self.mapping["rows"]
            if row["point"]["type"] == kind and row["point"]["coordinate"] == "00" + coordinate
        )
        return found

    def record(self, point, value, unit="09", raw=None, **body):
        row_point = self.row(point)["point"] if point != "1f:00" else {
            "type": "1f", "coordinate": "0000", "kind": "bit", "bit": 0, "width": 1, "unit": None,
            "device_class": "indoor",
        }
        if row_point["kind"] == "bit":
            raw = [int(value) << row_point["bit"]] if raw is None else raw
        elif raw is None:
            raw = [int(value) % 256, int(value) // 256][:row_point["width"]]
        scope = {"interface_instance": "example", "family": "data", "unit": unit, "receive_generation": "2"}
        member = "point.data.{}.{}.{}.{}".format(
            unit, row_point["type"], row_point["coordinate"], row_point["kind"])
        return {
            "interface_instance": "example", "member": member, "receive_generation": "2",
            "body": {
                "device_class": row_point["device_class"], "raw": raw, "value": str(value),
                "unit": row_point["unit"] or "", "enumeration": "synthetic", "received_at": "1000",
                "label_only": False, "validity": "good", **body,
            },
        }, scope

    def evaluate(self, point, value, companions=None, unit="09", **body):
        record, scope = self.record(point, value, unit=unit, **body)
        row = self.row(point)
        placement = {row["association"]: {"subject": "subject", "basis": "declared", "priority": 1}}
        return project(row, record, scope, placement, self.fields[row["target"]["fact"]], companions)

    def value(self, *args, **kwargs):
        result = self.evaluate(*args, **kwargs)
        return None if result is None else result["value"]

    def test_quantities_keep_exact_values_and_pack_bounds(self):
        for point, unit, native, expected in (
            ("31:91", "09", 2467, 2467000),
            ("31:93", "09", 345, 345000),
            ("20:50", "08", -5, Fraction("268.15")),
            ("20:51", "08", 48, Fraction("321.15")),
            ("20:52", "08", -11, Fraction("262.15")),
            ("20:69", "0b", 39, Fraction("312.15")),
            ("20:6a", "09", 0, Fraction("273.15")),
        ):
            with self.subTest(point=point):
                self.assertEqual(self.value(point, native, unit=unit, raw=[1, 0][:self.row(point)["point"]["width"]]), expected)
        self.assertIsNone(self.value("20:6a", -101, raw=[0]))
        self.assertIsNone(self.value("31:91", 100001, raw=[1, 0]))

    def test_system_points_come_from_the_master_outdoor_unit_alone(self):
        for point in ("21:51", "1f:51", "1e:51", "20:50", "20:51", "20:52"):
            with self.subTest(point=point):
                self.assertIsNotNone(self.value(point, 1, unit="08"))
                self.assertIsNone(self.value(point, 1, unit="09"))

    def test_enumerations_and_flags_select_only_the_row_symbols(self):
        cases = (
            ("21:51", "08", "mode.system", {0: None, 1: "off", 2: "cool", 3: "dry", 4: "fan_only", 5: "heat", 6: None}),
            ("1f:51", "08", "status.operation", {0: "idle", 1: "active"}),
            ("1f:04", "09", "status.terminal_unit_operation", {0: "idle", 1: "active"}),
        )
        for point, unit, fact, values in cases:
            for native, symbol in values.items():
                with self.subTest(point=point, native=native):
                    expected = None if symbol is None else f"thermal.{fact}.{symbol}"
                    self.assertEqual(self.value(point, native, unit=unit), expected)
            with self.subTest(point=point, missing="label"):
                self.assertIsNone(self.value(point, 1, unit=unit, enumeration=""))

    def test_a_bit_row_reads_its_own_bit(self):
        for point in ("1f:04", "1f:51"):
            bit = self.row(point)["point"]["bit"]
            with self.subTest(point=point):
                self.assertIsNone(self.value(point, 1, unit="08", raw=[0xFF ^ (1 << bit)]))

    def test_terminal_mode_needs_the_power_state_of_the_same_unit_and_generation(self):
        on, scope = self.record("1f:00", 1)
        off, _ = self.record("1f:00", 0)
        for native, symbol in ((1, "cool"), (2, "dry"), (3, "fan_only"), (4, "heat"), (0, None), (5, None)):
            with self.subTest(native=native):
                expected = None if symbol is None else f"thermal.mode.terminal_unit.{symbol}"
                self.assertEqual(self.value("21:00", native, {"indoor_power_state": on}), expected)
                self.assertEqual(self.value("21:00", native, {"indoor_power_state": off}),
                                 "thermal.mode.terminal_unit.off")
        for name, other in (
            ("absent", None),
            ("interface", {**on, "interface_instance": "other"}),
            ("family", {**on, "member": on["member"].replace(".data.", ".addressed_data.")}),
            ("unit", {**on, "member": on["member"].replace(".09.", ".0a.")}),
            ("type", {**on, "member": on["member"].replace(".1f.", ".1e.")}),
            ("coordinate", {**on, "member": on["member"].replace(".0000.", ".0004.")}),
            ("kind", {**on, "member": on["member"].replace(".bit", ".byte")}),
            ("generation", {**on, "receive_generation": "1"}),
            ("stale", {**on, "body": {**on["body"], "validity": "stale"}}),
        ):
            with self.subTest(companion=name):
                self.assertIsNone(self.value("21:00", 1, {"indoor_power_state": other}))

    def test_overall_faults_need_the_non_halt_flag_only_while_clear(self):
        for point, unit, fact, flag_coordinate, bit in (
            ("1e:51", "08", "thermal.status.fault", "0052", 2),
            ("1e:8a", "09", "thermal.status.heat_generator_fault", "008b", 3),
        ):
            record, _ = self.record(point, 0, unit=unit)

            def flag(value):
                return {
                    **record,
                    "member": f"point.data.{unit}.1e.{flag_coordinate}.bit",
                    "body": {**record["body"], "raw": [value << bit], "value": str(value)},
                }

            with self.subTest(point=point):
                self.assertEqual(self.value(point, 1, unit=unit), f"{fact}.present")
                self.assertIsNone(self.value(point, 0, unit=unit))
                self.assertEqual(self.value(point, 0, {"non_halt_flag": flag(1)}, unit=unit), f"{fact}.present")
                self.assertEqual(self.value(point, 0, {"non_halt_flag": flag(0)}, unit=unit), f"{fact}.clear")
                stale = {**flag(0), "receive_generation": "1"}
                self.assertIsNone(self.value(point, 0, {"non_halt_flag": stale}, unit=unit))
                wrong = {**flag(0), "member": record["member"]}
                self.assertIsNone(self.value(point, 0, {"non_halt_flag": wrong}, unit=unit))
    def rejected(self, mapping, pattern=""):
        with self.assertRaisesRegex(ValueError, pattern):
            validate_mapping(mapping, self.thermal, self.catalog)

    def test_every_part_of_each_point_key_is_checked(self):
        for index, row in enumerate(self.mapping["rows"]):
            for member, value in (
                ("type", "7f"),
                ("coordinate", "00fe"),
                ("kind", "bit" if row["point"]["kind"] == "byte" else "byte"),
            ):
                with self.subTest(index=index, member=member):
                    mapping = deepcopy(self.mapping)
                    mapping["rows"][index]["point"][member] = value
                    self.rejected(mapping)

    def test_a_missing_extra_or_repeated_row_is_rejected(self):
        for index in range(len(self.mapping["rows"])):
            with self.subTest(index=index):
                mapping = deepcopy(self.mapping)
                del mapping["rows"][index]
                self.rejected(mapping, "not one entry for each managed read row")
        extra = deepcopy(self.mapping)
        extra["rows"].append(deepcopy(extra["rows"][0]))
        self.rejected(extra, "duplicate point")

    def test_each_stated_part_of_a_new_row_is_checked(self):
        for point, path, value in (
            ("21:00", "point.device_class", "outdoor"),
            ("21:00", "symbols", {"1": "thermal.mode.terminal_unit.heat"}),
            ("21:00", "requires", []),
            ("21:00", "power_off_symbol", "thermal.mode.terminal_unit.cool"),
            ("21:51", "symbols.2", "thermal.mode.system.heat"),
            ("21:51", "requires", []),
            ("1e:51", "requires", ["master_outdoor_unit"]),
            ("1e:8a", "point.bit", 3),
            ("31:91", "conversion", "percent_to_ratio"),
            ("31:91", "target.fact", "thermal.measurement.refrigerant_low_side_pressure"),
            ("20:50", "target.resource", "resource.refrigerant_circuit"),
            ("20:69", "requires", ["master_outdoor_unit"]),
        ):
            with self.subTest(point=point, path=path):
                mapping = deepcopy(self.mapping)
                index = mapping["rows"].index(self.row(point))
                edit(mapping, f"rows.{index}.{path}", value)
                self.rejected(mapping)

    def test_points_without_a_fact_are_exact(self):
        self.assertEqual(len(self.mapping["points_without_fact"]), 17)
        for member, value in (("type", "7f"), ("coordinate", "00fe"), ("kind", "bit"), ("reason", "other")):
            for index in range(len(self.mapping["points_without_fact"])):
                with self.subTest(index=index, member=member):
                    mapping = deepcopy(self.mapping)
                    mapping["points_without_fact"][index][member] = value
                    self.rejected(mapping, "points_without_fact")
        mapping = deepcopy(self.mapping)
        mapping["points_without_fact"].pop()
        self.rejected(mapping, "points_without_fact")
        mapping = deepcopy(self.mapping)
        mapping["other_points_reason"] = "unsupported"
        self.rejected(mapping, "other_points_reason")

    def test_the_page_states_exactly_the_record_rows(self):
        validate_page(self.mapping, self.page)
        tables = page_rows(self.mapping)
        self.assertEqual([len(tables["## Read rows"]), len(tables["## Points without a fact"])], [19, 17])
        for heading, lines in tables.items():
            for line in lines:
                for name, page in (
                    ("removed", self.page.replace(line + "\n", "", 1)),
                    ("repeated", self.page.replace(line, line + "\n" + line, 1)),
                    ("changed", self.page.replace(line, line.replace(" |", " x |", 1), 1)),
                ):
                    with self.subTest(heading=heading, line=line, change=name):
                        with self.assertRaisesRegex(ValueError, "page: "):
                            validate_page(self.mapping, page)
            with self.subTest(heading=heading, change="heading"):
                with self.assertRaisesRegex(ValueError, "page: "):
                    validate_page(self.mapping, self.page.replace(heading, "## Other", 1))


if __name__ == "__main__":
    unittest.main()
