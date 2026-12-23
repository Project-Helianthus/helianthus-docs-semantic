"""Generate, check, compare, receipt and deletion for sealed move manifests."""

from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
from collections.abc import Callable, Collection, Sequence
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

import closure
import gitstore
import patterns as patternlib

TEMPLATE_KEYS = ("origin", "quality", "source", "timing", "provenance")
INPUT_KEYS = ("raw", "qualifiers", "clock", "state")
BINDING_ROLES = ("donor-native", "new-binding", "caller-template")
MAPPING_KINDS = ("donor-backed", "specification", "binding")
CLASSIFIER_PREFIXES = ("cmd/growatt-can-classify", "internal/growattcanclassify")
CLASSIFIER_SURFACES = (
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
DELETION_ROWS = ("GG07", "GG08", "GG09", "GG10", "GG11", "GG13")
SHARED_PRODUCTION = (
    "cmd/gateway/leaf_promotion_live_source.go",
    "internal/promotion/registry.go",
)


def repo_root() -> Path:
    return Path(__file__).resolve().parents[3]


def manifest_dir() -> Path:
    return repo_root() / "acceptance" / "manifests"


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


class _NonStandardNumber(ValueError):
    """A bare NaN, Infinity or -Infinity, which JSON does not allow."""


def _reject_constant(name: str) -> Any:
    raise _NonStandardNumber(name)


def _float_carries(token: str) -> float | None:
    """The binary float for a decimal token, when it carries the token's exact value."""
    try:
        as_float = float(token)
        if as_float == as_float and abs(as_float) != float("inf") and Decimal(repr(as_float)) == Decimal(token):
            return as_float
    except (ArithmeticError, ValueError):
        pass
    return None


def _decimal_token(token: str) -> Any:
    """A float for a token a float carries exactly, otherwise its exact Decimal.

    Existing round-trippable values keep their float form. Any other value keeps
    every digit instead of being rounded to the nearest binary float.
    """
    as_float = _float_carries(token)
    return as_float if as_float is not None else Decimal(token)


def _decode(text: str, **options: Any) -> Any:
    """json.loads that never rounds a numeric token."""
    return json.loads(text, parse_float=_decimal_token, **options)


def loads(text: str) -> Any:
    """Read a JSON document without rounding any numeric token."""
    return _decode(text)


class DuplicateMember(ValueError):
    """An object that names one member twice, at any depth."""


def _unique_members(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    names = [name for name, _value in pairs]
    if len(set(names)) != len(names):
        raise DuplicateMember("duplicate member name")
    return dict(pairs)


def loads_unique(text: str) -> Any:
    """loads that refuses an object naming one member twice, at any depth."""
    return _decode(text, object_pairs_hook=_unique_members)


def _encode_exact(value: Any, indent: str) -> str:
    """json.dumps(indent=2, ensure_ascii=True) that writes a Decimal as its exact token."""
    if isinstance(value, Decimal):
        return _exact_number(value)
    inner = indent + "  "
    if isinstance(value, dict) and value:
        members = ",\n".join(
            f"{inner}{json.dumps(str(name), ensure_ascii=True)}: {_encode_exact(member, inner)}"
            for name, member in value.items()
        )
        return "{\n" + members + "\n" + indent + "}"
    if isinstance(value, list) and value:
        members = ",\n".join(f"{inner}{_encode_exact(member, inner)}" for member in value)
        return "[\n" + members + "\n" + indent + "]"
    return json.dumps(value, ensure_ascii=True)


def _has_decimal(value: Any) -> bool:
    if isinstance(value, Decimal):
        return True
    if isinstance(value, dict):
        return any(_has_decimal(member) for member in value.values())
    if isinstance(value, list):
        return any(_has_decimal(member) for member in value)
    return False


def dump(value: Any) -> str:
    if _has_decimal(value):
        return _encode_exact(value, "") + "\n"
    return json.dumps(value, indent=2, ensure_ascii=True) + "\n"


def load_json(path: Path) -> Any:
    return _decode(path.read_text(encoding="utf-8"))


def list_bytes(paths: list[str]) -> bytes:
    ordered = sorted(set(paths))
    if any("*" in path or "?" in path for path in ordered):
        raise ValueError("sealed path contains a glob")
    if not ordered:
        return b""
    return ("".join(path + "\n" for path in ordered)).encode()


def emit(lines: list[str]) -> int:
    unique = sorted(set(lines))
    text = "".join(line + "\n" for line in unique)
    import sys
    sys.stdout.write(text)
    return 1 if unique else 0


def _blob(repo: Path, revision: str, path: str) -> bytes:
    try:
        return gitstore.read_blob(repo, revision, path)
    except gitstore.GitError as error:
        raise KeyError(f"unavailable: {revision}:{path}") from error


def _projection_for(role: str, blob: bytes, *, prior_case: bool = False) -> dict[str, Any]:
    data = loads(blob.decode())
    if not isinstance(data, dict):
        raise ValueError(f"reference {role} is not an object")
    if role == "donor-native":
        return {"fields": data}
    if role == "new-binding":
        leaked = [key for key in TEMPLATE_KEYS if key in data]
        if leaked:
            raise ValueError("binding-has-template: " + ",".join(leaked))
        for key in ("key", "subject", "value"):
            if key not in data:
                raise ValueError(f"binding-operand: {key}")
        return {"key": data["key"], "subject": data["subject"], "value": data["value"]}
    if role == "caller-template":
        missing = [key for key in TEMPLATE_KEYS if key not in data]
        if missing:
            raise ValueError("template-operand: " + ",".join(missing))
        return {key: data[key] for key in TEMPLATE_KEYS}
    if role == "donor-output":
        if "fields" not in data:
            raise ValueError("donor-output-fields")
        projection = {"fields": data["fields"], "status": data.get("status")}
        if prior_case:
            projection.update(case=data.get("case"), source_key=data.get("source_key"))
        return projection
    if role == "specification":
        if "status" in data or "donor_output" in data or "donor_symbol" in data:
            raise ValueError("specification-has-donor-status")
        return {
            "fields": data.get("fields", {}),
            "inputs": data.get("inputs", {}),
            "selectors": data.get("selectors", {}),
        }
    if role == "expected-difference":
        return data
    if role == "candidate":
        return data
    raise ValueError(f"unknown reference role: {role}")


def _record_reference(
    tool: Path, reference: dict[str, Any], *, prior_case: bool = False,
) -> dict[str, Any]:
    revision = reference["revision"]
    path = reference["path"]
    try:
        blob = _blob(tool, revision, path)
    except KeyError:
        raise KeyError(f"unavailable: {reference.get('repository', '')}:{path}") from None
    role = reference["role"]
    try:
        projection = _projection_for(role, blob, prior_case=prior_case)
    except ValueError as error:
        raise ValueError(str(error)) from error
    recorded = {
        "role": role,
        "repository": reference["repository"],
        "revision": revision,
        "path": path,
        "blob_sha256": digest(blob),
        "projection": projection,
    }
    return recorded


def _reload_reference(tool: Path, recorded: dict[str, Any]) -> tuple[dict[str, Any] | None, str | None]:
    projection, _cached, problem = _reload_cached(tool, recorded)
    return projection, problem


def _reload_cached(
    tool: Path, recorded: dict[str, Any], *, legacy_rounding: bool = False,
) -> tuple[dict[str, Any] | None, dict[str, Any] | None, str | None]:
    """The exact projection, the projection the recorded cache must agree with, or a problem.

    The two projections are one object unless ``legacy_rounding`` is set and the
    cache is exactly the earlier numeric decoder's rendering of this same blob.
    """
    try:
        blob = _blob(tool, recorded["revision"], recorded["path"])
    except KeyError:
        return None, None, f"unavailable: {recorded['repository']}:{recorded['path']}"
    if digest(blob) != recorded.get("blob_sha256"):
        return None, None, f"mutated: {recorded['repository']}:{recorded['path']}"
    try:
        projection = _projection_for(
            recorded["role"], blob, prior_case="source_key" in (recorded.get("projection") or {}),
        )
    except ValueError as error:
        return None, None, str(error)
    if _canonical(projection) != _canonical(recorded.get("projection")):
        if legacy_rounding and (earlier := _earlier_rendering(recorded, blob, projection)) is not None:
            return projection, earlier, None
        return None, None, f"mutated: {recorded['repository']}:{recorded['path']}"
    return projection, projection, None


def _earlier_rendering(
    recorded: dict[str, Any], blob: bytes, projection: dict[str, Any],
) -> dict[str, Any] | None:
    """What the earlier numeric decoder made of an approval, when the cache is exactly that.

    That decoder read every decimal token as a binary float. Only the complete
    rendering of this very blob is recognised: a cache that is mixed, altered or
    partly rounded matches neither the exact projection nor this one.
    """
    if recorded.get("role") != "expected-difference":
        return None
    try:
        earlier = json.loads(blob.decode())
    except ValueError:
        return None
    if not isinstance(earlier, dict) or _canonical(earlier) == _canonical(projection):
        return None
    return earlier if _canonical(earlier) == _canonical(recorded.get("projection")) else None


def _difference_fields(source: dict[str, Any]) -> dict[str, Any]:
    """Case, field, presence, values, source and approval of one vector."""
    return {
        "case": source.get("case"),
        "field": source.get("field"),
        "old_present": bool(source.get("old_present", True)),
        "old": source.get("old"),
        "new": source.get("new"),
        "source": source.get("source"),
        "approval": source.get("approval"),
    }


def _difference_agrees(entry: dict[str, Any], projection: dict[str, Any]) -> bool:
    recorded = _difference_fields(entry)
    pinned = _difference_fields(projection)
    for key in ("case", "field", "source", "approval", "old_present"):
        if recorded[key] != pinned[key]:
            return False
    return _difference_values_match(pinned, recorded["old"], recorded["new"])


def _revalidate_difference(
    tool: Path, entry: dict[str, Any]
) -> tuple[dict[str, Any] | None, str | None]:
    """Vector taken from its reloaded reference, or why that reference was refused.

    The top-level case, field, presence, values, source and approval must equal
    the reference. Callers consume this vector and not the top-level copy.
    """
    recorded = entry.get("reference")
    if not isinstance(recorded, dict):
        return None, "mutated: :"
    projection, problem = _reload_reference(tool, recorded)
    cached = projection
    if problem and problem.startswith("mutated:"):
        # Only a cache that is the earlier decoder's complete rendering of this blob is accepted.
        projection, cached, problem = _reload_cached(tool, recorded, legacy_rounding=True)
    if problem or projection is None or cached is None:
        return None, problem or f"mutated: {recorded.get('repository', '')}:{recorded.get('path', '')}"
    if not _difference_agrees(entry, cached):
        return None, f"mutated: {recorded.get('repository', '')}:{recorded.get('path', '')}"
    # Only the exact source vector is consumed, never the rounded cache.
    return _difference_fields(projection), None


def _difference_errors(manifest: dict[str, Any]) -> list[str]:
    errors = []
    for item in manifest.get("expected_differences") or []:
        _vector, problem = _revalidate_difference(repo_root(), item)
        if problem:
            errors.append(problem)
    return errors


def _is_new_binding(expectation: dict[str, Any]) -> bool:
    return expectation.get("kind") == "binding" and any(
        reference.get("role") == "specification" for reference in expectation.get("references") or []
    )


def _is_prior_case(expectation: dict[str, Any]) -> bool:
    return expectation["kind"] in {"local-move", "retained", "cross-repository"}


def _is_cross_repository(expectation: dict[str, Any]) -> bool:
    return expectation["kind"] == "cross-repository"


# Repository names that the README records as one public repository.
# The public repository name of an id is the same repository as its id.
_REPOSITORY_ALIASES = {
    "helianthus-ebusgateway": "gateway",
    "helianthus-gateway": "gateway",
    "helianthus-semreg": "semreg",
    "helianthus-ebusreg": "ebusreg",
    "helianthus-ebusgo": "ebusgo",
    "helianthus-modbusreg": "modbusreg",
    "helianthus-modbus": "modbus",
    "helianthus-canbusreg": "canbusreg",
    "helianthus-canbus": "canbus",
    "helianthus-eebusreg": "eebusreg",
    "helianthus-eebus-go": "eebus-go",
    "helianthus-matter-binding": "matterreg",
    "helianthus-matterreg": "matterreg",
    "helianthus-ha-integration": "ha-integration",
    "helianthus-vrc-explorer": "vrc-explorer",
    "helianthus-docs-semantic": "docs-semantic",
    "helianthus-ha-addon": "addon",
}


def _repository_identity(name: Any) -> Any:
    """One identity per repository: an id and its public slug, in any letter case.

    The literal spelling stays the key of the receipt and the sealed lists.
    """
    if not isinstance(name, str):
        return name
    folded = name.lower()
    return _REPOSITORY_ALIASES.get(folded, folded)


def _expanding_selector(path: Any) -> bool:
    """A path whose package selector would carry Go's ``...`` expansion.

    The package of a recorded file is selected by its directory. A directory
    spelled with ``...`` would select other packages, so it is never run. A
    file name is not part of the selector, so ``...`` inside it is only a name.
    """
    return isinstance(path, str) and "..." in path.rpartition("/")[0]


def _contained_path(path: Any) -> bool:
    """A relative path without empty, current or parent components."""
    if not isinstance(path, str) or not path or path.startswith("/") or "\\" in path:
        return False
    if _expanding_selector(path):
        return False
    return all(part not in ("", ".", "..") for part in path.split("/"))


def _routed_file(checkout: Path, path: Any) -> bool:
    """The file exists inside the checkout after symbolic links are resolved."""
    if not _contained_path(path):
        return False
    target = checkout / path
    try:
        target.resolve().relative_to(checkout.resolve())
    except ValueError:
        return False
    return target.is_file()


def _text(value: Any) -> str:
    return _exact_number(value) if isinstance(value, Decimal) else str(value)


def _render_binding_field(value: Any) -> str:
    if isinstance(value, (list, dict)):
        return _canonical(value)
    return _text(value)


def _structured_specification_fields(expectation: dict[str, Any]) -> set[str]:
    if expectation.get("kind") != "specification":
        return set()
    return {
        name
        for reference in expectation.get("references") or []
        if reference.get("role") == "specification"
        for name, value in ((reference.get("projection") or {}).get("fields") or {}).items()
        if isinstance(value, (list, dict))
    }


def _field_pins(
    reference: dict[str, Any], *, render: Callable[[Any], str] = _text,
    canonical_fields: Collection[str] = (),
) -> dict[str, str]:
    """Field values one reference pins. Output roles share one field namespace."""
    projection = reference.get("projection") or {}
    role = reference.get("role")
    values: dict[str, Any] = {}
    if role == "donor-native":
        values = {f"native.{key}": value for key, value in (projection.get("fields") or {}).items()}
    elif role == "new-binding":
        values = {f"binding.{key}": projection[key] for key in ("key", "subject", "value")}
    elif role == "caller-template":
        return {f"template.{key}": str(projection[key]) for key in TEMPLATE_KEYS}
    elif role in {"donor-output", "specification"}:
        values = {str(key): value for key, value in (projection.get("fields") or {}).items()}
    return {
        key: _canonical(value) if key in canonical_fields else render(value)
        for key, value in values.items()
    }


def _pin_conflict_errors(expectation: dict[str, Any]) -> list[str]:
    """Refuse two references that pin different values for one field.

    A later reference must not replace an earlier baseline. An approved
    vector is the only way to name a change, and it is not a second pin.
    """
    seen: dict[str, str] = {}
    errors: list[str] = []
    case = str(expectation.get("case", ""))
    render = _render_binding_field if _is_new_binding(expectation) else _text
    canonical_fields = _structured_specification_fields(expectation)
    for reference in expectation.get("references") or []:
        for field, value in _field_pins(reference, render=render, canonical_fields=canonical_fields).items():
            previous = seen.get(field)
            if previous is None:
                seen[field] = value
                continue
            if previous == value:
                continue
            errors.append(f"conflicting-pin: {case} field: {field}")
    return errors


def _absence_contradiction_errors(manifest: dict[str, Any]) -> list[str]:
    """Refuse an absence approval that denies a field a reference already pins.

    ``old_present`` false is a frozen old absence. Applying it over a field
    that an independent reference for the same case already contains would
    replace that baseline with an absence pin.
    """
    expectations = {
        item.get("case"): item for item in manifest.get("expectations") or []
    }
    errors: list[str] = []
    for item in manifest.get("expected_differences") or []:
        vector, problem = _revalidate_difference(repo_root(), item)
        if problem or vector is None or vector["old_present"]:
            continue
        expectation = expectations.get(vector["case"])
        if expectation is None:
            continue
        field = vector["field"]
        for reference in expectation.get("references") or []:
            if field in _field_pins(reference):
                errors.append(f"contradictory-absence: {vector['case']} field: {field}")
                break
    return errors


def _bound_selectors(expectation: dict[str, Any], row_id: str) -> dict[str, Any]:
    """Selectors for one row: case selectors, then that row's own, then references.

    A case that exercises several rows keeps the shared selectors on the case
    and the fields that differ, such as valueType, on each row binding.
    Reference projections are applied before the row binding so the row's own
    recorded selectors distinguish rows that share one vector.
    """
    selectors: dict[str, Any] = dict(expectation.get("selectors") or {})
    for reference in expectation.get("references") or []:
        projection = reference.get("projection") or {}
        if isinstance(projection, dict) and isinstance(projection.get("selectors"), dict):
            selectors.update(projection["selectors"])
    for bound in expectation.get("rows") or []:
        if bound.get("row") == row_id and isinstance(bound.get("selectors"), dict):
            selectors.update(bound["selectors"])
    return selectors


def _is_direct_specification(expectation: dict[str, Any], mapped_cases: set[str]) -> bool:
    rows = expectation.get("rows") or []
    return (
        expectation["kind"] == "specification"
        and expectation["case"] not in mapped_cases
        and bool(rows)
        and not any(_bound_selectors(expectation, bound.get("row")) for bound in rows)
    )


def _inputs(value: dict[str, Any]) -> dict[str, str]:
    qualifiers = value.get("qualifiers") or []
    if isinstance(qualifiers, list):
        rendered = ",".join(str(item) for item in qualifiers)
    else:
        rendered = str(qualifiers)
    return {
        "raw": "" if value.get("raw") is None else str(value.get("raw")),
        "qualifiers": rendered,
        "clock": "" if value.get("clock") is None else str(value.get("clock")),
        "state": "" if value.get("state") is None else str(value.get("state")),
    }


def _seal(repositories: dict[str, list[str]], donor_sha: str) -> list[dict[str, Any]]:
    entries = []
    for repository in repositories:
        payload = list_bytes(repositories[repository])
        entries.append({
            "repository": repository,
            "paths": [] if not payload else payload.decode().splitlines(),
            "sha256": digest(payload),
            "donor_sha": donor_sha,
        })
    return entries


def _write_lists(directory: Path, row: str, entries: list[dict[str, Any]]) -> None:
    directory.mkdir(parents=True, exist_ok=True)
    for entry in entries:
        payload = list_bytes(entry["paths"])
        path = directory / f"{row}.{entry['repository']}.lst"
        path.write_bytes(payload)


def _specimen_entries(spec: dict[str, Any]) -> list[tuple[str, str | None]]:
    """A specimen is a test name, or a test name with the donor file that holds it."""
    entries: list[tuple[str, str | None]] = []
    for item in spec.get("specimens") or []:
        if isinstance(item, dict):
            entries.append((str(item.get("name")), str(item["file"]) if item.get("file") else None))
        else:
            entries.append((str(item), None))
    return entries


def _specimen_errors(spec: dict[str, Any]) -> list[str]:
    errors = []
    for item in spec.get("specimens") or []:
        if isinstance(item, dict):
            if not _text_present(item.get("name")) or not (item.get("file") is None or _text_present(item.get("file"))):
                errors.append(f"invalid-specimen: {json.dumps(item, sort_keys=True)}")
        elif not _text_present(item):
            errors.append(f"invalid-specimen: {json.dumps(item)}")
    return sorted(set(errors))


def _account_tests(
    tests: list[Any],
    moved_names: set[str],
    outside_names: set[str],
    spec: dict[str, Any],
    stays: list[dict[str, Any]],
    assertion_records: list[dict[str, Any]],
    seen: set[tuple[str, str, str]],
    errors: list[str],
    package: str = "",
    ambiguous: set[tuple[str, str]] | None = None,
    hits: dict[tuple[str, str | None], set[str]] | None = None,
) -> None:
    supplied = {
        (item["function"], item["name"], str(item.get("package") or "").rstrip("/")): item
        for item in spec.get("assertions") or []
    }
    specimens = _specimen_entries(spec)
    first_record = len(assertion_records)
    for test in tests:
        staying_names = outside_names | test.own
        kind = closure.classify_test(test, moved_names, staying_names)
        if kind == "unrelated":
            continue
        kept = [entry for entry in specimens if entry[0] == test.name and entry[1] in (None, test.file)]
        if kept:
            for entry in kept:
                if hits is not None:
                    hits.setdefault(entry, set()).add(test.file)
            stays.append({
                "kind": "specimen",
                "name": test.name,
                "file": test.file,
                "function": test.name,
            })
            continue
        if kind == "only-moved":
            errors.append(f"left-behind: {test.name}")
            continue
        moved_only = []
        staying = []
        for assertion in test.assertions:
            uses_moved = bool(assertion.uses & moved_names)
            uses_stay = bool(assertion.uses & staying_names)
            if uses_moved and not uses_stay:
                moved_only.append(assertion)
            else:
                staying.append(assertion)
        if not moved_only:
            record = {
                "kind": "test",
                "name": test.name,
                "file": test.file,
                "function": test.name,
            }
            if any((entry.get("file"), entry.get("name")) == (test.file, test.name)
                   for entry in spec.get("test_comparisons") or []):
                record["moved_uses"] = sorted(test.uses & moved_names)
            stays.append(record)
            continue
        for assertion in staying:
            stays.append({
                "kind": "assertion",
                "name": assertion.name,
                "file": assertion.file,
                "function": assertion.function,
            })
        for assertion in moved_only:
            key = (assertion.function, assertion.name, package)
            seen.add(key)
            given = supplied.get(key)
            if given is None and package and (assertion.function, assertion.name) in (ambiguous or set()):
                errors.append(
                    "ambiguous-assertion "
                    f"function={assertion.function} assertion={assertion.name} package={package}"
                )
                continue
            if given is None and package:
                given = supplied.get((assertion.function, assertion.name, ""))
                if given is not None:
                    seen.add((assertion.function, assertion.name, ""))
            if given is None or not given.get("test") or not given.get("destination_path"):
                errors.append(
                    "unaccounted-assertion "
                    f"function={assertion.function} assertion={assertion.name}"
                )
                continue
            record = {
                "name": assertion.name,
                "file": assertion.file,
                "function": assertion.function,
                "helpers": assertion.helpers,
                "destination_repository": given["destination_repository"],
                "destination_path": given["destination_path"],
                "test": given["test"],
            }
            if package:
                record["package"] = package
            assertion_records.append(record)
    # The input cannot bind distinct checks with the same identity, even
    # when both checks are in the same function and file.
    counts: dict[tuple[str, str], int] = {}
    for record in assertion_records[first_record:]:
        key = (record["function"], record["name"])
        counts[key] = counts.get(key, 0) + 1
    for (function, name), count in sorted(counts.items()):
        if count > 1:
            location = f" package={package}" if package else ""
            errors.append(f"ambiguous-assertion function={function} assertion={name}{location}")


def _accounting(donor: Path, spec: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    errors: list[str] = []
    symbol_level = bool(spec.get("symbol_moves"))
    if symbol_level and spec.get("moves"):
        return {}, ["moves-and-symbol-moves"]
    invalid = _specimen_errors(spec)
    if invalid:
        return {}, invalid
    if symbol_level:
        # A symbol move that names no destination repository or path is not a
        # move `check` can accept, so no manifest or list is written for it.
        incomplete = [
            f"missing-destination symbol={item.get('package')}:{item.get('symbol')}"
            for item in spec["symbol_moves"]
            if not all(_text_present(item.get(key)) for key in ("destination_repository", "destination_path"))
        ]
        # A rename that `check` would read as no name at all is refused here.
        incomplete += [
            f"invalid-destination-symbol symbol={item.get('package')}:{item.get('symbol')}"
            for item in spec["symbol_moves"]
            if item.get("destination_symbol") and not _text_present(item.get("destination_symbol"))
        ]
        if incomplete:
            return {}, sorted(set(incomplete))
    moves = spec.get("moves") or []
    moved_paths = [item["path"] for item in moves]
    moved_paths += sorted({item["path"] for item in spec.get("symbol_moves") or []})
    for item in spec.get("shared") or []:
        if item["repository"] == spec["donor_repository"]:
            if not gitstore.path_exists(donor, spec["donor_sha"], item["path"]):
                errors.append(f"absent: {item['path']}")
    for path in moved_paths:
        if not gitstore.path_exists(donor, spec["donor_sha"], path):
            errors.append(f"absent: {path}")
    if moved_paths:
        # One donor assertion has one destination. The same identity given
        # twice with different destinations has no input order that is right.
        bound: dict[tuple[str, str, str], tuple[Any, Any, Any]] = {}
        for item in spec.get("assertions") or []:
            key = (item["function"], item["name"], str(item.get("package") or "").rstrip("/"))
            destination = (item.get("destination_repository"), item.get("destination_path"), item.get("test"))
            if bound.setdefault(key, destination) != destination:
                errors.append(f"conflicting-assertion function={key[0]} assertion={key[1]}")
    if errors:
        return {}, errors
    stays: list[dict[str, Any]] = []
    assertion_records: list[dict[str, Any]] = []
    symbols: list[dict[str, Any]] = []
    seen: set[tuple[str, str, str]] = set()
    hits: dict[tuple[str, str | None], set[str]] = {}
    if symbol_level:
        symbol_facts = closure.analyze_symbols(
            donor, spec["donor_sha"], spec["symbol_moves"], spec.get("stay_symbols") or [],
            donor_repository=spec["donor_repository"],
        )
        if symbol_facts.errors:
            return {}, symbol_facts.errors
        for name in symbol_facts.outside_uses:
            errors.append(f"outside-set: {name}")
        errors.extend(symbol_facts.outside_inits)
        if errors:
            return {}, errors
        symbols = [
            {
                "name": item["name"],
                "file": item["file"],
                "uses": item["uses"],
                "package": item["package"],
            }
            for item in symbol_facts.moved
        ]
        claimed: dict[tuple[str, str], set[str]] = {}
        for directory in sorted(symbol_facts.tests):
            for test in symbol_facts.tests[directory]:
                for assertion in test.assertions:
                    if (assertion.uses & symbol_facts.moved_names[directory]) and not (
                        assertion.uses & (symbol_facts.outside_names[directory] | test.own)
                    ):
                        claimed.setdefault((assertion.function, assertion.name), set()).add(directory)
        ambiguous = {key for key, where in claimed.items() if len(where) > 1}
        for directory in sorted(symbol_facts.tests):
            _account_tests(
                symbol_facts.tests[directory],
                symbol_facts.moved_names[directory],
                symbol_facts.outside_names[directory],
                spec, stays, assertion_records, seen, errors,
                package=directory, ambiguous=ambiguous, hits=hits,
            )
        for item in symbol_facts.stays:
            stays.append({
                "kind": "symbol",
                "name": item["name"],
                "file": item["file"],
                "package": item["package"],
            })
    elif moved_paths:
        try:
            facts = closure.analyze(donor, spec["donor_sha"], moved_paths)
        except ValueError as error:
            return {}, [str(error)]
        for name in facts.outside_uses:
            errors.append(f"outside-set: {name}")
        errors.extend(facts.outside_inits)
        if facts.outside_uses or facts.outside_inits:
            return {}, errors
        for name in sorted(facts.moved_decls):
            symbols.append({
                "name": name,
                "file": facts.moved_decls[name],
                "uses": facts.symbol_uses.get(name, []),
            })
        _account_tests(
            facts.tests, set(facts.moved_decls), set(facts.outside_decls),
            spec, stays, assertion_records, seen, errors, hits=hits,
        )
    for (name, file), where in sorted(hits.items(), key=lambda entry: (entry[0][0], entry[0][1] or "")):
        # A bare name is the test of that name; it must not stand for a second
        # test of the same name in another file or package.
        if file is None and len(where) > 1:
            errors.append(f"ambiguous-specimen: {name}")
    if moved_paths:
        for item in spec.get("assertions") or []:
            key = (item["function"], item["name"], str(item.get("package") or "").rstrip("/"))
            if key not in seen:
                errors.append(f"unknown-assertion function={key[0]} assertion={key[1]}")
    if errors:
        return {}, errors
    return {
        "symbols": symbols,
        "assertions": assertion_records,
        "stays": stays,
    }, []


def _pattern_records(donor: Path, tool: Path, spec: dict[str, Any]) -> tuple[list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]], list[str]]:
    errors: list[str] = []
    expectations_in = spec.get("expectations") or []
    recorded_expectations: list[dict[str, Any]] = []
    for item in expectations_in:
        prior_case = _is_prior_case(item)
        references = []
        for reference in item.get("references") or []:
            try:
                references.append(_record_reference(tool, reference, prior_case=prior_case))
            except KeyError as error:
                errors.append(str(error))
            except ValueError as error:
                errors.append(str(error))
        recorded_rows = []
        for bound in item.get("rows") or []:
            recorded_row = {"row": bound.get("row"), "assertion": bound.get("assertion")}
            if bound.get("selectors"):
                recorded_row["selectors"] = bound["selectors"]
            recorded_rows.append(recorded_row)
        inputs = _inputs(item.get("inputs") or {})
        if prior_case and len(references) == 1 and not inputs["raw"]:
            inputs["raw"] = _canonical(references[0]["projection"].get("source_key"))
        recorded_expectations.append({
            "case": item["case"],
            "kind": item["kind"],
            "rows": recorded_rows,
            "inputs": inputs,
            "selectors": item.get("selectors") or {},
            "references": references,
        })
        errors.extend(_pin_conflict_errors(recorded_expectations[-1]))
    differences = []
    for item in spec.get("expected_differences") or []:
        if item.get("old") == "*" or item.get("new") == "*":
            errors.append("wildcard-difference")
            continue
        if not item.get("source") or not item.get("approval"):
            errors.append("missing-approval")
            continue
        reference = {
            "role": "expected-difference",
            "repository": item["repository"],
            "revision": item["revision"],
            "path": item["path"],
        }
        try:
            recorded = _record_reference(tool, reference)
        except (KeyError, ValueError) as error:
            errors.append(str(error))
            continue
        projection = recorded["projection"]
        entry = {
            "case": item["case"],
            "field": item["field"],
            "old_present": bool(item.get("old_present", True)),
            "old": item.get("old"),
            "new": item.get("new"),
            "source": item["source"],
            "approval": item["approval"],
            "reference": recorded,
        }
        if not _difference_agrees(entry, projection):
            errors.append(f"mutated: {item['repository']}:{item['path']}")
        differences.append(entry)
    by_case = {item["case"]: item for item in recorded_expectations}
    pattern_records = []
    for row in spec.get("mapping_rows") or []:
        row_id = row["row"]
        kind = row["kind"]
        if kind not in MAPPING_KINDS:
            errors.append(f"unsupported-kind: {kind}")
            continue
        cases = row.get("cases") or []
        assertion = row.get("assertion") or ""
        if not cases or not assertion:
            errors.append(f"row: {row_id}")
            continue
        for case in cases:
            expectation = by_case.get(case)
            if expectation is None:
                errors.append(f"row: {row_id}")
                continue
            paired = {"row": row_id, "assertion": assertion}
            if paired not in expectation["rows"] and paired not in [
                {"row": item.get("row"), "assertion": item.get("assertion")}
                for item in expectation["rows"]
            ]:
                errors.append(f"row: {row_id}")
        if kind == "donor-backed":
            if not row.get("old_symbol") or not row.get("bom_entry"):
                errors.append(f"row: {row_id}")
            for case in cases:
                expectation = by_case.get(case)
                if expectation is None:
                    continue
                roles = {item["role"] for item in expectation["references"]}
                if "donor-output" not in roles:
                    errors.append(f"donor-output: {row_id}")
        if kind == "specification":
            if row.get("old_symbol") or row.get("bom_entry"):
                errors.append(f"invented-donor: {row_id}")
            for case in cases:
                expectation = by_case.get(case)
                if expectation is None:
                    continue
                roles = {item["role"] for item in expectation["references"]}
                if "donor-output" in roles or "donor-native" in roles:
                    errors.append(f"invented-donor: {row_id}")
                if "specification" not in roles:
                    errors.append(f"row: {row_id}")
        if kind == "binding":
            for case in cases:
                expectation = by_case.get(case)
                if expectation is None:
                    continue
                errors.extend(_binding_operands(expectation, row))
        signature = row["signature"]
        exemplar = row["exemplar"]
        try:
            blob = _blob(donor, exemplar["revision"], exemplar["path"])
        except KeyError:
            errors.append(
                f"unavailable: {exemplar['repository']}:{exemplar['path']}"
            )
            errors.append(f"row: {row_id}")
            continue
        try:
            rows = patternlib.parse_rows(blob, loads)
        except (json.JSONDecodeError, ValueError) as error:
            errors.append(f"row: {row_id}")
            errors.append(str(error))
            continue
        if not any(patternlib.same_signature(item.get("signature"), signature, _canonical) for item in rows):
            errors.append(f"signature-mismatch row: {row_id}")
            continue
        candidate = row["candidate"]
        operands = dict(candidate.get("operands") or {})
        if candidate.get("form") == "reference":
            reference = {
                "role": "candidate",
                "repository": candidate["repository"],
                "revision": candidate["revision"],
                "path": candidate["path"],
            }
            try:
                recorded = _record_reference(tool, reference)
            except KeyError:
                errors.append(
                    "candidate-reference: "
                    f"{candidate['repository']} {candidate['path']} {candidate.get('row_key', '')}"
                )
                errors.append(f"row: {row_id}")
                continue
            except ValueError as error:
                errors.append(str(error))
                continue
            projection = recorded["projection"]
            rows_map = projection.get("rows") or {}
            selected = rows_map.get(candidate["row_key"])
            if not isinstance(selected, dict):
                errors.append(
                    "candidate-reference: "
                    f"{candidate['repository']} {candidate['path']} {candidate['row_key']}"
                )
                errors.append(f"row: {row_id}")
                continue
            operands = dict(selected.get("operands") or {})
            candidate = {
                "form": "reference",
                "repository": candidate["repository"],
                "revision": candidate["revision"],
                "path": candidate["path"],
                "row_key": candidate["row_key"],
                "reference": recorded,
                "operands": operands,
            }
        else:
            candidate = {"form": "inline", "operands": operands}
        problem = patternlib.operand_problem(signature, operands, _canonical)
        if problem:
            errors.append(f"{problem} row: {row_id}")
        selectors: dict[str, Any] = {}
        for case in cases:
            expectation = by_case.get(case)
            if expectation is None:
                continue
            selectors.update(_bound_selectors(expectation, row_id))
        missing = patternlib.selector_problem(signature, operands, selectors)
        if missing:
            errors.append(f"selector-mismatch row: {row_id} field: {missing}")
        pattern_records.append({
            "row": row_id,
            "kind": kind,
            "old_symbol": row.get("old_symbol") or "",
            "bom_entry": row.get("bom_entry") or "",
            "cases": list(cases),
            "assertion": assertion,
            "signature": signature,
            "candidate": candidate,
            "exemplar": {
                "repository": exemplar["repository"],
                "path": exemplar["path"],
                "revision": exemplar["revision"],
            },
        })
    return pattern_records, recorded_expectations, differences, errors


def _destinations(
    spec: dict[str, Any], accounted: dict[str, Any], patterns: list[dict[str, Any]],
    recorded_expectations: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    entries: list[dict[str, Any]] = []
    moves_by_path = {item["path"]: item for item in spec.get("moves") or []}
    symbol_moves = {
        (item["package"].rstrip("/"), item["path"], item["symbol"]): item
        for item in spec.get("symbol_moves") or []
    }
    for symbol in accounted.get("symbols") or []:
        if "package" in symbol:
            move = symbol_moves[(symbol["package"], symbol["file"], symbol["name"])]
            entries.append({
                "kind": "symbol",
                "name": symbol["name"],
                "package": symbol["package"],
                "repository": move["destination_repository"],
                "path": move["destination_path"],
                "destination_name": move.get("destination_symbol") or symbol["name"],
            })
            continue
        move = moves_by_path[symbol["file"]]
        entries.append({
            "kind": "symbol",
            "name": symbol["name"],
            "repository": move["destination_repository"],
            "path": move["destination_path"],
        })
    for assertion in accounted.get("assertions") or []:
        entries.append({
            "kind": "assertion",
            "name": assertion["name"],
            "function": assertion["function"],
            **({"package": assertion["package"]} if "package" in assertion else {}),
            "repository": assertion["destination_repository"],
            "path": assertion["destination_path"],
            "test": assertion["test"],
        })
    for test in spec.get("test_comparisons") or []:
        entries.append({"kind": "test", **{key: test.get(key) for key in (
            "name", "file", "repository", "path", "test",
        )}})
    expectations = {item["case"]: item for item in spec.get("expectations") or []}
    for pattern in patterns:
        for case in pattern["cases"]:
            expectation = expectations[case]
            bound = next(
                item for item in reversed(expectation["rows"])
                if item["row"] == pattern["row"] and item["assertion"] == pattern["assertion"]
            )
            entries.append(_case_destination(expectation, bound))
    mapped_cases = {case for pattern in patterns for case in pattern["cases"]}
    for expectation, recorded in zip(spec.get("expectations") or [], recorded_expectations):
        if _is_prior_case(recorded) or _is_direct_specification(recorded, mapped_cases):
            entries.extend(_case_destination(expectation, bound) for bound in expectation.get("rows") or [])
    return entries


def _case_destination(expectation: dict[str, Any], bound: dict[str, Any]) -> dict[str, Any]:
    destination = bound.get("destination") or expectation.get("destination") or {}
    if not all(destination.get(key) for key in ("repository", "path", "test")):
        raise ValueError(f"row: {bound.get('row')} missing-destination case={expectation['case']}")
    return {
        "kind": "case",
        "case": expectation["case"],
        "row": bound.get("row"),
        "assertion": bound.get("assertion"),
        "repository": destination["repository"],
        "path": destination["path"],
        "test": destination["test"],
    }


def _repositories(spec: dict[str, Any]) -> dict[str, list[str]]:
    donor_name = spec["donor_repository"]
    grouped: dict[str, list[str]] = {donor_name: []}
    for move in spec.get("moves") or []:
        grouped[donor_name].append(move["path"])
        grouped.setdefault(move["destination_repository"], []).append(move["destination_path"])
    for move in spec.get("symbol_moves") or []:
        grouped[donor_name].append(move["path"])
        grouped.setdefault(move["destination_repository"], []).append(move["destination_path"])
    for item in spec.get("new_files") or []:
        grouped.setdefault(item["repository"], []).append(item["path"])
    for item in spec.get("shared") or []:
        grouped.setdefault(item["repository"], []).append(item["path"])
    for item in spec.get("expectations") or []:
        for row in item.get("rows") or []:
            destination = row.get("destination") or item.get("destination")
            if destination:
                grouped.setdefault(destination["repository"], []).append(destination["path"])
    return grouped


def build_manifest(donor: Path, tool: Path, spec: dict[str, Any]) -> tuple[dict[str, Any] | None, list[str]]:
    expectations_input = spec.get("expectations")
    if isinstance(expectations_input, list) and any(
        isinstance(item, dict) and item.get("kind") == "cross-repository" for item in expectations_input
    ) and (not isinstance(spec.get("donor_repository"), str) or not spec["donor_repository"].strip()):
        # A routed case cannot be bound without an identified donor.
        return None, ["donor-repository: missing"]
    if not gitstore.commit_exists(donor, spec["donor_sha"]):
        return None, [f"unavailable: {spec['donor_sha']}:"]
    accounted, errors = _accounting(donor, spec)
    pattern_records, expectations, differences, pattern_errors = _pattern_records(donor, tool, spec)
    errors.extend(pattern_errors)
    if errors:
        return None, errors
    try:
        destinations = _destinations(spec, accounted, pattern_records, expectations)
    except ValueError as error:
        return None, [str(error)]
    grouped = _repositories(spec)
    manifest = {
        "row": spec["row"],
        "donor": {"repository": spec["donor_repository"], "sha": spec["donor_sha"]},
        "paths": _seal(grouped, spec["donor_sha"]),
        "symbols": accounted.get("symbols") or [],
        "assertions": accounted.get("assertions") or [],
        "stays": accounted.get("stays") or [],
        "patterns": pattern_records,
        "destinations": destinations,
        "expectations": expectations,
        "expected_differences": differences,
        "receipts": [],
    }
    problems = (
        _absence_contradiction_errors(manifest) + _test_comparison_problems(manifest)
        + _direct_case_problems(manifest)
    )
    if problems:
        return None, problems
    return manifest, []


def generate(spec: dict[str, Any], donor: Path) -> int:
    manifest, errors = build_manifest(donor, repo_root(), spec)
    if errors or manifest is None:
        return emit(errors or ["generate-failed"])
    directory = manifest_dir()
    directory.mkdir(parents=True, exist_ok=True)
    _write_lists(directory, manifest["row"], manifest["paths"])
    target = directory / f"{manifest['row']}.json"
    target.write_text(dump(manifest), encoding="utf-8")
    import sys
    sys.stdout.write(dump(manifest))
    return 0


def _list_problem(manifest_path: Path, manifest: dict[str, Any]) -> list[str]:
    errors = []
    for entry in manifest["paths"]:
        payload = list_bytes(entry["paths"])
        if digest(payload) != entry["sha256"]:
            errors.append(f"sealed-hash: {entry['repository']}")
        if entry.get("donor_sha") != manifest["donor"]["sha"]:
            errors.append(f"sealed-donor: {entry['repository']}")
        sibling = manifest_path.parent / f"{manifest['row']}.{entry['repository']}.lst"
        if not sibling.is_file() or sibling.read_bytes() != payload:
            errors.append(f"sealed-list: {entry['repository']}")
    return errors


def _binding_operands(expectation: dict[str, Any], row: dict[str, Any]) -> list[str]:
    references = {item["role"]: item["projection"] for item in expectation.get("references") or []}
    if "specification" not in references:
        errors = [f"binding-operand: {role}" for role in BINDING_ROLES if role not in references]
        if "donor-output" in references:
            errors.append(f"invented-donor: {row['row']}")
        return errors

    identity = f"case={expectation['case']} row={row['row']}"
    errors = []
    fields = references["specification"].get("fields")
    if not isinstance(fields, dict) or not fields or any(
        name.startswith(("binding.", "template.")) for name in fields
    ):
        errors.append(f"binding-operand: specification {identity}")
    if "new-binding" not in references:
        errors.append(f"binding-operand: new-binding {identity}")
    inputs = references["specification"].get("inputs") or {}
    if any(
        expectation["inputs"].get(key) != value
        for key, value in _inputs(inputs).items() if key in inputs
    ):
        errors.append(f"input-mismatch {identity} specification")
    if (
        "donor-output" in references or "donor-native" in references
        or row.get("old_symbol") or row.get("bom_entry")
    ):
        errors.append(f"invented-donor: {identity}")
    return errors


def _binding_problems(manifest: dict[str, Any]) -> list[str]:
    errors = []
    expectations = {item["case"]: item for item in manifest["expectations"]}
    for pattern in manifest["patterns"]:
        kind = pattern.get("kind")
        if kind not in MAPPING_KINDS:
            errors.append(f"unsupported-kind: {kind}")
            continue
        if not pattern.get("cases") or not pattern.get("assertion"):
            errors.append(f"row: {pattern['row']}")
            continue
        for case in pattern["cases"]:
            expectation = expectations.get(case)
            if expectation is None:
                errors.append(f"row: {pattern['row']}")
                continue
            wanted = {"row": pattern["row"], "assertion": pattern["assertion"]}
            actual = [
                {"row": item.get("row"), "assertion": item.get("assertion")}
                for item in expectation.get("rows") or []
            ]
            if wanted not in actual:
                errors.append(f"row: {pattern['row']}")
            if kind == "binding":
                errors.extend(_binding_operands(expectation, pattern))
        roles: set[str] = set()
        for case in pattern["cases"]:
            expectation = expectations.get(case)
            if expectation is None:
                continue
            roles.update(item["role"] for item in expectation.get("references") or [])
        if kind == "donor-backed" and "donor-output" not in roles:
            errors.append(f"donor-output: {pattern['row']}")
        if kind == "specification" and (pattern.get("old_symbol") or pattern.get("bom_entry")):
            errors.append(f"invented-donor: {pattern['row']}")
    return errors


def _pattern_check(donor: Path, tool: Path, manifest: dict[str, Any]) -> list[str]:
    errors = []
    expectations = {item["case"]: item for item in manifest["expectations"]}
    for pattern in manifest["patterns"]:
        row_id = pattern["row"]
        exemplar = pattern["exemplar"]
        try:
            blob = _blob(donor, exemplar["revision"], exemplar["path"])
        except KeyError:
            errors.append(f"unavailable: {exemplar['repository']}:{exemplar['path']}")
            errors.append(f"row: {row_id}")
            continue
        try:
            rows = patternlib.parse_rows(blob, loads)
        except (json.JSONDecodeError, ValueError):
            errors.append(f"signature-mismatch row: {row_id}")
            continue
        if not any(patternlib.same_signature(item.get("signature"), pattern["signature"], _canonical) for item in rows):
            errors.append(f"signature-mismatch row: {row_id}")
            continue
        candidate = pattern["candidate"]
        operands = dict(candidate.get("operands") or {})
        if candidate.get("form") == "reference":
            projection, problem = _reload_reference(tool, candidate["reference"])
            if problem or projection is None:
                errors.append(problem or "candidate-reference")
                errors.append(
                    "candidate-reference: "
                    f"{candidate['repository']} {candidate['path']} {candidate.get('row_key', '')}"
                )
                errors.append(f"row: {row_id}")
                continue
            selected = (projection.get("rows") or {}).get(candidate["row_key"])
            if not isinstance(selected, dict):
                errors.append(
                    "candidate-reference: "
                    f"{candidate['repository']} {candidate['path']} {candidate['row_key']}"
                )
                errors.append(f"row: {row_id}")
                continue
            operands = dict(selected.get("operands") or {})
            if _canonical(operands) != _canonical(candidate.get("operands")):
                errors.append(f"selector-mismatch row: {row_id}")
        problem = patternlib.operand_problem(pattern["signature"], operands, _canonical)
        if problem:
            errors.append(f"{problem} row: {row_id}")
        selectors: dict[str, Any] = {}
        for case in pattern["cases"]:
            expectation = expectations.get(case)
            if expectation is None:
                errors.append(f"row: {row_id}")
                continue
            reloaded_expectation = {
                "selectors": expectation.get("selectors") or {},
                "rows": expectation.get("rows") or [],
                "references": [],
            }
            for reference in expectation.get("references") or []:
                reloaded, reference_problem = _reload_reference(tool, reference)
                if reference_problem or reloaded is None:
                    errors.append(reference_problem or f"unavailable: {reference['path']}")
                    continue
                reloaded_expectation["references"].append({"projection": reloaded})
            selectors.update(_bound_selectors(reloaded_expectation, row_id))
        missing = patternlib.selector_problem(pattern["signature"], operands, selectors)
        if missing:
            errors.append(f"selector-mismatch row: {row_id} field: {missing}")
    for expectation in manifest["expectations"]:
        errors.extend(_pin_conflict_errors(expectation))
        for reference in expectation.get("references") or []:
            _reloaded, problem = _reload_reference(tool, reference)
            if problem:
                errors.append(problem)
    for difference in manifest["expected_differences"]:
        # The same revalidation as compare: the exact source, or the earlier
        # decoder's complete rendering of that very blob, and nothing rounder.
        _vector, problem = _revalidate_difference(tool, difference)
        if problem:
            errors.append(problem)
    errors.extend(_absence_contradiction_errors(manifest))
    return errors


def _same_repository_destinations(manifest: dict[str, Any]) -> set[str]:
    repository = manifest.get("donor", {}).get("repository")
    return {
        entry["path"] for entry in manifest["destinations"]
        if repository and entry.get("repository") == repository and entry.get("path")
    }


def _closure_check(donor: Path, manifest: dict[str, Any]) -> list[str]:
    errors = []
    # Every donor read below names the recorded commit, so the checkout only has
    # to hold that commit. Its HEAD may be a later commit, as for generate.
    if not gitstore.commit_exists(donor, manifest["donor"]["sha"]):
        errors.append("donor-sha")
        return errors
    donor_entry = next(
        (item for item in manifest["paths"] if item["repository"] == manifest["donor"]["repository"]),
        None,
    )
    moved = sorted({item["file"] for item in manifest["symbols"]})
    destination_paths = _same_repository_destinations(manifest)
    source_paths = set(moved)
    if donor_entry:
        # One list seals the union when a repository is on both sides.
        source_paths.update(set(donor_entry["paths"]) - destination_paths)
    source_paths.update(
        item["file"] for item in manifest["assertions"] + manifest["stays"] + manifest["destinations"]
        if item.get("file") in destination_paths
    )
    for path in sorted(source_paths):
        if not gitstore.path_exists(donor, manifest["donor"]["sha"], path):
            errors.append(f"absent: {path}")
    # A move needs the sealed list of the donor and that list covers each moved file.
    if moved and donor_entry is None:
        errors.append(f"unsealed-donor: {manifest['donor']['repository']}")
    elif donor_entry is not None:
        for path in moved:
            if path not in donor_entry["paths"]:
                errors.append(f"unsealed-source: {manifest['donor']['repository']}:{path}")
    if errors:
        return errors
    records = list(manifest["destinations"]) + list(manifest["stays"])
    if not manifest["symbols"] and any(item.get("kind") == "symbol" for item in records):
        return ["symbol-set"]
    sealed = {entry["repository"]: set(entry["paths"]) for entry in manifest["paths"]}
    for entry in manifest["destinations"]:
        if entry.get("kind") == "symbol" and entry.get("path") not in sealed.get(entry.get("repository"), set()):
            errors.append(
                f"unsealed-destination: {entry.get('repository')}:{entry.get('path')}"
            )
    if errors:
        return errors
    if not moved:
        return errors
    symbol_level = any("package" in item for item in manifest["symbols"])
    symbol_moves: list[dict[str, Any]] = []
    if symbol_level:
        recorded = {(item.get("package"), item["name"]) for item in manifest["symbols"]}
        for entry in manifest["destinations"]:
            if entry.get("kind") == "symbol" and (entry.get("package"), entry.get("name")) not in recorded:
                errors.append(f"unmatched-destination symbol={entry.get('package')}:{entry.get('name')}")
        if errors:
            return errors
        for item in manifest["symbols"]:
            destination = [
                entry for entry in manifest["destinations"]
                if entry.get("kind") == "symbol"
                and entry.get("package") == item.get("package")
                and entry.get("name") == item["name"]
            ]
            if len(destination) != 1 or any(
                not _text_present(destination[0].get(key))
                for key in ("repository", "path", "destination_name")
            ):
                errors.append(f"missing-destination symbol={item.get('package')}:{item['name']}")
                continue
            symbol_moves.append({
                "package": item["package"],
                "path": item["file"],
                "symbol": item["name"],
                "destination_repository": destination[0]["repository"],
                "destination_path": destination[0]["path"],
                "destination_symbol": destination[0]["destination_name"],
            })
        if errors:
            return errors
    else:
        try:
            facts = closure.analyze(donor, manifest["donor"]["sha"], moved)
        except ValueError as error:
            return [str(error)]
        for name in facts.outside_uses:
            errors.append(f"outside-set: {name}")
        errors.extend(facts.outside_inits)
        if facts.outside_uses or facts.outside_inits:
            return errors
        expected_symbols = {item["name"] for item in manifest["symbols"]}
        if expected_symbols != set(facts.moved_decls):
            errors.append("symbol-set")
    specimens = [
        {"name": item["name"], "file": item.get("file")}
        for item in manifest["stays"] if item.get("kind") == "specimen"
    ]
    supplied = []
    for item in manifest["assertions"]:
        matches = [
            entry for entry in manifest["destinations"]
            if entry.get("kind") == "assertion"
            and entry.get("function") == item["function"]
            and entry.get("name") == item["name"]
            and entry.get("package", "") == item.get("package", "")
        ]
        if len(matches) > 1:
            # One assertion runs one destination test; a second entry would
            # leave it open which of them stands for the assertion.
            errors.append(
                f"ambiguous-destination function={item['function']} assertion={item['name']}"
            )
        destination = matches[0] if len(matches) == 1 else None
        supplied.append({
            "function": item["function"],
            "name": item["name"],
            "package": item.get("package", ""),
            "test": None if destination is None else destination.get("test"),
            "destination_path": None if destination is None else destination.get("path"),
            "destination_repository": None if destination is None else destination.get("repository"),
        })
    spec = {
        "donor_repository": manifest["donor"]["repository"],
        "donor_sha": manifest["donor"]["sha"],
        "moves": [] if symbol_level else [{"path": path} for path in moved],
        "symbol_moves": symbol_moves,
        "stay_symbols": [
            {"package": item["package"], "path": item["file"], "symbol": item["name"]}
            for item in manifest["stays"] if item.get("kind") == "symbol"
        ],
        "assertions": supplied,
        "specimens": specimens,
        "test_comparisons": [entry for entry in manifest["destinations"] if entry.get("kind") == "test"],
        "shared": [],
    }
    recomputed, account_errors = _accounting(donor, spec)
    errors.extend(account_errors)
    if account_errors or not recomputed:
        return errors
    def stays_key(item: dict[str, Any]) -> tuple[str, str, str, str, str]:
        return (
            item.get("kind", ""), item.get("function", ""), item.get("name", ""),
            item.get("package", ""), item.get("file", ""),
        )
    if sorted(recomputed["stays"], key=stays_key) != sorted(manifest["stays"], key=stays_key):
        errors.append("stays")
    def assertion_key(item: dict[str, Any]) -> tuple[Any, ...]:
        # The destination identity of an assertion is part of its record: the
        # destination entry that compare runs must agree with it.
        return (
            item.get("package", ""), item["function"], item["name"], item.get("file", ""),
            item["helpers"], item.get("destination_repository"), item.get("destination_path"),
            item.get("test"),
        )

    recomputed_assertions = [assertion_key(item) for item in recomputed["assertions"]]
    manifest_assertions = [assertion_key(item) for item in manifest["assertions"]]
    if sorted(recomputed_assertions) != sorted(manifest_assertions):
        errors.append("assertions")
    if symbol_level and recomputed["symbols"] != manifest["symbols"]:
        errors.append("symbol-set")
    return errors


def _text_present(value: Any) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _go_test_name(name: Any) -> bool:
    return (
        isinstance(name, str) and name.isidentifier() and name.startswith("Test")
        and (len(name) == 4 or not name[4].islower())
    )


def _test_comparison_problems(manifest: dict[str, Any]) -> list[str]:
    destinations = manifest["destinations"]
    comparisons = [entry for entry in destinations if entry.get("kind") == "test"]
    if not comparisons:
        return []
    retained = {(item["file"], item["name"]): item for item in manifest["stays"] if item["kind"] == "test"}
    moved = {(item["file"], item["name"]): item for item in manifest["symbols"]}
    moved_names = set()
    for symbol in moved.values():
        if "package" in symbol:
            moved_names.add(f"{symbol['package']}:{symbol['name']}")
            if symbol["file"].endswith("_test.go"):
                moved_names.add(f"{symbol['package']}#xtest:{symbol['name']}")
        else:
            moved_names.add(symbol["name"])
    sealed = {(item["repository"], path) for item in manifest["paths"] for path in item["paths"]}
    errors = []
    seen = set()
    for entry in comparisons:
        name, file, repository, path, test = (entry.get(key) for key in ("name", "file", "repository", "path", "test"))
        identity = f"test-comparison source={file}:{name} destination={repository}:{path}:{test}"
        if not all(_text_present(value) for value in (name, file, repository, path, test)) or not (
            _go_test_name(name) and _go_test_name(test) and file.endswith("_test.go") and path.endswith("_test.go")
            and not Path(path).is_absolute() and ".." not in Path(path).parts
        ):
            errors.append(f"invalid-{identity}")
            continue
        source = (file, name)
        if source in seen:
            errors.append(f"ambiguous-{identity}")
        seen.add(source)
        if source in moved:
            symbol = moved[source]
            if not any(
                item.get("kind") == "symbol" and item["name"] == name
                and item.get("package") == symbol.get("package")
                and (item["repository"], item["path"], item.get("destination_name", name)) == (repository, path, test)
                for item in destinations
            ):
                errors.append(f"mismatched-{identity}")
        else:
            uses = retained.get(source, {}).get("moved_uses")
            if not isinstance(uses, list) or not uses or not all(
                isinstance(use, str) and use in moved_names for use in uses
            ):
                errors.append(f"unaccounted-{identity}")
        if (repository, path) not in sealed:
            errors.append(f"unsealed-{identity}")
    return errors


def _case_destination_problems(manifest: dict[str, Any]) -> list[str]:
    """Each bound case needs one destination that names repository, path and test.

    Zero matches, or a match that omits one of those fields, is a missing
    identity. More than one match is ambiguous. The message names the case,
    the row and the assertion.
    """
    errors = []
    destinations = [
        entry for entry in manifest.get("destinations") or []
        if entry.get("kind") == "case"
    ]
    for pattern in manifest.get("patterns") or []:
        row_id = str(pattern.get("row") or "")
        assertion = str(pattern.get("assertion") or "")
        for case in pattern.get("cases") or []:
            matches = [
                entry for entry in destinations
                if entry.get("case") == case
                and entry.get("row") == row_id
                and entry.get("assertion") == assertion
            ]
            identity = f"case={case} row={row_id} assertion={assertion}"
            if len(matches) > 1:
                errors.append(f"ambiguous-destination {identity}")
                continue
            if len(matches) != 1 or any(
                not _text_present(matches[0].get(key))
                for key in ("repository", "path", "test")
            ):
                errors.append(f"missing-destination {identity}")
    return errors


def _non_standard_number(value: Any) -> bool:
    """A bare NaN or Infinity, which the routed comparison never reads as JSON."""
    if isinstance(value, float):
        return value != value or abs(value) == float("inf")
    if isinstance(value, dict):
        return any(_non_standard_number(member) for member in value.values())
    if isinstance(value, list):
        return any(_non_standard_number(member) for member in value)
    return False


def _prior_case_problems(manifest: dict[str, Any], expectation: dict[str, Any]) -> list[str]:
    errors = []
    case = expectation["case"]
    repository = manifest["donor"]["repository"]
    if expectation["kind"] == "local-move" and not any(
        entry["kind"] == "symbol" and entry["repository"] == repository
        for entry in manifest["destinations"]
    ):
        errors.append(f"missing-local-move case={case}")
    references = expectation.get("references") or []
    prior = references[0]["projection"] if len(references) == 1 and references[0]["role"] == "donor-output" else {}
    source_key = prior.get("source_key")
    if (
        prior.get("case") != case or not isinstance(source_key, dict) or not source_key
        or not isinstance(prior.get("fields"), dict) or not prior["fields"]
        or type(prior.get("status")) is not int
        or (expectation["kind"] == "cross-repository" and _non_standard_number(prior))
    ):
        errors.append(f"donor-output: case={case}")
    elif expectation["inputs"].get("raw") != _canonical(source_key):
        errors.append(f"input-mismatch case={case} field=raw")
    return errors


_REPOSITORY_KEY = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]*(\.[A-Za-z0-9_-]+)*")
# A key that only names a sealed list file may also start with an underscore.
_LIST_KEY = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_-]*(\.[A-Za-z0-9_-]+)*")


