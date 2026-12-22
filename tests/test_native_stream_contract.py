"""Focused guard for the native event stream contract (driver contract 8.4).

These checks pin the machine-significant rules of the section so a later edit
cannot remove or reverse them, and include negative cases that must be rejected.
"""

import re
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from check_document_status import status  # noqa: E402

DOCUMENT = ROOT / "api/v1/driver-contract.md"
HEADING = "### 8.4 Native event streams"


def normalize(text):
    return re.sub(r"\s+", " ", text)


def section(text):
    start = text.index(HEADING)
    end = text.index("\n## 9. ", start)
    return normalize(text[start:end])


# Rule name -> (required statement, reversed statement that must be rejected).
RULES = {
    "published owner evidence": (
        "[SemReg pull request #335]"
        "(https://github.com/Project-Helianthus/helianthus-semreg/pull/335) "
        "(merged 2026-12-22)",
        "an unpublished SemReg revision"),
    "callback signature": (
        "type NativeStream func(ctx context.Context, input []byte, "
        "emit func(event []byte)) error",
        "type NativeStream func(ctx context.Context) error"),
    "optional port": (
        "type StreamingNativeRegistry interface { NativeRegistry "
        "Stream(NodeRef, MethodSpec, NativeStream) error }",
        "type NativeRegistry interface { "
        "Stream(NodeRef, MethodSpec, NativeStream) error }"),
    "stream key": (
        "<node path>/streams/native/<key>", "<node path>/streams/sem/<key>"),
    "stream verbs": (
        "| Stream | `describe`, `subscribe` |",
        "| Stream | `describe`, `read` |"),
    "subscribe names": (
        "`<namespace>_subscribe` in GraphQL, and `<namespace>_v1_describe` "
        "and `<namespace>_v1_subscribe` in MCP",
        "`tree_subscribe` in GraphQL and `tree_v1_subscribe` in MCP"),
    "no tree subscribe": (
        "There is no `tree_subscribe` or `tree_v1_subscribe` name",
        "There is a `tree_subscribe` and a `tree_v1_subscribe` name"),
    "call per subscription and generation": (
        "one `NativeStream` call for each subscription and generation",
        "one `NativeStream` call for each stream"),
    "emit never waits": (
        "`emit` never waits for the subscriber",
        "`emit` waits for the subscriber"),
    "slow subscriber loses nothing": (
        "none is dropped or coalesced for being slow",
        "events are dropped or coalesced for being slow"),
    "cancellation": (
        "| The caller's context ends | Delivery stops and the callbacks' "
        "contexts end. | The context's error. |",
        "| The caller's context ends | Delivery continues. | No return yet. |"),
    "replacement with the same schema": (
        "Its callback continues the subscription, without waiting for the old "
        "callback to return. The old callback adds no more events.",
        "Its callback starts after the old callback returns."),
    "replacement with another schema": (
        "Its callback is not called for this subscription. The events already "
        "held are delivered, then it ends.",
        "Its callback continues this subscription."),
    "error join": (
        "the error of the newest callback it started is joined to the "
        "context's error or the schema-change error",
        "callback errors are discarded"),
    "callback context end is not an error": (
        "plain or wrapped, is not added", "plain or wrapped, is added"),
}


def failures(body):
    return [name for name, (rule, _) in RULES.items() if rule not in body]


class NativeStreamContract(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.body = section(DOCUMENT.read_text(encoding="utf-8"))

    def test_every_rule_is_present(self):
        self.assertEqual(failures(self.body), [])

    def test_negative_reversed_rules_are_rejected(self):
        for name, (rule, reversed_rule) in RULES.items():
            with self.subTest(rule=name):
                self.assertIn(rule, self.body)
                mutated = self.body.replace(rule, reversed_rule)
                self.assertIn(name, failures(mutated))

    def test_negative_missing_section_is_rejected(self):
        self.assertEqual(failures(""), list(RULES))

    def test_change_record_declares_a_status(self):
        for path in ROOT.glob("changelog.d/*-native-streams.md"):
            with self.subTest(path=path.name):
                self.assertIsNotNone(status(path.read_text(encoding="utf-8")))


if __name__ == "__main__":
    unittest.main()
