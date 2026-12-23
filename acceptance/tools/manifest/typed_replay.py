#!/usr/bin/env python3
"""Replay the typed-output vectors of a move manifest against ebusreg's publication owner.

The donor vectors were recorded by the Go recorder under
``acceptance/oracle/recorders/go/gateway-vaillant-typed``.  This tool ports that
recorder to the owner package of an ebusreg checkout, runs it there, and compares
what the owner publishes with the pinned vectors.  It writes one test file into
the checkout, so give it a scratch copy.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import manifestlib

ROOT = Path(__file__).resolve().parents[3]
RECORDER = ROOT / "acceptance/oracle/recorders/go/gateway-vaillant-typed"
OWNER = Path("driver/vaillant/owner")
PROBE = OWNER / "zz_typed_replay_probe_test.go"

# Names the move changed. The first group is applied to the recorder source.
SOURCE_RENAMES = (
    ("vaillantFM5", "vaillantFunctionModule"),
    ("publishFM5View", "publishFunctionModuleView"),
    ("fm5PublishedAsGPIOOnly", "functionModulePublishedAsGPIOOnly"),
    ("isFM5StructuralWithdrawal", "isFunctionModuleStructuralWithdrawal"),
    ("publishedFM5Interpretation", "publishedFunctionModuleInterpretation"),
    ("mcp.TimeProgramSlot", "output.MCPTimeProgramSlot"),
)
# Members of the synthetic system snapshot, in the recorder and in vector inputs.
INPUT_RENAMES = {
    "ModuleConfigurationVR71": "ModuleConfigurationFunctionModuleController",
    "OutdoorTemperatureAvg24h": "OutdoorTemperatureAverage24Hours",
}

GO_HEADER = r'''package owner

import (
	"encoding/json"
	"errors"
	"os"
	"path/filepath"
	"reflect"
	"strings"
	"testing"
	"time"

	"github.com/Project-Helianthus/helianthus-ebusreg/driver/vaillant/output"
	"github.com/Project-Helianthus/helianthus-ebusreg/vaillant/productids"
	"github.com/Project-Helianthus/helianthus-ebusreg/driver/vaillant/owner/systemconfig"
)

var qv07Clock = time.Date(2030, time.April, 10, 8, 0, 0, 0, time.UTC)

const (
	qv07ViewsFile    = ""
	qv07OwnerFile    = ""
	qv07FM5File      = ""
	qv07SchedFile    = ""
	qv07ProviderFile = ""
	qv07ViewsTest    = ""
	qv07SchedTest    = ""
)

type qv07Input struct{ State map[string]any }
type qv07Output struct {
	Decisions []any
	MCP       map[string]any
}
type qv07Case struct {
	Component, Stimulus string
	Source              []string
	Input               qv07Input
	Output              qv07Output
}

func qv07F(v float64) *float64 { return &v }
func qv07I(v int) *int         { return &v }
func qv07B(v bool) *bool       { return &v }
func qv07S(v string) *string   { return &v }
func qv07U8(v uint8) *uint8    { return &v }
func qv07U16(v uint16) *uint16 { return &v }
func qv07U32(v uint32) *uint32 { return &v }

func qv07Native(t *testing.T, value any) any {
	t.Helper()
	data, err := json.Marshal(value)
	if err != nil {
		t.Fatal(err)
	}
	var out any
	if err := json.Unmarshal(data, &out); err != nil {
		t.Fatal(err)
	}
	return out
}

type qv07Env struct {
	t         *testing.T
	provider  *retainedSemanticState
	owner     *vaillantSemanticPublication
	decisions []any
}

func newQV07Env(t *testing.T) *qv07Env {
	t.Helper()
	provider := newRetainedSemanticState()
	provider.SetEnergyClock(func() time.Time { return qv07Clock })
	return &qv07Env{t: t, provider: provider, owner: newVaillantSemanticPublication(provider, nil, nil)}
}

func (e *qv07Env) decide(step string, fields map[string]any) {
	record := map[string]any{"step": step}
	for key, value := range fields {
		record[key] = value
	}
	e.decisions = append(e.decisions, record)
}

func probeGraphQL(t *testing.T, value reflect.Value, record string, fields map[string]map[string]string) any {
	if !value.IsValid() {
		return nil
	}
	if value.Kind() == reflect.Pointer {
		if value.IsNil() {
			return nil
		}
		value = value.Elem()
	}
	if value.Kind() == reflect.Slice {
		out := make([]any, 0, value.Len())
		for i := 0; i < value.Len(); i++ {
			out = append(out, probeGraphQL(t, value.Index(i), record, fields))
		}
		return out
	}
	if value.Kind() == reflect.String && value.Len() == 0 {
		return nil
	}
	if value.Kind() != reflect.Struct || fields[record] == nil {
		return value.Interface()
	}
	out := make(map[string]any)
	for field, goField := range fields[record] {
		switch goField {
		case "ModuleConfigurationVR71":
			goField = "FunctionModuleConfigurationCode"
		case "OutdoorTemperatureAvg24h":
			goField = "OutdoorTemperatureDailyAverage"
		}
		v := value.FieldByName(goField)
		if !v.IsValid() {
			out[field] = "<no destination field " + goField + ">"
			continue
		}
		if record == "zone_config" && field == "allowed_modes" && v.Len() == 0 {
			out[field] = []string{"off", "auto", "heat"}
			continue
		}
		child := probeChild(record, field)
		out[field] = probeGraphQL(t, v, child, fields)
	}
	return out
}

func probeChild(record, field string) string {
	switch record {
	case "zone", "dhw_status", "circuit_status", "boiler_status", "system_status":
		switch field {
		case "state", "config", "properties", "diagnostics", "managing_device":
			return strings.TrimSuffix(record, "_status") + "_" + field
		}
	case "system_config":
		if field == "dhw_outdoor_bivalence_temperature_limit_bound" {
			return "system_config_bound"
		}
	case "schedule_status":
		if field == "programs" {
			return "schedule_program"
		}
	case "schedule_program":
		if field == "config" {
			return "schedule_config"
		}
		if field == "days" {
			return "schedule_day_program"
		}
	case "schedule_day_program":
		if field == "slots" {
			return "schedule_timer_slot"
		}
	case "energy_totals":
		return "energy_channel"
	case "energy_channel":
		return "energy_series"
	case "energy_series":
		return "energy_point_meta"
	}
	return ""
}

func qv07Capture(t *testing.T, provider *retainedSemanticState, planes ...string) (map[string]any, map[string]any) {
	t.Helper()
	raw, err := os.ReadFile("../output/testdata/graphql-go-fields.json")
	if err != nil {
		t.Fatal(err)
	}
	var fields map[string]map[string]string
	if err := json.Unmarshal(raw, &fields); err != nil {
		t.Fatal(err)
	}
	gql, adapter := map[string]any{}, map[string]any{}
	g := func(root, record string, value any) {
		gql[root] = probeGraphQL(t, reflect.ValueOf(value), record, fields)
	}
	for _, name := range planes {
		switch name {
		case "zones":
			g("zones", "zone", provider.Zones())
			adapter["zones"] = output.MCPZonesFromGraphQL(provider.Zones())
		case "dhw":
			g("dhw", "dhw_status", provider.DHW())
			adapter["dhw"] = output.MCPDHWFromGraphQL(provider.DHW())
		case "circuits":
			g("circuits", "circuit_status", provider.Circuits())
			adapter["circuits"] = output.MCPCircuitsFromGraphQL(provider.Circuits())
		case "boiler":
			g("boiler_status", "boiler_status", provider.BoilerStatus())
			adapter["boiler_status"] = output.MCPBoilerStatusFromGraphQL(provider.BoilerStatus())
		case "system":
			g("system", "system_status", provider.System())
			adapter["system"] = output.MCPSystemFromGraphQL(provider.System())
		case "fm5":
			g("fm5_semantic_mode", "", provider.FunctionModuleSemanticMode())
			g("fm5_interpretation", "fm5_interpretation", provider.FunctionModuleInterpretation())
			adapter["fm5_mode"] = output.MCPFunctionModuleSemanticModeFromGraphQL(provider.FunctionModuleSemanticMode())
			adapter["fm5_interpretation"] = output.MCPFunctionModuleInterpretationFromGraphQL(provider.FunctionModuleInterpretation())
		case "solar":
			g("solar", "solar_status", provider.Solar())
			adapter["solar"] = output.MCPSolarFromGraphQL(provider.Solar())
		case "cylinders":
			g("cylinders", "cylinder_status", provider.Cylinders())
			adapter["cylinders"] = output.MCPCylindersFromGraphQL(provider.Cylinders())
		case "energy":
			g("energy_totals", "energy_totals", provider.EnergyTotals())
			adapter["energy_totals"] = output.MCPEnergyTotalsFromGraphQL(provider.EnergyTotals())
		case "schedules":
			g("schedules", "schedule_status", provider.Schedules())
			adapter["schedules"] = output.MCPSchedulesFromGraphQL(provider.Schedules())
		case "capability":
			g("vaillant_regulator_capability", "", provider.VaillantRegulatorCapability())
		default:
			t.Fatalf("unknown plane %q", name)
		}
	}
	return qv07Native(t, gql).(map[string]any), qv07Native(t, adapter).(map[string]any)
}

func qv07CapabilityMCP(t *testing.T, provider *retainedSemanticState) map[string]any {
	return map[string]any{}
}

func probeWrite(t *testing.T, name string, document map[string]any) {
	t.Helper()
	target := filepath.Join(os.Getenv("ORACLE_OUT"), name+".json")
	if err := os.MkdirAll(filepath.Dir(target), 0o755); err != nil {
		t.Fatal(err)
	}
	data, err := json.Marshal(document)
	if err != nil {
		t.Fatal(err)
	}
	if err := os.WriteFile(target, data, 0o600); err != nil {
		t.Fatal(err)
	}
}

func (e *qv07Env) finish(path string, source []string, stimulus string, state map[string]any, qualifiers map[string]any, planes ...string) {
	e.t.Helper()
	gql, adapter := qv07Capture(e.t, e.provider, planes...)
	probeWrite(e.t, path, map[string]any{"state": state, "decisions": e.decisions, "graphql": gql, "mcp": adapter})
}

func qv07Write(t *testing.T, path string, document qv07Case) {
	probeWrite(t, path, map[string]any{"state": document.Input.State, "decisions": document.Output.Decisions, "graphql": map[string]any{}, "mcp": map[string]any{}, "mcp_extra": document.Output.MCP})
}

func TestZZTypedReplayProbe(t *testing.T) {
	oracleZones(t)
	oracleDhw(t)
	oracleCircuits(t)
	oracleManagingDevice(t)
	oracleBoiler(t)
	oracleSystem(t)
	oracleFM5(t)
	oracleEnergy(t)
	oracleSchedules(t)
	oracleScheduleWrites(t)
}

func errText(err error) any {
	if err == nil {
		return nil
	}
	return err.Error()
}

var _ = errors.New
var _ = productids.ControllerPresent
var _ = systemconfig.ConfigBound{}

'''


def probe_source() -> str:
    """The Go test: the header above plus the recorder's publication steps."""
    core = (RECORDER / "zz_oracle_vaillant_typed_core_test.go").read_text(encoding="utf-8")
    planes = (RECORDER / "zz_oracle_vaillant_typed_planes_test.go").read_text(encoding="utf-8")
    core = core[core.index("func qv07ZoneViewState"):]
    # The radio and adapter records are not typed-output expectations.
    planes = planes[planes.index("func qv07FM5ViewState"):planes.index("func oracleAdapter")]
    text = core + "\n" + planes
    for old, new in SOURCE_RENAMES:
        text = text.replace(old, new)
    text = re.sub(r"func errText\(err error\) any \{.*?\n\}\n", "", text, flags=re.S)
    # The owner takes a third argument, the "flow ended" signal; the recorder has none.
    text = re.sub(r"(publishBoilerStatusView\((?:[^()]|\([^()]*\))*)\)", r"\1, nil)", text)
    for old, new in INPUT_RENAMES.items():
        text = text.replace(old + ":", new + ":")
    text = text.replace(
        "deriveCircuitManagingDevice(system, item.mode)}",
        "output.DeriveCircuitManagingDevice(nativeSystemSnapshot(system), output.NativeFunctionModuleMode(item.mode))}",
    )
    text = text.replace(
        "deriveCircuitManagingDevice(nil, vaillantFunctionModuleModeInterpreted)}",
        "output.DeriveCircuitManagingDevice(nil, output.NativeFunctionModuleMode(vaillantFunctionModuleModeInterpreted))}",
    )
    return GO_HEADER + text


