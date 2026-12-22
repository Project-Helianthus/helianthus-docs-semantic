#!/usr/bin/env python3
"""The tests that scripts/check_docs.sh runs beside the others still count.

The real script runs in a scratch tree with a stand-in python3 and git, so no
repository test runs here and a chosen command can be made to fail.
"""
from __future__ import annotations

import os
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "check_docs.sh"

BESIDE = (
    "scripts/test_validate_thermal_hvac_pack_v1.py",
    "tests/test_matter161_target.py",
    "scripts/test_validate_pack_metadata_v1.py",
    "scripts/test_validate_element_catalog_v1.py",
    "scripts/test_validate_graph_v1.py",
)
LAST_IN_SEQUENCE = "scripts/test_mapping_gate_graph_rules.py"

# The pause lets a script that prints an output without waiting for it be seen.
PYTHON_STUB = """#!/bin/sh
printf '%s\\n' "$*" >>"$STUB_CALLS"
case " $STUB_BESIDE " in
  *" $1 "*) sleep 0.2 ;;
esac
echo "stdout of $*"
echo "stderr of $*" >&2
[ "$1" != "$STUB_FAIL" ] || exit 7
"""
# "git grep" finds no trailing whitespace and "git diff --check" passes.
GIT_STUB = """#!/bin/sh
[ "$1" != grep ] || exit 1
"""


def script_commands() -> list[str]:
    """The arguments of every python3 command the script starts, in file order."""
    text = SCRIPT.read_text(encoding="utf-8")
    return re.findall(r"^(?:run_beside )?python3 (.+)$", text, re.MULTILINE)


def required_files() -> list[str]:
    text = SCRIPT.read_text(encoding="utf-8")
    block = re.search(r"^required_files=\($(.*?)^\)$", text, re.MULTILINE | re.DOTALL)
    return block.group(1).split()


class CheckDocsBesideTests(unittest.TestCase):
    def run_script(self, failing: str = ""):
        with tempfile.TemporaryDirectory(prefix="check-docs-") as directory:
            tree = Path(directory)
            (tree / "scripts").mkdir()
            shutil.copy(SCRIPT, tree / "scripts" / SCRIPT.name)
            for name in required_files():
                path = tree / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text("present\n", encoding="utf-8")
            stubs = tree / "stubs"
            stubs.mkdir()
            for name, body in (("python3", PYTHON_STUB), ("git", GIT_STUB)):
                (stubs / name).write_text(body, encoding="utf-8")
                (stubs / name).chmod(0o755)
            calls = tree / "calls"
            env = dict(
                os.environ,
                PATH=f"{stubs}{os.pathsep}{os.environ['PATH']}",
                TMPDIR=str(tree),
                STUB_CALLS=str(calls),
                STUB_BESIDE=" ".join(BESIDE),
                STUB_FAIL=failing,
            )
            result = subprocess.run(
                ["bash", str(tree / "scripts" / SCRIPT.name)],
                env=env,
                capture_output=True,
                text=True,
                check=False,
            )
            return result, calls.read_text(encoding="utf-8").splitlines()

    def assert_beside_printed(self, output: str, failing: str = ""):
        for test in BESIDE:
            code = 7 if test == failing else 0
            block = f"--- python3 {test} (exit {code})\nstdout of {test}\nstderr of {test}\n"
            self.assertEqual(output.count(block), 1, f"{test}\n{output}")
        failed = 1 if failing in BESIDE else 0
        self.assertIn(f"tests run beside the others: {len(BESIDE)}, failed: {failed}\n", output)

    def test_every_command_runs_once_and_passes(self):
        result, calls = self.run_script()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        self.assertEqual(sorted(calls), sorted(script_commands()))
        self.assertEqual(len(calls), len(set(calls)))
        self.assertLessEqual(set(BESIDE), set(calls))
        self.assert_beside_printed(result.stdout)

    def test_a_failure_in_each_test_run_beside_fails_the_script(self):
        for failing in BESIDE:
            with self.subTest(failing=failing):
                result, calls = self.run_script(failing)
                self.assertEqual(result.returncode, 1, result.stdout + result.stderr)
                self.assertEqual(sorted(calls), sorted(script_commands()))
                self.assert_beside_printed(result.stdout, failing)

    def test_a_failure_in_the_sequence_still_prints_the_tests_run_beside(self):
        result, _ = self.run_script(LAST_IN_SEQUENCE)
        self.assertEqual(result.returncode, 7, result.stdout + result.stderr)
        self.assert_beside_printed(result.stdout)


if __name__ == "__main__":
    unittest.main()