def _repository_key_problems(manifest: dict[str, Any]) -> list[str]:
    """A repository key names the sealed list file, so it is one plain id.

    The ids and slugs of the README have that form, and a dot between name
    parts is allowed. A key with a path separator (an owner-qualified
    label), an empty or edge dot or a space cannot name
    ``<row>.<repository>.lst`` and is refused before any list is written.
    The donor and the destination of a cross-repository case are also routing
    identities: they must be present and start with a letter or digit. Every
    other key of that manifest may also start with an underscore. A manifest
    without a cross-repository case routes nothing, so its keys are not read.
    """
    cross_cases = {
        item.get("case") for item in manifest.get("expectations") or [] if _is_cross_repository(item)
    }
    if not cross_cases:
        return []
    errors = []
    donor = manifest.get("donor")
    donor_key = donor.get("repository") if isinstance(donor, dict) else None
    routed: set[Any] = set()
    if not isinstance(donor_key, str) or not donor_key.strip():
        errors.append("donor-repository: missing")
    else:
        routed.add(donor_key)
    routed.update(
        entry["repository"] for entry in manifest.get("destinations") or []
        if entry.get("kind") == "case" and entry.get("case") in cross_cases
        and isinstance(entry.get("repository"), str)
    )
    keys = [donor_key]
    keys.extend(entry.get("repository") for entry in manifest.get("paths") or [])
    keys.extend(entry.get("repository") for entry in manifest.get("destinations") or [])
    errors.extend(
        f"invalid-repository: {key}"
        for key in sorted({key for key in keys if isinstance(key, str) and key}, key=str)
        if (_REPOSITORY_KEY if key in routed else _LIST_KEY).fullmatch(key) is None
    )
    return errors


