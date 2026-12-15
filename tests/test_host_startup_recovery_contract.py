"""Guard the documented startup recovery rules pending SemReg implementation."""

import unittest
from pathlib import Path

DOCUMENT = Path(__file__).resolve().parents[1] / "api/v1/driver-contract.md"
HEADING = "\n### 2.3 Scoped application recovery before host startup\n"
NEXT_HEADING = "\n## 3. Qualification\n"
BASELINE = "https://github.com/Project-Helianthus/helianthus-semreg/pull/325"

# Each rule pairs required contract text with a regression the guard must reject.
RULES = (
    (
        "startup order",
        "installation steps first, then invokes the hook once before admission or any "
        "lifecycle executor call.",
        "installation steps first, then invokes the hook after admission.",
    ),
    (
        "empty and populated recovery",
        "Both recovery paths invoke the application hook",
        "Only the populated recovery path invokes the application hook",
    ),
    (
        "exact reference",
        "using both its `Driver` kind and its `Instance` key.",
        "using either its `Driver` kind or its `Instance` key.",
    ),
    (
        "empty or partly unknown scope",
        "An empty list or a list containing any reference outside the active plan",
        "Only a nonempty list containing exclusively unknown references",
    ),
    (
        "whole-plan withholding",
        "The host withholds the entire active plan in that case",
        "The host withholds only the matching instances in that case",
    ),
    (
        "empty plan surfaces error",
        "If the plan is empty, the host still surfaces the error.",
        "If the plan is empty, the host suppresses the error.",
    ),
    (
        "successful hook preserves native failure",
        "On success the host ignores the returned references and retains any native failure.",
        "On success the host discards any native failure.",
    ),
    (
        "combined scope and causes",
        "one `life.RestoreError` with the union of the affected instance IDs "
        "and keeps all underlying causes in its error chain.",
        "separate `life.RestoreError` wrappers for the native and application scopes.",
    ),
)


def recovery_section(text):
    _, heading, remainder = text.partition(HEADING)
    body, next_heading, _ = remainder.partition(NEXT_HEADING)
    return " ".join(body.split()) if heading and next_heading else ""


def missing_rules(body):
    return [name for name, required, _ in RULES if required not in body]


class HostStartupRecoveryContract(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.text = DOCUMENT.read_text(encoding="utf-8")
        cls.body = recovery_section(cls.text)

    def test_recovery_rules_are_present(self):
        self.assertEqual(missing_rules(self.body), [])

    def test_baseline_identifies_merged_semreg_pr(self):
        self.assertIn(f"]({BASELINE})", self.body)
        self.assertNotIn("helianthus-semreg/blob/main/", self.body)

    def test_missing_recovery_section_is_rejected(self):
        before, _, remainder = self.text.partition(HEADING)
        _, _, after = remainder.partition(NEXT_HEADING)
        without_section = before + NEXT_HEADING + after
        self.assertEqual(missing_rules(recovery_section(without_section)),
                         [name for name, _, _ in RULES])

    def test_reversed_recovery_rules_are_rejected(self):
        for name, required, reversed_rule in RULES:
            with self.subTest(rule=name):
                self.assertIn(required, self.body)
                mutated = self.body.replace(required, reversed_rule)
                self.assertEqual(missing_rules(mutated), [name])


if __name__ == "__main__":
    unittest.main()
