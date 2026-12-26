"""Check the shared-key call examples and their public argument baseline."""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONTRACT = ROOT / "api/v1/driver-contract.md"
GATEWAY_VECTORS = ROOT / "acceptance/vectors/pre-port/gateway"


def test_shared_key_call_examples():
    text = CONTRACT.read_text(encoding="utf-8")
    examples = text.split("#### Conformance examples\n", 1)[1]
    examples = examples.split("#### Alternatives and implementation status\n", 1)[0]
    rows = [line.strip("|").split("|") for line in examples.splitlines() if line.startswith("|")]
    actual = [(int(typed), int(manual), outcome.strip()) for _, typed, manual, outcome in rows[2:]]
    assert actual == [
        (1, 0, "Typed result and any required typed readback."),
        (0, 1, "Encoded manual read result."),
        (0, 0, "Manual confirmation denial."),
        (0, 1, "First call has its ordinary manual outcome. "
         "The second follows the manual replay response with no second send."),
        (0, 0, "Unavailable. Neither generation runs the call."),
    ]


def test_established_typed_call_omits_manual_fields():
    mutation_cases = json.loads(
        (GATEWAY_VECTORS / "typed/graphql-typed-mutations.json").read_text(encoding="utf-8")
    )["cases"]
    typed = next(case for case in mutation_cases if case["name"] == "setCircuitConfig/success")
    setter, readback = typed["invoker_calls"]
    assert setter["method"] == "set_ext_register"
    assert readback["method"] == "get_ext_register"

    manual = json.loads((GATEWAY_VECTORS / "mcp-tools-list.json").read_text(encoding="utf-8"))
    rpc = next(tool for tool in manual["tools"] if tool["name"] == "ebus.v1.rpc.invoke")
    manual_only = {"intent", "allow_dangerous", "idempotency_key"}
    assert manual_only <= rpc["inputSchema"]["properties"].keys()
    assert {"intent", "allow_dangerous"} <= set(rpc["inputSchema"]["required"])
    assert manual_only.isdisjoint(setter.keys() | setter["params"].keys())