def _duplicate_member_errors(manifest: dict[str, Any]) -> list[str]:
    """Recorded files of a cross-repository case that name an object member twice.

    A repeated member name would keep only the last value and hide the first.
    Only the donor output of a cross-repository case and the approvals of that
    case are read here. A missing or changed file is reported by its reload.
    """
    cases = {item["case"] for item in manifest["expectations"] if _is_cross_repository(item)}
    recorded = [
        reference for item in manifest["expectations"] if _is_cross_repository(item)
        for reference in item.get("references") or [] if reference.get("role") == "donor-output"
    ]
    recorded.extend(
        item["reference"] for item in manifest.get("expected_differences") or []
        if item.get("case") in cases and isinstance(item.get("reference"), dict)
    )
    errors = []
    for reference in recorded:
        try:
            loads_unique(_blob(repo_root(), reference["revision"], reference["path"]).decode())
        except DuplicateMember:
            errors.append(f"duplicate-member: {reference['role']}")
        except (KeyError, ValueError):
            continue
    return errors


def _direct_case_problems(manifest: dict[str, Any]) -> list[str]:
    errors = _repository_key_problems(manifest)
    if "donor-repository: missing" in errors:
        # Nothing below can name a donor, so no case is bound against it.
        return errors
    if any(_is_cross_repository(item) for item in manifest["expectations"]):
        errors.extend(_ambiguous_destination_errors(manifest))
        errors.extend(_duplicate_member_errors(manifest))
    mapped_cases = {case for pattern in manifest["patterns"] for case in pattern["cases"]}
    sealed = {entry["repository"]: set(entry["paths"]) for entry in manifest.get("paths") or []}
    for expectation in manifest["expectations"]:
        case = expectation["case"]
        prior_case = _is_prior_case(expectation)
        if expectation["kind"] != "specification" and not prior_case:
            continue
        if prior_case:
            errors.extend(_prior_case_problems(manifest, expectation))
        elif case in mapped_cases:
            continue

        direct_specification = _is_direct_specification(expectation, mapped_cases)
        rows = (expectation.get("rows") or []) if prior_case or direct_specification else []
        required = {(bound.get("row"), bound.get("assertion")) for bound in rows}
        if (prior_case or direct_specification) and (
            not _text_present(case) or not rows or len(required) != len(rows)
            or any(not _text_present(row) or not _text_present(assertion) for row, assertion in required)
            or sum(item["case"] == case for item in manifest["expectations"]) != 1
            or case in mapped_cases
        ):
            binding = "local" if prior_case else "specification"
            errors.append(f"invalid-{binding}-case-binding case={case}")
        if direct_specification:
            roles = {reference["role"] for reference in expectation.get("references") or []}
            if roles & {"donor-output", "donor-native"}:
                errors.append(f"invented-donor: case={case}")
            if "specification" not in roles:
                errors.append(f"specification: case={case}")
        for entry in manifest["destinations"]:
            if entry["kind"] != "case" or entry.get("case") != case:
                continue
            key = (entry.get("row"), entry.get("assertion"))
            identity = f"case={case} row={key[0]} assertion={key[1]}"
            if key not in required:
                errors.append(f"unbound-destination {identity}")
                continue
            required.remove(key)
            repository = entry.get("repository")
            # Retained and local-move keep the literal donor key, as before.
            # Only a cross-repository case is routed by repository identity.
            if _is_cross_repository(expectation):
                wrong_side = _repository_identity(repository) == _repository_identity(
                    manifest["donor"]["repository"]
                )
            else:
                wrong_side = prior_case and repository != manifest["donor"]["repository"]
            if (
                wrong_side
                or (_is_cross_repository(expectation) and not _contained_path(entry.get("path")))
                or not _text_present(repository) or entry.get("path") not in sealed.get(repository, set())
                or not _go_test_name(entry.get("test"))
            ):
                errors.append(f"invalid-destination {identity}")
        for row, assertion in sorted(required, key=str):
            errors.append(f"missing-destination case={case} row={row} assertion={assertion}")
    return errors


