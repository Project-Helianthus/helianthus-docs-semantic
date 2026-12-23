"""Check the transition vectors of the entered and left events of a pack.

An entered event is raised when the previous trigger value is outside its named
symbols and the current value is inside them. A left event is raised when the
previous value is inside them and the current value is outside them.
"""

from __future__ import annotations

VECTOR_KEYS = {"id", "event", "previous", "current", "raised"}


def transition_raised(condition, symbols, previous, current):
    """Whether the change from previous to current raises the event."""
    before, after = previous in symbols, current in symbols
    if condition == "entered":
        return after and not before
    if condition == "left":
        return before and not after
    raise ValueError("event vector condition differs")


def check_event_vectors(vectors, events, fields):
    """Check every vector against the declared event and its trigger symbols."""
    declared = {item["id"]: item for item in events if item.get("condition") != "changed"}
    vocabulary = {item["id"]: item.get("symbols", []) for item in fields}
    if not isinstance(vectors, list) or not vectors:
        raise ValueError("event vectors missing")
    seen, raised = set(), set()
    for vector in vectors:
        if not isinstance(vector, dict) or set(vector) != VECTOR_KEYS:
            raise ValueError("event vector shape differs")
        if vector["id"] in seen:
            raise ValueError("event vector id repeats")
        seen.add(vector["id"])
        event = declared.get(vector["event"])
        if event is None:
            raise ValueError("event vector names no entered or left event")
        symbols = vocabulary.get(event["trigger"], [])
        if vector["previous"] not in symbols or vector["current"] not in symbols:
            raise ValueError("event vector value is not a trigger symbol")
        expected = transition_raised(event["condition"], event["symbols"], vector["previous"], vector["current"])
        if vector["raised"] is not expected:
            raise ValueError("event vector outcome differs")
        if expected:
            raised.add(event["condition"])
    if raised != {"entered", "left"}:
        raise ValueError("event vectors do not cover an entered and a left event")