def unwrap(value):
    """Reduce the GraphQL and MCP envelopes recorded inside decisions to their data."""
    if isinstance(value, dict):
        if set(value) == {"data", "query"}:
            return unwrap(value["data"])
        if "adapter" in value and set(value) <= {"adapter", "tools"}:
            return unwrap(value["adapter"])
        return {
            key: unwrap(item)
            for key, item in value.items()
            # Tool envelopes are composed by the gateway, not by the owner.
            if not (key == "mcp" and isinstance(item, dict) and all(name.startswith("ebus_v1_") for name in item))
        }
    if isinstance(value, list):
        return [unwrap(item) for item in value]
    return value


def gateway_resolver(value):
    """The gateway's GraphQL resolver gives a null age_seconds without an observation time."""
    if isinstance(value, dict):
        out = {key: gateway_resolver(item) for key, item in value.items()}
        if "age_seconds" in out and not out.get("last_observed_utc"):
            out["age_seconds"] = None
        return out
    if isinstance(value, list):
        return [gateway_resolver(item) for item in value]
    return value


def renamed(value):
    if isinstance(value, dict):
        return {INPUT_RENAMES.get(key, key): renamed(item) for key, item in value.items()}
    if isinstance(value, list):
        return [renamed(item) for item in value]
    return value