def check(manifest_path: Path, donor: Path) -> int:
    manifest = load_json(manifest_path)
    before = manifest_path.read_bytes()
    errors: list[str] = []
    if "donor-repository: missing" in _repository_key_problems(manifest):
        # A routed case cannot be bound without an identified donor.
        return emit(["donor-repository: missing"])
    errors.extend(_list_problem(manifest_path, manifest))
    errors.extend(_closure_check(donor, manifest))
    errors.extend(_binding_problems(manifest))
    errors.extend(_case_destination_problems(manifest))
    errors.extend(_direct_case_problems(manifest))
    errors.extend(_test_comparison_problems(manifest))
    errors.extend(_pattern_check(donor, repo_root(), manifest))
    if manifest_path.read_bytes() != before:
        errors.append("check-wrote")
    if errors:
        return emit(errors)
    import sys
    sys.stdout.write("check: ok\n")
    return 0


def _structured_difference(vector: dict[str, Any]) -> bool:
    return not isinstance(vector.get("new"), str) or (
        bool(vector.get("old_present", True)) and not isinstance(vector.get("old"), str)
    )


def _difference_values_match(
    vector: dict[str, Any], old: Any, new: Any, *,
    canonical_values: bool = False, exact_new: bool = False,
) -> bool:
    approved_old, approved_new = vector.get("old"), vector.get("new")
    if _structured_difference(vector):
        approved_old = _canonical(approved_old)
        approved_new = _canonical(approved_new)
        if not canonical_values:
            old = _canonical(old)
            new = _canonical(new)
    elif exact_new:
        approved_new = _canonical(approved_new)
    return approved_new == new and (not vector.get("old_present", True) or approved_old == old)


