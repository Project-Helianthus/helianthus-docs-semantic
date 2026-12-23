"""CLI tests for the sealed-manifest tool.

Fixtures are synthetic. Revisions and digests are computed at runtime.
"""

from __future__ import annotations

import functools
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from contextlib import ExitStack, redirect_stdout
from pathlib import Path
from unittest.mock import patch

import pytest


ROOT = Path(__file__).resolve().parents[3]
TOOL = Path(__file__).resolve().parent
TESTDATA = TOOL / "testdata"
PRODUCT_MANIFESTS = ROOT / "acceptance" / "manifests"
FN = "TestProxyENSObserverReplayHarness_CombinedArtifactFixtureRoutesBlameToStreamShape"
SURFACES = (
    "local-file",
    "stdin",
    "json",
    "text",
    "monitor-association",
    "error-stdout",
    "error-stderr",
    "status",
)
GG11_DIR = "scripts/fixtures/transport-gate/matter-feed-gateway-sources"
INPUTS = {"raw": "020001000300", "qualifiers": "header", "clock": "t0", "state": "idle"}
LOCAL_PROJECTION = """package local

func Moved(key string) (string, any) {
    if key == "red" {
        return "prior red row", nil
    }
    return "prior blue row", 2
}
"""
EXEMPLARS = {
    "measurement_rows.go": "driver/examples/peer/measurement_rows.go",
    "opev_rows.go": "driver/examples/peer/opev_rows.go",
    "cevc_series_rows.go": "driver/examples/peer/cevc_series_rows.go",
    "cevc_tariff_rows.go": "driver/examples/peer/cevc_tariff_rows.go",
    "growatt_pcs_rows.go": "driver/examples/can/growatt_pcs_rows.go",
    "legacy_rows.go": "driver/examples/modbus/legacy_rows.go",
    "scalar_rows.go": "driver/examples/ebus/scalar_rows.go",
    "identity_rows.go": "driver/examples/ebus/identity_rows.go",
    "write_rows.go": "driver/examples/ebus/write_rows.go",
    "diagnostic_rows.go": "driver/examples/ebus/diagnostic_rows.go",
}
MEAS = {
    "driver_instance": "drv",
    "remote_device": "remote-1",
    "entity": "ent-1",
    "feature_type": "Measurement",
    "function": "measurementListData",
    "measurementId": "326",
    "scopeType": "instant",
    "unit": "V",
    "valueType": "voltage",
}
OPEV = {
    "driver_instance": "drv",
    "remote_device": "remote-1",
    "entity": "ent-1",
    "feature_type": "LoadControl",
    "function": "loadControlLimitListData",
    "description_key": "limitId",
    "phase": "a",
}
OPEV_EXTRA = {
    "limit_id": "limit-1",
    "inverse_limit_id": "limit-1",
    "instance": "ent-1",
    "readback_instance": "ent-1",
}
SERIES = {
    "driver_instance": "drv",
    "remote_device": "remote-1",
    "entity": "ent-1",
    "feature_type": "TimeSeries",
    "function": "timeSeriesListData",
    "description_key": "seriesId",
    "series": "series-1",
    "slot": "slot-1",
}
SERIES_EXTRA = {"readback_slot": "slot-1", "readback_series": "series-1"}
TARIFF = {
    "driver_instance": "drv",
    "remote_device": "remote-1",
    "entity": "ent-1",
    "feature_type": "IncentiveTable",
    "function": "incentiveTableData",
    "description_key": "tariffId",
    "tariff": "tariff-1",
}
TARIFF_EXTRA = {"readback_tariff": "tariff-1"}
CAN = {
    "identifier": "18ff50",
    "format": "extended",
    "raw_dlc": "8",
    "effective_dlc": "8",
    "route": "selected",
    "direction": "receive",
    "endian": "little",
    "slice": "B0-B1",
}
MODBUS = {
    "command": "FBE0",
    "direction": "receive",
    "length": "11",
    "offset": "0",
    "count": "11",
}
SCALAR = {
    "command": "020001000300",
    "direction": "read",
    "opcode": "02",
    "group": "00",
    "instance": "01",
    "register": "00",
}
IDENTITY = {"command": "000600", "direction": "read", "request": "000600", "reply": "identity"}
WRITE = {"command": "write", "direction": "write", "register": "01", "appended": "value-bytes"}
DIAG = {
    "target": "dhw",
    "direction": "read",
    "family": "history",
    "selector": "indexed",
    "body_length": "8",
    "history": "indexed",
}
KEYS = (
    "row",
    "donor",
    "paths",
    "symbols",
    "assertions",
    "stays",
    "patterns",
    "destinations",
    "expectations",
    "expected_differences",
    "receipts",
)


def load_signature(filename: str) -> dict:
    text = (TESTDATA / "exemplar" / filename).read_text(encoding="utf-8")
    payload = text.split("QQ06ROW", 1)[1].strip()
    return json.loads(payload)["signature"]


def fill(signature: dict, values: dict, extra: dict | None = None) -> dict:
    missing = [field for field in signature["selector_fields"] if field not in values]
    if missing:
        raise AssertionError("missing selector values: " + ",".join(missing))
    operands = {field: values[field] for field in signature["selector_fields"]}
    if extra:
        operands.update(extra)
    return operands


def _tool():
    if str(TOOL) not in sys.path:
        sys.path.insert(0, str(TOOL))
    import manifestlib

    return manifestlib


def plant(root: Path, name: str, text: str) -> None:
    """Write a sidecar where the destination test binary runs.

    ``go test`` runs the binary with the package directory as its working
    directory, so a file at the module root is not visible to the test.
    """
    (root / "dest" / name).write_text(text, encoding="utf-8")


def selector_map(signature: dict, values: dict, drop: tuple[str, ...] = ()) -> dict:
    return {
        field: values[field]
        for field in signature["selector_fields"]
        if field not in drop and field in values
    }


def tool_env() -> dict[str, str]:
    env = os.environ.copy()
    env["GOTOOLCHAIN"] = "local"
    env["GOWORK"] = "off"
    env["GOFLAGS"] = "-mod=mod"
    env["GOCACHE"] = str(ROOT / ".tmp" / "gocache")
    env["GOPROXY"] = "off"
    env["GOSUMDB"] = "off"
    env["GO111MODULE"] = "on"
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    return env


def git(repo: Path, *args: str, check: bool = True) -> subprocess.CompletedProcess[str]:
    completed = subprocess.run(
        [
            "git",
            "-C",
            str(repo),
            "-c",
            "user.email=manifest@example.com",
            "-c",
            "user.name=Manifest Fixture",
            "-c",
            "commit.gpgsign=false",
            "-c",
            "core.autocrlf=false",
            *args,
        ],
        text=True,
        capture_output=True,
        check=False,
    )
    if check and completed.returncode != 0:
        raise RuntimeError(f"git {args}\n{completed.stdout}\n{completed.stderr}")
    return completed


def git_out(repo: Path, *args: str) -> str:
    return git(repo, *args).stdout.strip()


def copy_tool(root: Path) -> Path:
    target = root / "acceptance" / "tools" / "manifest"
    target.mkdir(parents=True, exist_ok=True)
    for name in ("main.py", "manifestlib.py", "closure.py", "gitstore.py", "patterns.py"):
        shutil.copy(TOOL / name, target / name)
    shutil.copytree(TOOL / "gotypes", target / "gotypes", dirs_exist_ok=True)
    (root / "acceptance" / "manifests").mkdir(parents=True, exist_ok=True)
    return target / "main.py"


def product_manifest_paths() -> list[Path]:
    tracked = git(ROOT, "ls-files", "-z", "--", "acceptance/manifests").stdout.split("\0")
    return sorted(PRODUCT_MANIFESTS / Path(path).name for path in tracked if path)


def product_strays() -> list[Path]:
    if not PRODUCT_MANIFESTS.is_dir():
        return []
    expected = set(product_manifest_paths())
    return sorted(path for path in PRODUCT_MANIFESTS.iterdir() if path not in expected)


def detail(completed: subprocess.CompletedProcess[str]) -> str:
    return f"exit={completed.returncode}\nSTDOUT:\n{completed.stdout}\nSTDERR:\n{completed.stderr}"


class Repo:
    def __init__(self, root: Path) -> None:
        self.root = root
        self.dest = root.parent / "dest"
        self.main = copy_tool(root)
        self.sha = ""
        self.merged = ""
        self.integrated = ""
        self.sig: dict[str, dict] = {}
        self._copies = 0

    def build(self) -> None:
        shutil.copytree(TESTDATA / "donor", self.root / "closure")
        for name, rel in EXEMPLARS.items():
            target = self.root / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy(TESTDATA / "exemplar" / name, target)
            self.sig[name] = load_signature(name)
        gateway = {
            "cmd/gateway/capture.go": "package gateway\n\nfunc Capture() int { return 1 }\n",
            "cmd/gateway/lock.go": "package gateway\n\nfunc Lock() int { return 1 }\n",
            "cmd/gateway/stub.go": "package gateway\n\nfunc Stub() int { return 1 }\n",
            "cmd/gateway/leaf_promotion_live_source.go": "package gateway\n\nfunc Leaf() int { return 1 }\n",
            "cmd/gateway/drivers.go": "package gateway\n\nfunc Drivers() int { return 1 }\n",
            "cmd/gateway/managed_sidecar_composition.go": "package gateway\n\nfunc Sidecar() int { return 1 }\n",
            "cmd/gateway/matter_feed.go": "package gateway\n\nfunc MatterFeed() int { return 1 }\n",
            "cmd/gateway/matter_old.go": "package gateway\n\nfunc MatterOld() int { return 1 }\n",
            "matter/composer.go": "package matter\n\nfunc Composer() int { return 1 }\n",
            "internal/eebusoutput/binding.go": "package eebusoutput\n\nfunc Relay() int { return 1 }\n",
            "internal/promotion/registry.go": "package promotion\n\nfunc Registry() int { return 1 }\n",
            "cmd/growatt-can-classify/main.go": "package main\n\nfunc Classify() int { return 1 }\n",
            "internal/growattcanclassify/classify.go": "package growattcanclassify\n\nfunc Classify() int { return 1 }\n",
        }
        for rel, text in gateway.items():
            self.write(rel, text)
        self.write("go.mod", "module example.test\n")
        self.write("local/projection.go", LOCAL_PROJECTION)
        self.write("root.go", "package root\n\nfunc RootHelper() int { return 1 }\n\nfunc RootOther() int { return 2 }\n")
        ledger = "\n".join([
            "cmd/growatt-can-classify/main.go\tclassifier\toffline\tGG07",
            "internal/growattcanclassify/classify.go\tclassifier\toffline\tGG07",
            "cmd/gateway/capture.go\tcapture\tr2-002\tGG10",
            "cmd/gateway/lock.go\tlock\tr2-002\tGG10",
            "cmd/gateway/stub.go\tstub\tr2-057\tGG10",
            "cmd/gateway/leaf_promotion_live_source.go\tlive\tshared\tGG10",
            "internal/eebusoutput/binding.go\trelay\tunused\tGG10",
            "internal/promotion/registry.go\tregistry\tshared\tGG10",
            "closure/closed/moved.go\tmove\tsample\tGG13",
            "closure/closed/moved.go\tmove\tsample\tGG08",
            "# synthetic ledger",
        ]) + "\n"
        self.write("tools/boundary/ledger.tsv", ledger)
        self.write_vectors()
        git(self.root, "init", "-b", "main")
        git(self.root, "add", "-A")
        git(self.root, "commit", "-m", "fixture")
        self.sha = git_out(self.root, "rev-parse", "HEAD")
        shutil.copytree(TESTDATA / "destination", self.dest)
        for rel in (
            "engine/moved.go",
            "engine/split.go",
            "engine/capture.go",
            "engine/lock.go",
            "engine/stub.go",
            "engine/leaf_promotion_live_source.go",
            "engine/binding.go",
            "engine/registry.go",
            "cmd/growatt-can-classify/main.go",
            "internal/growattcanclassify/classify.go",
        ):
            path = self.dest / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            if not path.exists():
                path.write_text("package destfile\n\nfunc Marker() int { return 1 }\n", encoding="utf-8")
        git(self.dest, "init", "-b", "main")
        git(self.dest, "add", "-A")
        git(self.dest, "commit", "-m", "merged")
        self.merged = git_out(self.dest, "rev-parse", "HEAD")
        (self.dest / "REV.txt").write_text("integrated\n", encoding="utf-8")
        git(self.dest, "add", "-A")
        git(self.dest, "commit", "-m", "integrated")
        self.integrated = git_out(self.dest, "rev-parse", "HEAD")

    def write(self, rel: str, text: str) -> None:
        path = self.root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")

    def write_json(self, rel: str, body: dict) -> None:
        self.write(rel, json.dumps(body, indent=2, sort_keys=True) + "\n")

    def write_vectors(self) -> None:
        meas = self.sig["measurement_rows.go"]
        opev = self.sig["opev_rows.go"]
        series = self.sig["cevc_series_rows.go"]
        tariff = self.sig["cevc_tariff_rows.go"]
        can = self.sig["growatt_pcs_rows.go"]
        modbus = self.sig["legacy_rows.go"]
        scalar = self.sig["scalar_rows.go"]
        diag = self.sig["diagnostic_rows.go"]
        identity = self.sig["identity_rows.go"]
        write = self.sig["write_rows.go"]
        shared = selector_map(meas, MEAS, drop=("valueType",))
        self.write_json("vec/meas.json", {"fields": {"reading": "230"}, "inputs": {}, "selectors": selector_map(meas, MEAS)})
        self.write_json("vec/meas-current.json", {
            "fields": {"reading": "5"},
            "inputs": {},
            "selectors": selector_map(meas, {**MEAS, "valueType": "current"}),
        })
        self.write_json("vec/m326.json", {"fields": {"reading": "230"}, "inputs": {}, "selectors": shared})
        self.write_json("vec/opev.json", {"fields": {"applied": "1"}, "inputs": {}, "selectors": selector_map(opev, OPEV)})
        self.write_json("vec/opev-no-phase.json", {
            "fields": {"applied": "1"},
            "inputs": {},
            "selectors": selector_map(opev, OPEV, drop=("phase",)),
        })
        self.write_json("vec/series.json", {"fields": {"deleted": "slot"}, "inputs": {}, "selectors": selector_map(series, SERIES)})
        self.write_json("vec/tariff.json", {"fields": {"deleted": "tariff"}, "inputs": {}, "selectors": selector_map(tariff, TARIFF)})
        self.write_json("vec/can.json", {"fields": {"frame": "extended", "route": "selected"}, "inputs": {}, "selectors": selector_map(can, CAN)})
        can_211 = {**CAN, "identifier": "211"}
        can_212 = {**CAN, "identifier": "212"}
        self.write_json("vec/cmd211.json", {"fields": {"witness": "211"}, "inputs": {}, "selectors": selector_map(can, can_211)})
        self.write_json("vec/cmd212.json", {"fields": {"witness": "212"}, "inputs": {}, "selectors": selector_map(can, can_212)})
        self.write_json("vec/pcs-output.json", {"fields": {"frame": "extended", "route": "selected"}, "status": 0})
        for key, fields in (
            ("red", {"note": "prior red row", "value": None}),
            ("blue", {"note": "prior blue row", "value": 2}),
        ):
            self.write_json(f"vec/local-{key}.json", {
                "case": f"local-{key}", "source_key": {"selector": key},
                "fields": fields, "status": 0,
            })
        self.write_json("vec/local-precise.json", {
            "case": "local-blue", "source_key": {"selector": "blue"},
            "fields": {
                "note": "prior blue row", "value": 2, "ratio": 1.0000000000000002,
                "series": [0.5, {"edge": 1.0000000000000002}],
            },
            "status": 0,
        })
        # Literal donor bytes: a Python float literal would already have been rounded.
        self.write("vec/local-exact.json", (
            '{"case": "local-blue", "source_key": {"selector": "blue", "tags": [{"id": 1.0000000000000003}]},\n'
            ' "fields": {"note": "prior blue row", "value": 2, "ratio": 1.0000000000000003,\n'
            '  "tenth": 0.1, "fine": 0.100000000000000000000000000001, "huge": 1e400, "whole": 7,\n'
            '  "series": [0.5, {"edge": 1.0000000000000003}]}, "status": 0}\n'
        ))
        # Literal donor bytes: an integer pin and a decimal pin of one mathematical value beyond binary float.
        for name, token in (
            ("int", "9007199254740993"), ("dec", "9007199254740993.0"),
            ("neg-int", "-9007199254740993"), ("neg-dec", "-9007199254740993.0"),
        ):
            self.write(f"vec/local-big-{name}.json", (
                '{"case": "local-blue", "source_key": {"selector": "blue"},\n'
                f' "fields": {{"note": "prior blue row", "value": 2, "big": {token}}}, "status": 0}}\n'
            ))
        for name, old, new in (
            ("int-dec", "9007199254740993", "9007199254740993.0"),
            ("dec-int", "9007199254740993.0", "9007199254740993"),
            ("neg-int-dec", "-9007199254740993", "-9007199254740993.0"),
            ("neg-dec-int", "-9007199254740993.0", "-9007199254740993"),
        ):
            self.write(f"vec/diff-big-{name}.json", (
                '{"approval": "approved-transition", "case": "local-blue", "field": "big",\n'
                f' "new": {new}, "old": {old}, "old_present": true, "source": "synthetic output record"}}\n'
            ))
        # Literal donor bytes that name one member twice: the first value must not be lost.
        self.write("vec/local-duplicate-field.json", (
            '{"case": "local-blue", "source_key": {"selector": "blue"},\n'
            ' "fields": {"note": "prior blue row", "v": 999, "v": 2}, "status": 0}\n'
        ))
        self.write("vec/local-duplicate-nested.json", (
            '{"case": "local-blue", "source_key": {"selector": "blue"},\n'
            ' "fields": {"note": "prior blue row", "series": [0.5, {"edge": 999, "edge": 2}]}, "status": 0}\n'
        ))
        self.write("vec/local-duplicate-key.json", (
            '{"case": "local-blue", "source_key": {"selector": "red", "selector": "blue"},\n'
            ' "fields": {"note": "prior blue row"}, "status": 0}\n'
        ))
        self.write("vec/diff-object-up.json", (
            '{"approval": "approved-transition", "case": "local-blue", "field": "obj",\n'
            ' "new": {"v": 1.0000000000000004}, "old": {"v": 1.0000000000000003}, "old_present": true,\n'
            ' "source": "synthetic output record"}\n'
        ))
        self.write("vec/diff-duplicate.json", (
            '{"approval": "approved-transition", "case": "local-blue", "field": "obj",\n'
            ' "new": {"v": 999, "v": 2}, "old": {"v": 1}, "old_present": true,\n'
            ' "source": "synthetic output record"}\n'
        ))
        self.write("vec/local-nan.json", (
            '{"case": "local-blue", "source_key": {"selector": "blue"},\n'
            ' "fields": {"note": "prior blue row", "value": NaN}, "status": 0}\n'
        ))
        for name, old, new in (
            ("up", "1.0000000000000003", "1.0000000000000004"),
            ("down", "1.0000000000000003", "1.0000000000000002"),
            ("wrong-old", "1.0000000000000002", "1.0000000000000002"),
            ("wrong-new", "1.0000000000000003", "1.0000000000000005"),
        ):
            self.write(f"vec/diff-ratio-{name}.json", (
                '{"approval": "approved-transition", "case": "local-blue", "field": "ratio",\n'
                f' "new": {new}, "old": {old}, "old_present": true, "source": "synthetic output record"}}\n'
            ))
        self.write_json("vec/direct-specification.json", {"fields": {"outcome": "refused"}})
        self.write_json("vec/modbus.json", {"fields": {"register": "holding", "value": "1"}, "inputs": {}, "selectors": selector_map(modbus, MODBUS)})
        self.write_json("vec/scalar.json", {"fields": {"completion": "no-completion"}, "inputs": {}, "selectors": selector_map(scalar, SCALAR)})
        self.write_json("vec/scalar-kept.json", {"fields": {"completion": "done"}, "inputs": {}, "selectors": selector_map(scalar, SCALAR)})
        self.write_json("vec/b503.json", {"fields": {"native_outcome": "response", "transport_stamp": "epoch-1"}, "status": 0})
        self.write_json("vec/diag.json", {"fields": {"kept": "1"}, "inputs": {}, "selectors": selector_map(diag, DIAG)})
        self.write_json("vec/native.json", {"average_c": "25.0"})
        self.write_json("vec/new-native.json", {
            "fields": {
                "native.average_c": "25.0",
                "native.note": "  sample reading  ",
                "native.words": ["first", "second"],
            },
            "inputs": INPUTS, "selectors": selector_map(meas, MEAS),
        })
        self.write_json("vec/binding.json", {"key": "temperature", "subject": "average", "value": "298.15"})
        self.write_json("vec/template.json", {
            "origin": "recorded",
            "quality": "good",
            "source": "caller",
            "timing": "t0",
            "provenance": "pinned",
        })
        self.write_json("vec/identity.json", {"fields": {"reply": "identity"}, "inputs": {}, "selectors": selector_map(identity, IDENTITY)})
        self.write_json("vec/write.json", {"fields": {"appended": "value-bytes"}, "inputs": {}, "selectors": selector_map(write, WRITE)})
        self.write_json("vec/north.json", {"fields": {"kept": "1"}, "inputs": {}, "selectors": selector_map(meas, MEAS)})
        self.write_json("vec/diff-north.json", {
            "approval": "approved-transition",
            "case": "north",
            "field": "northbound",
            "new": "present",
            "old": None,
            "old_present": False,
            "source": "gg10-lead",
        })
        self.write_json("vec/diff-north-any.json", {
            "approval": "approved-transition",
            "case": "*",
            "field": "northbound",
            "new": "present",
            "old": None,
            "old_present": False,
            "source": "gg10-lead",
        })
        for case in ("local-red", "local-blue"):
            self.write_json(f"vec/diff-value-{case}.json", {
                "approval": "approved-transition",
                "case": case,
                "field": "value",
                "new": "3",
                "old": "2",
                "old_present": True,
                "source": "synthetic output record",
            })
        self.write_json("vec/diff-status.json", {
            "approval": "approved-status",
            "case": "*",
            "field": "execution_status",
            "new": "1",
            "old": "0",
            "old_present": True,
            "source": "status-approval",
        })
        self.write_json("vec/diff-status-case-a.json", {
            "approval": "approved-status",
            "case": "case-A",
            "field": "execution_status",
            "new": "1",
            "old": "0",
            "old_present": True,
            "source": "status-approval",
        })

    def run(self, *args: str) -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, str(self.main), *args],
            cwd=str(self.root),
            env=tool_env(),
            text=True,
            capture_output=True,
        )

    def generate(self, spec: dict) -> subprocess.CompletedProcess[str]:
        path = self.root / "specs" / f"{spec['row']}.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        # manifestlib.dump is json.dumps, except that it writes an exact Decimal as its own token.
        path.write_text(_tool().dump(spec), encoding="utf-8")
        return self.run("generate", "--input", str(path), "--donor", str(self.root))

    def manifest_path(self, row: str) -> Path:
        return self.root / "acceptance" / "manifests" / f"{row}.json"

    def manifest(self, row: str) -> dict:
        return json.loads(self.manifest_path(row).read_text(encoding="utf-8"))

    def check(self, row: str, donor: Path | None = None, manifest: Path | None = None) -> subprocess.CompletedProcess[str]:
        path = manifest or self.manifest_path(row)
        return self.run("check", "--manifest", str(path), "--donor", str(donor or self.root))

    def compare(self, row: str, destination: Path, manifest: Path | None = None) -> subprocess.CompletedProcess[str]:
        path = manifest or self.manifest_path(row)
        return self.run("compare", "--manifest", str(path), "--destination", str(destination))

    def compare_routed(
        self, row: str, destination: Path | None, *assignments: tuple[str, Path],
        manifest: Path | None = None,
    ) -> subprocess.CompletedProcess[str]:
        path = manifest or self.manifest_path(row)
        args = ["compare", "--manifest", str(path)]
        if destination is not None:
            args.extend(["--destination", str(destination)])
        for repository, checkout in assignments:
            args.extend(["--repository-checkout", f"{repository}={checkout}"])
        return self.run(*args)

    def base(self, row: str, **kwargs: object) -> dict:
        spec = {
            "row": row,
            "donor_repository": "gateway",
            "donor_sha": self.sha,
            "moves": [],
            "new_files": [],
            "shared": [],
            "specimens": [],
            "assertions": [],
            "mapping_rows": [],
            "expectations": [],
            "expected_differences": [],
        }
        spec.update(kwargs)
        return spec

    def ref(self, role: str, path: str) -> dict:
        return {"role": role, "repository": "docs-semantic", "revision": self.sha, "path": path}

    def move(self, path: str, dest: str, repository: str = "ebusgo") -> dict:
        return {"path": path, "destination_repository": repository, "destination_path": dest}

    def symbol(
        self,
        package: str,
        path: str,
        symbol: str,
        dest: str,
        renamed: str | None = None,
        repository: str = "ebusgo",
    ) -> dict:
        item = {
            "package": package,
            "path": path,
            "symbol": symbol,
            "destination_repository": repository,
            "destination_path": dest,
        }
        if renamed:
            item["destination_symbol"] = renamed
        return item

    def bound(self, row: str, assertion: str, test: str, selectors: dict | None = None) -> dict:
        item = {
            "row": row,
            "assertion": assertion,
            "destination": {"repository": "ebusgo", "path": "dest/echo_test.go", "test": test},
        }
        if selectors:
            item["selectors"] = selectors
        return item

    def pattern(
        self,
        row: str,
        kind: str,
        cases: list[str],
        assertion: str,
        signature: dict,
        exemplar: str,
        operands: dict,
        old_symbol: str = "",
        bom: str = "",
        revision: str | None = None,
    ) -> dict:
        return {
            "row": row,
            "kind": kind,
            "cases": cases,
            "assertion": assertion,
            "old_symbol": old_symbol,
            "bom_entry": bom,
            "signature": signature,
            "exemplar": {
                "repository": "eebusreg",
                "path": exemplar,
                "revision": revision or self.sha,
            },
            "candidate": {"form": "inline", "operands": operands},
        }

    def expectation(
        self,
        case: str,
        kind: str,
        rows: list[dict],
        selectors: dict,
        references: list[dict],
        inputs: dict | None = None,
    ) -> dict:
        return {
            "case": case,
            "kind": kind,
            "rows": rows,
            "selectors": selectors,
            "inputs": dict(inputs or INPUTS),
            "references": references,
        }

    def difference(self, path: str) -> dict:
        body = _tool().loads((self.root / path).read_text(encoding="utf-8"))
        body.update({"repository": "docs-semantic", "revision": self.sha, "path": path})
        return body

    def private_dest(self) -> Path:
        self._copies += 1
        path = self.root.parent / f"dest-{self._copies}"
        shutil.copytree(self.dest, path)
        return path

    def result(
        self,
        repository: str,
        kind: str,
        commit: str,
        output: str = "same",
        old_status: int = 0,
        new_status: int = 0,
        differences: list | None = None,
        compared: list | None = None,
    ) -> dict:
        return {
            "repository": repository,
            "kind": kind,
            "commit": commit,
            "tested_donor_sha": self.sha,
            "tested_destination_commit": commit,
            "old_status": old_status,
            "new_status": new_status,
            "old_output": output if kind != "row" else output,
            "new_output": output,
            "differences": differences or [],
            "compared": compared or [],
            "case": "*",
        }

    def receipt(self, row: str, body: dict, checkout: Path, repository: str) -> subprocess.CompletedProcess[str]:
        path = self.root / "specs" / f"receipt-{row}-{kind_slug(body)}.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(body), encoding="utf-8")
        return self.run(
            "receipt",
            "--manifest",
            str(self.manifest_path(row)),
            "--input",
            str(path),
            "--repository-checkout",
            f"{repository}={checkout}",
        )

    def deletion(self, body: dict, gateway: Path | None = None) -> subprocess.CompletedProcess[str]:
        path = self.root / "specs" / f"deletion-{body['row']}.json"
        path.write_text(json.dumps(body), encoding="utf-8")
        return self.run("deletion", "--input", str(path), "--gateway", str(gateway or self.root))


def kind_slug(body: dict) -> str:
    return f"{body['kind']}-{body['commit'][:12]}"


class PublishedManifestDirectoryTest(unittest.TestCase):
    def test_published_manifests_are_expected_but_strays_are_not(self) -> None:
        published = sorted(PRODUCT_MANIFESTS.glob("EE01.*"))
        self.assertEqual({path.suffix for path in published}, {".json", ".lst"})
        self.assertEqual(product_strays(), [])
        parent = Path(tempfile.mkdtemp(prefix="product-guard-", dir=ROOT / ".tmp"))
        for path in product_manifest_paths():
            shutil.copy(path, parent / path.name)
        unexpected = parent / "unexpected.json"
        with patch(__name__ + ".PRODUCT_MANIFESTS", parent):
            guard = ManifestCLITest()
            guard.setUp()
            unexpected.write_text("{}\n", encoding="utf-8")
            self.assertEqual(product_strays(), [unexpected])
            with self.assertRaises(AssertionError):
                guard.tearDown()
        self.assertTrue(unexpected.is_file())
        for path in published:
            self.assertEqual((parent / path.name).read_bytes(), path.read_bytes())

    def test_teardown_rejects_overwritten_and_deleted_published_manifests(self) -> None:
        parent = Path(tempfile.mkdtemp(prefix="product-guard-", dir=ROOT / ".tmp"))
        for path in product_manifest_paths():
            shutil.copy(path, parent / path.name)
        with patch(__name__ + ".PRODUCT_MANIFESTS", parent):
            guard = ManifestCLITest()
            guard.setUp()
            guard.tearDown()

            manifest = parent / "EE01.json"
            original = manifest.read_bytes()
            manifest.write_bytes(original + b"\n")
            with self.assertRaisesRegex(AssertionError, r"EE01\.json"):
                guard.tearDown()
            manifest.write_bytes(original)

            sealed_list = parent / "EE01.gateway.lst"
            sealed_list.rename(parent.with_name(parent.name + ".lst"))
            with self.assertRaisesRegex(AssertionError, r"EE01\.gateway\.lst"):
                guard.tearDown()


class ManifestCLITest(unittest.TestCase):
    repo: Repo

    @classmethod
    def setUpClass(cls) -> None:
        (ROOT / ".tmp" / "gocache").mkdir(parents=True, exist_ok=True)
        (ROOT / ".tmp" / "manifest-tests").mkdir(parents=True, exist_ok=True)
        parent = Path(tempfile.mkdtemp(prefix="qq06-", dir=str(ROOT / ".tmp" / "manifest-tests")))
        cls.repo = Repo(parent / "donor")
        cls.repo.build()

    def setUp(self) -> None:
        self.published_manifests = {path: path.read_bytes() for path in product_manifest_paths()}

    def tearDown(self) -> None:
        strays = product_strays()
        self.assertEqual(strays, [], msg="unexpected files in the product manifest directory")
        changed = [
            path.name for path, original in self.published_manifests.items()
            if not path.is_file() or path.read_bytes() != original
        ]
        self.assertEqual(changed, [], msg="missing or modified product manifest files")

    def assert_ok(self, completed: subprocess.CompletedProcess[str]) -> None:
        self.assertEqual(completed.returncode, 0, detail(completed))

    def assert_fail(self, completed: subprocess.CompletedProcess[str], *needles: str) -> None:
        self.assertNotEqual(completed.returncode, 0, detail(completed))
        for needle in needles:
            self.assertIn(needle, completed.stdout, detail(completed))

    def assert_absent(self, row: str) -> None:
        self.assertFalse(self.repo.manifest_path(row).exists(), row)
        self.assertEqual(list((self.repo.root / "acceptance" / "manifests").glob(f"{row}.*")), [])

    def test_closed_set_is_byte_identical_and_check_writes_nothing(self) -> None:
        spec = self.repo.base(
            "closed-sample",
            moves=[self.repo.move("closure/closed/moved.go", "engine/moved.go")],
            shared=[{"repository": "gateway", "path": "closure/closed/shared.go"}],
            new_files=[{"repository": "ebusgo", "path": "engine/extra.go"}],
        )
        first = self.repo.generate(spec)
        second = self.repo.generate(spec)
        self.assert_ok(first)
        self.assertEqual(first.stdout, second.stdout)
        self.assertEqual(first.stdout, self.repo.manifest_path("closed-sample").read_text(encoding="utf-8"))
        manifest = self.repo.manifest("closed-sample")
        self.assertEqual(list(manifest), list(KEYS))
        self.assertEqual(manifest["patterns"], [])
        self.assertEqual(manifest["receipts"], [])
        self.assertEqual(manifest["donor"]["sha"], self.repo.sha)
        self.assertIn("Moved", {item["name"] for item in manifest["symbols"]})
        donor = next(item for item in manifest["paths"] if item["repository"] == "gateway")
        dest = next(item for item in manifest["paths"] if item["repository"] == "ebusgo")
        self.assertEqual(donor["paths"], ["closure/closed/moved.go", "closure/closed/shared.go"])
        self.assertEqual(dest["paths"], ["engine/extra.go", "engine/moved.go"])
        for entry in manifest["paths"]:
            payload = ("".join(path + "\n" for path in entry["paths"])).encode()
            self.assertNotIn(b"\r", payload)
            self.assertEqual(hashlib.sha256(payload).hexdigest(), entry["sha256"])
            self.assertEqual(entry["donor_sha"], self.repo.sha)
            sibling = self.repo.root / "acceptance" / "manifests" / f"closed-sample.{entry['repository']}.lst"
            self.assertEqual(sibling.read_bytes(), payload)
        before = self.repo.manifest_path("closed-sample").read_bytes()
        self.assert_ok(self.repo.check("closed-sample"))
        self.assertEqual(self.repo.manifest_path("closed-sample").read_bytes(), before)
        self.assert_ok(self.repo.compare("closed-sample", self.repo.dest))
        self.assertEqual(self.repo.manifest_path("closed-sample").read_bytes(), before)
        clone = self.repo.root.parent / "closed-clone"
        git(self.repo.root.parent, "clone", "--depth", "1", "--no-local", str(self.repo.root), str(clone))
        # A later HEAD without the donor files, as after the move left the donor.
        git(clone, "rm", "-q", "closure/closed/moved.go", "closure/closed/shared.go")
        git(clone, "commit", "-m", "later")
        cloned_lists = clone / "acceptance" / "manifests"
        cloned_lists.mkdir(parents=True, exist_ok=True)
        shutil.copy(self.repo.manifest_path("closed-sample"), cloned_lists / "closed-sample.json")
        for entry in manifest["paths"]:
            name = f"closed-sample.{entry['repository']}.lst"
            shutil.copy(self.repo.root / "acceptance" / "manifests" / name, cloned_lists / name)
        without_commit = self.repo.root.parent / "closed-without-donor-commit"
        git(self.repo.root.parent, "init", "-q", str(without_commit))
        git(without_commit, "commit", "--allow-empty", "-m", "unrelated")

        def check_against(donor_checkout: Path) -> subprocess.CompletedProcess[str]:
            return subprocess.run(
                [sys.executable, str(clone / "acceptance" / "tools" / "manifest" / "main.py"), "check", "--manifest", str(clone / "acceptance" / "manifests" / "closed-sample.json"), "--donor", str(donor_checkout)],
                env=tool_env(),
                text=True,
                capture_output=True,
            )

        self.assert_ok(check_against(clone))
        self.assert_fail(check_against(without_commit), "donor-sha")

    def test_helper_outside_the_set_names_the_helper(self) -> None:
        spec = self.repo.base("outside-sample", moves=[self.repo.move("closure/outside/moved.go", "engine/outside.go")])
        self.assert_fail(self.repo.generate(spec), "outside-set: Helper")
        self.assert_absent("outside-sample")

    def test_absent_donor_path_writes_nothing(self) -> None:
        spec = self.repo.base("absent-sample", moves=[self.repo.move("closure/missing.go", "engine/missing.go")])
        self.assert_fail(self.repo.generate(spec), "absent: closure/missing.go")
        self.assert_absent("absent-sample")

    def test_same_repository_symbol_move_checks_each_side_at_its_revision(self) -> None:
        repo, spec = self.constrained_donor("local-move-")
        row = "local-move"
        source = spec["symbol_moves"][0]
        target = source["destination_path"]
        spec = {
            **spec, "row": row,
            "symbol_moves": [{**source, "destination_repository": "gateway"}],
        }
        self.assert_ok(repo.generate(spec))
        manifest = repo.manifest(row)
        self.assertEqual(len(manifest["paths"]), 1)
        self.assertEqual(manifest["paths"][0]["paths"], [target, source["path"]])
        self.assert_ok(repo.check(row))
        self.assert_fail(repo.compare(row, repo.root), f"absent: {target}")

        consumer = repo.root.parent / "consumer"
        git(repo.root.parent, "clone", str(repo.root), str(consumer))
        (consumer / target).parent.mkdir()
        (consumer / target).write_text("package out\nfunc Moved() int { return 1 }\n", encoding="utf-8")
        git(consumer, "add", target)
        git(consumer, "commit", "-m", "move destination")
        consumer_revision = git_out(consumer, "rev-parse", "HEAD")
        self.assertNotEqual(consumer_revision, repo.sha)
        self.assert_ok(repo.compare(row, consumer))
        receipt = repo.result("gateway", "row", consumer_revision)
        self.assert_ok(repo.receipt(row, receipt, consumer, "gateway"))
        donor_receipt = repo.result("gateway", "row", repo.sha)
        self.assert_fail(repo.receipt(row, donor_receipt, consumer, "gateway"), f"absent: {target}")

        missing_source = {**spec, "row": "missing-local-source",
                          "symbol_moves": [{**spec["symbol_moves"][0], "path": "p/missing.go"}]}
        self.assert_fail(repo.generate(missing_source), "absent: p/missing.go")
        self.assertFalse(repo.manifest_path(missing_source["row"]).exists())
        # A source operand cannot borrow a destination's exemption from the donor check.
        manifest["symbols"][0]["file"] = target
        repo.write_json(f"acceptance/manifests/{row}.json", manifest)
        self.assert_fail(repo.check(row), f"absent: {target}")

    def test_local_move_compares_each_recorded_case(self) -> None:
        row = "local-projection"
        test_path = "dest/projection_test.go"
        symbol_path = "dest/projection.go"
        bound = {
            "row": "projection", "assertion": "row-output",
            "destination": {"repository": "gateway", "path": test_path, "test": "TestProjection"},
        }
        cases = [
            {"case": f"local-{key}", "kind": "local-move", "rows": [bound],
             "references": [self.repo.ref("donor-output", f"vec/local-{key}.json")]}
            for key in ("red", "blue")
        ]
        spec = self.repo.base(row, expectations=cases, symbol_moves=[
            self.repo.symbol("local", "local/projection.go", "Moved",
                             symbol_path, repository="gateway"),
        ])
        self.assert_ok(self.repo.generate(spec))
        self.assert_ok(self.repo.check(row))

        dest = self.repo.private_dest()
        projection = LOCAL_PROJECTION.replace("package local", "package dest")
        witness = """package dest

import ("encoding/json"; "fmt"; "os"; "testing")

func TestProjection(t *testing.T) {
    key := "red"
    var expected any
    if os.Getenv("MANIFEST_CASE") == "local-blue" {
        key, expected = "blue", 2
    }
    note, value := Moved(key)
    fmt.Printf("MANIFEST_RESULT case=local-%s row=projection assertion=row-output\\n", key)
    fmt.Printf("MANIFEST_INPUT raw={%q:%q}\\n", "selector", key)
    for _, field := range []map[string]any{
        {"field": "note", "expected": "prior " + key + " row", "observed": note},
        {"field": "value", "expected": expected, "observed": value},
    } {
        data, err := json.Marshal(field)
        if err != nil { t.Fatal(err) }
        fmt.Printf("MANIFEST_FIELD %s\\n", data)
    }
}
"""
        plant(dest, Path(symbol_path).name, projection)
        plant(dest, Path(test_path).name, witness)
        compared = self.repo.compare(row, dest)
        self.assert_ok(compared)
        self.assertIn("case=local-red row=projection result=pass", compared.stdout)
        self.assertIn("case=local-blue row=projection result=pass", compared.stdout)
        self.assertIn('field=note expected="prior red row" observed="prior red row"', compared.stdout)
        self.assertIn("field=value expected=null observed=null", compared.stdout)

        for original, changed, problem in (
            ("case=local-%s", "case=missing-%s", "not-executed"),
            ("row=projection", "row=other", "not-executed"),
            ("assertion=row-output", "assertion=other", "not-executed"),
            ('"selector", key)', '"selector", "wrong")', "input-mismatch"),
            ('fmt.Printf("MANIFEST_FIELD %s\\n", data)', '_ = data', "missing-field"),
            ("}\n}", "}\n    t.Fail()\n}", "field=execution_status expected=0 observed=1"),
            ("func TestProjection(", "func TestAnotherProjection(", "not-executed"),
        ):
            with self.subTest(problem=problem, changed=changed):
                mutated = witness.replace(original, changed)
                self.assertNotEqual(mutated, witness)
                plant(dest, Path(test_path).name, mutated)
                self.assert_fail(self.repo.compare(row, dest), problem)
        plant(dest, Path(test_path).name, witness)
        plant(dest, Path(symbol_path).name, projection.replace('return "prior blue row", 2', 'return "prior blue row", "2"'))
        wrong = self.repo.compare(row, dest)
        self.assert_fail(wrong, 'field=value expected=2 observed="2"',
                         "case=local-blue row=projection result=fail", "case=local-red row=projection result=pass")

        for field, value, problem in (
            ("case", "other-case", "missing-destination"),
            ("row", "other-row", "missing-destination"),
            ("assertion", "other-assertion", "missing-destination"),
            ("repository", "other-repository", "invalid-destination"),
            ("path", "ported/unsealed_test.go", "invalid-destination"),
            ("test", "", "invalid-destination"),
        ):
            with self.subTest(destination_field=field):
                manifest = self.repo.manifest(row)
                entry = next(item for item in manifest["destinations"] if item["kind"] == "case")
                entry[field] = value
                changed_path = self.repo.manifest_path(row).with_name("changed-local.json")
                changed_path.write_text(json.dumps(manifest), encoding="utf-8")
                self.assert_fail(self.repo.check(row, manifest=changed_path), problem)
                self.assert_fail(self.repo.compare(row, dest, manifest=changed_path), problem)
        manifest = self.repo.manifest(row)
        manifest["destinations"] = [entry for entry in manifest["destinations"] if entry.get("case") != "local-red"]
        changed_path.write_text(json.dumps(manifest), encoding="utf-8")
        self.assert_fail(self.repo.check(row, manifest=changed_path), "missing-destination case=local-red")
        self.assert_fail(self.repo.compare(row, dest, manifest=changed_path), "missing-destination case=local-red")
        self.assert_fail(
            self.repo.generate({**spec, "row": "wrong-prior", "expectations": [{**cases[0], "case": "other"}]}),
            "donor-output: case=other",
        )

    def test_retained_compares_without_a_symbol_move(self) -> None:
        row = "retained-projection"
        test_path = "dest/retained_projection_test.go"
        destination = {"repository": "gateway", "path": test_path, "test": "TestRetainedProjection"}
        bound = {"row": "projection", "assertion": "row-output", "destination": destination}
        expectation = {
            "case": "local-blue", "kind": "retained", "rows": [bound],
            "references": [self.repo.ref("donor-output", "vec/local-blue.json")],
        }
        spec = self.repo.base(row, expectations=[expectation])
        self.assert_ok(self.repo.generate(spec))
        manifest = self.repo.manifest(row)
        self.assertEqual(manifest["symbols"], [])
        self.assertEqual(manifest["destinations"], [{
            "kind": "case", "case": "local-blue", "row": "projection", "assertion": "row-output",
            **destination,
        }])
        self.assertEqual(manifest["paths"][0]["paths"], [test_path])
        self.assert_ok(self.repo.check(row))

        dest = self.repo.private_dest()
        projection = LOCAL_PROJECTION.replace("package local", "package dest")
        witness = r'''package dest

import ("fmt"; "testing")

func TestRetainedProjection(t *testing.T) {
    key := "blue"
    note, value := Moved(key)
    fmt.Println("MANIFEST_RESULT case=local-blue row=projection assertion=row-output")
    fmt.Printf("MANIFEST_INPUT raw={%q:%q}\n", "selector", key)
    fmt.Printf("MANIFEST_FIELD {\"field\":\"note\",\"expected\":\"prior blue row\",\"observed\":%q}\n", note)
    fmt.Printf("MANIFEST_FIELD {\"field\":\"value\",\"expected\":2,\"observed\":%d}\n", value)
}
'''
        plant(dest, Path(test_path).name, witness)
        plant(dest, "projection.go", projection)
        compared = self.repo.compare(row, dest)
        self.assert_ok(compared)
        self.assertIn("case=local-blue row=projection result=pass", compared.stdout)
        plant(dest, "projection.go", projection.replace('return "prior blue row", 2', 'return "prior blue row", 3'))
        self.assert_fail(self.repo.compare(row, dest), "field=value expected=2 observed=3", "result=fail")

        for field, value, problem in (
            ("kind", "assertion", "missing-destination"),
            ("case", "other-case", "missing-destination"),
            ("row", "other-row", "missing-destination"),
            ("assertion", "other-assertion", "missing-destination"),
            ("repository", "other-repository", "invalid-destination"),
            ("path", "dest/unsealed_test.go", "invalid-destination"),
            ("test", "", "invalid-destination"),
        ):
            with self.subTest(destination_field=field):
                manifest = self.repo.manifest(row)
                manifest["destinations"][0][field] = value
                changed_path = self.repo.manifest_path(row).with_name("changed-retained.json")
                changed_path.write_text(json.dumps(manifest), encoding="utf-8")
                self.assert_fail(self.repo.check(row, manifest=changed_path), problem)
                self.assert_fail(self.repo.compare(row, dest, manifest=changed_path), problem)

        local = {**spec, "row": "local-without-symbol", "expectations": [{**expectation, "kind": "local-move"}]}
        self.assert_fail(self.repo.generate(local), "missing-local-move case=local-blue")

    def test_cross_repository_prior_output_runs_in_its_own_checkout(self) -> None:
        row = "cross-projection"
        test_path = "dest/projection_test.go"

        def bound(repository: str) -> dict:
            return {
                "row": "projection", "assertion": "row-output",
                "destination": {"repository": repository, "path": test_path, "test": "TestProjection"},
            }

        retained = {
            "case": "local-red", "kind": "retained", "rows": [bound("gateway")],
            "references": [self.repo.ref("donor-output", "vec/local-red.json")],
        }
        cross = {
            "case": "local-blue", "kind": "cross-repository", "rows": [bound("modbusreg")],
            "references": [self.repo.ref("donor-output", "vec/local-blue.json")],
        }
        # Before this kind, a prior-output witness in another repository was refused.
        for kind in ("retained", "local-move"):
            with self.subTest(refused=kind):
                self.assert_fail(
                    self.repo.generate(self.repo.base(
                        f"cross-refused-{kind}", expectations=[{**cross, "kind": kind}],
                        symbol_moves=[self.repo.symbol(
                            "local", "local/projection.go", "Moved", "dest/projection.go", repository="gateway",
                        )] if kind == "local-move" else [],
                    )),
                    "invalid-destination case=local-blue row=projection assertion=row-output",
                )
                self.assert_absent(f"cross-refused-{kind}")
        spec = self.repo.base(row, expectations=[retained, cross])
        self.assert_ok(self.repo.generate(spec))
        manifest = self.repo.manifest(row)
        self.assertEqual(
            [(item["case"], item["repository"], item["path"], item["test"])
             for item in manifest["destinations"]],
            [("local-red", "gateway", test_path, "TestProjection"),
             ("local-blue", "modbusreg", test_path, "TestProjection")],
        )
        self.assertEqual(
            {item["repository"]: item["paths"] for item in manifest["paths"]},
            {"gateway": [test_path], "modbusreg": [test_path]},
        )
        self.assert_ok(self.repo.check(row))

        witness = r'''package dest

import ("encoding/json"; "fmt"; "os"; "testing")

func TestProjection(t *testing.T) {
    key := "red"
    var expected any
    if os.Getenv("MANIFEST_CASE") == "local-blue" {
        key, expected = "blue", 2
    }
    note, value := Moved(key)
    fmt.Printf("MANIFEST_RESULT case=local-%s row=projection assertion=row-output\n", key)
    fmt.Printf("MANIFEST_INPUT raw={%q:%q}\n", "selector", key)
    for _, field := range []map[string]any{
        {"field": "note", "expected": "prior " + key + " row", "observed": note},
        {"field": "value", "expected": expected, "observed": value},
    } {
        data, err := json.Marshal(field)
        if err != nil { t.Fatal(err) }
        fmt.Printf("MANIFEST_FIELD %s\n", data)
    }
}
'''
        projection = LOCAL_PROJECTION.replace("package local", "package dest")
        # Each checkout is right for its own case and wrong for the other one.
        gateway_projection = projection.replace('return "prior blue row", 2', 'return "prior blue row", 99')
        modbus_projection = projection.replace('return "prior red row", nil', 'return "other red row", nil')
        gateway, modbus = self.repo.private_dest(), self.repo.private_dest()
        for checkout, text in ((gateway, gateway_projection), (modbus, modbus_projection)):
            plant(checkout, "projection.go", text)
            plant(checkout, Path(test_path).name, witness)
        assignment = ("modbusreg", modbus)

        compared = self.repo.compare_routed(row, gateway, assignment)
        self.assert_ok(compared)
        self.assertIn("case=local-red row=projection result=pass", compared.stdout)
        self.assertIn("case=local-blue row=projection result=pass", compared.stdout)
        self.assertIn(
            "route case=local-blue row=projection assertion=row-output repository=modbusreg", compared.stdout,
        )
        self.assertNotIn("route case=local-red", compared.stdout)

        # Swapping the checkouts sends each case to the checkout that is wrong for it.
        swapped = self.repo.compare_routed(row, modbus, ("modbusreg", gateway))
        self.assert_fail(
            swapped,
            "case=local-red row=projection result=fail", "case=local-blue row=projection result=fail",
            'field=note expected="prior red row" observed="other red row"',
            "field=value expected=2 observed=99",
        )

        # A manifest with only cross-repository cases needs no donor-side checkout.
        only = {**spec, "row": "cross-only", "expectations": [cross]}
        self.assert_ok(self.repo.generate(only))
        self.assert_ok(self.repo.compare_routed("cross-only", None, assignment))
        # Two destination repositories in one manifest, each with its own checkout.
        second = {**cross, "case": "local-red", "rows": [bound("matterreg")],
                  "references": [self.repo.ref("donor-output", "vec/local-red.json")]}
        two = {**spec, "row": "cross-two", "expectations": [cross, second]}
        self.assert_ok(self.repo.generate(two))
        self.assert_ok(self.repo.check("cross-two"))
        matter = self.repo.private_dest()
        plant(matter, "projection.go", projection)
        plant(matter, Path(test_path).name, witness)
        self.assert_ok(self.repo.compare_routed("cross-two", None, assignment, ("matterreg", matter)))
        # The wrong checkout is a separate checkout with the other repository's content.
        wrong = self.repo.private_dest()
        plant(wrong, "projection.go", modbus_projection)
        plant(wrong, Path(test_path).name, witness)
        self.assert_fail(
            self.repo.compare_routed("cross-two", None, assignment, ("matterreg", wrong)),
            "case=local-red row=projection result=fail",
        )

        with self.subTest(binding="missing or ambiguous checkout"):
            self.assert_fail(self.repo.compare_routed(row, gateway), "checkout: modbusreg")
            self.assert_fail(self.repo.compare_routed(row, None, assignment), "checkout: gateway")
            self.assert_fail(
                self.repo.compare_routed(row, gateway, assignment, ("modbusreg", gateway)),
                "ambiguous-checkout: modbusreg",
            )
            self.assert_fail(
                self.repo.compare_routed(row, gateway, assignment, ("gateway", modbus)),
                "ambiguous-checkout: gateway",
            )
            self.assert_fail(
                self.repo.compare_routed(row, gateway, assignment, ("matterreg", matter)),
                "unused-checkout: matterreg",
            )
            self.assert_fail(
                self.repo.compare_routed(row, gateway, ("modbusreg", self.repo.root.parent / "absent-checkout")),
                "checkout: modbusreg",
            )
            self.assert_fail(self.repo.run(
                "compare", "--manifest", str(self.repo.manifest_path(row)),
                "--destination", str(gateway), "--repository-checkout", "modbusreg",
            ))

        for field, value in (
            ("path", "dest/unsealed_test.go"),
            ("repository", "other-repository"),
            ("repository", "gateway"),
            ("test", ""),
        ):
            with self.subTest(destination_field=field, value=value):
                changed = json.loads(self.repo.manifest_path(row).read_text(encoding="utf-8"))
                entry = next(item for item in changed["destinations"] if item["case"] == "local-blue")
                entry[field] = value
                changed_path = self.repo.manifest_path(row).with_name("changed-cross.json")
                changed_path.write_text(json.dumps(changed), encoding="utf-8")
                self.assert_fail(self.repo.check(row, manifest=changed_path), "invalid-destination")
                self.assert_fail(
                    self.repo.compare_routed(row, gateway, assignment, manifest=changed_path),
                    "invalid-destination case=local-blue row=projection assertion=row-output",
                )
        # The retained case keeps its same-repository rule.
        changed = json.loads(self.repo.manifest_path(row).read_text(encoding="utf-8"))
        next(item for item in changed["destinations"] if item["case"] == "local-red")["repository"] = "modbusreg"
        changed_path = self.repo.manifest_path(row).with_name("changed-retained-cross.json")
        changed_path.write_text(json.dumps(changed), encoding="utf-8")
        self.assert_fail(self.repo.check(row, manifest=changed_path), "invalid-destination case=local-red")

        # The recorded test is found only in the repository the case names.
        (modbus / "dest" / Path(test_path).name).rename(modbus / "dest" / "relocated_test.go")
        self.assert_fail(
            self.repo.compare_routed(row, gateway, assignment), f"absent: modbusreg:{test_path}",
        )
        (modbus / "dest" / "relocated_test.go").rename(modbus / "dest" / Path(test_path).name)

        # Only the routed checkout is mutated; the donor-side checkout keeps the same test.
        for original, changed_text, problem in (
            ("func TestProjection(", "func TestRelocatedProjection(", "not-executed"),
            ("    key := \"red\"\n", "    t.Skip(\"synthetic skip\")\n    key := \"red\"\n", "not-executed"),
            ('"selector", key)', '"selector", "wrong")', "input-mismatch"),
            ("}\n}", "}\n    t.Fail()\n}", "field=execution_status expected=0 observed=1"),
        ):
            with self.subTest(mutation=problem, changed=changed_text):
                mutated = witness.replace(original, changed_text)
                self.assertNotEqual(mutated, witness)
                plant(modbus, Path(test_path).name, mutated)
                failed = self.repo.compare_routed(row, gateway, assignment)
                self.assert_fail(failed, problem)
                self.assertIn("case=local-red row=projection result=pass", failed.stdout)
                self.assertNotIn("case=local-blue row=projection result=pass", failed.stdout)
        plant(modbus, Path(test_path).name, witness)

        plant(modbus, "projection.go", modbus_projection.replace('return "prior blue row", 2', 'return "prior blue row", 3'))
        changed_value = self.repo.compare_routed(row, gateway, assignment)
        self.assert_fail(
            changed_value, "field=value expected=2 observed=3", "case=local-blue row=projection result=fail",
        )
        self.assertIn("case=local-red row=projection result=pass", changed_value.stdout)
        # A donor-side value change is not hidden by the other checkout.
        plant(modbus, "projection.go", modbus_projection)
        plant(gateway, "projection.go", projection.replace('return "prior red row", nil', 'return "prior red row", 5'))
        donor_changed = self.repo.compare_routed(row, gateway, assignment)
        self.assert_fail(donor_changed, "case=local-red row=projection result=fail")
        self.assertIn("case=local-blue row=projection result=pass", donor_changed.stdout)

        # An approval for another case does not cover the changed value.
        plant(gateway, "projection.go", gateway_projection)
        plant(modbus, "projection.go", modbus_projection.replace('return "prior blue row", 2', 'return "prior blue row", 3'))
        # The approval below has the same field and the same old and new text as the observed
        # change; only its case differs, so the case alone decides whether it applies.
        approved = self.repo.base(
            "cross-approved", expectations=[retained, cross],
            expected_differences=[{**self.repo.difference("vec/diff-value-local-red.json")}],
        )
        self.assert_ok(self.repo.generate(approved))
        self.assert_fail(
            self.repo.compare_routed("cross-approved", gateway, assignment),
            "field=value expected=2 observed=3", "case=local-blue row=projection result=fail",
        )
        # The same approval written for the changed case covers a numeric 2 -> 3 change.
        matching = self.repo.base(
            "cross-approved-own", expectations=[retained, cross],
            expected_differences=[{**self.repo.difference("vec/diff-value-local-blue.json")}],
        )
        self.assert_ok(self.repo.generate(matching))
        self.assert_ok(self.repo.compare_routed("cross-approved-own", gateway, assignment))

    def test_cross_repository_distinct_repositories_never_share_one_checkout(self) -> None:
        row = "cross-shared"
        test_path = "dest/projection_test.go"

        def bound(repository: str) -> dict:
            return {
                "row": "projection", "assertion": "row-output",
                "destination": {"repository": repository, "path": test_path, "test": "TestProjection"},
            }

        retained = {
            "case": "local-red", "kind": "retained", "rows": [bound("gateway")],
            "references": [self.repo.ref("donor-output", "vec/local-red.json")],
        }
        cross = {
            "case": "local-blue", "kind": "cross-repository", "rows": [bound("modbusreg")],
            "references": [self.repo.ref("donor-output", "vec/local-blue.json")],
        }
        second = {**cross, "case": "local-red", "rows": [bound("matterreg")],
                  "references": [self.repo.ref("donor-output", "vec/local-red.json")]}
        self.assert_ok(self.repo.generate(self.repo.base(row, expectations=[retained, cross])))
        self.assert_ok(self.repo.generate(self.repo.base("cross-shared-two", expectations=[cross, second])))
        witness = r'''package dest

import ("encoding/json"; "fmt"; "os"; "testing")

func TestProjection(t *testing.T) {
    key := "red"
    var expected any
    if os.Getenv("MANIFEST_CASE") == "local-blue" {
        key, expected = "blue", 2
    }
    note, value := Moved(key)
    fmt.Printf("MANIFEST_RESULT case=local-%s row=projection assertion=row-output\n", key)
    fmt.Printf("MANIFEST_INPUT raw={%q:%q}\n", "selector", key)
    for _, field := range []map[string]any{
        {"field": "note", "expected": "prior " + key + " row", "observed": note},
        {"field": "value", "expected": expected, "observed": value},
    } {
        data, err := json.Marshal(field)
        if err != nil { t.Fatal(err) }
        fmt.Printf("MANIFEST_FIELD %s\n", data)
    }
}
'''
        projection = LOCAL_PROJECTION.replace("package local", "package dest")

        def checkout() -> Path:
            path = self.repo.private_dest()
            plant(path, "projection.go", projection)
            plant(path, Path(test_path).name, witness)
            return path

        gateway, modbus, matter = checkout(), checkout(), checkout()
        # Positive control: the same test path and name in separate real checkouts.
        self.assert_ok(self.repo.compare_routed(row, gateway, ("modbusreg", modbus)))
        # One checkout for the donor and a routed repository is refused before any test runs.
        for label, args in (
            ("same directory", (gateway, ("modbusreg", gateway))),
            ("symlink", (gateway, ("modbusreg", self._link(gateway)))),
            ("dotted spelling", (gateway, ("modbusreg", gateway / "dest" / ".."))),
        ):
            with self.subTest(donor_collision=label):
                failed = self.repo.compare_routed(row, *args[:1], args[1])
                self.assert_fail(failed, "ambiguous-checkout: modbusreg")
                self.assertNotIn("outcome assertion=", failed.stdout)
                self.assertNotIn("route case=", failed.stdout)
        # Two routed repositories in one directory are refused, directly or by symlink.
        for label, other in (("same directory", modbus), ("symlink", self._link(modbus))):
            with self.subTest(routed_collision=label):
                failed = self.repo.compare_routed(
                    "cross-shared-two", None, ("modbusreg", modbus), ("matterreg", other),
                )
                self.assert_fail(failed, "ambiguous-checkout: modbusreg", "ambiguous-checkout: matterreg")
                self.assertNotIn("outcome assertion=", failed.stdout)
        self.assert_ok(self.repo.compare_routed(
            "cross-shared-two", None, ("modbusreg", modbus), ("matterreg", matter),
        ))
        # Two spellings of one repository assigned to one checkout stay one valid assignment.
        self.assert_ok(self.repo.compare_routed(
            row, gateway, ("modbusreg", modbus), ("helianthus-modbusreg", self._link(modbus)),
        ))
        # A nonexistent assignment is still reported as a missing checkout.
        self.assert_fail(
            self.repo.compare_routed(row, gateway, ("modbusreg", self.repo.root.parent / "absent-checkout")),
            "checkout: modbusreg",
        )

    def _link(self, target: Path) -> Path:
        link = self.repo.root.parent / f"link-{len(list(self.repo.root.parent.glob('link-*')))}"
        link.symlink_to(target, target_is_directory=True)
        return link

    def test_cross_repository_pinned_phrase_is_data_and_a_missing_test_is_not_executed(self) -> None:
        row = "cross-phrase"
        cross = {
            "case": "local-blue", "kind": "cross-repository",
            "rows": [{
                "row": "projection", "assertion": "row-output",
                "destination": {"repository": "modbusreg", "path": "dest/projection_test.go", "test": "TestProjection"},
            }],
            "references": [self.repo.ref("donor-output", "vec/local-blue.json")],
        }
        self.assert_ok(self.repo.generate(self.repo.base(row, expectations=[cross])))
        records = (
            'fmt.Printf("MANIFEST_RESULT case=local-blue row=projection assertion=row-output\\n")\n'
            'fmt.Printf("MANIFEST_INPUT raw={%q:%q}\\n", "selector", "blue")\n'
            'fmt.Println(`MANIFEST_FIELD {"field":"note","expected":"prior blue row","observed":"prior blue row"}`)\n'
            'fmt.Println(`MANIFEST_FIELD {"field":"value","expected":2,"observed":2}`)\n'
        )

        def checkout(body: str, name: str = "TestProjection") -> Path:
            path = self.repo.private_dest()
            plant(path, "projection.go", LOCAL_PROJECTION.replace("package local", "package dest"))
            plant(path, "projection_test.go", (
                'package dest\n\nimport ("fmt"; "testing")\n\nvar _ = fmt.Sprint\n\n'
                f"func {name}(t *testing.T) {{\n" + body + "}\n"
            ))
            return path

        phrase = 'fmt.Println(`MANIFEST_NOTE {"field":"detail","observed":"no tests to run"}`)\n'
        passed = self.repo.compare_routed(row, None, ("modbusreg", checkout(phrase + records)))
        self.assert_ok(passed)
        self.assertIn("case=local-blue row=projection result=pass", passed.stdout)
        # Controls: the same body under another name, or skipped, was not executed.
        for label, path in (
            ("renamed", checkout(phrase + records, "TestOther")),
            ("skipped", checkout('t.Skip("synthetic")\n' + phrase + records)),
        ):
            with self.subTest(control=label):
                failed = self.repo.compare_routed(row, None, ("modbusreg", path))
                self.assert_fail(failed, "not-executed case=local-blue row=projection assertion=row-output")

    def test_cross_repository_witness_belongs_to_the_recorded_test(self) -> None:
        row = "cross-namesake"
        test_path = "dest/projection_test.go"
        cross = {
            "case": "local-blue", "kind": "cross-repository",
            "rows": [{
                "row": "projection", "assertion": "row-output",
                "destination": {"repository": "modbusreg", "path": test_path, "test": "TestProjection"},
            }],
            "references": [self.repo.ref("donor-output", "vec/local-blue.json")],
        }
        self.assert_ok(self.repo.generate(self.repo.base(row, expectations=[cross])))

        def witness(package: str, skip: bool = False, build: str = "") -> str:
            body = '    t.Skip("synthetic skip")\n' if skip else ""
            return (
                f"{build}package {package}\n\n"
                'import ("encoding/json"; "fmt"; "testing")\n\n'
                "func TestProjection(t *testing.T) {\n" + body +
                '    fmt.Printf("MANIFEST_RESULT case=local-blue row=projection assertion=row-output\\n")\n'
                '    fmt.Printf("MANIFEST_INPUT raw={%q:%q}\\n", "selector", "blue")\n'
                '    for _, field := range []map[string]any{\n'
                '        {"field": "note", "expected": "prior blue row", "observed": "prior blue row"},\n'
                '        {"field": "value", "expected": 2, "observed": 2},\n'
                '    } {\n'
                '        data, err := json.Marshal(field)\n'
                '        if err != nil { t.Fatal(err) }\n'
                '        fmt.Printf("MANIFEST_FIELD %s\\n", data)\n'
                '    }\n'
                '}\n'
            )

        def checkout(recorded: str, namesake: str | None) -> Path:
            path = self.repo.private_dest()
            plant(path, "projection.go", LOCAL_PROJECTION.replace("package local", "package dest"))
            plant(path, "projection_test.go", recorded)
            if namesake is not None:
                plant(path, "namesake_test.go", namesake)
            return path

        # Positive controls: the recorded test alone, in the package and as an external test package.
        for package in ("dest", "dest_test"):
            with self.subTest(positive=package):
                alone = checkout(witness(package), None)
                self.assert_ok(self.repo.compare_routed(row, None, ("modbusreg", alone)))
        # The recorded test is skipped and a namesake in the external test package supplies the witness.
        skipped = checkout(witness("dest", skip=True), witness("dest_test"))
        self.assert_fail(
            self.repo.compare_routed(row, None, ("modbusreg", skipped)),
            "not-executed case=local-blue row=projection assertion=row-output test=TestProjection",
        )
        # The namesake in the package itself cannot share a name, so it is the external one that is refused
        # even when the recorded file runs and passes: one execution must supply the witness.
        both = checkout(witness("dest"), witness("dest_test"))
        self.assert_fail(self.repo.compare_routed(row, None, ("modbusreg", both)), "not-executed case=local-blue")
        # The recorded file is excluded from the build and only its namesake would run.
        excluded = checkout(witness("dest", build="//go:build never\n\n"), witness("dest_test"))
        self.assert_fail(self.repo.compare_routed(row, None, ("modbusreg", excluded)), "not-executed case=local-blue")

    def test_cross_repository_parent_result_is_its_own_top_level_record(self) -> None:
        row = "cross-parent"
        cross = {
            "case": "local-blue", "kind": "cross-repository",
            "rows": [{
                "row": "projection", "assertion": "row-output",
                "destination": {"repository": "modbusreg", "path": "dest/projection_test.go", "test": "TestProjection"},
            }],
            "references": [self.repo.ref("donor-output", "vec/local-blue.json")],
        }
        self.assert_ok(self.repo.generate(self.repo.base(row, expectations=[cross])))

        def witness(finish: str) -> str:
            return (
                "package dest\n\n"
                'import ("encoding/json"; "fmt"; "testing")\n\n'
                "func TestProjection(t *testing.T) {\n"
                '    fmt.Printf("MANIFEST_RESULT case=local-blue row=projection assertion=row-output\\n")\n'
                '    fmt.Printf("MANIFEST_INPUT raw={%q:%q}\\n", "selector", "blue")\n'
                '    for _, field := range []map[string]any{\n'
                '        {"field": "note", "expected": "prior blue row", "observed": "prior blue row"},\n'
                '        {"field": "value", "expected": 2, "observed": 2},\n'
                '    } {\n'
                '        data, err := json.Marshal(field)\n'
                '        if err != nil { t.Fatal(err) }\n'
                '        fmt.Printf("MANIFEST_FIELD %s\\n", data)\n'
                '    }\n'
                '    t.Run("probe", func(t *testing.T) {})\n' + finish +
                '}\n'
            )

        def checkout(source: str) -> Path:
            path = self.repo.private_dest()
            plant(path, "projection.go", LOCAL_PROJECTION.replace("package local", "package dest"))
            plant(path, "projection_test.go", source)
            return path

        # The parent passes its child: the identical witness is accepted.
        self.assert_ok(self.repo.compare_routed(row, None, ("modbusreg", checkout(witness("")))))
        # The parent emits the same witness and passes its child, then skips: its own record is SKIP,
        # and the child's PASS record cannot stand in for it.
        skipped = self.repo.compare_routed(
            row, None, ("modbusreg", checkout(witness('    t.Skip("parent skipped")\n'))),
        )
        self.assert_fail(
            skipped, "not-executed case=local-blue row=projection assertion=row-output test=TestProjection",
        )
        self.assertNotIn("compare: ok", skipped.stdout)

    def test_cross_repository_witness_comes_only_from_the_named_test_events(self) -> None:
        row = "cross-events"
        cross = {
            "case": "local-blue", "kind": "cross-repository",
            "rows": [{
                "row": "projection", "assertion": "row-output",
                "destination": {"repository": "modbusreg", "path": "dest/projection_test.go", "test": "TestProjection"},
            }],
            "references": [self.repo.ref("donor-output", "vec/local-blue.json")],
        }
        self.assert_ok(self.repo.generate(self.repo.base(row, expectations=[cross])))
        records = (
            'fmt.Printf("MANIFEST_RESULT case=local-blue row=projection assertion=row-output\\n")\n'
            'fmt.Printf("MANIFEST_INPUT raw={%q:%q}\\n", "selector", "blue")\n'
            'fmt.Println(`MANIFEST_FIELD {"field":"note","expected":"prior blue row","observed":"prior blue row"}`)\n'
            'fmt.Println(`MANIFEST_FIELD {"field":"value","expected":2,"observed":2}`)\n'
        )

        def checkout(setup: str = "", body: str = "", teardown: str = "", extra: str = "") -> Path:
            path = self.repo.private_dest()
            plant(path, "projection.go", LOCAL_PROJECTION.replace("package local", "package dest"))
            main = ""
            if teardown:
                main = (
                    "func TestMain(m *testing.M) {\n    code := m.Run()\n" + teardown +
                    "    os.Exit(code)\n}\n\n"
                )
            plant(path, "projection_test.go", (
                'package dest\n\nimport ("fmt"; "os"; "testing")\n\nvar _ = os.Exit\n\n'
                + (f"func init() {{\n{setup}}}\n\n" if setup else "") + main + extra +
                "func TestProjection(t *testing.T) {\n" + body + "}\n"
            ))
            return path

        # Positive control: the records written inside the named test, including one split across writes.
        split = records.replace(
            'fmt.Printf("MANIFEST_RESULT case=local-blue row=projection assertion=row-output\\n")\n',
            'fmt.Print("MANIFEST_RES")\n fmt.Print("ULT case=local-blue row=projection assertion=row-output\\n")\n',
        )
        self.assertNotEqual(split, records)
        for label, body in (("whole", records), ("split", split)):
            with self.subTest(inside=label):
                self.assert_ok(self.repo.compare_routed(row, None, ("modbusreg", checkout(body=body))))
        # The identical records from package setup, before the test starts, give an empty named test no credit.
        for label, kwargs in (
            ("init", {"setup": records}),
            ("teardown", {"teardown": records}),
        ):
            with self.subTest(outside=label):
                failed = self.repo.compare_routed(row, None, ("modbusreg", checkout(**kwargs)))
                self.assert_fail(failed, "not-executed case=local-blue row=projection assertion=row-output")
                self.assertNotIn("compare: ok", failed.stdout)
        # Records of a subtest or of a sibling test are not records of the named test.
        subtest = checkout(body='    t.Run("inner", func(t *testing.T) {\n' + records + "    })\n")
        failed = self.repo.compare_routed(row, None, ("modbusreg", subtest))
        self.assert_fail(failed, "not-executed case=local-blue row=projection assertion=row-output")
        sibling = checkout(extra="func TestProjectionSibling(t *testing.T) {\n" + records + "}\n\n")
        failed = self.repo.compare_routed(row, None, ("modbusreg", sibling))
        self.assert_fail(failed, "not-executed case=local-blue row=projection assertion=row-output")
        # Setup records beside a complete witness are not mixed into its result either.
        doubled = self.repo.compare_routed(
            row, None, ("modbusreg", checkout(setup=records, body=records)),
        )
        self.assert_ok(doubled)

    def test_cross_repository_marker_text_inside_a_record_is_data(self) -> None:
        row = "cross-embedded"
        cross = {
            "case": "local-blue", "kind": "cross-repository",
            "rows": [{
                "row": "projection", "assertion": "row-output",
                "destination": {"repository": "modbusreg", "path": "dest/projection_test.go", "test": "TestProjection"},
            }],
            "references": [self.repo.ref("donor-output", "vec/local-blue.json")],
        }
        self.assert_ok(self.repo.generate(self.repo.base(row, expectations=[cross])))
        result = "MANIFEST_RESULT case=local-blue row=projection assertion=row-output"
        genuine_result = f'fmt.Printf("{result}\\n")\n'
        genuine_log = f't.Log("{result}")\n'
        genuine_input = 'fmt.Printf("MANIFEST_INPUT raw={%q:%q}\\n", "selector", "blue")\n'
        fields = (
            'fmt.Println(`MANIFEST_FIELD {"field":"note","expected":"prior blue row","observed":"prior blue row"}`)\n'
            'fmt.Println(`MANIFEST_FIELD {"field":"value","expected":2,"observed":2}`)\n'
        )
        # A pinned-looking field that holds the text of a result, an input and another field.
        embedded = (
            'fmt.Println(`MANIFEST_FIELD {"field":"detail","expected":"x","observed":"'
            + result + ' MANIFEST_INPUT raw={\\"selector\\":\\"other\\"} MANIFEST_FIELD {}"}`)\n'
            'fmt.Println(`MANIFEST_NOTE ' + result + '`)\n'
        )

        def checkout(body: str) -> Path:
            path = self.repo.private_dest()
            plant(path, "projection.go", LOCAL_PROJECTION.replace("package local", "package dest"))
            plant(path, "projection_test.go", (
                'package dest\n\nimport ("fmt"; "testing")\n\nvar _ = fmt.Sprint\n\n'
                "func TestProjection(t *testing.T) {\n" + body + "}\n"
            ))
            return path

        # The record boundary is the first marker: the real Go log prefix and plain output are both records.
        for label, head in (("plain", genuine_result), ("log prefix", genuine_log)):
            with self.subTest(genuine=label):
                self.assert_ok(self.repo.compare_routed(
                    row, None, ("modbusreg", checkout(head + genuine_input + fields)),
                ))
        # Embedded marker text beside genuine records is data and adds no record.
        # The detail field is not pinned, so only its embedded text is under test here.
        with self.subTest(embedded="with a genuine result"):
            passed = self.repo.compare_routed(
                row, None, ("modbusreg", checkout(genuine_result + genuine_input + fields + embedded)),
            )
            self.assertNotIn("not-executed", passed.stdout)
            self.assertNotIn("input-mismatch", passed.stdout)
        # Without the genuine result the embedded text must not stand in for it.
        only_result = (
            'fmt.Println(`MANIFEST_FIELD {"field":"detail","expected":"x","observed":"' + result + ' "}`)\n'
        )
        for label, body in (
            ("field", genuine_input + fields + only_result),
            ("log prefix", genuine_input + fields + only_result.replace("fmt.Println(`", "t.Log(`")),
            ("mixed", genuine_input + fields + embedded),
        ):
            with self.subTest(embedded="without a genuine result", where=label):
                failed = self.repo.compare_routed(row, None, ("modbusreg", checkout(body)))
                self.assert_fail(failed, "not-executed case=local-blue row=projection assertion=row-output")
                self.assertNotIn("result=pass", failed.stdout)
                self.assertNotIn("compare: ok", failed.stdout)

    def test_cross_repository_records_are_framed_at_the_start_of_the_message(self) -> None:
        row = "cross-framed"
        cross = {
            "case": "local-blue", "kind": "cross-repository",
            "rows": [{
                "row": "projection", "assertion": "row-output",
                "destination": {"repository": "modbusreg", "path": "dest/projection_test.go", "test": "TestProjection"},
            }],
            "references": [self.repo.ref("donor-output", "vec/local-blue.json")],
        }
        self.assert_ok(self.repo.generate(self.repo.base(row, expectations=[cross])))
        result = "MANIFEST_RESULT case=local-blue row=projection assertion=row-output"
        genuine_result = f'fmt.Printf("{result}\\n")\n'
        genuine_input = 'fmt.Printf("MANIFEST_INPUT raw={%q:%q}\\n", "selector", "blue")\n'
        fields = (
            'fmt.Println(`MANIFEST_FIELD {"field":"note","expected":"prior blue row","observed":"prior blue row"}`)\n'
            'fmt.Println(`MANIFEST_FIELD {"field":"value","expected":2,"observed":2}`)\n'
        )

        def checkout(body: str) -> Path:
            path = self.repo.private_dest()
            plant(path, "projection.go", LOCAL_PROJECTION.replace("package local", "package dest"))
            plant(path, "projection_test.go", (
                'package dest\n\nimport ("fmt"; "testing")\n\nvar _ = fmt.Sprint\n\n'
                "func TestProjection(t *testing.T) {\n" + body + "}\n"
            ))
            return path

        # Controls: column zero, the four-space indent and the t.Log source prefix are framed.
        for label, head in (
            ("plain", genuine_result),
            ("indent", f'fmt.Println("    {result}")\n'),
            ("log prefix", f't.Log("{result}")\n'),
            ("indented location", f'fmt.Println("    witness_test.go:35: {result}")\n'),
        ):
            with self.subTest(genuine=label):
                self.assert_ok(self.repo.compare_routed(
                    row, None, ("modbusreg", checkout(head + genuine_input + fields)),
                ))
        # A diagnostic or continuation that spells a result marker is not the result record.
        for label, head in (
            ("unindented location", f'fmt.Println("witness_test.go:35: {result}")\n'),
            ("unindented unknown location", f'fmt.Println("???:35: {result}")\n'),
            ("plain prose", f'fmt.Println("no result produced, expected: {result}")\n'),
            ("logged prose", f't.Log("no result produced, expected: {result}")\n'),
            ("continuation", f't.Log("first line\\n{result}")\n'),
            ("quoted payload", f't.Log("MANIFEST_NOTE {result}")\n'),
        ):
            with self.subTest(prose=label):
                failed = self.repo.compare_routed(row, None, ("modbusreg", checkout(head + genuine_input + fields)))
                self.assert_fail(failed, "not-executed case=local-blue row=projection assertion=row-output")
                self.assertNotIn("result=pass", failed.stdout)
                self.assertNotIn("compare: ok", failed.stdout)
        # A framed field record that is broken fails the comparison even beside every pinned field.
        broken = {
            "invalid json": 'MANIFEST_FIELD {"field":"extra","expected":',
            "wrong shape": 'MANIFEST_FIELD ["extra"]',
            "no field name": 'MANIFEST_FIELD {"expected":"a","observed":"b"}',
            "no observed": 'MANIFEST_FIELD {"field":"extra","expected":"a"}',
        }
        for name, line in broken.items():
            for label, emit in (
                ("plain", f"fmt.Println(`{line}`)\n"),
                ("log prefix", f"t.Log(`{line}`)\n"),
            ):
                with self.subTest(broken=name, output=label):
                    failed = self.repo.compare_routed(
                        row, None,
                        ("modbusreg", checkout(genuine_result + genuine_input + fields + emit)),
                    )
                    self.assert_fail(failed, "malformed-record case=local-blue row=projection assertion=row-output")
                    self.assertNotIn("result=pass", failed.stdout)
                    self.assertNotIn("compare: ok", failed.stdout)
        # A broken-looking text that is not framed stays prose and does not fail the comparison.
        with self.subTest(broken="prose"):
            prose = 'fmt.Println("see MANIFEST_FIELD {broken")\n'
            self.assert_ok(self.repo.compare_routed(
                row, None, ("modbusreg", checkout(genuine_result + genuine_input + fields + prose)),
            ))

    def _routed_probe(
        self, row: str, vector: str = "vec/local-blue.json",
    ) -> tuple[str, str, str, object]:
        cross = {
            "case": "local-blue", "kind": "cross-repository",
            "rows": [{
                "row": "projection", "assertion": "row-output",
                "destination": {"repository": "modbusreg", "path": "dest/projection_test.go", "test": "TestProjection"},
            }],
            "references": [self.repo.ref("donor-output", vector)],
        }
        self.assert_ok(self.repo.generate(self.repo.base(row, expectations=[cross])))
        result = 'fmt.Println("MANIFEST_RESULT case=local-blue row=projection assertion=row-output")\n'
        given = 'fmt.Printf("MANIFEST_INPUT raw={%q:%q}\\n", "selector", "blue")\n'
        fields = (
            'fmt.Println(`MANIFEST_FIELD {"field":"note","expected":"prior blue row","observed":"prior blue row"}`)\n'
            'fmt.Println(`MANIFEST_FIELD {"field":"value","expected":2,"observed":2}`)\n'
        )

        def checkout(body: str) -> Path:
            path = self.repo.private_dest()
            plant(path, "projection.go", LOCAL_PROJECTION.replace("package local", "package dest"))
            plant(path, "projection_test.go", (
                'package dest\n\nimport ("fmt"; "testing")\n\nvar _ = fmt.Sprint\n\n'
                "func TestProjection(t *testing.T) {\n" + body + "}\n"
            ))
            return path

        return result, given, fields, checkout

    def test_cross_repository_record_with_a_repeated_member_name_is_malformed(self) -> None:
        row = "cross-duplicate-member"
        result, given, fields, checkout = self._routed_probe(row)
        note = 'fmt.Println(`MANIFEST_FIELD {"field":"note","expected":"prior blue row","observed":"prior blue row"}`)\n'

        def run(body: str) -> subprocess.CompletedProcess[str]:
            return self.repo.compare_routed(row, None, ("modbusreg", checkout(body)))

        # Controls: distinct names at every depth, including real nulls, keep passing.
        self.assert_ok(run(result + given + fields))
        self.assert_ok(run(
            result + given + note
            + 'fmt.Println(`MANIFEST_FIELD {"field":"value","expected":2,"observed":2,"detail":{"a":{"b":null},"c":"x"}}`)\n'
        ))
        repeated = {
            "observed": '{"field":"value","expected":2,"observed":99,"observed":2}',
            "expected": '{"field":"value","expected":7,"expected":2,"observed":2}',
            "field": '{"field":"other","field":"value","expected":2,"observed":2}',
            "nested": '{"field":"value","expected":2,"observed":2,"detail":{"a":1,"a":2}}',
            "nested in array": '{"field":"value","expected":2,"observed":2,"detail":[{"a":1,"a":1}]}',
            "nested observed": '{"field":"value","expected":2,"observed":{"x":1,"x":2}}',
        }
        for name, record in repeated.items():
            with self.subTest(repeated=name):
                failed = run(result + given + note + f"fmt.Println(`MANIFEST_FIELD {record}`)\n")
                self.assert_fail(failed, "malformed-record case=local-blue row=projection assertion=row-output")
                self.assertNotIn("result=pass", failed.stdout)
                self.assertNotIn("compare: ok", failed.stdout)
        # An extra record after the complete pin set is not lost either.
        with self.subTest(repeated="extra after pins"):
            failed = run(
                result + given + fields
                + 'fmt.Println(`MANIFEST_FIELD {"field":"extra","expected":"a","observed":"a","observed":"b"}`)\n'
            )
            self.assert_fail(failed, "malformed-record case=local-blue row=projection assertion=row-output")
            self.assertNotIn("compare: ok", failed.stdout)
        # The recorded input object is judged the same way.
        with self.subTest(repeated="input"):
            failed = run(
                result + 'fmt.Println(`MANIFEST_INPUT raw={"selector":"red","selector":"blue"}`)\n' + fields
            )
            self.assert_fail(failed, "input-mismatch case=local-blue row=projection assertion=row-output")
            self.assertNotIn("compare: ok", failed.stdout)

    def test_cross_repository_numbers_keep_their_decimal_value(self) -> None:
        row = "cross-exact-number"
        result, given, _fields, checkout = self._routed_probe(row, "vec/local-precise.json")
        note = 'fmt.Println(`MANIFEST_FIELD {"field":"note","expected":"prior blue row","observed":"prior blue row"}`)\n'
        value = 'fmt.Println(`MANIFEST_FIELD {"field":"value","expected":2,"observed":2}`)\n'

        def record(ratio: str, edge: str = "1.0000000000000002", expected: str = "1.0000000000000002") -> str:
            return (
                note + value
                + f'fmt.Println(`MANIFEST_FIELD {{"field":"ratio","expected":{expected},"observed":{ratio}}}`)\n'
                + 'fmt.Println(`MANIFEST_FIELD {"field":"series","expected":[0.5,{"edge":1.0000000000000002}],'
                + f'"observed":[0.5,{{"edge":{edge}}}]}}`)\n'
            )

        def run(body: str) -> subprocess.CompletedProcess[str]:
            return self.repo.compare_routed(row, None, ("modbusreg", checkout(result + given + body)))

        # Identical values pass, however the same number is spelled.
        for ratio, edge in (
            ("1.0000000000000002", "1.0000000000000002"),
            ("1.00000000000000020", "1.0000000000000002e0"),
            ("10000000000000002e-16", "0.10000000000000002e1"),
        ):
            with self.subTest(same=ratio):
                self.assert_ok(run(record(ratio, edge)))
        # A distinct decimal that rounds to the same binary float is a change.
        for label, body in (
            ("field", record("1.0000000000000003")),
            ("nested", record("1.0000000000000002", edge="1.0000000000000003")),
            ("expected", record("1.0000000000000002", expected="1.0000000000000003")),
        ):
            with self.subTest(close=label):
                failed = run(body)
                self.assert_fail(failed, "case=local-blue row=projection result=fail")
                self.assertNotIn("result=pass", failed.stdout)
                self.assertNotIn("compare: ok", failed.stdout)
        # The diagnostic keeps the expected and the observed value apart.
        changed = run(record("1.0000000000000003"))
        self.assertIn("field assertion=row-output field=ratio expected=1.0000000000000002 observed=1.0000000000000003", changed.stdout)
        # A quoted number is not the number.
        failed = run(record('"1.0000000000000002"'))
        self.assertNotIn("compare: ok", failed.stdout)

    def test_cross_repository_donor_numbers_keep_every_digit_from_the_donor_bytes(self) -> None:
        row = "cross-donor-digits"
        cross = {
            "case": "local-blue", "kind": "cross-repository",
            "rows": [{
                "row": "projection", "assertion": "row-output",
                "destination": {"repository": "modbusreg", "path": "dest/projection_test.go", "test": "TestProjection"},
            }],
            "references": [self.repo.ref("donor-output", "vec/local-exact.json")],
        }
        self.assert_ok(self.repo.generate(self.repo.base(row, expectations=[cross])))
        # The persisted manifest keeps the donor's own digits, not the nearest binary float.
        stored = self.repo.manifest_path(row).read_text(encoding="utf-8")
        for token in (
            '"ratio": 1.0000000000000003', '"edge": 1.0000000000000003', '"id": 1.0000000000000003',
            '"tenth": 0.1,', '"fine": 0.100000000000000000000000000001', '"huge": 1E+400', '"whole": 7,',
        ):
            self.assertIn(token, stored)
        self.assertNotIn("1.0000000000000002", stored)
        self.assert_ok(self.repo.check(row))
        # The recorded source key is the donor key, nested numbers included.
        self.assertIn('"raw": "{\\"selector\\":\\"blue\\",\\"tags\\":[{\\"id\\":1.0000000000000003}]}"', stored)

        given = (
            'fmt.Println(`MANIFEST_INPUT raw={"selector":"blue","tags":[{"id":1.0000000000000003}]}`)\n'
        )
        result = 'fmt.Println("MANIFEST_RESULT case=local-blue row=projection assertion=row-output")\n'
        note = 'fmt.Println(`MANIFEST_FIELD {"field":"note","expected":"prior blue row","observed":"prior blue row"}`)\n'

        def body(
            ratio: str = "1.0000000000000003", edge: str = "1.0000000000000003", tenth: str = "0.1",
            fine: str = "0.100000000000000000000000000001", huge: str = "1e400", whole: str = "7",
            expected_ratio: str = "1.0000000000000003", source: str = "1.0000000000000003",
        ) -> str:
            def field(name: str, expected: str, observed: str) -> str:
                return (
                    f'fmt.Println(`MANIFEST_FIELD {{"field":"{name}","expected":{expected},"observed":{observed}}}`)\n'
                )

            return (
                result + given.replace("1.0000000000000003", source) + note
                + field("value", "2", "2")
                + field("ratio", expected_ratio, ratio)
                + field("tenth", "0.1", tenth)
                + field("fine", "0.100000000000000000000000000001", fine)
                + field("huge", "1e400", huge)
                + field("whole", "7", whole)
                + 'fmt.Println(`MANIFEST_FIELD {"field":"series","expected":[0.5,{"edge":1.0000000000000003}],'
                + f'"observed":[0.5,{{"edge":{edge}}}]}}`)\n'
            )

        def run(text: str) -> subprocess.CompletedProcess[str]:
            path = self.repo.private_dest()
            plant(path, "projection.go", LOCAL_PROJECTION.replace("package local", "package dest"))
            plant(path, "projection_test.go", (
                'package dest\n\nimport ("fmt"; "testing")\n\nvar _ = fmt.Sprint\n\n'
                "func TestProjection(t *testing.T) {\n" + text + "}\n"
            ))
            return self.repo.compare_routed(row, None, ("modbusreg", path))

        # The donor value matches itself, however the same number is spelled.
        self.assert_ok(run(body()))
        self.assert_ok(run(body(
            ratio="1.00000000000000030", edge="10000000000000003e-16", tenth="0.10",
            fine="0.1000000000000000000000000000010", huge="10e399", whole="7",
        )))
        # The rounded neighbour is a different value, in a field, in an array and in the source key.
        failures = {
            "ratio": (body(ratio="1.0000000000000002"), "field=ratio expected=1.0000000000000003 observed=1.0000000000000002"),
            "edge": (body(edge="1.0000000000000002"), "field=series"),
            "expected": (body(expected_ratio="1.0000000000000002"), "field=ratio"),
            "above": (body(ratio="1.0000000000000004"), "field=ratio"),
            "long fraction": (
                body(tenth="0.100000000000000000000000000001"),
                "field=tenth expected=0.1 observed=0.100000000000000000000000000001",
            ),
            "short fraction": (
                body(fine="0.1"),
                "field=fine expected=0.100000000000000000000000000001 observed=0.1",
            ),
            "exponent": (body(huge="1e399"), "field=huge expected=1E+400 observed=1E+399"),
            "quoted": (body(ratio='"1.0000000000000003"'), "field=ratio"),
            "integer form": (body(whole="7.0"), "field=whole"),
        }
        for label, (text, diagnostic) in failures.items():
            with self.subTest(different=label):
                failed = run(text)
                self.assert_fail(failed, "case=local-blue row=projection result=fail", diagnostic)
                self.assertNotIn("result=pass", failed.stdout)
                self.assertNotIn("compare: ok", failed.stdout)
        with self.subTest(different="source key"):
            failed = run(body(source="1.0000000000000002"))
            self.assert_fail(failed, "input-mismatch case=local-blue row=projection assertion=row-output")

    def test_cross_repository_approval_compares_exact_numbers(self) -> None:
        cross = {
            "case": "local-blue", "kind": "cross-repository",
            "rows": [{
                "row": "projection", "assertion": "row-output",
                "destination": {"repository": "modbusreg", "path": "dest/projection_test.go", "test": "TestProjection"},
            }],
            "references": [self.repo.ref("donor-output", "vec/local-exact.json")],
        }
        result = 'fmt.Println("MANIFEST_RESULT case=local-blue row=projection assertion=row-output")\n'
        given = 'fmt.Println(`MANIFEST_INPUT raw={"selector":"blue","tags":[{"id":1.0000000000000003}]}`)\n'

        def witness(ratio: str) -> str:
            def field(name: str, value: str) -> str:
                return f'fmt.Println(`MANIFEST_FIELD {{"field":"{name}","expected":{value},"observed":{value}}}`)\n'

            return (
                result + given
                + field("note", '"prior blue row"') + field("value", "2")
                + f'fmt.Println(`MANIFEST_FIELD {{"field":"ratio","expected":1.0000000000000003,"observed":{ratio}}}`)\n'
                + field("tenth", "0.1") + field("fine", "0.100000000000000000000000000001")
                + field("huge", "1e400") + field("whole", "7")
                + 'fmt.Println(`MANIFEST_FIELD {"field":"series","expected":[0.5,{"edge":1.0000000000000003}],'
                + '"observed":[0.5,{"edge":1.0000000000000003}]}`)\n'
            )

        def run(row: str, approval: str, ratio: str) -> subprocess.CompletedProcess[str]:
            difference = {**self.repo.difference(f"vec/diff-ratio-{approval}.json")}
            self.assert_ok(self.repo.generate(
                self.repo.base(row, expectations=[cross], expected_differences=[difference]),
            ))
            path = self.repo.private_dest()
            plant(path, "projection.go", LOCAL_PROJECTION.replace("package local", "package dest"))
            plant(path, "projection_test.go", (
                'package dest\n\nimport ("fmt"; "testing")\n\nvar _ = fmt.Sprint\n\n'
                "func TestProjection(t *testing.T) {\n" + witness(ratio) + "}\n"
            ))
            return self.repo.compare_routed(row, None, ("modbusreg", path))

        # The approval's own digits are what it covers: 1.0000000000000003 -> 1.0000000000000002.
        approved = run("approval-down", "down", "1.0000000000000002")
        self.assert_ok(approved)
        self.assertIn("field=ratio expected=1.0000000000000003 observed=1.0000000000000002", approved.stdout)
        for row, approval, ratio in (
            ("approval-up", "up", "1.0000000000000002"),
            ("approval-wrong-old", "wrong-old", "1.0000000000000002"),
            ("approval-wrong-new", "wrong-new", "1.0000000000000002"),
            ("approval-rounded-observed", "down", "1.0000000000000004"),
        ):
            with self.subTest(approval=approval, observed=ratio):
                failed = run(row, approval, ratio)
                self.assert_fail(failed, "case=local-blue row=projection result=fail")
                self.assertNotIn("compare: ok", failed.stdout)

    def _prior_exact_case(self, kind: str, row: str, vector: str = "vec/local-exact.json") -> tuple[dict, list]:
        """One prior-output case of the given kind and the symbol move that kind needs."""
        repository = "modbusreg" if kind == "cross-repository" else "gateway"
        expectation = {
            "case": "local-blue", "kind": kind,
            "rows": [{
                "row": "projection", "assertion": "row-output",
                "destination": {"repository": repository, "path": "dest/projection_test.go", "test": "TestProjection"},
            }],
            "references": [self.repo.ref("donor-output", vector)],
        }
        moves = [self.repo.symbol(
            "local", "local/projection.go", "Moved", "dest/projection.go", repository="gateway",
        )] if kind == "local-move" else []
        return expectation, moves

    def test_prior_output_numbers_decode_exactly_in_every_comparison_mode(self) -> None:
        result = 'fmt.Println("MANIFEST_RESULT case=local-blue row=projection assertion=row-output")\n'
        given = 'fmt.Println(`MANIFEST_INPUT raw={"selector":"blue","tags":[{"id":1.0000000000000003}]}`)\n'
        note = 'fmt.Println(`MANIFEST_FIELD {"field":"note","expected":"prior blue row","observed":"prior blue row"}`)\n'

        def body(
            ratio: str = "1.0000000000000003", edge: str = "1.0000000000000003",
            expected: str = "1.0000000000000003", source: str = "1.0000000000000003",
        ) -> str:
            def field(name: str, expected_value: str, observed: str) -> str:
                return (
                    f'fmt.Println(`MANIFEST_FIELD {{"field":"{name}","expected":{expected_value},'
                    f'"observed":{observed}}}`)\n'
                )

            return (
                result + given.replace("1.0000000000000003", source) + note
                + field("value", "2", "2") + field("ratio", expected, ratio)
                + field("tenth", "0.1", "0.1") + field("fine", "0.100000000000000000000000000001", "0.100000000000000000000000000001")
                + field("huge", "1e400", "1e400") + field("whole", "7", "7")
                + 'fmt.Println(`MANIFEST_FIELD {"field":"series","expected":[0.5,{"edge":1.0000000000000003}],'
                + f'"observed":[0.5,{{"edge":{edge}}}]}}`)\n'
            )

        # One table for retained, local-move and cross-repository: the same decimal rule on both sides.
        passing = {
            "identical": body(),
            "respelled": body(ratio="1.00000000000000030", edge="10000000000000003e-16"),
        }
        failing = {
            "field below": (body(ratio="1.0000000000000002"), "field=ratio"),
            "field above": (body(ratio="1.0000000000000004"), "field=ratio"),
            "nested below": (body(edge="1.0000000000000002"), "field=series"),
            "nested above": (body(edge="1.0000000000000004"), "field=series"),
            "expected below": (body(expected="1.0000000000000002"), "field=ratio"),
            "quoted": (body(ratio='"1.0000000000000003"'), "field=ratio"),
        }
        source_failing = {
            "source key below": body(source="1.0000000000000002"),
            "source key above": body(source="1.0000000000000004"),
        }
        for kind in ("retained", "local-move", "cross-repository"):
            row = f"exact-{kind}"
            expectation, moves = self._prior_exact_case(kind, row)
            self.assert_ok(self.repo.generate(self.repo.base(row, expectations=[expectation], symbol_moves=moves)))
            self.assert_ok(self.repo.check(row))
            stored = self.repo.manifest_path(row).read_text(encoding="utf-8")
            self.assertIn('"ratio": 1.0000000000000003', stored)
            self.assertIn('"edge": 1.0000000000000003', stored)
            self.assertIn('\\"id\\":1.0000000000000003', stored)

            def run(text: str, kind: str = kind, row: str = row) -> subprocess.CompletedProcess[str]:
                path = self.repo.private_dest()
                plant(path, "projection.go", LOCAL_PROJECTION.replace("package local", "package dest"))
                plant(path, "projection_test.go", (
                    'package dest\n\nimport ("fmt"; "testing")\n\nvar _ = fmt.Sprint\n\n'
                    "func TestProjection(t *testing.T) {\n" + text + "}\n"
                ))
                if kind == "cross-repository":
                    return self.repo.compare_routed(row, None, ("modbusreg", path))
                return self.repo.compare(row, path)

            for label, text in passing.items():
                with self.subTest(kind=kind, same=label):
                    self.assert_ok(run(text))
            for label, (text, needle) in failing.items():
                with self.subTest(kind=kind, different=label):
                    failed = run(text)
                    self.assert_fail(failed, "case=local-blue row=projection result=fail", needle)
                    self.assertNotIn("compare: ok", failed.stdout)
            for label, text in source_failing.items():
                with self.subTest(kind=kind, different=label):
                    failed = run(text)
                    self.assert_fail(failed, "input-mismatch case=local-blue row=projection assertion=row-output")
                    self.assertNotIn("compare: ok", failed.stdout)

    def test_a_decimal_token_beyond_a_float_never_becomes_an_integer_token(self) -> None:
        import decimal

        if str(TOOL) not in sys.path:
            sys.path.insert(0, str(TOOL))
        import manifestlib

        # The canonical form and the manifest encoder keep the token class, for every spelling.
        for text, canonical in (
            ("9007199254740993.0", "9007199254740993.0"),
            ("9007199254740993.000", "9007199254740993.0"),
            ("900719925474099.30e1", "9007199254740993.0"),
            ("90071992547409930e-1", "9007199254740993.0"),
            ("-9007199254740993.00", "-9007199254740993.0"),
            ("9007199254740993", "9007199254740993"),
            ("-9007199254740993", "-9007199254740993"),
            ("7", "7"),
            ("7.0", "7.0"),
        ):
            for precision in (1, 28):
                with self.subTest(token=text, precision=precision), decimal.localcontext() as context:
                    context.prec = precision
                    value = manifestlib._decode(text)
                    self.assertEqual(manifestlib._canonical(value), canonical)
                    self.assertEqual(manifestlib._canonical(manifestlib._decode(manifestlib.dump(value))), canonical)
        self.assertNotEqual(
            manifestlib._canonical(manifestlib._decode("9007199254740993")),
            manifestlib._canonical(manifestlib._decode("9007199254740993.0")),
        )

        result = 'fmt.Println("MANIFEST_RESULT case=local-blue row=projection assertion=row-output")\n'
        given = 'fmt.Println(`MANIFEST_INPUT raw={"selector":"blue"}`)\n'
        note = 'fmt.Println(`MANIFEST_FIELD {"field":"note","expected":"prior blue row","observed":"prior blue row"}`)\n'
        value = 'fmt.Println(`MANIFEST_FIELD {"field":"value","expected":2,"observed":2}`)\n'

        def witness(pin: str, observed: str) -> str:
            return (
                result + given + note + value
                + f'fmt.Println(`MANIFEST_FIELD {{"field":"big","expected":{pin},"observed":{observed}}}`)\n'
            )

        for kind in ("retained", "local-move", "cross-repository"):
            for sign in ("", "-"):
                row = f"big-{kind}{'-neg' if sign else ''}"
                number = f"{sign}9007199254740993"
                expectations = {}
                for form, pin in (("int", number), ("dec", number + ".0")):
                    expectation, moves = self._prior_exact_case(kind, f"{row}-{form}", f"vec/local-big-{sign and 'neg-'}{form}.json")
                    self.assert_ok(self.repo.generate(self.repo.base(
                        f"{row}-{form}", expectations=[expectation], symbol_moves=moves,
                    )))
                    expectations[form] = (f"{row}-{form}", pin)

                def run(form: str, pin: str, observed: str, kind: str = kind) -> subprocess.CompletedProcess[str]:
                    path = self.repo.private_dest()
                    plant(path, "projection.go", LOCAL_PROJECTION.replace("package local", "package dest"))
                    plant(path, "projection_test.go", (
                        'package dest\n\nimport ("fmt"; "testing")\n\nvar _ = fmt.Sprint\n\n'
                        "func TestProjection(t *testing.T) {\n" + witness(pin, observed) + "}\n"
                    ))
                    manifest_row = expectations[form][0]
                    if kind == "cross-repository":
                        return self.repo.compare_routed(manifest_row, None, ("modbusreg", path))
                    return self.repo.compare(manifest_row, path)

                decimals = (number + ".0", number + ".000", number + ".0e0")
                if not sign:
                    decimals += ("900719925474099.30e1", "90071992547409930e-1")
                with self.subTest(kind=kind, sign=sign, control="identical"):
                    self.assert_ok(run("int", number, number))
                # An identical decimal, however it is spelled, is the same value.
                for spelling in decimals:
                    with self.subTest(kind=kind, sign=sign, decimal=spelling):
                        self.assert_ok(run("dec", spelling, spelling))
                        self.assert_ok(run("dec", number + ".0", spelling))
                # An integer pin is not a decimal, and a decimal pin is not an integer.
                for spelling in decimals:
                    with self.subTest(kind=kind, sign=sign, integer_pin_decimal_observed=spelling):
                        failed = run("int", number, spelling)
                        self.assert_fail(failed, "case=local-blue row=projection result=fail", "field=big")
                        self.assertNotIn("compare: ok", failed.stdout)
                with self.subTest(kind=kind, sign=sign, decimal_pin_integer_observed=True):
                    failed = run("dec", number + ".0", number)
                    self.assert_fail(failed, "case=local-blue row=projection result=fail", "field=big")
                    self.assertNotIn("compare: ok", failed.stdout)
                with self.subTest(kind=kind, sign=sign, neighbour=True):
                    failed = run("dec", number + ".0", f"{sign}9007199254740992.0")
                    self.assert_fail(failed, "case=local-blue row=projection result=fail", "field=big")

    def test_receipt_approval_keeps_an_integer_and_a_decimal_token_apart(self) -> None:
        def generate(row: str, vector: str) -> None:
            self.assert_ok(self.repo.generate(self.repo.base(
                row, moves=[self.repo.move("closure/closed/moved.go", "engine/moved.go")],
                expected_differences=[self.repo.difference(vector)],
            )))

        def receipt(row: str, old: str, new: str, output: tuple[str, str] = ("same", "same")) -> subprocess.CompletedProcess[str]:
            body = self.repo.result("ebusgo", "row", self.repo.merged, differences=[
                {"case": "local-blue", "field": "big", "old_present": True, "old": "@old@", "new": "@new@"},
            ])
            body.update(case="local-blue", old_output=output[0], new_output=output[1])
            # The receipt carries the literal digits; a Python float would already have been rounded.
            text = json.dumps(body).replace('"@old@"', old).replace('"@new@"', new)
            path = self.repo.root / "specs" / f"receipt-{row}-{hashlib.sha256(text.encode()).hexdigest()[:12]}.json"
            path.write_text(text, encoding="utf-8")
            return self.repo.run(
                "receipt", "--manifest", str(self.repo.manifest_path(row)), "--input", str(path),
                "--repository-checkout", f"ebusgo={self.repo.dest}",
            )

        for sign in ("", "-"):
            number = f"{sign}9007199254740993"
            decimal_forms = (number + ".0", number + ".00", number + ".0e0")
            for name, old, new in (
                ("int-dec", number, number + ".0"),
                ("dec-int", number + ".0", number),
            ):
                row = f"receipt-big-{sign and 'neg-'}{name}"
                generate(row, f"vec/diff-big-{sign and 'neg-'}{name}.json")
                before = self.repo.manifest_path(row).read_bytes()
                spellings = (
                    [(old, new)]
                    + ([(old, d) for d in decimal_forms] if name == "int-dec" else [(d, new) for d in decimal_forms])
                )
                for given_old, given_new in spellings:
                    with self.subTest(approved=name, old=given_old, new=given_new):
                        self.repo.manifest_path(row).write_bytes(before)
                        self.assert_ok(receipt(row, given_old, given_new))
                        self.assertEqual(self.repo.manifest(row)["receipts"][0]["outcome"], "approved-difference")
                # The approval covers that transition and no other: same token class, reversed, or both integer.
                for label, given_old, given_new in (
                    ("same class old", old, old),
                    ("same class new", new, new),
                    ("reversed", new, old),
                    ("integer neighbour", number[:-1] + "2", new if name == "int-dec" else old),
                    ("decimal neighbour", old if name == "int-dec" else number + ".0", number[:-1] + "2.0"),
                ):
                    with self.subTest(refused=label, transition=name):
                        self.repo.manifest_path(row).write_bytes(before)
                        failed = receipt(row, given_old, given_new)
                        self.assertNotEqual(failed.returncode, 0, detail(failed))
                        self.assertIn("unapproved-difference", failed.stdout)
                        self.assertEqual(self.repo.manifest_path(row).read_bytes(), before)

    def test_cross_repository_reference_with_a_repeated_member_name_is_refused(self) -> None:
        kind = "cross-repository"
        for label in ("field", "nested", "key"):
            row = f"duplicate-{label}-{kind}"
            expectation, moves = self._prior_exact_case(kind, row, f"vec/local-duplicate-{label}.json")
            with self.subTest(duplicate=label):
                self.assert_fail(
                    self.repo.generate(self.repo.base(row, expectations=[expectation], symbol_moves=moves)),
                    "duplicate-member: donor-output",
                )
                self.assert_absent(row)
        # An approval of that case is held to the same rule.
        row = "duplicate-approval-cross"
        expectation, _moves = self._prior_exact_case(kind, row, "vec/local-blue.json")
        self.assert_fail(
            self.repo.generate(self.repo.base(
                row, expectations=[expectation],
                expected_differences=[self.repo.difference("vec/diff-duplicate.json")],
            )),
            "duplicate-member: expected-difference",
        )
        self.assert_absent(row)
        # A manifest that already points at such a reference is refused on reload too.
        row = f"duplicate-reload-{kind}"
        expectation, moves = self._prior_exact_case(kind, row)
        self.assert_ok(self.repo.generate(self.repo.base(row, expectations=[expectation], symbol_moves=moves)))
        self.assert_ok(self.repo.check(row))
        for label in ("field", "nested", "key"):
            path = f"vec/local-duplicate-{label}.json"
            manifest = self.repo.manifest(row)
            reference = manifest["expectations"][0]["references"][0]
            reference["path"] = path
            reference["blob_sha256"] = hashlib.sha256((self.repo.root / path).read_bytes()).hexdigest()
            changed = self.repo.root / "specs" / f"{row}-{label}.json"
            changed.write_text(json.dumps(manifest), encoding="utf-8")
            with self.subTest(reload=label):
                checked = self.repo.check(row, manifest=changed)
                self.assert_fail(checked, "duplicate-member: donor-output")
                compared = self.repo.run(
                    "compare", "--manifest", str(changed), "--destination", str(self.repo.dest),
                    "--repository-checkout", f"modbusreg={self.repo.dest}",
                )
                self.assert_fail(compared, "duplicate-member: donor-output")
                self.assertNotIn("compare: ok", compared.stdout)

    def test_single_checkout_reference_with_a_repeated_member_name_keeps_the_last_value(self) -> None:
        # Without a cross-repository case the donor output and the approval are read as before.
        for kind in ("retained", "local-move"):
            for label, name, value in (
                ("field", "v", 2), ("nested", "series", [0.5, {"edge": 2}]), ("key", "note", "prior blue row"),
            ):
                row = f"duplicate-{label}-{kind}"
                expectation, moves = self._prior_exact_case(kind, row, f"vec/local-duplicate-{label}.json")
                with self.subTest(kind=kind, duplicate=label):
                    self.assert_ok(self.repo.generate(
                        self.repo.base(row, expectations=[expectation], symbol_moves=moves),
                    ))
                    projection = self.repo.manifest(row)["expectations"][0]["references"][0]["projection"]
                    self.assertEqual(projection["fields"][name], value)
                    self.assertEqual(projection["source_key"], {"selector": "blue"})
                    self.assert_ok(self.repo.check(row))
        row = "duplicate-approval-single"
        self.assert_ok(self.repo.generate(self.repo.base(
            row, moves=[self.repo.move("closure/closed/moved.go", "engine/moved.go")],
            expected_differences=[self.repo.difference("vec/diff-duplicate.json")],
        )))
        self.assertEqual(self.repo.manifest(row)["expected_differences"][0]["new"], {"v": 2})
        self.assert_ok(self.repo.check(row))

    def test_receipt_compares_exact_numbers_in_an_approved_transition(self) -> None:
        def generate(row: str, vector: str) -> None:
            self.assert_ok(self.repo.generate(self.repo.base(
                row, moves=[self.repo.move("closure/closed/moved.go", "engine/moved.go")],
                expected_differences=[self.repo.difference(vector)],
            )))

        def receipt(row: str, differences: list[dict], old: str = "same", new: str = "same") -> subprocess.CompletedProcess[str]:
            body = self.repo.result("ebusgo", "row", self.repo.merged, differences=differences)
            body.update(case="local-blue", old_output=old, new_output=new)
            # The receipt carries the literal digits; a Python float would already have been rounded.
            text = json.dumps(body)
            for token in set(re.findall(r'"@[0-9.]+@"', text)):
                text = text.replace(token, token.strip('"@'))
            path = self.repo.root / "specs" / f"receipt-{row}-{hashlib.sha256(text.encode()).hexdigest()[:12]}.json"
            path.write_text(text, encoding="utf-8")
            return self.repo.run(
                "receipt", "--manifest", str(self.repo.manifest_path(row)), "--input", str(path),
                "--repository-checkout", f"ebusgo={self.repo.dest}",
            )

        def change(field: str, old: object, new: object, present: bool = True) -> dict:
            return {"case": "local-blue", "field": field, "old_present": present, "old": old, "new": new}

        row = "receipt-exact"
        generate(row, "vec/diff-ratio-up.json")
        before = self.repo.manifest_path(row).read_bytes()
        # Approved: 1.0000000000000003 -> 1.0000000000000004, written as JSON numbers.
        for label, differences, old, new in (
            ("field", [change("ratio", "@1.0000000000000003@", "@1.0000000000000004@")], "same", "same"),
            ("output", [change("ratio", "@1.0000000000000003@", "@1.0000000000000004@")],
             "ratio=1.0000000000000003\n", "ratio=1.0000000000000004\n"),
        ):
            with self.subTest(approved=label):
                self.repo.manifest_path(row).write_bytes(before)
                completed = receipt(row, differences, old, new)
                self.assert_ok(completed)
                stored = self.repo.manifest_path(row).read_text(encoding="utf-8")
                self.assertIn('"old": 1.0000000000000003', stored)
                self.assertIn('"new": 1.0000000000000004', stored)
                self.assertEqual(self.repo.manifest(row)["receipts"][0]["outcome"], "approved-difference")
        # Neighbouring, reversed, quoted or absent values are not that approval.
        for label, differences, old, new in (
            ("new below", [change("ratio", "@1.0000000000000003@", "@1.0000000000000002@")], "same", "same"),
            ("new above", [change("ratio", "@1.0000000000000003@", "@1.0000000000000005@")], "same", "same"),
            ("old below", [change("ratio", "@1.0000000000000002@", "@1.0000000000000004@")], "same", "same"),
            ("old above", [change("ratio", "@1.0000000000000004@", "@1.0000000000000004@")], "same", "same"),
            ("quoted", [change("ratio", "1.0000000000000003", "1.0000000000000004")], "same", "same"),
            ("old absent", [change("ratio", None, "@1.0000000000000004@", present=False)], "same", "same"),
            ("other field", [change("other", "@1.0000000000000003@", "@1.0000000000000004@")], "same", "same"),
            ("output new below", [change("ratio", "@1.0000000000000003@", "@1.0000000000000004@")],
             "ratio=1.0000000000000003\n", "ratio=1.0000000000000002\n"),
            ("output old below", [change("ratio", "@1.0000000000000003@", "@1.0000000000000004@")],
             "ratio=1.0000000000000002\n", "ratio=1.0000000000000004\n"),
            ("output unapproved", [], "ratio=1.0000000000000003\n", "ratio=1.0000000000000004\n"),
        ):
            with self.subTest(refused=label):
                self.repo.manifest_path(row).write_bytes(before)
                failed = receipt(row, differences, old, new)
                self.assertNotEqual(failed.returncode, 0, detail(failed))
                self.assertIn("unapproved-difference", failed.stdout)
                self.assertEqual(self.repo.manifest_path(row).read_bytes(), before)

        # A structured approval compares the numbers inside it.
        object_row = "receipt-exact-object"
        generate(object_row, "vec/diff-object-up.json")
        object_before = self.repo.manifest_path(object_row).read_bytes()
        approved = [change("obj", {"v": "@1.0000000000000003@"}, {"v": "@1.0000000000000004@"})]
        with self.subTest(object="approved"):
            self.assert_ok(receipt(object_row, approved, 'obj={"v":1.0000000000000003}\n', 'obj={"v":1.0000000000000004}\n'))
        # The last value of a repeated member counts, as before.
        with self.subTest(object="repeated member"):
            self.repo.manifest_path(object_row).write_bytes(object_before)
            self.assert_ok(receipt(
                object_row, approved, 'obj={"v":1.0000000000000003}\n', 'obj={"v":999,"v":1.0000000000000004}\n',
            ))
        for label, old, new in (
            ("rounded old", 'obj={"v":1.0000000000000002}\n', 'obj={"v":1.0000000000000004}\n'),
            ("rounded new", 'obj={"v":1.0000000000000003}\n', 'obj={"v":1.0000000000000002}\n'),
            ("repeated member, other last value", 'obj={"v":1.0000000000000003}\n',
             'obj={"v":1.0000000000000004,"v":999}\n'),
        ):
            with self.subTest(object=label):
                self.repo.manifest_path(object_row).write_bytes(object_before)
                failed = receipt(object_row, approved, old, new)
                self.assertNotEqual(failed.returncode, 0, detail(failed))
                self.assertIn("unapproved-difference", failed.stdout)
                self.assertEqual(self.repo.manifest_path(object_row).read_bytes(), object_before)

        # A receipt input that names a member twice is judged on the last value, as before.
        self.repo.manifest_path(row).write_bytes(before)
        path = self.repo.root / "specs" / "receipt-duplicate.json"
        body = json.dumps(self.repo.result("ebusgo", "row", self.repo.merged))
        path.write_text(body[:-1] + ', "old_status": 1}', encoding="utf-8")
        duplicated = self.repo.run(
            "receipt", "--manifest", str(self.repo.manifest_path(row)), "--input", str(path),
            "--repository-checkout", f"ebusgo={self.repo.dest}",
        )
        self.assert_fail(duplicated, "unapproved-difference: execution_status")
        self.assertNotIn("duplicate-member", duplicated.stdout)
        self.assertNotIn("Traceback", duplicated.stderr)
        self.assertEqual(self.repo.manifest_path(row).read_bytes(), before)

    def test_receipt_coverage_survives_only_an_exact_earlier_rounding_of_the_approval_cache(self) -> None:
        tool = _tool()
        row = "legacy-approval"
        self.assert_ok(self.repo.generate(self.repo.base(
            row, moves=[self.repo.move("closure/closed/moved.go", "engine/moved.go")],
            expected_differences=[self.repo.difference("vec/diff-ratio-up.json")],
        )))
        # The approval blob reads 1.0000000000000003 -> 1.0000000000000004. The earlier decoder cached
        # the first number as the float 1.0000000000000002.
        for kind, commit in (("row", self.repo.merged), ("whole-session", self.repo.integrated)):
            body = self.repo.result(
                "ebusgo", kind, commit,
                differences=[{
                    "case": "local-blue", "field": "ratio", "old_present": True,
                    "old": "@1.0000000000000003@", "new": "@1.0000000000000004@",
                }],
            )
            body["case"] = "local-blue"
            text = json.dumps(body)
            for token in set(re.findall(r'"@[0-9.]+@"', text)):
                text = text.replace(token, token.strip('"@'))
            path = self.repo.root / "specs" / f"receipt-{row}-{kind}.json"
            path.write_text(text, encoding="utf-8")
            self.assert_ok(self.repo.run(
                "receipt", "--manifest", str(self.repo.manifest_path(row)), "--input", str(path),
                "--repository-checkout", f"ebusgo={self.repo.dest}",
            ))
        exact_text = self.repo.manifest_path(row).read_text(encoding="utf-8")
        self.assertEqual(len(tool.loads(exact_text)["receipts"]), 2)
        self.assertIn('"old": 1.0000000000000003', exact_text)
        deletion = {
            "row": "GG13", "donor_sha": self.repo.sha, "ledger_commit": self.repo.sha,
            "manifests": [], "grants": [], "reserves": [], "live_inputs": [],
        }
        # 1.0000000000000005 would round to the approved 1.0000000000000004, so ...07 stands for another value.
        # A deletion that succeeds writes the row's list; later tests expect none.
        for name in ("GG13.lst", "GG13.json"):
            self.addCleanup((self.repo.root / "acceptance" / "manifests" / name).unlink, True)
        rounded, other = 1.0000000000000002, 1.0000000000000007

        def covered(label: str, mutate) -> subprocess.CompletedProcess[str]:
            manifest = tool.loads(exact_text)
            mutate(manifest)
            path = self.repo.root / "acceptance" / "manifests" / f"legacy-{label}.json"
            path.write_text(tool.dump(manifest), encoding="utf-8")
            return self.repo.deletion({**deletion, "manifests": [str(path)]})

        def approval(manifest: dict) -> dict:
            return manifest["expected_differences"][0]

        def cache(manifest: dict) -> dict:
            return approval(manifest)["reference"]["projection"]

        def earlier(manifest: dict) -> None:
            approval(manifest)["old"] = rounded
            cache(manifest)["old"] = rounded

        def with_witness(mutate) -> object:
            def apply(manifest: dict) -> None:
                mutate(manifest)
                for entry in manifest["receipts"]:
                    entry["differences"][0]["old"] = rounded
            return apply

        # Control: the exact manifest keeps its deletion coverage.
        self.assert_ok(covered("exact", lambda manifest: None))
        # The whole earlier rendering of this very blob, with a consistent top-level copy, is recognised,
        # and the exact source vector decides: a witness of ...03 keeps coverage.
        self.assert_ok(covered("earlier", earlier))
        self.assertEqual(
            tool.loads(self.repo.manifest_path(row).read_text(encoding="utf-8")), tool.loads(exact_text),
        )
        refused = "missing-receipt: closure/closed/moved.go"
        # A witness that only matches the rounded number is not the approved value.
        self.assert_fail(covered("rounded-witness", with_witness(earlier)), refused)

        def mixed_top(manifest: dict) -> None:
            cache(manifest)["old"] = rounded

        def mixed_cache(manifest: dict) -> None:
            approval(manifest)["old"] = rounded

        def partly_rounded(manifest: dict) -> None:
            earlier(manifest)
            cache(manifest)["new"] = other
            approval(manifest)["new"] = other

        def forged_value(manifest: dict) -> None:
            earlier(manifest)
            cache(manifest)["new"] = rounded
            approval(manifest)["new"] = rounded

        def forged_field(manifest: dict) -> None:
            earlier(manifest)
            cache(manifest)["field"] = "other"
            approval(manifest)["field"] = "other"

        def forged_presence(manifest: dict) -> None:
            earlier(manifest)
            cache(manifest)["old_present"] = False
            approval(manifest)["old_present"] = False

        def forged_extra(manifest: dict) -> None:
            earlier(manifest)
            cache(manifest)["extra"] = 1

        def changed_reference(manifest: dict) -> None:
            earlier(manifest)
            approval(manifest)["reference"]["path"] = "vec/diff-ratio-down.json"
            cache(manifest)["new"] = rounded
            approval(manifest)["new"] = rounded

        def forged_digest(manifest: dict) -> None:
            earlier(manifest)
            approval(manifest)["reference"]["blob_sha256"] = "0" * 64

        for label, mutate in (
            ("exact cache, rounded copy", mixed_top),
            ("rounded cache, exact copy", mixed_cache),
            ("partly rounded", partly_rounded),
            ("altered value", forged_value),
            ("altered field", forged_field),
            ("altered presence", forged_presence),
            ("extra member", forged_extra),
            ("changed reference", changed_reference),
            ("forged digest", forged_digest),
        ):
            with self.subTest(refused=label):
                failed = covered(label.replace(" ", "-").replace(",", ""), mutate)
                self.assert_fail(failed, refused)
                self.assertNotIn("Traceback", failed.stderr)
        self.assertEqual(self.repo.manifest_path(row).read_text(encoding="utf-8"), exact_text)

    def test_check_and_compare_accept_the_same_earlier_rendering_of_an_approval(self) -> None:
        tool = _tool()
        row = "approval-both-commands"
        self.assert_ok(self.repo.generate(self.repo.base(
            row, moves=[self.repo.move("closure/closed/moved.go", "engine/moved.go")],
            expected_differences=[self.repo.difference("vec/diff-ratio-up.json")],
        )))
        exact_text = self.repo.manifest_path(row).read_text(encoding="utf-8")
        # The source reads 1.0000000000000003 -> 1.0000000000000004; the earlier decoder cached the
        # first number as the float 1.0000000000000002.
        rounded, other = 1.0000000000000002, 1.0000000000000007
        source = "docs-semantic:vec/diff-ratio-up.json"

        def approval(manifest: dict) -> dict:
            return manifest["expected_differences"][0]

        def cache(manifest: dict) -> dict:
            return approval(manifest)["reference"]["projection"]

        def earlier(manifest: dict) -> None:
            approval(manifest)["old"] = rounded
            cache(manifest)["old"] = rounded

        def mixed_top(manifest: dict) -> None:
            cache(manifest)["old"] = rounded

        def mixed_cache(manifest: dict) -> None:
            approval(manifest)["old"] = rounded

        def partly_rounded(manifest: dict) -> None:
            earlier(manifest)
            cache(manifest)["new"] = other
            approval(manifest)["new"] = other

        def altered_cache(manifest: dict) -> None:
            earlier(manifest)
            cache(manifest)["field"] = "other"
            approval(manifest)["field"] = "other"

        def forged_digest(manifest: dict) -> None:
            earlier(manifest)
            approval(manifest)["reference"]["blob_sha256"] = "0" * 64

        def run(label: str, mutate) -> tuple[subprocess.CompletedProcess[str], subprocess.CompletedProcess[str]]:
            manifest = tool.loads(exact_text)
            mutate(manifest)
            path = self.repo.root / "acceptance" / "manifests" / f"{row}-{label}.json"
            path.write_text(tool.dump(manifest), encoding="utf-8")
            self.addCleanup(path.unlink, True)
            return (
                self.repo.check(row, manifest=path),
                self.repo.compare(row, self.repo.private_dest(), manifest=path),
            )

        for label, mutate in (("exact", lambda manifest: None), ("earlier", earlier)):
            with self.subTest(accepted=label):
                checked, compared = run(label, mutate)
                self.assertNotIn(f"mutated: {source}", checked.stdout)
                self.assertNotIn(f"mutated: {source}", compared.stdout)
                self.assertEqual(checked.returncode, compared.returncode, detail(checked) + detail(compared))
                self.assertEqual(checked.returncode, 0, detail(checked))
        for label, mutate in (
            ("mixed-top", mixed_top), ("mixed-cache", mixed_cache), ("partly-rounded", partly_rounded),
            ("altered-cache", altered_cache), ("forged-digest", forged_digest),
        ):
            with self.subTest(refused=label):
                checked, compared = run(label, mutate)
                self.assert_fail(checked, f"mutated: {source}")
                self.assert_fail(compared, f"mutated: {source}")
        self.assertEqual(self.repo.manifest_path(row).read_text(encoding="utf-8"), exact_text)

    def test_cross_repository_donor_with_a_bare_nonstandard_number_is_refused(self) -> None:
        cross = {
            "case": "local-blue", "kind": "cross-repository",
            "rows": [{
                "row": "projection", "assertion": "row-output",
                "destination": {"repository": "modbusreg", "path": "dest/projection_test.go", "test": "TestProjection"},
            }],
            "references": [self.repo.ref("donor-output", "vec/local-nan.json")],
        }
        failed = self.repo.generate(self.repo.base("cross-donor-nan", expectations=[cross]))
        self.assert_fail(failed, "donor-output: case=local-blue")
        self.assert_absent("cross-donor-nan")

    def test_exact_numbers_do_not_depend_on_the_decimal_context(self) -> None:
        import decimal

        if str(TOOL) not in sys.path:
            sys.path.insert(0, str(TOOL))
        import manifestlib

        text = (
            '{"a": 1.0000000000000003, "b": [0.1, {"c": 0.100000000000000000000000000001}], '
            '"d": 1e400, "e": 7, "f": 7.0, "g": "1.0000000000000003", "h": null, "i": 1.0000000000000002}'
        )
        expected = (
            '{"a":1.0000000000000003,"b":[0.1,{"c":0.100000000000000000000000000001}],'
            '"d":1E+400,"e":7,"f":7.0,"g":"1.0000000000000003","h":null,"i":1.0000000000000002}'
        )
        for precision in (1, 3, 28, 100):
            with self.subTest(precision=precision), decimal.localcontext() as context:
                context.prec = precision
                value = manifestlib._decode(text)
                self.assertEqual(manifestlib._canonical(value), expected)
                # A value no binary float carries keeps its type and every digit.
                self.assertIsInstance(value["a"], decimal.Decimal)
                self.assertIsInstance(value["i"], float)
                self.assertIsInstance(value["e"], int)
                self.assertEqual(
                    manifestlib._exact_number(decimal.Decimal("0.100000000000000000000000000001")),
                    "0.100000000000000000000000000001",
                )
                self.assertEqual(manifestlib._exact_number(decimal.Decimal("1.50000000000000000000000000000E+400")), "1.5E+400")
                self.assertEqual(manifestlib._exact_number(decimal.Decimal("100000000000000000000000000000.1000")), "100000000000000000000000000000.1")
                self.assertEqual(manifestlib._exact_number(decimal.Decimal("-1.00000000000000030")), "-1.0000000000000003")
                # The persisted form reads back to the same value.
                dumped = manifestlib.dump(value)
                self.assertIn("1.0000000000000003", dumped)
                self.assertEqual(manifestlib._canonical(manifestlib._decode(dumped)), expected)
                # A routed record compares by value, not by the rounded neighbour.
                same = manifestlib._parse_marked(
                    'MANIFEST_FIELD {"field":"x","expected":0.100000000000000000000000000001,'
                    '"observed":0.1000000000000000000000000000010}\n',
                    "MANIFEST_FIELD ", exact=True, line_feed_only=True,
                )
                self.assertEqual(same[0]["expected"], same[0]["observed"])
                other = manifestlib._parse_marked(
                    'MANIFEST_FIELD {"field":"x","expected":0.1,"observed":0.100000000000000000000000000001}\n',
                    "MANIFEST_FIELD ", exact=True, line_feed_only=True,
                )
                self.assertNotEqual(other[0]["expected"], other[0]["observed"])
        # Output that holds no exact Decimal is unchanged.
        plain = {"a": [1, 2.5, {"b": None}], "c": {}, "d": []}
        self.assertEqual(manifestlib.dump(plain), json.dumps(plain, indent=2, ensure_ascii=True) + "\n")

    def test_cross_repository_record_with_a_bare_nonstandard_number_is_malformed(self) -> None:
        row = "cross-nonstandard-number"
        result, given, fields, checkout = self._routed_probe(row)
        note = 'fmt.Println(`MANIFEST_FIELD {"field":"note","expected":"prior blue row","observed":"prior blue row"}`)\n'

        def run(body: str) -> subprocess.CompletedProcess[str]:
            return self.repo.compare_routed(row, None, ("modbusreg", checkout(body)))

        # Controls: the same words as text are ordinary strings.
        self.assert_ok(run(
            result + given + note
            + 'fmt.Println(`MANIFEST_FIELD {"field":"value","expected":2,"observed":2,"detail":"NaN Infinity -Infinity"}`)\n'
        ))
        for word in ("NaN", "Infinity", "-Infinity"):
            for name, record in {
                "extra member": f'{{"field":"value","expected":2,"observed":2,"detail":{word}}}',
                "nested": f'{{"field":"value","expected":2,"observed":2,"detail":{{"a":[{word}]}}}}',
                "observed": f'{{"field":"value","expected":2,"observed":{word}}}',
            }.items():
                with self.subTest(word=word, record=name):
                    failed = run(result + given + note + f"fmt.Println(`MANIFEST_FIELD {record}`)\n")
                    self.assert_fail(failed, "malformed-record case=local-blue row=projection assertion=row-output")
                    self.assertNotIn("result=pass", failed.stdout)
                    self.assertNotIn("compare: ok", failed.stdout)
            for name, line in {
                "bare": f"raw={word}",
                "object": f'raw={{"selector":{word}}}',
                "array": f"raw=[{word}]",
            }.items():
                with self.subTest(word=word, raw=name):
                    failed = run(result + f"fmt.Println(`MANIFEST_INPUT {line}`)\n" + fields)
                    self.assert_fail(
                        failed, "malformed-record case=local-blue row=projection assertion=row-output",
                        "marker=MANIFEST_INPUT count=1",
                    )
                    self.assertNotIn("compare: ok", failed.stdout)

    def test_cross_repository_input_record_names_each_key_once(self) -> None:
        row = "cross-input-keys"
        result, _given, fields, checkout = self._routed_probe(row)

        def run(line: str) -> subprocess.CompletedProcess[str]:
            body = result + f"fmt.Println(`MANIFEST_INPUT {line}`)\n" + fields
            return self.repo.compare_routed(row, None, ("modbusreg", checkout(body)))

        # Controls: the pinned key, with spaces inside the JSON, a plain extra token and a
        # structured value that only looks like a second key, are one record each.
        for line in (
            'raw={"selector":"blue"}',
            'raw={"selector": "blue"}',
            'raw={ "selector" : "blue" } extra=1',
            'extra=1 raw={"selector":"blue"}',
        ):
            with self.subTest(positive=line):
                done = run(line)
                self.assert_ok(done)
                self.assertNotIn("malformed-record", done.stdout)
        # Nested keys and key-like text in strings are part of the parsed JSON, not a second token:
        # the value differs from the pin, but the record is well formed.
        for line in (
            'raw={"selector":"blue","inner":{"selector":"red"}}',
            'raw={"selector":"blue raw={\\"selector\\":\\"red\\"} note=1 note=2"}',
        ):
            with self.subTest(literal=line):
                failed = run(line)
                self.assert_fail(failed, "input-mismatch case=local-blue row=projection assertion=row-output")
                self.assertNotIn("malformed-record", failed.stdout)
        # A repeated key is malformed, whichever token comes first, and never passes.
        for line in (
            'raw={"selector":"red"} raw={"selector":"blue"}',
            'raw={"selector":"blue"} raw={"selector":"red"}',
            'raw=red raw={"selector":"blue"}',
            'raw={"selector":"blue"} raw=red',
            'raw={"selector":"blue"} extra=1 extra=2',
            'raw={"selector":"blue"}  raw={"selector":"blue"}',
            'raw={"selector":"blue"} raw= ',
            'raw=red raw=blue',
        ):
            with self.subTest(repeated=line):
                failed = run(line)
                self.assert_fail(
                    failed,
                    "malformed-record case=local-blue row=projection assertion=row-output",
                    "marker=MANIFEST_INPUT count=1",
                )
                self.assertNotIn("result=pass", failed.stdout)
                self.assertNotIn("compare: ok", failed.stdout)
        # A structured raw value that does not parse never falls back to a token reading.
        for line in (
            'raw={"selector":"blue"',
            'raw={"selector":"blue"}x',
            'raw={"selector":"blue","selector":"blue"}',
            'raw={"selector":"blue"} raw={"selector":',
            'raw=["blue"',
        ):
            with self.subTest(invalid=line):
                failed = run(line)
                self.assert_fail(
                    failed,
                    "malformed-record case=local-blue row=projection assertion=row-output",
                    "marker=MANIFEST_INPUT count=1",
                )
                self.assertNotIn("compare: ok", failed.stdout)

    def test_assigned_checkout_is_the_only_one_for_the_specification_and_routed_cases_of_an_owner(self) -> None:
        # modbusreg has a specification case and a routed case; the donor has its own. The directory given
        # to --destination holds a decoy of the same test, so the owner's result shows where it ran.
        row = "owner-one-checkout"
        bound = self.repo.bound("refusal", "refused-read", "TestEcho")
        bound["destination"]["repository"] = "modbusreg"
        owner_specification = self.repo.expectation(
            "refusal", "specification", [bound], {},
            [self.repo.ref("specification", "vec/direct-specification.json")],
        )
        donor_specification = self.repo.expectation(
            "refusal-donor", "specification",
            [self.repo.bound("refusal-donor", "refused-read-donor", "TestEcho")], {},
            [self.repo.ref("specification", "vec/direct-specification.json")],
        )
        cross = {
            "case": "local-blue", "kind": "cross-repository",
            "rows": [{
                "row": "projection", "assertion": "row-output",
                "destination": {"repository": "modbusreg", "path": "dest/projection_test.go", "test": "TestProjection"},
            }],
            "references": [self.repo.ref("donor-output", "vec/local-blue.json")],
        }
        self.assert_ok(self.repo.generate(self.repo.base(
            row, expectations=[donor_specification, owner_specification, cross],
        )))
        witness = (
            "package dest\n\n"
            'import ("encoding/json"; "fmt"; "testing")\n\n'
            "func TestProjection(t *testing.T) {\n"
            '    fmt.Printf("MANIFEST_RESULT case=local-blue row=projection assertion=row-output\\n")\n'
            '    fmt.Printf("MANIFEST_INPUT raw={%q:%q}\\n", "selector", "blue")\n'
            '    for _, field := range []map[string]any{\n'
            '        {"field": "note", "expected": "prior blue row", "observed": "prior blue row"},\n'
            '        {"field": "value", "expected": 2, "observed": 2},\n'
            '    } {\n'
            '        data, err := json.Marshal(field)\n'
            '        if err != nil { t.Fatal(err) }\n'
            '        fmt.Printf("MANIFEST_FIELD %s\\n", data)\n'
            '    }\n'
            '}\n'
        )

        def owner() -> Path:
            path = self.repo.private_dest()
            plant(path, "projection.go", LOCAL_PROJECTION.replace("package local", "package dest"))
            plant(path, "projection_test.go", witness)
            return path

        # Control: a healthy owner checkout and a healthy donor-side directory pass.
        donor_side = self.repo.private_dest()
        assigned = owner()
        self.assert_ok(self.repo.compare_routed(row, donor_side, ("modbusreg", assigned)))
        # The assigned witness passes while the decoy in --destination would fail the owner's
        # specification: the owner's case is judged only where it is assigned.
        plant(donor_side, "fail-assertion", "refused-read")
        done = self.repo.compare_routed(row, donor_side, ("modbusreg", assigned))
        self.assert_ok(done)
        self.assertNotIn("result=fail", done.stdout)
        self.assertNotIn("not-executed", done.stdout)
        # Inverse: the assigned witness fails while the decoy in --destination would pass.
        donor_side = self.repo.private_dest()
        assigned = owner()
        plant(assigned, "fail-assertion", "refused-read")
        failed = self.repo.compare_routed(row, donor_side, ("modbusreg", assigned))
        self.assert_fail(failed, "case=refusal ")
        self.assertNotIn("compare: ok", failed.stdout)
        donor_outcome = (
            r"outcome assertion=refused-read-donor test=TestEcho invocation-status=\d+ "
            r"case=refusal-donor row=refusal-donor result=%s"
        )
        self.assertNotRegex(failed.stdout, donor_outcome % "fail")
        self.assertRegex(failed.stdout, donor_outcome % "pass")
        # The donor-side case keeps judging --destination: failing there fails only the donor case.
        donor_side = self.repo.private_dest()
        assigned = owner()
        plant(donor_side, "fail-assertion", "refused-read-donor")
        failed = self.repo.compare_routed(row, donor_side, ("modbusreg", assigned))
        self.assert_fail(failed, "case=refusal-donor ")
        self.assertRegex(failed.stdout, donor_outcome % "fail")
        # Without an assignment the owner has no checkout, and --destination is not a stand-in for it.
        self.assert_fail(self.repo.compare_routed(row, self.repo.private_dest()), "checkout: modbusreg")

    def test_assigned_specification_case_needs_its_recorded_file_to_define_the_test(self) -> None:
        # The role of the entry does not change the binding: work sent to an assigned checkout is
        # judged by the recorded file, whatever supplies the same output elsewhere in the package.
        row = "assigned-spec-binding"
        bound = self.repo.bound("refusal", "refused-read", "TestEcho")
        bound["destination"]["repository"] = "modbusreg"
        owner_specification = self.repo.expectation(
            "refusal", "specification", [bound], {},
            [self.repo.ref("specification", "vec/direct-specification.json")],
        )
        donor_specification = self.repo.expectation(
            "refusal-donor", "specification",
            [self.repo.bound("refusal-donor", "refused-read-donor", "TestEcho")], {},
            [self.repo.ref("specification", "vec/direct-specification.json")],
        )
        cross = {
            "case": "local-blue", "kind": "cross-repository",
            "rows": [{
                "row": "projection", "assertion": "row-output",
                "destination": {"repository": "modbusreg", "path": "dest/projection_test.go", "test": "TestProjection"},
            }],
            "references": [self.repo.ref("donor-output", "vec/local-blue.json")],
        }
        self.assert_ok(self.repo.generate(self.repo.base(
            row, expectations=[donor_specification, owner_specification, cross],
        )))
        witness = (
            "package dest\n\n"
            'import ("encoding/json"; "fmt"; "testing")\n\n'
            "func TestProjection(t *testing.T) {\n"
            '    fmt.Printf("MANIFEST_RESULT case=local-blue row=projection assertion=row-output\\n")\n'
            '    fmt.Printf("MANIFEST_INPUT raw={%q:%q}\\n", "selector", "blue")\n'
            '    for _, field := range []map[string]any{\n'
            '        {"field": "note", "expected": "prior blue row", "observed": "prior blue row"},\n'
            '        {"field": "value", "expected": 2, "observed": 2},\n'
            '    } {\n'
            '        data, err := json.Marshal(field)\n'
            '        if err != nil { t.Fatal(err) }\n'
            '        fmt.Printf("MANIFEST_FIELD %s\\n", data)\n'
            '    }\n'
            '}\n'
        )
        echo_line = "func TestEcho(t *testing.T)    { report(t, false) }\n"

        def owner() -> Path:
            path = self.repo.private_dest()
            plant(path, "projection.go", LOCAL_PROJECTION.replace("package local", "package dest"))
            plant(path, "projection_test.go", witness)
            return path

        owner_outcome = (
            r"outcome assertion=refused-read test=TestEcho invocation-status=\d+ "
            r"case=refusal row=refusal result=%s"
        )
        donor_outcome = (
            r"outcome assertion=refused-read-donor test=TestEcho invocation-status=\d+ "
            r"case=refusal-donor row=refusal-donor result=pass"
        )
        refused = "not-executed case=refusal row=refusal assertion=refused-read test=TestEcho"
        # Control: the recorded file defines the test, and its witness passes beside the donor case.
        donor_side = self.repo.private_dest()
        healthy = self.repo.compare_routed(row, donor_side, ("modbusreg", owner()))
        self.assert_ok(healthy)
        self.assertRegex(healthy.stdout, owner_outcome % "pass")
        self.assertRegex(healthy.stdout, donor_outcome)

        original = (self.repo.dest / "dest" / "echo_test.go").read_text(encoding="utf-8")
        self.assertIn(echo_line, original)
        sibling = "package dest\n\nimport \"testing\"\n\n" + echo_line
        # The recorded file is present but no longer defines the test; a sibling of the package
        # supplies it with the right output, so the package run itself succeeds.
        moved = owner()
        plant(moved, "echo_test.go", original.replace(echo_line, "", 1))
        plant(moved, "sibling_test.go", sibling)
        failed = self.repo.compare_routed(row, self.repo.private_dest(), ("modbusreg", moved))
        self.assert_fail(failed, refused)
        self.assertNotIn("compare: ok", failed.stdout)
        self.assertNotRegex(failed.stdout, owner_outcome % "pass")
        # The recorded file is excluded from this build while a sibling carries the whole definition.
        excluded = owner()
        plant(excluded, "echo_test.go", "//go:build never\n\n" + original)
        plant(excluded, "sibling_test.go", original)
        failed = self.repo.compare_routed(row, self.repo.private_dest(), ("modbusreg", excluded))
        self.assert_fail(failed, refused)
        self.assertNotIn("compare: ok", failed.stdout)
        self.assertNotRegex(failed.stdout, owner_outcome % "pass")
        # Two active declarations of the name are not attributable to the recorded file.
        twice = owner()
        plant(twice, "sibling_test.go", sibling)
        failed = self.repo.compare_routed(row, self.repo.private_dest(), ("modbusreg", twice))
        self.assert_fail(failed, refused)
        self.assertNotIn("compare: ok", failed.stdout)
        # Ordinary single-checkout work is unchanged: the donor-side case runs in --destination.
        donor_sibling = self.repo.private_dest()
        plant(donor_sibling, "sibling_test.go", sibling)
        plant(donor_sibling, "echo_test.go", original.replace(echo_line, "", 1))
        done = self.repo.compare_routed(row, donor_sibling, ("modbusreg", owner()))
        self.assertRegex(done.stdout, donor_outcome)
        self.assertNotIn("not-executed case=refusal-donor", done.stdout)

    def test_cross_repository_bare_marker_is_a_malformed_record(self) -> None:
        row = "cross-bare-marker"
        result, given, fields, checkout = self._routed_probe(row)

        def run(body: str) -> subprocess.CompletedProcess[str]:
            return self.repo.compare_routed(row, None, ("modbusreg", checkout(body)))

        genuine = result + given + fields
        # A marker with nothing after it, a space or a tab, in each of the three frames.
        for marker in ("MANIFEST_FIELD", "MANIFEST_INPUT", "MANIFEST_RESULT", "MANIFEST_META"):
            for tail in ("", " ", "\\t", " \\t "):
                for label, emit in (
                    ("plain", 'fmt.Println("%s%s")\n'),
                    ("indent", 'fmt.Println("    %s%s")\n'),
                    ("log prefix", 't.Log("%s%s")\n'),
                ):
                    with self.subTest(marker=marker, tail=tail, frame=label):
                        failed = run(genuine + emit % (marker, tail))
                        self.assert_fail(
                            failed, "malformed-record case=local-blue row=projection assertion=row-output",
                            f"marker={marker} count=1",
                        )
                        self.assertNotIn("result=pass", failed.stdout)
                        self.assertNotIn("compare: ok", failed.stdout)
        # Bare field before the pinned set, and beside nested duplicates, still fails.
        with self.subTest(position="before"):
            failed = run(result + given + 'fmt.Println("MANIFEST_FIELD")\n' + fields)
            self.assert_fail(failed, "marker=MANIFEST_FIELD count=1")
        # A different token, a continuation, prose or a quoted payload is not a record.
        for label, line in (
            ("longer token", 'fmt.Println("MANIFEST_FIELDS")\n'),
            ("longer token with payload", 'fmt.Println("MANIFEST_FIELDS {broken")\n'),
            ("suffix", 'fmt.Println("MANIFEST_FIELD_EXTRA")\n'),
            ("continuation", 't.Log("first\\nMANIFEST_FIELD")\n'),
            ("eight-space continuation", 'fmt.Println("        MANIFEST_FIELD")\n'),
            ("prose", 'fmt.Println("see MANIFEST_FIELD")\n'),
            ("diagnostic", 'fmt.Println("witness_test.go:3: other MANIFEST_FIELD")\n'),
            ("quoted", 'fmt.Println("MANIFEST_NOTE MANIFEST_FIELD")\n'),
        ):
            with self.subTest(data=label):
                done = run(genuine + line)
                self.assert_ok(done)
                self.assertNotIn("malformed-record", done.stdout)

    def test_signature_decimals_are_compared_exactly_in_json_and_row_exemplars(self) -> None:
        tool = _tool()

        def signature(weight: str) -> dict:
            return tool.loads(
                '{"family": "spine", "inverse": "unsigned", "selector_fields": [], '
                f'"tolerance": [{weight}, {{"edge": {weight}}}]}}'
            )

        def donor(form: str, weight: str) -> tuple[Repo, str]:
            root = Path(tempfile.mkdtemp(prefix="signature-", dir=self.repo.root.parent)) / "donor"
            repo = Repo(root)
            repo.write("go.mod", "module example.test\n")
            repo.write("p/p.go", "package p\nfunc Moved() int { return 1 }\n")
            body = (
                '{"family": "spine", "inverse": "unsigned", "selector_fields": [], '
                f'"tolerance": [{weight}, {{"edge": {weight}}}]}}'
            )
            if form == "json":
                path = "exemplar/rows.json"
                repo.write(path, '{"signature": ' + body + ', "id": "row-1"}\n')
            else:
                path = "exemplar/rows.go"
                repo.write(path, "package exemplar\n\n// QQ06ROW " + '{"id": "row-1", "signature": ' + body + "}\n")
            repo.write_json("vec/spec.json", {"fields": {"outcome": "refused"}, "inputs": {}, "selectors": {}})
            git(root, "init", "-b", "main")
            git(root, "add", "-A")
            git(root, "commit", "-m", "fixture")
            repo.sha = git_out(root, "rev-parse", "HEAD")
            return repo, path

        def spec(repo: Repo, row: str, path: str, weight: str) -> dict:
            return repo.base(
                row,
                mapping_rows=[repo.pattern("sig-row", "specification", ["sig-case"], "sig-assert", signature(weight), path, {})],
                expectations=[repo.expectation(
                    "sig-case", "specification", [repo.bound("sig-row", "sig-assert", "TestEcho")], {},
                    [repo.ref("specification", "vec/spec.json")],
                )],
            )

        for form in ("json", "row"):
            for weight, neighbour in (("1.0000000000000003", "1.0000000000000002"), ("1.0000000000000002", "1.0000000000000003")):
                with self.subTest(form=form, exemplar=weight):
                    repo, path = donor(form, weight)
                    matched = repo.generate(spec(repo, "sig-match", path, weight))
                    self.assert_ok(matched)
                    self.assertNotIn("Traceback", matched.stderr)
                    self.assertIn(weight, repo.manifest_path("sig-match").read_text(encoding="utf-8"))
                    self.assert_ok(repo.check("sig-match"))
                    # The neighbouring digit string is another signature, in generate and in check.
                    refused = repo.generate(spec(repo, "sig-neighbour", path, neighbour))
                    self.assert_fail(refused, "signature-mismatch row: sig-row")
                    self.assertNotIn("Traceback", refused.stderr)
                    self.assertFalse(repo.manifest_path("sig-neighbour").exists())
                    forged = repo.root / "acceptance" / "manifests" / "sig-forged.json"
                    text = repo.manifest_path("sig-match").read_text(encoding="utf-8")
                    self.assertIn(weight, text)
                    forged.write_text(text.replace(weight, neighbour), encoding="utf-8")
                    self.assert_fail(repo.check("sig-forged", manifest=forged), "signature-mismatch row: sig-row")
                    # A quoted or float-coerced spelling is not the exact number either.
                    quoted = repo.root / "acceptance" / "manifests" / "sig-quoted.json"
                    quoted.write_text(text.replace(weight, f'"{weight}"'), encoding="utf-8")
                    self.assert_fail(repo.check("sig-quoted", manifest=quoted), "signature-mismatch row: sig-row")

    def test_cross_repository_bare_marker_with_a_crlf_line_end_is_a_malformed_record(self) -> None:
        row = "cross-bare-marker-crlf"
        result, given, fields, checkout = self._routed_probe(row)

        def run(body: str) -> subprocess.CompletedProcess[str]:
            return self.repo.compare_routed(row, None, ("modbusreg", checkout(body)))

        genuine = result + given + fields
        # The Go source `\r` before fmt.Println's line feed makes a CRLF line end.
        for marker in ("MANIFEST_FIELD", "MANIFEST_INPUT", "MANIFEST_RESULT", "MANIFEST_META"):
            for tail in ("", " ", "\\t"):
                for label, emit in (
                    ("plain", 'fmt.Println("%s%s\\r")\n'),
                    ("indent", 'fmt.Println("    %s%s\\r")\n'),
                    ("log prefix", 't.Log("%s%s\\r")\n'),
                ):
                    with self.subTest(marker=marker, tail=tail, frame=label):
                        failed = run(genuine + emit % (marker, tail))
                        self.assert_fail(
                            failed, "malformed-record case=local-blue row=projection assertion=row-output",
                            f"marker={marker} count=1",
                        )
                        self.assertNotIn("compare: ok", failed.stdout)
        # The bare form with a line feed only fails the same way.
        self.assert_fail(run(genuine + 'fmt.Println("MANIFEST_FIELD")\n'), "marker=MANIFEST_FIELD count=1")
        # A valid record with a CRLF line end still passes.
        self.assert_ok(run(result + given + 'fmt.Println("MANIFEST_FIELD {\\"field\\":\\"note\\",\\"expected\\":\\"prior blue row\\",\\"observed\\":\\"prior blue row\\"}\\r")\n'
                           + 'fmt.Println("MANIFEST_FIELD {\\"field\\":\\"value\\",\\"expected\\":2,\\"observed\\":2}\\r")\n'))
        # Only the one terminal carriage return goes. Another, a longer token or a carriage return
        # inside the line leaves a different token, which is not a record.
        for label, line in (
            ("longer token", 'fmt.Println("MANIFEST_FIELDS\\r")\n'),
            ("longer token with payload", 'fmt.Println("MANIFEST_FIELDS {broken\\r")\n'),
            ("suffix", 'fmt.Println("MANIFEST_FIELD_EXTRA\\r")\n'),
            ("two carriage returns", 'fmt.Println("MANIFEST_FIELD\\r\\r")\n'),
            ("interior carriage return", 'fmt.Println("MANIFEST_FIELD\\rx")\n'),
            ("interior then terminal", 'fmt.Println("MANIFEST_FIELD\\rx\\r")\n'),
            ("prose", 'fmt.Println("see MANIFEST_FIELD\\r")\n'),
            ("eight-space continuation", 'fmt.Println("        MANIFEST_FIELD\\r")\n'),
        ):
            with self.subTest(data=label):
                done = run(genuine + line)
                self.assert_ok(done)
                self.assertNotIn("malformed-record", done.stdout)

    def test_cross_repository_ordinary_work_runs_in_the_checkout_of_its_assigned_owner(self) -> None:
        # One manifest holds a donor-side case, an ordinary case, test or assertion of modbusreg and a
        # routed case of modbusreg. Both modbusreg items share the test path and name of the donor-side
        # case, and the output of each checkout shows which one ran.
        path = "dest/projection_test.go"

        def bound(repository: str) -> dict:
            return {
                "row": "projection", "assertion": "row-output",
                "destination": {"repository": repository, "path": path, "test": "TestProjection"},
            }

        retained = {
            "case": "local-red", "kind": "retained", "rows": [bound("gateway")],
            "references": [self.repo.ref("donor-output", "vec/local-red.json")],
        }
        cross = {
            "case": "local-blue", "kind": "cross-repository", "rows": [bound("modbusreg")],
            "references": [self.repo.ref("donor-output", "vec/local-blue.json")],
        }
        specification_bound = self.repo.bound("refusal", "refused-read", "TestEcho")
        specification_bound["destination"]["repository"] = "modbusreg"
        specification = self.repo.expectation(
            "refusal", "specification", [specification_bound], {},
            [self.repo.ref("specification", "vec/direct-specification.json")],
        )
        package = "closure/mixed"
        whole_test = {
            "name": "TestHostComposition", "file": f"{package}/host_test.go",
            "repository": "modbusreg", "path": path, "test": "TestProjection",
        }
        forms = {
            "case": self.repo.base("triple-case", expectations=[retained, specification, cross]),
            "test": self.repo.base("triple-test", symbol_moves=[
                self.repo.symbol(package, f"{package}/moved.go", "Moved", "engine/moved.go"),
            ], new_files=[{"repository": "modbusreg", "path": path}],
                test_comparisons=[whole_test], expectations=[retained, cross]),
            "assertion": self.repo.base(
                "triple-assertion",
                moves=[self.repo.move("closure/split/moved.go", "engine/split.go")],
                assertions=[{
                    "function": FN, "name": name, "destination_repository": "modbusreg",
                    "destination_path": "dest/echo_test.go", "test": "TestEcho",
                } for name in ("transaction-event", "observed-symbol")], expectations=[retained, cross],
            ),
        }
        printing = (
            'func print(t *testing.T, key string, expected any, note string, value any) {\n'
            '    fmt.Printf("MANIFEST_RESULT case=local-%s row=projection assertion=row-output\\n", key)\n'
            '    fmt.Printf("MANIFEST_INPUT raw={%q:%q}\\n", "selector", key)\n'
            '    for _, field := range []map[string]any{\n'
            '        {"field": "note", "expected": "prior " + key + " row", "observed": note},\n'
            '        {"field": "value", "expected": expected, "observed": value},\n'
            '    } {\n'
            '        data, err := json.Marshal(field)\n'
            '        if err != nil { t.Fatal(err) }\n'
            '        fmt.Printf("MANIFEST_FIELD %s\\n", data)\n'
            '    }\n'
            '}\n'
        )
        head = 'package dest\n\nimport ("encoding/json"; "fmt"; "os"; "testing")\n\n' + printing + "\n"
        # Donor side: only its own case may run here.
        gateway_witness = head + (
            "func TestProjection(t *testing.T) {\n"
            '    if os.Getenv("MANIFEST_CASE") != "local-red" { t.Fatal("not the donor-side checkout") }\n'
            '    print(t, "red", nil, "prior red row", nil)\n'
            "}\n"
        )
        # Owner side: the routed case and the whole-test comparison (no case) may run here.
        modbus_witness = head + (
            "func TestProjection(t *testing.T) {\n"
            '    switch os.Getenv("MANIFEST_CASE") {\n'
            '    case "local-blue":\n'
            '        print(t, "blue", 2, "prior blue row", 2)\n'
            '    case "":\n'
            "    default:\n"
            '        t.Fatal("not the owner checkout")\n'
            "    }\n"
            "}\n"
        )

        def checkout(witness: str, echo: bool) -> Path:
            target = self.repo.private_dest()
            plant(target, "projection.go", LOCAL_PROJECTION.replace("package local", "package dest"))
            plant(target, "projection_test.go", witness)
            if not echo:
                (target / "dest" / "echo_test.go").unlink()
            return target

        for form, spec in forms.items():
            row = spec["row"]
            with self.subTest(form=form):
                self.assert_ok(self.repo.generate(spec))
                gateway = checkout(gateway_witness, echo=False)
                modbus = checkout(modbus_witness, echo=True)
                # The distinct layout compares: nothing of modbusreg runs in --destination.
                done = self.repo.compare_routed(row, gateway, ("modbusreg", modbus))
                self.assert_ok(done)
                self.assertIn("route case=local-blue", done.stdout)
                self.assertNotIn("result=fail", done.stdout)
                self.assertNotIn("not-executed", done.stdout)
                # Swapped checkouts fail, so a misrouted run cannot pass.
                swapped = self.repo.compare_routed(row, modbus, ("modbusreg", gateway))
                self.assertNotEqual(swapped.returncode, 0, detail(swapped))
                self.assertNotIn("compare: ok", swapped.stdout)
                # A symlink spelling of the owner's checkout is the same one directory.
                self.assert_ok(self.repo.compare_routed(row, gateway, ("modbusreg", self._link(modbus))))
                # The two owners never share one directory, by path or by symlink.
                for label, args in (
                    ("same", (gateway, ("modbusreg", gateway))),
                    ("symlink", (gateway, ("modbusreg", self._link(gateway)))),
                ):
                    with self.subTest(form=form, shared=label):
                        failed = self.repo.compare_routed(row, *args)
                        self.assert_fail(failed, "ambiguous-checkout: modbusreg")
                        self.assertNotIn("route case=", failed.stdout)
                # Two directories for one owner stay ambiguous.
                other = checkout(modbus_witness, echo=True)
                failed = self.repo.compare_routed(
                    row, gateway, ("modbusreg", modbus), ("modbusreg", other),
                )
                self.assert_fail(failed, "ambiguous-checkout: modbusreg")
                self.assertNotIn("route case=", failed.stdout)
                # A missing ordinary file in the owner's checkout fails and does not fall back to --destination,
                # even when that directory holds a file of the same path.
                missing = checkout(modbus_witness, echo=True)
                if form == "test":
                    (missing / "dest" / "projection_test.go").unlink()
                    plant(gateway, "projection_test.go", modbus_witness)
                else:
                    (missing / "dest" / "echo_test.go").unlink()
                    plant(gateway, "echo_test.go", (modbus / "dest" / "echo_test.go").read_text(encoding="utf-8"))
                failed = self.repo.compare_routed(row, gateway, ("modbusreg", missing))
                self.assert_fail(failed)
                self.assertNotIn("compare: ok", failed.stdout)

    def test_cross_repository_and_specification_cases_of_one_repository_share_its_checkout(self) -> None:
        row = "cross-owner"
        test_path = "dest/projection_test.go"
        bound = self.repo.bound("refusal", "refused-read", "TestEcho")
        bound["destination"]["repository"] = "modbusreg"
        ordinary = self.repo.expectation(
            "refusal", "specification", [bound], {},
            [self.repo.ref("specification", "vec/direct-specification.json")],
        )
        cross = {
            "case": "local-blue", "kind": "cross-repository",
            "rows": [{
                "row": "projection", "assertion": "row-output",
                "destination": {"repository": "modbusreg", "path": test_path, "test": "TestProjection"},
            }],
            "references": [self.repo.ref("donor-output", "vec/local-blue.json")],
        }
        self.assert_ok(self.repo.generate(self.repo.base(row, expectations=[ordinary, cross])))
        modbus = self.repo.private_dest()
        plant(modbus, "projection.go", LOCAL_PROJECTION.replace("package local", "package dest"))
        plant(modbus, "projection_test.go", (
            "package dest\n\n"
            'import ("encoding/json"; "fmt"; "testing")\n\n'
            "func TestProjection(t *testing.T) {\n"
            '    fmt.Printf("MANIFEST_RESULT case=local-blue row=projection assertion=row-output\\n")\n'
            '    fmt.Printf("MANIFEST_INPUT raw={%q:%q}\\n", "selector", "blue")\n'
            '    for _, field := range []map[string]any{\n'
            '        {"field": "note", "expected": "prior blue row", "observed": "prior blue row"},\n'
            '        {"field": "value", "expected": 2, "observed": 2},\n'
            '    } {\n'
            '        data, err := json.Marshal(field)\n'
            '        if err != nil { t.Fatal(err) }\n'
            '        fmt.Printf("MANIFEST_FIELD %s\\n", data)\n'
            '    }\n'
            '}\n'
        ))
        # The ordinary case of modbusreg runs in --destination and the routed case in its checkout:
        # naming one directory for both is one owner with one directory, not a collision.
        for label, args in (
            ("both flags", (modbus, ("modbusreg", modbus))),
            ("destination only", (modbus,)),
        ):
            with self.subTest(owner=label):
                done = self.repo.compare_routed(row, *args)
                if label == "both flags":
                    self.assertNotIn("ambiguous-checkout", done.stdout)
                    self.assert_ok(done)
                else:
                    self.assert_fail(done, "checkout: modbusreg")
        # Two directories for that one owner are still ambiguous.
        other = self.repo.private_dest()
        self.assert_fail(
            self.repo.compare_routed(row, modbus, ("modbusreg", other)), "ambiguous-checkout: modbusreg",
        )
        # A different repository's ordinary work in the same directory is still refused.
        rows = self.repo.base("cross-owner-other", expectations=[
            self.repo.expectation(
                "refusal", "specification", [self.repo.bound("refusal", "refused-read", "TestEcho")], {},
                [self.repo.ref("specification", "vec/direct-specification.json")],
            ),
            cross,
        ])
        self.assert_ok(self.repo.generate(rows))
        self.assert_fail(
            self.repo.compare_routed("cross-owner-other", modbus, ("modbusreg", modbus)),
            "ambiguous-checkout: modbusreg",
        )

    def test_ordinary_work_of_a_routed_repository_cannot_hide_a_cross_owner_alias(self) -> None:
        # A donor-side case, an ordinary case of modbusreg and a cross-repository case of modbusreg:
        # one directory for both checkouts is two owners in one place, and ordinary modbusreg work
        # must not suppress that error.
        row = "cross-owner-alias"
        bound = self.repo.bound("refusal", "refused-read", "TestEcho")
        bound["destination"]["repository"] = "modbusreg"
        ordinary_modbus = self.repo.expectation(
            "refusal", "specification", [bound], {},
            [self.repo.ref("specification", "vec/direct-specification.json")],
        )
        cross = {
            "case": "local-blue", "kind": "cross-repository",
            "rows": [{
                "row": "projection", "assertion": "row-output",
                "destination": {"repository": "modbusreg", "path": "dest/projection_test.go", "test": "TestProjection"},
            }],
            "references": [self.repo.ref("donor-output", "vec/local-blue.json")],
        }
        donor_side = self.repo.expectation(
            "refusal-donor", "specification", [self.repo.bound("refusal-donor", "refused-read", "TestEcho")], {},
            [self.repo.ref("specification", "vec/direct-specification.json")],
        )
        self.assert_ok(self.repo.generate(self.repo.base(
            row, expectations=[donor_side, ordinary_modbus, cross],
        )))
        shared = self.repo.private_dest()
        alias = self.repo.root / ".tmp" / "alias-of-shared"
        alias.parent.mkdir(parents=True, exist_ok=True)
        if alias.is_symlink() or alias.exists():
            alias.unlink()
        alias.symlink_to(shared, target_is_directory=True)
        for label, args in (
            ("same spelling", (shared, ("modbusreg", shared))),
            ("symlink spelling", (shared, ("modbusreg", alias))),
            ("symlinked destination", (alias, ("modbusreg", shared))),
        ):
            with self.subTest(alias=label):
                failed = self.repo.compare_routed(row, *args)
                self.assert_fail(failed, "ambiguous-checkout: modbusreg")
                self.assertNotIn("compare: ok", failed.stdout)
                self.assertNotIn("route case=", failed.stdout)
        # The same error is reported exactly once.
        failed = self.repo.compare_routed(row, shared, ("modbusreg", shared))
        self.assertEqual(failed.stdout.count("ambiguous-checkout: modbusreg"), 1)
        # Distinct directories are a valid layout: the donor-side case runs in --destination and
        # both cases of modbusreg run in its assigned checkout.
        done = self.repo.compare_routed(row, shared, ("modbusreg", self.repo.private_dest()))
        self.assertNotIn("ambiguous-checkout", done.stdout)
        self.assertNotIn("checkout:", done.stdout)
        # One owner using its own directory under both spellings is not a collision.
        owner_only = self.repo.base("cross-owner-alias-one", expectations=[ordinary_modbus, cross])
        self.assert_ok(self.repo.generate(owner_only))
        for label, args in (
            ("same spelling", (shared, ("modbusreg", shared))),
            ("symlink spelling", (shared, ("modbusreg", alias))),
        ):
            with self.subTest(single_owner=label):
                done = self.repo.compare_routed("cross-owner-alias-one", *args)
                self.assertNotIn("ambiguous-checkout", done.stdout)

    def test_routed_transferred_assertion_needs_its_recorded_file_to_define_the_test(self) -> None:
        # A package-wide go test cannot tell which file supplied the assertion. In an assigned
        # checkout the recorded file must take part in the build and be the only active
        # declaration of the test, so a sibling file cannot stand in for it.
        cross = {
            "case": "local-blue", "kind": "cross-repository",
            "rows": [{
                "row": "projection", "assertion": "row-output",
                "destination": {"repository": "modbusreg", "path": "dest/projection_test.go", "test": "TestProjection"},
            }],
            "references": [self.repo.ref("donor-output", "vec/local-blue.json")],
        }
        witness = (
            'package dest\n\nimport ("encoding/json"; "fmt"; "testing")\n\n'
            "func TestProjection(t *testing.T) {\n"
            '    fmt.Printf("MANIFEST_RESULT case=local-blue row=projection assertion=row-output\\n")\n'
            '    fmt.Printf("MANIFEST_INPUT raw={%q:%q}\\n", "selector", "blue")\n'
            '    for _, field := range []map[string]any{\n'
            '        {"field": "note", "expected": "prior blue row", "observed": "prior blue row"},\n'
            '        {"field": "value", "expected": 2, "observed": 2},\n'
            '    } {\n'
            '        data, err := json.Marshal(field)\n'
            '        if err != nil { t.Fatal(err) }\n'
            '        fmt.Printf("MANIFEST_FIELD %s\\n", data)\n'
            '    }\n'
            '}\n'
        )
        spec = self.repo.base(
            "routed-sibling",
            moves=[self.repo.move("closure/split/moved.go", "engine/split.go")],
            assertions=[{
                "function": FN, "name": name, "destination_repository": "modbusreg",
                "destination_path": "dest/echo_test.go", "test": "TestEcho",
            } for name in ("transaction-event", "observed-symbol")], expectations=[cross],
        )
        self.assert_ok(self.repo.generate(spec))
        row = spec["row"]
        sibling = (
            'package dest\n\nimport ("fmt"; "os"; "testing")\n\n'
            "func TestEcho(t *testing.T) {\n"
            '    fmt.Printf("MANIFEST_RESULT case= row=%s assertion=%s\\n", '
            'os.Getenv("MANIFEST_ROW"), os.Getenv("MANIFEST_ASSERTION"))\n'
            "}\n"
        )

        def checkout() -> Path:
            target = self.repo.private_dest()
            plant(target, "projection.go", LOCAL_PROJECTION.replace("package local", "package dest"))
            plant(target, "projection_test.go", witness)
            return target

        # The real definition in the recorded file passes.
        real = checkout()
        self.assert_ok(self.repo.compare_routed(row, None, ("modbusreg", real)))
        # The recorded file is present but no longer defines the test; a sibling does, and emits
        # the same assertion. The package run succeeds, yet the declared test is not in the file.
        moved = checkout()
        echo = moved / "dest" / "echo_test.go"
        echo.write_text(
            echo.read_text(encoding="utf-8").replace(
                "func TestEcho(t *testing.T)    { report(t, false) }\n", "", 1,
            ), encoding="utf-8",
        )
        plant(moved, "sibling_test.go", sibling)
        failed = self.repo.compare_routed(row, None, ("modbusreg", moved))
        self.assert_fail(failed, "not-executed assertion=transaction-event", "not-executed assertion=observed-symbol")
        self.assertNotIn("compare: ok", failed.stdout)
        self.assertNotIn("test=TestEcho invocation-status", failed.stdout)
        # The recorded file is excluded from this build while the sibling defines the test.
        excluded = checkout()
        echo = excluded / "dest" / "echo_test.go"
        echo.write_text("//go:build never\n\n" + echo.read_text(encoding="utf-8"), encoding="utf-8")
        plant(excluded, "sibling_test.go", sibling)
        failed = self.repo.compare_routed(row, None, ("modbusreg", excluded))
        self.assert_fail(failed, "not-executed assertion=transaction-event", "not-executed assertion=observed-symbol")
        self.assertNotIn("compare: ok", failed.stdout)
        self.assertNotIn("test=TestEcho invocation-status", failed.stdout)
        # Two active declarations of the name are not attributable to the recorded file.
        twice = checkout()
        plant(twice, "sibling_test.go", sibling)
        failed = self.repo.compare_routed(row, None, ("modbusreg", twice))
        self.assert_fail(failed, "not-executed assertion=transaction-event")
        self.assertNotIn("compare: ok", failed.stdout)

    def test_routed_transferred_assertion_reports_a_failed_go_listing(self) -> None:
        # The listing of an assigned checkout can fail before any test is chosen, for instance for a
        # module that is not available. The verdict stays not-executed and Go's own error is shown
        # beside it, so the cause is not mistaken for a missing declaration. No other witness runs.
        if str(TOOL) not in sys.path:
            sys.path.insert(0, str(TOOL))
        import manifestlib

        entry = {
            "name": "transaction-event", "function": FN, "test": "TestEcho",
            "path": "dest/echo_test.go", "repository": "modbusreg",
        }
        healthy = self.repo.private_dest()
        lines, ran = manifestlib._run_transferred(healthy, entry, "row", routed=True)
        self.assertTrue(ran, lines)
        self.assertRegex(lines[0], r"result=pass")
        broken = self.repo.private_dest()
        module = broken / "go.mod"
        module.write_text(module.read_text(encoding="utf-8") + "\nrequire not a requirement\n", encoding="utf-8")
        lines, ran = manifestlib._run_transferred(broken, entry, "row", routed=True)
        self.assertFalse(ran)
        self.assertTrue(lines[0].startswith("not-executed assertion=transaction-event "), lines)
        self.assertTrue(any("go.mod" in line for line in lines[1:]), lines)
        self.assertFalse(any("result=pass" in line for line in lines), lines)
        # A missing declaration stays a plain not-executed without a Go error of its own.
        undeclared = self.repo.private_dest()
        echo = undeclared / "dest" / "echo_test.go"
        echo.write_text(
            echo.read_text(encoding="utf-8").replace(
                "func TestEcho(t *testing.T)    { report(t, false) }\n", "", 1,
            ), encoding="utf-8",
        )
        lines, ran = manifestlib._run_transferred(undeclared, entry, "row", routed=True)
        self.assertFalse(ran)
        self.assertEqual(len(lines), 1, lines)
        self.assertTrue(lines[0].startswith("not-executed assertion=transaction-event "), lines)

    def _cross_projection(self) -> tuple[dict, str]:
        cross = {
            "case": "local-blue", "kind": "cross-repository",
            "rows": [{
                "row": "projection", "assertion": "row-output",
                "destination": {"repository": "modbusreg", "path": "dest/projection_test.go", "test": "TestProjection"},
            }],
            "references": [self.repo.ref("donor-output", "vec/local-blue.json")],
        }
        witness = (
            'package dest\n\nimport ("encoding/json"; "fmt"; "testing")\n\n'
            "func TestProjection(t *testing.T) {\n"
            '    fmt.Printf("MANIFEST_RESULT case=local-blue row=projection assertion=row-output\\n")\n'
            '    fmt.Printf("MANIFEST_INPUT raw={%q:%q}\\n", "selector", "blue")\n'
            '    for _, field := range []map[string]any{\n'
            '        {"field": "note", "expected": "prior blue row", "observed": "prior blue row"},\n'
            '        {"field": "value", "expected": 2, "observed": 2},\n'
            '    } {\n'
            '        data, err := json.Marshal(field)\n'
            '        if err != nil { t.Fatal(err) }\n'
            '        fmt.Printf("MANIFEST_FIELD %s\\n", data)\n'
            '    }\n'
            '}\n'
        )
        return cross, witness

    def test_assigned_specification_input_rejects_a_repeated_member_beside_a_valid_marker(self) -> None:
        # A routed JSON MANIFEST_INPUT that names "raw" twice keeps only its last value in a plain
        # decoder, so the first one would be hidden. The record is malformed, whichever marker
        # precedes or follows it, and the genuine assigned witness stays the control.
        row = "assigned-spec-duplicate-input"
        bound = self.repo.bound("refusal", "refused-read", "TestEcho")
        bound["destination"]["repository"] = "modbusreg"
        owner_specification = self.repo.expectation(
            "refusal", "specification", [bound], {},
            [self.repo.ref("specification", "vec/direct-specification.json")],
        )
        cross, witness = self._cross_projection()
        self.assert_ok(self.repo.generate(self.repo.base(
            row, expectations=[owner_specification, cross],
        )))
        echo_line = "func TestEcho(t *testing.T)    { report(t, false) }\n"
        helper = (
            "\nfunc inputRecords(t *testing.T, mode string) {\n"
            '    raw, qualifiers := os.Getenv("MANIFEST_RAW"), os.Getenv("MANIFEST_QUALIFIERS")\n'
            '    clock, state := os.Getenv("MANIFEST_CLOCK"), os.Getenv("MANIFEST_STATE")\n'
            "    genuine := func() {\n"
            '        data, err := json.Marshal(map[string]string{"raw": raw, "qualifiers": qualifiers, "clock": clock, "state": state})\n'
            "        if err != nil { t.Fatal(err) }\n"
            '        fmt.Printf("MANIFEST_INPUT %s\\n", data)\n'
            "    }\n"
            "    duplicate := func() {\n"
            '        fmt.Printf("MANIFEST_INPUT {\\"raw\\":\\"wrong\\",\\"raw\\":%q,\\"qualifiers\\":%q,\\"clock\\":%q,\\"state\\":%q}\\n",\n'
            "        raw, qualifiers, clock, state)\n"
            "    }\n"
            "    switch mode {\n"
            '    case "genuine": genuine()\n'
            '    case "duplicate": duplicate()\n'
            '    case "genuine-first": genuine(); duplicate()\n'
            '    case "duplicate-first": duplicate(); genuine()\n'
            "    }\n"
            "}\n"
        )

        def owner(mode: str) -> Path:
            path = self.repo.private_dest()
            plant(path, "projection.go", LOCAL_PROJECTION.replace("package local", "package dest"))
            plant(path, "projection_test.go", witness)
            echo = path / "dest" / "echo_test.go"
            text = echo.read_text(encoding="utf-8")
            self.assertIn(echo_line, text)
            echo.write_text(
                text.replace(echo_line, f'func TestEcho(t *testing.T) {{ inputRecords(t, "{mode}"); report(t, false) }}\n', 1)
                + helper, encoding="utf-8",
            )
            return path

        # Control: a genuine JSON record in front of the ordinary record passes.
        self.assert_ok(self.repo.compare_routed(row, None, ("modbusreg", owner("genuine"))))
        malformed = (
            "malformed-record case=refusal row=refusal assertion=refused-read test=TestEcho "
            "marker=MANIFEST_INPUT count=1"
        )
        for mode in ("duplicate", "genuine-first", "duplicate-first"):
            with self.subTest(records=mode):
                failed = self.repo.compare_routed(row, None, ("modbusreg", owner(mode)))
                self.assert_fail(failed, malformed)
                self.assertNotIn("compare: ok", failed.stdout)
                self.assertRegex(failed.stdout, r"case=refusal row=refusal result=fail")

    def test_assigned_case_rejects_a_field_recorded_twice_in_either_order(self) -> None:
        # The decoder of a field record keeps the last one of a name, so a first value that
        # disagrees with the pin was hidden when a later record agreed with it. One field
        # identity holds for an assigned prior-output case and an assigned specification
        # case: two records of one field have no single value, whichever comes first.
        row = "assigned-duplicate-field"
        bound = self.repo.bound("refusal", "refused-read", "TestEcho")
        bound["destination"]["repository"] = "modbusreg"
        owner_specification = self.repo.expectation(
            "refusal", "specification", [bound], {},
            [self.repo.ref("specification", "vec/direct-specification.json")],
        )
        donor_specification = self.repo.expectation(
            "refusal-donor", "specification",
            [self.repo.bound("refusal-donor", "refused-read-donor", "TestEcho")], {},
            [self.repo.ref("specification", "vec/direct-specification.json")],
        )
        cross, witness = self._cross_projection()
        self.assert_ok(self.repo.generate(self.repo.base(
            row, expectations=[donor_specification, owner_specification, cross],
        )))
        echo_line = "func TestEcho(t *testing.T)    { report(t, false) }\n"
        helper = (
            "\nfunc fieldRecords(t *testing.T, mode string) {\n"
            "    wrong := func() {\n"
            '        fmt.Printf("MANIFEST_FIELD field=outcome expected=refused observed=other\\n")\n'
            "    }\n"
            "    switch mode {\n"
            '    case "wrong-first": wrong(); report(t, false)\n'
            '    case "wrong-last": report(t, false); wrong()\n'
            '    default: report(t, false)\n'
            "    }\n"
            "}\n"
        )
        value_line = '        {"field": "value", "expected": 2, "observed": 2},\n'
        wrong_value = '        {"field": "value", "expected": 2, "observed": 3},\n'
        witness_lines = {
            "single": value_line,
            "wrong-first": wrong_value + value_line,
            "wrong-last": value_line + wrong_value,
        }

        def owner(mode: str) -> Path:
            path = self.repo.private_dest()
            plant(path, "projection.go", LOCAL_PROJECTION.replace("package local", "package dest"))
            plant(path, "projection_test.go", witness.replace(value_line, witness_lines[mode], 1))
            echo = path / "dest" / "echo_test.go"
            text = echo.read_text(encoding="utf-8")
            self.assertIn(echo_line, text)
            echo.write_text(
                text.replace(echo_line, f'func TestEcho(t *testing.T) {{ fieldRecords(t, "{mode}") }}\n', 1)
                + helper, encoding="utf-8",
            )
            return path

        # Control: one record of each field passes, for the specification and the prior-output case.
        single = self.repo.compare_routed(row, self.repo.private_dest(), ("modbusreg", owner("single")))
        self.assert_ok(single)
        self.assertRegex(single.stdout, r"case=refusal row=refusal result=pass")
        for mode in ("wrong-first", "wrong-last"):
            with self.subTest(records=mode):
                failed = self.repo.compare_routed(row, self.repo.private_dest(), ("modbusreg", owner(mode)))
                self.assert_fail(
                    failed,
                    "duplicate-field case=refusal row=refusal assertion=refused-read test=TestEcho",
                    "duplicate-field case=local-blue row=projection assertion=row-output test=TestProjection",
                )
                self.assertNotIn("compare: ok", failed.stdout)
                self.assertRegex(failed.stdout, r"case=refusal row=refusal result=fail")
                self.assertRegex(failed.stdout, r"case=local-blue row=projection result=fail")
        # Unassigned single-checkout work is not refused for naming a field twice, but every
        # record is compared: the later agreeing one does not stand in for the wrong one.
        donor = self.repo.private_dest()
        echo = donor / "dest" / "echo_test.go"
        echo.write_text(
            echo.read_text(encoding="utf-8").replace(
                echo_line, 'func TestEcho(t *testing.T) { fieldRecords(t, "wrong-first") }\n', 1,
            ) + helper, encoding="utf-8",
        )
        done = self.repo.compare_routed(row, donor, ("modbusreg", owner("single")))
        self.assert_fail(done, "field assertion=refused-read-donor field=outcome expected=refused observed=other")
        self.assertRegex(done.stdout, r"case=refusal-donor row=refusal-donor result=fail")
        self.assertNotIn("duplicate-field", done.stdout)

    def test_routed_transferred_assertion_rejects_a_repeated_result_key(self) -> None:
        # The routed marker parser keeps the last value of a repeated key unless it is told to collect
        # malformed records. A MANIFEST_RESULT that names assertion twice is no result for either.
        cross, witness = self._cross_projection()
        spec = self.repo.base(
            "routed-duplicate-result",
            moves=[self.repo.move("closure/split/moved.go", "engine/split.go")],
            assertions=[{
                "function": FN, "name": name, "destination_repository": "modbusreg",
                "destination_path": "dest/echo_test.go", "test": "TestEcho",
            } for name in ("transaction-event", "observed-symbol")], expectations=[cross],
        )
        self.assert_ok(self.repo.generate(spec))
        row = spec["row"]
        echo_line = "func TestEcho(t *testing.T)    { report(t, false) }\n"
        helper = (
            "\nfunc resultRecords(t *testing.T, mode string) {\n"
            '    row, name := os.Getenv("MANIFEST_ROW"), os.Getenv("MANIFEST_ASSERTION")\n'
            '    valid := func(assertion string) {\n'
            '        fmt.Printf("MANIFEST_RESULT case= row=%s assertion=%s\\n", row, assertion)\n'
            "    }\n"
            '    repeated := func() {\n'
            '        fmt.Printf("MANIFEST_RESULT case= row=%s assertion=other assertion=%s\\n", row, name)\n'
            "    }\n"
            "    switch mode {\n"
            '    case "valid": valid(name)\n'
            '    case "repeated": repeated()\n'
            '    case "both": valid(name); repeated()\n'
            '    case "other": valid("other")\n'
            "    }\n"
            "}\n"
        )

        def checkout(mode: str) -> Path:
            target = self.repo.private_dest()
            plant(target, "projection.go", LOCAL_PROJECTION.replace("package local", "package dest"))
            plant(target, "projection_test.go", witness)
            echo = target / "dest" / "echo_test.go"
            text = echo.read_text(encoding="utf-8")
            self.assertIn(echo_line, text)
            echo.write_text(
                text.replace(echo_line, f'func TestEcho(t *testing.T) {{ resultRecords(t, "{mode}") }}\n', 1)
                + helper, encoding="utf-8",
            )
            return target

        # Control: a normal record of the named assertion is credited.
        done = self.repo.compare_routed(row, None, ("modbusreg", checkout("valid")))
        self.assert_ok(done)
        self.assertRegex(done.stdout, r"outcome assertion=transaction-event test=TestEcho .* result=pass")
        for mode in ("repeated", "both", "other"):
            with self.subTest(result=mode):
                failed = self.repo.compare_routed(row, None, ("modbusreg", checkout(mode)))
                self.assert_fail(
                    failed, "not-executed assertion=transaction-event", "not-executed assertion=observed-symbol",
                )
                self.assertNotIn("compare: ok", failed.stdout)
                self.assertNotRegex(failed.stdout, r"outcome assertion=\S+ test=TestEcho .* result=pass")

    def test_assigned_underscore_owner_resolves_its_specification_checkout(self) -> None:
        # An ordinary owner whose key the list grammar accepts (a leading underscore) is assigned like
        # any other owner in a routed comparison, and its specification case uses that one checkout.
        row = "assigned-underscore-owner"
        bound = self.repo.bound("refusal", "refused-read", "TestEcho")
        bound["destination"]["repository"] = "_lab"
        lab_specification = self.repo.expectation(
            "refusal", "specification", [bound], {},
            [self.repo.ref("specification", "vec/direct-specification.json")],
        )
        donor_specification = self.repo.expectation(
            "refusal-donor", "specification",
            [self.repo.bound("refusal-donor", "refused-read-donor", "TestEcho")], {},
            [self.repo.ref("specification", "vec/direct-specification.json")],
        )
        cross, witness = self._cross_projection()
        self.assert_ok(self.repo.generate(self.repo.base(
            row, expectations=[donor_specification, lab_specification, cross],
        )))

        def modbus() -> Path:
            path = self.repo.private_dest()
            plant(path, "projection.go", LOCAL_PROJECTION.replace("package local", "package dest"))
            plant(path, "projection_test.go", witness)
            return path

        lab_outcome = (
            r"outcome assertion=refused-read test=TestEcho invocation-status=\d+ "
            r"case=refusal row=refusal result=%s"
        )
        # The assigned directory judges the case; the --destination decoy would fail it.
        decoy = self.repo.private_dest()
        plant(decoy, "fail-assertion", "refused-read")
        done = self.repo.compare_routed(row, decoy, ("modbusreg", modbus()), ("_lab", self.repo.private_dest()))
        self.assert_ok(done)
        self.assertRegex(done.stdout, lab_outcome % "pass")
        # Inverse: the assigned directory fails while --destination would pass.
        broken = self.repo.private_dest()
        plant(broken, "fail-assertion", "refused-read")
        failed = self.repo.compare_routed(
            row, self.repo.private_dest(), ("modbusreg", modbus()), ("_lab", broken),
        )
        self.assert_fail(failed, "case=refusal ")
        self.assertRegex(failed.stdout, lab_outcome % "fail")
        # A key that no ordinary owner of the manifest uses is still refused, and so is the donor key.
        refused = self.repo.compare_routed(
            row, self.repo.private_dest(), ("modbusreg", modbus()), ("_lab", self.repo.private_dest()),
            ("_other", self.repo.private_dest()),
        )
        self.assert_fail(refused, "invalid-repository: _other")
        self.assertNotIn("route case=", refused.stdout)
        # Without a cross-repository case the assignment is still list-only and refused.
        single = self.repo.base("assigned-underscore-single", expectations=[lab_specification])
        self.assert_ok(self.repo.generate(single))
        failed = self.repo.compare_routed(
            "assigned-underscore-single", self.repo.private_dest(), ("_lab", self.repo.private_dest()),
        )
        self.assert_fail(failed, "invalid-repository: _lab")

    def test_spare_destination_is_ignored_when_several_ordinary_owners_are_assigned(self) -> None:
        # Two assigned ordinary owners and a cross-repository case, no work for --destination: a
        # spare --destination cannot be a second checkout of either owner, so it changes nothing.
        cross = {
            "case": "local-blue", "kind": "cross-repository",
            "rows": [{
                "row": "projection", "assertion": "row-output",
                "destination": {"repository": "modbusreg", "path": "dest/projection_test.go", "test": "TestProjection"},
            }],
            "references": [self.repo.ref("donor-output", "vec/local-blue.json")],
        }
        witness = (
            'package dest\n\nimport ("encoding/json"; "fmt"; "testing")\n\n'
            "func TestProjection(t *testing.T) {\n"
            '    fmt.Printf("MANIFEST_RESULT case=local-blue row=projection assertion=row-output\\n")\n'
            '    fmt.Printf("MANIFEST_INPUT raw={%q:%q}\\n", "selector", "blue")\n'
            '    for _, field := range []map[string]any{\n'
            '        {"field": "note", "expected": "prior blue row", "observed": "prior blue row"},\n'
            '        {"field": "value", "expected": 2, "observed": 2},\n'
            '    } {\n'
            '        data, err := json.Marshal(field)\n'
            '        if err != nil { t.Fatal(err) }\n'
            '        fmt.Printf("MANIFEST_FIELD %s\\n", data)\n'
            '    }\n'
            '}\n'
        )

        def ordinary(case: str, repository: str) -> dict:
            bound = self.repo.bound(case, "refused-read", "TestEcho")
            bound["destination"]["repository"] = repository
            return self.repo.expectation(
                case, "specification", [bound], {},
                [self.repo.ref("specification", "vec/direct-specification.json")],
            )

        row = "two-owners-spare"
        self.assert_ok(self.repo.generate(self.repo.base(row, expectations=[
            ordinary("refusal", "modbusreg"), ordinary("refusal-matter", "matterreg"), cross,
        ])))
        modbus, matter, spare = self.repo.private_dest(), self.repo.private_dest(), self.repo.private_dest()
        plant(modbus, "projection.go", LOCAL_PROJECTION.replace("package local", "package dest"))
        plant(modbus, "projection_test.go", witness)
        assigned = (("modbusreg", modbus), ("matterreg", matter))
        without = self.repo.compare_routed(row, None, *assigned)
        self.assert_ok(without)
        with_spare = self.repo.compare_routed(row, spare, *assigned)
        self.assertNotIn("ambiguous-checkout", with_spare.stdout)
        self.assert_ok(with_spare)
        self.assertEqual(without.stdout, with_spare.stdout)
        # Owners that share one directory still collide, with or without the spare argument.
        for destination in (None, spare):
            failed = self.repo.compare_routed(row, destination, ("modbusreg", modbus), ("matterreg", modbus))
            self.assert_fail(failed, "ambiguous-checkout:")
        # One owner with two different directories is still ambiguous.
        failed = self.repo.compare_routed(
            row, spare, ("modbusreg", modbus), ("modbusreg", spare), ("matterreg", matter),
        )
        self.assert_fail(failed, "ambiguous-checkout: modbusreg")

    def test_ordinary_owner_of_a_run_is_the_repository_its_destination_names(self) -> None:
        # A whole-test comparison and a transferred assertion name their destination repository,
        # so with a routed witness in that repository they follow the same rule as an ordinary case.
        package = "closure/mixed"
        cross = {
            "case": "local-blue", "kind": "cross-repository",
            "rows": [{
                "row": "projection", "assertion": "row-output",
                "destination": {"repository": "modbusreg", "path": "dest/projection_test.go", "test": "TestProjection"},
            }],
            "references": [self.repo.ref("donor-output", "vec/local-blue.json")],
        }
        passing = 'package dest\nimport "testing"\nfunc %s(t *testing.T) {}\n'
        witness = (
            'package dest\n\nimport ("encoding/json"; "fmt"; "testing")\n\n'
            "func TestProjection(t *testing.T) {\n"
            '    fmt.Printf("MANIFEST_RESULT case=local-blue row=projection assertion=row-output\\n")\n'
            '    fmt.Printf("MANIFEST_INPUT raw={%q:%q}\\n", "selector", "blue")\n'
            '    for _, field := range []map[string]any{\n'
            '        {"field": "note", "expected": "prior blue row", "observed": "prior blue row"},\n'
            '        {"field": "value", "expected": 2, "observed": 2},\n'
            '    } {\n'
            '        data, err := json.Marshal(field)\n'
            '        if err != nil { t.Fatal(err) }\n'
            '        fmt.Printf("MANIFEST_FIELD %s\\n", data)\n'
            '    }\n'
            '}\n'
        )
        retained = {
            "name": "TestHostComposition", "file": f"{package}/host_test.go",
            "repository": "modbusreg", "path": "dest/retained_test.go", "test": "TestRetained",
        }
        forms = {
            "test": self.repo.base("owner-test", symbol_moves=[
                self.repo.symbol(package, f"{package}/moved.go", "Moved", "engine/moved.go"),
            ], new_files=[{"repository": "modbusreg", "path": retained["path"]}],
                test_comparisons=[retained], expectations=[cross]),
            "assertion": self.repo.base(
                "owner-assertion",
                moves=[self.repo.move("closure/split/moved.go", "engine/split.go")],
                assertions=[{
                    "function": FN, "name": name, "destination_repository": "modbusreg",
                    "destination_path": "dest/echo_test.go", "test": "TestEcho",
                } for name in ("transaction-event", "observed-symbol")], expectations=[cross],
            ),
        }
        for form, spec in forms.items():
            row = spec["row"]
            with self.subTest(form=form):
                self.assert_ok(self.repo.generate(spec))
                ordinary = [item for item in self.repo.manifest(row)["destinations"] if item["kind"] == form]
                self.assertEqual({item["repository"] for item in ordinary}, {"modbusreg"})

                def checkout() -> Path:
                    path = self.repo.private_dest()
                    plant(path, "retained_test.go", passing % "TestRetained")
                    plant(path, "projection.go", LOCAL_PROJECTION.replace("package local", "package dest"))
                    plant(path, "projection_test.go", witness)
                    return path

                modbus, other = checkout(), checkout()
                # Positive control: one directory for the one owner, and the donor needs none.
                self.assert_ok(self.repo.compare_routed(row, modbus, ("modbusreg", modbus)))
                self.assert_ok(self.repo.compare_routed(row, modbus, ("modbusreg", self._link(modbus))))
                # Two directories for that one owner are ambiguous, and nothing runs.
                failed = self.repo.compare_routed(row, modbus, ("modbusreg", other))
                self.assert_fail(failed, "ambiguous-checkout: modbusreg")
                self.assertNotIn("outcome assertion=", failed.stdout)
                self.assertNotIn("result=pass", failed.stdout)
                # An explicit assignment is the owner's one checkout for its ordinary work too,
                # so no --destination is needed. Without the assignment the checkout is missing.
                self.assert_ok(self.repo.compare_routed(row, None, ("modbusreg", modbus)))
                self.assert_fail(
                    self.repo.compare_routed(row, modbus), "checkout: modbusreg",
                )
                # A missing ordinary test file in the owner's directory still fails.
                empty = self.repo.private_dest()
                plant(empty, "projection.go", LOCAL_PROJECTION.replace("package local", "package dest"))
                plant(empty, "projection_test.go", witness)
                for entry in ordinary:
                    (empty / entry["path"]).unlink(missing_ok=True)
                failed = self.repo.compare_routed(row, empty, ("modbusreg", empty))
                self.assert_fail(failed)
                self.assertNotIn("compare: ok", failed.stdout)

    def test_cross_repository_witness_keeps_a_field_whose_value_holds_a_unicode_line_break(self) -> None:
        row = "cross-nel"
        cross = {
            "case": "local-blue", "kind": "cross-repository",
            "rows": [{
                "row": "projection", "assertion": "row-output",
                "destination": {"repository": "modbusreg", "path": "dest/projection_test.go", "test": "TestProjection"},
            }],
            "references": [self.repo.ref("donor-output", "vec/local-blue.json")],
        }
        self.assert_ok(self.repo.generate(self.repo.base(row, expectations=[cross])))
        records = (
            'fmt.Printf("MANIFEST_RESULT case=local-blue row=projection assertion=row-output\\n")\n'
            'fmt.Printf("MANIFEST_INPUT raw={%q:%q}\\n", "selector", "blue")\n'
            'fmt.Println(`MANIFEST_FIELD {"field":"note","expected":"prior blue row","observed":"prior blue row"}`)\n'
            'fmt.Println(`MANIFEST_FIELD {"field":"value","expected":2,"observed":2}`)\n'
        )

        def checkout(detail: str) -> Path:
            path = self.repo.private_dest()
            plant(path, "projection.go", LOCAL_PROJECTION.replace("package local", "package dest"))
            extra = 'fmt.Println(`MANIFEST_FIELD {"field":"detail","expected":"","observed":"' + detail + '"}`)\n'
            plant(path, "projection_test.go", (
                'package dest\n\nimport ("fmt"; "testing")\n\n'
                "func TestProjection(t *testing.T) {\n" + records + extra + "}\n"
            ))
            return path

        # The extra field is unapproved with a plain value and must stay so with U+0085 or U+2028 inside it.
        for label, detail in (("plain", "x"), ("nel", "a\u0085b"), ("line-separator", "a\u2028b")):
            with self.subTest(detail=label):
                failed = self.repo.compare_routed(row, None, ("modbusreg", checkout(detail)))
                self.assert_fail(failed, "unapproved-difference: detail")
                self.assertNotIn("compare: ok", failed.stdout)

    def test_cross_repository_null_donor_is_the_missing_donor_diagnostic(self) -> None:
        row = "cross-null-donor"
        cross = {
            "case": "local-blue", "kind": "cross-repository",
            "rows": [{
                "row": "projection", "assertion": "row-output",
                "destination": {"repository": "modbusreg", "path": "dest/projection_test.go", "test": "TestProjection"},
            }],
            "references": [self.repo.ref("donor-output", "vec/local-blue.json")],
        }
        self.assert_ok(self.repo.generate(self.repo.base(row, expectations=[cross])))
        changed = json.loads(json.dumps(self.repo.manifest(row)))
        changed["donor"] = None
        path = self.repo.manifest_path(row).with_name("donor-null.json")
        path.write_text(json.dumps(changed), encoding="utf-8")
        modbus = self.repo.private_dest()
        plant(modbus, "projection_test.go", 'package dest\n\nimport "testing"\n\nfunc TestProjection(t *testing.T) {}\n')
        for failed in (
            self.repo.check(row, manifest=path),
            self.repo.compare_routed(row, None, ("modbusreg", modbus), manifest=path),
        ):
            self.assert_fail(failed, "donor-repository: missing")
            self.assertNotIn("compare: ok", failed.stdout)
            self.assertNotIn("Traceback", failed.stderr)

    def test_cross_repository_requires_an_identified_valid_donor(self) -> None:
        row = "cross-donor"
        cross = {
            "case": "local-blue", "kind": "cross-repository",
            "rows": [{
                "row": "projection", "assertion": "row-output",
                "destination": {"repository": "modbusreg", "path": "dest/projection_test.go", "test": "TestProjection"},
            }],
            "references": [self.repo.ref("donor-output", "vec/local-blue.json")],
        }
        # An empty donor repository refuses generation before any output is written.
        self.assert_fail(
            self.repo.generate(self.repo.base(row, donor_repository="", expectations=[cross])),
            "donor-repository: missing",
        )
        self.assert_absent(row)
        # An absent, array-valued or numeric donor is the same diagnostic, not a traceback.
        for label, donor in (("absent", None), ("array", ["gateway"]), ("number", 3)):
            with self.subTest(generate_donor=label):
                spec = self.repo.base(row, expectations=[cross])
                if donor is None:
                    del spec["donor_repository"]
                else:
                    spec["donor_repository"] = donor
                failed = self.repo.generate(spec)
                self.assert_fail(failed, "donor-repository: missing")
                self.assertNotIn("Traceback", failed.stderr)
                self.assert_absent(row)
        self.assert_ok(self.repo.generate(self.repo.base(row, expectations=[cross])))
        manifest = self.repo.manifest(row)
        modbus = self.repo.private_dest()
        plant(modbus, "projection_test.go", 'package dest\n\nimport "testing"\n\nfunc TestProjection(t *testing.T) {}\n')

        def variant(name: str, donor: object) -> Path:
            changed = json.loads(json.dumps(manifest))
            if donor is None:
                del changed["donor"]["repository"]
            else:
                changed["donor"]["repository"] = donor
            path = self.repo.manifest_path(row).with_name(name + ".json")
            path.write_text(json.dumps(changed), encoding="utf-8")
            return path

        for name, donor in (("empty", ""), ("blank", "  "), ("absent", None), ("number", 3)):
            with self.subTest(donor=name):
                path = variant("donor-" + name, donor)
                for failed in (
                    self.repo.check(row, manifest=path),
                    self.repo.compare_routed(row, None, ("modbusreg", modbus), manifest=path),
                ):
                    self.assert_fail(failed, "donor-repository: missing")
                    self.assertNotIn("route case=", failed.stdout)
                    self.assertNotIn("compare: ok", failed.stdout)
                    self.assertNotIn("Traceback", failed.stderr)
        # A malformed donor key is a diagnostic of the same checks, and a routing key cannot start with an underscore.
        for label in ("owner/gateway", "_gateway"):
            with self.subTest(donor=label):
                path = variant("donor-bad", label)
                for failed in (
                    self.repo.check(row, manifest=path),
                    self.repo.compare_routed(row, None, ("modbusreg", modbus), manifest=path),
                ):
                    self.assert_fail(failed, f"invalid-repository: {label}")
                    self.assertNotIn("route case=", failed.stdout)

    def test_ordinary_manifest_keeps_an_underscore_repository_key(self) -> None:
        # A literal key with a leading underscore named a sealed list before routing existed.
        row = "ordinary-underscore"
        self.assert_ok(self.repo.generate(self.repo.base(
            row, shared=[{"repository": "_lab", "path": "dest/other.go"}],
        )))
        self.assertTrue((self.repo.root / "acceptance" / "manifests" / f"{row}._lab.lst").is_file())
        self.assert_ok(self.repo.check(row))
        # The key format belongs to routing: an ordinary manifest generates, checks and compares
        # with any key that names a list file, as before.
        for number, key in enumerate(("other lab", ".lab", "lab.", "lab..x")):
            with self.subTest(key=key):
                row = f"ordinary-key-{number}"
                self.assert_ok(self.repo.generate(self.repo.base(
                    row, shared=[{"repository": key, "path": "dest/other.go"}],
                )))
                self.assertTrue((self.repo.root / "acceptance" / "manifests" / f"{row}.{key}.lst").is_file())
                self.assert_ok(self.repo.check(row))
                self.assert_ok(self.repo.compare(row, self.repo.dest))
        # The same key in a manifest with a cross-repository case is refused.
        cross, _moves = self._prior_exact_case("cross-repository", "routed-key", "vec/local-blue.json")
        for key in ("_lab/x", "other lab", ".lab"):
            with self.subTest(routed_key=key):
                self.assert_fail(
                    self.repo.generate(self.repo.base(
                        "routed-key", expectations=[cross], shared=[{"repository": key, "path": "dest/other.go"}],
                    )),
                    f"invalid-repository: {key}",
                )
                self.assert_absent("routed-key")

    def test_cross_repository_malformed_repository_key_is_a_diagnostic_and_retained_output_stays_sorted(self) -> None:
        row = "cross-malformed"
        bound = {
            "row": "projection", "assertion": "row-output",
            "destination": {"repository": "modbusreg", "path": "dest/projection_test.go", "test": "TestProjection"},
        }
        cross = {
            "case": "local-blue", "kind": "cross-repository", "rows": [bound],
            "references": [self.repo.ref("donor-output", "vec/local-blue.json")],
        }
        self.assert_ok(self.repo.generate(self.repo.base(row, expectations=[cross])))
        modbus = self.repo.private_dest()
        plant(modbus, "projection_test.go", 'package dest\n\nimport "testing"\n\nfunc TestProjection(t *testing.T) {}\n')
        manifest = self.repo.manifest(row)
        manifest["destinations"][0]["repository"] = ["modbusreg"]
        path = self.repo.manifest_path(row).with_name("array-repository.json")
        path.write_text(json.dumps(manifest), encoding="utf-8")
        failed = self.repo.compare_routed(row, None, ("modbusreg", modbus), manifest=path)
        self.assert_fail(failed, "invalid-destination case=local-blue row=projection assertion=row-output")
        self.assertNotIn("Traceback", failed.stderr)

        # A failing single-checkout comparison keeps its sorted, unique output.
        retained_row = "retained-sorted"
        retained = {
            "case": "local-red", "kind": "retained",
            "rows": [{**bound, "destination": {**bound["destination"], "repository": "gateway"}}],
            "references": [self.repo.ref("donor-output", "vec/local-red.json")],
        }
        self.assert_ok(self.repo.generate(self.repo.base(retained_row, expectations=[retained])))
        failing = self.repo.compare(retained_row, modbus)
        self.assert_fail(failing, "outcome assertion=row-output")
        lines = failing.stdout.splitlines()
        self.assertEqual(lines, sorted(set(lines)), failing.stdout)

    def test_cross_repository_diagnostics_follow_the_documented_form(self) -> None:
        row = "cross-diagnostics"
        cross = {
            "case": "local-blue", "kind": "cross-repository",
            "rows": [{
                "row": "projection", "assertion": "row-output",
                "destination": {"repository": "modbusreg", "path": "dest/projection_test.go", "test": "TestProjection"},
            }],
            "references": [self.repo.ref("donor-output", "vec/local-blue.json")],
        }
        self.assert_ok(self.repo.generate(self.repo.base(row, expectations=[cross])))
        modbus = self.repo.private_dest()
        plant(modbus, "projection_test.go", 'package dest\n\nimport "testing"\n\nfunc TestProjection(t *testing.T) {}\n')
        # An owner-qualified assignment is an invalid repository, not an unused one.
        qualified = self.repo.compare_routed(row, None, ("owner/modbusreg", modbus))
        self.assert_fail(qualified, "invalid-repository: owner/modbusreg")
        self.assertNotIn("unused-checkout", qualified.stdout)
        # A failed routed case prints its route line before its outcome.
        failed = self.repo.compare_routed(row, None, ("modbusreg", modbus))
        self.assert_fail(failed, "route case=local-blue", "outcome assertion=row-output")
        lines = failed.stdout.splitlines()
        route = next(i for i, line in enumerate(lines) if line.startswith("route case=local-blue"))
        outcome = next(i for i, line in enumerate(lines) if line.startswith("outcome assertion=row-output"))
        self.assertLess(route, outcome)

    def test_cross_repository_binding_rejects_aliases_escapes_stale_seals_and_missing_checkouts(self) -> None:
        test_path = "dest/projection_test.go"

        def cross(repository: str, path: str = test_path) -> dict:
            return {
                "case": "local-blue", "kind": "cross-repository",
                "rows": [{
                    "row": "projection", "assertion": "row-output",
                    "destination": {"repository": repository, "path": path, "test": "TestProjection"},
                }],
                "references": [self.repo.ref("donor-output", "vec/local-blue.json")],
            }

        # The donor and its public slug are one repository, so neither names a cross-repository witness.
        self.assert_fail(
            self.repo.generate(self.repo.base("alias-refused", expectations=[cross("helianthus-ebusgateway")])),
            "invalid-destination case=local-blue row=projection assertion=row-output",
        )
        self.assert_absent("alias-refused")
        # A witness path cannot leave the assigned checkout.
        for path in ("../outside_test.go", "dest/../../outside_test.go", "/abs_test.go", "dest//x_test.go"):
            with self.subTest(escape=path):
                self.assert_fail(
                    self.repo.generate(self.repo.base("escape-refused", expectations=[cross("modbusreg", path)])),
                    "invalid-destination case=local-blue row=projection assertion=row-output",
                )
                self.assert_absent("escape-refused")

        row = "cross-bindings"
        self.assert_ok(self.repo.generate(self.repo.base(row, expectations=[cross("modbusreg")])))
        modbus = self.repo.private_dest()
        stub = 'package dest\n\nimport "testing"\n\nfunc TestProjection(t *testing.T) {}\n'
        plant(modbus, "projection_test.go", stub)
        plant(modbus, "other_test.go", stub)
        assignment = ("modbusreg", modbus)
        self.assert_ok(self.repo.check(row))
        manifest = self.repo.manifest(row)

        def altered(name: str, change) -> Path:
            changed = json.loads(json.dumps(manifest))
            change(changed)
            path = self.repo.manifest_path(row).with_name(name)
            path.write_text(json.dumps(changed), encoding="utf-8")
            return path

        for field, value in (("repository", "helianthus-ebusgateway"), ("path", "../projection_test.go")):
            with self.subTest(changed=field):
                path = altered(
                    f"changed-{field}.json",
                    lambda m, f=field, v=value: m["destinations"][0].update({f: v}),
                )
                self.assert_fail(
                    self.repo.compare_routed(row, None, assignment, manifest=path),
                    "invalid-destination case=local-blue row=projection assertion=row-output",
                )

        # Changing the destination and its inline list together leaves the seal stale.
        def reroute(changed: dict) -> None:
            changed["destinations"][0]["path"] = "dest/other_test.go"
            next(item for item in changed["paths"] if item["repository"] == "modbusreg")["paths"] = [
                "dest/other_test.go"
            ]
        self.assert_fail(
            self.repo.compare_routed(row, None, assignment, manifest=altered("changed-seal.json", reroute)),
            "sealed-hash: modbusreg",
        )

        # A same-repository symbol destination needs the donor-side checkout to be named.
        def with_symbol(changed: dict) -> None:
            changed["destinations"].append({
                "kind": "symbol", "repository": "gateway", "path": "dest/missing.go",
                "package": "dest", "symbol": "Moved",
            })
        symbol_path = altered("changed-symbol.json", with_symbol)
        omitted = self.repo.compare_routed(row, None, assignment, manifest=symbol_path)
        self.assertNotEqual(omitted.returncode, 0, omitted.stdout)
        self.assertIn("checkout: gateway", omitted.stdout)
        self.assertNotIn("compare: ok", omitted.stdout)

        # A missing test file in the routed checkout is not found in another checkout.
        (modbus / "dest" / "projection_test.go").unlink()
        self.assert_fail(self.repo.compare_routed(row, None, assignment), f"absent: modbusreg:{test_path}")

        # A destination with no repository or path is reported, not raised.
        for field in ("repository", "path"):
            with self.subTest(removed=field):
                path = altered(f"removed-{field}.json", lambda m, f=field: m["destinations"][0].pop(f))
                failed = self.repo.compare_routed(row, None, assignment, manifest=path)
                self.assert_fail(failed, "invalid-destination case=local-blue row=projection assertion=row-output")
                self.assertNotIn("Traceback", failed.stderr)

    def test_cross_repository_binding_refuses_public_name_of_donor_and_missing_destination_before_running(self) -> None:
        test_path = "dest/projection_test.go"

        def cross(repository: str) -> dict:
            return {
                "case": "local-blue", "kind": "cross-repository",
                "rows": [{
                    "row": "projection", "assertion": "row-output",
                    "destination": {"repository": repository, "path": test_path, "test": "TestProjection"},
                }],
                "references": [self.repo.ref("donor-output", "vec/local-blue.json")],
            }

        # The public repository name of the donor is the donor, not another repository.
        self.assert_fail(
            self.repo.generate(self.repo.base("public-name-refused", expectations=[cross("helianthus-gateway")])),
            "invalid-destination case=local-blue row=projection assertion=row-output",
        )
        self.assert_absent("public-name-refused")

        # An ordinary case runs in --destination even when its repository is not the donor.
        bound = self.repo.bound("refusal", "refused-read", "TestEcho")
        ordinary = self.repo.expectation(
            "refusal", "specification", [bound], {},
            [self.repo.ref("specification", "vec/direct-specification.json")],
        )
        row = "cross-missing-destination"
        self.assert_ok(self.repo.generate(self.repo.base(row, expectations=[ordinary, cross("modbusreg")])))
        modbus = self.repo.private_dest()
        marker = modbus / "witness-ran"
        plant(modbus, "projection_test.go", (
            'package dest\n\nimport ("os"; "testing")\n\n'
            f'func TestProjection(t *testing.T) {{ os.WriteFile({json.dumps(str(marker))}, nil, 0o644) }}\n'
        ))
        assignment = ("modbusreg", modbus)
        # A missing --destination is reported, naming the repository of the ordinary case that
        # needs it, before any routed witness runs.
        absent = self.repo.root.parent / "absent-donor-checkout"
        failed = self.repo.compare_routed(row, absent, assignment)
        self.assert_fail(failed, "checkout: ebusgo")
        self.assertNotIn("checkout: gateway", failed.stdout)
        self.assertNotIn("route case=", failed.stdout)
        self.assertNotIn("Traceback", failed.stderr)
        self.assertFalse(marker.exists())

    def test_cross_repository_compare_refuses_two_spellings_of_one_destination(self) -> None:
        test_path = "dest/projection_test.go"
        cross = {
            "case": "local-blue", "kind": "cross-repository",
            "rows": [{
                "row": "projection", "assertion": "row-output",
                "destination": {"repository": "modbusreg", "path": test_path, "test": "TestProjection"},
            }],
            "references": [self.repo.ref("donor-output", "vec/local-blue.json")],
        }
        row = "cross-spellings"
        self.assert_ok(self.repo.generate(self.repo.base(row, expectations=[cross])))
        manifest = self.repo.manifest(row)
        modbus = self.repo.private_dest()
        plant(modbus, "projection.go", LOCAL_PROJECTION.replace("package local", "package dest"))
        plant(modbus, "projection_test.go", (
            'package dest\n\nimport ("fmt"; "testing")\n\n'
            'func TestProjection(t *testing.T) {\n'
            '    note, value := Moved("blue")\n'
            '    fmt.Printf("MANIFEST_RESULT case=local-blue row=projection assertion=row-output\\n")\n'
            '    fmt.Printf("MANIFEST_INPUT raw={%q:%q}\\n", "selector", "blue")\n'
            '    fmt.Printf("MANIFEST_FIELD {\\"field\\":\\"note\\",\\"expected\\":\\"prior blue row\\",\\"observed\\":%q}\\n", note)\n'
            '    fmt.Printf("MANIFEST_FIELD {\\"field\\":\\"value\\",\\"expected\\":2,\\"observed\\":%d}\\n", value)\n'
            '}\n'
        ))

        def altered(name: str, change) -> Path:
            changed = json.loads(json.dumps(manifest))
            change(changed)
            path = self.repo.manifest_path(row).with_name(name)
            path.write_text(json.dumps(changed), encoding="utf-8")
            return path

        # One literal key is reachable under the documented alias on the command line.
        self.assert_ok(self.repo.compare_routed(row, None, ("modbusreg", modbus)))
        self.assert_ok(self.repo.compare_routed(row, None, ("helianthus-modbusreg", modbus)))

        # Both spellings as sealed path keys are two receipt identities, not one checkout.
        def second_path_key(changed: dict) -> None:
            sealed = next(item for item in changed["paths"] if item["repository"] == "modbusreg")
            changed["paths"].append({**sealed, "repository": "helianthus-modbusreg"})
        # Both spellings as destination keys, an ordinary binding beside the cross-repository one.
        def second_destination_key(changed: dict) -> None:
            changed["destinations"].append({
                "kind": "symbol", "repository": "helianthus-modbusreg", "path": test_path,
                "package": "dest", "symbol": "Moved",
            })
        for name, change in (("path-keys", second_path_key), ("destination-keys", second_destination_key)):
            with self.subTest(ambiguous=name):
                path = altered(f"ambiguous-{name}.json", change)
                for assignment in (("modbusreg", modbus), ("helianthus-modbusreg", modbus)):
                    failed = self.repo.compare_routed(row, None, assignment, manifest=path)
                    self.assert_fail(failed, "ambiguous-destination: modbusreg")
                    self.assertNotIn("route case=", failed.stdout)
                    self.assertNotIn("Traceback", failed.stderr)

    def test_cross_repository_identity_ignores_letter_case_and_dotted_keys_stay_valid(self) -> None:
        test_path = "dest/projection_test.go"

        def cross(repository: str) -> dict:
            return {
                "case": "local-blue", "kind": "cross-repository",
                "rows": [{
                    "row": "projection", "assertion": "row-output",
                    "destination": {"repository": repository, "path": test_path, "test": "TestProjection"},
                }],
                "references": [self.repo.ref("donor-output", "vec/local-blue.json")],
            }

        # The public name of the donor in another letter case is still the donor.
        for spelling in ("Helianthus-Gateway", "HELIANTHUS-EBUSGATEWAY", "Gateway"):
            with self.subTest(donor=spelling):
                row = "case-" + spelling.lower()
                self.assert_fail(
                    self.repo.generate(self.repo.base(row, expectations=[cross(spelling)])),
                    "invalid-destination case=local-blue row=projection assertion=row-output",
                )
                self.assert_absent(row)

        # A valid different destination is routed by identity whatever the case of the assignment.
        row = "case-valid"
        self.assert_ok(self.repo.generate(self.repo.base(row, expectations=[cross("modbusreg")])))
        modbus = self.repo.private_dest()
        plant(modbus, "projection.go", LOCAL_PROJECTION.replace("package local", "package dest"))
        plant(modbus, "projection_test.go", (
            'package dest\n\nimport ("fmt"; "testing")\n\n'
            'func TestProjection(t *testing.T) {\n'
            '    note, value := Moved("blue")\n'
            '    fmt.Printf("MANIFEST_RESULT case=local-blue row=projection assertion=row-output\\n")\n'
            '    fmt.Printf("MANIFEST_INPUT raw={%q:%q}\\n", "selector", "blue")\n'
            '    fmt.Printf("MANIFEST_FIELD {\\"field\\":\\"note\\",\\"expected\\":\\"prior blue row\\",\\"observed\\":%q}\\n", note)\n'
            '    fmt.Printf("MANIFEST_FIELD {\\"field\\":\\"value\\",\\"expected\\":2,\\"observed\\":%d}\\n", value)\n'
            '}\n'
        ))
        for spelling in ("modbusreg", "Modbusreg", "Helianthus-ModbusReg"):
            with self.subTest(assignment=spelling):
                self.assert_ok(self.repo.compare_routed(row, None, (spelling, modbus)))
        # The sealed key keeps its literal spelling.
        self.assertEqual(
            [item["repository"] for item in self.repo.manifest(row)["paths"] if item["paths"] == [test_path]],
            ["modbusreg"],
        )

        # A donor spelled in two cases is one repository and cannot be a second destination key.
        manifest = self.repo.manifest(row)
        changed = json.loads(json.dumps(manifest))
        changed["paths"].append({**changed["paths"][0], "repository": "Helianthus-ModbusReg"})
        path = self.repo.manifest_path(row).with_name("case-ambiguous.json")
        path.write_text(json.dumps(changed), encoding="utf-8")
        failed = self.repo.compare_routed(row, None, ("modbusreg", modbus), manifest=path)
        self.assert_fail(failed, "ambiguous-destination: modbusreg")
        self.assertNotIn("route case=", failed.stdout)

        # An ordinary safe dotted key stays usable; the key that names the list file is unchanged.
        row = "key-dotted"
        self.assert_ok(self.repo.generate(self.repo.base(row, expectations=[cross("synthetic.repo")])))
        self.assertTrue((self.repo.root / "acceptance" / "manifests" / f"{row}.synthetic.repo.lst").is_file())
        self.assert_ok(self.repo.check(row))

    def test_cross_repository_checkout_is_checked_as_supplied_before_paths_collapse(self) -> None:
        test_path = "dest/projection_test.go"
        cross = {
            "case": "local-blue", "kind": "cross-repository",
            "rows": [{
                "row": "projection", "assertion": "row-output",
                "destination": {"repository": "modbusreg", "path": test_path, "test": "TestProjection"},
            }],
            "references": [self.repo.ref("donor-output", "vec/local-blue.json")],
        }
        row = "cross-supplied-directory"
        self.assert_ok(self.repo.generate(self.repo.base(row, expectations=[cross])))
        modbus = self.repo.private_dest()
        marker = modbus / "witness-ran"
        plant(modbus, "projection.go", LOCAL_PROJECTION.replace("package local", "package dest"))
        plant(modbus, "projection_test.go", (
            'package dest\n\nimport ("fmt"; "os"; "testing")\n\n'
            'func TestProjection(t *testing.T) {\n'
            f'    os.WriteFile({json.dumps(str(marker))}, nil, 0o644)\n'
            '    note, value := Moved("blue")\n'
            '    fmt.Printf("MANIFEST_RESULT case=local-blue row=projection assertion=row-output\\n")\n'
            '    fmt.Printf("MANIFEST_INPUT raw={%q:%q}\\n", "selector", "blue")\n'
            '    fmt.Printf("MANIFEST_FIELD {\\"field\\":\\"note\\",\\"expected\\":\\"prior blue row\\",\\"observed\\":%q}\\n", note)\n'
            '    fmt.Printf("MANIFEST_FIELD {\\"field\\":\\"value\\",\\"expected\\":2,\\"observed\\":%d}\\n", value)\n'
            '}\n'
        ))
        # An ordinary real path with a parent component, and a link to a real directory, still work.
        through = modbus / "dest" / ".."
        link = self.repo.root.parent / "modbus-link"
        link.symlink_to(modbus, target_is_directory=True)
        for spelling in (through, link):
            with self.subTest(real=str(spelling.name)):
                self.assert_ok(self.repo.compare_routed(row, None, ("modbusreg", spelling)))
                self.assertTrue(marker.exists())
                marker.unlink()

        # A missing directory followed by ``..`` is not a directory as supplied.
        missing = modbus / "missing-directory" / ".."
        self.assertFalse(missing.is_dir())
        for assignments in (
            (("modbusreg", missing),),
            (("modbusreg", modbus), ("modbusreg", missing)),
            (("modbusreg", missing), ("modbusreg", modbus)),
        ):
            with self.subTest(assignments=len(assignments)):
                failed = self.repo.compare_routed(row, None, *assignments)
                self.assert_fail(failed, "checkout: modbusreg")
                self.assertNotIn("route case=", failed.stdout)
                self.assertNotIn("Traceback", failed.stderr)
                self.assertFalse(marker.exists())

    def test_retained_destination_keeps_the_literal_donor_key_and_only_routing_uses_identity(self) -> None:
        test_path = "dest/projection_test.go"

        def prior(case: str, repository: str, kind: str = "retained") -> dict:
            return {
                "case": case, "kind": kind,
                "rows": [{
                    "row": "projection", "assertion": "row-output",
                    "destination": {"repository": repository, "path": test_path, "test": "TestProjection"},
                }],
                "references": [self.repo.ref("donor-output", f"vec/{case}.json")],
            }

        # The public name of the donor is not the literal donor key of a retained case.
        for name, expectations in (
            ("literal-single", [prior("local-red", "helianthus-gateway")]),
            ("literal-pair", [prior("local-red", "gateway"), prior("local-blue", "helianthus-gateway")]),
            ("literal-mixed", [
                prior("local-red", "gateway"), prior("local-blue", "helianthus-gateway"),
            ]),
        ):
            with self.subTest(manifest=name):
                if name == "literal-mixed":
                    expectations = [*expectations, {**prior("local-green", "modbusreg"), "kind": "cross-repository"}]
                    expectations[-1]["references"] = [self.repo.ref("donor-output", "vec/local-blue.json")]
                self.assert_fail(
                    self.repo.generate(self.repo.base(name, expectations=expectations)),
                    "invalid-destination case=",
                )
                self.assert_absent(name)

        # A manifest edited to the public name is refused by check and compare before any witness runs.
        row = "literal-edited"
        self.assert_ok(self.repo.generate(self.repo.base(row, expectations=[prior("local-red", "gateway")])))
        checkout = self.repo.private_dest()
        marker = checkout / "witness-ran"
        plant(checkout, "projection_test.go", (
            'package dest\n\nimport ("os"; "testing")\n\n'
            f'func TestProjection(t *testing.T) {{ os.WriteFile({json.dumps(str(marker))}, nil, 0o644) }}\n'
        ))
        changed = self.repo.manifest(row)
        changed["destinations"][0]["repository"] = "helianthus-gateway"
        for item in changed["paths"]:
            if item["repository"] == "gateway":
                item["repository"] = "helianthus-gateway"
        edited = self.repo.manifest_path(row).with_name("literal-edited-public.json")
        edited.write_text(json.dumps(changed), encoding="utf-8")
        compared = self.repo.compare_routed(row, checkout, manifest=edited)
        self.assert_fail(compared, "invalid-destination case=local-red row=projection assertion=row-output")
        self.assertFalse(marker.exists())
        self.assertNotIn("Traceback", compared.stderr)
        self.assertEqual(list(self.repo.root.glob("acceptance/receipts/*literal-edited*")), [])

    def test_cross_repository_package_selector_never_expands_to_another_package(self) -> None:
        row = "selector"
        test_path = "dest/one/projection_test.go"
        cross = {
            "case": "local-blue", "kind": "cross-repository",
            "rows": [{
                "row": "projection", "assertion": "row-output",
                "destination": {"repository": "modbusreg", "path": test_path, "test": "TestProjection"},
            }],
            "references": [self.repo.ref("donor-output", "vec/local-blue.json")],
        }
        expanding = "dest/.../projection_test.go"
        # An expanding selector is refused for a cross-repository case.
        bad = json.loads(json.dumps(cross))
        bad["rows"][0]["destination"]["path"] = expanding
        self.assert_fail(
            self.repo.generate(self.repo.base("selector-cross-repository", expectations=[bad])),
            "invalid-destination case=local-blue row=projection assertion=row-output",
        )
        self.assert_absent("selector-cross-repository")
        # A same-repository prior case keeps the path it could name before.
        kept = json.loads(json.dumps(bad))
        kept["kind"] = "retained"
        kept["rows"][0]["destination"]["repository"] = "gateway"
        self.assert_ok(self.repo.generate(self.repo.base("selector-retained", expectations=[kept])))
        self.assert_ok(self.repo.check("selector-retained"))

        # A manifest edited to the expanding path never runs a same-named witness of another package.
        self.assert_ok(self.repo.generate(self.repo.base(row, expectations=[cross])))
        manifest = self.repo.manifest(row)
        modbus = self.repo.private_dest()
        marker = modbus / "other-package-ran"
        (modbus / "dest" / "other").mkdir()
        plant(modbus, "other/projection_test.go", (
            'package other\n\nimport ("os"; "testing")\n\n'
            f'func TestProjection(t *testing.T) {{ os.WriteFile({json.dumps(str(marker))}, nil, 0o644) }}\n'
        ))
        changed = json.loads(json.dumps(manifest))
        for entry in changed["paths"] + changed["destinations"]:
            if entry.get("path") == test_path:
                entry["path"] = expanding
            if entry.get("paths") == [test_path]:
                entry["paths"] = [expanding]
        path = self.repo.manifest_path(row).with_name("selector-expanding.json")
        path.write_text(json.dumps(changed), encoding="utf-8")
        failed = self.repo.compare_routed(row, None, ("modbusreg", modbus), manifest=path)
        self.assert_fail(failed, "invalid-destination case=local-blue row=projection assertion=row-output")
        self.assertNotIn("route case=", failed.stdout)
        self.assertFalse(marker.exists())

    def test_ellipsis_in_a_file_name_is_not_an_expanding_selector(self) -> None:
        # Only the directory part of a path is the Go package selector.
        if str(TOOL) not in sys.path:
            sys.path.insert(0, str(TOOL))
        import manifestlib

        self.assertTrue(manifestlib._expanding_selector("dest/.../projection_test.go"))
        self.assertTrue(manifestlib._expanding_selector("dest/a.../projection_test.go"))
        self.assertTrue(manifestlib._expanding_selector(".../projection_test.go"))
        self.assertFalse(manifestlib._expanding_selector("dest/projection..._test.go"))
        self.assertFalse(manifestlib._expanding_selector("projection..._test.go"))
        self.assertTrue(manifestlib._contained_path("dest/projection..._test.go"))
        self.assertFalse(manifestlib._contained_path("dest/.../projection_test.go"))
        self.assertFalse(manifestlib._contained_path("dest/../projection_test.go"))
        test_path = "dest/projection..._test.go"
        expectation = {
            "case": "local-blue", "kind": "retained",
            "rows": [{
                "row": "projection", "assertion": "row-output",
                "destination": {"repository": "gateway", "path": test_path, "test": "TestProjection"},
            }],
            "references": [self.repo.ref("donor-output", "vec/local-blue.json")],
        }
        row = "ellipsis-name"
        self.assert_ok(self.repo.generate(self.repo.base(row, expectations=[expectation])))
        self.assert_ok(self.repo.check(row))
        bad = json.loads(json.dumps(expectation))
        bad["kind"] = "cross-repository"
        bad["rows"][0]["destination"].update({"repository": "modbusreg", "path": "dest/.../projection_test.go"})
        self.assert_fail(
            self.repo.generate(self.repo.base("ellipsis-dir", expectations=[bad])),
            "invalid-destination case=local-blue row=projection assertion=row-output",
        )

    def test_cross_repository_validation_is_shared_by_generate_check_and_compare(self) -> None:
        test_path = "dest/projection_test.go"

        def cross(repository: str) -> dict:
            return {
                "case": "local-blue", "kind": "cross-repository",
                "rows": [{
                    "row": "projection", "assertion": "row-output",
                    "destination": {"repository": repository, "path": test_path, "test": "TestProjection"},
                }],
                "references": [self.repo.ref("donor-output", "vec/local-blue.json")],
            }

        # An owner-qualified label cannot name a sealed list file: no list, partial or whole, is written.
        for label in ("Project-Helianthus/modbusreg", "modbus reg", "../modbusreg", ".modbusreg", "modbusreg.", "modbus..reg"):
            with self.subTest(key=label):
                row = "key-" + str(abs(hash(label)))
                self.assert_fail(
                    self.repo.generate(self.repo.base(row, expectations=[cross(label)])),
                    f"invalid-repository: {label}",
                )
                self.assert_absent(row)
        # The same holds for a shared path key of that manifest.
        row = "key-shared"
        self.assert_fail(
            self.repo.generate(self.repo.base(
                row, expectations=[cross("modbusreg")], shared=[{"repository": "owner/other", "path": "dest/other.go"}],
            )),
            "invalid-repository: owner/other",
        )
        self.assert_absent(row)

        # Valid plain ids, including a hyphen, an underscore and a digit, stay usable.
        row = "key-underscore"
        self.assert_ok(self.repo.generate(self.repo.base(row, expectations=[cross("synthetic_2-x")])))
        self.assertTrue((self.repo.root / "acceptance" / "manifests" / f"{row}.synthetic_2-x.lst").is_file())
        row = "key-valid"
        self.assert_ok(self.repo.generate(self.repo.base(row, expectations=[cross("eebus-go")])))

        # check and compare give the same failure for a manifest that carries such a key.
        manifest = self.repo.manifest(row)
        changed = json.loads(json.dumps(manifest))
        for entry in changed["paths"] + changed["destinations"]:
            if entry.get("repository") == "eebus-go":
                entry["repository"] = "Project-Helianthus/eebus-go"
        path = self.repo.manifest_path(row).with_name("key-invalid.json")
        path.write_text(json.dumps(changed), encoding="utf-8")
        checkout = self.repo.private_dest()
        for failed in (
            self.repo.check(row, manifest=path),
            self.repo.compare_routed(row, None, ("Project-Helianthus/eebus-go", checkout), manifest=path),
        ):
            self.assert_fail(failed, "invalid-repository: Project-Helianthus/eebus-go")
            self.assertNotIn("route case=", failed.stdout)
            self.assertNotIn("Traceback", failed.stderr)

        # A cross-repository case for modbusreg with a shared path of helianthus-modbusreg is refused
        # at generation, with no output, as compare would refuse it.
        row = "mixed-spellings"
        mixed = self.repo.base(
            row, expectations=[cross("modbusreg")],
            shared=[{"repository": "helianthus-modbusreg", "path": "dest/other.go"}],
        )
        self.assert_fail(self.repo.generate(mixed), "ambiguous-destination: modbusreg")
        self.assert_absent(row)
        # Without a cross-repository case both spellings generate as before.
        row = "mixed-spellings-ordinary"
        ordinary = self.repo.base(row, shared=[
            {"repository": "modbusreg", "path": "dest/one.go"},
            {"repository": "helianthus-modbusreg", "path": "dest/two.go"},
        ])
        self.assert_ok(self.repo.generate(ordinary))

        # check reports the ambiguity of a manifest altered to carry both spellings.
        row = "key-valid"
        changed = json.loads(json.dumps(manifest))
        sealed = changed["paths"][0]
        changed["paths"].append({**sealed, "repository": "helianthus-eebus-go"})
        path = self.repo.manifest_path(row).with_name("key-ambiguous.json")
        path.write_text(json.dumps(changed), encoding="utf-8")
        failed = self.repo.check(row, manifest=path)
        self.assert_fail(failed, "ambiguous-destination: eebus-go")

        # The documented alias is a positive case: a helianthus- key is reached as the id on the command line.
        row = "alias-key"
        self.assert_ok(self.repo.generate(self.repo.base(row, expectations=[cross("helianthus-modbusreg")])))
        modbus = self.repo.private_dest()
        plant(modbus, "projection.go", LOCAL_PROJECTION.replace("package local", "package dest"))
        plant(modbus, "projection_test.go", (
            'package dest\n\nimport ("fmt"; "testing")\n\n'
            'func TestProjection(t *testing.T) {\n'
            '    note, value := Moved("blue")\n'
            '    fmt.Printf("MANIFEST_RESULT case=local-blue row=projection assertion=row-output\\n")\n'
            '    fmt.Printf("MANIFEST_INPUT raw={%q:%q}\\n", "selector", "blue")\n'
            '    fmt.Printf("MANIFEST_FIELD {\\"field\\":\\"note\\",\\"expected\\":\\"prior blue row\\",\\"observed\\":%q}\\n", note)\n'
            '    fmt.Printf("MANIFEST_FIELD {\\"field\\":\\"value\\",\\"expected\\":2,\\"observed\\":%d}\\n", value)\n'
            '}\n'
        ))
        self.assert_ok(self.repo.compare_routed(row, None, ("modbusreg", modbus)))
        self.assert_ok(self.repo.compare_routed(row, None, ("helianthus-modbusreg", modbus)))

    def test_specification_with_empty_selectors_binds_without_a_mapping_row(self) -> None:
        row = "direct-specification"
        bound = self.repo.bound("refusal", "refused-read", "TestEcho")
        reference = self.repo.ref("specification", "vec/direct-specification.json")
        expectation = self.repo.expectation("refusal", "specification", [bound], {}, [reference])
        expected_destination = {
            "kind": "case", "case": "refusal", "row": "refusal", "assertion": "refused-read",
            **bound["destination"],
        }
        spec = self.repo.base(row, expectations=[expectation])
        self.assert_ok(self.repo.generate(spec))
        self.assertEqual(self.repo.manifest(row)["destinations"], [expected_destination])
        self.assert_ok(self.repo.check(row))
        compared = self.repo.compare(row, self.repo.dest)
        self.assert_ok(compared)
        self.assertIn("case=refusal row=refusal result=pass", compared.stdout)
        self.assertIn("field=outcome expected=refused observed=refused", compared.stdout)

        manifest = self.repo.manifest(row)
        manifest["destinations"] = []
        changed_path = self.repo.manifest_path(row).with_name("changed-direct-specification.json")
        changed_path.write_text(json.dumps(manifest), encoding="utf-8")
        self.assert_fail(self.repo.check(row, manifest=changed_path), "missing-destination case=refusal")
        self.assert_fail(self.repo.compare(row, self.repo.dest, manifest=changed_path), "missing-destination case=refusal")

        selector = {"command": SCALAR["command"]}
        for suffix, selected in (
            ("expectation", {**expectation, "selectors": selector}),
            ("binding", {**expectation, "rows": [{**bound, "selectors": selector}]}),
            ("reference", {**expectation, "references": [self.repo.ref("specification", "vec/meas.json")]}),
        ):
            with self.subTest(selectors=suffix):
                unmatched = f"{row}-{suffix}"
                self.assert_ok(self.repo.generate({**spec, "row": unmatched, "expectations": [selected]}))
                self.assertEqual(self.repo.manifest(unmatched)["destinations"], [])

        mapped = f"{row}-mapped"
        pattern = self.repo.pattern(
            "refusal", "specification", ["refusal"], "refused-read", self.repo.sig["scalar_rows.go"],
            EXEMPLARS["scalar_rows.go"], {},
        )
        self.assert_ok(self.repo.generate({**spec, "row": mapped, "mapping_rows": [pattern]}))
        self.assertEqual(self.repo.manifest(mapped)["destinations"], [expected_destination])
        self.assert_ok(self.repo.check(mapped))
        compared = self.repo.compare(mapped, self.repo.dest)
        self.assert_ok(compared)
        self.assertEqual(compared.stdout.count("case=refusal row=refusal result=pass"), 1)

    def test_same_repository_retained_test_reaches_move_through_typed_loader(self) -> None:
        repo, spec = self.constrained_donor("local-loader-")
        test_file = "p/loader_test.go"
        self.commit_files(repo, {
            "p/loader.go": "package p\nvar load = Moved\nfunc fill() int { return load() }\n",
            test_file: '''package p
import "testing"
func TestRetained(t *testing.T) {
    if fill() != 1 { t.Fatal("loaded value") }
}
func TestUnrelated(t *testing.T) {
    if unrelated() != 1 { t.Fatal("other value") }
}
func unrelated() int { return 1 }
''',
        })
        comparison = {
            "file": test_file, "name": "TestRetained", "repository": "gateway",
            "path": test_file, "test": "TestRetained",
        }
        row = "local-loader"
        spec = {
            **spec, "row": row, "donor_sha": repo.sha,
            "symbol_moves": [{**spec["symbol_moves"][0], "destination_repository": "gateway"}],
            "shared": [{"repository": "gateway", "path": test_file}],
            "test_comparisons": [comparison],
        }
        self.assert_ok(repo.generate(spec))
        manifest = repo.manifest(row)
        self.assertEqual(manifest["assertions"], [])
        self.assertIn({
            "kind": "test", "file": test_file, "name": "TestRetained",
            "function": "TestRetained", "moved_uses": ["p:Moved"],
        }, manifest["stays"])
        self.assertIn({"kind": "test", **comparison}, manifest["destinations"])
        self.assert_ok(repo.check(row))

        wrong_test = {**comparison, "name": "TestUnrelated"}
        self.assert_fail(repo.generate({**spec, "test_comparisons": [wrong_test]}),
                         f"unaccounted-test-comparison source={test_file}:TestUnrelated")
        wrong_assertion = {
            "package": "p", "function": "TestRetained", "name": "loaded-value",
            "destination_repository": "gateway", "destination_path": test_file, "test": "TestRetained",
        }
        self.assert_fail(repo.generate({**spec, "assertions": [wrong_assertion]}),
                         "unknown-assertion function=TestRetained assertion=loaded-value")
        self.commit_files(repo, {"p/unaccounted_test.go": '''package p
import "testing"
func TestUnaccounted(t *testing.T) {
    if Moved() != 1 { t.Fatal("moved value") }
}
'''})
        self.assert_fail(repo.generate({**spec, "donor_sha": repo.sha}), "left-behind: TestUnaccounted")

    def test_mixed_host_keeps_the_whole_test_without_a_destination(self) -> None:
        spec = self.repo.base("mixed-sample", moves=[self.repo.move("closure/mixed/moved.go", "engine/mixed.go")])
        self.assert_ok(self.repo.generate(spec))
        manifest = self.repo.manifest("mixed-sample")
        self.assertEqual(manifest["assertions"], [])
        self.assertEqual(
            [(item["kind"], item["name"]) for item in manifest["stays"]],
            [("test", "TestHostComposition")],
        )
        self.assert_ok(self.repo.check("mixed-sample"))

    def test_compares_a_retained_test_and_a_moved_test_under_its_new_name(self) -> None:
        row = "whole-test-comparison"
        package = "closure/mixed"
        donor_file = f"{package}/host_test.go"
        retained = {
            "name": "TestHostComposition", "file": donor_file,
            "repository": "ebusgo", "path": "dest/retained_test.go", "test": "TestRetained",
        }
        moved = {
            "name": "TestOnlyMoved", "file": "closure/left/left_test.go",
            "repository": "ebusgo", "path": "dest/transferred_test.go", "test": "TestRenamed",
        }
        spec = self.repo.base(row, symbol_moves=[
            self.repo.symbol(package, f"{package}/moved.go", "Moved", "engine/moved.go"),
            self.repo.symbol("closure/left", "closure/left/moved.go", "Moved", "engine/left.go"),
            self.repo.symbol("closure/left", moved["file"], moved["name"], moved["path"], renamed=moved["test"]),
        ], new_files=[
            {"repository": retained["repository"], "path": retained["path"]},
            {"repository": "other-repository", "path": moved["path"]},
        ], test_comparisons=[retained, moved])
        self.assert_ok(self.repo.generate(spec))
        manifest = self.repo.manifest(row)
        self.assertIn({"kind": "test", "name": retained["name"], "file": donor_file,
                       "function": retained["name"], "moved_uses": [f"{package}:Moved"]}, manifest["stays"])
        self.assertEqual([entry for entry in manifest["destinations"] if entry["kind"] == "test"],
                         [{"kind": "test", **entry} for entry in (retained, moved)])
        self.assert_ok(self.repo.check(row))

        dest = self.repo.private_dest()
        passing = 'package dest\nimport "testing"\nfunc %s(t *testing.T) {}\n'
        for entry in (retained, moved):
            plant(dest, Path(entry["path"]).name, passing % entry["test"])
        compared = self.repo.compare(row, dest)
        self.assert_ok(compared)
        for entry in (retained, moved):
            self.assertIn(f"test={entry['test']} invocation-status=0 result=pass", compared.stdout)

        changed_path = self.repo.manifest_path(row).with_name("changed-comparison.json")
        changed = self.repo.manifest(row)
        stay = next(item for item in changed["stays"] if item["name"] == retained["name"])
        for uses in ([], ["closure/mixed:Staying"]):
            stay["moved_uses"] = uses
            changed_path.write_text(json.dumps(changed), encoding="utf-8")
            self.assert_fail(self.repo.compare(row, dest, manifest=changed_path), "unaccounted-test-comparison")
        # A real moved symbol from a different package is not donor evidence for this test.
        stay["moved_uses"] = ["closure/left:Moved"]
        changed_path.write_text(json.dumps(changed), encoding="utf-8")
        self.assert_fail(self.repo.check(row, manifest=changed_path), "stays")

        plant(dest, "retained_test.go", passing.replace("{}", '{ t.Fatal("regression") }') % retained["test"])
        failed = self.repo.compare(row, dest)
        self.assert_fail(failed, "test=TestRetained invocation-status=1 result=fail",
                         "test=TestRenamed invocation-status=0 result=pass")
        plant(dest, "retained_test.go", passing.replace("{}", '{ t.Skip("not exercised") }') % retained["test"])
        self.assert_fail(self.repo.compare(row, dest), "not-executed", "test=TestRetained")
        # A same-named test elsewhere in the same package cannot stand in for the bound file.
        plant(dest, "retained_test.go", passing % "TestOther")
        plant(dest, "other_test.go", passing % retained["test"])
        self.assert_fail(self.repo.compare(row, dest), "not-executed", "test=TestRetained")
        plant(dest, "retained_test.go", "//go:build ignore\n\n" + passing % retained["test"])
        self.assert_fail(self.repo.compare(row, dest), "not-executed", "test=TestRetained")

        for field, (value, problem) in {
            "file": (donor_file, "unaccounted"),
            "name": ("TestUnbound", "unaccounted"),
            "repository": ("other-repository", "mismatched"),
            "path": (retained["path"], "mismatched"),
            "test": ("TestOther", "mismatched"),
        }.items():
            with self.subTest(field=field):
                changed = self.repo.manifest(row)
                entry = next(item for item in changed["destinations"] if item.get("test") == moved["test"])
                entry[field] = value
                changed_path = self.repo.manifest_path(row).with_name("changed-comparison.json")
                changed_path.write_text(json.dumps(changed), encoding="utf-8")
                self.assert_fail(self.repo.check(row, manifest=changed_path), f"{problem}-test-comparison")
                self.assert_fail(self.repo.compare(row, dest, manifest=changed_path), f"{problem}-test-comparison")

    def test_rejects_a_retained_test_binding_without_a_move(self) -> None:
        row = "retained-without-move"
        binding = {
            "name": "TestHostComposition", "file": "closure/mixed/host_test.go",
            "repository": "ebusgo", "path": "dest/retained_test.go", "test": "TestRetained",
        }
        spec = self.repo.base(row, new_files=[{
            "repository": binding["repository"], "path": binding["path"],
        }])
        self.assert_fail(self.repo.generate(dict(spec, test_comparisons=[binding])),
                         "unaccounted-test-comparison")
        self.assert_absent(row)
        self.assert_ok(self.repo.generate(spec))
        manifest = self.repo.manifest(row)
        manifest["stays"].append({"kind": "test", "name": binding["name"],
                                  "file": binding["file"], "function": binding["name"]})
        manifest["destinations"].append({"kind": "test", **binding})
        self.repo.manifest_path(row).write_text(json.dumps(manifest), encoding="utf-8")
        dest = self.repo.private_dest()
        plant(dest, "retained_test.go", 'package dest\nimport "testing"\nfunc TestRetained(t *testing.T) {}\n')
        with self.subTest(command="check"):
            self.assert_fail(self.repo.check(row), "unaccounted-test-comparison")
        with self.subTest(command="compare"):
            self.assert_fail(self.repo.compare(row, dest), "unaccounted-test-comparison")

    def test_split_mixed_function_accounts_every_assertion(self) -> None:
        assertions = [
            {
                "function": FN,
                "name": "transaction-event",
                "destination_repository": "ebusgo",
                "destination_path": "dest/echo_test.go",
                "test": "TestEcho",
            },
            {
                "function": FN,
                "name": "observed-symbol",
                "destination_repository": "ebusgo",
                "destination_path": "dest/echo_test.go",
                "test": "TestEcho",
            },
        ]
        spec = self.repo.base(
            "split-sample",
            moves=[self.repo.move("closure/split/moved.go", "engine/split.go")],
            assertions=assertions,
        )
        self.assert_ok(self.repo.generate(spec))
        manifest = self.repo.manifest("split-sample")
        transferred = {(item["function"], item["name"], tuple(item["helpers"])) for item in manifest["assertions"]}
        self.assertIn((FN, "transaction-event", ("CountTransactionEvents",)), transferred)
        self.assertIn((FN, "observed-symbol", ("ObservedSymbolCount",)), transferred)
        self.assertFalse(any(item["name"] == "completedTransactions" for item in manifest["assertions"]))
        self.assertEqual(
            [(item["kind"], item["function"], item["name"]) for item in manifest["stays"]],
            [("assertion", FN, "completedTransactions")],
        )
        self.assertTrue(any(item["kind"] == "assertion" and item["test"] == "TestEcho" for item in manifest["destinations"]))
        self.assert_ok(self.repo.check("split-sample"))
        missing = self.repo.base(
            "split-missing",
            moves=[self.repo.move("closure/split/moved.go", "engine/split.go")],
            assertions=[assertions[1]],
        )
        self.assert_fail(
            self.repo.generate(missing),
            f"unaccounted-assertion function={FN} assertion=transaction-event",
        )
        self.assert_absent("split-missing")
        omitted = self.repo.base("split-omitted", moves=[self.repo.move("closure/split/moved.go", "engine/split.go")])
        omitted_run = self.repo.generate(omitted)
        self.assert_fail(
            omitted_run,
            f"unaccounted-assertion function={FN} assertion=transaction-event",
            f"unaccounted-assertion function={FN} assertion=observed-symbol",
        )
        self.assert_absent("split-omitted")
        hosted = json.loads(self.repo.manifest_path("split-sample").read_text(encoding="utf-8"))
        hosted["assertions"] = []
        hosted["destinations"] = [item for item in hosted["destinations"] if item.get("kind") != "assertion"]
        hosted_path = self.repo.root / "acceptance" / "manifests" / "split-hosted.json"
        hosted_path.write_text(json.dumps(hosted), encoding="utf-8")
        self.assert_fail(
            self.repo.check("split-sample", manifest=hosted_path),
            f"unaccounted-assertion function={FN} assertion=transaction-event",
            f"unaccounted-assertion function={FN} assertion=observed-symbol",
        )

    def test_compare_runs_split_assertions_without_mapping_rows(self) -> None:
        assertions = [
            {
                "function": FN,
                "name": "transaction-event",
                "destination_repository": "ebusgo",
                "destination_path": "dest/echo_test.go",
                "test": "TestEcho",
            },
            {
                "function": FN,
                "name": "observed-symbol",
                "destination_repository": "ebusgo",
                "destination_path": "dest/echo_test.go",
                "test": "TestEcho",
            },
        ]
        spec = self.repo.base(
            "split-compare",
            moves=[self.repo.move("closure/split/moved.go", "engine/split.go")],
            assertions=assertions,
        )
        self.assert_ok(self.repo.generate(spec))
        manifest = self.repo.manifest("split-compare")
        self.assertEqual(manifest["patterns"], [])
        self.assertEqual(
            sorted(item["name"] for item in manifest["assertions"]),
            ["observed-symbol", "transaction-event"],
        )
        compared = self.repo.compare("split-compare", self.repo.dest)
        self.assert_ok(compared)
        outcomes = [line for line in compared.stdout.splitlines() if line.startswith("outcome ")]
        self.assertEqual(len(outcomes), 2, detail(compared))
        for name in ("transaction-event", "observed-symbol"):
            self.assertTrue(
                any(
                    f"assertion={name}" in line and "test=TestEcho" in line and line.endswith("result=pass")
                    for line in outcomes
                ),
                detail(compared),
            )
        self.assertIn("compare: ok", compared.stdout)
        failed_dest = self.repo.private_dest()
        plant(failed_dest, "fail-assertion", "observed-symbol\n")
        failed = self.repo.compare("split-compare", failed_dest)
        self.assert_fail(failed, "assertion=observed-symbol", "test=TestEcho", "result=fail")
        self.assertNotIn("compare: ok", failed.stdout)
        self.assertTrue(
            any(
                "assertion=transaction-event" in line and "test=TestEcho" in line and line.endswith("result=pass")
                for line in failed.stdout.splitlines()
            ),
            detail(failed),
        )
        absent = self.repo.private_dest()
        echo = absent / "dest" / "echo_test.go"
        echo.write_text(
            echo.read_text(encoding="utf-8").replace(
                "func TestEcho(t *testing.T)    { report(t, false) }\n",
                "",
                1,
            ),
            encoding="utf-8",
        )
        missing = self.repo.compare("split-compare", absent)
        self.assert_fail(
            missing,
            "not-executed move=split-compare",
            "not-executed assertion=transaction-event",
            "not-executed assertion=observed-symbol",
        )
        self.assertNotIn("compare: ok", missing.stdout)

    ALPHA = "closure/symbols/alpha"
    BETA = "closure/symbols/beta"

    def alpha_moves(self) -> list[dict]:
        core = f"{self.ALPHA}/core.go"
        return [
            self.repo.symbol(self.ALPHA, core, "Record", "engine/records.go"),
            self.repo.symbol(self.ALPHA, core, "Store", "engine/records.go"),
            self.repo.symbol(self.ALPHA, core, "Store.Put", "engine/records.go"),
            self.repo.symbol(self.ALPHA, core, "Store.Get", "engine/records.go"),
            self.repo.symbol(self.ALPHA, core, "cloneRecord", "engine/records.go", renamed="CloneRecord"),
        ]

    def beta_moves(self) -> list[dict]:
        record = f"{self.BETA}/record.go"
        return [
            self.repo.symbol(self.BETA, record, "Record", "engine/mcp.go", renamed="MCPRecord"),
            self.repo.symbol(self.BETA, record, "NewRecord", "engine/mcp.go", renamed="NewMCPRecord"),
            self.repo.symbol(self.BETA, record, "Record.Label", "engine/mcp.go"),
        ]

    def symbol_spec(self, row: str, moves: list[dict], **kwargs: object) -> dict:
        return self.repo.base(row, symbol_moves=moves, **kwargs)

    def clone_assertions(self) -> list[dict]:
        return [{
            "function": "TestStoreBehaviour",
            "name": "clone-name",
            "destination_repository": "ebusgo",
            "destination_path": "dest/echo_test.go",
            "test": "TestEcho",
        }]

    def test_symbol_moves_span_two_donor_packages(self) -> None:
        moves = self.alpha_moves() + self.beta_moves()
        spec = self.symbol_spec("symbols-two-packages", moves, assertions=self.clone_assertions())
        first = self.repo.generate(spec)
        second = self.repo.generate(spec)
        self.assert_ok(first)
        self.assertEqual(first.stdout, second.stdout)
        manifest = self.repo.manifest("symbols-two-packages")
        self.assertEqual(list(manifest), list(KEYS))
        self.assertEqual(
            [(item["package"], item["file"], item["name"]) for item in manifest["symbols"]],
            [
                (self.ALPHA, f"{self.ALPHA}/core.go", "Record"),
                (self.ALPHA, f"{self.ALPHA}/core.go", "Store"),
                (self.ALPHA, f"{self.ALPHA}/core.go", "Store.Get"),
                (self.ALPHA, f"{self.ALPHA}/core.go", "Store.Put"),
                (self.ALPHA, f"{self.ALPHA}/core.go", "cloneRecord"),
                (self.BETA, f"{self.BETA}/record.go", "NewRecord"),
                (self.BETA, f"{self.BETA}/record.go", "Record"),
                (self.BETA, f"{self.BETA}/record.go", "Record.Label"),
            ],
        )
        donor = next(item for item in manifest["paths"] if item["repository"] == "gateway")
        dest = next(item for item in manifest["paths"] if item["repository"] == "ebusgo")
        self.assertEqual(donor["paths"], [f"{self.ALPHA}/core.go", f"{self.BETA}/record.go"])
        self.assertEqual(dest["paths"], ["engine/mcp.go", "engine/records.go"])
        self.assertEqual([item["kind"] for item in manifest["stays"]], ["assertion"])
        self.assert_ok(self.repo.check("symbols-two-packages"))
        self.assert_ok(self.repo.compare("symbols-two-packages", self.repo.dest))

    def test_declared_names_only_are_counted(self) -> None:
        spec = self.symbol_spec("symbols-names", self.alpha_moves(), assertions=self.clone_assertions())
        completed = self.repo.generate(spec)
        self.assert_ok(completed)
        self.assertNotIn("outside-set", completed.stdout)
        uses = {item["name"]: item["uses"] for item in self.repo.manifest("symbols-names")["symbols"]}
        self.assertEqual(
            uses,
            {
                "Record": [],
                "Store": ["Record"],
                "Store.Get": ["Record", "Store"],
                "Store.Put": ["Record", "Store", "cloneRecord"],
                "cloneRecord": ["Record"],
            },
        )
        whole = self.repo.base(
            "symbols-whole-file",
            moves=[self.repo.move(f"{self.ALPHA}/core.go", "engine/core.go")],
        )
        self.assert_fail(self.repo.generate(whole), "outside-set: ")
        self.assert_absent("symbols-whole-file")

    def test_a_sibling_that_stays_must_be_declared(self) -> None:
        core = f"{self.ALPHA}/core.go"
        moves = [
            self.repo.symbol(self.ALPHA, core, "Record", "engine/records.go"),
            self.repo.symbol(self.ALPHA, core, "describe", "engine/records.go"),
        ]
        undeclared = self.repo.generate(self.symbol_spec("symbols-undeclared", moves))
        self.assert_fail(undeclared)
        self.assertEqual(undeclared.stdout, "outside-set: kept\n")
        self.assert_absent("symbols-undeclared")
        stays = [{"package": self.ALPHA, "path": f"{self.ALPHA}/stay.go", "symbol": "kept"}]
        declared = self.repo.generate(self.symbol_spec("symbols-declared", moves, stay_symbols=stays))
        self.assert_ok(declared)
        manifest = self.repo.manifest("symbols-declared")
        self.assertEqual(
            [item for item in manifest["stays"] if item["kind"] == "symbol"],
            [{"kind": "symbol", "name": "kept", "file": f"{self.ALPHA}/stay.go", "package": self.ALPHA}],
        )
        self.assertEqual(
            {item["name"]: item["uses"] for item in manifest["symbols"]},
            {"Record": [], "describe": ["Record"]},
        )
        self.assert_ok(self.repo.check("symbols-declared"))
        stripped = json.loads(self.repo.manifest_path("symbols-declared").read_text(encoding="utf-8"))
        stripped["stays"] = []
        path = self.repo.root / "acceptance" / "manifests" / "symbols-stripped.json"
        path.write_text(json.dumps(stripped), encoding="utf-8")
        self.assert_fail(self.repo.check("symbols-declared", manifest=path), "outside-set: kept")

    def test_methods_of_a_moved_type_are_siblings(self) -> None:
        core = f"{self.ALPHA}/core.go"
        moves = [
            self.repo.symbol(self.ALPHA, core, "Record", "engine/records.go"),
            self.repo.symbol(self.ALPHA, core, "Store", "engine/records.go"),
            self.repo.symbol(self.ALPHA, core, "Store.Put", "engine/records.go"),
            self.repo.symbol(self.ALPHA, core, "cloneRecord", "engine/records.go"),
        ]
        self.assertEqual(
            self.repo.generate(self.symbol_spec("symbols-methods", moves, assertions=self.clone_assertions())).stdout,
            "outside-set: Store.Get\n",
        )
        stays = [{"package": self.ALPHA, "path": core, "symbol": "Store.Get"}]
        self.assert_ok(self.repo.generate(self.symbol_spec("symbols-methods", moves, stay_symbols=stays, assertions=self.clone_assertions())))
        self.assert_ok(self.repo.check("symbols-methods"))

    def test_renamed_symbol_is_recorded_with_both_names(self) -> None:
        moves = self.alpha_moves() + self.beta_moves()
        self.assert_ok(self.repo.generate(self.symbol_spec("symbols-renames", moves, assertions=self.clone_assertions())))
        destinations = {
            (item["package"], item["name"]): item
            for item in self.repo.manifest("symbols-renames")["destinations"]
            if item["kind"] == "symbol"
        }
        self.assertEqual(destinations[(self.ALPHA, "cloneRecord")]["destination_name"], "CloneRecord")
        self.assertEqual(destinations[(self.BETA, "Record")]["destination_name"], "MCPRecord")
        self.assertEqual(destinations[(self.ALPHA, "Record")]["destination_name"], "Record")
        self.assertEqual(destinations[(self.BETA, "Record")]["path"], "engine/mcp.go")
        self.assertEqual(destinations[(self.ALPHA, "Record")]["path"], "engine/records.go")
        self.assertEqual(destinations[(self.BETA, "Record")]["repository"], "ebusgo")
        broken = json.loads(self.repo.manifest_path("symbols-renames").read_text(encoding="utf-8"))
        broken["destinations"] = [
            item for item in broken["destinations"]
            if not (item["kind"] == "symbol" and item["name"] == "cloneRecord")
        ]
        path = self.repo.root / "acceptance" / "manifests" / "symbols-renames-broken.json"
        path.write_text(json.dumps(broken), encoding="utf-8")
        self.assert_fail(
            self.repo.check("symbols-renames", manifest=path),
            f"missing-destination symbol={self.ALPHA}:cloneRecord",
        )

    def test_symbol_move_input_is_checked_against_the_donor(self) -> None:
        core = f"{self.ALPHA}/core.go"
        missing = [self.repo.symbol(self.ALPHA, core, "nothing", "engine/x.go")]
        self.assert_fail(
            self.repo.generate(self.symbol_spec("symbols-missing", missing)),
            f"absent-symbol: {core} nothing",
        )
        elsewhere = [self.repo.symbol(self.BETA, core, "Record", "engine/x.go")]
        self.assert_fail(
            self.repo.generate(self.symbol_spec("symbols-elsewhere", elsewhere)),
            f"package-mismatch: {core}",
        )
        both = [self.repo.symbol(self.ALPHA, core, "Record", "engine/x.go")]
        stays = [{"package": self.ALPHA, "path": core, "symbol": "Record"}]
        self.assert_fail(
            self.repo.generate(self.symbol_spec("symbols-both", both, stay_symbols=stays)),
            f"moved-and-stays: {core} Record",
        )
        mixed = self.repo.base(
            "symbols-mixed",
            moves=[self.repo.move("closure/closed/moved.go", "engine/moved.go")],
            symbol_moves=both,
        )
        self.assert_fail(self.repo.generate(mixed), "moves-and-symbol-moves")
        for row in ("symbols-missing", "symbols-elsewhere", "symbols-both", "symbols-mixed"):
            self.assert_absent(row)

    def test_symbol_level_assertions_are_executed_by_compare(self) -> None:
        spec = self.symbol_spec("symbols-compare", self.alpha_moves(), assertions=self.clone_assertions())
        self.assert_ok(self.repo.generate(spec))
        manifest = self.repo.manifest("symbols-compare")
        self.assertEqual(
            [(item["function"], item["name"], item["helpers"]) for item in manifest["assertions"]],
            [("TestStoreBehaviour", "clone-name", ["cloneRecord"])],
        )
        self.assertEqual(
            [(item["kind"], item["function"], item["name"]) for item in manifest["stays"]],
            [("assertion", "TestStoreBehaviour", "kept-value")],
        )
        self.assert_ok(self.repo.check("symbols-compare"))
        compared = self.repo.compare("symbols-compare", self.repo.dest)
        self.assert_ok(compared)
        self.assertTrue(
            any(
                "assertion=clone-name" in line and "test=TestEcho" in line and line.endswith("result=pass")
                for line in compared.stdout.splitlines()
            ),
            detail(compared),
        )
        absent = self.repo.private_dest()
        echo = absent / "dest" / "echo_test.go"
        echo.write_text(
            echo.read_text(encoding="utf-8").replace(
                "func TestEcho(t *testing.T)    { report(t, false) }\n",
                "",
                1,
            ),
            encoding="utf-8",
        )
        missing = self.repo.compare("symbols-compare", absent)
        self.assert_fail(missing, "not-executed move=symbols-compare", "not-executed assertion=clone-name")
        self.assertNotIn("compare: ok", missing.stdout)
        unaccounted = self.symbol_spec("symbols-unaccounted", self.alpha_moves())
        self.assert_fail(
            self.repo.generate(unaccounted),
            "unaccounted-assertion function=TestStoreBehaviour assertion=clone-name",
        )
        self.assert_absent("symbols-unaccounted")

    PA = "closure/cross/pa"
    PB = "closure/cross/pb"
    SIG = "closure/cross/sig"
    LOC = "closure/cross/loc"
    DA = "closure/cross/da"
    DB = "closure/cross/db"

    def test_names_qualified_by_another_donor_package_are_closed(self) -> None:
        move = self.repo.symbol(self.PA, f"{self.PA}/a.go", "Move", "engine/cross.go")
        helper = self.repo.symbol(self.PB, f"{self.PB}/b.go", "Helper", "engine/cross.go")
        other = {"package": self.PB, "path": f"{self.PB}/b.go", "symbol": "Other"}
        undeclared = self.repo.generate(self.symbol_spec("cross-open", [move], stay_symbols=[other]))
        self.assert_fail(undeclared)
        self.assertEqual(undeclared.stdout, f"outside-set: {self.PB}.Helper\n")
        self.assert_absent("cross-open")
        self.assert_ok(self.repo.generate(self.symbol_spec("cross-moved", [move, helper])))
        self.assert_ok(self.repo.check("cross-moved"))
        staying = {"package": self.PB, "path": f"{self.PB}/b.go", "symbol": "Helper"}
        self.assert_ok(self.repo.generate(self.symbol_spec("cross-stays", [move], stay_symbols=[staying, other])))
        self.assert_ok(self.repo.check("cross-stays"))
        stripped = json.loads(self.repo.manifest_path("cross-stays").read_text(encoding="utf-8"))
        stripped["stays"] = [item for item in stripped["stays"] if item["name"] != "Helper"]
        path = self.repo.root / "acceptance" / "manifests" / "cross-stripped.json"
        path.write_text(json.dumps(stripped), encoding="utf-8")
        self.assert_fail(self.repo.check("cross-stays", manifest=path), f"outside-set: {self.PB}.Helper")

    def test_binding_names_are_not_uses_but_signature_types_are(self) -> None:
        sig = f"{self.SIG}/sig.go"
        move = self.repo.symbol(self.SIG, sig, "Move", "engine/sig.go")
        opened = self.repo.generate(self.symbol_spec("sig-open", [move]))
        self.assert_fail(opened)
        self.assertEqual(opened.stdout, "outside-set: T\n")
        self.assert_absent("sig-open")
        both = [move, self.repo.symbol(self.SIG, sig, "T", "engine/sig.go")]
        self.assert_ok(self.repo.generate(self.symbol_spec("sig-closed", both)))
        uses = {item["name"]: item["uses"] for item in self.repo.manifest("sig-closed")["symbols"]}
        self.assertEqual(uses, {"Move": ["T"], "T": []})
        reader = [self.repo.symbol(self.SIG, sig, "Reader", "engine/sig.go")]
        completed = self.repo.generate(self.symbol_spec("sig-reader", reader))
        self.assert_ok(completed)
        self.assertNotIn("outside-set", completed.stdout)

    def test_a_local_name_does_not_keep_a_donor_assertion(self) -> None:
        move = self.repo.symbol(self.LOC, f"{self.LOC}/loc.go", "Move", "engine/loc.go")
        bare = self.repo.generate(self.symbol_spec("local-bare", [move]))
        self.assert_fail(bare, "unaccounted-assertion function=TestLocal assertion=local-name")
        self.assert_absent("local-bare")
        given = [{
            "function": "TestLocal",
            "name": "local-name",
            "destination_repository": "ebusgo",
            "destination_path": "dest/echo_test.go",
            "test": "TestEcho",
        }]
        self.assert_ok(self.repo.generate(self.symbol_spec("local-given", [move], assertions=given)))
        manifest = self.repo.manifest("local-given")
        self.assertEqual(
            [(item["function"], item["name"], item["helpers"]) for item in manifest["assertions"]],
            [("TestLocal", "local-name", ["Move"])],
        )
        self.assertEqual(
            [(item["kind"], item["name"]) for item in manifest["stays"]],
            [("assertion", "stay-value")],
        )

    SCOPE = "closure/cross/scope"
    EXT = "closure/cross/ext"
    EX = "closure/cross/ex"

    def scope_move(self, symbol: str) -> dict:
        return self.repo.symbol(self.SCOPE, f"{self.SCOPE}/scope.go", symbol, "engine/scope.go")

    def test_a_binding_counts_only_where_it_is_in_scope(self) -> None:
        # The select case binds `pending` for its own clause only: the default
        # clause reads the package variable.
        selected = self.repo.generate(self.symbol_spec("scope-select", [self.scope_move("SelectMove")]))
        self.assert_fail(selected)
        self.assertEqual(selected.stdout, "outside-set: pending\n")
        self.assert_absent("scope-select")
        # An if initializer binds `value` in every else branch as well.
        branched = self.repo.generate(self.symbol_spec("scope-else", [self.scope_move("ElseMove")]))
        self.assert_ok(branched)
        self.assertNotIn("outside-set", branched.stdout)
        self.assert_ok(self.repo.check("scope-else"))

    def test_a_struct_alias_masks_its_literal_keys(self) -> None:
        moves = [self.scope_move(name) for name in ("AliasMove", "view", "base")]
        aliased = self.repo.generate(self.symbol_spec("scope-alias", moves))
        self.assert_ok(aliased)
        self.assertNotIn("outside-set", aliased.stdout)
        uses = {item["name"]: item["uses"] for item in self.repo.manifest("scope-alias")["symbols"]}
        self.assertEqual(uses, {"AliasMove": ["view"], "base": [], "view": ["base"]})
        self.assert_ok(self.repo.check("scope-alias"))

    def test_the_last_symbol_of_a_donor_package_still_closes(self) -> None:
        move = self.repo.symbol(self.PA, f"{self.PA}/a.go", "Move", "engine/cross.go")
        helper = self.repo.symbol(self.PB, f"{self.PB}/b.go", "Helper", "engine/cross.go")
        alone = self.repo.generate(self.symbol_spec("last-alone", [move]))
        self.assert_fail(alone)
        self.assertEqual(alone.stdout, f"outside-set: {self.PB}.Helper\n")
        self.assert_absent("last-alone")
        self.assert_ok(self.repo.generate(self.symbol_spec("last-both", [move, helper])))
        self.assert_ok(self.repo.check("last-both"))
        stripped = json.loads(self.repo.manifest_path("last-both").read_text(encoding="utf-8"))
        stripped["symbols"] = [item for item in stripped["symbols"] if item["name"] != "Helper"]
        path = self.repo.root / "acceptance" / "manifests" / "last-stripped.json"
        path.write_text(json.dumps(stripped), encoding="utf-8")
        self.assert_fail(
            self.repo.check("last-both", manifest=path), f"unmatched-destination symbol={self.PB}:Helper",
        )
        stripped["destinations"] = [
            item for item in stripped["destinations"] if item.get("name") != "Helper"
        ]
        path.write_text(json.dumps(stripped), encoding="utf-8")
        self.assert_fail(self.repo.check("last-both", manifest=path), f"outside-set: {self.PB}.Helper")

    def test_a_donor_test_that_uses_a_moved_symbol_through_an_import_is_accounted(self) -> None:
        moves = [
            self.repo.symbol(self.EX, f"{self.EX}/ex.go", "Move", "engine/cross.go"),
        ]
        keep = [{"package": self.EXT, "path": f"{self.EXT}/ext.go", "symbol": "Keep"}]
        bare = self.repo.generate(self.symbol_spec("import-bare", moves, stay_symbols=keep))
        self.assert_fail(
            bare,
            "left-behind: TestViaImport",
            "unaccounted-assertion function=TestMixedImport assertion=mixed-moved",
        )
        self.assertNotIn("assertion=mixed-kept", bare.stdout)
        self.assert_absent("import-bare")
        given = [{
            "function": "TestMixedImport",
            "name": "mixed-moved",
            "destination_repository": "ebusgo",
            "destination_path": "dest/echo_test.go",
            "test": "TestEcho",
        }]
        done = self.repo.generate(self.symbol_spec(
            "import-given", moves, stay_symbols=keep, assertions=given, specimens=["TestViaImport"],
        ))
        self.assert_ok(done)
        manifest = self.repo.manifest("import-given")
        self.assertEqual(
            [(item["function"], item["name"]) for item in manifest["assertions"]],
            [("TestMixedImport", "mixed-moved")],
        )
        self.assertIn(("specimen", "TestViaImport"), [(item["kind"], item["name"]) for item in manifest["stays"]])
        self.assert_ok(self.repo.check("import-given"))

    LANG = "closure/cross/lang"
    XT = "closure/cross/xt"
    FAR = "closure/cross/far"
    RT = "closure/cross/rt"

    def lang_move(self, symbol: str) -> dict:
        return self.repo.symbol(self.LANG, f"{self.LANG}/lang.go", symbol, "engine/lang.go")

    def lang_stay(self, symbol: str) -> dict:
        return {"package": self.LANG, "path": f"{self.LANG}/lang.go", "symbol": symbol}

    def test_an_array_bound_is_a_use_but_a_type_parameter_is_not(self) -> None:
        open_bound = self.repo.generate(self.symbol_spec("lang-array", [self.lang_move("Array")]))
        self.assert_fail(open_bound)
        self.assertEqual(open_bound.stdout, "outside-set: Bound\n")
        self.assert_absent("lang-array")
        closed = self.repo.generate(
            self.symbol_spec("lang-array-stays", [self.lang_move("Array")], stay_symbols=[self.lang_stay("Bound")])
        )
        self.assert_ok(closed)
        self.assert_ok(self.repo.check("lang-array-stays"))
        generic = self.repo.generate(self.symbol_spec("lang-generic", [self.lang_move("Generic")]))
        self.assert_ok(generic)
        self.assertNotIn("outside-set", generic.stdout)

    def test_a_range_binding_covers_the_loop_body(self) -> None:
        completed = self.repo.generate(self.symbol_spec("lang-range", [self.lang_move("Range")]))
        self.assert_ok(completed)
        self.assertNotIn("outside-set", completed.stdout)
        uses = {item["name"]: item["uses"] for item in self.repo.manifest("lang-range")["symbols"]}
        self.assertEqual(uses, {"Range": []})
        self.assert_ok(self.repo.check("lang-range"))

    def test_a_qualified_dependency_is_recorded_with_its_package(self) -> None:
        move = self.repo.symbol(self.PA, f"{self.PA}/a.go", "Move", "engine/cross.go")
        helper = self.repo.symbol(self.PB, f"{self.PB}/b.go", "Helper", "engine/cross.go")
        self.assert_ok(self.repo.generate(self.symbol_spec("qual-both", [move, helper])))
        uses = {item["name"]: item["uses"] for item in self.repo.manifest("qual-both")["symbols"]}
        self.assertEqual(uses, {"Move": [f"{self.PB}.Helper"], "Helper": []})
        self.assert_ok(self.repo.check("qual-both"))
        stripped = json.loads(self.repo.manifest_path("qual-both").read_text(encoding="utf-8"))
        for item in stripped["symbols"]:
            if item["name"] == "Move":
                item["uses"] = []
        path = self.repo.root / "acceptance" / "manifests" / "qual-stripped.json"
        path.write_text(json.dumps(stripped), encoding="utf-8")
        self.assert_fail(self.repo.check("qual-both", manifest=path), "symbol-set")

    def test_a_helper_in_the_module_root_must_be_accounted(self) -> None:
        move = self.repo.symbol(self.RT, f"{self.RT}/rt.go", "Move", "engine/rt.go")
        open_root = self.repo.generate(self.symbol_spec("root-open", [move]))
        self.assert_fail(open_root)
        self.assertEqual(open_root.stdout, "outside-set: ..RootHelper\n")
        self.assert_absent("root-open")
        staying = {"package": ".", "path": "root.go", "symbol": "RootHelper"}
        self.assert_ok(self.repo.generate(self.symbol_spec("root-stays", [move], stay_symbols=[staying])))
        self.assert_ok(self.repo.check("root-stays"))

    def test_a_call_of_a_donor_method_is_a_dependency_but_a_field_is_not(self) -> None:
        call = self.lang_move("Call")
        holder = self.lang_stay("Holder")
        open_method = self.repo.generate(self.symbol_spec("method-open", [call], stay_symbols=[holder]))
        self.assert_fail(open_method)
        self.assertEqual(open_method.stdout, "outside-set: Holder.Helper\n")
        self.assert_absent("method-open")
        declared = self.repo.generate(
            self.symbol_spec("method-stays", [call], stay_symbols=[holder, self.lang_stay("Holder.Helper")])
        )
        self.assert_ok(declared)
        self.assert_ok(self.repo.check("method-stays"))
        moved = self.repo.generate(
            self.symbol_spec("method-moved", [call, self.lang_move("Holder.Helper")], stay_symbols=[holder])
        )
        self.assert_ok(moved)
        uses = {item["name"]: item["uses"] for item in self.repo.manifest("method-moved")["symbols"]}
        self.assertEqual(uses["Call"], ["Holder.Helper"])
        field = self.repo.generate(
            self.symbol_spec("method-field", [self.lang_move("Field")], stay_symbols=[self.lang_stay("Plain")])
        )
        self.assert_ok(field)
        self.assertNotIn("outside-set", field.stdout)

    FIX = "closure/cross/fix"
    KEYED = "closure/cross/keyed"
    METH = "closure/cross/meth"
    XO = "closure/cross/xo"

    def fix_move(self, symbol: str) -> dict:
        return self.repo.symbol(self.FIX, f"{self.FIX}/fix.go", symbol, "engine/fix.go")

    def fix_stay(self, symbol: str, package: str | None = None) -> dict:
        package = package or self.FIX
        file = "fix.go" if package == self.FIX else "keyed.go"
        return {"package": package, "path": f"{package}/{file}", "symbol": symbol}

    def test_a_donor_test_that_calls_a_moved_method_is_accounted(self) -> None:
        move = self.repo.symbol(self.METH, f"{self.METH}/meth.go", "Record.Value", "engine/meth.go")
        keep = [{"package": self.METH, "path": f"{self.METH}/meth.go", "symbol": "Record"}]
        bare = self.repo.generate(self.symbol_spec("meth-bare", [move], stay_symbols=keep))
        self.assert_fail(bare, "unaccounted-assertion function=TestRecordValue assertion=record-value")
        self.assert_absent("meth-bare")
        given = [{
            "function": "TestRecordValue",
            "name": "record-value",
            "destination_repository": "ebusgo",
            "destination_path": "dest/echo_test.go",
            "test": "TestEcho",
        }]
        self.assert_ok(self.repo.generate(self.symbol_spec("meth-given", [move], stay_symbols=keep, assertions=given)))
        manifest = self.repo.manifest("meth-given")
        self.assertEqual(
            [(item["function"], item["name"]) for item in manifest["assertions"]],
            [("TestRecordValue", "record-value")],
        )
        self.assert_ok(self.repo.check("meth-given"))
        stripped = json.loads(self.repo.manifest_path("meth-given").read_text(encoding="utf-8"))
        stripped["assertions"] = []
        stripped["destinations"] = [item for item in stripped["destinations"] if item["kind"] != "assertion"]
        path = self.repo.root / "acceptance" / "manifests" / "meth-stripped.json"
        path.write_text(json.dumps(stripped), encoding="utf-8")
        self.assert_fail(
            self.repo.check("meth-given", manifest=path),
            "unaccounted-assertion function=TestRecordValue assertion=record-value",
        )

    def test_a_nested_binding_does_not_hide_the_method_in_scope_at_the_call(self) -> None:
        types = [self.fix_stay("R"), self.fix_stay("S")]
        outer = self.repo.generate(self.symbol_spec("nest-outer", [self.fix_move("Nested")], stay_symbols=types))
        self.assert_fail(outer)
        self.assertEqual(outer.stdout, "outside-set: R.Read\n")
        self.assert_absent("nest-outer")
        declared = types + [self.fix_stay("R.Read")]
        self.assert_ok(self.repo.generate(self.symbol_spec("nest-outer-stays", [self.fix_move("Nested")], stay_symbols=declared)))
        self.assert_ok(self.repo.check("nest-outer-stays"))
        inner = self.repo.generate(self.symbol_spec("nest-inner", [self.fix_move("Inner")], stay_symbols=types))
        self.assert_fail(inner)
        self.assertEqual(inner.stdout, "outside-set: S.Read\n")
        self.assert_absent("nest-inner")

    def test_a_grouped_constant_uses_what_the_preceding_specification_uses(self) -> None:
        open_group = self.repo.generate(self.symbol_spec("const-open", [self.fix_move("Moved")]))
        self.assert_fail(open_group)
        self.assertEqual(open_group.stdout, "outside-set: Kept\n")
        self.assert_absent("const-open")
        closed = self.repo.generate(
            self.symbol_spec("const-stays", [self.fix_move("Moved")], stay_symbols=[self.fix_stay("Kept")])
        )
        self.assert_ok(closed)
        self.assert_ok(self.repo.check("const-stays"))
        stripped = json.loads(self.repo.manifest_path("const-stays").read_text(encoding="utf-8"))
        stripped["stays"] = []
        path = self.repo.root / "acceptance" / "manifests" / "const-stripped.json"
        path.write_text(json.dumps(stripped), encoding="utf-8")
        self.assert_fail(self.repo.check("const-stays", manifest=path), "outside-set: Kept")

    def test_literal_keys_are_fields_only_for_struct_types(self) -> None:
        local = self.repo.generate(self.symbol_spec("keys-local", [self.fix_move("LocalKeys")]))
        self.assert_ok(local)
        self.assertNotIn("outside-set", local.stdout)
        types = [self.fix_stay("M", self.KEYED), self.fix_stay("S", self.KEYED)]
        mapped = self.repo.generate(self.symbol_spec("keys-map", [self.fix_move("MapKeys")], stay_symbols=types))
        self.assert_fail(mapped)
        self.assertEqual(mapped.stdout, "outside-set: Kept\n")
        self.assert_absent("keys-map")
        declared = self.repo.generate(
            self.symbol_spec("keys-map-stays", [self.fix_move("MapKeys")], stay_symbols=types + [self.fix_stay("Kept")])
        )
        self.assert_ok(declared)
        structured = self.repo.generate(self.symbol_spec("keys-struct", [self.fix_move("StructKeys")], stay_symbols=types))
        self.assert_ok(structured)
        self.assertNotIn("outside-set", structured.stdout)

    MB = "closure/cross/mb"
    MU = "closure/cross/mu"
    MD = "closure/cross/md"
    MC = "closure/cross/mc"
    MG = "closure/cross/mg"
    MT = "closure/cross/mt"

    def at(self, package: str, symbol: str) -> dict:
        return {"package": package, "path": f"{package}/{package.rsplit('/', 1)[-1]}.go", "symbol": symbol}

    def move_at(self, package: str, symbol: str) -> dict:
        return self.repo.symbol(package, f"{package}/{package.rsplit('/', 1)[-1]}.go", symbol, "engine/m.go")

    def test_a_method_of_a_type_of_another_donor_package_is_a_dependency(self) -> None:
        use = self.move_at(self.MU, "Use")
        box = self.at(self.MB, "Box")
        open_method = self.repo.generate(self.symbol_spec("mq-open", [use], stay_symbols=[box]))
        self.assert_fail(open_method)
        self.assertEqual(open_method.stdout, f"outside-set: {self.MB}.Box.Required\n")
        self.assert_absent("mq-open")
        expr = self.repo.generate(self.symbol_spec("mq-expr", [self.move_at(self.MU, "Expr")], stay_symbols=[box]))
        self.assert_fail(expr)
        self.assertEqual(expr.stdout, f"outside-set: {self.MB}.Box.Required\n")
        stays = [box, self.at(self.MB, "Box.Required")]
        self.assert_ok(self.repo.generate(self.symbol_spec("mq-stays", [use], stay_symbols=stays)))
        self.assert_ok(self.repo.check("mq-stays"))
        moved = self.repo.generate(self.symbol_spec(
            "mq-moved", [use, self.move_at(self.MB, "Box"), self.move_at(self.MB, "Box.Required")],
        ))
        self.assert_ok(moved)
        uses = {item["name"]: item["uses"] for item in self.repo.manifest("mq-moved")["symbols"]}
        self.assertEqual(uses["Use"], [f"{self.MB}.Box", f"{self.MB}.Box.Required"])

    def test_a_redeclaring_short_assignment_keeps_the_receiver_type(self) -> None:
        local = self.at(self.MU, "Local")
        for name in ("Redeclare", "Shadow"):
            row = f"mr-{name.lower()}"
            open_method = self.repo.generate(self.symbol_spec(row, [self.move_at(self.MU, name)], stay_symbols=[local]))
            self.assert_fail(open_method)
            self.assertEqual(open_method.stdout, "outside-set: Local.Need\n")
            self.assert_absent(row)
            declared = self.repo.generate(self.symbol_spec(
                f"{row}-stays", [self.move_at(self.MU, name)], stay_symbols=[local, self.at(self.MU, "Local.Need")],
            ))
            self.assert_ok(declared)

    def test_a_dot_import_of_a_donor_package_is_a_dependency(self) -> None:
        dot = self.move_at(self.MD, "Dot")
        open_name = self.repo.generate(self.symbol_spec("md-open", [dot]))
        self.assert_fail(open_name)
        self.assertEqual(open_name.stdout, f"outside-set: {self.MB}.Required\n")
        self.assert_absent("md-open")
        self.assert_ok(self.repo.generate(self.symbol_spec(
            "md-stays", [dot], stay_symbols=[self.at(self.MB, "Required")],
        )))
        self.assert_ok(self.repo.check("md-stays"))
        moved = self.repo.generate(self.symbol_spec("md-moved", [dot, self.move_at(self.MB, "Required")]))
        self.assert_ok(moved)
        uses = {item["name"]: item["uses"] for item in self.repo.manifest("md-moved")["symbols"]}
        self.assertEqual(uses["Dot"], [f"{self.MB}.Required"])
        typed = self.repo.generate(self.symbol_spec(
            "md-type", [self.move_at(self.MD, "DotType")], stay_symbols=[self.at(self.MB, "Box")],
        ))
        self.assert_fail(typed)
        self.assertEqual(typed.stdout, f"outside-set: {self.MB}.Box.Required\n")

    def test_an_import_in_a_comment_is_not_an_import(self) -> None:
        completed = self.repo.generate(self.symbol_spec("mc-comment", [self.move_at(self.MC, "Print")]))
        self.assert_ok(completed)
        self.assertNotIn("outside-set", completed.stdout)
        self.assertEqual(self.repo.manifest("mc-comment")["symbols"][0]["uses"], [])
        self.assert_ok(self.repo.check("mc-comment"))

    def test_receiver_type_parameters_and_elided_pointer_elements_are_not_symbols(self) -> None:
        generic = self.repo.generate(self.symbol_spec(
            "mg-generic", [self.move_at(self.MG, "Box"), self.move_at(self.MG, "Box.Pass")],
        ))
        self.assert_ok(generic)
        self.assertNotIn("outside-set", generic.stdout)
        literal = self.repo.generate(self.symbol_spec(
            "mg-literal", [self.move_at(self.MG, "Lits")], stay_symbols=[self.at(self.MG, "R")],
        ))
        self.assert_ok(literal)
        self.assertNotIn("outside-set", literal.stdout)
        self.assert_ok(self.repo.check("mg-literal"))

    def test_two_donor_assertions_with_one_identity_are_not_bound_to_one_entry(self) -> None:
        move = self.move_at(self.MT, "Move")
        given = [{
            "function": "TestX",
            "name": "same",
            "destination_repository": "ebusgo",
            "destination_path": "dest/echo_test.go",
            "test": "TestEcho",
        }]
        completed = self.repo.generate(self.symbol_spec("mt-same", [move], assertions=given))
        self.assert_fail(completed, f"ambiguous-assertion function=TestX assertion=same package={self.MT}")
        self.assert_absent("mt-same")

    def test_an_external_test_keeps_the_staying_symbols_of_its_own_package(self) -> None:
        move = self.repo.symbol(self.XO, f"{self.XO}/xo.go", "Move", "engine/xo.go")
        bare = self.repo.generate(self.symbol_spec("own-bare", [move]))
        self.assert_fail(bare, "unaccounted-assertion function=TestOwnSplit assertion=own-moved")
        self.assertNotIn("left-behind", bare.stdout)
        self.assertNotIn("TestOwn ", bare.stdout)
        self.assertNotIn("assertion=own-kept", bare.stdout)
        self.assert_absent("own-bare")
        given = [{
            "function": "TestOwnSplit",
            "name": "own-moved",
            "destination_repository": "ebusgo",
            "destination_path": "dest/echo_test.go",
            "test": "TestEcho",
        }]
        self.assert_ok(self.repo.generate(self.symbol_spec("own-given", [move], assertions=given)))
        stays = [(item["kind"], item["name"]) for item in self.repo.manifest("own-given")["stays"]]
        self.assertIn(("test", "TestOwn"), stays)
        self.assertIn(("assertion", "own-kept"), stays)
        self.assert_ok(self.repo.check("own-given"))

    def test_an_external_test_package_of_a_moved_directory_is_accounted(self) -> None:
        move = self.repo.symbol(self.XT, f"{self.XT}/xt.go", "Move", "engine/xt.go")
        bare = self.repo.generate(self.symbol_spec("ext-bare", [move]))
        self.assert_fail(bare, "unaccounted-assertion function=TestExternal assertion=external-moved")
        self.assertNotIn("assertion=external-kept", bare.stdout)
        self.assert_absent("ext-bare")
        given = [{
            "function": "TestExternal",
            "name": "external-moved",
            "destination_repository": "ebusgo",
            "destination_path": "dest/echo_test.go",
            "test": "TestEcho",
        }]
        self.assert_ok(self.repo.generate(self.symbol_spec("ext-given", [move], assertions=given)))
        manifest = self.repo.manifest("ext-given")
        self.assertEqual(
            [(item["function"], item["name"]) for item in manifest["assertions"]],
            [("TestExternal", "external-moved")],
        )
        self.assertEqual(
            [(item["kind"], item["name"]) for item in manifest["stays"]],
            [("assertion", "external-kept")],
        )
        self.assert_ok(self.repo.check("ext-given"))

    def test_a_test_of_a_directory_the_input_does_not_name_is_accounted(self) -> None:
        move = self.repo.symbol(self.FAR, f"{self.FAR}/far.go", "Move", "engine/far.go")
        bare = self.repo.generate(self.symbol_spec("far-bare", [move]))
        self.assert_fail(bare, "left-behind: TestFar")
        self.assert_absent("far-bare")
        kept = self.repo.generate(self.symbol_spec("far-kept", [move], specimens=["TestFar"]))
        self.assert_ok(kept)
        self.assertEqual(
            [(item["kind"], item["name"]) for item in self.repo.manifest("far-kept")["stays"]],
            [("specimen", "TestFar")],
        )
        self.assert_ok(self.repo.check("far-kept"))

    HOLD = "closure/cross/hold"
    AL = "closure/cross/al"
    QB = "closure/cross/qb"
    BX = "closure/cross/bx"
    DP = "closure/cross/dp"
    IC = "closure/cross/ic"
    IG = "closure/cross/ig"
    IH = "closure/cross/ih"

    def test_a_method_does_not_hide_a_package_function_of_its_own_name(self) -> None:
        move = self.move_at(self.HOLD, "Box.Hold")
        box = self.at(self.HOLD, "Box")
        bare = self.repo.generate(self.symbol_spec("hold-bare", [move], stay_symbols=[box]))
        self.assert_fail(bare)
        self.assertEqual(bare.stdout, "outside-set: Hold\n")
        self.assert_absent("hold-bare")
        declared = self.repo.generate(
            self.symbol_spec("hold-declared", [move], stay_symbols=[box, self.at(self.HOLD, "Hold")])
        )
        self.assert_ok(declared)
        self.assert_ok(self.repo.check("hold-declared"))
        stripped = json.loads(self.repo.manifest_path("hold-declared").read_text(encoding="utf-8"))
        stripped["stays"] = [item for item in stripped["stays"] if item["name"] != "Hold"]
        path = self.repo.root / "acceptance" / "manifests" / "hold-stripped.json"
        path.write_text(json.dumps(stripped), encoding="utf-8")
        self.assert_fail(self.repo.check("hold-declared", manifest=path), "outside-set: Hold")

    def test_a_field_key_of_an_alias_of_a_qualified_struct_is_not_a_use(self) -> None:
        move = self.move_at(self.AL, "Build")
        completed = self.repo.generate(
            self.symbol_spec("alias-keyed", [move], stay_symbols=[self.at(self.AL, "Alias")])
        )
        self.assert_ok(completed)
        self.assertNotIn("outside-set", completed.stdout)
        self.assertEqual(
            {item["name"]: item["uses"] for item in self.repo.manifest("alias-keyed")["symbols"]},
            {"Build": []},
        )
        self.assert_ok(self.repo.check("alias-keyed"))

    def test_a_donor_test_of_another_package_that_calls_a_moved_method_is_accounted(self) -> None:
        move = self.move_at(self.BX, "Box.Count")
        keep = [self.at(self.BX, "Box")]
        bare = self.repo.generate(self.symbol_spec("bx-bare", [move], stay_symbols=keep))
        self.assert_fail(bare, "unaccounted-assertion function=TestCount assertion=count")
        self.assert_absent("bx-bare")
        given = [{
            "function": "TestCount",
            "name": "count",
            "destination_repository": "ebusgo",
            "destination_path": "dest/echo_test.go",
            "test": "TestEcho",
        }]
        self.assert_ok(self.repo.generate(self.symbol_spec("bx-given", [move], stay_symbols=keep, assertions=given)))
        self.assertEqual(
            [(item["function"], item["name"]) for item in self.repo.manifest("bx-given")["assertions"]],
            [("TestCount", "count")],
        )
        self.assert_ok(self.repo.check("bx-given"))

    def test_a_donor_test_that_dot_imports_a_moved_function_is_accounted(self) -> None:
        move = self.move_at(self.DP, "Move")
        bare = self.repo.generate(self.symbol_spec("dot-bare", [move]))
        self.assert_fail(bare, "left-behind: TestDot")
        self.assert_absent("dot-bare")
        kept = self.repo.generate(self.symbol_spec("dot-kept", [move], specimens=["TestDot"]))
        self.assert_ok(kept)
        self.assertEqual(
            [(item["kind"], item["name"]) for item in self.repo.manifest("dot-kept")["stays"]],
            [("specimen", "TestDot")],
        )
        self.assert_ok(self.repo.check("dot-kept"))

    def test_equal_import_spellings_give_the_same_closure(self) -> None:
        for package, label in ((self.IG, "inline"), (self.IH, "semicolon")):
            move = self.move_at(package, "Move")
            bare = self.repo.generate(self.symbol_spec(f"imp-{label}-bare", [move]))
            self.assert_fail(bare)
            self.assertEqual(bare.stdout, f"outside-set: {self.IC}.Count\n", label)
            self.assert_absent(f"imp-{label}-bare")
            both = self.repo.generate(
                self.symbol_spec(f"imp-{label}", [move, self.move_at(self.IC, "Count")])
            )
            self.assert_ok(both)
            self.assertEqual(
                {item["name"]: item["uses"] for item in self.repo.manifest(f"imp-{label}")["symbols"]},
                {"Move": [f"{self.IC}.Count"], "Count": []},
                label,
            )
            self.assert_ok(self.repo.check(f"imp-{label}"))

    def test_check_binds_an_assertion_to_its_donor_file_and_one_destination(self) -> None:
        spec = self.symbol_spec("bind-two", self.alpha_moves() + self.beta_moves(), assertions=self.clone_assertions())
        self.assert_ok(self.repo.generate(spec))
        self.assert_ok(self.repo.check("bind-two"))
        original = json.loads(self.repo.manifest_path("bind-two").read_text(encoding="utf-8"))
        path = self.repo.root / "acceptance" / "manifests" / "bind-two-mutated.json"
        twice = json.loads(json.dumps(original))
        extra = next(item for item in twice["destinations"] if item["kind"] == "assertion")
        twice["destinations"].append({**extra, "test": "TestOther"})
        path.write_text(json.dumps(twice), encoding="utf-8")
        self.assert_fail(
            self.repo.check("bind-two", manifest=path),
            "ambiguous-destination function=TestStoreBehaviour assertion=clone-name",
        )
        moved_file = json.loads(json.dumps(original))
        for item in moved_file["assertions"]:
            item["file"] = f"{self.ALPHA}/gone_test.go"
        path.write_text(json.dumps(moved_file), encoding="utf-8")
        self.assert_fail(self.repo.check("bind-two", manifest=path), "assertions")

    def test_check_needs_the_donor_seal_to_cover_every_moved_file(self) -> None:
        spec = self.symbol_spec("seal-donor", self.alpha_moves(), assertions=self.clone_assertions())
        self.assert_ok(self.repo.generate(spec))
        self.assert_ok(self.repo.check("seal-donor"))
        stripped = json.loads(self.repo.manifest_path("seal-donor").read_text(encoding="utf-8"))
        stripped["paths"] = [item for item in stripped["paths"] if item["repository"] != "gateway"]
        path = self.repo.root / "acceptance" / "manifests" / "seal-donor-stripped.json"
        path.write_text(json.dumps(stripped), encoding="utf-8")
        self.assert_fail(self.repo.check("seal-donor", manifest=path), "unsealed-donor: gateway")
        shrunk = json.loads(self.repo.manifest_path("seal-donor").read_text(encoding="utf-8"))
        for item in shrunk["paths"]:
            if item["repository"] == "gateway":
                item["paths"] = []
                item["sha256"] = hashlib.sha256(b"").hexdigest()
        (self.repo.root / "acceptance" / "manifests" / "seal-donor.gateway.lst").write_bytes(b"")
        path.write_text(json.dumps(shrunk), encoding="utf-8")
        self.assert_fail(self.repo.check("seal-donor", manifest=path), f"unsealed-source: gateway:{self.ALPHA}/core.go")

    def test_check_rejects_a_symbol_destination_outside_the_sealed_list(self) -> None:
        spec = self.symbol_spec("seal-symbol", self.alpha_moves(), assertions=self.clone_assertions())
        self.assert_ok(self.repo.generate(spec))
        self.assert_ok(self.repo.check("seal-symbol"))
        moved = json.loads(self.repo.manifest_path("seal-symbol").read_text(encoding="utf-8"))
        for entry in moved["destinations"]:
            if entry.get("name") == "cloneRecord":
                entry["path"] = "unsealed/other.go"
        path = self.repo.root / "acceptance" / "manifests" / "seal-symbol-moved.json"
        path.write_text(json.dumps(moved), encoding="utf-8")
        self.assert_fail(
            self.repo.check("seal-symbol", manifest=path), "unsealed-destination: ebusgo:unsealed/other.go",
        )

    def test_same_named_assertions_of_two_packages_stay_distinct(self) -> None:
        moves = [
            self.repo.symbol(self.DA, f"{self.DA}/da.go", "MoveA", "engine/dup.go"),
            self.repo.symbol(self.DB, f"{self.DB}/db.go", "MoveB", "engine/dup.go"),
        ]

        def given(package: str, test: str) -> dict:
            return {
                "function": "TestBehaviour",
                "name": "same",
                "package": package,
                "destination_repository": "ebusgo",
                "destination_path": "dest/echo_test.go",
                "test": test,
            }

        bare = dict(given(self.DA, "TestEcho"))
        del bare["package"]
        ambiguous = self.repo.generate(self.symbol_spec("dup-bare", moves, assertions=[bare]))
        self.assert_fail(
            ambiguous,
            f"ambiguous-assertion function=TestBehaviour assertion=same package={self.DA}",
            f"ambiguous-assertion function=TestBehaviour assertion=same package={self.DB}",
        )
        self.assert_absent("dup-bare")
        spec = self.symbol_spec(
            "dup-two", moves, assertions=[given(self.DA, "TestEcho"), given(self.DB, "TestHistory")],
        )
        self.assert_ok(self.repo.generate(spec))
        manifest = self.repo.manifest("dup-two")
        self.assertEqual(
            [(item["package"], item["test"]) for item in manifest["destinations"] if item["kind"] == "assertion"],
            [(self.DA, "TestEcho"), (self.DB, "TestHistory")],
        )
        self.assert_ok(self.repo.check("dup-two"))
        compared = self.repo.compare("dup-two", self.repo.dest)
        self.assert_ok(compared)
        outcomes = [line for line in compared.stdout.splitlines() if line.startswith("outcome ")]
        self.assertEqual(
            sorted(line.split("test=")[1].split()[0] for line in outcomes), ["TestEcho", "TestHistory"],
        )
        absent = self.repo.private_dest()
        echo = absent / "dest" / "echo_test.go"
        echo.write_text(
            echo.read_text(encoding="utf-8").replace(
                "func TestHistory(t *testing.T) { report(t, false) }\n", "", 1,
            ),
            encoding="utf-8",
        )
        missing = self.repo.compare("dup-two", absent)
        self.assert_fail(missing, "not-executed assertion=same function=TestBehaviour test=TestHistory")
        self.assertNotIn("compare: ok", missing.stdout)

    def test_check_rejects_a_symbol_manifest_without_its_symbols(self) -> None:
        spec = self.symbol_spec("strip-symbols", self.alpha_moves(), assertions=self.clone_assertions())
        self.assert_ok(self.repo.generate(spec))
        self.assert_ok(self.repo.check("strip-symbols"))
        stripped = json.loads(self.repo.manifest_path("strip-symbols").read_text(encoding="utf-8"))
        stripped["symbols"] = []
        path = self.repo.root / "acceptance" / "manifests" / "strip-symbols-empty.json"
        path.write_text(json.dumps(stripped), encoding="utf-8")
        self.assert_fail(self.repo.check("strip-symbols", manifest=path), "symbol-set")

    def test_deletion_refuses_a_file_that_was_only_partly_moved(self) -> None:
        self.assert_ok(self.repo.generate(
            self.symbol_spec("part-move", self.alpha_moves(), assertions=self.clone_assertions())
        ))
        dest = self.repo.private_dest()
        (dest / "engine").mkdir(exist_ok=True)
        (dest / "engine" / "records.go").write_text("package engine\n", encoding="utf-8")
        git(dest, "add", "-A")
        git(dest, "commit", "-m", "records")
        merged = git_out(dest, "rev-parse", "HEAD")
        (dest / "REV.txt").write_text("integrated again\n", encoding="utf-8")
        git(dest, "add", "-A")
        git(dest, "commit", "-m", "integrated again")
        integrated = git_out(dest, "rev-parse", "HEAD")
        self.assert_ok(self.repo.receipt("part-move", self.repo.result("ebusgo", "row", merged), dest, "ebusgo"))
        self.assert_ok(self.repo.receipt(
            "part-move", self.repo.result("ebusgo", "whole-session", integrated), dest, "ebusgo",
        ))
        clone = self.repo.root.parent / "donor-partial"
        git(self.repo.root.parent, "clone", str(self.repo.root), str(clone))
        ledger = clone / "tools" / "boundary" / "ledger.tsv"
        ledger.write_text(f"{self.ALPHA}/core.go\tmove\tsample\tGG13\n", encoding="utf-8")
        git(clone, "add", "-A")
        git(clone, "commit", "-m", "ledger names the partly moved file")
        body = {
            "row": "GG13",
            "donor_sha": self.repo.sha,
            "ledger_commit": git_out(clone, "rev-parse", "HEAD"),
            "manifests": [str(self.repo.manifest_path("part-move"))],
            "grants": [],
            "reserves": [],
            "live_inputs": [],
        }
        snapshot = self._gg13_snapshot()
        refused = self.repo.deletion(body, gateway=clone)
        written = self._gg13_snapshot()
        self._restore_gg13(snapshot)
        self.assert_fail(refused, f"partial-move: {self.ALPHA}/core.go")
        self.assertEqual(written, snapshot)
        # A manifest cut down to its symbol-level records is no whole-file coverage.
        truncated = json.loads(self.repo.manifest_path("part-move").read_text(encoding="utf-8"))
        truncated["symbols"] = []
        cut = self.repo.root / "acceptance" / "manifests" / "part-move-cut.json"
        cut.write_text(json.dumps(truncated), encoding="utf-8")
        body["manifests"] = [str(cut)]
        snapshot = self._gg13_snapshot()
        refused = self.repo.deletion(body, gateway=clone)
        written = self._gg13_snapshot()
        self._restore_gg13(snapshot)
        self.assert_fail(refused, f"partial-move: {self.ALPHA}/core.go")
        self.assertEqual(written, snapshot)

    def test_deletion_refuses_a_shared_file_the_symbol_move_did_not_move(self) -> None:
        shared = [{"repository": "gateway", "path": "closure/closed/moved.go"}]
        self.assert_ok(self.repo.generate(self.symbol_spec(
            "shared-move", self.alpha_moves(), assertions=self.clone_assertions(), shared=shared,
        )))
        dest = self.repo.private_dest()
        (dest / "engine").mkdir(exist_ok=True)
        (dest / "engine" / "records.go").write_text("package engine\n", encoding="utf-8")
        git(dest, "add", "-A")
        git(dest, "commit", "-m", "records")
        merged = git_out(dest, "rev-parse", "HEAD")
        (dest / "REV.txt").write_text("integrated again\n", encoding="utf-8")
        git(dest, "add", "-A")
        git(dest, "commit", "-m", "integrated again")
        integrated = git_out(dest, "rev-parse", "HEAD")
        self.assert_ok(self.repo.receipt("shared-move", self.repo.result("ebusgo", "row", merged), dest, "ebusgo"))
        self.assert_ok(self.repo.receipt(
            "shared-move", self.repo.result("ebusgo", "whole-session", integrated), dest, "ebusgo",
        ))
        clone = self.repo.root.parent / "donor-shared"
        git(self.repo.root.parent, "clone", str(self.repo.root), str(clone))
        ledger = clone / "tools" / "boundary" / "ledger.tsv"
        ledger.write_text("closure/closed/moved.go\tmove\tsample\tGG13\n", encoding="utf-8")
        git(clone, "add", "-A")
        git(clone, "commit", "-m", "ledger names the shared file")
        body = {
            "row": "GG13",
            "donor_sha": self.repo.sha,
            "ledger_commit": git_out(clone, "rev-parse", "HEAD"),
            "manifests": [str(self.repo.manifest_path("shared-move"))],
            "grants": [],
            "reserves": [],
            "live_inputs": [],
        }
        snapshot = self._gg13_snapshot()
        refused = self.repo.deletion(body, gateway=clone)
        written = self._gg13_snapshot()
        self._restore_gg13(snapshot)
        self.assert_fail(refused, "partial-move: closure/closed/moved.go")
        self.assertEqual(written, snapshot)

    def test_left_behind_test_and_historical_specimen(self) -> None:
        move = [self.repo.move("closure/left/moved.go", "engine/left.go")]
        self.assert_fail(
            self.repo.generate(self.repo.base("left-sample", moves=move)),
            "left-behind: TestOnlyMoved",
        )
        self.assert_absent("left-sample")
        self.assert_ok(self.repo.generate(self.repo.base("specimen-sample", moves=move, specimens=["TestOnlyMoved"])))
        manifest = self.repo.manifest("specimen-sample")
        self.assertEqual([(item["kind"], item["name"]) for item in manifest["stays"]], [("specimen", "TestOnlyMoved")])
        self.assertFalse(any(item.get("kind") == "assertion" for item in manifest["destinations"]))

    def test_spine_shapes_and_inline_operand_edits(self) -> None:
        opev_sig = self.repo.sig["opev_rows.go"]
        meas_sig = self.repo.sig["measurement_rows.go"]
        opev_ops = fill(opev_sig, OPEV, OPEV_EXTRA)
        meas_ops = fill(meas_sig, MEAS)
        inbound = self.repo.base(
            "batch-inbound",
            mapping_rows=[self.repo.pattern(
                "eebus-inbound", "specification", ["in-case"], "in-assert", meas_sig,
                EXEMPLARS["measurement_rows.go"], meas_ops,
            )],
            expectations=[self.repo.expectation(
                "in-case", "specification",
                [self.repo.bound("eebus-inbound", "in-assert", "TestEcho")],
                selector_map(meas_sig, MEAS),
                [self.repo.ref("specification", "vec/meas.json")],
            )],
        )
        self.assert_ok(self.repo.generate(inbound))
        self.assert_ok(self.repo.check("batch-inbound"))
        opev = self.repo.base(
            "batch-opev",
            mapping_rows=[self.repo.pattern(
                "opev-cmd", "specification", ["opev-case"], "opev-assert", opev_sig,
                EXEMPLARS["opev_rows.go"], opev_ops,
            )],
            expectations=[self.repo.expectation(
                "opev-case", "specification",
                [self.repo.bound("opev-cmd", "opev-assert", "TestEcho")],
                selector_map(opev_sig, OPEV),
                [self.repo.ref("specification", "vec/opev.json")],
            )],
        )
        first = self.repo.generate(opev)
        second = self.repo.generate(opev)
        self.assert_ok(first)
        self.assertEqual(first.stdout, second.stdout)
        self.assert_ok(self.repo.check("batch-opev"))
        unknown = self.repo.pattern(
            "unknown-row", "specification", ["opev-case"], "opev-assert",
            {"family": "spine", "inverse": "unsigned", "selector_fields": ["entity"]},
            EXEMPLARS["opev_rows.go"], {"entity": "ent-1"},
        )
        self.assert_fail(
            self.repo.generate(self.repo.base(
                "batch-unknown",
                mapping_rows=[unknown],
                expectations=opev["expectations"],
            )),
            "signature-mismatch row: unknown-row",
        )
        self.assert_absent("batch-unknown")
        other_limit = dict(opev_ops)
        other_limit["inverse_limit_id"] = "limit-2"
        self.assert_fail(self.repo.generate(self.repo.base(
            "batch-other-limit",
            mapping_rows=[self.repo.pattern(
                "opev-cmd", "specification", ["opev-case"], "opev-assert", opev_sig,
                EXEMPLARS["opev_rows.go"], other_limit,
            )],
            expectations=opev["expectations"],
        )), "inverse-limit row: opev-cmd")
        other_readback = dict(opev_ops)
        other_readback["readback_instance"] = "ent-2"
        self.assert_fail(self.repo.generate(self.repo.base(
            "batch-other-readback",
            mapping_rows=[self.repo.pattern(
                "opev-cmd", "specification", ["opev-case"], "opev-assert", opev_sig,
                EXEMPLARS["opev_rows.go"], other_readback,
            )],
            expectations=opev["expectations"],
        )), "readback-instance row: opev-cmd")
        renamed = dict(meas_ops)
        renamed["feature_type"] = "LoadControl"
        renamed["function"] = "loadControlLimitListData"
        self.assert_fail(self.repo.generate(self.repo.base(
            "batch-renamed",
            mapping_rows=[self.repo.pattern(
                "meas-as-load", "specification", ["in-case"], "in-assert", meas_sig,
                EXEMPLARS["opev_rows.go"], renamed,
            )],
            expectations=[self.repo.expectation(
                "in-case", "specification",
                [self.repo.bound("meas-as-load", "in-assert", "TestEcho")],
                {field: renamed[field] for field in meas_sig["selector_fields"]},
                [self.repo.ref("specification", "vec/meas.json")],
            )],
        )), "signature-mismatch row: meas-as-load")
        dropped = json.loads(json.dumps(opev_sig))
        dropped["selector_fields"] = [field for field in dropped["selector_fields"] if field != "description_key"]
        self.assert_fail(self.repo.generate(self.repo.base(
            "batch-drop-key",
            mapping_rows=[self.repo.pattern(
                "opev-cmd", "specification", ["opev-case"], "opev-assert", dropped,
                EXEMPLARS["opev_rows.go"], {key: value for key, value in opev_ops.items() if key != "description_key"},
            )],
            expectations=opev["expectations"],
        )), "signature-mismatch row: opev-cmd")
        no_entity = json.loads(json.dumps(opev_sig))
        no_entity["selector_fields"] = [field for field in no_entity["selector_fields"] if field != "entity"]
        self.assert_fail(self.repo.generate(self.repo.base(
            "batch-no-entity",
            mapping_rows=[self.repo.pattern(
                "opev-cmd", "specification", ["opev-case"], "opev-assert", no_entity,
                EXEMPLARS["opev_rows.go"], {key: value for key, value in opev_ops.items() if key != "entity"},
            )],
            expectations=opev["expectations"],
        )), "signature-mismatch row: opev-cmd")
        other_inverse = json.loads(json.dumps(opev_sig))
        other_inverse["inverse"] = "other-pattern"
        self.assert_fail(self.repo.generate(self.repo.base(
            "batch-other-inverse",
            mapping_rows=[self.repo.pattern(
                "opev-cmd", "specification", ["opev-case"], "opev-assert", other_inverse,
                EXEMPLARS["opev_rows.go"], opev_ops,
            )],
            expectations=opev["expectations"],
        )), "signature-mismatch row: opev-cmd")
        no_phase = self.repo.base(
            "batch-no-phase",
            mapping_rows=[self.repo.pattern(
                "opev-cmd", "specification", ["bare-case"], "opev-assert", opev_sig,
                EXEMPLARS["opev_rows.go"], opev_ops,
            )],
            expectations=[self.repo.expectation(
                "bare-case", "specification",
                [self.repo.bound("opev-cmd", "opev-assert", "TestEcho")],
                selector_map(opev_sig, OPEV, drop=("phase",)),
                [self.repo.ref("specification", "vec/opev-no-phase.json")],
            )],
        )
        self.assert_fail(self.repo.generate(no_phase), "selector-mismatch row: opev-cmd", "field: phase")
        no_value = json.loads(json.dumps(meas_sig))
        no_value["selector_fields"] = [field for field in no_value["selector_fields"] if field != "valueType"]
        self.assert_fail(self.repo.generate(self.repo.base(
            "batch-no-valuetype",
            mapping_rows=[self.repo.pattern(
                "326-current", "specification", ["in-case"], "current-assert", no_value,
                EXEMPLARS["measurement_rows.go"], meas_ops,
            )],
            expectations=[self.repo.expectation(
                "in-case", "specification",
                [self.repo.bound("326-current", "current-assert", "TestCurrent")],
                selector_map(meas_sig, MEAS, drop=("valueType",)),
                [self.repo.ref("specification", "vec/m326.json")],
            )],
        )), "signature-mismatch row: 326-current")
        phase_path = self.repo.root / "acceptance" / "manifests" / "opev-phase.json"
        entity_path = self.repo.root / "acceptance" / "manifests" / "opev-entity.json"
        shutil.copy(self.repo.manifest_path("batch-opev"), phase_path)
        shutil.copy(self.repo.manifest_path("batch-opev"), entity_path)
        phase = json.loads(phase_path.read_text(encoding="utf-8"))
        phase["patterns"][0]["candidate"]["operands"]["phase"] = "b"
        phase_path.write_text(json.dumps(phase), encoding="utf-8")
        self.assertEqual(phase["patterns"][0]["exemplar"]["path"], EXEMPLARS["opev_rows.go"])
        self.assertEqual(phase["expectations"][0]["selectors"]["phase"], "a")
        self.assert_fail(self.repo.check("batch-opev", manifest=phase_path), "selector-mismatch row: opev-cmd", "field: phase")
        entity = json.loads(entity_path.read_text(encoding="utf-8"))
        entity["patterns"][0]["candidate"]["operands"]["entity"] = "ent-9"
        entity_path.write_text(json.dumps(entity), encoding="utf-8")
        self.assert_fail(self.repo.check("batch-opev", manifest=entity_path), "selector-mismatch row: opev-cmd", "field: entity")

    def test_cevc_shapes(self) -> None:
        series_sig = self.repo.sig["cevc_series_rows.go"]
        tariff_sig = self.repo.sig["cevc_tariff_rows.go"]
        series_ops = fill(series_sig, SERIES, SERIES_EXTRA)
        tariff_ops = fill(tariff_sig, TARIFF, TARIFF_EXTRA)
        spec = self.repo.base(
            "batch-cevc",
            mapping_rows=[
                self.repo.pattern(
                    "cevc-series", "specification", ["series-case"], "series-assert", series_sig,
                    EXEMPLARS["cevc_series_rows.go"], series_ops,
                ),
                self.repo.pattern(
                    "cevc-tariff", "specification", ["tariff-case"], "tariff-assert", tariff_sig,
                    EXEMPLARS["cevc_tariff_rows.go"], tariff_ops,
                ),
            ],
            expectations=[
                self.repo.expectation(
                    "series-case", "specification",
                    [self.repo.bound("cevc-series", "series-assert", "TestEcho")],
                    selector_map(series_sig, SERIES),
                    [self.repo.ref("specification", "vec/series.json")],
                ),
                self.repo.expectation(
                    "tariff-case", "specification",
                    [self.repo.bound("cevc-tariff", "tariff-assert", "TestEcho")],
                    selector_map(tariff_sig, TARIFF),
                    [self.repo.ref("specification", "vec/tariff.json")],
                ),
            ],
        )
        self.assert_ok(self.repo.generate(spec))
        self.assert_ok(self.repo.check("batch-cevc"))
        dropped = json.loads(json.dumps(series_sig))
        dropped["selector_fields"] = [field for field in dropped["selector_fields"] if field != "slot"]
        self.assert_fail(self.repo.generate(self.repo.base(
            "batch-drop-slot",
            mapping_rows=[self.repo.pattern(
                "cevc-series", "specification", ["series-case"], "series-assert", dropped,
                EXEMPLARS["cevc_series_rows.go"],
                {key: value for key, value in series_ops.items() if key != "slot"},
            )],
            expectations=[spec["expectations"][0]],
        )), "signature-mismatch row: cevc-series")
        swapped = json.loads(json.dumps(series_sig))
        swapped["inverse"] = "same-tariff"
        self.assert_fail(self.repo.generate(self.repo.base(
            "batch-swap-inverse",
            mapping_rows=[self.repo.pattern(
                "cevc-series", "specification", ["series-case"], "series-assert", swapped,
                EXEMPLARS["cevc_series_rows.go"], series_ops,
            )],
            expectations=[spec["expectations"][0]],
        )), "signature-mismatch row: cevc-series")
        bad_series = dict(series_ops)
        bad_series["readback_series"] = "series-2"
        self.assert_fail(self.repo.generate(self.repo.base(
            "batch-bad-series",
            mapping_rows=[self.repo.pattern(
                "cevc-series", "specification", ["series-case"], "series-assert", series_sig,
                EXEMPLARS["cevc_series_rows.go"], bad_series,
            )],
            expectations=[spec["expectations"][0]],
        )), "readback-series row: cevc-series")
        bad_tariff = dict(tariff_ops)
        bad_tariff["readback_tariff"] = "tariff-2"
        self.assert_fail(self.repo.generate(self.repo.base(
            "batch-bad-tariff",
            mapping_rows=[self.repo.pattern(
                "cevc-tariff", "specification", ["tariff-case"], "tariff-assert", tariff_sig,
                EXEMPLARS["cevc_tariff_rows.go"], bad_tariff,
            )],
            expectations=[spec["expectations"][1]],
        )), "readback-tariff row: cevc-tariff")

    def test_326_case_binding_and_per_assertion_compare(self) -> None:
        meas_sig = self.repo.sig["measurement_rows.go"]
        voltage_ops = fill(meas_sig, MEAS)
        current_values = {**MEAS, "valueType": "current"}
        current_ops = fill(meas_sig, current_values)
        separate = self.repo.base(
            "batch-326-separate",
            mapping_rows=[
                self.repo.pattern("326-voltage", "specification", ["voltage-case"], "voltage-assert", meas_sig, EXEMPLARS["measurement_rows.go"], voltage_ops),
                self.repo.pattern("326-current", "specification", ["current-case"], "current-assert", meas_sig, EXEMPLARS["measurement_rows.go"], current_ops),
            ],
            expectations=[
                self.repo.expectation(
                    "voltage-case", "specification",
                    [self.repo.bound("326-voltage", "voltage-assert", "TestVoltage")],
                    selector_map(meas_sig, MEAS),
                    [self.repo.ref("specification", "vec/meas.json")],
                ),
                self.repo.expectation(
                    "current-case", "specification",
                    [self.repo.bound("326-current", "current-assert", "TestCurrent")],
                    selector_map(meas_sig, current_values),
                    [self.repo.ref("specification", "vec/meas-current.json")],
                ),
            ],
        )
        self.assert_ok(self.repo.generate(separate))
        removed = self.repo.root / "acceptance" / "manifests" / "326-removed.json"
        shutil.copy(self.repo.manifest_path("batch-326-separate"), removed)
        body = json.loads(removed.read_text(encoding="utf-8"))
        for pattern in body["patterns"]:
            if pattern["row"] == "326-current":
                pattern["cases"] = []
        removed.write_text(json.dumps(body), encoding="utf-8")
        self.assert_fail(self.repo.check("batch-326-separate", manifest=removed), "row: 326-current")
        self.assert_fail(self.repo.compare("batch-326-separate", self.repo.dest, manifest=removed), "row: 326-current")
        stolen = self.repo.root / "acceptance" / "manifests" / "326-stolen.json"
        shutil.copy(self.repo.manifest_path("batch-326-separate"), stolen)
        body = json.loads(stolen.read_text(encoding="utf-8"))
        for pattern in body["patterns"]:
            if pattern["row"] == "326-current":
                pattern["cases"] = ["voltage-case"]
        stolen.write_text(json.dumps(body), encoding="utf-8")
        self.assert_fail(self.repo.check("batch-326-separate", manifest=stolen), "row: 326-current")
        self.assert_fail(self.repo.compare("batch-326-separate", self.repo.dest, manifest=stolen), "row: 326-current")
        shared_selectors = selector_map(meas_sig, MEAS, drop=("valueType",))
        shared = self.repo.base(
            "batch-326-shared",
            mapping_rows=[
                self.repo.pattern("326-voltage", "specification", ["m326"], "voltage-assert", meas_sig, EXEMPLARS["measurement_rows.go"], voltage_ops),
                self.repo.pattern("326-current", "specification", ["m326"], "current-assert", meas_sig, EXEMPLARS["measurement_rows.go"], current_ops),
            ],
            expectations=[self.repo.expectation(
                "m326", "specification",
                [
                    self.repo.bound("326-voltage", "voltage-assert", "TestVoltage", {"valueType": "voltage"}),
                    self.repo.bound("326-current", "current-assert", "TestCurrent", {"valueType": "current"}),
                ],
                shared_selectors,
                [self.repo.ref("specification", "vec/m326.json")],
            )],
        )
        self.assert_ok(self.repo.generate(shared))
        self.assert_ok(self.repo.check("batch-326-shared"))
        compared = self.repo.compare("batch-326-shared", self.repo.dest)
        self.assert_ok(compared)
        self.assertIn("assertion=voltage-assert", compared.stdout)
        self.assertIn("test=TestVoltage", compared.stdout)
        self.assertIn("assertion=current-assert", compared.stdout)
        self.assertIn("test=TestCurrent", compared.stdout)
        self.assertIn("result=pass", compared.stdout)
        mutated = self.repo.private_dest()
        plant(mutated, "mutate-second", "1\n")
        self.assert_ok(self.repo.check("batch-326-shared"))
        failed = self.repo.compare("batch-326-shared", mutated)
        self.assert_fail(failed, "assertion=current-assert", "field=reading", "expected=230", "observed=other")
        self.assertIn("assertion=voltage-assert", failed.stdout)
        self.assertTrue(any("assertion=voltage-assert" in line and line.endswith("result=pass") for line in failed.stdout.splitlines()), detail(failed))
        package = subprocess.run(["go", "test", "./dest"], cwd=str(mutated), env=tool_env(), text=True, capture_output=True)
        self.assertNotEqual(package.returncode, 0, package.stdout + package.stderr)
        absent = self.repo.private_dest()
        echo = absent / "dest" / "echo_test.go"
        echo.write_text(echo.read_text(encoding="utf-8").replace("func TestCurrent(t *testing.T) { report(t, true) }\n", "", 1), encoding="utf-8")
        quiet = tool_env()
        quiet["MANIFEST_PINNED_FIELDS"] = "{}"
        package_ok = subprocess.run(["go", "test", "./dest"], cwd=str(absent), env=quiet, text=True, capture_output=True)
        self.assertEqual(package_ok.returncode, 0, package_ok.stdout + package_ok.stderr)
        missing = self.repo.compare("batch-326-shared", absent)
        self.assert_fail(missing, "not-executed case=m326 row=326-current assertion=current-assert test=TestCurrent")
        self.assertTrue(any("assertion=voltage-assert" in line and "result=pass" in line for line in missing.stdout.splitlines()), detail(missing))
        shared_path = self.repo.manifest_path("batch-326-shared")
        shared_bytes = shared_path.read_bytes()
        current = "missing-destination case=m326 row=326-current assertion=current-assert"
        voltage = "missing-destination case=m326 row=326-voltage assertion=voltage-assert"

        def write_variant(name: str, mutate) -> Path:
            body = json.loads(shared_bytes)
            mutate(body)
            path = self.repo.root / "acceptance" / "manifests" / name
            path.write_text(json.dumps(body), encoding="utf-8")
            return path

        def drop_cases(body: dict) -> None:
            body["destinations"] = [item for item in body["destinations"] if item.get("kind") != "case"]

        dropped = write_variant("326-no-case-dest.json", drop_cases)
        self.assert_fail(self.repo.check("batch-326-shared", manifest=dropped), voltage, current)
        self.assertEqual(shared_path.read_bytes(), shared_bytes)

        def blank(field: str):
            def mutate(body: dict) -> None:
                for item in body["destinations"]:
                    if item.get("kind") == "case" and item.get("assertion") == "current-assert":
                        item[field] = ""
            return mutate

        for field in ("test", "repository", "path"):
            variant = write_variant(f"326-blank-{field}.json", blank(field))
            completed = self.repo.check("batch-326-shared", manifest=variant)
            self.assert_fail(completed, current)
            self.assertNotIn(voltage, completed.stdout)
        self.assertEqual(shared_path.read_bytes(), shared_bytes)

        def duplicate(body: dict) -> None:
            extra = [
                dict(item)
                for item in body["destinations"]
                if item.get("kind") == "case" and item.get("assertion") == "current-assert"
            ]
            body["destinations"].extend(extra)

        ambiguous = write_variant("326-ambiguous-dest.json", duplicate)
        self.assert_fail(
            self.repo.check("batch-326-shared", manifest=ambiguous),
            "ambiguous-destination case=m326 row=326-current assertion=current-assert",
        )
        self.assert_ok(self.repo.check("batch-326-shared"))
        self.assertEqual(shared_path.read_bytes(), shared_bytes)

    def test_protocol_shapes_do_not_substitute(self) -> None:
        can_sig = self.repo.sig["growatt_pcs_rows.go"]
        modbus_sig = self.repo.sig["legacy_rows.go"]
        scalar_sig = self.repo.sig["scalar_rows.go"]
        identity_sig = self.repo.sig["identity_rows.go"]
        write_sig = self.repo.sig["write_rows.go"]
        pcs = self.repo.base(
            "batch-pcs-shape",
            mapping_rows=[self.repo.pattern(
                "pcs-shape", "specification", ["pcs-shape-case"], "pcs-shape-assert", can_sig,
                EXEMPLARS["growatt_pcs_rows.go"], fill(can_sig, CAN),
            )],
            expectations=[self.repo.expectation(
                "pcs-shape-case", "specification",
                [self.repo.bound("pcs-shape", "pcs-shape-assert", "TestPCS")],
                selector_map(can_sig, CAN),
                [self.repo.ref("specification", "vec/can.json")],
            )],
        )
        self.assert_ok(self.repo.generate(pcs))
        self.assert_ok(self.repo.check("batch-pcs-shape"))
        wrong_direction = dict(CAN)
        wrong_direction["direction"] = "transmit"
        self.assert_fail(self.repo.generate(self.repo.base(
            "batch-can-direction",
            mapping_rows=[self.repo.pattern(
                "pcs-shape", "specification", ["pcs-shape-case"], "pcs-shape-assert", can_sig,
                EXEMPLARS["growatt_pcs_rows.go"], fill(can_sig, wrong_direction),
            )],
            expectations=pcs["expectations"],
        )), "selector-mismatch row: pcs-shape", "field: direction")
        big_endian = dict(CAN)
        big_endian["endian"] = "big"
        self.assert_fail(self.repo.generate(self.repo.base(
            "batch-can-endian",
            mapping_rows=[self.repo.pattern(
                "pcs-shape", "specification", ["pcs-shape-case"], "pcs-shape-assert", can_sig,
                EXEMPLARS["growatt_pcs_rows.go"], fill(can_sig, big_endian),
            )],
            expectations=pcs["expectations"],
        )), "selector-mismatch row: pcs-shape", "field: endian")
        legacy = self.repo.base(
            "batch-modbus",
            mapping_rows=[self.repo.pattern(
                "legacy-row", "specification", ["legacy-case"], "legacy-assert", modbus_sig,
                EXEMPLARS["legacy_rows.go"], fill(modbus_sig, MODBUS),
            )],
            expectations=[self.repo.expectation(
                "legacy-case", "specification",
                [self.repo.bound("legacy-row", "legacy-assert", "TestEcho")],
                selector_map(modbus_sig, MODBUS),
                [self.repo.ref("specification", "vec/modbus.json")],
            )],
        )
        self.assert_ok(self.repo.generate(legacy))
        wrong_length = dict(MODBUS)
        wrong_length["length"] = "13"
        self.assert_fail(self.repo.generate(self.repo.base(
            "batch-modbus-length",
            mapping_rows=[self.repo.pattern(
                "legacy-row", "specification", ["legacy-case"], "legacy-assert", modbus_sig,
                EXEMPLARS["legacy_rows.go"], fill(modbus_sig, wrong_length),
            )],
            expectations=legacy["expectations"],
        )), "selector-mismatch row: legacy-row", "field: length")
        self.assert_fail(self.repo.generate(self.repo.base(
            "batch-scalar-as-identity",
            mapping_rows=[self.repo.pattern(
                "scalar-row", "specification", ["legacy-case"], "legacy-assert", scalar_sig,
                EXEMPLARS["identity_rows.go"], fill(scalar_sig, SCALAR),
            )],
            expectations=[self.repo.expectation(
                "legacy-case", "specification",
                [self.repo.bound("scalar-row", "legacy-assert", "TestEcho")],
                selector_map(scalar_sig, SCALAR),
                [self.repo.ref("specification", "vec/scalar.json")],
            )],
        )), "signature-mismatch row: scalar-row")
        self.assert_ok(self.repo.generate(self.repo.base(
            "batch-identity",
            mapping_rows=[self.repo.pattern(
                "identity-row", "specification", ["id-case"], "id-assert", identity_sig,
                EXEMPLARS["identity_rows.go"], fill(identity_sig, IDENTITY),
            )],
            expectations=[self.repo.expectation(
                "id-case", "specification",
                [self.repo.bound("identity-row", "id-assert", "TestEcho")],
                selector_map(identity_sig, IDENTITY),
                [self.repo.ref("specification", "vec/identity.json")],
            )],
        )))
        self.assert_fail(self.repo.generate(self.repo.base(
            "batch-write-as-scalar",
            mapping_rows=[self.repo.pattern(
                "write-row", "specification", ["id-case"], "id-assert", write_sig,
                EXEMPLARS["scalar_rows.go"], fill(write_sig, WRITE),
            )],
            expectations=[self.repo.expectation(
                "id-case", "specification",
                [self.repo.bound("write-row", "id-assert", "TestEcho")],
                selector_map(write_sig, WRITE),
                [self.repo.ref("specification", "vec/write.json")],
            )],
        )), "signature-mismatch row: write-row")

    def test_binding_release_11(self) -> None:
        meas_sig = self.repo.sig["measurement_rows.go"]
        references = [
            self.repo.ref("donor-native", "vec/native.json"),
            self.repo.ref("new-binding", "vec/binding.json"),
            self.repo.ref("caller-template", "vec/template.json"),
        ]
        spec = self.repo.base(
            "batch-bind",
            mapping_rows=[self.repo.pattern(
                "bind-313", "binding", ["bind-case"], "bind-assert", meas_sig,
                EXEMPLARS["measurement_rows.go"], fill(meas_sig, MEAS),
            )],
            expectations=[self.repo.expectation(
                "bind-case", "binding",
                [self.repo.bound("bind-313", "bind-assert", "TestBinding")],
                selector_map(meas_sig, MEAS),
                references,
            )],
        )
        first = self.repo.generate(spec)
        second = self.repo.generate(spec)
        self.assert_ok(first)
        self.assertEqual(first.stdout, second.stdout)
        manifest = self.repo.manifest("batch-bind")
        roles = [item["role"] for item in manifest["expectations"][0]["references"]]
        self.assertEqual(roles, ["donor-native", "new-binding", "caller-template"])
        binding = next(item["projection"] for item in manifest["expectations"][0]["references"] if item["role"] == "new-binding")
        self.assertEqual(binding["value"], "298.15")
        self.assertFalse(any(key in binding for key in ("origin", "quality", "source", "timing", "provenance")))
        self.assert_ok(self.repo.check("batch-bind"))
        compared = self.repo.compare("batch-bind", self.repo.dest)
        self.assert_ok(compared)
        self.assertIn("field=binding.value expected=298.15 observed=298.15", compared.stdout)
        self.assertIn("field=native.average_c expected=25.0 observed=25.0", compared.stdout)
        native = self.repo.private_dest()
        plant(native, "mutate-observed", "native.average_c=0\n")
        self.assert_ok(self.repo.check("batch-bind"))
        self.assert_fail(self.repo.compare("batch-bind", native), "field=native.average_c", "expected=25.0", "observed=0", "assertion=bind-assert")
        wrong_binding = self.repo.private_dest()
        plant(wrong_binding, "mutate-observed", "binding.value=300\n")
        self.assert_fail(self.repo.compare("batch-bind", wrong_binding), "field=binding.value", "expected=298.15", "observed=300")
        meta = self.repo.private_dest()
        plant(meta, "mutate-origin", "other-origin\n")
        meta_run = self.repo.compare("batch-bind", meta)
        self.assert_fail(meta_run, "field=template.origin", "expected=recorded", "observed=other-origin")
        self.assertIn("observed=298.15", meta_run.stdout)
        skipped = self.repo.private_dest()
        plant(skipped, "skip-binding", "1\n")
        self.assert_ok(self.repo.check("batch-bind"))
        self.assert_fail(self.repo.compare("batch-bind", skipped), "unexecuted-binding assertion=bind-assert")
        incomplete = json.loads(json.dumps(spec))
        incomplete["row"] = "batch-bind-missing"
        incomplete["expectations"][0]["references"] = references[:2]
        self.assert_fail(self.repo.generate(incomplete), "binding-operand: caller-template")
        self.assert_absent("batch-bind-missing")
        unbound = json.loads(json.dumps(spec))
        unbound["row"] = "batch-bind-unbound"
        unbound["expectations"][0]["rows"][0]["assertion"] = "other-assert"
        self.assert_fail(self.repo.generate(unbound), "row: bind-313")
        self.assert_absent("batch-bind-unbound")

    def test_new_binding_compares_independent_native_and_binding_fields(self) -> None:
        row = "new-binding"
        case = "new-binding-case"
        signature = self.repo.sig["measurement_rows.go"]
        bound = self.repo.bound(row, "new-binding-assert", "TestNewBinding")
        path = "dest/new_binding_test.go"
        bound["destination"]["path"] = path
        references = [
            self.repo.ref("specification", "vec/new-native.json"),
            self.repo.ref("new-binding", "vec/binding.json"),
        ]
        spec = self.repo.base(
            row,
            mapping_rows=[self.repo.pattern(
                row, "binding", [case], bound["assertion"], signature,
                EXEMPLARS["measurement_rows.go"], fill(signature, MEAS),
            )],
            expectations=[self.repo.expectation(case, "binding", [bound], {}, references)],
        )
        self.assert_ok(self.repo.generate(spec))
        self.assert_ok(self.repo.check(row))
        manifest = self.repo.manifest(row)
        self.assertEqual(list(manifest["patterns"][0][key] for key in ("old_symbol", "bom_entry")), ["", ""])
        self.assertEqual([ref["role"] for ref in manifest["expectations"][0]["references"]],
                         ["specification", "new-binding"])
        dest = self.repo.private_dest()
        witness = """package dest

import (
    "encoding/json"
    "os"
    "testing"
)

func TestNewBinding(t *testing.T) {
    var pins map[string]string
    if err := json.Unmarshal([]byte(os.Getenv("MANIFEST_PINNED_FIELDS")), &pins); err != nil {
        t.Fatal(err)
    }
    t.Log("MANIFEST_RESULT case=new-binding-case row=new-binding assertion=new-binding-assert")
    t.Log("MANIFEST_INPUT raw=020001000300 qualifiers=header clock=t0 state=idle")
    t.Log("MANIFEST_FIELD field=native.average_c expected=25.0 observed=25.0")
    t.Logf(`MANIFEST_FIELD {"field":"native.words","expected":%s,"observed":["first", "second"]}`, pins["native.words"])
    t.Log(`MANIFEST_FIELD {"field":"native.note","expected":"  sample reading  ","observed":"  sample reading  "}`)
    t.Log("MANIFEST_FIELD field=binding.key expected=temperature observed=temperature")
    t.Log("MANIFEST_FIELD field=binding.subject expected=average observed=average")
    t.Log("MANIFEST_FIELD field=binding.value expected=298.15 observed=298.15")
}
"""
        plant(dest, Path(path).name, witness)
        compared = self.repo.compare(row, dest)
        self.assert_ok(compared)
        self.assertIn("field=native.average_c expected=25.0 observed=25.0", compared.stdout)
        self.assertIn("field=binding.value expected=298.15 observed=298.15", compared.stdout)
        self.assertIn('field=native.words expected=["first","second"] observed=["first","second"]', compared.stdout)
        self.assertIn("field=native.note expected=  sample reading   observed=  sample reading  ", compared.stdout)
        for original, replacement, field in (
            ('"observed":["first", "second"]', '"observed":["first", "wrong"]', "native.words"),
            ('"observed":"  sample reading  "', '"observed":"  sample reading "', "native.note"),
        ):
            with self.subTest(field=field):
                plant(dest, Path(path).name, witness.replace(original, replacement))
                self.assert_fail(self.repo.compare(row, dest), f"field={field}", "result=fail")
        wrong_array = witness.replace('"observed":["first", "second"]', '"observed":["first", "wrong"]').replace(
            'pins["native.words"])', '`["first","wrong"]`)'
        )
        plant(dest, Path(path).name, wrong_array)
        self.assert_fail(self.repo.compare(row, dest), 'expected=["first","wrong"] observed=["first","wrong"]', "result=fail")
        self.assert_ok(self.repo.check(row))
        for field, value in (
            ("native.average_c", "25.0"), ("binding.key", "temperature"),
            ("binding.subject", "average"), ("binding.value", "298.15"),
        ):
            with self.subTest(field=field):
                plant(dest, Path(path).name, witness.replace(
                    f"field={field} expected={value} observed={value}",
                    f"field={field} expected={value} observed=wrong",
                ))
                self.assert_fail(self.repo.compare(row, dest), f"field={field}", "observed=wrong")
        plant(dest, Path(path).name, witness.replace("MANIFEST_FIELD field=binding.value", "OMITTED field=binding.value"))
        self.assert_fail(self.repo.compare(row, dest), "unexecuted-binding")
        for missing in range(len(references)):
            with self.subTest(missing_role=references[missing]["role"]):
                incomplete = [ref for index, ref in enumerate(references) if index != missing]
                changed_path = self.repo.manifest_path(row).with_name("incomplete-binding.json")
                edited = self.repo.manifest(row)
                edited["expectations"][0]["references"].pop(missing)
                changed_path.write_text(json.dumps(edited), encoding="utf-8")
                self.assert_fail(self.repo.check(row, manifest=changed_path), "binding-operand")
                self.assert_fail(self.repo.compare(row, dest, manifest=changed_path), "binding-operand")
                self.assert_fail(self.repo.generate({
                    **spec, "row": "incomplete-binding",
                    "expectations": [{**spec["expectations"][0], "references": incomplete}],
                }), "binding-operand")
        self.assert_fail(self.repo.generate({
            **spec, "row": "invented-donor-binding",
            "expectations": [{**spec["expectations"][0],
                              "references": references + [self.repo.ref("donor-output", "vec/pcs-output.json")]}],
        }), "invented-donor")

    def test_bb02_pcs_and_command_witnesses(self) -> None:
        modbus_sig = self.repo.sig["legacy_rows.go"]
        can_sig = self.repo.sig["growatt_pcs_rows.go"]
        diag_sig = self.repo.sig["diagnostic_rows.go"]
        bb02 = self.repo.base(
            "batch-bb02",
            mapping_rows=[self.repo.pattern(
                "bb02-register", "specification", ["bb02-case"], "bb02-assert", modbus_sig,
                EXEMPLARS["legacy_rows.go"], fill(modbus_sig, MODBUS),
            )],
            expectations=[self.repo.expectation(
                "bb02-case", "specification",
                [self.repo.bound("bb02-register", "bb02-assert", "TestBB02")],
                selector_map(modbus_sig, MODBUS),
                [self.repo.ref("specification", "vec/modbus.json")],
            )],
        )
        self.assert_ok(self.repo.generate(bb02))
        manifest = self.repo.manifest("batch-bb02")
        self.assertEqual(manifest["patterns"][0]["old_symbol"], "")
        self.assertEqual(manifest["patterns"][0]["bom_entry"], "")
        self.assertNotIn("donor-output", [item["role"] for item in manifest["expectations"][0]["references"]])
        self.assertEqual(manifest["symbols"], [])
        before = (self.repo.root / "vec" / "modbus.json").read_text(encoding="utf-8")
        (self.repo.root / "vec" / "modbus.json").write_text('{"fields":{"value":"9"}}\n', encoding="utf-8")
        self.assert_ok(self.repo.check("batch-bb02"))
        compared = self.repo.compare("batch-bb02", self.repo.dest)
        self.assert_ok(compared)
        self.assertIn("field=value expected=1 observed=1", compared.stdout)
        (self.repo.root / "vec" / "modbus.json").write_text(before, encoding="utf-8")
        tampered = self.repo.root / "acceptance" / "manifests" / "bb02-tampered.json"
        shutil.copy(self.repo.manifest_path("batch-bb02"), tampered)
        body = json.loads(tampered.read_text(encoding="utf-8"))
        body["expectations"][0]["references"][0]["projection"]["fields"]["value"] = "9"
        tampered.write_text(json.dumps(body), encoding="utf-8")
        self.assert_fail(self.repo.check("batch-bb02", manifest=tampered), "mutated:")
        self.assert_fail(self.repo.compare("batch-bb02", self.repo.dest, manifest=tampered), "mutated:")
        wrong = self.repo.private_dest()
        plant(wrong, "mutate-observed", "value=2\n")
        self.assert_ok(self.repo.check("batch-bb02"))
        self.assert_fail(self.repo.compare("batch-bb02", wrong), "field=value", "expected=1", "observed=2", "assertion=bb02-assert")
        can_211 = {**CAN, "identifier": "211"}
        can_212 = {**CAN, "identifier": "212"}
        mixed = self.repo.base(
            "batch-can",
            mapping_rows=[
                self.repo.pattern(
                    "pcs-row", "donor-backed", ["pcs-case"], "pcs-assert", can_sig,
                    EXEMPLARS["growatt_pcs_rows.go"], fill(can_sig, CAN),
                    old_symbol="ReadPCS", bom="pcs-frame",
                ),
                self.repo.pattern(
                    "v108-211", "specification", ["cmd-211"], "assert-211", can_sig,
                    EXEMPLARS["growatt_pcs_rows.go"], fill(can_sig, can_211),
                ),
                self.repo.pattern(
                    "v108-212", "specification", ["cmd-212"], "assert-212", can_sig,
                    EXEMPLARS["growatt_pcs_rows.go"], fill(can_sig, can_212),
                ),
            ],
            expectations=[
                self.repo.expectation(
                    "pcs-case", "donor-backed",
                    [self.repo.bound("pcs-row", "pcs-assert", "TestPCS")],
                    selector_map(can_sig, CAN),
                    [self.repo.ref("donor-output", "vec/pcs-output.json")],
                ),
                self.repo.expectation(
                    "cmd-211", "specification",
                    [self.repo.bound("v108-211", "assert-211", "TestCmd211")],
                    selector_map(can_sig, can_211),
                    [self.repo.ref("specification", "vec/cmd211.json")],
                ),
                self.repo.expectation(
                    "cmd-212", "specification",
                    [self.repo.bound("v108-212", "assert-212", "TestCmd212")],
                    selector_map(can_sig, can_212),
                    [self.repo.ref("specification", "vec/cmd212.json")],
                ),
            ],
        )
        self.assert_ok(self.repo.generate(mixed))
        for pattern in self.repo.manifest("batch-can")["patterns"]:
            if pattern["row"] != "pcs-row":
                self.assertEqual(pattern["old_symbol"], "")
                self.assertEqual(pattern["bom_entry"], "")
        self.assert_ok(self.repo.check("batch-can"))
        ran = self.repo.compare("batch-can", self.repo.dest)
        self.assert_ok(ran)
        self.assertIn("assertion=pcs-assert", ran.stdout)
        self.assertIn("assertion=assert-211", ran.stdout)
        self.assertIn("assertion=assert-212", ran.stdout)
        lost = json.loads(json.dumps(mixed))
        lost["row"] = "batch-can-lost"
        lost["expectations"][0]["references"] = []
        self.assert_fail(self.repo.generate(lost), "donor-output: pcs-row")
        self.assert_absent("batch-can-lost")
        stripped = self.repo.root / "acceptance" / "manifests" / "can-stripped.json"
        shutil.copy(self.repo.manifest_path("batch-can"), stripped)
        body = json.loads(stripped.read_text(encoding="utf-8"))
        for expectation in body["expectations"]:
            if expectation["case"] == "pcs-case":
                expectation["references"] = []
        stripped.write_text(json.dumps(body), encoding="utf-8")
        self.assert_fail(self.repo.check("batch-can", manifest=stripped), "donor-output: pcs-row")
        b503 = self.repo.base(
            "batch-b503",
            mapping_rows=[self.repo.pattern(
                "b503-row", "donor-backed", ["b503-case"], "b503-assert", diag_sig,
                EXEMPLARS["diagnostic_rows.go"], fill(diag_sig, DIAG),
                old_symbol="ReadDiagnostic", bom="b503-history",
            )],
            expectations=[self.repo.expectation(
                "b503-case", "donor-backed",
                [self.repo.bound("b503-row", "b503-assert", "TestB503")],
                selector_map(diag_sig, DIAG),
                [self.repo.ref("donor-output", "vec/b503.json")],
            )],
        )
        self.assert_ok(self.repo.generate(b503))
        b503_run = self.repo.compare("batch-b503", self.repo.dest)
        self.assert_ok(b503_run)
        self.assertIn("field=native_outcome expected=response observed=response", b503_run.stdout)
        self.assertIn("field=transport_stamp expected=epoch-1 observed=epoch-1", b503_run.stdout)

    def test_history_input_and_shared_test_function(self) -> None:
        scalar_sig = self.repo.sig["scalar_rows.go"]
        wrong_inputs = {"raw": "wrong-target", "qualifiers": "history", "clock": "t0", "state": "indexed"}
        kept_inputs = {"raw": "kept-target", "qualifiers": "history", "clock": "t1", "state": "indexed"}
        spec = self.repo.base(
            "batch-history",
            mapping_rows=[self.repo.pattern(
                "history-row", "specification", ["wrong-target", "kept-case"], "hist-assert", scalar_sig,
                EXEMPLARS["scalar_rows.go"], fill(scalar_sig, SCALAR),
            )],
            expectations=[
                self.repo.expectation(
                    "wrong-target", "specification",
                    [self.repo.bound("history-row", "hist-assert", "TestHistory")],
                    selector_map(scalar_sig, SCALAR),
                    [self.repo.ref("specification", "vec/scalar.json")],
                    wrong_inputs,
                ),
                self.repo.expectation(
                    "kept-case", "specification",
                    [self.repo.bound("history-row", "hist-assert", "TestHistory")],
                    selector_map(scalar_sig, SCALAR),
                    [self.repo.ref("specification", "vec/scalar-kept.json")],
                    kept_inputs,
                ),
            ],
        )
        self.assert_ok(self.repo.generate(spec))
        self.assert_ok(self.repo.compare("batch-history", self.repo.dest))
        dropped = self.repo.private_dest()
        plant(dropped, "drop-case", "wrong-target\n")
        go = subprocess.run(
            ["go", "test", "-count=1", "-run", "^TestHistory$", "./dest"],
            cwd=str(dropped),
            env={**tool_env(), "MANIFEST_CASE": "wrong-target"},
            text=True,
            capture_output=True,
        )
        self.assertEqual(go.returncode, 0, go.stdout + go.stderr)
        self.assert_fail(
            self.repo.compare("batch-history", dropped),
            "not-executed case=wrong-target row=history-row assertion=hist-assert test=TestHistory",
        )
        self.assertTrue(any("case=kept-case" in line and "result=pass" in line for line in self.repo.compare("batch-history", self.repo.dest).stdout.splitlines()))
        stuck_manifest = self.repo.root / "acceptance" / "manifests" / "history-stuck.json"
        shutil.copy(self.repo.manifest_path("batch-history"), stuck_manifest)
        body = json.loads(stuck_manifest.read_text(encoding="utf-8"))
        for expectation in body["expectations"]:
            if expectation["case"] == "wrong-target":
                expectation["inputs"]["raw"] = "no-response"
        stuck_manifest.write_text(json.dumps(body), encoding="utf-8")
        stuck = self.repo.private_dest()
        plant(stuck, "stick-raw", "wrong-target\n")
        self.assert_ok(self.repo.check("batch-history", manifest=stuck_manifest))
        stuck_run = self.repo.compare("batch-history", stuck, manifest=stuck_manifest)
        self.assert_fail(stuck_run, "input-mismatch", "case=wrong-target", "field=raw", "expected=no-response", "observed=wrong-target")
        self.assertIn("field=completion expected=no-completion observed=no-completion", stuck_run.stdout)

    def test_approved_absence_and_extra_field(self) -> None:
        meas_sig = self.repo.sig["measurement_rows.go"]
        spec = self.repo.base(
            "batch-north",
            mapping_rows=[self.repo.pattern(
                "north-row", "specification", ["north"], "north-assert", meas_sig,
                EXEMPLARS["measurement_rows.go"], fill(meas_sig, MEAS),
            )],
            expectations=[self.repo.expectation(
                "north", "specification",
                [self.repo.bound("north-row", "north-assert", "TestEcho")],
                selector_map(meas_sig, MEAS),
                [self.repo.ref("specification", "vec/north.json")],
            )],
            expected_differences=[self.repo.difference("vec/diff-north.json")],
        )
        self.assert_ok(self.repo.generate(spec))
        approved = self.repo.private_dest()
        plant(approved, "approved-new", "northbound=present\n")
        self.assert_ok(self.repo.compare("batch-north", approved))
        extra = self.repo.private_dest()
        plant(extra, "approved-new", "northbound=present\n")
        plant(extra, "extra-field", "extra a b\n")
        self.assert_fail(self.repo.compare("batch-north", extra), "unapproved-difference: extra")

    def test_receipts_and_gg13_deletion(self) -> None:
        spec = self.repo.base("receipt-move", moves=[self.repo.move("closure/closed/moved.go", "engine/moved.go")])
        self.assert_ok(self.repo.generate(spec))
        original = self.repo.manifest_path("receipt-move").read_bytes()
        wrong_donor = self.repo.result("ebusgo", "row", self.repo.merged)
        wrong_donor["tested_donor_sha"] = "different-donor"
        self.assert_fail(self.repo.receipt("receipt-move", wrong_donor, self.repo.dest, "ebusgo"), "donor-sha")
        self.assertEqual(self.repo.manifest_path("receipt-move").read_bytes(), original)
        wrong_commit = self.repo.result("ebusgo", "row", self.repo.integrated)
        wrong_commit["tested_destination_commit"] = self.repo.merged
        self.assert_fail(self.repo.receipt("receipt-move", wrong_commit, self.repo.dest, "ebusgo"), "destination-commit")
        self.assertEqual(self.repo.manifest_path("receipt-move").read_bytes(), original)
        unequal = self.repo.result("ebusgo", "row", self.repo.merged)
        unequal["new_output"] = "different"
        self.assert_fail(self.repo.receipt("receipt-move", unequal, self.repo.dest, "ebusgo"), "unapproved-difference: output")
        status = self.repo.result("ebusgo", "row", self.repo.merged, old_status=0, new_status=1)
        self.assert_fail(self.repo.receipt("receipt-move", status, self.repo.dest, "ebusgo"), "unapproved-difference: execution_status")
        self.assertEqual(self.repo.manifest_path("receipt-move").read_bytes(), original)
        self.assert_ok(self.repo.receipt("receipt-move", self.repo.result("ebusgo", "row", self.repo.merged), self.repo.dest, "ebusgo"))
        stored = self.repo.manifest("receipt-move")["receipts"]
        self.assertEqual(stored[0]["outcome"], "equal")
        self.assertEqual(stored[0]["old_status"], 0)
        self.assertEqual(stored[0]["new_status"], 0)
        self.assertEqual(stored[0]["destination_commit"], self.repo.merged)
        self.assert_fail(
            self.repo.receipt("receipt-move", self.repo.result("ebusgo", "whole-session", self.repo.merged), self.repo.dest, "ebusgo"),
            "destination-commit",
        )
        deletion = {
            "row": "GG13",
            "donor_sha": self.repo.sha,
            "ledger_commit": self.repo.sha,
            "manifests": [str(self.repo.manifest_path("receipt-move"))],
            "grants": [],
            "reserves": [],
            "live_inputs": [],
        }
        self.assert_fail(self.repo.deletion(deletion), "missing-receipt: closure/closed/moved.go")
        self.assertFalse((self.repo.root / "acceptance" / "manifests" / "GG13.lst").exists())
        bad = json.loads(self.repo.manifest_path("receipt-move").read_text(encoding="utf-8"))
        bad["receipts"].append({
            "repository": "ebusgo",
            "kind": "whole-session",
            "donor_sha": self.repo.sha,
            "destination_commit": self.repo.integrated,
            "old_status": 0,
            "new_status": 1,
            "old_output": "same",
            "new_output": "same",
            "differences": [],
            "compared": [],
            "outcome": "equal",
        })
        bad_path = self.repo.root / "acceptance" / "manifests" / "receipt-bad.json"
        bad_path.write_text(json.dumps(bad), encoding="utf-8")
        gg08 = dict(deletion)
        gg08["row"] = "GG08"
        gg08["manifests"] = [str(bad_path)]
        self.assert_fail(self.repo.deletion(gg08), "missing-receipt: closure/closed/moved.go")
        self.assertFalse((self.repo.root / "acceptance" / "manifests" / "GG08.lst").exists())
        self.assert_ok(self.repo.receipt(
            "receipt-move",
            self.repo.result("ebusgo", "whole-session", self.repo.integrated),
            self.repo.dest,
            "ebusgo",
        ))
        self.assert_ok(self.repo.deletion(deletion))
        listed = (self.repo.root / "acceptance" / "manifests" / "GG13.lst").read_bytes()
        self.assertIn(b"closure/closed/moved.go\n", listed)
        self.assertNotIn(b"*", listed)
        recorded = json.loads((self.repo.root / "acceptance" / "manifests" / "GG13.json").read_text(encoding="utf-8"))
        self.assertEqual(recorded["sha256"], hashlib.sha256(listed).hexdigest())
        self.assertEqual(recorded["donor_sha"], self.repo.sha)
        wildcard = self.repo.base(
            "batch-wildcard",
            moves=[self.repo.move("closure/closed/moved.go", "engine/moved.go")],
            expected_differences=[{
                "case": "north",
                "field": "northbound",
                "old_present": False,
                "old": "*",
                "new": "present",
                "source": "gg10-lead",
                "approval": "approved-transition",
                "repository": "docs-semantic",
                "revision": self.repo.sha,
                "path": "vec/diff-north.json",
            }],
        )
        self.assert_fail(self.repo.generate(wildcard), "wildcard-difference")
        self.assert_absent("batch-wildcard")
        missing_approval = self.repo.base(
            "batch-no-approval",
            expected_differences=[{
                "case": "north",
                "field": "northbound",
                "old_present": False,
                "new": "present",
                "repository": "docs-semantic",
                "revision": self.repo.sha,
                "path": "vec/diff-north.json",
            }],
        )
        self.assert_fail(self.repo.generate(missing_approval), "missing-approval")
        status_spec = self.repo.base(
            "status-move",
            moves=[self.repo.move("closure/closed/moved.go", "engine/moved.go")],
            expected_differences=[self.repo.difference("vec/diff-status.json")],
        )
        self.assert_ok(self.repo.generate(status_spec))
        extra = self.repo.result(
            "ebusgo", "row", self.repo.merged, old_status=0, new_status=1,
            differences=[
                {"case": "*", "field": "execution_status", "old_present": True, "old": "0", "new": "1"},
                {"case": "*", "field": "extra", "old_present": True, "old": "a", "new": "b"},
            ],
        )
        self.assert_fail(self.repo.receipt("status-move", extra, self.repo.dest, "ebusgo"), "unapproved-difference: extra")
        approved = self.repo.result(
            "ebusgo", "row", self.repo.merged, old_status=0, new_status=1,
            differences=[{"case": "*", "field": "execution_status", "old_present": True, "old": "0", "new": "1"}],
        )
        self.assert_ok(self.repo.receipt("status-move", approved, self.repo.dest, "ebusgo"))
        self.assertEqual(self.repo.manifest("status-move")["receipts"][0]["outcome"], "approved-difference")
        self.assertEqual(self.repo.manifest("status-move")["receipts"][0]["old_status"], 0)
        self.assertEqual(self.repo.manifest("status-move")["receipts"][0]["new_status"], 1)

    def test_approved_vectors_must_account_for_output_changes(self) -> None:
        spec = self.repo.base(
            "accounted-output",
            moves=[self.repo.move("closure/closed/moved.go", "engine/moved.go")],
            expected_differences=[
                self.repo.difference("vec/diff-status.json"),
                self.repo.difference("vec/diff-north.json"),
            ],
        )
        self.assert_ok(self.repo.generate(spec))
        manifest_path = self.repo.manifest_path("accounted-output")
        original = manifest_path.read_bytes()
        status = {
            "case": "*",
            "field": "execution_status",
            "old_present": True,
            "old": "0",
            "new": "1",
        }
        northbound = {
            "case": "north",
            "field": "northbound",
            "old_present": False,
            "old": None,
            "new": "present",
        }
        unrelated = self.repo.result(
            "ebusgo", "row", self.repo.merged, old_status=0, new_status=1,
            output="correct",
            differences=[status],
        )
        unrelated["new_output"] = "unrelated-output"
        self.assert_fail(
            self.repo.receipt("accounted-output", unrelated, self.repo.dest, "ebusgo"),
            "unapproved-difference: output",
        )
        self.assertEqual(manifest_path.read_bytes(), original)
        decoy = self.repo.result(
            "ebusgo", "row", self.repo.merged,
            output="correct",
            differences=[northbound],
        )
        decoy["new_output"] = "unrelated-output"
        self.assert_fail(
            self.repo.receipt("accounted-output", decoy, self.repo.dest, "ebusgo"),
            "unapproved-difference: output",
        )
        self.assertEqual(manifest_path.read_bytes(), original)
        hidden = self.repo.result(
            "ebusgo", "row", self.repo.merged, old_status=0, new_status=1,
            output="kept=1",
            differences=[status],
        )
        hidden["old_output"] = "kept=1"
        hidden["new_output"] = "kept=1\nnorthbound=present"
        self.assert_fail(
            self.repo.receipt("accounted-output", hidden, self.repo.dest, "ebusgo"),
            "unapproved-difference: northbound",
        )
        self.assertEqual(manifest_path.read_bytes(), original)

        def entry(kind: str, commit: str, old_output: str, new_output: str, differences: list) -> dict:
            return {
                "repository": "ebusgo",
                "kind": kind,
                "donor_sha": self.repo.sha,
                "destination_commit": commit,
                "old_status": 0,
                "new_status": 1,
                "old_output": old_output,
                "new_output": new_output,
                "differences": differences,
                "compared": [],
                "outcome": "approved-difference",
            }

        planted_path = self.repo.root / "acceptance" / "manifests" / "accounted-planted.json"
        planted = json.loads(original)
        planted["receipts"] = [
            entry("row", self.repo.merged, "correct", "unrelated-output", [status]),
            entry("whole-session", self.repo.integrated, "correct", "unrelated-output", [status]),
        ]
        planted_path.write_text(json.dumps(planted), encoding="utf-8")
        deletion = {
            "row": "GG13",
            "donor_sha": self.repo.sha,
            "ledger_commit": self.repo.sha,
            "manifests": [str(planted_path)],
            "grants": [],
            "reserves": [],
            "live_inputs": [],
        }
        list_path = self.repo.root / "acceptance" / "manifests" / "GG13.lst"
        record_path = self.repo.root / "acceptance" / "manifests" / "GG13.json"
        before_list = list_path.read_bytes() if list_path.exists() else None
        before_record = record_path.read_bytes() if record_path.exists() else None
        self.assert_fail(self.repo.deletion(deletion), "missing-receipt: closure/closed/moved.go")
        after_list = list_path.read_bytes() if list_path.exists() else None
        after_record = record_path.read_bytes() if record_path.exists() else None
        self.assertEqual(after_list, before_list)
        self.assertEqual(after_record, before_record)

        accounted = self.repo.result(
            "ebusgo", "row", self.repo.merged,
            output="kept=1",
            differences=[northbound],
        )
        accounted["case"] = "north"
        accounted["old_output"] = "kept=1"
        accounted["new_output"] = "kept=1\nnorthbound=present"
        self.assert_ok(self.repo.receipt("accounted-output", accounted, self.repo.dest, "ebusgo"))
        stored = self.repo.manifest("accounted-output")["receipts"][0]
        self.assertEqual(stored["outcome"], "approved-difference")
        self.assertEqual(stored["new_output"], "kept=1\nnorthbound=present")
        extra = self.repo.result(
            "ebusgo", "whole-session", self.repo.integrated,
            output="kept=1",
            differences=[northbound],
        )
        extra["case"] = "north"
        extra["old_output"] = "kept=1"
        extra["new_output"] = "kept=1\nnorthbound=present\nextra=1"
        before_extra = manifest_path.read_bytes()
        self.assert_fail(
            self.repo.receipt("accounted-output", extra, self.repo.dest, "ebusgo"),
            "unapproved-difference: extra",
        )
        self.assertEqual(manifest_path.read_bytes(), before_extra)
        session = self.repo.result(
            "ebusgo", "whole-session", self.repo.integrated,
            output="kept=1",
            differences=[northbound],
        )
        session["case"] = "north"
        session["old_output"] = "kept=1"
        session["new_output"] = "kept=1\nnorthbound=present"
        self.assert_ok(self.repo.receipt("accounted-output", session, self.repo.dest, "ebusgo"))
        deletion["manifests"] = [str(manifest_path)]
        self.assert_ok(self.repo.deletion(deletion))
        self.assertIn(b"closure/closed/moved.go\n", list_path.read_bytes())
        if before_list is None:
            list_path.unlink()
        else:
            list_path.write_bytes(before_list)
        if before_record is None:
            record_path.unlink()
        else:
            record_path.write_bytes(before_record)

    def test_each_destination_repository_needs_its_own_receipts(self) -> None:
        spec = self.repo.base(
            "two-dest",
            moves=[
                self.repo.move("closure/closed/moved.go", "engine/moved.go", "ebusgo"),
                self.repo.move("closure/closed/shared.go", "engine/capture.go", "modbusreg"),
            ],
        )
        self.assert_ok(self.repo.generate(spec))
        manifest_path = self.repo.manifest_path("two-dest")
        original = manifest_path.read_bytes()
        self.assert_fail(
            self.repo.receipt(
                "two-dest",
                self.repo.result("canbusreg", "row", self.repo.merged),
                self.repo.dest,
                "canbusreg",
            ),
            "not-destination: canbusreg",
        )
        self.assertEqual(manifest_path.read_bytes(), original)
        self.assert_ok(self.repo.receipt(
            "two-dest", self.repo.result("ebusgo", "row", self.repo.merged), self.repo.dest, "ebusgo",
        ))
        self.assert_ok(self.repo.receipt(
            "two-dest",
            self.repo.result("modbusreg", "whole-session", self.repo.integrated),
            self.repo.dest,
            "modbusreg",
        ))
        stored = {(item["repository"], item["kind"]) for item in self.repo.manifest("two-dest")["receipts"]}
        self.assertEqual(stored, {("ebusgo", "row"), ("modbusreg", "whole-session")})
        deletion = {
            "row": "GG13",
            "donor_sha": self.repo.sha,
            "ledger_commit": self.repo.sha,
            "manifests": [str(manifest_path)],
            "grants": [],
            "reserves": [],
            "live_inputs": [],
        }
        list_path = self.repo.root / "acceptance" / "manifests" / "GG13.lst"
        record_path = self.repo.root / "acceptance" / "manifests" / "GG13.json"
        before_list = list_path.read_bytes() if list_path.exists() else None
        before_record = record_path.read_bytes() if record_path.exists() else None
        self.assert_fail(self.repo.deletion(deletion), "missing-receipt: closure/closed/moved.go")
        after_list = list_path.read_bytes() if list_path.exists() else None
        after_record = record_path.read_bytes() if record_path.exists() else None
        self.assertEqual(after_list, before_list)
        self.assertEqual(after_record, before_record)
        self.assert_ok(self.repo.receipt(
            "two-dest",
            self.repo.result("ebusgo", "whole-session", self.repo.integrated),
            self.repo.dest,
            "ebusgo",
        ))
        self.assert_ok(self.repo.receipt(
            "two-dest", self.repo.result("modbusreg", "row", self.repo.merged), self.repo.dest, "modbusreg",
        ))
        self.assert_ok(self.repo.deletion(deletion))
        listed = list_path.read_bytes()
        self.assertIn(b"closure/closed/moved.go\n", listed)
        self.assertNotIn(b"*", listed)
        if before_list is None:
            list_path.unlink()
        else:
            list_path.write_bytes(before_list)
        if before_record is None:
            record_path.unlink()
        else:
            record_path.write_bytes(before_record)

    def test_gg07_needs_the_standalone_classifier_receipt(self) -> None:
        classifier = self.repo.base(
            "gg07-classifier",
            moves=[self.repo.move("cmd/growatt-can-classify/main.go", "cmd/growatt-can-classify/main.go", "canbusreg")],
        )
        internal = self.repo.base(
            "gg07-internal",
            moves=[self.repo.move("internal/growattcanclassify/classify.go", "internal/growattcanclassify/classify.go", "canbusreg")],
        )
        self.assert_ok(self.repo.generate(classifier))
        self.assert_ok(self.repo.generate(internal))
        for row in ("gg07-classifier", "gg07-internal"):
            self.assert_ok(self.repo.receipt(row, self.repo.result("canbusreg", "row", self.repo.merged), self.repo.dest, "canbusreg"))
            self.assert_ok(self.repo.receipt(row, self.repo.result("canbusreg", "whole-session", self.repo.integrated), self.repo.dest, "canbusreg"))
        body = {
            "row": "GG07",
            "donor_sha": self.repo.sha,
            "ledger_commit": self.repo.sha,
            "manifests": [str(self.repo.manifest_path("gg07-classifier")), str(self.repo.manifest_path("gg07-internal"))],
            "grants": [
                {"kind": "owned", "path": "cmd/gateway/drivers.go"},
                {"kind": "owned", "path": "cmd/gateway/managed_sidecar_composition.go"},
            ],
            "reserves": [],
            "live_inputs": [],
        }
        self.assert_fail(self.repo.deletion(body), "missing-receipt: standalone-classifier")
        self.assertFalse((self.repo.root / "acceptance" / "manifests" / "GG07.lst").exists())
        standalone = self.repo.result("canbusreg", "standalone-classifier", self.repo.integrated, compared=list(SURFACES))
        self.assert_ok(self.repo.receipt("gg07-classifier", standalone, self.repo.dest, "canbusreg"))
        self.assert_ok(self.repo.deletion(body))
        text = (self.repo.root / "acceptance" / "manifests" / "GG07.lst").read_text(encoding="utf-8")
        self.assertIn("cmd/gateway/drivers.go\n", text)
        self.assertIn("cmd/gateway/managed_sidecar_composition.go\n", text)
        self.assertIn("cmd/growatt-can-classify/main.go\n", text)
        self.assertIn("internal/growattcanclassify/classify.go\n", text)
        self.assertNotIn("cmd/gateway/capture.go", text)
        self.assertNotIn("*", text)
        self.assertEqual(text.splitlines(), sorted(text.splitlines()))

    def test_standalone_receipt_must_name_the_classifier_destination(self) -> None:
        # The standalone proof is accepted only on a manifest that covers the
        # classifier, and only when its repository and destination commit are a
        # pair already recorded for that classifier destination.
        classifier = self.repo.base(
            "qf01-classifier",
            moves=[self.repo.move("cmd/growatt-can-classify/main.go", "cmd/growatt-can-classify/main.go", "canbusreg")],
            new_files=[{"repository": "ebusgo", "path": "engine/note.go"}],
        )
        internal = self.repo.base(
            "qf01-internal",
            moves=[self.repo.move("internal/growattcanclassify/classify.go", "internal/growattcanclassify/classify.go", "canbusreg")],
        )
        unrelated = self.repo.base(
            "qf01-unrelated",
            moves=[self.repo.move("cmd/gateway/stub.go", "engine/stub.go", "ebusgo")],
            new_files=[{"repository": "canbusreg", "path": "notes/decoy.go"}],
        )
        self.assert_ok(self.repo.generate(classifier))
        self.assert_ok(self.repo.generate(internal))
        self.assert_ok(self.repo.generate(unrelated))
        for row in ("qf01-classifier", "qf01-internal"):
            self.assert_ok(self.repo.receipt(row, self.repo.result("canbusreg", "row", self.repo.merged), self.repo.dest, "canbusreg"))
            self.assert_ok(self.repo.receipt(row, self.repo.result("canbusreg", "whole-session", self.repo.integrated), self.repo.dest, "canbusreg"))
        self.assert_ok(self.repo.receipt("qf01-classifier", self.repo.result("ebusgo", "row", self.repo.merged), self.repo.dest, "ebusgo"))
        self.assert_ok(self.repo.receipt(
            "qf01-classifier",
            self.repo.result("ebusgo", "whole-session", self.repo.integrated),
            self.repo.dest,
            "ebusgo",
        ))
        self.assert_ok(self.repo.receipt("qf01-unrelated", self.repo.result("ebusgo", "row", self.repo.merged), self.repo.dest, "ebusgo"))
        self.assert_ok(self.repo.receipt(
            "qf01-unrelated",
            self.repo.result("ebusgo", "whole-session", self.repo.integrated),
            self.repo.dest,
            "ebusgo",
        ))
        standalone = self.repo.result(
            "ebusgo", "standalone-classifier", self.repo.integrated, compared=list(SURFACES),
        )
        self.assert_ok(self.repo.receipt("qf01-unrelated", standalone, self.repo.dest, "ebusgo"))
        body = {
            "row": "GG07",
            "donor_sha": self.repo.sha,
            "ledger_commit": self.repo.sha,
            "manifests": [
                str(self.repo.manifest_path("qf01-classifier")),
                str(self.repo.manifest_path("qf01-internal")),
                str(self.repo.manifest_path("qf01-unrelated")),
            ],
            "grants": [],
            "reserves": [],
            "live_inputs": [],
        }
        list_path = self.repo.root / "acceptance" / "manifests" / "GG07.lst"
        record_path = self.repo.root / "acceptance" / "manifests" / "GG07.json"
        before_list = list_path.read_bytes() if list_path.exists() else None
        before_record = record_path.read_bytes() if record_path.exists() else None

        def unchanged() -> None:
            after_list = list_path.read_bytes() if list_path.exists() else None
            after_record = record_path.read_bytes() if record_path.exists() else None
            self.assertEqual(after_list, before_list)
            self.assertEqual(after_record, before_record)

        try:
            self.assert_fail(self.repo.deletion(body), "missing-receipt: standalone-classifier")
            unchanged()
            self.assert_ok(self.repo.receipt(
                "qf01-classifier",
                self.repo.result("ebusgo", "standalone-classifier", self.repo.integrated, compared=list(SURFACES)),
                self.repo.dest,
                "ebusgo",
            ))
            self.assert_fail(self.repo.deletion(body), "missing-receipt: standalone-classifier")
            unchanged()
            other_dest = self.repo.private_dest()
            (other_dest / "REV-other.txt").write_text("other\n", encoding="utf-8")
            git(other_dest, "add", "-A")
            git(other_dest, "commit", "-m", "other")
            other = git_out(other_dest, "rev-parse", "HEAD")
            self.assertNotEqual(other, self.repo.merged)
            self.assertNotEqual(other, self.repo.integrated)
            self.assert_ok(self.repo.receipt(
                "qf01-classifier",
                self.repo.result("canbusreg", "standalone-classifier", other, compared=list(SURFACES)),
                other_dest,
                "canbusreg",
            ))
            self.assert_fail(self.repo.deletion(body), "missing-receipt: standalone-classifier")
            unchanged()
            self.assert_ok(self.repo.receipt(
                "qf01-unrelated",
                self.repo.result("canbusreg", "standalone-classifier", self.repo.integrated, compared=list(SURFACES)),
                self.repo.dest,
                "canbusreg",
            ))
            self.assert_fail(self.repo.deletion(body), "missing-receipt: standalone-classifier")
            unchanged()
            self.assert_ok(self.repo.receipt(
                "qf01-classifier",
                self.repo.result("canbusreg", "standalone-classifier", self.repo.integrated, compared=list(SURFACES)),
                self.repo.dest,
                "canbusreg",
            ))
            self.assert_ok(self.repo.deletion(body))
            text = list_path.read_text(encoding="utf-8")
            self.assertEqual(
                text,
                "cmd/growatt-can-classify/main.go\ninternal/growattcanclassify/classify.go\n",
            )
            self.assertNotIn("*", text)
            self.assertNotIn("cmd/gateway/stub.go", text)
            self.assertNotIn("engine/note.go", text)
        finally:
            if before_list is None:
                list_path.unlink(missing_ok=True)
            else:
                list_path.write_bytes(before_list)
            if before_record is None:
                record_path.unlink(missing_ok=True)
            else:
                record_path.write_bytes(before_record)

    def test_unsupported_mapping_kind_fails_generation_and_validation(self) -> None:
        meas_sig = self.repo.sig["measurement_rows.go"]
        meas_ops = fill(meas_sig, MEAS)
        selectors = selector_map(meas_sig, MEAS)
        typo = self.repo.base(
            "batch-misspelled-kind",
            mapping_rows=[self.repo.pattern(
                "meas-typo", "specfication", ["in-case"], "in-assert", meas_sig,
                EXEMPLARS["measurement_rows.go"], meas_ops,
            )],
            expectations=[self.repo.expectation(
                "in-case", "specification",
                [self.repo.bound("meas-typo", "in-assert", "TestEcho")],
                selectors,
                [],
            )],
        )
        self.assert_fail(self.repo.generate(typo), "unsupported-kind: specfication")
        self.assert_absent("batch-misspelled-kind")
        held = self.repo.base(
            "batch-kind-hold",
            mapping_rows=[self.repo.pattern(
                "meas-held", "specification", ["in-case"], "in-assert", meas_sig,
                EXEMPLARS["measurement_rows.go"], meas_ops,
            )],
            expectations=[self.repo.expectation(
                "in-case", "specification",
                [self.repo.bound("meas-held", "in-assert", "TestEcho")],
                selectors,
                [self.repo.ref("specification", "vec/meas.json")],
            )],
        )
        self.assert_ok(self.repo.generate(held))
        path = self.repo.manifest_path("batch-kind-hold")
        manifest = json.loads(path.read_text(encoding="utf-8"))
        self.assertEqual(manifest["patterns"][0]["kind"], "specification")
        manifest["patterns"][0]["kind"] = "specfication"
        manifest["expectations"][0]["references"] = []
        path.write_text(json.dumps(manifest), encoding="utf-8")
        mutated = path.read_bytes()
        self.assert_fail(self.repo.check("batch-kind-hold"), "unsupported-kind: specfication")
        compared = self.repo.compare("batch-kind-hold", self.repo.dest)
        self.assert_fail(compared, "unsupported-kind: specfication")
        self.assertNotIn("compare: ok", compared.stdout)
        self.assertEqual(path.read_bytes(), mutated)

    def test_gg10_retirement_evidence(self) -> None:
        groups = {
            "gg10-gateway": [
                self.repo.move("cmd/gateway/capture.go", "engine/capture.go"),
                self.repo.move("cmd/gateway/lock.go", "engine/lock.go"),
                self.repo.move("cmd/gateway/stub.go", "engine/stub.go"),
                self.repo.move("cmd/gateway/leaf_promotion_live_source.go", "engine/leaf_promotion_live_source.go"),
            ],
            "gg10-relay": [self.repo.move("internal/eebusoutput/binding.go", "engine/binding.go")],
            "gg10-registry": [self.repo.move("internal/promotion/registry.go", "engine/registry.go")],
        }
        for row, moves in groups.items():
            self.assert_ok(self.repo.generate(self.repo.base(row, moves=moves)))
            self.assert_ok(self.repo.receipt(row, self.repo.result("ebusgo", "row", self.repo.merged), self.repo.dest, "ebusgo"))
            self.assert_ok(self.repo.receipt(row, self.repo.result("ebusgo", "whole-session", self.repo.integrated), self.repo.dest, "ebusgo"))
        evidence = {
            "r2_002": True,
            "r2_057": True,
            "qq08_offline_validator": {"revision": self.repo.sha, "result": "pass"},
            "pinned_offline_capture_comparison": {"revision": self.repo.sha, "result": "equal"},
            "caller_inventory": {"revision": self.repo.sha, "result": "inventoried"},
            "live_inputs": [{"id": "live-1", "disposition": "retire", "closure": "capture-only", "source_revision": self.repo.sha}],
            "relay": {"production_callers": "absent", "testm40_outcome": "pass", "revision": self.repo.sha},
            "shared_paths": [
                {"path": "cmd/gateway/leaf_promotion_live_source.go", "ordinary_receipts": True, "offline_retirement": True},
                {"path": "internal/promotion/registry.go", "ordinary_receipts": True, "offline_retirement": True},
            ],
        }
        body = {
            "row": "GG10",
            "donor_sha": self.repo.sha,
            "ledger_commit": self.repo.sha,
            "manifests": [str(self.repo.manifest_path(row)) for row in groups],
            "grants": [],
            "reserves": [],
            "live_inputs": ["live-1", "live-2"],
            "retirement_evidence": evidence,
        }
        self.assert_fail(self.repo.deletion(body), "uncovered-live-input: live-2")
        self.assertFalse((self.repo.root / "acceptance" / "manifests" / "GG10.lst").exists())
        missing = json.loads(json.dumps(body))
        missing["live_inputs"] = ["live-1"]
        missing["retirement_evidence"]["r2_002"] = False
        self.assert_fail(self.repo.deletion(missing), "missing-retirement-evidence")
        self.assertFalse((self.repo.root / "acceptance" / "manifests" / "GG10.lst").exists())
        uncovered = json.loads(json.dumps(body))
        uncovered["live_inputs"] = ["live-1"]
        uncovered["retirement_evidence"]["shared_paths"] = []
        self.assert_fail(self.repo.deletion(uncovered), "missing-retirement-evidence: cmd/gateway/leaf_promotion_live_source.go")
        sealed = json.loads(json.dumps(body))
        sealed["live_inputs"] = ["live-1"]
        self.assert_ok(self.repo.deletion(sealed))
        text = (self.repo.root / "acceptance" / "manifests" / "GG10.lst").read_text(encoding="utf-8")
        for path in (
            "cmd/gateway/capture.go",
            "cmd/gateway/lock.go",
            "cmd/gateway/stub.go",
            "cmd/gateway/leaf_promotion_live_source.go",
            "internal/eebusoutput/binding.go",
            "internal/promotion/registry.go",
        ):
            self.assertIn(path + "\n", text)
        self.assertEqual(text.splitlines(), sorted(set(text.splitlines())))

    def test_gg11_reserves_five_fixture_paths(self) -> None:
        reserves = [f"{GG11_DIR}/feed-{name}.json" for name in ("a", "b", "c", "d", "e")]
        body = {
            "row": "GG11",
            "donor_sha": self.repo.sha,
            "ledger_commit": self.repo.sha,
            "manifests": [],
            "grants": [
                {"kind": "owned", "path": "matter/"},
                {"kind": "owned", "path": "cmd/gateway/matter_*.go"},
                {"kind": "shared", "path": GG11_DIR},
            ],
            "reserves": reserves[:4],
            "live_inputs": [],
        }
        self.assert_fail(self.repo.deletion(body), "gg11-fixtures")
        self.assertFalse((self.repo.root / "acceptance" / "manifests" / "GG11.lst").exists())
        body["reserves"] = reserves
        self.assert_ok(self.repo.deletion(body))
        text = (self.repo.root / "acceptance" / "manifests" / "GG11.lst").read_text(encoding="utf-8")
        for path in reserves:
            self.assertIn(path + "\n", text)
        self.assertIn("matter/composer.go\n", text)
        self.assertIn("cmd/gateway/matter_feed.go\n", text)
        self.assertIn("cmd/gateway/matter_old.go\n", text)
        self.assertNotIn("*", text)
        self.assertTrue(text.endswith("\n"))
        self.assertEqual(text.splitlines(), sorted(text.splitlines()))

    def test_ledger_absent(self) -> None:
        empty = self.repo.root.parent / "empty-gateway"
        empty.mkdir()
        (empty / "README").write_text("synthetic\n", encoding="utf-8")
        git(empty, "init", "-b", "main")
        git(empty, "add", "-A")
        git(empty, "commit", "-m", "empty")
        sha = git_out(empty, "rev-parse", "HEAD")
        completed = self.repo.deletion({
            "row": "GG13",
            "donor_sha": sha,
            "ledger_commit": sha,
            "manifests": [],
            "grants": [],
            "reserves": [],
            "live_inputs": [],
        }, gateway=empty)
        self.assert_fail(completed, "ledger-absent: tools/boundary")

    def test_stale_exemplar_path_does_not_borrow_another_path(self) -> None:
        side = self.repo.root.parent / "exemplar-side"
        side.mkdir()
        git(side, "init", "-b", "main")
        original = (TESTDATA / "exemplar" / "measurement_rows.go").read_text(encoding="utf-8")
        good = side / "driver" / "examples" / "peer" / "measurement_rows.go"
        good.parent.mkdir(parents=True)
        good.write_text(original, encoding="utf-8")
        git(side, "add", "-A")
        git(side, "commit", "-m", "good")
        git(side, "branch", "good")
        good.write_text(original.replace('"inverse":"none"', '"inverse":"stale"'), encoding="utf-8")
        other = side / "driver" / "examples" / "peer" / "other_rows.go"
        other.write_text(original, encoding="utf-8")
        git(side, "add", "-A")
        git(side, "commit", "-m", "stale")
        git(side, "branch", "stale")
        good_sha = git_out(side, "rev-parse", "refs/heads/good")
        stale_sha = git_out(side, "rev-parse", "refs/heads/stale")
        git(self.repo.root, "fetch", str(side), "refs/heads/good:refs/exemplar/good", "refs/heads/stale:refs/exemplar/stale")
        self.assertEqual(git_out(self.repo.root, "rev-parse", "HEAD"), self.repo.sha)
        meas_sig = self.repo.sig["measurement_rows.go"]
        spec = self.repo.base(
            "batch-stale",
            mapping_rows=[self.repo.pattern(
                "meas-row", "specification", ["in-case"], "in-assert", meas_sig,
                "driver/examples/peer/measurement_rows.go", fill(meas_sig, MEAS), revision=good_sha,
            )],
            expectations=[self.repo.expectation(
                "in-case", "specification",
                [self.repo.bound("meas-row", "in-assert", "TestEcho")],
                selector_map(meas_sig, MEAS),
                [self.repo.ref("specification", "vec/meas.json")],
            )],
        )
        self.assert_ok(self.repo.generate(spec))
        self.assert_ok(self.repo.check("batch-stale"))
        edited = self.repo.root / "acceptance" / "manifests" / "stale-edited.json"
        shutil.copy(self.repo.manifest_path("batch-stale"), edited)
        body = json.loads(edited.read_text(encoding="utf-8"))
        body["patterns"][0]["exemplar"]["revision"] = stale_sha
        edited.write_text(json.dumps(body), encoding="utf-8")
        other_blob = git_out(self.repo.root, "show", f"{stale_sha}:driver/examples/peer/other_rows.go")
        self.assertIn('"inverse":"none"', other_blob)
        self.assert_fail(self.repo.check("batch-stale", manifest=edited), "signature-mismatch row: meas-row")
        bare = self.repo.root.parent / "donor-bare"
        git(self.repo.root.parent, "clone", "--depth", "1", "--no-local", str(self.repo.root), str(bare))
        probe = git(bare, "cat-file", "-e", f"{good_sha}^{{commit}}", check=False)
        self.assertNotEqual(probe.returncode, 0, probe.stderr)
        listed = bare / "acceptance" / "manifests"
        listed.mkdir(parents=True, exist_ok=True)
        shutil.copy(self.repo.manifest_path("batch-stale"), listed / "batch-stale.json")
        for path in (self.repo.root / "acceptance" / "manifests").glob("batch-stale.*"):
            if path.suffix == ".json":
                continue
            shutil.copy(path, listed / path.name)
        completed = subprocess.run(
            [sys.executable, str(bare / "acceptance" / "tools" / "manifest" / "main.py"), "check", "--manifest", str(bare / "acceptance" / "manifests" / "batch-stale.json"), "--donor", str(bare)],
            env=tool_env(),
            text=True,
            capture_output=True,
        )
        self.assert_fail(completed, "unavailable:", "driver/examples/peer/measurement_rows.go")

    def test_shallow_reference_exemplar_and_candidate(self) -> None:
        parent = git_out(ROOT, "rev-parse", "HEAD~1")
        blob = git(ROOT, "cat-file", "-e", f"{parent}:acceptance/oracle/references.json", check=False)
        self.assertEqual(blob.returncode, 0, "pinned oracle file is not in the parent commit")
        shallow = self.repo.root.parent / "shallow-tool"
        git(self.repo.root.parent, "clone", "--depth", "1", "--no-local", str(ROOT), str(shallow))
        copy_tool(shallow)
        absent = git(shallow, "cat-file", "-e", f"{parent}^{{commit}}", check=False)
        self.assertNotEqual(absent.returncode, 0)
        head = git_out(shallow, "rev-parse", "HEAD")
        spec = {
            "row": "shallow-ref",
            "donor_repository": "docs-semantic",
            "donor_sha": head,
            "moves": [],
            "new_files": [],
            "shared": [],
            "specimens": [],
            "assertions": [],
            "mapping_rows": [],
            "expectations": [{
                "case": "oracle-case",
                "kind": "specification",
                "rows": [],
                "selectors": {},
                "inputs": INPUTS,
                "references": [{
                    "role": "specification",
                    "repository": "docs-semantic",
                    "revision": parent,
                    "path": "acceptance/oracle/references.json",
                }],
            }],
            "expected_differences": [],
        }
        main = shallow / "acceptance" / "tools" / "manifest" / "main.py"
        spec_path = shallow / "specs" / "shallow-ref.json"
        spec_path.parent.mkdir(parents=True, exist_ok=True)
        spec_path.write_text(json.dumps(spec), encoding="utf-8")
        missing = subprocess.run(
            [sys.executable, str(main), "generate", "--input", str(spec_path), "--donor", str(shallow)],
            env=tool_env(), text=True, capture_output=True,
        )
        self.assert_fail(missing, "unavailable:")
        self.assertFalse((shallow / "acceptance" / "manifests" / "shallow-ref.json").exists())
        git(shallow, "fetch", "--deepen", "1")
        present = git(shallow, "cat-file", "-e", f"{parent}^{{commit}}", check=False)
        self.assertEqual(present.returncode, 0, present.stderr)
        generated = subprocess.run(
            [sys.executable, str(main), "generate", "--input", str(spec_path), "--donor", str(shallow)],
            env=tool_env(), text=True, capture_output=True,
        )
        self.assert_ok(generated)
        checked = subprocess.run(
            [sys.executable, str(main), "check", "--manifest", str(shallow / "acceptance" / "manifests" / "shallow-ref.json"), "--donor", str(shallow)],
            env=tool_env(), text=True, capture_output=True,
        )
        self.assert_ok(checked)
        compared = subprocess.run(
            [sys.executable, str(main), "compare", "--manifest", str(shallow / "acceptance" / "manifests" / "shallow-ref.json"), "--destination", str(self.repo.dest)],
            env=tool_env(), text=True, capture_output=True,
        )
        self.assert_ok(compared)
        withheld = self.repo.root.parent / "shallow-withheld"
        git(self.repo.root.parent, "clone", "--depth", "1", "--no-local", str(ROOT), str(withheld))
        copy_tool(withheld)
        for path in (shallow / "acceptance" / "manifests").glob("shallow-ref.*"):
            shutil.copy(path, withheld / "acceptance" / "manifests" / path.name)
        withheld_main = withheld / "acceptance" / "tools" / "manifest" / "main.py"
        for command in ("check", "compare"):
            args = [sys.executable, str(withheld_main), command, "--manifest", str(withheld / "acceptance" / "manifests" / "shallow-ref.json")]
            if command == "check":
                args.extend(["--donor", str(withheld)])
            else:
                args.extend(["--destination", str(self.repo.dest)])
            completed = subprocess.run(args, env=tool_env(), text=True, capture_output=True)
            self.assert_fail(completed, "unavailable:")
            self.assertNotIn("check: ok", completed.stdout)
            self.assertNotIn("compare: ok", completed.stdout)
        opev_sig = self.repo.sig["opev_rows.go"]
        side = self.repo.root.parent / "candidate-side"
        side.mkdir()
        git(side, "init", "-b", "main")
        candidate = {
            "rows": {
                "phase-row": {
                    "signature": opev_sig,
                    "operands": fill(opev_sig, OPEV, OPEV_EXTRA),
                }
            }
        }
        (side / "candidate.json").write_text(json.dumps(candidate, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        exemplar_copy = side / EXEMPLARS["opev_rows.go"]
        exemplar_copy.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy(TESTDATA / "exemplar" / "opev_rows.go", exemplar_copy)
        git(side, "add", "-A")
        git(side, "commit", "-m", "phase-a")
        git(side, "branch", "good")
        bad_ops = fill(opev_sig, OPEV, OPEV_EXTRA)
        bad_ops["phase"] = "b"
        candidate["rows"]["phase-row"]["operands"] = bad_ops
        (side / "candidate.json").write_text(json.dumps(candidate, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        git(side, "add", "-A")
        git(side, "commit", "-m", "phase-b")
        git(side, "branch", "phaseb")
        good_sha = git_out(side, "rev-parse", "refs/heads/good")
        bad_sha = git_out(side, "rev-parse", "refs/heads/phaseb")
        self.assertNotEqual(good_sha, head)
        git(shallow, "fetch", str(side), "refs/heads/good:refs/candidate/good", "refs/heads/phaseb:refs/candidate/phaseb")
        git(self.repo.root, "fetch", str(side), "refs/heads/good:refs/exemplar/opev-good")
        self.assertEqual(git_out(self.repo.root, "rev-parse", "HEAD"), self.repo.sha)
        self.assertEqual(git_out(shallow, "rev-parse", "HEAD"), head)
        exemplar_side = self.repo.root.parent / "exemplar-remote"
        git(self.repo.root.parent, "clone", "--depth", "1", "--no-local", str(self.repo.root), str(exemplar_side))
        git(self.repo.root, "fetch", str(exemplar_side), "refs/heads/main:refs/remote/exemplar")
        pattern_spec = {
            "row": "batch-candidate",
            "donor_repository": "gateway",
            "donor_sha": self.repo.sha,
            "moves": [],
            "new_files": [],
            "shared": [],
            "specimens": [],
            "assertions": [],
            "mapping_rows": [{
                "row": "opev-cmd",
                "kind": "specification",
                "cases": ["opev-case"],
                "assertion": "opev-assert",
                "old_symbol": "",
                "bom_entry": "",
                "signature": opev_sig,
                "exemplar": {
                    "repository": "eebusreg",
                    "path": EXEMPLARS["opev_rows.go"],
                    "revision": good_sha,
                },
                "candidate": {
                    "form": "reference",
                    "repository": "eebusreg",
                    "revision": good_sha,
                    "path": "candidate.json",
                    "row_key": "phase-row",
                },
            }],
            "expectations": [{
                "case": "opev-case",
                "kind": "specification",
                "rows": [{"row": "opev-cmd", "assertion": "opev-assert", "destination": {"repository": "ebusgo", "path": "dest/echo_test.go", "test": "TestEcho"}}],
                "selectors": selector_map(opev_sig, OPEV),
                "inputs": INPUTS,
                "references": [{
                    "role": "specification",
                    "repository": "docs-semantic",
                    "revision": head,
                    "path": "acceptance/oracle/references.json",
                }],
            }],
            "expected_differences": [],
        }
        pattern_path = shallow / "specs" / "batch-candidate.json"
        pattern_path.write_text(json.dumps(pattern_spec), encoding="utf-8")
        made = subprocess.run(
            [sys.executable, str(main), "generate", "--input", str(pattern_path), "--donor", str(self.repo.root)],
            env=tool_env(), text=True, capture_output=True,
        )
        self.assert_ok(made)
        checked = subprocess.run(
            [sys.executable, str(main), "check", "--manifest", str(shallow / "acceptance" / "manifests" / "batch-candidate.json"), "--donor", str(self.repo.root)],
            env=tool_env(), text=True, capture_output=True,
        )
        self.assert_ok(checked)
        donor_bare = self.repo.root.parent / "donor-no-exemplar"
        git(self.repo.root.parent, "clone", "--depth", "1", "--no-local", str(exemplar_side), str(donor_bare))
        no_exemplar = subprocess.run(
            [sys.executable, str(main), "check", "--manifest", str(shallow / "acceptance" / "manifests" / "batch-candidate.json"), "--donor", str(donor_bare)],
            env=tool_env(), text=True, capture_output=True,
        )
        self.assert_fail(no_exemplar, "unavailable:", EXEMPLARS["opev_rows.go"])
        mismatched = shallow / "acceptance" / "manifests" / "candidate-mismatch.json"
        shutil.copy(shallow / "acceptance" / "manifests" / "batch-candidate.json", mismatched)
        mismatch_body = json.loads(mismatched.read_text(encoding="utf-8"))
        mismatch_body["patterns"][0]["signature"] = {"family": "spine", "inverse": "other-pattern", "selector_fields": ["phase"]}
        mismatched.write_text(json.dumps(mismatch_body), encoding="utf-8")
        mismatch_run = subprocess.run(
            [sys.executable, str(main), "check", "--manifest", str(mismatched), "--donor", str(self.repo.root)],
            env=tool_env(), text=True, capture_output=True,
        )
        self.assert_fail(mismatch_run, "signature-mismatch row: opev-cmd")
        only_oracle = self.repo.root.parent / "shallow-no-candidate"
        git(self.repo.root.parent, "clone", "--depth", "1", "--no-local", str(ROOT), str(only_oracle))
        copy_tool(only_oracle)
        for path in (shallow / "acceptance" / "manifests").glob("batch-candidate.*"):
            shutil.copy(path, only_oracle / "acceptance" / "manifests" / path.name)
        only_main = only_oracle / "acceptance" / "tools" / "manifest" / "main.py"
        withheld_candidate = subprocess.run(
            [sys.executable, str(only_main), "check", "--manifest", str(only_oracle / "acceptance" / "manifests" / "batch-candidate.json"), "--donor", str(self.repo.root)],
            env=tool_env(), text=True, capture_output=True,
        )
        self.assert_fail(withheld_candidate, "candidate-reference: eebusreg candidate.json phase-row")
        bad_blob = subprocess.check_output(["git", "-C", str(side), "show", f"{bad_sha}:candidate.json"])
        wrong_phase = json.loads((shallow / "acceptance" / "manifests" / "batch-candidate.json").read_text(encoding="utf-8"))
        wrong_phase["patterns"][0]["candidate"]["revision"] = bad_sha
        wrong_phase["patterns"][0]["candidate"]["operands"] = bad_ops
        reference = wrong_phase["patterns"][0]["candidate"]["reference"]
        reference["revision"] = bad_sha
        reference["blob_sha256"] = hashlib.sha256(bad_blob).hexdigest()
        reference["projection"] = json.loads(bad_blob.decode())
        phase_path = shallow / "acceptance" / "manifests" / "candidate-phase.json"
        phase_path.write_text(json.dumps(wrong_phase), encoding="utf-8")
        phase_run = subprocess.run(
            [sys.executable, str(main), "check", "--manifest", str(phase_path), "--donor", str(self.repo.root)],
            env=tool_env(), text=True, capture_output=True,
        )
        self.assert_fail(phase_run, "selector-mismatch row: opev-cmd", "field: phase")

    def _gg13_snapshot(self) -> tuple[bytes | None, bytes | None]:
        directory = self.repo.root / "acceptance" / "manifests"
        listed = directory / "GG13.lst"
        recorded = directory / "GG13.json"
        return (
            listed.read_bytes() if listed.exists() else None,
            recorded.read_bytes() if recorded.exists() else None,
        )

    def _restore_gg13(self, snapshot: tuple[bytes | None, bytes | None]) -> None:
        directory = self.repo.root / "acceptance" / "manifests"
        for name, payload in (("GG13.lst", snapshot[0]), ("GG13.json", snapshot[1])):
            path = directory / name
            if payload is None:
                if path.exists():
                    path.unlink()
            else:
                path.write_bytes(payload)

    def test_deletion_binds_the_requested_donor(self) -> None:
        spec = self.repo.base(
            "donor-bind",
            moves=[self.repo.move("closure/closed/moved.go", "engine/moved.go")],
        )
        self.assert_ok(self.repo.generate(spec))
        self.assert_ok(self.repo.receipt(
            "donor-bind", self.repo.result("ebusgo", "row", self.repo.merged), self.repo.dest, "ebusgo",
        ))
        self.assert_ok(self.repo.receipt(
            "donor-bind",
            self.repo.result("ebusgo", "whole-session", self.repo.integrated),
            self.repo.dest,
            "ebusgo",
        ))
        manifest_path = self.repo.manifest_path("donor-bind")
        clone = self.repo.root.parent / "donor-moved"
        git(self.repo.root.parent, "clone", str(self.repo.root), str(clone))
        moved = clone / "closure" / "closed" / "moved.go"
        moved.write_text("package sample\n\nfunc Moved() int { return 2 }\n", encoding="utf-8")
        git(clone, "add", "-A")
        git(clone, "commit", "-m", "donor file changed")
        new_sha = git_out(clone, "rev-parse", "HEAD")
        self.assertNotEqual(new_sha, self.repo.sha)
        base = {
            "row": "GG13",
            "donor_sha": self.repo.sha,
            "ledger_commit": self.repo.sha,
            "manifests": [str(manifest_path)],
            "grants": [],
            "reserves": [],
            "live_inputs": [],
        }
        snapshot = self._gg13_snapshot()
        changed = dict(base)
        changed["donor_sha"] = new_sha
        changed["ledger_commit"] = new_sha
        self.assert_fail(
            self.repo.deletion(changed, gateway=clone),
            "missing-receipt: closure/closed/moved.go",
        )
        self.assertEqual(self._gg13_snapshot(), snapshot)
        other_repository = dict(base)
        other_repository["donor_repository"] = "elsewhere"
        self.assert_fail(
            self.repo.deletion(other_repository),
            "missing-receipt: closure/closed/moved.go",
        )
        self.assertEqual(self._gg13_snapshot(), snapshot)
        edited = json.loads(manifest_path.read_text(encoding="utf-8"))
        edited["donor"]["repository"] = "elsewhere"
        edited_path = self.repo.root / "acceptance" / "manifests" / "donor-bind-elsewhere.json"
        edited_path.write_text(json.dumps(edited), encoding="utf-8")
        renamed = dict(base)
        renamed["manifests"] = [str(edited_path)]
        self.assert_fail(
            self.repo.deletion(renamed),
            "missing-receipt: closure/closed/moved.go",
        )
        self.assertEqual(self._gg13_snapshot(), snapshot)
        self.assert_ok(self.repo.deletion(base))
        recorded = json.loads((self.repo.root / "acceptance" / "manifests" / "GG13.json").read_text(encoding="utf-8"))
        self.assertEqual(recorded["donor_sha"], self.repo.sha)
        self.assertIn(b"closure/closed/moved.go\n", (self.repo.root / "acceptance" / "manifests" / "GG13.lst").read_bytes())
        self._restore_gg13(snapshot)

    def test_approved_vector_must_match_its_reference(self) -> None:
        spec = self.repo.base(
            "status-recheck",
            moves=[self.repo.move("closure/closed/moved.go", "engine/moved.go")],
            expected_differences=[self.repo.difference("vec/diff-status.json")],
        )
        self.assert_ok(self.repo.generate(spec))
        path = self.repo.manifest_path("status-recheck")
        original = path.read_bytes()
        body = json.loads(original)
        self.assertEqual(body["expected_differences"][0]["new"], "1")
        self.assertEqual(body["expected_differences"][0]["reference"]["projection"]["new"], "1")
        body["expected_differences"][0]["new"] = "2"
        path.write_text(json.dumps(body), encoding="utf-8")
        try:
            self.assert_fail(self.repo.check("status-recheck"), "mutated: docs-semantic:vec/diff-status.json")
            widened = self.repo.result(
                "ebusgo", "row", self.repo.merged, old_status=0, new_status=2,
                differences=[{
                    "case": "*",
                    "field": "execution_status",
                    "old_present": True,
                    "old": "0",
                    "new": "2",
                }],
            )
            before = path.read_bytes()
            self.assert_fail(
                self.repo.receipt("status-recheck", widened, self.repo.dest, "ebusgo"),
                "mutated: docs-semantic:vec/diff-status.json",
            )
            self.assertEqual(path.read_bytes(), before)
            compared = self.repo.compare("status-recheck", self.repo.dest)
            self.assert_fail(compared, "mutated: docs-semantic:vec/diff-status.json")
            self.assertNotIn("compare: ok", compared.stdout)
        finally:
            path.write_bytes(original)
        approved = self.repo.result(
            "ebusgo", "row", self.repo.merged, old_status=0, new_status=1,
            differences=[{
                "case": "*",
                "field": "execution_status",
                "old_present": True,
                "old": "0",
                "new": "1",
            }],
        )
        self.assert_ok(self.repo.receipt("status-recheck", approved, self.repo.dest, "ebusgo"))
        self.assertEqual(self.repo.manifest("status-recheck")["receipts"][0]["new_status"], 1)

    def test_repeated_output_fields_stay_visible(self) -> None:
        spec = self.repo.base(
            "repeat-fields",
            moves=[self.repo.move("closure/closed/moved.go", "engine/moved.go")],
            expected_differences=[self.repo.difference("vec/diff-status.json")],
        )
        self.assert_ok(self.repo.generate(spec))
        path = self.repo.manifest_path("repeat-fields")
        original = path.read_bytes()
        status = {
            "case": "*",
            "field": "execution_status",
            "old_present": True,
            "old": "0",
            "new": "1",
        }
        hidden = self.repo.result(
            "ebusgo", "row", self.repo.merged, old_status=0, new_status=1, differences=[status],
        )
        hidden["old_output"] = "reading=230\nreading=230\nexecution_status=0\n"
        hidden["new_output"] = "reading=999\nreading=230\nexecution_status=1\n"
        self.assert_fail(
            self.repo.receipt("repeat-fields", hidden, self.repo.dest, "ebusgo"),
            "unapproved-difference: reading",
        )
        self.assertEqual(path.read_bytes(), original)
        snapshot = self._gg13_snapshot()
        planted = json.loads(original)

        def stored(kind: str, commit: str) -> dict:
            return {
                "repository": "ebusgo",
                "kind": kind,
                "donor_sha": self.repo.sha,
                "destination_commit": commit,
                "old_status": 0,
                "new_status": 1,
                "old_output": hidden["old_output"],
                "new_output": hidden["new_output"],
                "differences": [status],
                "compared": [],
                "outcome": "approved-difference",
            }

        planted["receipts"] = [
            stored("row", self.repo.merged),
            stored("whole-session", self.repo.integrated),
        ]
        planted_path = self.repo.root / "acceptance" / "manifests" / "repeat-planted.json"
        planted_path.write_text(json.dumps(planted), encoding="utf-8")
        deletion = {
            "row": "GG13",
            "donor_sha": self.repo.sha,
            "ledger_commit": self.repo.sha,
            "manifests": [str(planted_path)],
            "grants": [],
            "reserves": [],
            "live_inputs": [],
        }
        self.assert_fail(self.repo.deletion(deletion), "missing-receipt: closure/closed/moved.go")
        self.assertEqual(self._gg13_snapshot(), snapshot)
        clean = self.repo.result(
            "ebusgo", "row", self.repo.merged, old_status=0, new_status=1, differences=[status],
        )
        clean["old_output"] = "reading=230\nreading=230\nexecution_status=0\n"
        clean["new_output"] = "reading=230\nreading=230\nexecution_status=1\n"
        self.assert_ok(self.repo.receipt("repeat-fields", clean, self.repo.dest, "ebusgo"))
        self.assertEqual(self.repo.manifest("repeat-fields")["receipts"][0]["outcome"], "approved-difference")

    def test_status_approval_stays_inside_its_case(self) -> None:
        status_difference = {
            "case": "case-A",
            "field": "execution_status",
            "old_present": True,
            "old": "0",
            "new": "1",
        }
        spec = self.repo.base(
            "status-scope",
            moves=[self.repo.move("closure/closed/moved.go", "engine/moved.go")],
            expected_differences=[self.repo.difference("vec/diff-status-case-a.json")],
        )
        self.assert_ok(self.repo.generate(spec))
        path = self.repo.manifest_path("status-scope")
        original = path.read_bytes()
        crossed = self.repo.result(
            "ebusgo", "row", self.repo.merged, old_status=0, new_status=1,
            differences=[status_difference],
        )
        crossed["case"] = "case-B"
        self.assert_fail(
            self.repo.receipt("status-scope", crossed, self.repo.dest, "ebusgo"),
            "unapproved-difference: execution_status",
        )
        self.assertEqual(path.read_bytes(), original)
        same = self.repo.result(
            "ebusgo", "row", self.repo.merged, old_status=0, new_status=1,
            differences=[status_difference],
        )
        same["case"] = "case-A"
        self.assert_ok(self.repo.receipt("status-scope", same, self.repo.dest, "ebusgo"))
        self.assertEqual(self.repo.manifest("status-scope")["receipts"][0]["case"], "case-A")
        path.write_bytes(original)
        wildcard = self.repo.base(
            "status-wildcard-scope",
            moves=[self.repo.move("closure/closed/moved.go", "engine/moved.go")],
            expected_differences=[self.repo.difference("vec/diff-status.json")],
        )
        self.assert_ok(self.repo.generate(wildcard))
        global_result = self.repo.result(
            "ebusgo", "row", self.repo.merged, old_status=0, new_status=1,
            differences=[{"case": "*", "field": "execution_status", "old_present": True, "old": "0", "new": "1"}],
        )
        global_result["case"] = "case-B"
        self.assert_ok(self.repo.receipt("status-wildcard-scope", global_result, self.repo.dest, "ebusgo"))
        self.assertEqual(self.repo.manifest("status-wildcard-scope")["receipts"][0]["case"], "case-B")
        planted = json.loads(original)
        planted["receipts"] = []
        for kind, commit in (("row", self.repo.merged), ("whole-session", self.repo.integrated)):
            planted["receipts"].append({
                "repository": "ebusgo",
                "kind": kind,
                "case": "case-B",
                "donor_sha": self.repo.sha,
                "destination_commit": commit,
                "old_status": 0,
                "new_status": 1,
                "old_output": "same",
                "new_output": "same",
                "differences": [status_difference],
                "compared": [],
                "outcome": "approved-difference",
            })
        planted_path = self.repo.root / "acceptance" / "manifests" / "status-scope-planted.json"
        planted_path.write_text(json.dumps(planted), encoding="utf-8")
        deletion = {
            "row": "GG13",
            "donor_sha": self.repo.sha,
            "ledger_commit": self.repo.sha,
            "manifests": [str(planted_path)],
            "grants": [],
            "reserves": [],
            "live_inputs": [],
        }
        snapshot = self._gg13_snapshot()
        self.assert_fail(self.repo.deletion(deletion), "missing-receipt: closure/closed/moved.go")
        self.assertEqual(self._gg13_snapshot(), snapshot)

    def test_output_approval_stays_inside_its_case(self) -> None:
        northbound = {
            "case": "north",
            "field": "northbound",
            "old_present": False,
            "old": None,
            "new": "present",
        }
        spec = self.repo.base(
            "output-scope",
            moves=[self.repo.move("closure/closed/moved.go", "engine/moved.go")],
            expected_differences=[self.repo.difference("vec/diff-north.json")],
        )
        self.assert_ok(self.repo.generate(spec))
        path = self.repo.manifest_path("output-scope")
        original = path.read_bytes()
        crossed = self.repo.result(
            "ebusgo", "row", self.repo.merged,
            output="kept=1",
            differences=[northbound],
        )
        crossed["case"] = "south"
        crossed["old_output"] = "kept=1"
        crossed["new_output"] = "kept=1\nnorthbound=present"
        self.assert_fail(
            self.repo.receipt("output-scope", crossed, self.repo.dest, "ebusgo"),
            "unapproved-difference: northbound",
        )
        self.assertEqual(path.read_bytes(), original)
        planted = json.loads(original)
        planted["receipts"] = []
        for kind, commit in (("row", self.repo.merged), ("whole-session", self.repo.integrated)):
            planted["receipts"].append({
                "repository": "ebusgo",
                "kind": kind,
                "case": "south",
                "donor_sha": self.repo.sha,
                "destination_commit": commit,
                "old_status": 0,
                "new_status": 0,
                "old_output": "kept=1",
                "new_output": "kept=1\nnorthbound=present",
                "differences": [northbound],
                "compared": [],
                "outcome": "approved-difference",
            })
        planted_path = self.repo.root / "acceptance" / "manifests" / "output-scope-planted.json"
        planted_path.write_text(json.dumps(planted), encoding="utf-8")
        deletion = {
            "row": "GG13",
            "donor_sha": self.repo.sha,
            "ledger_commit": self.repo.sha,
            "manifests": [str(planted_path)],
            "grants": [],
            "reserves": [],
            "live_inputs": [],
        }
        snapshot = self._gg13_snapshot()
        self.assert_fail(self.repo.deletion(deletion), "missing-receipt: closure/closed/moved.go")
        self.assertEqual(self._gg13_snapshot(), snapshot)
        same = self.repo.result(
            "ebusgo", "row", self.repo.merged,
            output="kept=1",
            differences=[northbound],
        )
        same["case"] = "north"
        same["old_output"] = "kept=1"
        same["new_output"] = "kept=1\nnorthbound=present"
        self.assert_ok(self.repo.receipt("output-scope", same, self.repo.dest, "ebusgo"))
        self.assertEqual(self.repo.manifest("output-scope")["receipts"][0]["case"], "north")
        wildcard = self.repo.base(
            "output-wildcard-scope",
            moves=[self.repo.move("closure/closed/moved.go", "engine/moved.go")],
            expected_differences=[self.repo.difference("vec/diff-north-any.json")],
        )
        self.assert_ok(self.repo.generate(wildcard))
        global_result = self.repo.result(
            "ebusgo", "row", self.repo.merged,
            output="kept=1",
            differences=[{
                "case": "*",
                "field": "northbound",
                "old_present": False,
                "old": None,
                "new": "present",
            }],
        )
        global_result["case"] = "south"
        global_result["old_output"] = "kept=1"
        global_result["new_output"] = "kept=1\nnorthbound=present"
        self.assert_ok(self.repo.receipt("output-wildcard-scope", global_result, self.repo.dest, "ebusgo"))
        self.assertEqual(self.repo.manifest("output-wildcard-scope")["receipts"][0]["case"], "south")

    def test_conflicting_reference_pins_are_rejected(self) -> None:
        meas_sig = self.repo.sig["measurement_rows.go"]
        selectors = selector_map(meas_sig, MEAS)
        agree = self.repo.base(
            "pin-agree",
            mapping_rows=[self.repo.pattern(
                "pin-row", "donor-backed", ["pin-case"], "pin-assert", meas_sig,
                EXEMPLARS["measurement_rows.go"], fill(meas_sig, MEAS),
                old_symbol="ReadMeas", bom="meas-reading",
            )],
            expectations=[self.repo.expectation(
                "pin-case", "donor-backed",
                [self.repo.bound("pin-row", "pin-assert", "TestEcho")],
                selectors,
                [
                    self.repo.ref("donor-output", "vec/meas.json"),
                    self.repo.ref("specification", "vec/meas.json"),
                ],
            )],
        )
        self.assert_ok(self.repo.generate(agree))
        self.assert_ok(self.repo.check("pin-agree"))
        agreed = self.repo.compare("pin-agree", self.repo.dest)
        self.assert_ok(agreed)
        self.assertIn("field=reading expected=230 observed=230", agreed.stdout)
        side = self.repo.root.parent / "pin-side"
        side.mkdir()
        git(side, "init", "-b", "main")
        payload = {"fields": {"reading": "231"}, "inputs": {}, "selectors": selectors}
        vector = side / "vec" / "reading-231.json"
        vector.parent.mkdir(parents=True)
        vector.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        git(side, "add", "-A")
        git(side, "commit", "-m", "reading pin")
        pin_sha = git_out(side, "rev-parse", "HEAD")
        git(self.repo.root, "fetch", str(side), "refs/heads/main:refs/pins/reading-231")
        conflict = self.repo.base(
            "pin-conflict",
            mapping_rows=[self.repo.pattern(
                "pin-row", "donor-backed", ["pin-case"], "pin-assert", meas_sig,
                EXEMPLARS["measurement_rows.go"], fill(meas_sig, MEAS),
                old_symbol="ReadMeas", bom="meas-reading",
            )],
            expectations=[self.repo.expectation(
                "pin-case", "donor-backed",
                [self.repo.bound("pin-row", "pin-assert", "TestEcho")],
                selectors,
                [
                    self.repo.ref("donor-output", "vec/meas.json"),
                    {
                        "role": "specification",
                        "repository": "docs-semantic",
                        "revision": pin_sha,
                        "path": "vec/reading-231.json",
                    },
                ],
            )],
        )
        self.assert_fail(self.repo.generate(conflict), "conflicting-pin: pin-case", "field: reading")
        self.assert_absent("pin-conflict")
        blob = subprocess.check_output(
            ["git", "-C", str(self.repo.root), "show", f"{pin_sha}:vec/reading-231.json"]
        )
        data = json.loads(blob)
        edited = self.repo.manifest("pin-agree")
        edited["expectations"][0]["references"].append({
            "role": "specification",
            "repository": "docs-semantic",
            "revision": pin_sha,
            "path": "vec/reading-231.json",
            "blob_sha256": hashlib.sha256(blob).hexdigest(),
            "projection": {
                "fields": data.get("fields", {}),
                "inputs": data.get("inputs", {}),
                "selectors": data.get("selectors", {}),
            },
        })
        edited_path = self.repo.root / "acceptance" / "manifests" / "pin-conflict.json"
        edited_path.write_text(json.dumps(edited), encoding="utf-8")
        self.assert_fail(
            self.repo.check("pin-agree", manifest=edited_path),
            "conflicting-pin: pin-case",
            "field: reading",
        )
        compared = self.repo.compare("pin-agree", self.repo.dest, manifest=edited_path)
        self.assert_fail(compared, "conflicting-pin: pin-case", "field: reading")
        self.assertNotIn("expected=231", compared.stdout)
        self.assertNotIn("compare: ok", compared.stdout)

    def test_absence_approval_cannot_replace_a_pinned_baseline(self) -> None:
        meas_sig = self.repo.sig["measurement_rows.go"]
        selectors = selector_map(meas_sig, MEAS)
        vector = {
            "approval": "approved-transition",
            "case": "reading-case",
            "field": "reading",
            "new": "999",
            "old": None,
            "old_present": False,
            "source": "contradictory-approval",
        }
        side = self.repo.root.parent / "absence-side"
        side.mkdir()
        git(side, "init", "-b", "main")
        payload = side / "vec" / "diff-reading-absent.json"
        payload.parent.mkdir(parents=True)
        payload.write_text(json.dumps(vector, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        git(side, "add", "-A")
        git(side, "commit", "-m", "absence pin")
        pin_sha = git_out(side, "rev-parse", "HEAD")
        git(self.repo.root, "fetch", str(side), "refs/heads/main:refs/pins/reading-absent")
        rows = [self.repo.pattern(
            "reading-row", "donor-backed", ["reading-case"], "reading-assert", meas_sig,
            EXEMPLARS["measurement_rows.go"], fill(meas_sig, MEAS),
            old_symbol="ReadMeas", bom="meas-reading",
        )]
        expectations = [self.repo.expectation(
            "reading-case", "donor-backed",
            [self.repo.bound("reading-row", "reading-assert", "TestEcho")],
            selectors,
            [self.repo.ref("donor-output", "vec/meas.json")],
        )]
        contradictory = self.repo.base(
            "absence-contradiction",
            mapping_rows=rows,
            expectations=expectations,
            expected_differences=[{
                **vector,
                "repository": "docs-semantic",
                "revision": pin_sha,
                "path": "vec/diff-reading-absent.json",
            }],
        )
        self.assert_fail(
            self.repo.generate(contradictory),
            "contradictory-absence: reading-case",
            "field: reading",
        )
        self.assert_absent("absence-contradiction")
        baseline = self.repo.base(
            "absence-baseline",
            mapping_rows=rows,
            expectations=expectations,
        )
        self.assert_ok(self.repo.generate(baseline))
        agreed = self.repo.compare("absence-baseline", self.repo.dest)
        self.assert_ok(agreed)
        self.assertIn("field=reading expected=230 observed=230", agreed.stdout)
        blob = subprocess.check_output(
            ["git", "-C", str(self.repo.root), "show", f"{pin_sha}:vec/diff-reading-absent.json"]
        )
        edited = self.repo.manifest("absence-baseline")
        edited["expected_differences"] = [{
            **vector,
            "reference": {
                "role": "expected-difference",
                "repository": "docs-semantic",
                "revision": pin_sha,
                "path": "vec/diff-reading-absent.json",
                "blob_sha256": hashlib.sha256(blob).hexdigest(),
                "projection": json.loads(blob),
            },
        }]
        edited_path = self.repo.root / "acceptance" / "manifests" / "absence-planted.json"
        edited_path.write_text(json.dumps(edited), encoding="utf-8")
        before = self.repo.manifest_path("absence-baseline").read_bytes()
        planted_bytes = edited_path.read_bytes()
        self.assert_fail(
            self.repo.check("absence-baseline", manifest=edited_path),
            "contradictory-absence: reading-case",
            "field: reading",
        )
        planted = self.repo.private_dest()
        plant(planted, "approved-new", "reading=999\n")
        compared = self.repo.compare("absence-baseline", planted, manifest=edited_path)
        self.assert_fail(compared, "contradictory-absence: reading-case", "field: reading")
        self.assertNotIn("compare: ok", compared.stdout)
        self.assertNotIn("expected=absent observed=999", compared.stdout)
        self.assertNotIn("result=pass", compared.stdout)
        self.assertEqual(self.repo.manifest_path("absence-baseline").read_bytes(), before)
        self.assertEqual(edited_path.read_bytes(), planted_bytes)

    IB = "closure/cross/ib"
    IK = "closure/cross/ik"
    CLAUSE = "closure/cross/clause"
    PM = "closure/cross/pm"
    GQ = "closure/cross/gq"
    GR = "closure/cross/gr"
    FLOW = "closure/cross/flow"

    def test_a_raw_string_import_path_is_the_same_dependency(self) -> None:
        for package, label in ((self.IB, "raw-single"), (self.IK, "raw-group")):
            move = self.move_at(package, "Move")
            bare = self.repo.generate(self.symbol_spec(f"imp-{label}-bare", [move]))
            self.assert_fail(bare)
            self.assertEqual(bare.stdout, f"outside-set: {self.IC}.Count\n", label)
            self.assert_absent(f"imp-{label}-bare")
            both = self.repo.generate(
                self.symbol_spec(f"imp-{label}", [move, self.move_at(self.IC, "Count")])
            )
            self.assert_ok(both)
            self.assertEqual(
                {item["name"]: item["uses"] for item in self.repo.manifest(f"imp-{label}")["symbols"]},
                {"Move": [f"{self.IC}.Count"], "Count": []},
                label,
            )
            self.assert_ok(self.repo.check(f"imp-{label}"))

    def test_a_binding_of_one_select_clause_does_not_hide_the_sibling_clause(self) -> None:
        for name in ("Pick", "PickVar"):
            bare = self.repo.generate(self.symbol_spec(f"clause-{name}", [self.move_at(self.CLAUSE, name)]))
            self.assert_fail(bare)
            self.assertEqual(bare.stdout, "outside-set: Key\n", name)
            self.assert_absent(f"clause-{name}")
            declared = self.repo.generate(self.symbol_spec(
                f"clause-{name}-kept", [self.move_at(self.CLAUSE, name)],
                stay_symbols=[self.at(self.CLAUSE, "Key")],
            ))
            self.assert_ok(declared)
            self.assert_ok(self.repo.check(f"clause-{name}-kept"))

    def test_a_pointer_receiver_method_expression_is_a_dependency(self) -> None:
        move = self.move_at(self.PM, "Move")
        keep = self.at(self.PM, "T")
        open_method = self.repo.generate(self.symbol_spec("pm-open", [move], stay_symbols=[keep]))
        self.assert_fail(open_method)
        self.assertEqual(open_method.stdout, "outside-set: T.Method\n")
        self.assert_absent("pm-open")
        declared = self.repo.generate(
            self.symbol_spec("pm-kept", [move], stay_symbols=[keep, self.at(self.PM, "T.Method")])
        )
        self.assert_ok(declared)
        self.assert_ok(self.repo.check("pm-kept"))

    def test_a_field_key_of_a_qualified_generic_literal_is_not_a_use(self) -> None:
        move = self.move_at(self.GQ, "Move")
        closed = self.repo.generate(
            self.symbol_spec("gq-kept", [move], stay_symbols=[self.at(self.GR, "Record")])
        )
        self.assert_ok(closed)
        self.assert_ok(self.repo.check("gq-kept"))

    def test_an_assertion_of_a_value_assigned_from_a_moved_call_needs_a_destination(self) -> None:
        move = self.move_at(self.FLOW, "Moved")
        keep = [self.at(self.FLOW, "Host")]
        bare = self.repo.generate(self.symbol_spec("flow-bare", [move], stay_symbols=keep))
        self.assert_fail(
            bare,
            "unaccounted-assertion function=TestFlowAssigned assertion=assigned",
            "unaccounted-assertion function=TestFlowDeclared assertion=declared",
        )
        self.assertNotIn("assertion=host", bare.stdout)
        self.assertNotIn("TestFlowHost", bare.stdout)
        self.assert_absent("flow-bare")
        given = [
            {
                "function": function,
                "name": name,
                "destination_repository": "ebusgo",
                "destination_path": "dest/echo_test.go",
                "test": "TestEcho",
            }
            for function, name in (("TestFlowAssigned", "assigned"), ("TestFlowDeclared", "declared"))
        ]
        self.assert_ok(self.repo.generate(self.symbol_spec("flow-given", [move], stay_symbols=keep, assertions=given)))
        manifest = self.repo.manifest("flow-given")
        self.assertEqual(
            sorted((item["function"], item["name"]) for item in manifest["assertions"]),
            [("TestFlowAssigned", "assigned"), ("TestFlowDeclared", "declared")],
        )
        self.assert_ok(self.repo.check("flow-given"))

    def test_check_refuses_a_destination_entry_that_disagrees_with_the_assertion_record(self) -> None:
        spec = self.symbol_spec("agree-two", self.alpha_moves() + self.beta_moves(), assertions=self.clone_assertions())
        self.assert_ok(self.repo.generate(spec))
        self.assert_ok(self.repo.check("agree-two"))
        original = json.loads(self.repo.manifest_path("agree-two").read_text(encoding="utf-8"))
        path = self.repo.root / "acceptance" / "manifests" / "agree-two-mutated.json"
        for change in ({"test": "TestOther"}, {"path": "dest/unlisted_test.go"}, {"repository": "other"}):
            mutated = json.loads(json.dumps(original))
            entry = next(item for item in mutated["destinations"] if item["kind"] == "assertion")
            entry.update(change)
            path.write_text(json.dumps(mutated), encoding="utf-8")
            self.assert_fail(self.repo.check("agree-two", manifest=path), "assertions")


    def test_an_assertion_is_classified_from_the_binding_it_reads(self) -> None:
        move = self.move_at("closure/cross/shadow", "Moved")
        keep = [self.at("closure/cross/shadow", "Host"), self.at("closure/cross/shadow", "Other")]
        bare = self.repo.generate(self.symbol_spec("shadow-bare", [move], stay_symbols=keep))
        self.assert_fail(
            bare,
            "unaccounted-assertion function=TestShadowed assertion=outer",
            "unaccounted-assertion function=TestShadowedHeader assertion=after-header",
        )
        self.assertNotIn("assertion=host", bare.stdout)
        self.assertNotIn("assertion=header", bare.stdout)
        self.assert_absent("shadow-bare")
        given = [
            {
                "function": function,
                "name": name,
                "destination_repository": "ebusgo",
                "destination_path": "dest/echo_test.go",
                "test": "TestEcho",
            }
            for function, name in (("TestShadowed", "outer"), ("TestShadowedHeader", "after-header"))
        ]
        self.assert_ok(self.repo.generate(self.symbol_spec("shadow-given", [move], stay_symbols=keep, assertions=given)))
        self.assertEqual(
            sorted((item["function"], item["name"]) for item in self.repo.manifest("shadow-given")["assertions"]),
            [("TestShadowed", "outer"), ("TestShadowedHeader", "after-header")],
        )
        self.assert_ok(self.repo.check("shadow-given"))

    def test_a_raw_string_import_of_a_donor_test_is_accounted_like_a_quoted_one(self) -> None:
        move = self.move_at("closure/cross/rq", "Move")
        bare = self.repo.generate(self.symbol_spec("raw-test-bare", [move]))
        self.assert_fail(bare, "left-behind: TestQuoted", "left-behind: TestRaw")
        self.assert_absent("raw-test-bare")
        kept = self.repo.generate(
            self.symbol_spec("raw-test-kept", [move], specimens=["TestQuoted", "TestRaw"])
        )
        self.assert_ok(kept)
        self.assertEqual(
            sorted((item["kind"], item["name"]) for item in self.repo.manifest("raw-test-kept")["stays"]),
            [("specimen", "TestQuoted"), ("specimen", "TestRaw")],
        )
        self.assert_ok(self.repo.check("raw-test-kept"))

    def test_an_instantiated_receiver_expression_is_a_method_dependency(self) -> None:
        gm = "closure/cross/gm"
        for symbol, method in (("Move", "Method"), ("Plain", "Value")):
            open_method = self.repo.generate(
                self.symbol_spec(f"gm-{symbol}", [self.move_at(gm, symbol)], stay_symbols=[self.at(gm, "T")])
            )
            self.assert_fail(open_method)
            self.assertEqual(open_method.stdout, f"outside-set: T.{method}\n", symbol)
            self.assert_absent(f"gm-{symbol}")
            declared = self.repo.generate(self.symbol_spec(
                f"gm-{symbol}-kept", [self.move_at(gm, symbol)],
                stay_symbols=[self.at(gm, "T"), self.at(gm, f"T.{method}")],
            ))
            self.assert_ok(declared)
            self.assert_ok(self.repo.check(f"gm-{symbol}-kept"))

    def test_a_field_key_of_a_local_alias_of_a_qualified_struct_is_not_a_use(self) -> None:
        move = self.move_at("closure/cross/lq", "Move")
        closed = self.repo.generate(
            self.symbol_spec("lq-kept", [move], stay_symbols=[self.at("closure/cross/qb", "Box")])
        )
        self.assert_ok(closed)
        self.assertNotIn("outside-set", closed.stdout)
        self.assertEqual(
            {item["name"]: item["uses"] for item in self.repo.manifest("lq-kept")["symbols"]},
            {"Move": []},
        )
        self.assert_ok(self.repo.check("lq-kept"))

    def test_siblings_of_one_declaration_do_not_share_their_initializers(self) -> None:
        sib = "closure/cross/sib"
        first = self.repo.generate(self.symbol_spec("sib-a", [self.move_at(sib, "A")]))
        self.assert_ok(first)
        self.assertEqual(
            {item["name"]: item["uses"] for item in self.repo.manifest("sib-a")["symbols"]},
            {"A": []},
        )
        self.assert_ok(self.repo.check("sib-a"))
        second = self.repo.generate(self.symbol_spec("sib-b", [self.move_at(sib, "B")]))
        self.assert_fail(second)
        self.assertEqual(second.stdout, "outside-set: Helper\n")
        self.assert_absent("sib-b")
        shared = self.repo.generate(self.symbol_spec("sib-c", [self.move_at(sib, "C")]))
        self.assert_fail(shared)
        self.assertEqual(shared.stdout, "outside-set: pair\n")
        self.assert_absent("sib-c")

    TS = "closure/cross/ts"
    NL = "closure/cross/nl"
    QT = "closure/cross/qt"
    QM = "closure/cross/qm"
    HP = "closure/cross/hp"
    HQ = "closure/cross/hq"
    RB = "closure/cross/rb"
    UM = "closure/cross/um"
    GX = "closure/cross/gx"

    def given(self, function: str, name: str) -> list[dict]:
        return [{
            "function": function,
            "name": name,
            "destination_repository": "ebusgo",
            "destination_path": "dest/echo_test.go",
            "test": "TestEcho",
        }]

    def test_a_type_switch_case_type_is_a_dependency_but_its_binding_is_not(self) -> None:
        move = self.move_at(self.TS, "Move")
        opened = self.repo.generate(self.symbol_spec("ts-open", [move]))
        self.assert_fail(opened)
        self.assertEqual(opened.stdout, "outside-set: Item\n")
        self.assert_absent("ts-open")
        closed = self.repo.generate(self.symbol_spec("ts-stays", [move], stay_symbols=[self.at(self.TS, "Item")]))
        self.assert_ok(closed)
        self.assert_ok(self.repo.check("ts-stays"))

    def test_nested_literals_tell_map_keys_from_field_labels_at_each_level(self) -> None:
        item = [self.at(self.NL, "Item")]
        keyed = self.repo.generate(self.symbol_spec("nl-map", [self.move_at(self.NL, "Maps")], stay_symbols=item))
        self.assert_fail(keyed)
        self.assertEqual(keyed.stdout, "outside-set: K\n")
        self.assert_absent("nl-map")
        declared = self.repo.generate(
            self.symbol_spec("nl-map-stays", [self.move_at(self.NL, "Maps")], stay_symbols=item + [self.at(self.NL, "K")])
        )
        self.assert_ok(declared)
        labelled = self.repo.generate(self.symbol_spec("nl-field", [self.move_at(self.NL, "Fields")], stay_symbols=item))
        self.assert_ok(labelled)
        self.assertNotIn("outside-set", labelled.stdout)
        self.assert_ok(self.repo.check("nl-field"))

    def test_a_method_of_a_qualified_composite_literal_is_a_dependency(self) -> None:
        move = self.move_at(self.QM, "Move")
        only_type = self.repo.generate(
            self.symbol_spec("qm-type", [move], stay_symbols=[self.at(self.QT, "T")])
        )
        self.assert_fail(only_type)
        self.assertEqual(only_type.stdout, f"outside-set: {self.QT}.T.M\n")
        self.assert_absent("qm-type")
        both = self.repo.generate(self.symbol_spec(
            "qm-both", [move], stay_symbols=[self.at(self.QT, "T"), self.at(self.QT, "T.M")],
        ))
        self.assert_ok(both)
        self.assert_ok(self.repo.check("qm-both"))

    def test_method_expressions_of_generic_and_pointer_receivers_and_a_raw_string_import(self) -> None:
        move = self.move_at(self.GX, "Exprs")
        box = self.at(self.GX, "Box")
        opened = self.repo.generate(self.symbol_spec("gx-open", [move], stay_symbols=[box]))
        self.assert_fail(opened)
        self.assertEqual(
            opened.stdout,
            "outside-set: Box.Get\noutside-set: Box.Put\n"
            f"outside-set: {self.QT}.T\noutside-set: {self.QT}.T.M\n",
        )
        self.assert_absent("gx-open")
        stays = [
            box, self.at(self.GX, "Box.Get"), self.at(self.GX, "Box.Put"),
            self.at(self.QT, "T"), self.at(self.QT, "T.M"),
        ]
        self.assert_ok(self.repo.generate(self.symbol_spec("gx-stays", [move], stay_symbols=stays)))
        self.assert_ok(self.repo.check("gx-stays"))

    def test_a_donor_test_that_reaches_a_moved_symbol_through_a_helper_is_accounted(self) -> None:
        # The helper owns the import; the test file does not import the package.
        move = self.move_at(self.HP, "Moved")
        self.assert_ok(self.repo.generate(self.symbol_spec("helper-via", [move])))
        manifest = self.repo.manifest("helper-via")
        accounted = [
            (item["kind"], item["name"]) for item in manifest["stays"]
        ] + [("assertion", item["name"]) for item in manifest["assertions"]]
        self.assertIn(("test", "TestViaHelper"), accounted)
        self.assert_ok(self.repo.check("helper-via"))
        stripped = json.loads(self.repo.manifest_path("helper-via").read_text(encoding="utf-8"))
        stripped["stays"] = [item for item in stripped["stays"] if item["name"] != "TestViaHelper"]
        path = self.repo.root / "acceptance" / "manifests" / "helper-stripped.json"
        path.write_text(json.dumps(stripped), encoding="utf-8")
        self.assert_fail(self.repo.check("helper-via", manifest=path), "stays")

    def test_an_assignment_on_a_returning_branch_does_not_change_what_a_check_exercises(self) -> None:
        move = self.move_at(self.RB, "Moved")
        keep = [self.at(self.RB, "Stay")]
        bare = self.repo.generate(self.symbol_spec("branch-bare", [move], stay_symbols=keep))
        self.assert_fail(bare, "unaccounted-assertion function=TestBranch assertion=moved-result")
        self.assertNotIn("short-stay", bare.stdout)
        self.assert_absent("branch-bare")
        done = self.repo.generate(self.symbol_spec(
            "branch-given", [move], stay_symbols=keep, assertions=self.given("TestBranch", "moved-result"),
        ))
        self.assert_ok(done)
        manifest = self.repo.manifest("branch-given")
        self.assertEqual([item["name"] for item in manifest["assertions"]], ["moved-result"])
        self.assertEqual(
            [(item["kind"], item["name"]) for item in manifest["stays"] if item["kind"] != "symbol"],
            [("assertion", "short-stay")],
        )
        self.assert_ok(self.repo.check("branch-given"))

    def test_a_staying_dependency_in_a_package_the_input_does_not_name_keeps_a_test_mixed(self) -> None:
        move = self.move_at(self.UM, "Moved")
        bare = self.repo.generate(self.symbol_spec("unlisted-bare", [move]))
        self.assert_fail(bare, "unaccounted-assertion function=TestSeparate assertion=moved")
        self.assertNotIn("left-behind", bare.stdout)
        self.assert_absent("unlisted-bare")
        done = self.repo.generate(self.symbol_spec(
            "unlisted-given", [move], assertions=self.given("TestSeparate", "moved"),
        ))
        self.assert_ok(done)
        manifest = self.repo.manifest("unlisted-given")
        self.assertEqual([item["name"] for item in manifest["assertions"]], ["moved"])
        self.assertEqual([(item["kind"], item["name"]) for item in manifest["stays"]], [("assertion", "retained")])
        self.assert_ok(self.repo.check("unlisted-given"))

    def test_an_incomplete_symbol_destination_is_refused_before_anything_is_written(self) -> None:
        core = f"{self.ALPHA}/core.go"
        for label, repository, destination in (
            ("repository", "", "engine/records.go"),
            ("path", "ebusgo", ""),
        ):
            row = f"incomplete-{label}"
            move = self.repo.symbol(self.ALPHA, core, "Record", destination, repository=repository)
            self.assert_fail(
                self.repo.generate(self.symbol_spec(row, [move])),
                f"missing-destination symbol={self.ALPHA}:Record",
            )
            self.assert_absent(row)

    def test_conflicting_destinations_for_one_assertion_fail_in_either_order(self) -> None:
        moves = self.alpha_moves() + self.beta_moves()
        first, = self.clone_assertions()
        second = dict(first, test="TestOther")
        for label, given in (("forward", [first, second]), ("reverse", [second, first])):
            row = f"conflict-{label}"
            failed = self.repo.generate(self.symbol_spec(row, moves, assertions=given))
            self.assert_fail(failed, "conflicting-assertion function=TestStoreBehaviour assertion=clone-name")
            self.assert_absent(row)
        same = self.repo.generate(self.symbol_spec("conflict-same", moves, assertions=[first, dict(first)]))
        self.assert_ok(same)

    UE = "closure/cross/ue"
    AR = "closure/cross/ar"
    TM = "closure/cross/tm"
    TT = "closure/cross/tt"
    XI = "closure/cross/xi"
    SA = "closure/cross/sa"
    SB = "closure/cross/sb"
    FB = "closure/cross/fb"

    def test_an_unavailable_receiver_type_is_not_resolved_by_a_stay_declaration(self) -> None:
        move = self.move_at(self.UE, "Move")
        keep = self.at(self.UE, "T")
        for row, stays in (("ue-open", [keep]), ("ue-kept", [keep, self.at(self.UE, "T.M")])):
            blocked = self.repo.generate(self.symbol_spec(row, [move], stay_symbols=stays))
            self.assert_fail(blocked)
            self.assertEqual(blocked.stdout, f"unresolved-selector: {self.UE}/ue.go Move.M\n")
            self.assert_absent(row)

    def test_a_method_written_on_an_alias_is_a_sibling_of_the_moved_type(self) -> None:
        move = self.move_at(self.AR, "T")
        bare = self.repo.generate(self.symbol_spec("alias-open", [move]))
        self.assert_fail(bare)
        self.assertEqual(bare.stdout, "outside-set: T.M\n")
        self.assert_absent("alias-open")
        declared = self.repo.generate(
            self.symbol_spec("alias-kept", [move], stay_symbols=[self.at(self.AR, "T.M")])
        )
        self.assert_ok(declared)
        self.assert_ok(self.repo.check("alias-kept"))
        both = self.repo.generate(self.symbol_spec(
            "alias-moved", [move, self.move_at(self.AR, "T.M"), self.move_at(self.AR, "Alias")],
        ))
        self.assert_ok(both)
        self.assert_ok(self.repo.check("alias-moved"))

    def test_a_donor_test_that_reaches_a_moved_method_through_a_bridge_is_accounted(self) -> None:
        moves = [self.move_at(self.TM, "Recv"), self.move_at(self.TM, "Recv.M")]
        self.assert_ok(self.repo.generate(self.symbol_spec("bridge", moves)))
        manifest = self.repo.manifest("bridge")
        self.assertIn(("test", "TestBridged"), [(item["kind"], item["name"]) for item in manifest["stays"]])
        self.assert_ok(self.repo.check("bridge"))
        stripped = json.loads(self.repo.manifest_path("bridge").read_text(encoding="utf-8"))
        stripped["stays"] = [item for item in stripped["stays"] if item["name"] != "TestBridged"]
        path = self.repo.root / "acceptance" / "manifests" / "bridge-stripped.json"
        path.write_text(json.dumps(stripped), encoding="utf-8")
        self.assert_fail(self.repo.check("bridge", manifest=path), "stays")

    def test_an_external_test_package_symbol_keeps_its_package_in_the_closure(self) -> None:
        external = self.repo.symbol(self.XI, f"{self.XI}/xi_test.go", "F", "engine/m.go")
        bare = self.repo.generate(self.symbol_spec("xi-bare", [external]))
        self.assert_fail(bare)
        self.assertEqual(bare.stdout, "left-behind: TestExternal\n")
        self.assert_absent("xi-bare")
        kept = self.repo.generate(self.symbol_spec("xi-kept", [external], specimens=["TestExternal"]))
        self.assert_ok(kept)
        self.assert_ok(self.repo.check("xi-kept"))
        # The package F is another symbol: moving it leaves the external test alone.
        internal = self.move_at(self.XI, "F")
        self.assert_ok(self.repo.generate(self.symbol_spec("xi-base", [internal])))
        self.assertEqual(self.repo.manifest("xi-base")["stays"], [])
        self.assert_ok(self.repo.check("xi-base"))

    def test_a_test_that_stops_at_a_fatal_branch_gives_a_later_check_no_value_from_it(self) -> None:
        move = self.move_at(self.FB, "Moved")
        keep = [self.at(self.FB, "Stay")]
        bare = self.repo.generate(self.symbol_spec("fatal-bare", [move], stay_symbols=keep))
        self.assert_fail(bare, "unaccounted-assertion function=TestFatalBranch assertion=moved-result")
        self.assert_absent("fatal-bare")
        done = self.repo.generate(self.symbol_spec(
            "fatal-given", [move], stay_symbols=keep, assertions=self.given("TestFatalBranch", "moved-result"),
        ))
        self.assert_ok(done)
        self.assertEqual([item["name"] for item in self.repo.manifest("fatal-given")["assertions"]], ["moved-result"])
        self.assert_ok(self.repo.check("fatal-given"))

    def test_a_specimen_exempts_only_the_test_it_names(self) -> None:
        moves = [self.move_at(self.SA, "Moved"), self.move_at(self.SB, "Moved")]
        sa_test = {"name": "TestF", "file": f"{self.SA}/sa_test.go"}
        sb_test = {"name": "TestF", "file": f"{self.SB}/sb_test.go"}
        bare = self.repo.generate(self.symbol_spec("spec-bare", moves, specimens=["TestF"]))
        self.assert_fail(bare)
        self.assertEqual(bare.stdout, "ambiguous-specimen: TestF\n")
        self.assert_absent("spec-bare")
        one = self.repo.generate(self.symbol_spec("spec-one", moves, specimens=[sa_test]))
        self.assert_fail(one)
        self.assertEqual(one.stdout, "left-behind: TestF\n")
        self.assert_absent("spec-one")
        both = self.repo.generate(self.symbol_spec("spec-both", moves, specimens=[sa_test, sb_test]))
        self.assert_ok(both)
        self.assertEqual(
            sorted((item["file"], item["name"]) for item in self.repo.manifest("spec-both")["stays"] if item["kind"] == "specimen"),
            [(sa_test["file"], "TestF"), (sb_test["file"], "TestF")],
        )
        self.assert_ok(self.repo.check("spec-both"))
        stripped = json.loads(self.repo.manifest_path("spec-both").read_text(encoding="utf-8"))
        stripped["stays"] = [
            item for item in stripped["stays"]
            if not (item["kind"] == "specimen" and item["file"] == sb_test["file"])
        ]
        path = self.repo.root / "acceptance" / "manifests" / "spec-stripped.json"
        path.write_text(json.dumps(stripped), encoding="utf-8")
        self.assert_fail(self.repo.check("spec-both", manifest=path), "left-behind: TestF")

    def test_a_rename_that_check_would_read_as_no_name_is_refused_before_anything_is_written(self) -> None:
        core = f"{self.ALPHA}/core.go"
        for label, name in (("blank", " "), ("tab", "\t")):
            row = f"rename-{label}"
            move = self.repo.symbol(self.ALPHA, core, "Record", "engine/records.go", renamed=name)
            self.assert_fail(
                self.repo.generate(self.symbol_spec(row, [move])),
                f"invalid-destination-symbol symbol={self.ALPHA}:Record",
            )
            self.assert_absent(row)

    def test_pointer_write_requires_the_moved_assertion_but_keeps_the_host_check(self) -> None:
        directory = "closure/cross/ptr"
        move = self.move_at(directory, "Moved")
        bare = self.repo.generate(self.symbol_spec("ptr-bare", [move]))
        self.assert_fail(bare)
        names = ["indirect-value", "moved-value"]
        messages = [f"unaccounted-assertion function=TestPointerWrite assertion={name}" for name in names]
        self.assertEqual(sorted(bare.stdout.splitlines()), messages)
        self.assert_absent("ptr-bare")
        row = "ptr-given"
        self.assert_ok(self.repo.generate(self.symbol_spec(
            row, [move], assertions=[given for name in names for given in self.given("TestPointerWrite", name)],
        )))
        manifest = self.repo.manifest(row)
        self.assertEqual(sorted(entry["name"] for entry in manifest["assertions"]), names)
        self.assertEqual([entry["name"] for entry in manifest["stays"]], ["host-value"])
        self.assert_ok(self.repo.check(row))
        manifest["assertions"] = []
        manifest["destinations"] = [entry for entry in manifest["destinations"] if entry["kind"] != "assertion"]
        self.repo.write_json(f"acceptance/manifests/{row}.json", manifest)
        checked = self.repo.check(row)
        self.assert_fail(checked)
        self.assertEqual(sorted(checked.stdout.splitlines()), messages)

    def test_duplicate_moved_checks_in_one_function_cannot_share_one_binding(self) -> None:
        directory = "closure/cross/dup"
        spec = self.symbol_spec(
            "duplicated-check", [self.move_at(directory, "Moved"), self.move_at(self.DA, "MoveA")],
            assertions=[dict(self.given("TestBehaviour", "same")[0], package=pkg) for pkg in (directory, self.DA)]
            + self.given("TestOther", "same") + self.given("TestOther", "negative"),
        )
        blocked = self.repo.generate(spec)
        self.assert_fail(blocked)
        self.assertEqual(blocked.stdout.splitlines(), [
            f"ambiguous-assertion function=TestBehaviour assertion=same package={directory}",
        ])
        self.assert_absent("duplicated-check")

    def constrained_donor(self, prefix: str) -> tuple[Repo, dict]:
        root = Path(tempfile.mkdtemp(prefix=prefix, dir=self.repo.root.parent)) / "donor"
        repo = Repo(root)
        repo.write("go.mod", "module example.test\n")
        repo.write("p/p.go", "package p\nfunc Moved() int { return 1 }\n")
        repo.write("other/unrelated_windows_test.go", "package other\n")
        git(root, "init", "-b", "main")
        git(root, "add", "-A")
        git(root, "commit", "-m", "fixture")
        repo.sha = git_out(root, "rev-parse", "HEAD")
        spec = repo.base(prefix + "row", symbol_moves=[repo.symbol("p", "p/p.go", "Moved", "out/ported.go")])
        self.assert_ok(repo.generate(spec))
        return repo, spec

    def commit_files(self, repo: Repo, files: dict[str, str]) -> None:
        for path, text in files.items():
            repo.write(path, text)
        git(repo.root, "add", "-A")
        git(repo.root, "commit", "-m", "build-constrained files")
        repo.sha = git_out(repo.root, "rev-parse", "HEAD")

    def test_file_excluded_by_the_base_build_is_accounted_in_its_own_build(self) -> None:
        repo, spec = self.constrained_donor("portable-")
        path = "q/portable_windows_test.go"
        self.commit_files(repo, {
            path: '''package q_test
import ("testing"; "example.test/p")
func TestPortable(t *testing.T) { if p.Moved() != 1 { t.Fatal("mismatch") } }
''',
            "p/tagged_test.go": "//go:build custom\n\npackage p\n",
        })
        blocked = repo.generate({**spec, "row": "portable-blocked", "donor_sha": repo.sha})
        self.assert_fail(blocked)
        self.assertEqual(blocked.stdout.splitlines(), ["left-behind: TestPortable"])
        self.assertFalse(list(repo.manifest_path(spec["row"]).parent.glob("portable-blocked.*")))
        kept = {**spec, "row": "portable-kept", "donor_sha": repo.sha, "specimens": [{"name": "TestPortable", "file": path}]}
        self.assert_ok(repo.generate(kept))
        self.assertEqual(
            [(entry["kind"], entry["file"]) for entry in repo.manifest("portable-kept")["stays"]],
            [("specimen", path)],
        )
        self.assert_ok(repo.check("portable-kept"))

    def test_same_named_helpers_under_different_builds_each_keep_their_reach(self) -> None:
        root = Path(tempfile.mkdtemp(prefix="helpers-", dir=self.repo.root.parent)) / "donor"
        repo = Repo(root)
        repo.write("go.mod", "module example.test\n")
        repo.write("p/p.go", "package p\nfunc MovedA() int { return 1 }\nfunc MovedB() int { return 2 }\n")
        repo.write("p/helper_linux_test.go", "package p\nimport \"testing\"\nfunc helper() int { return MovedA() }\n"
                   "func TestLinux(t *testing.T) { if helper() != 1 { t.Fatal(\"mismatch\") } }\n")
        repo.write("p/helper_windows_test.go", "package p\nimport \"testing\"\nfunc helper() int { return 2 }\n"
                   "func TestWindows(t *testing.T) { if helper() != 2 { t.Fatal(\"mismatch\") } }\n")
        git(root, "init", "-b", "main")
        git(root, "add", "-A")
        git(root, "commit", "-m", "fixture")
        repo.sha = git_out(root, "rev-parse", "HEAD")
        spec = repo.base("helpers-row", symbol_moves=[
            repo.symbol("p", "p/p.go", "MovedA", "out/a.go"), repo.symbol("p", "p/p.go", "MovedB", "out/b.go"),
        ])
        self.assert_ok(repo.generate(spec))
        # The Linux helper reaches a moved symbol; the same-named helper that sorts after it in the
        # other build's file must not erase that reach.
        self.assertIn(
            ("test", "TestLinux"),
            [(item["kind"], item["name"]) for item in repo.manifest("helpers-row")["stays"]],
        )

    def test_file_no_build_includes_stays_unsupported(self) -> None:
        repo, spec = self.constrained_donor("unsupported-")
        files = {
            "p/never_test.go": "//go:build linux && windows\n\npackage p\n",
            "p/cgo.go": 'package p\n\nimport "C"\n',
            "q/broken_windows_test.go": '''package q_test
import ("testing"; "example.test/p")
func TestBroken(t *testing.T) { _ = p.Moved; _ = undefinedName }
''',
        }
        self.commit_files(repo, files)
        expected = [
            "unsupported-build-file: p/cgo.go",
            "unsupported-build-file: p/never_test.go",
            "unsupported-build-file: q/broken_windows_test.go",
        ]
        blocked = repo.generate({**spec, "row": "unsupported-blocked", "donor_sha": repo.sha})
        self.assert_fail(blocked)
        self.assertEqual(blocked.stdout.splitlines(), expected)
        self.assertFalse(list(repo.manifest_path(spec["row"]).parent.glob("unsupported-blocked.*")))
        manifest = repo.manifest(spec["row"])
        manifest["donor"]["sha"] = repo.sha
        for entry in manifest["paths"]:
            entry["donor_sha"] = repo.sha
        repo.write_json(f"acceptance/manifests/{spec['row']}.json", manifest)
        checked = repo.check(spec["row"])
        self.assert_fail(checked)
        self.assertEqual(checked.stdout.splitlines(), expected)

    def test_a_moved_declaration_reads_the_types_of_the_pinned_dependencies(self) -> None:
        cache = Path(tempfile.mkdtemp(prefix="modcache-", dir=self.repo.root.parent))
        module = cache / "example.com" / "dep@v1.0.0"
        module.mkdir(parents=True)
        (module / "dep.go").write_text(
            "package dep\n\ntype Reader struct{}\n\nfunc New() *Reader { return &Reader{} }\n\n"
            "func (r *Reader) Read() int { return 1 }\n",
            encoding="utf-8",
        )
        root = Path(tempfile.mkdtemp(prefix="deps-", dir=self.repo.root.parent)) / "donor"
        repo = Repo(root)
        repo.write("go.mod", "module example.test\n\ngo 1.22\n\nrequire (\n\texample.com/dep v1.0.0\n)\n")
        repo.write("p/p.go", 'package p\n\nimport "example.com/dep"\n\nfunc Moved() int { return dep.New().Read() }\n')
        git(root, "init", "-b", "main")
        git(root, "add", "-A")
        git(root, "commit", "-m", "fixture")
        repo.sha = git_out(root, "rev-parse", "HEAD")
        spec = repo.base("with-deps", symbol_moves=[repo.symbol("p", "p/p.go", "Moved", "out/ported.go")])
        with patch.dict(os.environ, {"GOMODCACHE": str(cache / "absent")}):
            blocked = repo.generate({**spec, "row": "without-deps"})
        self.assert_fail(blocked)
        self.assertEqual(blocked.stdout.splitlines(), ["unresolved-selector: p/p.go Moved.Read"])
        with patch.dict(os.environ, {"GOMODCACHE": str(cache)}):
            resolved = repo.generate(spec)
            self.assert_ok(resolved)
            self.assert_ok(repo.check("with-deps"))
        self.assertEqual([item["name"] for item in repo.manifest("with-deps")["symbols"]], ["Moved"])

    def test_external_test_package_sees_one_variant_of_the_package_under_test(self) -> None:
        root = Path(tempfile.mkdtemp(prefix="variant-", dir=self.repo.root.parent)) / "donor"
        repo = Repo(root)
        repo.write("go.mod", "module example.test\n")
        repo.write("p/p.go", "package p\n\ntype Record struct{}\n\nfunc Moved() int { return 1 }\n")
        repo.write("p/helper_linux_test.go", "package p\n\nfunc helper() int { return 1 }\n")
        repo.write("q/q.go", 'package q\n\nimport "example.test/p"\n\nfunc Take(p.Record) int { return 1 }\n')
        repo.write("p/p_test.go", '''package p_test
import ("testing"; "example.test/p"; "example.test/q")
func TestTake(t *testing.T) { if q.Take(p.Record{}) != p.Moved() { t.Fatal("mismatch") } }
''')
        git(root, "init", "-b", "main")
        git(root, "add", "-A")
        git(root, "commit", "-m", "fixture")
        repo.sha = git_out(root, "rev-parse", "HEAD")
        spec = repo.base("one-variant", symbol_moves=[repo.symbol("p", "p/p.go", "Moved", "out/ported.go")])
        self.assert_ok(repo.generate(spec))
        self.assertEqual(
            [(entry["kind"], entry["function"]) for entry in repo.manifest("one-variant")["stays"]],
            [("test", "TestTake")],
        )
        self.assert_ok(repo.check("one-variant"))

    def test_unknown_receiver_does_not_guess_a_donor_method(self) -> None:
        directory = "closure/cross/opaque"
        blocked = self.repo.generate(self.symbol_spec("opaque-receiver", [self.move_at(directory, "External")]))
        self.assert_fail(blocked)
        self.assertEqual(blocked.stdout.splitlines(), [
            f"unresolved-selector: {directory}/opaque.go External.Read",
            f"unresolved-selector: {directory}/opaque.go External.Write",
        ])
        self.assert_absent("opaque-receiver")
        resolved = self.repo.generate(self.symbol_spec(
            "resolved-receiver", [self.move_at(directory, "Resolved")], stay_symbols=[self.at(directory, "Local")],
        ))
        self.assertEqual(resolved.stdout.splitlines(), ["outside-set: Local.Read"])


class DeclaredSymbolUsesTest(unittest.TestCase):
    """Uses are counted for declared package-level names only."""

    SOURCE = """package p

type Name string

type Zone struct {
	Name  string `json:"name"`
	Other Sibling
	hook  func(sibling int) error
}

type Sibling struct{ ID int }

type Reader interface {
	Read(sibling int) Sibling
	Embedded
}

type Embedded interface{}

var sibling = 3
var name = "x"

const (
	KeyA = "a"
	KeyB = "b"
)

func helper(name string) int { return len(name) }

func Generic[Sibling any](items []Sibling, fn func(name Sibling) Sibling) {}

func (zone *Zone) Describe(id int) string {
	err := helper("a")
	for index, value := range []int{1} {
		_ = index + value
	}
	if found, ok := table[KeyA]; ok {
		_ = found
	}
	built := Zone{Name: "a", Other: Sibling{ID: 2}}
	keyed := map[string]int{KeyB: 1}
	apply := func(sibling int) int { return sibling }
	switch kind := any(built).(type) {
	case Zone:
		_ = kind
	}
	_, _, _ = err, keyed, apply
	return zone.Name + name
}

func Late() int {
	value := sibling
	return value
}
"""

    def uses(self) -> dict[str, set[str]]:
        sys.path.insert(0, str(TOOL))
        try:
            import closure
        finally:
            sys.path.pop(0)
        with tempfile.TemporaryDirectory() as scratch:
            root = Path(scratch)
            (root / "go.mod").write_text("module example.test\n", encoding="utf-8")
            (root / "p").mkdir()
            (root / "p" / "p.go").write_text(self.SOURCE, encoding="utf-8")
            git(root, "init", "-b", "main")
            git(root, "add", "-A")
            git(root, "commit", "-m", "fixture")
            with patch.dict(os.environ, tool_env()):
                report = closure.resolve_donor(root, "HEAD", ["p"])
        package = next(item for item in report["packages"] if item["dir"] == "p")
        return {
            item["key"]: {name for directory, name in item["uses"] if directory == "p"}
            for item in package["decls"]
        }

    def test_declarations_are_top_level_names_and_methods(self) -> None:
        self.assertEqual(
            sorted(self.uses()),
            [
                "Embedded", "Generic", "KeyA", "KeyB", "Late", "Name", "Reader",
                "Sibling", "Zone", "Zone.Describe", "helper", "name", "sibling",
            ],
        )

    def test_field_parameter_receiver_and_local_names_are_not_uses(self) -> None:
        uses = self.uses()
        self.assertEqual(uses["Zone"], {"Sibling"})
        self.assertEqual(uses["Reader"], {"Sibling", "Embedded"})
        self.assertEqual(uses["helper"], set())
        self.assertEqual(uses["Generic"], set())
        self.assertEqual(
            uses["Zone.Describe"],
            {"Zone", "Sibling", "KeyA", "KeyB", "helper", "name"},
        )

    def test_a_name_is_used_outside_the_scope_that_shadows_it(self) -> None:
        self.assertEqual(self.uses()["Late"], {"sibling"})


class ResolverRequiredTest(unittest.TestCase):
    """A symbol-level closure comes from the Go helper or not at all."""

    def donor(self, root: Path) -> None:
        (root / "go.mod").write_text("module example.test\n", encoding="utf-8")
        (root / "p").mkdir()
        (root / "p" / "p.go").write_text("package p\n\nfunc Moved() int { return 1 }\n", encoding="utf-8")
        git(root, "init", "-b", "main")
        git(root, "add", "-A")
        git(root, "commit", "-m", "fixture")

    def test_a_missing_go_toolchain_fails_and_does_not_read_the_source_another_way(self) -> None:
        sys.path.insert(0, str(TOOL))
        try:
            import closure
        finally:
            sys.path.pop(0)
        move = [{"package": "p", "path": "p/p.go", "symbol": "Moved"}]
        with tempfile.TemporaryDirectory() as scratch:
            root = Path(scratch)
            self.donor(root)
            with patch.object(closure.shutil, "which", return_value=None):
                facts = closure.analyze_symbols(root, git_out(root, "rev-parse", "HEAD"), move, [])
            self.assertEqual(len(facts.errors), 1)
            self.assertTrue(facts.errors[0].startswith("go-resolver: "), facts.errors)
            self.assertEqual(facts.moved, [])
            with patch.dict(os.environ, tool_env()):
                facts = closure.analyze_symbols(root, git_out(root, "rev-parse", "HEAD"), move, [])
            self.assertEqual(facts.errors, [])
            self.assertEqual([item["name"] for item in facts.moved], ["Moved"])


class TestManifestCaseOutput:
    @pytest.mark.parametrize("before", [True, False])
    @pytest.mark.parametrize("pinned", [True, False])
    @pytest.mark.parametrize("incomplete", ["", " expected=2", " observed=2"])
    def test_assigned_specification_rejects_incomplete_token_fields(
        self, tmp_path, monkeypatch, capsys, before, pinned, incomplete,
    ):
        monkeypatch.syspath_prepend(str(TOOL))
        import manifestlib

        bounds = {"row": "row-a", "assertion": "assert-a"}
        specification = {
            "case": "sample", "kind": "specification", "inputs": {"raw": "aa"}, "rows": [bounds],
            "references": [{
                "role": "specification",
                "projection": {"fields": {"kept": 1, **({"extra": 2} if pinned else {})}},
            }],
        }
        source_key = {"selector": "blue"}
        raw = json.dumps(source_key, separators=(",", ":"))
        cross = self.local_move(raw)
        cross.update(case="routed", kind="cross-repository", rows=[bounds])
        cross["references"][0]["projection"].update(case="routed", source_key=source_key)
        checkout = tmp_path / "owner"
        checkout.mkdir()
        witness = "witness_test.go"
        (checkout / witness).write_text(
            "package witness\nfunc TestSpec(t *testing.T) {}\nfunc TestPrior(t *testing.T) {}\n",
            encoding="utf-8",
        )
        paths = manifestlib._seal({"owner": [witness]}, "synthetic")
        manifestlib._write_lists(tmp_path, "move", paths)
        manifest = {
            "row": "move", "donor": {"repository": "donor", "sha": "synthetic"},
            "expectations": [specification, cross], "paths": paths,
            "patterns": [], "destinations": [
                {"kind": "case", "repository": "owner", "path": witness,
                 "case": case, "test": test, **bounds}
                for case, test in (("sample", "TestSpec"), ("routed", "TestPrior"))
            ],
        }
        manifest_path = tmp_path / "manifest.json"
        manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
        monkeypatch.setattr(manifestlib, "_reload_reference", lambda _tool, ref: (ref["projection"], None))
        kept = [
            "MANIFEST_RESULT case=sample row=row-a assertion=assert-a",
            "MANIFEST_INPUT raw=aa",
            "MANIFEST_FIELD field=kept expected=1 observed=1",
            "MANIFEST_FIELD field=empty expected= observed=",
        ]
        spec_records = kept + ["MANIFEST_FIELD field=extra expected=2 observed=2"]

        def run(args, **kwargs):
            if args[1] == "list":
                return subprocess.CompletedProcess(args, 0, stdout=witness + "\n", stderr="")
            test = args[args.index("-run") + 1].strip("^$")
            records = spec_records if test == "TestSpec" else [
                "MANIFEST_RESULT case=routed row=row-a assertion=assert-a",
                f"MANIFEST_INPUT raw={raw}",
                'MANIFEST_FIELD {"field":"value","expected":2,"observed":2}',
            ]
            events = [{"Action": "output", "Test": test, "Output": line + "\n"} for line in records]
            events.append({"Action": "pass", "Test": test})
            return subprocess.CompletedProcess(args, 0, stdout="\n".join(map(json.dumps, events)), stderr="")

        monkeypatch.setattr(manifestlib.subprocess, "run", run)
        assert manifestlib.compare(manifest_path, None, [("owner", checkout)]) == 0
        assert "compare: ok" in capsys.readouterr().out

        bad = "MANIFEST_FIELD field=extra" + incomplete
        spec_records = [bad, *kept] if before else [*kept, bad]
        status = manifestlib.compare(manifest_path, None, [("owner", checkout)])
        output = capsys.readouterr().out
        assert status != 0, output
        assert (
            "malformed-record case=sample row=row-a assertion=assert-a test=TestSpec "
            "marker=MANIFEST_FIELD count=1"
        ) in output
        assert "case=routed row=row-a result=pass" in output

    def test_specification_pin_conflicts_compare_nested_decimals_exactly(self, monkeypatch):
        monkeypatch.syspath_prepend(str(TOOL))
        import manifestlib

        def reference(value):
            blob = ('{"fields":{"value":' + value + '}}').encode()
            return {"role": "specification", "projection": manifestlib._projection_for("specification", blob)}

        def nested(number):
            return '{"readings":[{"n":' + number + '}]}'

        expectation = {"case": "sample", "kind": "specification"}
        value = nested("1.0000000000000003")
        baseline = reference(value)
        expectation["references"] = [baseline, reference(nested("1.00000000000000030"))]
        assert manifestlib._pin_conflict_errors(expectation) == []
        for different in (
            nested("1.00000000000000031"),
            nested('"1.0000000000000003"'),
            json.dumps(value),
        ):
            expectation["references"] = [baseline, reference(different)]
            assert manifestlib._pin_conflict_errors(expectation) == ["conflicting-pin: sample field: value"]

    def run_case(self, tmp_path, monkeypatch, expectation, diagnostics, *, difference=None, listed=True):
        monkeypatch.syspath_prepend(str(TOOL))
        import manifestlib

        path = tmp_path / "witness_test.go"
        path.write_text("package witness\nfunc TestWitness(t *testing.T) {}\n", encoding="utf-8")
        case = expectation["case"]
        entry = {
            "case": case, "row": "row-a", "assertion": "assert-a",
            "path": path.name, "test": "TestWitness",
        }
        output = (
            f"    witness_test.go:5: MANIFEST_RESULT case={case} row=row-a assertion=assert-a\n"
            f"{diagnostics}\n--- PASS: TestWitness (0.00s)\n"
        )
        calls = []

        def completed(args, **kwargs):
            calls.append(args[1])
            if args[1] == "list":
                files = path.name if listed else "other_test.go"
                return subprocess.CompletedProcess(args, 0, stdout=files + "\n", stderr="")
            if "-json" in args:
                # The routed kind reads the events of the named test; the same lines arrive as its output.
                events = [{"Action": "output", "Test": "TestWitness", "Output": line + "\n"}
                          for line in output.splitlines()]
                events.append({"Action": "pass", "Test": "TestWitness"})
                return subprocess.CompletedProcess(
                    args, 0, stdout="\n".join(json.dumps(event) for event in events) + "\n", stderr="",
                )
            return subprocess.CompletedProcess(args, 0, stdout=output, stderr="")

        monkeypatch.setattr(manifestlib.subprocess, "run", completed)
        manifest = {}
        if difference is not None:
            manifest["expected_differences"] = [{**difference, "reference": {"projection": difference}}]
            monkeypatch.setattr(manifestlib, "_reload_reference", lambda _tool, ref: (ref["projection"], None))
        messages = manifestlib._run_case(tmp_path, entry, expectation, manifest)
        if not listed:
            assert "test" not in calls, calls
        return messages

    def local_move(self, raw):
        return {
            "case": "sample", "kind": "local-move",
            "inputs": {"raw": raw},
            "references": [{
                "role": "donor-output",
                "projection": {"fields": {"value": 2}, "status": 0},
            }],
        }

    @pytest.mark.parametrize(("field", "pinned", "changed", "wrong_type"), [
        ("native.write_order", ["rate", "mode"], ["rate", "limit"], ["rate", None]),
        ("native.raw_words", ["0000", "0003"], ["0000", "0004"], ["0000", 3]),
    ])
    def test_specification_compares_structured_fields(
        self, tmp_path, monkeypatch, field, pinned, changed, wrong_type,
    ):
        expectation = {
            "case": "sample", "kind": "specification", "inputs": {"raw": "aa"},
            "references": [{
                "role": "specification",
                "projection": {"fields": {field: pinned, "native.scalar": 2}},
            }],
        }
        diagnostics = (
            "MANIFEST_INPUT raw=aa\n"
            "MANIFEST_FIELD field=native.scalar expected=2 observed=2"
        )

        def compare(expected, observed):
            payload = json.dumps({"field": field, "expected": expected, "observed": observed})
            return self.run_case(
                tmp_path, monkeypatch, expectation, f"{diagnostics}\nMANIFEST_FIELD {payload}",
            )

        matched = compare(pinned, pinned)
        assert matched[0].endswith("result=pass"), matched

        array_text = json.dumps(pinned, separators=(",", ":"))
        for expected, observed in (
            (pinned, pinned[::-1]),
            (pinned, changed),
            (pinned, wrong_type),
            (pinned, array_text),
            (changed, changed),
        ):
            rejected = compare(expected, observed)
            assert rejected[0].endswith("result=fail"), rejected
            assert any(line.startswith(f"field assertion=assert-a field={field} ") for line in rejected), rejected

        tokens = self.run_case(
            tmp_path, monkeypatch, expectation,
            f"{diagnostics}\nMANIFEST_FIELD field={field} expected={array_text} observed={array_text}",
        )
        assert tokens[0].endswith("result=fail"), tokens

        missing = self.run_case(tmp_path, monkeypatch, expectation, diagnostics)
        assert missing[0].endswith("result=fail"), missing
        assert f"missing-field assertion=assert-a field={field}" in missing

    def test_specification_compares_exact_released_evsecc_inputs(self, tmp_path, monkeypatch):
        monkeypatch.syspath_prepend(str(TOOL))
        import manifestlib

        operand = ROOT / "acceptance/vectors/current/eebusreg/bb05/spec/evsecc.json"
        blob = operand.read_bytes()
        projection = manifestlib._projection_for("specification", blob)
        inputs = manifestlib._inputs(projection["inputs"])
        expectation = {
            "case": json.loads(blob)["case"], "kind": "specification", "inputs": inputs,
            "references": [{"role": "specification", "projection": projection}],
        }
        fields = [
            "MANIFEST_FIELD " + json.dumps({"field": name, "expected": value, "observed": value})
            for name, value in projection["fields"].items()
        ]

        def compare(payload):
            diagnostics = "\n".join(["MANIFEST_INPUT " + payload, *fields])
            return self.run_case(tmp_path, monkeypatch, expectation, diagnostics)

        assert len(inputs["raw"]) == 706
        matched = compare(json.dumps(inputs, ensure_ascii=False))
        assert matched[0].endswith("result=pass"), matched

        changed_raw = inputs["raw"].replace("E7: überlast", "E7:überlast", 1)
        assert changed_raw != inputs["raw"]
        for key, changed in {
            "raw": changed_raw,
            "qualifiers": "unexpected qualifier",
            "clock": "different clock",
            "state": inputs["state"] + " ",
        }.items():
            rejected = compare(json.dumps({**inputs, key: changed}, ensure_ascii=False))
            assert rejected[0].endswith("result=fail"), rejected
            assert any(line.startswith("input-mismatch ") and f" field={key} " in line for line in rejected)

    def test_specification_rejects_malformed_structured_input(self, tmp_path, monkeypatch):
        inputs = {"raw": "aa", "qualifiers": "", "clock": "", "state": ""}
        expectation = {"case": "sample", "kind": "specification", "inputs": inputs}
        legacy = "MANIFEST_INPUT raw=aa"
        invalid_payloads = [
            '{"raw": "aa", raw=aa }',
            json.dumps([inputs]),
            json.dumps({key: value for key, value in inputs.items() if key != "state"}),
            *(json.dumps({**inputs, key: value}) for key, value in (
                ("raw", {"word": "aa"}), ("qualifiers", []), ("clock", 0), ("state", None),
            )),
        ]
        for payload in invalid_payloads:
            diagnostics = f"{legacy}\nMANIFEST_INPUT {payload}"
            rejected = self.run_case(tmp_path, monkeypatch, expectation, diagnostics)
            assert rejected[0].endswith("result=fail"), rejected
            assert any(line.startswith("input-mismatch ") for line in rejected), rejected

    def test_local_move_compares_equivalent_source_key_encodings(self, tmp_path, monkeypatch):
        expectation = self.local_move(r'{"group":1,"selector":"r\u00f6d"}')
        diagnostics = (
            'MANIFEST_INPUT raw={"selector": "röd", "group": 1}\n'
            'MANIFEST_FIELD {"field":"value","expected":2,"observed":2}'
        )
        matched = self.run_case(tmp_path, monkeypatch, expectation, diagnostics)
        assert matched[0].endswith("result=pass"), matched

    def test_local_move_accepts_only_the_approved_addition(self, tmp_path, monkeypatch):
        raw = '{"selector":"red"}'
        expectation = self.local_move(raw)
        difference = {
            "case": "sample", "field": "added", "old_present": False, "new": "present",
            "source": "prior and destination records", "approval": "approved addition",
        }
        diagnostics = (
            f"MANIFEST_INPUT raw={raw}\n"
            'MANIFEST_FIELD {"field":"value","expected":2,"observed":2}\n'
            'MANIFEST_FIELD {"field":"added","expected":"absent","observed":"present"}'
        )
        matched = self.run_case(tmp_path, monkeypatch, expectation, diagnostics, difference=difference)
        assert matched[0].endswith("result=pass"), matched

        unapproved = self.run_case(tmp_path, monkeypatch, expectation, diagnostics)
        assert unapproved[0].endswith("result=fail"), unapproved
        for wrong in (
            diagnostics.replace('"observed":"present"', '"observed":"other"'),
            diagnostics.replace('"expected":"absent"', '"expected":null'),
        ):
            rejected = self.run_case(tmp_path, monkeypatch, expectation, wrong, difference=difference)
            assert rejected[0].endswith("result=fail"), rejected

    @pytest.mark.parametrize("kind", ["local-move", "retained", "specification", "donor-backed"])
    def test_compare_matches_structured_approval(self, tmp_path, monkeypatch, kind):
        raw = '{"selector":"blue"}'
        old = {"count": "2", "labels": ["first", "second"]}
        new = {"count": "3", "labels": ["first", "second"]}
        expectation = {**self.local_move(raw), "kind": kind}
        expectation["references"][0]["projection"]["fields"] = {"value": old}
        if kind == "specification":
            expectation["references"][0]["role"] = "specification"
        difference = {
            "case": "sample", "field": "value", "old_present": True, "old": old, "new": new,
            "source": "synthetic output record", "approval": "approved transition",
        }

        def compare_value(observed, approval=difference):
            payload = json.dumps({"field": "value", "expected": old, "observed": observed})
            diagnostics = (
                "MANIFEST_INPUT " + json.dumps({"raw": raw, "qualifiers": "", "clock": "", "state": ""}) + "\n"
                if kind == "specification" else f"MANIFEST_INPUT raw={raw}\n"
            )
            return self.run_case(
                tmp_path, monkeypatch, expectation, diagnostics + f"MANIFEST_FIELD {payload}", difference=approval,
            )

        reordered = {"labels": ["first", "second"], "count": "3"}
        matched = compare_value(reordered)
        assert matched[0].endswith("result=pass"), matched
        for wrong in (
            {**new, "count": "4"},
            {**new, "count": 3},
            {**new, "labels": ["second", "first"]},
        ):
            rejected = compare_value(wrong)
            assert rejected[0].endswith("result=fail"), rejected
        missing = compare_value(reordered, None)
        assert missing[0].endswith("result=fail"), missing
        for field, wrong in (
            ("case", "other-case"),
            ("field", "other-field"),
            ("old_present", False),
            ("old", {**old, "count": 2}),
            ("new", {**new, "count": 3}),
        ):
            rejected = compare_value(reordered, {**difference, field: wrong})
            assert rejected[0].endswith("result=fail"), rejected

    @pytest.mark.parametrize("kind", ["local-move", "retained", "cross-repository"])
    def test_prior_output_approves_a_changed_string_value_as_written(self, tmp_path, monkeypatch, kind):
        raw = '{"selector":"blue"}'
        expectation = {**self.local_move(raw), "kind": kind}
        expectation["references"][0]["projection"]["fields"] = {"value": "prior"}
        diagnostics = (
            f"MANIFEST_INPUT raw={raw}\n"
            'MANIFEST_FIELD {"field":"value","expected":"prior","observed":"updated"}'
        )

        def approval(old, new):
            return {
                "case": "sample", "field": "value", "old_present": True, "old": old, "new": new,
                "source": "synthetic output record", "approval": "approved transition",
            }

        # A prior-output value is compared as its canonical JSON text, so the string transition
        # prior -> updated is approved as "prior" -> "updated", quotes included.
        matched = self.run_case(
            tmp_path, monkeypatch, expectation, diagnostics,
            difference=approval('"prior"', '"updated"'),
        )
        assert matched[0].endswith("result=pass"), matched
        # A bare word pair is not the canonical text of a string value.
        for wrong in (
            approval("prior", "updated"), approval('"prior"', '"other"'),
            approval('"other"', '"updated"'), approval("prior", '"updated"'),
        ):
            rejected = self.run_case(tmp_path, monkeypatch, expectation, diagnostics, difference=wrong)
            assert rejected[0].endswith("result=fail"), (wrong, rejected)
        # A witness value that itself contains quote characters serializes differently and does
        # not match the approval of the plain string.
        quoted = diagnostics.replace('"observed":"updated"', '"observed":"\\"updated\\""')
        rejected = self.run_case(
            tmp_path, monkeypatch, expectation, quoted, difference=approval('"prior"', '"updated"'),
        )
        assert rejected[0].endswith("result=fail"), rejected
        literal = self.run_case(
            tmp_path, monkeypatch, expectation, quoted,
            difference=approval('"prior"', '"\\"updated\\""'),
        )
        assert literal[0].endswith("result=pass"), literal
        unapproved = self.run_case(tmp_path, monkeypatch, expectation, diagnostics)
        assert unapproved[0].endswith("result=fail"), unapproved

    @pytest.mark.parametrize("kind", ["local-move", "retained", "cross-repository"])
    def test_prior_output_approves_a_numeric_transition_written_as_text(self, tmp_path, monkeypatch, kind):
        raw = '{"selector":"blue"}'
        expectation = {**self.local_move(raw), "kind": kind}
        diagnostics = (
            f"MANIFEST_INPUT raw={raw}\n"
            'MANIFEST_FIELD {"field":"value","expected":2,"observed":3}'
        )

        def approval(old, new):
            return {
                "case": "sample", "field": "value", "old_present": True, "old": old, "new": new,
                "source": "synthetic output record", "approval": "approved transition",
            }

        matched = self.run_case(
            tmp_path, monkeypatch, expectation, diagnostics, difference=approval("2", "3"),
        )
        assert matched[0].endswith("result=pass"), matched
        for wrong in (approval("2", "4"), approval("1", "3")):
            rejected = self.run_case(tmp_path, monkeypatch, expectation, diagnostics, difference=wrong)
            assert rejected[0].endswith("result=fail"), (wrong, rejected)

    @pytest.mark.parametrize("kind", ["local-move", "retained", "cross-repository"])
    def test_prior_output_numeric_approval_does_not_cover_a_string_observation(self, tmp_path, monkeypatch, kind):
        raw = '{"selector":"blue"}'
        expectation = {**self.local_move(raw), "kind": kind}

        def approval(old, new):
            return {
                "case": "sample", "field": "value", "old_present": True, "old": old, "new": new,
                "source": "synthetic output record", "approval": "approved transition",
            }

        def diagnostics(expected, observed):
            return (
                f"MANIFEST_INPUT raw={raw}\n"
                f'MANIFEST_FIELD {{"field":"value","expected":{expected},"observed":{observed}}}'
            )

        # A numeric 2 -> 3 approval does not cover a type change to the string "3", on either side.
        for expected, observed in (("2", '"3"'), ('"2"', "3"), ('"2"', '"3"')):
            rejected = self.run_case(
                tmp_path, monkeypatch, expectation, diagnostics(expected, observed),
                difference=approval("2", "3"),
            )
            assert rejected[0].endswith("result=fail"), (expected, observed, rejected)
        # A string transition is approved as its canonical JSON text; a bare word pair is not.
        worded = {**expectation, "references": [{
            "role": "donor-output", "projection": {"fields": {"value": "low"}, "status": 0},
        }]}
        words = self.run_case(
            tmp_path, monkeypatch, worded, diagnostics('"low"', '"high"'),
            difference=approval('"low"', '"high"'),
        )
        assert words[0].endswith("result=pass"), words
        bare = self.run_case(
            tmp_path, monkeypatch, worded, diagnostics('"low"', '"high"'),
            difference=approval("low", "high"),
        )
        assert bare[0].endswith("result=fail"), bare

    @pytest.mark.parametrize("kind", ["local-move", "retained", "cross-repository"])
    @pytest.mark.parametrize("approved", ["null", "true", "3"])
    def test_prior_output_field_addition_matches_the_exact_approved_string(
        self, tmp_path, monkeypatch, kind, approved,
    ):
        raw = '{"selector":"blue"}'
        expectation = {**self.local_move(raw), "kind": kind}
        addition = {
            "case": "sample", "field": "added", "old_present": False, "new": approved,
            "source": "synthetic output record", "approval": "approved addition",
        }

        def compare(observed):
            return self.run_case(
                tmp_path, monkeypatch, expectation,
                f"MANIFEST_INPUT raw={raw}\n"
                'MANIFEST_FIELD {"field":"value","expected":2,"observed":2}\n'
                f'MANIFEST_FIELD {{"field":"added","expected":"absent","observed":{observed}}}',
                difference=addition,
            )

        # The approved string matches the same JSON string, never the null, boolean or number it
        # spells, and never an absent or differently typed value.
        matched = compare(json.dumps(approved))
        assert matched[0].endswith("result=pass"), matched
        for wrong in (json.dumps(json.loads(approved)), json.dumps(approved + "x")):
            rejected = compare(wrong)
            assert rejected[0].endswith("result=fail"), (wrong, rejected)

    def test_compare_pins_old_value_from_structured_approval(self, tmp_path, monkeypatch):
        raw = '{"selector":"blue"}'
        expectation = self.local_move(raw)
        difference = {
            "case": "sample", "field": "ordered", "old_present": True, "old": ["2"], "new": ["3"],
            "source": "synthetic output record", "approval": "approved transition",
        }
        diagnostics = (
            f"MANIFEST_INPUT raw={raw}\n"
            'MANIFEST_FIELD {"field":"value","expected":2,"observed":2}\n'
            'MANIFEST_FIELD {"field":"ordered","expected":["2"],"observed":["3"]}'
        )
        matched = self.run_case(tmp_path, monkeypatch, expectation, diagnostics, difference=difference)
        assert matched[0].endswith("result=pass"), matched
        wrong = diagnostics.replace('"expected":["2"]', '"expected":[2]')
        rejected = self.run_case(tmp_path, monkeypatch, expectation, wrong, difference=difference)
        assert rejected[0].endswith("result=fail"), rejected

    @pytest.mark.parametrize(("old", "new", "old_text", "new_text", "wrong_type"), [
        ({"count": "2", "labels": ["first", "second"]}, {"count": "3", "labels": ["first", "second"]},
         '{"labels":["first","second"], "count":"2"}', '{"labels":["first","second"], "count":"3"}',
         '{"labels":["first","second"], "count":3}'),
        (["2", "first"], ["3", "first"], '["2", "first"]', '["3", "first"]', '[3, "first"]'),
        ("2", 3, '"2"', "3", '"3"'),
        (2, "3", "2", '"3"', "3"),
        ("red", None, '"red"', "null", '"null"'),
    ])
    def test_receipt_matches_structured_approval(
        self, tmp_path, monkeypatch, old, new, old_text, new_text, wrong_type,
    ):
        monkeypatch.syspath_prepend(str(TOOL))
        import manifestlib

        difference = {"case": "sample", "field": "value", "old_present": True, "old": old, "new": new}
        vector = {**difference, "source": "synthetic output record", "approval": "approved transition"}
        manifest = {
            "donor": {"repository": "donor", "sha": "prior"},
            "destinations": [{"kind": "case", "repository": "destination", "path": "witness_test.go"}],
            "expected_differences": [{**vector, "reference": {"projection": vector}}],
        }
        result = {
            "repository": "destination", "kind": "row", "case": "sample", "commit": "destination",
            "tested_donor_sha": "prior", "tested_destination_commit": "destination",
            "old_status": 0, "new_status": 0, "old_output": f"value={old_text}",
            "new_output": f"value={new_text}", "differences": [difference],
        }
        monkeypatch.setattr(manifestlib, "_reload_reference", lambda _tool, ref: (ref["projection"], None))
        monkeypatch.setattr(manifestlib.gitstore, "path_exists", lambda *_args: True)
        path = tmp_path / "receipt.json"
        path.write_text(json.dumps(manifest), encoding="utf-8")
        checkouts = {"destination": tmp_path}

        assert manifestlib.receipt(path, result, checkouts) == 0
        recorded = json.loads(path.read_text(encoding="utf-8"))
        assert recorded["receipts"][0]["outcome"] == "approved-difference"
        assert manifestlib._receipt_ok(recorded["receipts"][0], recorded)
        before = path.read_bytes()
        rejected = {**result, "new_output": f"value={wrong_type}"}
        assert manifestlib.receipt(path, rejected, checkouts) == 1
        assert path.read_bytes() == before

    @pytest.mark.parametrize(("approved", "matching", "wrong"), [
        ("null", "null", ['"null"', "nul", "x"]),
        ("true", "true", ['"true"', "false"]),
        ("3", "3", ['"3"', "3.0", "4"]),
        ("[1]", "[1]", ['"[1]"', "[1, 2]", "[ 1 ]"]),
        ('{"a":1,"b":2}', '{"a":1,"b":2}', ['{"b":2,"a":1}', '{"a":1,"b":3}']),
        ("present", "present", ['"present"', "other"]),
        ("a b", "a b", ['"a b"', "a b x"]),
    ])
    def test_receipt_field_addition_compares_a_string_approval_with_the_raw_text(
        self, tmp_path, monkeypatch, approved, matching, wrong,
    ):
        # A receipt compares a string approval with the text after `field=` as it is written.
        monkeypatch.syspath_prepend(str(TOOL))
        import manifestlib

        difference = {"case": "sample", "field": "added", "old_present": False, "old": None, "new": approved}
        vector = {**difference, "source": "synthetic output record", "approval": "approved addition"}
        manifest = {
            "donor": {"repository": "donor", "sha": "prior"},
            "destinations": [{"kind": "case", "repository": "destination", "path": "witness_test.go"}],
            "expected_differences": [{**vector, "reference": {"projection": vector}}],
        }
        result = {
            "repository": "destination", "kind": "row", "case": "sample", "commit": "destination",
            "tested_donor_sha": "prior", "tested_destination_commit": "destination",
            "old_status": 0, "new_status": 0, "old_output": "kept=1",
            "new_output": f"kept=1\nadded={matching}", "differences": [difference],
        }
        monkeypatch.setattr(manifestlib, "_reload_reference", lambda _tool, ref: (ref["projection"], None))
        monkeypatch.setattr(manifestlib.gitstore, "path_exists", lambda *_args: True)
        path = tmp_path / "receipt.json"
        path.write_text(json.dumps(manifest), encoding="utf-8")
        checkouts = {"destination": tmp_path}

        for text in wrong:
            before = path.read_bytes()
            rejected = {**result, "new_output": f"kept=1\nadded={text}"}
            assert manifestlib.receipt(path, rejected, checkouts) == 1, text
            assert path.read_bytes() == before
        assert manifestlib.receipt(path, result, checkouts) == 0
        recorded = json.loads(path.read_text(encoding="utf-8"))
        assert recorded["receipts"][0]["outcome"] == "approved-difference"

    def test_receipt_field_addition_keeps_a_number_approval_exact(self, tmp_path, monkeypatch):
        # A structured approval carries the JSON value itself: the number 3 matches the line `added=3`
        # and never the string line `added="3"`.
        monkeypatch.syspath_prepend(str(TOOL))
        import manifestlib

        for approved, matching, wrong in ((3, "3", '"3"'), (None, "null", '"null"')):
            difference = {"case": "sample", "field": "added", "old_present": False, "old": None, "new": approved}
            vector = {**difference, "source": "synthetic output record", "approval": "approved addition"}
            manifest = {
                "donor": {"repository": "donor", "sha": "prior"},
                "destinations": [{"kind": "case", "repository": "destination", "path": "witness_test.go"}],
                "expected_differences": [{**vector, "reference": {"projection": vector}}],
            }
            result = {
                "repository": "destination", "kind": "row", "case": "sample", "commit": "destination",
                "tested_donor_sha": "prior", "tested_destination_commit": "destination",
                "old_status": 0, "new_status": 0, "old_output": "kept=1",
                "new_output": f"kept=1\nadded={matching}", "differences": [difference],
            }
            monkeypatch.setattr(manifestlib, "_reload_reference", lambda _tool, ref: (ref["projection"], None))
            monkeypatch.setattr(manifestlib.gitstore, "path_exists", lambda *_args: True)
            path = tmp_path / f"receipt-{matching}.json"
            path.write_text(json.dumps(manifest), encoding="utf-8")
            checkouts = {"destination": tmp_path}
            rejected = {**result, "new_output": f"kept=1\nadded={wrong}"}
            assert manifestlib.receipt(path, rejected, checkouts) == 1, wrong
            assert manifestlib.receipt(path, result, checkouts) == 0, matching

    def test_committed_receipt_with_added_json_text_is_accepted(self, monkeypatch):
        # The published receipt records 60 added fields whose approvals are strings that spell JSON.
        monkeypatch.syspath_prepend(str(TOOL))
        import manifestlib

        # The tree holds the referenced files. Every reload still checks them against the recorded digest.
        monkeypatch.setattr(
            manifestlib.gitstore, "read_blob",
            functools.lru_cache(maxsize=None)(lambda _repo, _revision, path: (ROOT / path).read_bytes()),
        )
        manifest = manifestlib.load_json(PRODUCT_MANIFESTS / "EE05.json")
        receipt = manifest["receipts"][62]
        assert receipt["case"] == "vaillant-poller-cache-hydrated-partial-reads"
        assert receipt["kind"] == "whole-session"
        added = [
            item for item in receipt["differences"]
            if not item["old_present"] and isinstance(item["new"], str)
        ]
        assert len(added) == 60
        assert all(isinstance(json.loads(item["new"]), (dict, list, int, float, bool, type(None))) for item in added)
        # _approved skips the vectors of other cases, so only this case's vectors are kept for speed.
        manifest["expected_differences"] = [
            item for item in manifest["expected_differences"] if item["case"] in (receipt["case"], "*")
        ]
        assert manifestlib._receipt_ok(receipt, manifest)

    def test_receipt_preserves_string_field_removal(self, tmp_path, monkeypatch):
        monkeypatch.syspath_prepend(str(TOOL))
        import manifestlib

        difference = {"case": "sample", "field": "value", "old_present": True, "old": "red", "new": None}
        vector = {**difference, "source": "synthetic output record", "approval": "approved removal"}
        manifest = {
            "donor": {"repository": "donor", "sha": "prior"},
            "destinations": [{"kind": "case", "repository": "destination", "path": "witness_test.go"}],
            "expected_differences": [{**vector, "reference": {"projection": vector}}],
        }
        result = {
            "repository": "destination", "kind": "row", "case": "sample", "commit": "destination",
            "tested_donor_sha": "prior", "tested_destination_commit": "destination",
            "old_status": 0, "new_status": 0, "old_output": "value=red", "new_output": "",
            "differences": [difference],
        }
        monkeypatch.setattr(manifestlib, "_reload_reference", lambda _tool, ref: (ref["projection"], None))
        monkeypatch.setattr(manifestlib.gitstore, "path_exists", lambda *_args: True)
        path = tmp_path / "receipt.json"
        path.write_text(json.dumps(manifest), encoding="utf-8")
        checkouts = {"destination": tmp_path}

        assert manifestlib.receipt(path, result, checkouts) == 0
        recorded = json.loads(path.read_text(encoding="utf-8"))
        assert recorded["receipts"][0]["outcome"] == "approved-difference"
        assert manifestlib._receipt_ok(recorded["receipts"][0], recorded)
        before = path.read_bytes()
        for rejected in ({**result, "old_output": "value=blue"}, {**result, "new_output": "value=null"}):
            assert manifestlib.receipt(path, rejected, checkouts) == 1
            assert path.read_bytes() == before

    def test_local_move_rejects_witness_file_excluded_from_test_build(self, tmp_path, monkeypatch):
        raw = '{"selector":"red"}'
        expectation = self.local_move(raw)
        diagnostics = (
            f"MANIFEST_INPUT raw={raw}\n"
            'MANIFEST_FIELD {"field":"value","expected":2,"observed":2}'
        )
        excluded = self.run_case(tmp_path, monkeypatch, expectation, diagnostics, listed=False)
        assert excluded == ["not-executed case=sample row=row-a assertion=assert-a test=TestWitness"], excluded

    def test_local_move_preserves_whitespace_in_source_key(self, tmp_path, monkeypatch):
        raw = '{"selector":"red row qualifiers=literal"}'
        expectation = {
            "case": "sample", "kind": "local-move",
            "inputs": {"raw": raw, "qualifiers": "q"},
            "references": [{
                "role": "donor-output",
                "projection": {"fields": {"value": 2}, "status": 0},
            }],
        }
        diagnostics = (
            f"    witness_test.go:6: MANIFEST_INPUT raw={raw} qualifiers=q\n"
            '    witness_test.go:7: MANIFEST_FIELD {"field":"value","expected":2,"observed":2}'
        )
        matched = self.run_case(tmp_path, monkeypatch, expectation, diagnostics)
        assert matched[0].endswith("result=pass"), matched

        wrong = self.run_case(tmp_path, monkeypatch, expectation, diagnostics.replace("red row", "red lane"))
        assert wrong[0].endswith("result=fail"), wrong
        assert any("input-mismatch" in line and "field=raw" in line for line in wrong), wrong

    def test_new_binding_rejects_unpinned_caller_metadata(self, tmp_path, monkeypatch):
        references = [
            {"role": "specification", "projection": {"fields": {"native.value": "25.0"}}},
            {"role": "new-binding", "projection": {"key": "temperature", "subject": "average", "value": "298.15"}},
        ]
        expectation = {"case": "sample", "kind": "binding", "inputs": {"raw": "aa"}, "references": references}
        diagnostics = (
            "MANIFEST_INPUT raw=aa\n"
            "MANIFEST_FIELD field=native.value expected=25.0 observed=25.0\n"
            "MANIFEST_FIELD field=binding.key expected=temperature observed=temperature\n"
            "MANIFEST_FIELD field=binding.subject expected=average observed=average\n"
            "MANIFEST_FIELD field=binding.value expected=298.15 observed=298.15"
        )
        template_free = self.run_case(tmp_path, monkeypatch, expectation, diagnostics)
        assert template_free[0].endswith("result=pass"), template_free

        with_meta = diagnostics + "\nMANIFEST_META origin=recorded quality=good source=caller timing=t0 provenance=pinned"
        unpinned = self.run_case(tmp_path, monkeypatch, expectation, with_meta)
        assert unpinned[0].endswith("result=fail"), unpinned
        assert any("template-mismatch" in line and "caller-template" in line for line in unpinned), unpinned

        pinned_expectation = {**expectation, "references": references + [{
            "role": "caller-template",
            "projection": {"origin": "recorded", "quality": "good", "source": "caller", "timing": "t0", "provenance": "pinned"},
        }]}
        pinned = self.run_case(tmp_path, monkeypatch, pinned_expectation, with_meta)
        assert pinned[0].endswith("result=pass"), pinned

        wrong = self.run_case(tmp_path, monkeypatch, pinned_expectation, with_meta.replace("quality=good", "quality=bad"))
        assert wrong[0].endswith("result=fail"), wrong
        assert any("field=template.quality expected=good observed=bad" in line for line in wrong), wrong


class CompareTimeoutPolicyTest(unittest.TestCase):
    def test_long_destination_run_is_compared(self) -> None:
        """A destination run is not cut off, and its field result is kept."""
        if str(TOOL) not in sys.path:
            sys.path.insert(0, str(TOOL))
        import manifestlib

        calls: list[tuple[list[str], bool]] = []

        def fake_run(args, **kwargs):
            argv = [str(arg) for arg in args]
            calls.append((argv, "timeout" in kwargs))
            capped = "timeout" in kwargs or any(
                arg == "-timeout" or arg.startswith("-timeout=") for arg in argv
            )
            if capped:
                raise subprocess.TimeoutExpired(cmd=args, timeout=kwargs.get("timeout") or 60)
            env = kwargs.get("env") or {}
            test_name = ""
            if "-run" in argv:
                test_name = argv[argv.index("-run") + 1].strip("^$")
            case = env.get("MANIFEST_CASE", "")
            row = env.get("MANIFEST_ROW", "")
            assertion = env.get("MANIFEST_ASSERTION", "")
            stdout = (
                f"--- PASS: {test_name}\n"
                f"MANIFEST_RESULT case={case} row={row} assertion={assertion}\n"
                f"MANIFEST_INPUT raw={env.get('MANIFEST_RAW', '')} "
                f"qualifiers={env.get('MANIFEST_QUALIFIERS', '')} "
                f"clock={env.get('MANIFEST_CLOCK', '')} "
                f"state={env.get('MANIFEST_STATE', '')}\n"
                "MANIFEST_FIELD field=reading expected=230 observed=230\n"
            )
            return subprocess.CompletedProcess(args, 0, stdout=stdout, stderr="")

        def fake_reload(_tool, recorded):
            projection = recorded.get("projection")
            if not isinstance(projection, dict):
                return None, "unavailable: fixture"
            return projection, None

        inputs = {"raw": "aa", "qualifiers": "q", "clock": "t0", "state": "idle"}
        manifest = {
            "row": "slow-row",
            "expectations": [{
                "case": "slow-case",
                "kind": "donor-backed",
                "inputs": inputs,
                "references": [{
                    "role": "donor-output",
                    "projection": {"fields": {"reading": "230"}},
                }],
                "rows": [],
            }],
            "expected_differences": [],
            "assertions": [],
            "destinations": [
                {
                    "kind": "assertion",
                    "name": "moved-assert",
                    "function": "TestMovedReplay",
                    "test": "TestMovedReplay",
                    "path": "session/moved_test.go",
                },
                {
                    "kind": "case",
                    "case": "slow-case",
                    "row": "slow-row",
                    "assertion": "slow-assert",
                    "test": "TestSlowReplay",
                    "path": "session/replay_test.go",
                },
            ],
            "patterns": [],
        }
        with tempfile.TemporaryDirectory(prefix="qq06-long-run-") as directory:
            path = Path(directory) / "slow.json"
            path.write_text(json.dumps(manifest), encoding="utf-8")
            buffer = io.StringIO()
            with ExitStack() as stack:
                stack.enter_context(patch.object(manifestlib.subprocess, "run", fake_run))
                stack.enter_context(patch.object(manifestlib, "_reload_reference", fake_reload))
                with redirect_stdout(buffer):
                    code = manifestlib.compare(path, Path(directory))
            text = buffer.getvalue()
        self.assertEqual(code, 0, text)
        self.assertIn("compare: ok", text)
        self.assertIn("assertion=moved-assert", text)
        self.assertIn("assertion=slow-assert", text)
        self.assertIn("result=pass", text)
        self.assertIn(
            "field assertion=slow-assert field=reading expected=230 observed=230",
            text,
        )
        self.assertFalse(any(line.startswith("timeout") for line in text.splitlines()), text)
        self.assertEqual(len(calls), 2, calls)
        invoked = []
        for argv, has_timeout in calls:
            self.assertFalse(has_timeout, argv)
            self.assertFalse(
                any(arg == "-timeout" or arg.startswith("-timeout=") for arg in argv),
                argv,
            )
            invoked.append(argv[argv.index("-run") + 1])
        self.assertEqual(invoked, ["^TestMovedReplay$", "^TestSlowReplay$"])
        readme = (TOOL / "README.md").read_text(encoding="utf-8")
        self.assertIn("go test -count=1 -v -run ^<TestName>$ <package>", readme)
        self.assertNotIn("-timeout", readme)


def _closure():
    if str(TOOL) not in sys.path:
        sys.path.insert(0, str(TOOL))
    import closure

    return closure


def _donor(root: Path, files: dict[str, str]) -> str:
    """A committed synthetic donor with the package ``p``."""
    root.mkdir(parents=True, exist_ok=True)
    (root / "go.mod").write_text("module example.test\n", encoding="utf-8")
    for rel, text in files.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    git(root, "init", "-b", "main")
    git(root, "add", "-A")
    git(root, "commit", "-m", "fixture")
    return git_out(root, "rev-parse", "HEAD")


def _whole_file(root: Path, files: dict[str, str], moved=("p/moved.go",)):
    revision = _donor(root, files)
    with patch.dict(os.environ, tool_env()):
        return _closure().analyze(root, revision, list(moved))


class TestMultiVariableDeclarations:
    @pytest.mark.parametrize(("declaration", "name"), [
        ("var a, b = 1, 2", "b"),
        ("var a, b int", "b"),
        ("const a, b = 1, 2", "b"),
        ("var (\n\ta, b = 1, 2\n)", "b"),
        ("var (\n\tfirst = \"x\"\n\ta, b = \"y\", `z`\n)", "b"),
        ("var (\n\tfirst = 1.\n\ta, b = 'y', 2\n)", "b"),
        ("const (\n\tfirst, second = iota, iota\n\ta, b\n)", "b"),
        ("var (first = 1; a, b = 2, 3)", "b"),
        ("var a,\n\tb = 1, 2", "b"),
        ("var (\n\ta,\n\tb = 1, 2\n)", "b"),
    ])
    def test_a_later_name_of_a_declaration_is_a_dependency(self, tmp_path, declaration, name):
        facts = _whole_file(tmp_path / "donor", {
            "p/stay.go": f"package p\n\n{declaration}\n",
            "p/moved.go": f"package p\n\nfunc Read() any {{ return {name} }}\n",
        })
        assert facts.outside_uses == [name]

    def test_names_that_are_not_declared_by_the_package_are_not_added(self):
        closure = _closure()
        local = "package p\n\nfunc f() {\n\tvar x, y int\n\t_, _ = x, y\n}\n"
        assert "y" not in closure.declarations(local)
        continued = (
            "package p\n\nvar (\n\tlist = []int{\n\t\tone, two,\n\t}\n"
            "\tsum = one +\n\t\tthree\n\ta, b, c = one,\n\t\tfour, five\n)\n"
        )
        names = closure.declarations(continued)
        assert {"list", "sum", "a", "b", "c"} <= names
        assert not {"two", "five"} & names
        assert "_" not in closure.declarations("package p\n\nvar a, _ = 1, 2\n")


INIT_MOVED = """package p

type registry struct{ names []string }

func (r *registry) Add(name string) { r.names = append(r.names, name) }

var Value int
var Table = map[string]int{}
var Items []*int
var Registry registry

func Register(n int) { Value = n }

func Read() int { return Value }

func Set(target *int) { *target = 1 }
"""


class TestPackageInitialization:
    @pytest.mark.parametrize(("body", "written"), [
        ("func init() { Value = 42 }", "Value"),
        ("func init() { Value += 1 }", "Value"),
        ("func init() { Value++ }", "Value"),
        ("func init() { Table[\"a\"] = 1 }", "Table"),
        ("func init() { *Items[0] = 1 }", "Items"),
        ("func init() { delete(Table, \"a\") }", "Table"),
        ("func init() { Set(&Value) }", "Value"),
        ("func init() { Registry.Add(\"a\") }", "Registry"),
        ("func init() { for _, Value = range []int{1} {} }", "Value"),
        ("func init() { func() { Value = 1 }() }", "Value"),
        ("func init() { setup() }\nfunc setup() { deeper() }\nfunc deeper() { Value = 1 }", "Value"),
        ("func init() { Register(3) }", "Value"),
        ("var _ = func() int { Value = 42; return 0 }()", "Value"),
        ("var _ = seed()\nfunc seed() int { Table[\"a\"] = 1; return 0 }", "Table"),
    ])
    def test_initialization_outside_the_move_that_writes_moved_state(self, tmp_path, body, written):
        facts = _whole_file(tmp_path / "donor", {
            "p/moved.go": INIT_MOVED,
            "p/init.go": f"package p\n\n{body}\n",
        })
        assert facts.outside_inits == [f"outside-init: p/init.go {written}"]

    @pytest.mark.parametrize("body", [
        "var kept = map[string]func() int{}\nfunc init() { kept[\"x\"] = Read }",
        "var copyOf int\nfunc init() { copyOf = Value }",
        "var copyOf = Read()",
        "func init() { Value := 1; Value = 2; _ = Value }",
        "var alias = &Value",
        "var kept []func()\nfunc init() { kept = append(kept, func() { Value = 1 }) }",
        "func unused() { Value = 1 }",
    ])
    def test_initialization_that_leaves_moved_state_alone_is_accepted(self, tmp_path, body):
        facts = _whole_file(tmp_path / "donor", {
            "p/moved.go": INIT_MOVED,
            "p/init.go": f"package p\n\n{body}\n",
        })
        assert facts.outside_inits == []

    def test_initialization_in_a_test_or_a_moved_file_is_accepted(self, tmp_path):
        facts = _whole_file(tmp_path / "donor", {
            "p/moved.go": INIT_MOVED,
            "p/init.go": "package p\n\nfunc init() { Value = 42 }\n",
            "p/init_test.go": "package p\n\nfunc init() { Value = 7 }\n",
        }, moved=("p/moved.go", "p/init.go"))
        assert facts.outside_inits == []
        assert facts.outside_uses == []

    def test_generation_refuses_the_move_and_writes_nothing(self, tmp_path):
        repo = Repo(tmp_path / "donor")
        repo.build()
        repo.write("closure/init/moved.go", "package sample\n\nvar Value int\n\nfunc Read() int { return Value }\n")
        repo.write("closure/init/init.go", "package sample\n\nfunc init() { Value = 42 }\n")
        git(repo.root, "add", "closure/init")
        git(repo.root, "commit", "-m", "init donor")
        repo.sha = git_out(repo.root, "rev-parse", "HEAD")
        alone = repo.base("init-alone", moves=[repo.move("closure/init/moved.go", "engine/moved.go")])
        refused = repo.generate(alone)
        assert refused.returncode != 0, detail(refused)
        assert refused.stdout == "outside-init: closure/init/init.go Value\n", detail(refused)
        assert not repo.manifest_path("init-alone").exists()
        both = repo.base("init-both", moves=[
            repo.move("closure/init/moved.go", "engine/moved.go"),
            repo.move("closure/init/init.go", "engine/split.go"),
        ])
        generated = repo.generate(both)
        assert generated.returncode == 0, detail(generated)
        checked = repo.check("init-both")
        assert checked.returncode == 0, detail(checked)

    def symbol_inits(self, root, files, symbols):
        revision = _donor(root, files)
        moves = [{"package": "p", "path": path, "symbol": name} for path, name in symbols]
        with patch.dict(os.environ, tool_env()):
            facts = _closure().analyze_symbols(root, revision, moves, [])
        assert facts.errors == [] and facts.outside_uses == [], (facts.errors, facts.outside_uses)
        return facts.outside_inits

    @pytest.mark.parametrize("body", [
        "func init() { Value = 42 }",
        "var _ = seed()\nfunc seed() int { Value = 42; return 0 }",
        "type setter struct{}\nfunc (setter) set() { Value = 42 }\nfunc init() { setter{}.set() }",
        "//go:build windows\n\npackage p\n\nfunc init() { Value = 42 }",
    ])
    def test_a_symbol_move_refuses_initialization_that_stays(self, tmp_path, body):
        source = body if "package p" in body else f"package p\n\n{body}"
        found = self.symbol_inits(tmp_path / "donor", {
            "p/moved.go": "package p\n\nvar Value int\n",
            "p/init.go": source + "\n",
        }, [("p/moved.go", "Value")])
        assert found == ["outside-init: p/init.go Value"]

    def test_a_symbol_move_takes_the_initialization_of_what_moves_whole(self, tmp_path):
        whole = "package p\n\nvar Value int\n\nfunc init() { Value = 42 }\n"
        assert self.symbol_inits(tmp_path / "whole", {"p/moved.go": whole}, [("p/moved.go", "Value")]) == []
        partly = whole + "\nfunc Stays() {}\n"
        assert self.symbol_inits(tmp_path / "partly", {"p/moved.go": partly}, [("p/moved.go", "Value")]) == [
            "outside-init: p/moved.go Value",
        ]
        specification = "package p\n\nvar Value = func() int { return 1 }()\n\nfunc Stays() {}\n"
        assert self.symbol_inits(
            tmp_path / "specification", {"p/moved.go": specification}, [("p/moved.go", "Value")],
        ) == []


PLATFORM_INIT = "package p\n\nfunc init() { setup() }\n"
PLATFORM_WRITES = "package p\n\nfunc setup() { Value = 42 }\n"
PLATFORM_IDLE = "package p\n\nfunc setup() {}\n"


class TestInitializationAcrossBuilds:
    @pytest.mark.parametrize("files", [
        {"p/init.go": PLATFORM_INIT, "p/s_linux.go": PLATFORM_WRITES, "p/s_windows.go": PLATFORM_IDLE},
        {"p/init.go": PLATFORM_INIT, "p/s_linux.go": PLATFORM_IDLE, "p/s_windows.go": PLATFORM_WRITES},
        {
            "p/init.go": "//go:build windows || linux\n\n" + PLATFORM_INIT,
            "p/idle.go": "//go:build linux\n\n" + PLATFORM_IDLE,
            "p/writes.go": "//go:build !linux\n\n" + PLATFORM_WRITES,
        },
    ], ids=["linux-writes", "windows-writes", "not-the-first-build"])
    def test_a_write_in_any_build_of_the_initialization_is_reported(self, tmp_path, files):
        donor = {"p/moved.go": "package p\n\nvar Value int\n", **files}
        written = ["outside-init: p/init.go Value"]
        assert _whole_file(tmp_path / "whole", donor).outside_inits == written
        symbol = TestPackageInitialization().symbol_inits(
            tmp_path / "symbol", donor, [("p/moved.go", "Value")],
        )
        assert symbol == written

    def test_a_write_in_a_build_without_the_initialization_is_accepted(self, tmp_path):
        donor = {
            "p/moved.go": "package p\n\nvar Value int\n",
            "p/init_linux.go": PLATFORM_INIT,
            "p/s_linux.go": PLATFORM_IDLE,
            "p/s_windows.go": PLATFORM_WRITES,
        }
        assert _whole_file(tmp_path / "whole", donor).outside_inits == []
        assert TestPackageInitialization().symbol_inits(
            tmp_path / "symbol", donor, [("p/moved.go", "Value")],
        ) == []

    def test_a_symbol_move_follows_a_method_of_another_build(self, tmp_path):
        assert TestPackageInitialization().symbol_inits(tmp_path / "donor", {
            "p/moved.go": "package p\n\nvar Value int\n",
            "p/init.go": "package p\n\ntype setter struct{}\n\nfunc init() { setter{}.set() }\n",
            "p/s_linux.go": "package p\n\nfunc (setter) set() {}\n",
            "p/s_windows.go": "package p\n\nfunc (setter) set() { Value = 42 }\n",
        }, [("p/moved.go", "Value")]) == ["outside-init: p/init.go Value"]

    def test_a_line_directive_does_not_rename_a_moved_file(self, tmp_path):
        donor = {
            "p/moved.go": "//line gram.y:2\npackage p\n\nvar Value int\n\nfunc init() { Value = 1 }\n",
        }
        assert _whole_file(tmp_path / "whole", donor).outside_inits == []


class TestLocalBindings:
    @pytest.mark.parametrize("moved", [
        "func Read() int { Default := 2; return Default }",
        "func Read() int { var Default = 2; return Default }",
        "func Read() int { const Default = 2; return Default }",
        "func Read() int { type Default int; return int(Default(2)) }",
        "func Read(Default int) int { return Default }",
        "func Read() (Default int) { Default = 2; return }",
        "type box struct{}\nfunc (Default box) Read() box { return Default }",
        "func Read() (n int) { for _, Default := range []int{1} { n += Default }; return }",
        "func Read() int { return func(Default int) int { return Default }(1) }",
        "func Read(v any) any { switch Default := v.(type) { case int: return Default }; return nil }",
        "func Read[Default any](v Default) Default { return v }",
        "func Read() { Default: for { break Default } }",
        "var Read = func(Default int) int { return Default }",
        "func Read() int {\n\ttext := \"é✓\"\n\tDefault := len(text)\n\treturn Default\n}",
    ])
    def test_a_local_binding_is_not_a_package_dependency(self, tmp_path, moved):
        facts = _whole_file(tmp_path / "donor", {
            "p/stay.go": "package p\n\nconst Default = 1\n",
            "p/moved.go": f"package p\n\n{moved}\n",
        })
        assert facts.outside_uses == []

    @pytest.mark.parametrize("moved", [
        "func Read() int { n := Default; Default := 2; return n + Default }",
        "func Read() int { Default := Default + 1; return Default }",
        "func Read() int { { Default := 2; _ = Default }; return Default }",
        "func Read(Default int) int { return Default }\nfunc Other() int { return Default }",
    ])
    def test_a_use_outside_the_scope_of_the_binding_stays_a_dependency(self, tmp_path, moved):
        facts = _whole_file(tmp_path / "donor", {
            "p/stay.go": "package p\n\nconst Default = 1\n",
            "p/moved.go": f"package p\n\n{moved}\n",
        })
        assert facts.outside_uses == ["Default"]

    def test_without_go_a_package_with_other_declarations_is_not_judged(self, tmp_path):
        closure = _closure()
        moved = "package p\n\nfunc Read() int { return 1 }\n"
        for name, files in (
            ("alone", {"p/moved.go": moved}),
            ("beside", {"p/moved.go": moved, "p/init.go": "package p\n\nfunc init() {}\n"}),
        ):
            revision = _donor(tmp_path / name, files)
            with patch.object(closure.shutil, "which", return_value=None):
                if name == "alone":
                    assert closure.analyze(tmp_path / name, revision, ["p/moved.go"]).outside_uses == []
                else:
                    with pytest.raises(ValueError, match="^go-resolver: "):
                        closure.analyze(tmp_path / name, revision, ["p/moved.go"])

    def test_symbol_uses_and_donor_tests_read_the_same_bindings(self, tmp_path):
        facts = _whole_file(tmp_path / "donor", {
            "p/stay.go": "package p\n\nfunc Stay() int { return 1 }\n",
            "p/moved.go": (
                "package p\n\nfunc Helper() int { return 1 }\n\n"
                "func Read() int { Helper := 2; return Helper }\n"
            ),
            "p/host_test.go": (
                "package p\n\nimport \"testing\"\n\n"
                "func TestHost(t *testing.T) {\n"
                "\tif Stay() != 1 {\n\t\tt.Fatal(\"assertion=stay\")\n\t}\n"
                "\tStay := func() int { return 1 }\n"
                "\tif Stay()+Read() != 2 {\n\t\tt.Fatal(\"assertion=moved\")\n\t}\n"
                "}\n"
            ),
        })
        assert facts.symbol_uses["Read"] == []
        checks = {item.name: item for item in facts.tests[0].assertions}
        assert checks["moved"].uses == {"Read"}
        assert checks["stay"].uses == {"Stay"}


class TestOutputStructure:
    OLD = "reading=230\nexecution_status=0\n"

    def residual(self, old, new):
        if str(TOOL) not in sys.path:
            sys.path.insert(0, str(TOOL))
        import manifestlib

        return manifestlib._output_delta(old, new)[1]

    @pytest.mark.parametrize(("old", "new"), [
        (OLD, "execution_status=1\nreading=230"),
        (OLD, "execution_status=1\nreading=230\n"),
        (OLD, "reading=230\nexecution_status=1"),
        ("reading=230\nexecution_status=0", "reading=230\nexecution_status=1\n"),
        (OLD, "reading=230\r\nexecution_status=1\n"),
        (OLD, "reading=230\nexecution_status=1\r\n"),
        (OLD, "reading=230\r\nexecution_status=1\r\n"),
        (OLD, "reading=230\nadded=1\r\nexecution_status=1\n"),
        ("note\nreading=1\n", "reading=2\nnote\n"),
        ("a=1\nb=1\nc=1\n", "b=1\na=2\nc=1\n"),
        ("a=1\r\nb=1\n", "a=2\nb=1\n"),
    ])
    def test_order_and_line_endings_are_not_part_of_an_approved_change(self, old, new):
        assert self.residual(old, new)

    @pytest.mark.parametrize(("old", "new"), [
        (OLD, "reading=230\nexecution_status=1\n"),
        (OLD, "added=1\nreading=230\nexecution_status=1\n"),
        (OLD, "reading=230\nadded=1\nexecution_status=1\n"),
        (OLD, "reading=230\nexecution_status=1\nadded=1\n"),
        (OLD, "execution_status=1\n"),
        ("kept=1", "kept=1\nadded=1"),
        ("kept=1", "added=1\nkept=1"),
        ("kept=1\ngone=1", "kept=1"),
        ("gone=1\nkept=1", "kept=1"),
        ("", "added=1\n"),
        ("gone=1\n", ""),
        ("a=1\r\nb=1\r\n", "a=2\r\nadded=1\r\nb=1\r\n"),
    ])
    def test_field_substitutions_additions_and_removals_keep_the_structure(self, old, new):
        assert not self.residual(old, new)


class TestReceiptStatusAndOutput:
    def published(self, tmp_path, vector):
        repo = Repo(tmp_path / "donor")
        repo.build()
        spec = repo.base(
            "status-receipt",
            moves=[repo.move("closure/closed/moved.go", "engine/moved.go")],
            expected_differences=[repo.difference(vector)],
        )
        generated = repo.generate(spec)
        assert generated.returncode == 0, detail(generated)
        return repo

    def delete(self, repo, manifest):
        return repo.deletion({
            "row": "GG13", "donor_sha": repo.sha, "ledger_commit": repo.sha,
            "manifests": [str(manifest)], "grants": [], "reserves": [], "live_inputs": [],
        })

    def test_an_accepted_status_transition_is_accepted_when_consumed(self, tmp_path):
        repo = self.published(tmp_path, "vec/diff-status.json")
        for kind, commit in (("row", repo.merged), ("whole-session", repo.integrated)):
            body = repo.result("ebusgo", kind, commit, old_status=0, new_status=1)
            published = repo.receipt("status-receipt", body, repo.dest, "ebusgo")
            assert published.returncode == 0, detail(published)
        deleted = self.delete(repo, repo.manifest_path("status-receipt"))
        assert deleted.returncode == 0, detail(deleted)

    @pytest.mark.parametrize(("case", "old", "new"), [
        ("case-B", 0, 1),
        ("case-A", 2, 1),
        ("case-A", 0, 2),
    ])
    def test_an_unapproved_status_is_refused_at_both_ends(self, tmp_path, case, old, new):
        repo = self.published(tmp_path, "vec/diff-status-case-a.json")
        body = repo.result("ebusgo", "row", repo.merged, old_status=old, new_status=new)
        body["case"] = case
        refused = repo.receipt("status-receipt", body, repo.dest, "ebusgo")
        assert refused.returncode != 0, detail(refused)
        assert "unapproved-difference: execution_status" in refused.stdout
        planted = repo.manifest("status-receipt")
        planted["receipts"] = [{
            "repository": "ebusgo", "kind": kind, "case": case, "donor_sha": repo.sha,
            "destination_commit": commit, "old_status": old, "new_status": new,
            "old_output": "same", "new_output": "same", "differences": [], "compared": [],
            "outcome": "approved-difference",
        } for kind, commit in (("row", repo.merged), ("whole-session", repo.integrated))]
        path = repo.manifest_path("status-planted")
        path.write_text(json.dumps(planted), encoding="utf-8")
        deleted = self.delete(repo, path)
        assert "missing-receipt: closure/closed/moved.go" in deleted.stdout, detail(deleted)

    def test_a_reordered_output_is_not_published_under_a_status_approval(self, tmp_path):
        repo = self.published(tmp_path, "vec/diff-status.json")
        status = {"case": "*", "field": "execution_status", "old_present": True, "old": "0", "new": "1"}
        body = repo.result("ebusgo", "row", repo.merged, old_status=0, new_status=1, differences=[status])
        body["old_output"] = "reading=230\nexecution_status=0\n"
        body["new_output"] = "execution_status=1\nreading=230"
        before = repo.manifest_path("status-receipt").read_bytes()
        refused = repo.receipt("status-receipt", body, repo.dest, "ebusgo")
        assert refused.returncode != 0, detail(refused)
        assert refused.stdout == "unapproved-difference: output\n", detail(refused)
        assert repo.manifest_path("status-receipt").read_bytes() == before


class TestEveryOccurrence:
    run_case = TestManifestCaseOutput.run_case
    EXPECTATION = {
        "case": "sample", "kind": "specification", "inputs": {"raw": "aa"},
        "references": [{"role": "specification", "projection": {"fields": {"reading": 230}}}],
    }
    GOOD = "MANIFEST_FIELD field=reading expected=230 observed=230"

    def records(self, tmp_path, monkeypatch, *records, expectation=None, difference=None):
        return self.run_case(
            tmp_path, monkeypatch, expectation or self.EXPECTATION,
            "\n".join(["MANIFEST_INPUT raw=aa", *records]), difference=difference,
        )

    @pytest.mark.parametrize(("record", "line"), [
        (
            "MANIFEST_FIELD field=reading expected=230 observed=999",
            "field assertion=assert-a field=reading expected=230 observed=999",
        ),
        (
            "MANIFEST_FIELD field=reading expected=999 observed=230",
            "field assertion=assert-a field=reading expected=999 observed=230",
        ),
        ("MANIFEST_FIELD field=reading expected=230", "missing-field assertion=assert-a field=reading"),
    ])
    @pytest.mark.parametrize("first", [True, False])
    def test_no_record_of_a_pinned_field_hides_another(self, tmp_path, monkeypatch, record, line, first):
        records = [record, self.GOOD] if first else [self.GOOD, record]
        messages = self.records(tmp_path, monkeypatch, *records)
        assert messages[0].endswith("result=fail"), messages
        assert line in messages

    def test_an_earlier_record_of_an_unpinned_field_is_validated(self, tmp_path, monkeypatch):
        messages = self.records(
            tmp_path, monkeypatch, self.GOOD,
            "MANIFEST_FIELD field=extra expected=1 observed=2",
            "MANIFEST_FIELD field=extra expected=2 observed=2",
        )
        assert messages[0].endswith("result=fail"), messages
        assert "unapproved-difference: extra assertion=assert-a expected=1 observed=2" in messages

    def test_repeated_equal_records_pass_and_are_listed_once(self, tmp_path, monkeypatch):
        messages = self.records(tmp_path, monkeypatch, self.GOOD, self.GOOD)
        assert messages[0].endswith("result=pass"), messages
        assert messages[1:] == ["field assertion=assert-a field=reading expected=230 observed=230"]

    @pytest.mark.parametrize("key", ["origin", "quality", "source", "timing", "provenance"])
    def test_an_earlier_template_record_is_validated(self, tmp_path, monkeypatch, key):
        template = {name: f"t-{name}" for name in ("origin", "quality", "source", "timing", "provenance")}
        expectation = {
            "case": "sample", "kind": "specification", "inputs": {"raw": "aa"},
            "references": [
                *self.EXPECTATION["references"],
                {"role": "caller-template", "projection": template},
            ],
        }
        meta = lambda values: "MANIFEST_META " + " ".join(f"{name}={value}" for name, value in values.items())
        good = self.records(tmp_path, monkeypatch, self.GOOD, meta(template), expectation=expectation)
        assert good[0].endswith("result=pass"), good
        messages = self.records(
            tmp_path, monkeypatch, self.GOOD, meta({**template, key: "other"}), meta(template),
            expectation=expectation,
        )
        assert messages[0].endswith("result=fail"), messages
        assert f"field assertion=assert-a field=template.{key} expected=t-{key} observed=other" in messages


if __name__ == "__main__":
    unittest.main()