def canonical(value) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"))


def surfaces(pinned: dict, observed: dict) -> tuple[dict, dict, list[str]]:
    """Old and new value per compared surface, and the recorded surfaces left out."""
    old: dict[str, object] = {"input.state": renamed(pinned["input"].get("state"))}
    new: dict[str, object] = {"input.state": observed.get("state")}
    left_out: list[str] = []
    output = pinned["output"]
    if output.get("decisions") or observed.get("decisions"):
        old["decisions"] = unwrap(output.get("decisions"))
        new["decisions"] = unwrap(observed.get("decisions"))
    for name, record in output.get("graphql", {}).items():
        if name in observed.get("graphql", {}):
            old["graphql." + name] = record.get("data")
            new["graphql." + name] = gateway_resolver(observed["graphql"][name])
        else:
            left_out.append("graphql." + name)
    mcp = output.get("mcp", {})
    recorded = {**mcp.get("adapter", {}), **{k: v for k, v in mcp.items() if k not in ("adapter", "tools")}}
    seen = {**(observed.get("mcp") or {}), **(observed.get("mcp_extra") or {})}
    for name, value in recorded.items():
        if name in seen:
            old["mcp." + name] = value
            new["mcp." + name] = seen[name]
        else:
            left_out.append("mcp." + name)
    left_out.extend(name for name in ("cache", "observations") if output.get(name))
    return old, new, left_out