def _approved(
    manifest: dict[str, Any], case: str, field: str, old_present: bool, old: Any, new: Any,
    *, canonical_values: bool = False, exact_new: bool = False,
) -> bool:
    for item in manifest.get("expected_differences") or []:
        vector, problem = _revalidate_difference(repo_root(), item)
        if problem or vector is None:
            continue
        if vector["case"] != case or vector["field"] != field:
            continue
        if vector["old_present"] != old_present:
            continue
        if _difference_values_match(vector, old, new, canonical_values=canonical_values, exact_new=exact_new):
            return True
    return False


def _case_covers(vector_case: Any, result_case: str) -> bool:
    """A vector covers a result when the cases are equal, or the vector is global.

    ``*`` is the only global case. A vector for one named case does not cover
    a result that names another case.
    """
    return vector_case == "*" or vector_case == result_case


def _status_vector_matches(manifest: dict[str, Any], case: str, old_status: int, new_status: int) -> bool:
    """True when an approved status transition covers this result's case.

    An exact case match is required. A vector whose case is ``*`` is the
    explicit approval for every case. Matching only the old and new status
    does not let one case's approval stand in for another.
    """
    old = str(old_status)
    new = str(new_status)
    if _approved(manifest, case, "execution_status", True, old, new, canonical_values=True):
        return True
    if case == "*":
        return False
    return _approved(manifest, "*", "execution_status", True, old, new, canonical_values=True)


def _pins(
    manifest: dict[str, Any], expectation: dict[str, Any], *, render: Callable[[Any], str],
) -> tuple[dict[str, dict[str, Any]], set[str]]:
    pins: dict[str, dict[str, Any]] = {}
    vectors = []
    canonical_fields = set()
    for item in manifest.get("expected_differences") or []:
        vector, problem = _revalidate_difference(repo_root(), item)
        if problem or vector is None or vector["case"] != expectation["case"]:
            continue
        vectors.append(vector)
        if _structured_difference(vector):
            canonical_fields.add(vector["field"])
    for reference in expectation.get("references") or []:
        for name, value in _field_pins(reference, render=render, canonical_fields=canonical_fields).items():
            proposed = {"present": True, "value": value}
            current = pins.get(name)
            # Keep the first pin when a later reference disagrees. Generation,
            # check and compare reject that manifest before a comparison uses it.
            if current is None or current == proposed:
                pins[name] = proposed
    for vector in vectors:
        field = vector["field"]
        if vector["old_present"]:
            render_old = _canonical if field in canonical_fields else _text
            pins.setdefault(field, {"present": True, "value": render_old(vector["old"])})
        elif field not in pins:
            # Absence names a field the references do not pin. It must not
            # replace a baseline those references already recorded.
            pins[field] = {"present": False, "value": "absent"}
    if expectation["kind"] == "binding":
        for key in ("binding.key", "binding.subject", "binding.value"):
            pins.setdefault(key, {"present": True, "value": ""})
    return pins, canonical_fields


def _exact_number(value: Decimal) -> str:
    """A decimal token's value, written so that distinct values never share a form.

    A value that a binary float carries without loss keeps the form the pins use.
    Any other value is written as its own exact decimal, never as the nearest float.
    Only the digit tuple is touched, so no context precision can round it.
    """
    if not value.is_finite():
        return str(value)
    as_float = _float_carries(str(value))
    if as_float is not None:
        return json.dumps(as_float)
    sign, digits, exponent = value.as_tuple()
    trimmed = list(digits)
    while len(trimmed) > 1 and trimmed[-1] == 0:
        trimmed.pop()
        exponent += 1
    text = str(Decimal((sign, tuple(trimmed), exponent)))
    # A decimal token stays a decimal token: trimming fractional zeros must not turn
    # 9007199254740993.0 into the integer token 9007199254740993.
    if text.lstrip("-").isdigit():
        text += ".0"
    return text


def _canonical(value: Any) -> str:
    """patternlib.canonical for values whose numbers may be exact Decimals."""
    if isinstance(value, Decimal):
        return _exact_number(value)
    if isinstance(value, dict):
        members = sorted(value.items(), key=lambda item: item[0])
        return "{" + ",".join(
            f"{json.dumps(name, ensure_ascii=True)}:{_canonical(member)}" for name, member in members
        ) + "}"
    if isinstance(value, list):
        return "[" + ",".join(_canonical(member) for member in value) + "]"
    return patternlib.canonical(value)


# A routed record is framed at the start of the actual message: at column zero as
# fmt prints it, after TB.Output's four-space indent, or after the four-space indent
# and the source.go:line: prefix that t.Log adds. Anything later is prose or payload.
_ROUTED_FRAME = re.compile(r"(?: {4}(?:(?:[^\s:]+\.go|\?\?\?):\d+: )?)?")


def _parse_marked(
    output: str, prefix: str, *, exact: bool = False, structured: bool = False, json_raw: bool = False,
    canonical_fields: Collection[str] = (), specification_input: bool = False,
    line_feed_only: bool = False, malformed: list[str] | None = None,
) -> list[dict[str, str]]:
    found = []
    # A routed record never repeats a member name, at any depth: the decoder would
    # otherwise keep only the last value and hide the first.
    hook = _unique_members if line_feed_only else None
    # Every JSON value read here keeps its exact decimal value, whatever the framing
    # of the record, so a pin and the evidence compared with it share one rule.
    # Only a routed record also refuses a bare NaN or Infinity, which JSON lacks.
    canon = _canonical
    decoding: dict[str, Any] = {"parse_float": _decimal_token}
    if line_feed_only:
        decoding["parse_constant"] = _reject_constant
    # A JSON string can contain Unicode characters that splitlines treats as line breaks.
    # A routed witness record ends at the producer's line feed and nowhere else.
    lines = output.split("\n") if specification_input or line_feed_only else output.splitlines()
    for line in lines:
        if line_feed_only:
            # Only a line framed at the start of its message is a record. Marker text
            # in prose, in an eight-space continuation or in a payload is data.
            # The whole marker token counts, with or without a payload after it;
            # a longer token such as MANIFEST_FIELDS is a different marker.
            # A CRLF line ends in one carriage return that is not part of the record;
            # no other carriage return is removed.
            if line.endswith("\r"):
                line = line[:-1]
            frame = _ROUTED_FRAME.match(line)
            token = prefix.strip()
            if frame is None or not line.startswith(token, frame.end()):
                continue
            after = line[frame.end() + len(token):]
            if after and after[0] not in " \t":
                continue
            payload = after.strip()
        else:
            if prefix not in line:
                continue
            start = line.index(prefix)
            payload = line[start + len(prefix):].strip()
        if specification_input and payload.startswith(("{", "[")):
            try:
                body = json.loads(payload, object_pairs_hook=hook, **decoding)
            except ValueError:
                # A syntax error, and in a routed record a repeated member name or
                # a bare NaN or Infinity, which no earlier or later marker can repair.
                if line_feed_only and malformed is not None:
                    malformed.append(prefix.strip())
                    continue
                return []
            if (
                not isinstance(body, dict)
                or body.keys() != set(INPUT_KEYS)
                or not all(isinstance(value, str) for value in body.values())
            ):
                return []
            found.append(body)
            continue
        if exact or ((structured or canonical_fields) and payload.startswith("{")):
            try:
                body = json.loads(payload, object_pairs_hook=hook, **decoding)
            except ValueError:
                # A syntax error, a repeated member name or a bare NaN or Infinity.
                if line_feed_only and malformed is not None:
                    malformed.append(prefix.strip())
                continue
            if line_feed_only and malformed is not None and not (
                isinstance(body, dict) and isinstance(body.get("field"), str)
                and "expected" in body and "observed" in body
            ):
                # A framed record that is broken counts as a failure, never as absent.
                malformed.append(prefix.strip())
                continue
            if isinstance(body, dict) and isinstance(body.get("field"), str):
                canonical = exact or body["field"] in canonical_fields
                if not canonical and not structured:
                    continue
                render = canon if canonical else _render_binding_field
                found.append({
                    key: value if key == "field" else render(value)
                    for key, value in body.items()
                })
            continue
        item = {}
        if json_raw and (raw := re.search(r"(?:^|\s)raw=", payload)):
            start = raw.end()
            try:
                value, end = json.JSONDecoder(
                    object_pairs_hook=hook, **decoding,
                ).raw_decode(payload, start)
            except _NonStandardNumber:
                if line_feed_only and malformed is not None:
                    malformed.append(prefix.strip())
                    continue
                end = start
            except ValueError:
                end = start
            if end > start and (end == len(payload) or payload[end].isspace()):
                item["raw"] = canon(value)
                payload = payload[:raw.start()] + payload[end:]
            elif line_feed_only and malformed is not None and payload[start:start + 1] in ("{", "[", '"'):
                # A structured raw value that does not parse, repeats a member name
                # or runs into trailing text is a broken record. It never falls
                # through to a token reading of the same bytes.
                malformed.append(prefix.strip())
                continue
        repeated = False
        for part in payload.split():
            if "=" not in part:
                continue
            key, value = part.split("=", 1)
            if line_feed_only and key in item:
                # A routed record names each key once, whether the earlier value
                # was the extracted JSON raw or a plain token.
                repeated = True
            item[key] = value
        if line_feed_only and malformed is not None and (
            repeated or (prefix == "MANIFEST_FIELD " and not {"field", "expected", "observed"} <= item.keys())
        ):
            malformed.append(prefix.strip())
            continue
        if item.get("field", "") in canonical_fields:
            for key in ("expected", "observed"):
                if key in item:
                    item[key] = _canonical(item[key])
        if item:
            found.append(item)
        elif line_feed_only and malformed is not None:
            malformed.append(prefix.strip())
    return found


