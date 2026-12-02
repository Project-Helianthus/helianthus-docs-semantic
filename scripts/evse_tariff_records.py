"""Validate complete unnumbered EVSE tariff records and effective boundaries."""

from fractions import Fraction


PREFIX = "evse.coordination."
INTERVALS = "tariff.interval_records"
TIERS = "tariff.tier_records"
BOUNDS = "tariff.boundary_records"
INCENTIVES = "tariff.incentive_records"
START, END = "tariff.slot_start", "tariff.slot_end"
KINDS = ("power", "energy", "count")
INCENTIVE_VALUES = {
    "tariff.absolute_cost", "tariff.absolute_cost_per_energy", "tariff.relative_cost",
    "tariff.renewable_ratio", "tariff.carbon_intensity",
}
LIMITS = {
    "tariff.slot_count_max", "tariff.max_tiers_per_tariff",
    "tariff.max_boundaries_per_tier", "tariff.max_incentives_per_tier",
}
SLOT_IDS = "tariff.slot_ids_supported"


def number(value):
    n = value["quantity"]["number"]
    return int(n["coefficient"]) * Fraction(10) ** n["exponent10"]


def records(value):
    if not isinstance(value, dict) or set(value) != {"kind", "records"} or value["kind"] != "records":
        raise ValueError("invalid tariff record list")
    rows = value["records"]
    if not isinstance(rows, list):
        raise ValueError("invalid tariff record list")
    for row in rows:
        if not isinstance(row, list) or not 1 <= len(row) <= 64:
            raise ValueError("invalid tariff record")
        ids = [item.get("id") for item in row if isinstance(item, dict)]
        if len(ids) != len(row) or not all(isinstance(item, str) for item in ids) or ids != sorted(set(ids)):
            raise ValueError("invalid tariff record fields")
    return rows


def identity(fields, key, member_count):
    if key in fields:
        return number(fields.pop(key))
    if member_count == 1:
        return 1
    raise ValueError("ambiguous tariff member identity")


def members(value, key, allowed, decode_fields, parse):
    rows = records(value)
    if not rows:
        raise ValueError("empty tariff members")
    result = {}
    for row in rows:
        fields = decode_fields(row, allowed | {key})
        member = identity(fields, key, len(rows))
        if member in result:
            raise ValueError("duplicate tariff member")
        result[member] = parse(fields)
    return result


def incentive(fields):
    if len(fields) != 1:
        raise ValueError("invalid tariff incentive value")
    key, value = next(iter(fields.items()))
    amount = number(value)
    if value["quantity"]["unit"] == "unit.ratio" and not 0 <= amount <= 1:
        raise ValueError("tariff incentive ratio exceeds bounds")
    return key, amount


def boundary(fields):
    names = {field.rsplit("_", 1)[1] for field in fields}
    if len(names) != 1:
        raise ValueError("ambiguous tariff boundary kind")
    name = names.pop()
    values = tuple(number(fields[key]) if key in fields else None
                   for key in ("tariff.lower_" + name, "tariff.upper_" + name))
    return name, *values


def resolve_same_boundary(items):
    if len({item[1][0] for item in items}) != 1:
        raise ValueError("tariff boundary identity changes kind")
    items.sort(key=lambda item: (item[1][2], 0) if item[1][1] is None else (item[1][1], 1))
    result = {}
    prior_end = None
    for index, (tier, (kind, lower, upper)) in enumerate(items):
        if index and lower is None:
            lower = prior_end
        if index + 1 < len(items) and upper is None:
            upper = items[index + 1][1][1]
        if (index and lower is None) or (index + 1 < len(items) and upper is None):
            raise ValueError("unresolved tariff tier boundary")
        if (lower is not None and upper is not None and lower >= upper) or (index and prior_end > lower):
            raise ValueError("overlapping or reversed tariff tier boundary")
        result[tier] = kind, lower, upper
        prior_end = upper
    return result


def resolve_boundaries(tiers):
    by_identity = {}
    for tier, (bounds, _) in tiers.items():
        for ident, value in bounds.items():
            by_identity.setdefault(ident, []).append((tier, value))
    for ident, items in by_identity.items():
        for tier, value in resolve_same_boundary(items).items():
            tiers[tier][0][ident] = value


def tier(fields, decode_fields):
    if fields.keys() != {BOUNDS, INCENTIVES}:
        raise ValueError("tariff tier requires boundaries and incentives")
    boundary_values = {f"tariff.{side}_{kind}" for side in ("lower", "upper") for kind in KINDS}
    return (
        members(fields[BOUNDS], "key.boundary", boundary_values, decode_fields, boundary),
        members(fields[INCENTIVES], "key.incentive", INCENTIVE_VALUES, decode_fields, incentive),
    )


def interval(row, decode_fields):
    fields = decode_fields(row, {START, END, TIERS})
    if TIERS not in fields:
        raise ValueError("tariff interval requires tiers")
    tiers = members(fields[TIERS], "key.tier", {BOUNDS, INCENTIVES}, decode_fields,
                    lambda values: tier(values, decode_fields))
    resolve_boundaries(tiers)
    start = number(fields[START]) if START in fields else None
    end = number(fields[END]) if END in fields else None
    return start, end, tiers


def normalized(value, decode_fields):
    slots = [interval(row, decode_fields) for row in records(value)]
    if len(slots) == 1 and slots[0][:2] == (None, None):
        return slots
    result = []
    for index, (start, end, tiers) in enumerate(slots):
        if index + 1 < len(slots):
            following = slots[index + 1][0]
            if following is None or end is not None and end > following:
                raise ValueError("overlapping tariff intervals")
            if end is None:
                end = following
        if start is None or end is None or start >= end:
            raise ValueError("missing or reversed tariff interval endpoints")
        result.append((start, end, tiers))
    return result