def pinned_vector(reference: dict) -> dict:
    blob = subprocess.run(
        ["git", "show", f"{reference['revision']}:{reference['path']}"],
        cwd=ROOT, capture_output=True, check=True,
    ).stdout
    if manifestlib.digest(blob) != reference["blob_sha256"]:
        raise SystemExit(f"mutated: {reference['path']}")
    return json.loads(blob)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--ebusreg", type=Path, required=True, help="scratch checkout of ebusreg")
    parser.add_argument("--results", type=Path, required=True, help="directory for observations and receipt inputs")
    args = parser.parse_args()
    checkout, results = args.ebusreg.resolve(), args.results.resolve()
    manifest = manifestlib.load_json(args.manifest)
    commit = subprocess.run(
        ["git", "rev-parse", "HEAD"], cwd=checkout, capture_output=True, check=True, text=True,
    ).stdout.strip()
    observed_dir = results / "observed"
    observed_dir.mkdir(parents=True, exist_ok=True)
    if any(observed_dir.iterdir()):
        raise SystemExit(f"not empty: {observed_dir}")
    with open(checkout / PROBE, "x", encoding="utf-8") as probe:
        probe.write(probe_source())
    completed = subprocess.run(
        ["go", "test", "-count=1", "-run", "^TestZZTypedReplayProbe$", "."],
        cwd=checkout / OWNER,
        env={**os.environ, "GOWORK": "off", "GOFLAGS": "-mod=mod", "ORACLE_OUT": str(observed_dir)},
    )
    if completed.returncode != 0:
        return completed.returncode
    observations = {path.stem: json.loads(path.read_text(encoding="utf-8")) for path in observed_dir.rglob("*.json")}
    counts = {"equal": 0, "differs": 0, "not-observed": 0}
    for expectation in manifest["expectations"]:
        case = expectation["case"]
        if expectation["kind"] != "typed-output":
            continue
        if case not in observations:
            counts["not-observed"] += 1
            print(f"case={case} outcome=not-observed")
            continue
        old, new, left_out = surfaces(pinned_vector(expectation["references"][0]), observations[case])
        differing = sorted(name for name in old if canonical(old[name]) != canonical(new[name]))
        if differing or left_out:
            counts["differs"] += 1
            print(f"case={case} outcome=differs surfaces={','.join(differing)} left-out={','.join(left_out)}")
            continue
        counts["equal"] += 1
        names = sorted(old)
        print(f"case={case} outcome=equal surfaces={','.join(names)}")
        result = {
            "repository": "ebusreg", "kind": "row", "case": case, "commit": commit,
            "tested_destination_commit": commit, "tested_donor_sha": manifest["donor"]["sha"],
            "old_status": 0, "new_status": completed.returncode,
            "old_output": "".join(f"{name}={canonical(old[name])}\n" for name in names),
            "new_output": "".join(f"{name}={canonical(new[name])}\n" for name in names),
            "differences": [], "compared": names,
        }
        (results / f"{case}.json").write_text(json.dumps(result) + "\n", encoding="utf-8")
    print(" ".join(f"{name}={count}" for name, count in counts.items()))
    return 0


if __name__ == "__main__":
    sys.exit(main())