def _run_case(
    destination: Path,
    entry: dict[str, Any],
    expectation: dict[str, Any],
    manifest: dict[str, Any],
    assigned: bool = False,
) -> list[str]:
    """Run one case's destination test.

    ``assigned`` is the owner's routing decision, as for a transferred
    assertion: work sent to an explicitly assigned checkout is bound to its
    recorded file whatever the role of the entry.
    """
    case = entry["case"]
    row = entry["row"]
    assertion = entry["assertion"]
    test = entry["test"]
    identity = f"case={case} row={row} assertion={assertion} test={test}"
    prior_case = _is_prior_case(expectation)
    specification = expectation["kind"] == "specification"
    new_binding = _is_new_binding(expectation)
    template_free_binding = new_binding and not any(
        reference["role"] == "caller-template" for reference in expectation["references"]
    )
    target = _package_target(entry["path"])
    bound = prior_case or new_binding or assigned
    # A routed case and any work sent to an assigned checkout read the named
    # test's own events; only unassigned single-checkout work reads the log.
    routed = _is_cross_repository(expectation) or assigned
    if routed and _expanding_selector(entry["path"]):
        return [f"not-executed {identity}"]
    if bound:
        path = destination / entry["path"]
        if not path.is_file() or not re.search(
            rf"\bfunc\s+{re.escape(test)}\s*\(", closure.blank_source(path.read_text(encoding="utf-8"))
        ):
            return [f"not-executed {identity}"]
    render = _render_binding_field if new_binding or specification else _text
    if prior_case:
        render = _canonical
    pins, approval_fields = _pins(manifest, expectation, render=render)
    environment = os.environ.copy()
    environment.update({
        "GOWORK": "off",
        "GOFLAGS": "-mod=mod",
        "GOPROXY": "off",
        "GOSUMDB": "off",
        "GO111MODULE": "on",
        "MANIFEST_CASE": case,
        "MANIFEST_ROW": row,
        "MANIFEST_ASSERTION": assertion,
        "MANIFEST_RAW": expectation["inputs"].get("raw", ""),
        "MANIFEST_QUALIFIERS": expectation["inputs"].get("qualifiers", ""),
        "MANIFEST_CLOCK": expectation["inputs"].get("clock", ""),
        "MANIFEST_STATE": expectation["inputs"].get("state", ""),
    })
    template = {
        key: pins[f"template.{key}"]["value"]
        for key in TEMPLATE_KEYS
        if not prior_case and not template_free_binding and f"template.{key}" in pins
    }
    for key, env_key in (
        ("origin", "MANIFEST_ORIGIN"),
        ("quality", "MANIFEST_QUALITY"),
        ("source", "MANIFEST_SOURCE"),
        ("timing", "MANIFEST_TIMING"),
        ("provenance", "MANIFEST_PROVENANCE"),
    ):
        environment[env_key] = template.get(key, "")
    environment["MANIFEST_PINNED_FIELDS"] = json.dumps(
        {key: value["value"] for key, value in pins.items()},
        sort_keys=True,
    )
    if bound:
        listed = _list_test_files(destination, target, environment)
        if listed.returncode != 0 or path.name not in listed.stdout.splitlines():
            return [f"not-executed {identity}", *listed.stderr.splitlines()]
        if routed and _active_declarations(
            destination / Path(entry["path"]).parent, listed.stdout.splitlines(), test,
        ) != [path.name]:
            # One execution must supply the witness and it must be the recorded test.
            return [f"not-executed {identity}"]
    completed = subprocess.run(
        ["go", "test", *(["-json"] if routed else ["-v"]), "-count=1", "-run", f"^{re.escape(test)}$", target],
        cwd=str(destination),
        capture_output=True,
        text=True,
        env=environment,
        check=False,
    )
    if routed:
        # Only the events of the exact named test supply the witness. Package
        # setup and teardown, subtests and stderr are not part of its output.
        output, events = _named_test_events(completed.stdout, test)
        named_terminal = _terminal_actions(events)
    else:
        output = completed.stdout + "\n" + completed.stderr
        named_terminal = []
    passed_marker = f"--- PASS: {test}"
    failed_marker = f"--- FAIL: {test}"
    messages = [
        f"outcome assertion={assertion} test={test} invocation-status={completed.returncode} "
        f"case={case} row={row}"
    ]
    if routed:
        # Exactly one pass or fail of the exact test. A skip, a duplicate or a
        # conflicting pair is no result, and a marker spelled in text is data.
        ran_to_result = named_terminal in (["pass"], ["fail"])
    else:
        ran_to_result = passed_marker in output or failed_marker in output
    # A routed case reads execution from the named test's own events, so a
    # pinned field that spells the phrase is data. Other modes read the log.
    if (not routed and "no tests to run" in output) or not ran_to_result:
        messages[0] += " result=fail"
        messages.append(f"not-executed {identity}")
        return messages
    bad_results: list[str] = []
    results = _parse_marked(output, "MANIFEST_RESULT ", line_feed_only=routed, malformed=bad_results)
    matched = [
        item for item in results
        if item.get("case") == case and item.get("row") == row and item.get("assertion") == assertion
    ]
    if bad_results or not matched or (prior_case and len(results) != 1):
        messages[0] += " result=fail"
        if bad_results:
            messages.append(
                f"malformed-record {identity} marker=MANIFEST_RESULT count={len(bad_results)}"
            )
        messages.append(f"not-executed {identity}")
        return messages
    failed = False
    bad_inputs: list[str] = []
    inputs = _parse_marked(
        output, "MANIFEST_INPUT ", json_raw=prior_case, specification_input=specification,
        line_feed_only=routed, malformed=bad_inputs,
    )
    if bad_inputs:
        messages.append(f"malformed-record {identity} marker=MANIFEST_INPUT count={len(bad_inputs)}")
        failed = True
    if inputs and (not prior_case or len(inputs) == 1):
        observed_input = inputs[-1]
        for key in INPUT_KEYS:
            if observed_input.get(key, "") != expectation["inputs"].get(key, ""):
                messages.append(
                    f"input-mismatch {identity} field={key} "
                    f"expected={expectation['inputs'].get(key, '')} observed={observed_input.get(key, '')}"
                )
                failed = True
    else:
        messages.append(f"input-mismatch {identity}")
        failed = True
    bad_metas: list[str] = []
    metas = _parse_marked(output, "MANIFEST_META ", line_feed_only=routed, malformed=bad_metas)
    if bad_metas:
        messages.append(f"malformed-record {identity} marker=MANIFEST_META count={len(bad_metas)}")
        failed = True
    if template_free_binding and metas:
        messages.append(f"template-mismatch {identity} missing caller-template reference")
        failed = True
    elif template:
        if not metas:
            messages.append(f"template-mismatch {identity}")
            failed = True
        else:
            # The template fields are pinned too: every record is validated.
            mismatched = list(dict.fromkeys(
                f"field assertion={assertion} field=template.{key} "
                f"expected={template[key]} observed={meta.get(key, '')}"
                for meta in metas for key in TEMPLATE_KEYS
                if meta.get(key, "") != template[key]
            ))
            messages.extend(mismatched)
            failed = failed or bool(mismatched)
    canonical_fields = approval_fields | _structured_specification_fields(expectation)
    malformed: list[str] = []
    fields = _parse_marked(
        output, "MANIFEST_FIELD ", exact=prior_case, structured=new_binding or specification,
        canonical_fields=canonical_fields,
        line_feed_only=routed, malformed=malformed,
    )
    if malformed:
        messages.append(f"malformed-record {identity} marker=MANIFEST_FIELD count={len(malformed)}")
        failed = True
    by_name: dict[str, list[dict[str, str]]] = {}
    for item in fields:
        by_name.setdefault(item.get("field", ""), []).append(item)
    # One field identity for every case of an assigned checkout: a prior-output,
    # specification or binding record that names a field twice has no single value.
    if (prior_case or assigned) and len(by_name) != len(fields):
        messages.append(f"duplicate-field {identity}")
        failed = True

    def report(line: str) -> None:
        # Records that repeat one another are reported once.
        if line not in messages:
            messages.append(line)

    # Every occurrence of a field is validated: a later record never stands in
    # for an earlier one.
    for name, pin in pins.items():
        if not prior_case and name.startswith("template."):
            continue
        addition = not pin["present"] and (prior_case or name in approval_fields)
        display = _canonical(pin["value"]) if addition else pin["value"]
        for emitted in by_name.get(name) or [None]:
            if emitted is None or "expected" not in emitted or "observed" not in emitted:
                if not prior_case and name.startswith("binding."):
                    report(f"unexecuted-binding assertion={assertion}")
                else:
                    report(f"missing-field assertion={assertion} field={name}")
                failed = True
                continue
            observed = emitted["observed"]
            report(f"field assertion={assertion} field={name} expected={emitted['expected']} observed={observed}")
            if emitted["expected"] != display:
                failed = True
                continue
            if pin["present"] and observed == pin["value"]:
                continue
            if _approved(
                manifest, case, name, pin["present"], pin["value"] if pin["present"] else None,
                observed, canonical_values=prior_case or name in canonical_fields, exact_new=addition,
            ):
                continue
            failed = True
    for name, occurrences in by_name.items():
        if name in pins:
            continue
        for emitted in occurrences:
            if prior_case or emitted.get("expected") != emitted.get("observed"):
                report(
                    f"unapproved-difference: {name} assertion={assertion} "
                    f"expected={emitted.get('expected', '')} observed={emitted.get('observed', '')}"
                )
                failed = True
    if prior_case:
        old_status = expectation["references"][0]["projection"]["status"]
        messages.append(
            f"field {identity} field=execution_status expected={old_status} observed={completed.returncode}"
        )
        failed |= completed.returncode != old_status
        if routed and named_terminal == ["fail"] and completed.returncode == 0:
            # A zero status cannot erase a failing test, whatever status is pinned.
            messages.append(f"test-failed {identity}")
            failed = True
    elif routed and named_terminal == ["fail"]:
        messages.append(f"test-failed {identity}")
        failed = True
    elif completed.returncode != 0 and not failed:
        messages.append(f"invocation-failed {identity}")
        failed = True
    messages[0] += " result=fail" if failed or any(line.startswith(("input-mismatch", "not-executed", "template-mismatch", "unexecuted", "missing-field", "unapproved")) for line in messages[1:]) else " result=pass"
    return messages


def _named_test_events(stdout: str, test: str) -> tuple[str, list[str]]:
    """The output and the actions of exactly ``test`` in a ``go test -json`` stream.

    Output of the package outside any test, of a subtest and of a sibling is
    attributed by Go to another name and is left out. Chunks of one test are
    joined in order, so a record split across chunks stays whole.
    """
    chunks: list[str] = []
    actions: list[str] = []
    # One event ends at the line feed. A JSON string may hold U+0085 or U+2028.
    for line in stdout.split("\n"):
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        if not isinstance(event, dict) or event.get("Test") != test:
            continue
        if event.get("Action") == "output" and isinstance(event.get("Output"), str):
            chunks.append(event["Output"])
        elif isinstance(event.get("Action"), str):
            actions.append(event["Action"])
    return "".join(chunks), actions


def _terminal_actions(events: Sequence[str]) -> list[str]:
    """The terminal actions among the actions of one test, in stream order."""
    return [action for action in events if action in ("pass", "fail", "skip")]


def _package_target(path: str) -> str:
    package = str(Path(path).parent)
    return "." if package in ("", ".") else "./" + package


def _active_declarations(directory: Path, files: Sequence[str], test: str) -> list[str]:
    """The active test files of a package that declare ``test``.

    ``go test -run`` runs every active test of that name, in the package and in
    its external test package, so a witness is attributable to the recorded file
    only when no other active file declares the same name.
    """
    pattern = re.compile(rf"\bfunc\s+{re.escape(test)}\s*\(")
    found = []
    for name in sorted(set(files)):
        try:
            text = (directory / name).read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            return [name, ""]
        if pattern.search(closure.blank_source(text)):
            found.append(name)
    return found


def _list_test_files(destination: Path, target: str, environment: dict[str, str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        ["go", "list", "-f", "{{range .TestGoFiles}}{{println .}}{{end}}"
         "{{range .XTestGoFiles}}{{println .}}{{end}}", target],
        cwd=destination, capture_output=True, text=True, env=environment, check=False,
    )


def _run_transferred(
    destination: Path, entry: dict[str, Any], move: str, routed: bool = False,
) -> tuple[list[str], bool]:
    """Run one transferred assertion's destination test.

    An empty patterns list does not skip this. The invocation counts as
    executed only when that test runs and its own output names the assertion.
    In a routed checkout the recorded file must also be a build-participating
    file that is the only active declaration of the test, so a sibling file of
    the package cannot stand in for it.
    """
    name = str(entry.get("name") or "")
    test = str(entry.get("test") or "")
    function = str(entry.get("function") or "")
    identity = f"assertion={name} function={function} test={test} row={move}"
    outcome = (
        f"outcome assertion={name} test={test} invocation-status={{status}} "
        f"case= row={move} result=fail"
    )
    if not test or not entry.get("path"):
        return [f"not-executed {identity}"], False
    environment = os.environ.copy()
    environment.update({
        "GOWORK": "off",
        "GOFLAGS": "-mod=mod",
        "GOPROXY": "off",
        "GOSUMDB": "off",
        "GO111MODULE": "on",
        "MANIFEST_CASE": "",
        "MANIFEST_ROW": move,
        "MANIFEST_ASSERTION": name,
        "MANIFEST_FUNCTION": function,
        "MANIFEST_RAW": "",
        "MANIFEST_QUALIFIERS": "",
        "MANIFEST_CLOCK": "",
        "MANIFEST_STATE": "",
        "MANIFEST_ORIGIN": "",
        "MANIFEST_QUALITY": "",
        "MANIFEST_SOURCE": "",
        "MANIFEST_TIMING": "",
        "MANIFEST_PROVENANCE": "",
        "MANIFEST_PINNED_FIELDS": "{}",
    })
    if routed:
        listed = _list_test_files(destination, _package_target(entry["path"]), environment)
        recorded = Path(entry["path"])
        if listed.returncode != 0:
            # The listing itself failed, for instance for a module that is not
            # available: keep Go's own error beside the verdict. It is not a
            # missing declaration, and no other witness is run.
            return [f"not-executed {identity}", *listed.stderr.splitlines()], False
        if (
            recorded.name not in listed.stdout.splitlines()
            or _active_declarations(
                destination / recorded.parent, listed.stdout.splitlines(), test,
            ) != [recorded.name]
        ):
            return [f"not-executed {identity}"], False
    completed = subprocess.run(
        ["go", "test", *(["-json"] if routed else ["-v"]), "-count=1", "-run", f"^{test}$",
         _package_target(entry["path"])],
        cwd=str(destination),
        capture_output=True,
        text=True,
        env=environment,
        check=False,
    )
    passed_marker = f"--- PASS: {test}"
    failed_marker = f"--- FAIL: {test}"
    if routed:
        # In an assigned checkout only the events of the exact test count.
        output, events = _named_test_events(completed.stdout, test)
        terminal = _terminal_actions(events)
        ran = terminal in (["pass"], ["fail"])
        test_failed = terminal == ["fail"]
    else:
        output = completed.stdout + "\n" + completed.stderr
        ran = "no tests to run" not in output and (passed_marker in output or failed_marker in output)
        test_failed = failed_marker in output
    bad_results: list[str] = []
    results = _parse_marked(
        output, "MANIFEST_RESULT ", line_feed_only=routed, malformed=bad_results,
    )
    named = any(item.get("assertion") == name for item in results)
    if not ran or not named or bad_results:
        return [outcome.format(status=completed.returncode), f"not-executed {identity}"], False
    if completed.returncode != 0 or test_failed:
        return [outcome.format(status=completed.returncode)], True
    return [
        (
            f"outcome assertion={name} test={test} invocation-status={completed.returncode} "
            f"case= row={move} result=pass"
        ),
    ], True


def _run_test_comparison(destination: Path, entry: dict[str, Any], move: str) -> list[str]:
    test = entry["test"]
    path = Path(entry["path"])
    identity = (
        f"row={move} source={entry['file']}:{entry['name']} "
        f"destination={entry['repository']}:{path} test={test}"
    )
    missing = f"not-executed {identity}"
    file = destination / path
    if not file.is_file() or not re.search(
        rf"\bfunc\s+{re.escape(test)}\s*\(", closure.blank_source(file.read_text(encoding="utf-8"))
    ):
        return [missing]
    environment = {**os.environ, "GOWORK": "off", "GOFLAGS": "-mod=mod",
                   "GOPROXY": "off", "GOSUMDB": "off", "GO111MODULE": "on"}
    target = _package_target(entry["path"])
    listed = _list_test_files(destination, target, environment)
    if listed.returncode != 0 or path.name not in listed.stdout.splitlines():
        return [missing, *listed.stderr.splitlines()]
    completed = subprocess.run(
        ["go", "test", "-json", "-count=1", "-run", f"^{re.escape(test)}$", target],
        cwd=destination, capture_output=True, text=True, env=environment, check=False,
    )
    terminal = _terminal_actions(_named_test_events(completed.stdout, test)[1])
    result = "pass" if terminal == ["pass"] and completed.returncode == 0 else "fail"
    messages = [f"test-outcome {identity} invocation-status={completed.returncode} result={result}"]
    if terminal not in (["pass"], ["fail"]):
        messages.append(missing)
    if result == "fail":
        messages.extend(completed.stderr.splitlines())
    return messages


def _ordinary_owners(manifest: dict[str, Any], donor_identity: Any) -> set[Any]:
    """The repositories that have ordinary (not cross-repository) work.

    The ordinary owner of a destination is the repository it actually names.
    A destination without a repository belongs to the donor, as before.
    """
    cross_cases = {
        item["case"] for item in manifest["expectations"] if _is_cross_repository(item)
    }
    owners: set[Any] = set()
    if _same_repository_destinations(manifest):
        owners.add(donor_identity)
    for entry in manifest["destinations"]:
        if entry.get("kind") in {"test", "assertion"} or (
            entry.get("kind") == "case" and entry.get("case") not in cross_cases
        ):
            owners.add(
                _repository_identity(entry.get("repository"))
                if _text_present(entry.get("repository")) else donor_identity
            )
    return owners


def _entry_checkout(
    manifest: dict[str, Any], entry: dict[str, Any], routes: dict[str, Path], destination: Path | None,
) -> Path | None:
    """The one checkout where a destination entry's file is checked and its test runs.

    A cross-repository case runs in its destination repository's checkout. In a
    routed comparison an ordinary case, test or assertion of a repository that
    has an explicit assignment runs there too. The donor, files without a
    repository and unassigned ordinary work use ``destination``.
    """
    donor_identity = _repository_identity((manifest.get("donor") or {}).get("repository"))
    cross_cases = {
        item["case"] for item in manifest["expectations"] if _is_cross_repository(item)
    }
    owner = (
        _repository_identity(entry.get("repository")) if _text_present(entry.get("repository"))
        else donor_identity
    )
    if entry.get("kind") == "case" and entry.get("case") in cross_cases:
        return routes.get(owner)
    if cross_cases and owner != donor_identity and owner in routes:
        return routes[owner]
    return destination


def _checkout_routes(
    manifest: dict[str, Any], destination: Path | None, assignments: Sequence[tuple[str, Path]],
) -> tuple[dict[str, Path], list[str]]:
    """Resolve the checkout of each repository that a routed comparison names.

    A repository has exactly one assignment. The donor-side checkout is
    ``destination`` and takes no assignment. A cross-repository case needs the
    assignment of its destination repository. In a routed comparison the
    ordinary work of a repository with an assignment uses that checkout too,
    and the donor, files without a repository and unassigned ordinary work use
    ``destination``. An assignment that nothing names is not accepted.
    """
    donor = (manifest.get("donor") or {}).get("repository")
    donor_identity = _repository_identity(donor)
    cross_cases = {
        item["case"] for item in manifest["expectations"] if _is_cross_repository(item)
    }
    ordinary_owners = _ordinary_owners(manifest, donor_identity)
    needed = {
        _repository_identity(entry.get("repository")) for entry in manifest["destinations"]
        if entry.get("kind") == "case" and entry.get("case") in cross_cases
        and _text_present(entry.get("repository"))
    }
    errors: list[str] = []
    assigned: dict[str, set[Path]] = {}
    # An ordinary owner already accepted by the list-key grammar (for example
    # ``_lab``) may be assigned; the donor and a cross-repository owner may not.
    list_only = {
        owner for owner in ordinary_owners if owner != donor_identity and owner not in needed
    } if cross_cases else set()
    invalid = sorted({
        repository for repository, _path in assignments
        if _REPOSITORY_KEY.fullmatch(repository) is None and not (
            _LIST_KEY.fullmatch(repository) is not None
            and _repository_identity(repository) in list_only
        )
    })
    errors.extend(f"invalid-repository: {repository}" for repository in invalid)
    assignments = [item for item in assignments if item[0] not in invalid]
    if cross_cases:
        # Only a routed comparison sends ordinary work to an assigned checkout;
        # without a routed case the assignment is unused, as before.
        named = {_repository_identity(repository) for repository, _path in assignments}
        needed |= (ordinary_owners - {donor_identity}) & named
    # A directory is checked as supplied: resolving first would collapse a
    # trailing ``..`` of a missing directory onto its existing parent.
    absent_checkouts: set[str] = set()
    for repository, path in assignments:
        identity = _repository_identity(repository)
        if not path.is_dir() and (identity == donor_identity or identity in needed):
            absent_checkouts.add(identity)
            continue
        assigned.setdefault(identity, set()).add(path.resolve())
    routes: dict[str, Path] = {}
    for repository, paths in sorted(assigned.items()):
        if len(paths) > 1 or (
            repository == donor_identity and (destination is None or paths != {destination.resolve()})
        ):
            errors.append(f"ambiguous-checkout: {repository}")
        elif repository not in needed:
            errors.append(f"unused-checkout: {repository}")
        else:
            routes[repository] = next(iter(paths))
    for repository in sorted(needed - set(routes) - set(assigned) - absent_checkouts):
        errors.append(f"checkout: {repository}")
    for repository in sorted(absent_checkouts):
        errors.append(f"checkout: {repository}")
        routes.pop(repository, None)
    for repository, path in sorted(routes.items()):
        if not path.is_dir():
            errors.append(f"checkout: {repository}")
    # --destination serves the donor and every ordinary owner without an
    # assignment in this comparison, each judged by the destination it names.
    users = {owner for owner in ordinary_owners if owner == donor_identity or owner not in needed}
    destination_ready = destination is not None and destination.is_dir()
    if users and not destination_ready:
        errors.extend(
            f"checkout: {donor if owner == donor_identity else owner}"
            for owner in sorted(users, key=str)
        )
    # Distinct repositories never share one directory, so one checkout cannot
    # certify two witnesses. Symlinked and equivalent spellings are one directory.
    routed_ordinary = sorted(name for name in routes if name in ordinary_owners)
    if not users and destination_ready and len(routed_ordinary) == 1:
        # No other owner uses --destination, so it can only be a second checkout
        # of the single routed owner of ordinary work, which conflicts. With
        # several assigned owners it belongs to none of them and is ignored.
        repository = routed_ordinary[0]
        path = routes[repository]
        if path.is_dir() and not os.path.samefile(path, destination):
            errors.append(f"ambiguous-checkout: {repository}")
    occupied: list[tuple[Any, Path]] = sorted(routes.items())
    if destination_ready:
        occupied.extend((owner, destination) for owner in sorted(users, key=str))
    colliding: set[Any] = set()
    for index, (first_name, first_path) in enumerate(occupied):
        for second_name, second_path in occupied[index + 1:]:
            if (
                first_name != second_name and first_path.is_dir() and second_path.is_dir()
                and os.path.samefile(first_path, second_path)
            ):
                colliding.update((first_name, second_name))
    # A routed repository still collides with any other owner sharing its
    # directory, so ordinary work cannot hide the alias.
    for repository in sorted(name for name in colliding if name in routes):
        if f"ambiguous-checkout: {repository}" not in errors:
            errors.append(f"ambiguous-checkout: {repository}")
    return routes, errors


def _ambiguous_destination_errors(manifest: dict[str, Any]) -> list[str]:
    """Two spellings of one repository used as distinct manifest keys.

    A cross-repository compare routes by repository identity, so it cannot
    tell two literal keys of one repository apart. Receipt coverage and the
    sealed path lists keep them distinct, so the pair is refused rather than
    merged. A single literal key is still reachable under either name.
    """
    literals: dict[Any, set[str]] = {}
    donor = (manifest.get("donor") or {}).get("repository")
    names = [donor]
    names.extend(entry.get("repository") for entry in manifest.get("destinations") or [])
    names.extend(entry.get("repository") for entry in manifest.get("paths") or [])
    for name in names:
        if isinstance(name, str) and name:
            literals.setdefault(_repository_identity(name), set()).add(name)
    return [
        f"ambiguous-destination: {identity}"
        for identity, spellings in sorted(literals.items(), key=lambda item: str(item[0]))
        if len(spellings) > 1
    ]


def compare(
    manifest_path: Path, destination: Path | None,
    assignments: Sequence[tuple[str, Path]] = (),
) -> int:
    manifest = load_json(manifest_path)
    before = manifest_path.read_bytes()
    if "donor-repository: missing" in _repository_key_problems(manifest):
        # No seal can be checked without an identified donor.
        return emit(["donor-repository: missing"])
    # compare reads references from the tool checkout and does not require the donor.
    reference_errors = []
    for expectation in manifest["expectations"]:
        reference_errors.extend(_pin_conflict_errors(expectation))
        for reference in expectation.get("references") or []:
            _reloaded, problem = _reload_reference(repo_root(), reference)
            if problem:
                reference_errors.append(problem)
    reference_errors.extend(_difference_errors(manifest))
    reference_errors.extend(_absence_contradiction_errors(manifest))
    reference_errors.extend(_binding_problems(manifest))
    reference_errors.extend(_direct_case_problems(manifest))
    reference_errors.extend(_test_comparison_problems(manifest))
    if any(_is_cross_repository(item) for item in manifest["expectations"]):
        # The inline lists select the routed witness, so they must match their seal.
        reference_errors.extend(_list_problem(manifest_path, manifest))
    routes, route_errors = _checkout_routes(manifest, destination, assignments)
    reference_errors.extend(route_errors)
    if destination is not None:
        reference_errors.extend(
            f"absent: {path}" for path in sorted(_same_repository_destinations(manifest))
            if not (destination / path).is_file()
        )
    cross_cases = {item["case"] for item in manifest["expectations"] if _is_cross_repository(item)}
    # The file check and the invocation use one checkout: the routed one for a
    # cross-repository case and for ordinary work of an assigned repository.
    for entry in manifest["destinations"]:
        if entry.get("kind") not in {"case", "test", "assertion"} or not _text_present(entry.get("repository")):
            continue
        routed = routes.get(_repository_identity(entry.get("repository")))
        if routed is not None and _entry_checkout(manifest, entry, routes, destination) == routed:
            if not _routed_file(routed, entry.get("path")):
                reference_errors.append(f"absent: {entry.get('repository')}:{entry.get('path')}")
    if reference_errors:
        return emit(reference_errors)
    expectations = {item["case"]: item for item in manifest["expectations"]}
    messages: list[str] = []
    ran = False
    # Transferred assertions are destination checks even when patterns is empty.
    # Success requires those checks to have run; zero executions name the move.
    declared = list(manifest.get("assertions") or [])
    executed: set[tuple[str, str]] = set()
    move = str(manifest.get("row") or "")
    for entry in manifest["destinations"]:
        if entry.get("kind") == "test":
            messages.extend(_run_test_comparison(
                _entry_checkout(manifest, entry, routes, destination), entry, move,
            ))
            ran = True
            continue
        if entry.get("kind") == "assertion":
            checkout = _entry_checkout(manifest, entry, routes, destination)
            lines, did_run = _run_transferred(
                checkout, entry, move, routed=checkout is not destination,
            )
            messages.extend(lines)
            if did_run:
                executed.add((
                    str(entry.get("package") or ""),
                    str(entry.get("function") or ""),
                    str(entry.get("name") or ""),
                ))
            continue
        if entry.get("kind") != "case":
            continue
        ran = True
        expectation = expectations.get(entry["case"])
        if expectation is None:
            messages.append(f"row: {entry['row']}")
            continue
        checkout = _entry_checkout(manifest, entry, routes, destination)
        if _is_cross_repository(expectation):
            messages.append(
                f"route case={entry['case']} row={entry['row']} assertion={entry['assertion']} "
                f"repository={entry['repository']}"
            )
        messages.extend(_run_case(
            checkout, entry, expectation, manifest, assigned=checkout is not destination,
        ))
    seen_destinations = {
        (str(entry.get("package") or ""), str(entry.get("function") or ""), str(entry.get("name") or ""))
        for entry in manifest["destinations"]
        if entry.get("kind") == "assertion"
    }
    for assertion in declared:
        key = (
            str(assertion.get("package") or ""),
            str(assertion.get("function") or ""),
            str(assertion.get("name") or ""),
        )
        if key in executed or key in seen_destinations:
            continue
        messages.append(
            "not-executed "
            f"assertion={assertion.get('name', '')} function={assertion.get('function', '')} test= row={move}"
        )
    if declared and not executed:
        messages.append(f"not-executed move={move}")
    for pattern in manifest["patterns"]:
        for case in pattern.get("cases") or []:
            found = any(
                item.get("kind") == "case"
                and item.get("case") == case
                and item.get("row") == pattern["row"]
                and item.get("assertion") == pattern["assertion"]
                for item in manifest["destinations"]
            )
            if not found:
                messages.append(
                    "not-executed "
                    f"case={case} row={pattern['row']} assertion={pattern['assertion']} test="
                )
                messages.append(f"row: {pattern['row']}")
    if manifest_path.read_bytes() != before:
        messages.append("compare-wrote")
    failed = any(
        line.endswith("result=fail") or line.startswith((
            "not-executed", "input-mismatch", "unapproved-difference", "row:",
            "unexecuted-binding", "missing-field", "invocation-failed",
            "template-mismatch", "compare-wrote",
        ))
        for line in messages
    )
    if not failed and not ran and not manifest["patterns"] and not declared:
        import sys
        sys.stdout.write("compare: ok\n")
        return 0
    if failed:
        # Keep passing outcomes visible beside the failures. Without a routed case the
        # output keeps its sorted form; a route line stays before its case's outcome.
        if not cross_cases:
            return emit(messages) or 1
        ordered = list(dict.fromkeys(messages))
        import sys
        sys.stdout.write("".join(line + "\n" for line in ordered))
        return 1
    import sys
    sys.stdout.write("".join(line + "\n" for line in messages))
    sys.stdout.write("compare: ok\n")
    return 0


def _field_assignment(line: str) -> tuple[str, str] | None:
    if "=" not in line:
        return None
    key, value = line.split("=", 1)
    if not key or key[0].isdigit():
        return None
    allowed = set("abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789_.-")
    if any(character not in allowed for character in key):
        return None
    return key, value


def _output_delta(old: str, new: str) -> tuple[list[dict[str, Any]], bool]:
    """Changed field occurrences, and whether any other bytes differ.

    Each `field=value` line is its own occurrence. A later line does not
    replace an earlier line of the same field. A changed value, an added field
    line and a removed field line are changes; the order of every other line
    and every line ending are other bytes.
    """

    def split(text: str) -> tuple[dict[str, list[str]], list[str]]:
        fields: dict[str, list[str]] = {}
        residual: list[str] = []
        for line in text.splitlines():
            assignment = _field_assignment(line)
            if assignment is None:
                residual.append(line)
                continue
            fields.setdefault(assignment[0], []).append(assignment[1])
        return fields, residual

    old_fields, old_residual = split(old)
    new_fields, new_residual = split(new)
    changes: list[dict[str, Any]] = []
    for field in sorted(set(old_fields) | set(new_fields)):
        old_values = old_fields.get(field, [])
        new_values = new_fields.get(field, [])
        shared = min(len(old_values), len(new_values))
        for index in range(shared):
            if old_values[index] == new_values[index]:
                continue
            changes.append({
                "field": field,
                "old_present": True,
                "old": old_values[index],
                "new": new_values[index],
            })
        for value in new_values[shared:]:
            changes.append({
                "field": field,
                "old_present": False,
                "old": None,
                "new": value,
            })
        for value in old_values[shared:]:
            changes.append({
                "field": field,
                "old_present": True,
                "old": value,
                "new": None,
            })
    residual = (
        old_residual != new_residual
        or (not changes and old != new)
        or not _same_structure(old, new)
    )
    return changes, residual


def _output_lines(text: str) -> list[tuple[Any, str]]:
    """Each line as its identity and its ending.

    A field line is identified by its field and occurrence, any other line by
    its text.
    """
    seen: dict[str, int] = {}
    lines: list[tuple[Any, str]] = []
    for whole in text.splitlines(keepends=True):
        body = whole.splitlines()[0]
        identity: Any = body
        assignment = _field_assignment(body)
        if assignment is not None:
            field = assignment[0]
            seen[field] = seen.get(field, 0) + 1
            identity = (field, seen[field])
        lines.append((identity, whole[len(body):]))
    return lines


def _same_structure(old: str, new: str) -> bool:
    """True when added and removed field lines are all that moves a line.

    The lines both outputs hold keep their order and their endings, the output
    ends as it did, and an added line brings no other kind of ending.
    """
    old_lines, new_lines = _output_lines(old), _output_lines(new)
    fields = lambda lines: {identity for identity, _ in lines if isinstance(identity, tuple)}
    shared = fields(old_lines) & fields(new_lines)
    kept = lambda lines: [
        (identity, ending) for identity, ending in lines
        if not isinstance(identity, tuple) or identity in shared
    ]
    old_kept, new_kept = kept(old_lines), kept(new_lines)
    if [identity for identity, _ in old_kept] != [identity for identity, _ in new_kept]:
        return False
    old_endings = {ending for _, ending in old_lines if ending}
    new_endings = {ending for _, ending in new_lines if ending}
    if old_endings:
        if not new_endings <= old_endings:
            return False
    elif len(new_endings) > 1 or not new_endings <= {"\n", "\r\n"}:
        return False
    if old_lines and new_lines and old_lines[-1][1] != new_lines[-1][1]:
        return False
    # A line that was or becomes the last one gains or loses the separator of an
    # added or removed line; every other shared line keeps its own ending.
    last = (old_lines[-1][0] if old_lines else None, new_lines[-1][0] if new_lines else None)
    return all(
        old_ending == new_ending or identity in last
        for (identity, old_ending), (_, new_ending) in zip(old_kept, new_kept)
    )


def _difference_matches(diff: dict[str, Any], change: dict[str, Any]) -> bool:
    if diff.get("field") != change["field"]:
        return False
    old_present = bool(diff.get("old_present", True))
    if old_present != change["old_present"]:
        return False
    old, new = change["old"], change["new"]
    approved_old = diff.get("old")
    if new is None and isinstance(approved_old, str):
        return diff.get("new") is None and old == approved_old
    if _structured_difference(diff):
        try:
            old = loads(old) if old is not None else None
            new = loads(new) if new is not None else None
        except json.JSONDecodeError:
            return False
    return _difference_values_match(diff, old, new)


def _output_errors(manifest: dict[str, Any], record: dict[str, Any]) -> list[str]:
    """Name output changes that the approved vectors do not account for.

    A listed vector accounts for a change only when its case covers the result
    case, the old and new outputs differ by that field's `field=value` line,
    and the vector names the same old presence, old value and new value.
    ``*`` is the only case that covers a different result. Any other byte
    change is unapproved, including when another approved vector such as
    execution_status is present.
    """
    old = record.get("old_output", "")
    new = record.get("new_output", "")
    if old is None:
        old = ""
    if new is None:
        new = ""
    if old == new:
        return []
    changes, residual = _output_delta(str(old), str(new))
    errors: list[str] = []
    if residual:
        errors.append("unapproved-difference: output")
    result_case = str(record.get("case") or "*")
    differences = list(record.get("differences") or [])
    used = [False] * len(differences)
    for change in changes:
        match_at = None
        for index, diff in enumerate(differences):
            if used[index] or not _difference_matches(diff, change):
                continue
            vector_case = diff.get("case", result_case)
            if not _case_covers(vector_case, result_case):
                continue
            if not _approved(
                manifest,
                vector_case,
                change["field"],
                change["old_present"],
                diff.get("old"),
                diff.get("new"),
            ):
                continue
            match_at = index
            break
        if match_at is None:
            errors.append(f"unapproved-difference: {change['field']}")
        else:
            used[match_at] = True
    return errors


def _status_errors(manifest: dict[str, Any], case: str, record: dict[str, Any]) -> list[str]:
    """The one judgement of a status change, for a result and a stored receipt."""
    old_status = int(record["old_status"])
    new_status = int(record["new_status"])
    if old_status == new_status or _status_vector_matches(manifest, case, old_status, new_status):
        return []
    return ["unapproved-difference: execution_status"]


def _judge_receipt(manifest: dict[str, Any], result: dict[str, Any]) -> list[str]:
    errors = []
    errors.extend(_difference_errors(manifest))
    if result["tested_donor_sha"] != manifest["donor"]["sha"]:
        errors.append("donor-sha")
    if result["tested_destination_commit"] != result["commit"]:
        errors.append("destination-commit")
    result_case = str(result.get("case", "*"))
    errors.extend(_status_errors(manifest, result_case, result))
    differences = result.get("differences") or []
    for diff in differences:
        if not _case_covers(diff.get("case"), result_case):
            errors.append(f"unapproved-difference: {diff['field']}")
            continue
        old_present = bool(diff.get("old_present", True))
        if not _approved(
            manifest,
            diff["case"],
            diff["field"],
            old_present,
            diff.get("old"),
            diff.get("new"),
        ):
            errors.append(f"unapproved-difference: {diff['field']}")
    errors.extend(_output_errors(manifest, result))
    return errors


def receipt(manifest_path: Path, result: dict[str, Any], checkouts: dict[str, Path]) -> int:
    manifest = load_json(manifest_path)
    original = manifest_path.read_bytes()
    errors = _judge_receipt(manifest, result)
    repository = result["repository"]
    if repository not in _destination_repositories(manifest):
        errors.append(f"not-destination: {repository}")
    checkout = checkouts.get(repository)
    if checkout is None:
        errors.append(f"checkout: {repository}")
    else:
        commit = result["tested_destination_commit"]
        for entry in manifest["destinations"]:
            if entry["repository"] != repository:
                continue
            if not gitstore.path_exists(checkout, commit, entry["path"]):
                errors.append(f"absent: {entry['path']}")
    if result["kind"] == "whole-session":
        for existing in manifest.get("receipts") or []:
            if (
                existing.get("kind") == "row"
                and existing.get("repository") == repository
                and existing.get("destination_commit") == result["commit"]
            ):
                errors.append("destination-commit")
    if result["kind"] == "standalone-classifier":
        compared = set(result.get("compared") or [])
        for surface in CLASSIFIER_SURFACES:
            if surface not in compared:
                errors.append(f"classifier-surface: {surface}")
    if errors:
        if manifest_path.read_bytes() != original:
            errors.append("receipt-wrote")
        return emit(errors)
    entry = {
        "repository": repository,
        "kind": result["kind"],
        "case": str(result.get("case", "*")),
        "donor_sha": result["tested_donor_sha"],
        "destination_commit": result["tested_destination_commit"],
        "old_status": int(result["old_status"]),
        "new_status": int(result["new_status"]),
        "old_output": result.get("old_output", ""),
        "new_output": result.get("new_output", ""),
        "differences": result.get("differences") or [],
        "compared": result.get("compared") or [],
        "outcome": "approved-difference" if result.get("differences") or result.get("old_output") != result.get("new_output") or int(result["old_status"]) != int(result["new_status"]) else "equal",
    }
    manifest["receipts"] = list(manifest.get("receipts") or []) + [entry]
    manifest_path.write_text(dump(manifest), encoding="utf-8")
    import sys
    sys.stdout.write(dump(entry))
    return 0


def _receipt_ok(receipt_entry: dict[str, Any], manifest: dict[str, Any]) -> bool:
    if _difference_errors(manifest):
        return False
    if receipt_entry.get("donor_sha") != manifest["donor"]["sha"]:
        return False
    if receipt_entry.get("destination_commit") in ("", None):
        return False
    if receipt_entry.get("outcome") not in {"equal", "approved-difference"}:
        return False
    result_case = str(receipt_entry.get("case") or "*")
    if _status_errors(manifest, result_case, receipt_entry):
        return False
    for diff in receipt_entry.get("differences") or []:
        if not _case_covers(diff.get("case"), result_case):
            return False
        if not _approved(
            manifest,
            diff["case"],
            diff["field"],
            bool(diff.get("old_present", True)),
            diff.get("old"),
            diff.get("new"),
        ):
            return False
    if _output_errors(manifest, receipt_entry):
        return False
    return True


def _destination_repositories(manifest: dict[str, Any]) -> set[str]:
    donor = (manifest.get("donor") or {}).get("repository")
    names: set[str] = set()
    for entry in manifest.get("destinations") or []:
        repository = entry.get("repository")
        if repository:
            names.add(repository)
    for entry in manifest.get("paths") or []:
        repository = entry.get("repository")
        if repository and repository != donor:
            names.add(repository)
    return names


def _destination_receipts_cover(manifest: dict[str, Any]) -> bool:
    repositories = _destination_repositories(manifest)
    if not repositories:
        return False
    present = {repository: set() for repository in repositories}
    for receipt_entry in manifest.get("receipts") or []:
        if receipt_entry.get("kind") not in {"row", "whole-session"}:
            continue
        if not _receipt_ok(receipt_entry, manifest):
            return False
        repository = receipt_entry.get("repository")
        if repository in present:
            present[repository].add(receipt_entry["kind"])
    needed = {"row", "whole-session"}
    return all(needed <= kinds for kinds in present.values())


def _expand_grant(grant: str, files: list[str]) -> list[str]:
    if grant.endswith("/"):
        return [path for path in files if path.startswith(grant)]
    if "*" in grant or "?" in grant:
        from fnmatch import fnmatch
        return [path for path in files if fnmatch(path, grant)]
    if grant in files:
        return [grant]
    prefix = grant.rstrip("/") + "/"
    nested = [path for path in files if path.startswith(prefix)]
    return nested


def _covers_requested_donor(manifest: dict[str, Any], spec: dict[str, Any]) -> bool:
    """A covering manifest names the gateway donor at the requested revision."""
    donor = manifest.get("donor") or {}
    requested_repository = spec.get("donor_repository") or "gateway"
    return donor.get("repository") == requested_repository and donor.get("sha") == spec.get("donor_sha")


def _manifest_covers_classifier(manifest: dict[str, Any]) -> bool:
    """True when the donor side of this manifest includes the offline classifier."""
    donor = (manifest.get("donor") or {}).get("repository")
    for entry in manifest.get("paths") or []:
        if entry.get("repository") != donor:
            continue
        for path in entry.get("paths") or []:
            if str(path).startswith(CLASSIFIER_PREFIXES):
                return True
    for symbol in manifest.get("symbols") or []:
        if str(symbol.get("file") or "").startswith(CLASSIFIER_PREFIXES):
            return True
    return False


def _classifier_destination_revisions(manifest: dict[str, Any]) -> set[tuple[str, str]]:
    """Repository and commit pairs already recorded for the classifier destination.

    The pair is the destination repository of a classifier symbol, or of a
    sealed destination path under the classifier prefixes, together with the
    destination commit of a passing row or whole-session receipt for that
    repository. A standalone receipt has to name one of those pairs.
    """
    names = {
        symbol["name"]
        for symbol in manifest.get("symbols") or []
        if str(symbol.get("file") or "").startswith(CLASSIFIER_PREFIXES)
    }
    repositories: set[str] = set()
    for entry in manifest.get("destinations") or []:
        if entry.get("kind") == "symbol" and entry.get("name") in names and entry.get("repository"):
            repositories.add(entry["repository"])
    donor = (manifest.get("donor") or {}).get("repository")
    for entry in manifest.get("paths") or []:
        repository = entry.get("repository")
        if not repository or repository == donor:
            continue
        for path in entry.get("paths") or []:
            if str(path).startswith(CLASSIFIER_PREFIXES):
                repositories.add(repository)
    revisions: set[tuple[str, str]] = set()
    for receipt_entry in manifest.get("receipts") or []:
        if receipt_entry.get("kind") not in {"row", "whole-session"}:
            continue
        if not _receipt_ok(receipt_entry, manifest):
            continue
        repository = receipt_entry.get("repository")
        commit = receipt_entry.get("destination_commit")
        if repository in repositories and commit:
            revisions.add((str(repository), str(commit)))
    return revisions


def _standalone_binds_classifier(receipt_entry: dict[str, Any], manifest: dict[str, Any]) -> bool:
    """True when this receipt is the classifier destination's own standalone proof."""
    if receipt_entry.get("kind") != "standalone-classifier" or not _receipt_ok(receipt_entry, manifest):
        return False
    compared = set(receipt_entry.get("compared") or [])
    if any(surface not in compared for surface in CLASSIFIER_SURFACES):
        return False
    if not _manifest_covers_classifier(manifest):
        return False
    named = (str(receipt_entry.get("repository") or ""), str(receipt_entry.get("destination_commit") or ""))
    return named in _classifier_destination_revisions(manifest)


def deletion(spec: dict[str, Any], gateway: Path) -> int:
    row = spec["row"]
    if row not in DELETION_ROWS:
        return emit([f"row: {row}"])
    ledger_commit = spec["ledger_commit"]
    if not gitstore.commit_exists(gateway, ledger_commit):
        return emit([f"ledger-absent: tools/boundary"])
    ledger_listing = gitstore.run_git(
        gateway, ["ls-tree", "-r", "--name-only", ledger_commit, "tools/boundary"], check=False
    )
    if ledger_listing.returncode != 0 or not ledger_listing.stdout.strip():
        return emit(["ledger-absent: tools/boundary"])
    ledger_paths = [line for line in ledger_listing.stdout.splitlines() if line]
    blobs = gitstore.read_blobs(gateway, ledger_commit, ledger_paths)
    findings = []
    for path, blob in blobs.items():
        for line in blob.decode(errors="replace").splitlines():
            if not line or line.startswith("#"):
                continue
            parts = line.split("\t")
            if len(parts) != 4:
                continue
            finding_path, kind, item, owner = parts
            if owner == row:
                findings.append({"path": finding_path, "kind": kind, "item": item})
    manifest_paths = [Path(item) for item in spec["manifests"]]
    manifests = [load_json(path) for path in manifest_paths]
    errors: list[str] = []
    for finding in findings:
        covered = False
        partial = False
        for manifest in manifests:
            donor_paths: list[str] = []
            for entry in manifest["paths"]:
                if entry["repository"] == manifest["donor"]["repository"]:
                    donor_paths.extend(entry["paths"])
            symbol_files = {item["file"] for item in manifest["symbols"]}
            if finding["path"] not in donor_paths and finding["path"] not in symbol_files:
                continue
            # A symbol-level record proves its symbols moved, not a whole file:
            # a file it moves in part, or lists as shared, is not covered by it.
            # A manifest that lost its symbols but keeps symbol-level
            # destination or stay records is still a symbol-level record.
            if any("package" in item for item in manifest["symbols"]) or any(
                item.get("kind") == "symbol" and "package" in item
                for item in list(manifest["destinations"]) + list(manifest["stays"])
            ):
                partial = True
                continue
            if not _covers_requested_donor(manifest, spec):
                continue
            if _destination_receipts_cover(manifest):
                covered = True
        if not covered:
            errors.append(
                f"partial-move: {finding['path']}" if partial
                else f"missing-receipt: {finding['path']}"
            )
    covering = [manifest for manifest in manifests if _manifest_covers_classifier(manifest)]
    if covering and not any(
        _standalone_binds_classifier(receipt_entry, manifest)
        for manifest in covering
        for receipt_entry in manifest.get("receipts") or []
    ):
        errors.append("missing-receipt: standalone-classifier")
    files = gitstore.list_files_recursive(gateway, ledger_commit)
    lines: list[str] = [finding["path"] for finding in findings]
    reserves = list(spec.get("reserves") or [])
    for grant in spec.get("grants") or []:
        path = grant["path"]
        if path == f"@paths/{row}.lst":
            continue
        expanded = _expand_grant(path, files)
        if expanded:
            lines.extend(expanded)
            continue
        under = [item for item in reserves if item.startswith(path.rstrip("/") + "/")]
        if under:
            lines.extend(under)
            continue
        errors.append(f"grant-empty: {path}")
    if row == "GG11":
        prefix = GG11_DIR + "/"
        granted = any(
            item["path"].rstrip("/") == GG11_DIR or item["path"].startswith(prefix)
            for item in spec.get("grants") or []
        )
        if granted:
            fixture_lines = [item for item in lines if item.startswith(prefix)]
            if len(fixture_lines) != 5 or len({item for item in reserves if item.startswith(prefix)}) != 5:
                errors.append("gg11-fixtures")
    if row == "GG10":
        evidence = spec.get("retirement_evidence")
        if not isinstance(evidence, dict):
            errors.append("missing-retirement-evidence")
        else:
            if not evidence.get("r2_002") or not evidence.get("r2_057"):
                errors.append("missing-retirement-evidence")
            for key in (
                "qq08_offline_validator",
                "pinned_offline_capture_comparison",
                "caller_inventory",
            ):
                block = evidence.get(key) or {}
                if not block.get("revision") or not block.get("result"):
                    errors.append("missing-retirement-evidence")
            covered_ids = set()
            for item in evidence.get("live_inputs") or []:
                if item.get("disposition") and item.get("closure") and item.get("source_revision"):
                    covered_ids.add(item.get("id"))
                else:
                    errors.append(f"uncovered-live-input: {item.get('id', '')}")
            for live in spec.get("live_inputs") or []:
                if live not in covered_ids:
                    errors.append(f"uncovered-live-input: {live}")
            if "internal/eebusoutput/binding.go" in lines:
                relay = evidence.get("relay") or {}
                if relay.get("production_callers") != "absent" or not relay.get("testm40_outcome") or not relay.get("revision"):
                    errors.append("missing-retirement-evidence: internal/eebusoutput/binding.go")
            for shared in SHARED_PRODUCTION:
                if shared in lines:
                    mark = None
                    for item in evidence.get("shared_paths") or []:
                        if item.get("path") == shared:
                            mark = item
                    if not mark or not mark.get("ordinary_receipts") or not mark.get("offline_retirement"):
                        errors.append(f"missing-retirement-evidence: {shared}")
    if errors:
        return emit(errors)
    ordered = sorted(set(lines))
    payload = list_bytes(ordered)
    directory = manifest_dir()
    directory.mkdir(parents=True, exist_ok=True)
    list_path = directory / f"{row}.lst"
    list_path.write_bytes(payload)
    recorded = {
        "row": row,
        "repository": "gateway",
        "donor_sha": spec["donor_sha"],
        "sha256": digest(payload),
    }
    (directory / f"{row}.json").write_text(dump(recorded), encoding="utf-8")
    import sys
    sys.stdout.write(payload.decode())
    return 0
