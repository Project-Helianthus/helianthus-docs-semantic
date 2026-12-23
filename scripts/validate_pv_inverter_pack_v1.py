#!/usr/bin/env python3
"""Validate exact typed associations in the PV/inverter v1 catalog."""
from __future__ import annotations

import copy
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VECTORS = ROOT / "api/v1/packs/pv-inverter-acceptance-vectors.json"
DOCUMENT = ROOT / "api/v1/packs/pv-inverter-v1.md"
PACK = {"id": "helianthus.pack.pv", "version": "1.0.0"}
ID = re.compile(r"^[a-z][a-z0-9]*(?:[._-][a-z0-9]+)+$")
SYMBOL = re.compile(r"^[a-z][a-z0-9._]*$")
# The SI unit set of the unit rule in api/README.md (a working reading): a pack field declares no customary or prefixed unit.
CANONICAL_UNITS = frozenset({"unit.ampere", "unit.ampere_hour", "unit.cubic_metre_per_second", "unit.hertz", "unit.joule",
                             "unit.kelvin", "unit.pascal", "unit.ratio", "unit.reciprocal_second", "unit.volt",
                             "unit.volt_ampere", "unit.volt_ampere_reactive", "unit.watt", "unit.second", "unit.cubic_metre", "unit.metre", "unit.ohm", "unit.radian", "unit.one", "unit.volt_ampere_reactive_second", "unit.volt_ampere_second", "unit.kilogram_per_cubic_metre", "unit.becquerel_per_cubic_metre", "unit.kilogram_per_joule", "unit.watt_per_square_metre", "unit.metre_per_joule", "unit.currency", "unit.currency_per_joule"})
DOMAINS = {"thermal_hvac": ("helianthus.pack.thermal", "accepted"),
           "pv_inverter": ("helianthus.pack.pv", "accepted"),
           "storage_bms": ("helianthus.pack.storage", "accepted"),
           "evse": ("helianthus.pack.evse", "follow_on"),
           "infrastructure": ("helianthus.pack.infrastructure", "follow_on")}
LIFECYCLE = {"source_epoch", "driver_generation", "semantic_revision",
             "capability_qualification", "activation", "generation_fencing",
             "partial_updates", "stale_unknown_evidence", "last_known_good_retention"}
LOSS = {"native_enum", "precision_range", "signed_direction",
        "per_string_input_phase_topology", "counter_reset_wrap", "curtailment_reason",
        "vendor_extensions", "unavailable_fields", "conflicting_sources",
        "unsupported_operations"}
POLICY = {"admission": ["exact_source_epoch", "current_driver_generation",
                          "exact_semantic_revision", "qualified_active_capability"],
          "stale_generation": "reject",
          "partial_publication": "supplied_valid_only_preserve_permitted_last_known_good",
          "withdrawal": "explicit_generation_fenced",
          "evidence": "stale_unknown_never_promote_or_authorize",
          "tombstone": "retained_non_actionable"}
COUNTER = {"generated_energy": "native_reset_or_wrap_evidence_required",
           "decrease": "never_infer_reset_or_wrap",
           "projection": "counter_continuity_or_loss_explicit"}
AVAILABILITY = {"effective_availability": "kernel_observation_and_capability_state_only",
                "native_operating_readiness": "pv.status.operating",
                "portal": "consume_kernel_availability_separately"}
PINS = {
    "semantic_docs": "346cda9b675a03a7d1a8c886a3467eab84ce8fb2",
    "semreg": "cc9b324225e945598128eeabe977e7fa0af6dc93",
    "growatt_docs_modbus": "7ba9c333539c4381c06584cab0dc86c7e9280767",
    "growatt_modbusreg": "7853d903970a4fdded35abaef01fe30f7e93be6a",
    "fronius_docs_modbus": "f0292b6dee164b78c2ec06849e214839f55abd18",
    "fronius_modbusreg": "8ff4076ceacc61592798f10cd8a4a81cc13f1592",
    "eebus_ledger": "28199bfebed14935fef4cbcf3c4f425fb15213ea",
    "eebus_m625_donor": "cedf238e34f879815ba773e9cd76b2b31c2822a3",
    "matter_draft": "29b4768a513cf566011ab8cd60df1bc495204953",
}
STAGES = ["admission", "dispatch", "acknowledgement", "readback", "terminal_outcome"]
OUTCOMES = ["rejected", "failed_no_contact", "acknowledged_unverified", "applied",
            "no_effect", "conflict", "indeterminate"]
FIELD_CONTRACTS = {
    "pv.dc.voltage": ("quantity", "unit.volt", "pv.dimension.input", True, None),
    "pv.dc.current": ("quantity", "unit.ampere", "pv.dimension.input", True, None),
    "pv.dc.power": ("quantity", "unit.watt", "pv.dimension.input", True, None),
    "pv.dc.energy": ("quantity", "unit.joule", "pv.dimension.string", True, None),
    "pv.ac.voltage": ("quantity", "unit.volt", "pv.dimension.phase", True, None),
    "pv.ac.current": ("quantity", "unit.ampere", "pv.dimension.phase", True, None),
    "pv.ac.active_power": ("quantity", "unit.watt", "pv.dimension.phase", True, None),
    "pv.ac.apparent_power": ("quantity", "unit.volt_ampere", "pv.dimension.phase", True, None),
    "pv.ac.reactive_power": ("quantity", "unit.volt_ampere_reactive", "pv.dimension.phase", True, None),
    "pv.ac.frequency": ("quantity", "unit.hertz", "pv.dimension.inverter", True, None),
    "pv.ac.power_factor": ("quantity", "unit.ratio", "pv.dimension.inverter", True, None),
    "pv.energy.generated": ("quantity", "unit.joule", "pv.dimension.system", True, None),
    "pv.energy.yield_day": ("quantity", "unit.joule", "pv.dimension.system", True, None),
    "pv.energy.yield_month": ("quantity", "unit.joule", "pv.dimension.system", True, None),
    "pv.energy.yield_year": ("quantity", "unit.joule", "pv.dimension.system", True, None),
    "pv.temperature.inverter": ("quantity", "unit.kelvin", "pv.dimension.inverter", True, None),
    "pv.limit.active_power": ("quantity", "unit.watt", "pv.dimension.inverter", True, None),
    "pv.limit.active_power_ratio": ("quantity", "unit.ratio", "pv.dimension.inverter", True, None),
    "pv.limit.export_power": ("quantity", "unit.watt", "pv.dimension.system", True, None),
    "pv.status.operating": ("symbol", None, "pv.dimension.inverter", True,
                              ("pv.status.operating.generating", "pv.status.operating.idle", "pv.status.operating.standby")),
    "pv.status.derating": ("symbol", None, "pv.dimension.inverter", True,
                             ("pv.status.derating.active", "pv.status.derating.clear")),
    "pv.status.fault": ("symbol", None, "pv.dimension.inverter", True,
                          ("pv.status.fault.clear", "pv.status.fault.present")),
    "pv.dc.aggregate_voltage": ("quantity", "unit.volt", "pv.dimension.inverter", True, None),
    "pv.dc.aggregate_current": ("quantity", "unit.ampere", "pv.dimension.inverter", True, None),
    "pv.dc.aggregate_power": ("quantity", "unit.watt", "pv.dimension.inverter", True, None),
    "pv.ac.aggregate_voltage": ("quantity", "unit.volt", "pv.dimension.inverter", True, None),
    "pv.ac.aggregate_current": ("quantity", "unit.ampere", "pv.dimension.inverter", True, None),
    "pv.ac.aggregate_active_power": ("quantity", "unit.watt", "pv.dimension.inverter", True, None),
    "pv.ac.aggregate_apparent_power": ("quantity", "unit.volt_ampere", "pv.dimension.inverter", True, None),
    "pv.ac.aggregate_reactive_power": ("quantity", "unit.volt_ampere_reactive", "pv.dimension.inverter", True, None),
    "pv.accuracy.measured": ("boolean", None, "pv.dimension.inverter", True, None),
    "pv.accuracy.ratio_maximum": ("quantity", "unit.ratio", "pv.dimension.inverter", True, None),
    "pv.accuracy.measured_minimum_active_current": ("quantity", "unit.ampere", "pv.dimension.inverter", True, None),
    "pv.accuracy.measured_maximum_active_current": ("quantity", "unit.ampere", "pv.dimension.inverter", True, None),
    "pv.accuracy.range_minimum_active_current": ("quantity", "unit.ampere", "pv.dimension.inverter", True, None),
    "pv.accuracy.range_maximum_active_current": ("quantity", "unit.ampere", "pv.dimension.inverter", True, None),
    "pv.accuracy.measured_minimum_active_power": ("quantity", "unit.watt", "pv.dimension.inverter", True, None),
    "pv.accuracy.measured_maximum_active_power": ("quantity", "unit.watt", "pv.dimension.inverter", True, None),
    "pv.accuracy.range_minimum_active_power": ("quantity", "unit.watt", "pv.dimension.inverter", True, None),
    "pv.accuracy.range_maximum_active_power": ("quantity", "unit.watt", "pv.dimension.inverter", True, None),
    "pv.configuration.grid_code": ("text", None, "pv.dimension.inverter", True, None),
    "pv.status.functional_states": ("symbols", None, "pv.dimension.inverter", True, ("functional_1", "functional_2", "functional_3", "functional_4", "functional_5", "functional_6", "functional_7", "functional_8", "functional_9", "functional_10", "functional_11", "functional_12", "functional_13")),
    "pv.status.failure_states": ("symbols", None, "pv.dimension.inverter", True, ("failure_1", "failure_2", "failure_3", "failure_4", "failure_5", "failure_6", "failure_7", "failure_8", "failure_9", "failure_10", "failure_11", "failure_12", "failure_13", "failure_14", "failure_15", "failure_16", "failure_17", "failure_18")),
    "pv.status.string_availability": ("symbol", None, "pv.dimension.string", True, ("available", "not_available")),
    "pv.status.battery_availability": ("symbol", None, "pv.dimension.inverter", True, ("available", "not_available")),
    "pv.status.grid_connection": ("symbol", None, "pv.dimension.inverter", True, ("connected", "not_connected", "unknown")),
    "pv.nameplate.production_nominal_maximum": ("quantity", "unit.watt", "pv.dimension.inverter", True, None),
    "pv.nameplate.consumption_nominal_maximum": ("quantity", "unit.watt", "pv.dimension.inverter", True, None),
    "pv.nameplate.apparent_production_nominal_maximum": ("quantity", "unit.volt_ampere", "pv.dimension.inverter", True, None),
    "pv.nameplate.apparent_consumption_nominal_maximum": ("quantity", "unit.volt_ampere", "pv.dimension.inverter", True, None),
    "pv.nameplate.peak_power": ("quantity", "unit.watt", "pv.dimension.system", True, None),
    "pv.string.power": ("quantity", "unit.watt", "pv.dimension.string", True, None),
    "pv.string.current": ("quantity", "unit.ampere", "pv.dimension.string", True, None),
    "pv.string.voltage": ("quantity", "unit.volt", "pv.dimension.string", True, None),
    "pv.string.insulation_resistance": ("quantity", "unit.ohm", "pv.dimension.string", True, None),
    "pv.string.tilt": ("quantity", "unit.radian", "pv.dimension.string", True, None),
    "pv.string.azimuth": ("quantity", "unit.radian", "pv.dimension.string", True, None),
    "pv.string.temperature": ("quantity", "unit.kelvin", "pv.dimension.string", True, None),
    "pv.energy.yield_history": ("quantity", "unit.joule", "pv.dimension.system", True, None),
    "pv.system.active_power": ("quantity", "unit.watt", "pv.dimension.system", True, None),
    "pv.energy.consumed": ("quantity", "unit.joule", "pv.dimension.inverter", True, None),
    "pv.energy.reactive_exported": ("quantity", "unit.volt_ampere_reactive_second", "pv.dimension.inverter", True, None),
    "pv.energy.reactive_imported": ("quantity", "unit.volt_ampere_reactive_second", "pv.dimension.inverter", True, None),
    "pv.energy.apparent_exported": ("quantity", "unit.volt_ampere_second", "pv.dimension.inverter", True, None),
    "pv.energy.apparent_imported": ("quantity", "unit.volt_ampere_second", "pv.dimension.inverter", True, None),
    "pv.ac.phase_power_factor": ("quantity", "unit.ratio", "pv.dimension.phase", True, None),
    "pv.ac.phase_energy_exported": ("quantity", "unit.joule", "pv.dimension.phase", True, None),
    "pv.ac.phase_energy_imported": ("quantity", "unit.joule", "pv.dimension.phase", True, None),
    "pv.dc.aggregate_energy": ("quantity", "unit.joule", "pv.dimension.inverter", True, None),
    "pv.moi.use_case_name": ("text", None, "pv.dimension.inverter", True, None),
    "pv.mps.use_case_name": ("text", None, "pv.dimension.string", True, None),
    "pv.vapd.use_case_name": ("text", None, "pv.dimension.system", True, None),
    "pv.moi.actor": ("text", None, "pv.dimension.inverter", True, None),
    "pv.mps.actor": ("text", None, "pv.dimension.string", True, None),
    "pv.vapd.actor": ("text", None, "pv.dimension.system", True, None),
    "pv.moi.use_case_version": ("text", None, "pv.dimension.inverter", True, None),
    "pv.mps.use_case_version": ("text", None, "pv.dimension.string", True, None),
    "pv.vapd.use_case_version": ("text", None, "pv.dimension.system", True, None),
    "pv.moi.device_name": ("text", None, "pv.dimension.inverter", True, None),
    "pv.moi.device_code": ("text", None, "pv.dimension.inverter", True, None),
    "pv.moi.serial_number": ("text", None, "pv.dimension.inverter", True, None),
    "pv.moi.software_revision": ("text", None, "pv.dimension.inverter", True, None),
    "pv.moi.hardware_revision": ("text", None, "pv.dimension.inverter", True, None),
    "pv.moi.vendor_name": ("text", None, "pv.dimension.inverter", True, None),
    "pv.moi.vendor_code": ("text", None, "pv.dimension.inverter", True, None),
    "pv.moi.moi_016b": ("text", None, "pv.dimension.inverter", True, None),
    "pv.moi.manufacturer_label": ("text", None, "pv.dimension.inverter", True, None),
    "pv.moi.moi_018": ("text", None, "pv.dimension.inverter", True, None),
    "pv.moi.timestamp": ("text", None, "pv.dimension.inverter", True, None),
    "pv.moi.moi_022": ("text", None, "pv.dimension.inverter", True, None),
    "pv.moi.ec1": ("text", None, "pv.dimension.inverter", True, None),
    "pv.mps.ec1": ("text", None, "pv.dimension.string", True, None),
    "pv.vapd.ec1": ("text", None, "pv.dimension.system", True, None),
    "pv.vapd.vapd_004": ("text", None, "pv.dimension.system", True, None),
    "pv.moi.ac_yield_total": ("quantity", "unit.joule", "pv.dimension.inverter", True, None),
    "pv.moi.ac_yield_day": ("quantity", "unit.joule", "pv.dimension.inverter", True, None),
    "pv.moi.ac_yield_day_historical": ("quantity", "unit.joule", "pv.dimension.inverter", True, None),
    "pv.moi.ac_yield_month": ("quantity", "unit.joule", "pv.dimension.inverter", True, None),
    "pv.moi.ac_yield_month_historical": ("quantity", "unit.joule", "pv.dimension.inverter", True, None),
    "pv.moi.ac_yield_year": ("quantity", "unit.joule", "pv.dimension.inverter", True, None),
    "pv.moi.ac_yield_year_historical": ("quantity", "unit.joule", "pv.dimension.inverter", True, None),
    "pv.vapd.ac_power_total": ("quantity", "unit.watt", "pv.dimension.system", True, None),
    "pv.vapd.ac_yield_total": ("quantity", "unit.joule", "pv.dimension.system", True, None),
}
FIELD_BOUNDS = {
    "pv.dc.voltage": ({"coefficient":"0","exponent10":0},{"coefficient":"2","exponent10":3}),
    "pv.dc.current": ({"coefficient":"0","exponent10":0},{"coefficient":"2","exponent10":3}),
    "pv.dc.power": ({"coefficient":"0","exponent10":0},{"coefficient":"1","exponent10":7}),
    "pv.dc.energy": ({"coefficient":"0","exponent10":0},{"coefficient":"36","exponent10":17}),
    "pv.ac.voltage": ({"coefficient":"0","exponent10":0},{"coefficient":"1","exponent10":3}),
    "pv.ac.current": ({"coefficient":"0","exponent10":0},{"coefficient":"2","exponent10":3}),
    "pv.ac.active_power": ({"coefficient":"-1","exponent10":7},{"coefficient":"1","exponent10":7}),
    "pv.ac.apparent_power": ({"coefficient":"0","exponent10":0},{"coefficient":"1","exponent10":7}),
    "pv.ac.reactive_power": ({"coefficient":"-1","exponent10":7},{"coefficient":"1","exponent10":7}),
    "pv.ac.frequency": ({"coefficient":"0","exponent10":0},{"coefficient":"1","exponent10":3}),
    "pv.ac.power_factor": ({"coefficient":"-1","exponent10":0},{"coefficient":"1","exponent10":0}),
    "pv.energy.generated": ({"coefficient":"0","exponent10":0},{"coefficient":"36","exponent10":17}),
    "pv.energy.yield_day": ({"coefficient":"0","exponent10":0},{"coefficient":"36","exponent10":17}),
    "pv.energy.yield_month": ({"coefficient":"0","exponent10":0},{"coefficient":"36","exponent10":17}),
    "pv.energy.yield_year": ({"coefficient":"0","exponent10":0},{"coefficient":"36","exponent10":17}),
    "pv.temperature.inverter": ({"coefficient":"22315","exponent10":-2},{"coefficient":"47315","exponent10":-2}),
    "pv.limit.active_power": ({"coefficient":"0","exponent10":0},{"coefficient":"1","exponent10":7}),
    "pv.limit.active_power_ratio": ({"coefficient":"0","exponent10":0},{"coefficient":"1","exponent10":0}),
    "pv.limit.export_power": ({"coefficient":"0","exponent10":0},{"coefficient":"1","exponent10":7}),
    "pv.dc.aggregate_voltage": ({"coefficient":"0","exponent10":0},{"coefficient":"2","exponent10":3}),
    "pv.dc.aggregate_current": ({"coefficient":"0","exponent10":0},{"coefficient":"2","exponent10":3}),
    "pv.dc.aggregate_power": ({"coefficient":"0","exponent10":0},{"coefficient":"1","exponent10":7}),
    "pv.ac.aggregate_voltage": ({"coefficient":"0","exponent10":0},{"coefficient":"1","exponent10":3}),
    "pv.ac.aggregate_current": ({"coefficient":"0","exponent10":0},{"coefficient":"2","exponent10":3}),
    "pv.ac.aggregate_active_power": ({"coefficient":"-1","exponent10":7},{"coefficient":"1","exponent10":7}),
    "pv.ac.aggregate_apparent_power": ({"coefficient":"0","exponent10":0},{"coefficient":"1","exponent10":7}),
    "pv.ac.aggregate_reactive_power": ({"coefficient":"-1","exponent10":7},{"coefficient":"1","exponent10":7}),
    "pv.accuracy.ratio_maximum": (None, None),
    "pv.accuracy.measured_minimum_active_current": (None, None),
    "pv.accuracy.measured_maximum_active_current": (None, None),
    "pv.accuracy.range_minimum_active_current": (None, None),
    "pv.accuracy.range_maximum_active_current": (None, None),
    "pv.accuracy.measured_minimum_active_power": (None, None),
    "pv.accuracy.measured_maximum_active_power": (None, None),
    "pv.accuracy.range_minimum_active_power": (None, None),
    "pv.accuracy.range_maximum_active_power": (None, None),
    "pv.nameplate.production_nominal_maximum": (None, None),
    "pv.nameplate.consumption_nominal_maximum": (None, None),
    "pv.nameplate.apparent_production_nominal_maximum": (None, None),
    "pv.nameplate.apparent_consumption_nominal_maximum": (None, None),
    "pv.nameplate.peak_power": (None, None),
    "pv.string.power": (None, None),
    "pv.string.current": (None, None),
    "pv.string.voltage": (None, None),
    "pv.string.insulation_resistance": (None, None),
    "pv.string.tilt": (None, None),
    "pv.string.azimuth": (None, None),
    "pv.string.temperature": (None, None),
    "pv.energy.yield_history": (None, None),
    "pv.system.active_power": (None, None),
    "pv.energy.consumed": (None, None),
    "pv.energy.reactive_exported": (None, None),
    "pv.energy.reactive_imported": (None, None),
    "pv.energy.apparent_exported": (None, None),
    "pv.energy.apparent_imported": (None, None),
    "pv.ac.phase_power_factor": ({"coefficient": "-1", "exponent10": 0}, {"coefficient": "1", "exponent10": 0}),
    "pv.ac.phase_energy_exported": (None, None),
    "pv.ac.phase_energy_imported": (None, None),
    "pv.dc.aggregate_energy": (None, None),
    "pv.moi.ac_yield_total": (None, None),
    "pv.moi.ac_yield_day": (None, None),
    "pv.moi.ac_yield_day_historical": (None, None),
    "pv.moi.ac_yield_month": (None, None),
    "pv.moi.ac_yield_month_historical": (None, None),
    "pv.moi.ac_yield_year": (None, None),
    "pv.moi.ac_yield_year_historical": (None, None),
    "pv.vapd.ac_power_total": (None, None),
    "pv.vapd.ac_yield_total": (None, None),
}
QUALIFIED = {
    "pv.accuracy.measured": ("pv.dimension.measurement_type",),
    "pv.accuracy.ratio_maximum": ("pv.dimension.measurement_type",),
    "pv.accuracy.measured_minimum_active_current": ("pv.dimension.measurement_type",),
    "pv.accuracy.measured_maximum_active_current": ("pv.dimension.measurement_type",),
    "pv.accuracy.range_minimum_active_current": ("pv.dimension.measurement_type",),
    "pv.accuracy.range_maximum_active_current": ("pv.dimension.measurement_type",),
    "pv.accuracy.measured_minimum_active_power": ("pv.dimension.measurement_type",),
    "pv.accuracy.measured_maximum_active_power": ("pv.dimension.measurement_type",),
    "pv.accuracy.range_minimum_active_power": ("pv.dimension.measurement_type",),
    "pv.accuracy.range_maximum_active_power": ("pv.dimension.measurement_type",),
    "pv.energy.yield_history": ("pv.dimension.period", "pv.dimension.period_offset"),
    "pv.moi.ac_yield_day": ("pv.dimension.period",),
    "pv.moi.ac_yield_day_historical": ("pv.dimension.period", "pv.dimension.period_offset"),
    "pv.moi.ac_yield_month": ("pv.dimension.period",),
    "pv.moi.ac_yield_month_historical": ("pv.dimension.period", "pv.dimension.period_offset"),
    "pv.moi.ac_yield_year": ("pv.dimension.period",),
    "pv.moi.ac_yield_year_historical": ("pv.dimension.period", "pv.dimension.period_offset"),
}
MEASUREMENT_SYMBOLS = (
    "active_current", "active_power", "apparent_current", "apparent_energy", "apparent_power",
    "electrical_energy", "frequency", "neutral_current", "power_factor", "reactive_current",
    "reactive_energy", "reactive_power", "rms_current", "rms_power", "rms_voltage", "unspecified", "voltage",
)
QUALIFIER_SPECS = {
    "pv.dimension.measurement_type": ("symbol", MEASUREMENT_SYMBOLS),
    "pv.dimension.period": ("symbol", ("day", "month", "year")),
    "pv.dimension.period_offset": ("quantity", "unit.one"),
}
DIMS = {"pv.dimension.system", "pv.dimension.inverter", "pv.dimension.array",
        "pv.dimension.string", "pv.dimension.input", "pv.dimension.phase"}
SERVICE_DIMENSIONS = {"pv.service.system": "pv.dimension.system",
                      "pv.service.inverter": "pv.dimension.inverter",
                      "pv.service.array": "pv.dimension.array",
                      "pv.service.string": "pv.dimension.string",
                      "pv.service.input": "pv.dimension.input",
                      "pv.service.phase": "pv.dimension.phase"}
RELATIONS = {"pv.relation.system_inverter": ("pv.dimension.system", "pv.dimension.inverter", "one_to_many"),
             "pv.relation.inverter_array": ("pv.dimension.inverter", "pv.dimension.array", "one_to_many"),
             "pv.relation.array_string": ("pv.dimension.array", "pv.dimension.string", "one_to_many"),
             "pv.relation.inverter_input": ("pv.dimension.inverter", "pv.dimension.input", "one_to_many"),
             "pv.relation.inverter_string": ("pv.dimension.inverter", "pv.dimension.string", "one_to_many"),
             "pv.relation.inverter_phase": ("pv.dimension.inverter", "pv.dimension.phase", "one_to_many")}
DEFINITION_GROUPS = {"fields", "fact_dimensions", "qualifier_dimensions", "services", "relations", "capabilities",
                     "operations", "effect_rules", "portal_contributions"}
CAPS = {"pv.capability.read.system": ("pv.service.system", None),
        "pv.capability.read.inverter": ("pv.service.inverter", None),
        "pv.capability.read.array": ("pv.service.array", None),
        "pv.capability.read.string": ("pv.service.string", None),
        "pv.capability.read.input": ("pv.service.input", None),
        "pv.capability.read.phase": ("pv.service.phase", None),
        "pv.capability.set_active_power_limit": ("pv.service.inverter", ("pv.limit.active_power",)),
        "pv.capability.set_export_limit": ("pv.service.system", ("pv.limit.export_power",))}
OPS = {"pv.operation.set_active_power_limit": ("pv.capability.set_active_power_limit", ("pv.limit.active_power",), "pv.effect.set_active_power_limit"),
       "pv.operation.set_export_limit": ("pv.capability.set_export_limit", ("pv.limit.export_power",), "pv.effect.set_export_limit")}
EFFECTS = {"pv.effect.set_active_power_limit": ("pv.operation.set_active_power_limit", "pv.limit.active_power"),
           "pv.effect.set_export_limit": ("pv.operation.set_export_limit", "pv.limit.export_power")}
PORTAL_READS = {
                "pv.portal.read.system": ("pv.service.system", ("pv.energy.generated", "pv.limit.export_power", "pv.energy.yield_day", "pv.energy.yield_month", "pv.energy.yield_year", "pv.energy.yield_history", "pv.nameplate.peak_power", "pv.system.active_power", "pv.vapd.ac_power_total", "pv.vapd.ac_yield_total", "pv.vapd.actor", "pv.vapd.ec1", "pv.vapd.use_case_name", "pv.vapd.use_case_version", "pv.vapd.vapd_004")),
                "pv.portal.read.inverter": ("pv.service.inverter", ("pv.ac.aggregate_active_power", "pv.ac.aggregate_apparent_power", "pv.ac.aggregate_current", "pv.ac.aggregate_reactive_power", "pv.ac.aggregate_voltage", "pv.ac.frequency", "pv.ac.power_factor", "pv.accuracy.measured", "pv.accuracy.measured_maximum_active_current", "pv.accuracy.measured_maximum_active_power", "pv.accuracy.measured_minimum_active_current", "pv.accuracy.measured_minimum_active_power", "pv.accuracy.range_maximum_active_current", "pv.accuracy.range_maximum_active_power", "pv.accuracy.range_minimum_active_current", "pv.accuracy.range_minimum_active_power", "pv.accuracy.ratio_maximum", "pv.dc.aggregate_current", "pv.dc.aggregate_power", "pv.dc.aggregate_voltage", "pv.limit.active_power", "pv.limit.active_power_ratio", "pv.status.derating", "pv.status.fault", "pv.status.operating", "pv.temperature.inverter", "pv.configuration.grid_code", "pv.dc.aggregate_energy", "pv.energy.apparent_exported", "pv.energy.apparent_imported", "pv.energy.consumed", "pv.energy.reactive_exported", "pv.energy.reactive_imported", "pv.moi.ac_yield_day", "pv.moi.ac_yield_day_historical", "pv.moi.ac_yield_month", "pv.moi.ac_yield_month_historical", "pv.moi.ac_yield_total", "pv.moi.ac_yield_year", "pv.moi.ac_yield_year_historical", "pv.moi.actor", "pv.moi.device_code", "pv.moi.device_name", "pv.moi.ec1", "pv.moi.hardware_revision", "pv.moi.manufacturer_label", "pv.moi.moi_016b", "pv.moi.moi_018", "pv.moi.moi_022", "pv.moi.serial_number", "pv.moi.software_revision", "pv.moi.timestamp", "pv.moi.use_case_name", "pv.moi.use_case_version", "pv.moi.vendor_code", "pv.moi.vendor_name", "pv.nameplate.apparent_consumption_nominal_maximum", "pv.nameplate.apparent_production_nominal_maximum", "pv.nameplate.consumption_nominal_maximum", "pv.nameplate.production_nominal_maximum", "pv.status.battery_availability", "pv.status.failure_states", "pv.status.functional_states", "pv.status.grid_connection")),
                "pv.portal.read.input": ("pv.service.input", ("pv.dc.current", "pv.dc.power", "pv.dc.voltage")),
                "pv.portal.read.phase": ("pv.service.phase", ("pv.ac.active_power", "pv.ac.apparent_power", "pv.ac.current", "pv.ac.reactive_power", "pv.ac.voltage", "pv.ac.phase_energy_exported", "pv.ac.phase_energy_imported", "pv.ac.phase_power_factor")),
                "pv.portal.read.array": ("pv.service.array", ()),
                "pv.portal.read.string": ("pv.service.string", ("pv.dc.energy", "pv.mps.actor", "pv.mps.ec1", "pv.mps.use_case_name", "pv.mps.use_case_version", "pv.status.string_availability", "pv.string.azimuth", "pv.string.current", "pv.string.insulation_resistance", "pv.string.power", "pv.string.temperature", "pv.string.tilt", "pv.string.voltage")),
}
PORTAL_OPS = {"pv.portal.operation.set_active_power_limit": "pv.operation.set_active_power_limit",
              "pv.portal.operation.set_export_limit": "pv.operation.set_export_limit"}
MAPPINGS = {
    "pv.mapping.growatt.protocol_ii": {"id": "pv.mapping.growatt.protocol_ii", "native_owner": "helianthus-docs-modbus", "source_refs": ["growatt_docs_modbus", "growatt_modbusreg"], "state": "candidate", "qualification": "exact_device_build_protocol_tuple_unresolved", "applicability": "tl3_x_offsets_59_124_unresolved", "loss": "unknown"},
    "pv.mapping.fronius.readiness": {"id": "pv.mapping.fronius.readiness", "native_owner": "helianthus-docs-modbus", "source_refs": ["fronius_docs_modbus", "fronius_modbusreg"], "state": "candidate", "qualification": "flavor_specific_semantic_mapping_absent", "live_qualified": False, "write_authority": False, "loss": "unknown"},
    "pv.mapping.eebus": {"id": "pv.mapping.eebus", "native_owner": "helianthus-docs-eebus", "source_refs": ["eebus_ledger", "eebus_m625_donor"], "state": "qualified", "qualification": "declared_by_specification", "loss": "unknown"},
}


def pairs(items):
    result = {}
    for key, value in items:
        if key in result:
            raise ValueError("duplicate JSON key")
        result[key] = value
    return result


def load_document(path):
    with path.open(encoding="utf-8") as source:
        return json.load(source, object_pairs_hook=pairs)


def exact(actual, expected, label):
    if actual != expected:
        raise ValueError(f"{label} differs")


def refs(items, label, expected):
    if not isinstance(items, list) or not items:
        raise ValueError(f"{label} must be non-empty")
    ids, orders = [], []
    for item in items:
        if not isinstance(item, dict) or not isinstance(item.get("id"), str) or not ID.fullmatch(item["id"]):
            raise ValueError(f"{label} invalid ID")
        if item.get("ref") != {"pack": PACK, "id": item["id"], "version": "1.0.0"}:
            raise ValueError(f"{label} missing exact DefinitionRef owner/version")
        ids.append(item["id"])
        orders.append(item.get("order"))
    if len(ids) != len(set(ids)):
        raise ValueError(f"duplicate definition ID in {label}")
    if not all(type(order) is int and order > 0 for order in orders) or orders != sorted(orders) or len(orders) != len(set(orders)):
        raise ValueError(f"{label} noncanonical order")
    exact(set(ids), set(expected), f"{label} catalog")
    return {item["id"]: item for item in items}


def decimal(value):
    if not isinstance(value, dict) or set(value) != {"coefficient", "exponent10"}:
        raise ValueError("bounds must use canonical kernel Decimal")
    coefficient, exponent = value["coefficient"], value["exponent10"]
    if not isinstance(coefficient, str) or not re.fullmatch(r"0|-?[1-9][0-9]*", coefficient) or type(exponent) is not int or not -18 <= exponent <= 18 or (coefficient == "0" and exponent != 0) or (coefficient != "0" and coefficient.endswith("0")):
        raise ValueError("bounds must use canonical kernel Decimal")
    return int(coefficient), exponent

def require_canonical_unit(unit):
    if unit not in CANONICAL_UNITS:
        raise ValueError("field unit is outside the canonical SI unit set")


def decimal_less(left, right):
    left_coefficient, left_exponent = decimal(left)
    right_coefficient, right_exponent = decimal(right)
    shared_exponent = min(left_exponent, right_exponent)
    return left_coefficient * 10 ** (left_exponent - shared_exponent) < right_coefficient * 10 ** (right_exponent - shared_exponent)


def qualifier_tuple(field):
    expected = QUALIFIED.get(field.get("id"))
    actual = tuple(field.get("qualifiers", ()))
    if expected is None:
        return "qualifiers" not in field
    return actual == expected


def validate_field(field):
    contract = FIELD_CONTRACTS.get(field.get("id"))
    if contract is None:
        raise ValueError("field catalog differs")
    kind, unit, dimension, optional, symbols = contract
    if field.get("kind") != kind or field.get("dimension") != dimension or type(field.get("optional")) is not bool or field["optional"] != optional:
        raise ValueError("field has noncanonical kind, dimension, or optionality")
    if not qualifier_tuple(field):
        raise ValueError("field qualifiers")
    if kind == "boolean":
        validate_boolean_field(field)
    elif kind == "quantity":
        validate_quantity_field(field, unit)
    elif kind == "text":
        validate_text_field(field)
    else:
        validate_symbol_field(field, symbols)


def field_keys(field):
    return {"id", "ref", "kind", "dimension", "optional", "order"}


def validate_boolean_field(field):
    if set(field) != field_keys(field) | {"qualifiers"}:
        raise ValueError("field has noncanonical kind, dimension, or optionality")


def validate_quantity_field(field, unit):
    if not isinstance(field.get("unit"), str) or not ID.fullmatch(field["unit"]):
        raise ValueError("invalid unit ID")
    require_canonical_unit(field["unit"])
    low, high = FIELD_BOUNDS[field["id"]]
    if low is None and high is None:
        require_empty_quantity(field, unit)
        return
    require_closed_quantity(field, unit, low, high)


def quantity_members(field):
    extra = {"qualifiers"} if field["id"] in QUALIFIED else set()
    return field_keys(field) | {"unit", "bounds"} | extra


def require_empty_quantity(field, unit):
    bounds = field.get("bounds", {})
    if set(field) != quantity_members(field) or field.get("unit") != unit or bounds != {"minimum": None, "maximum": None}:
        raise ValueError("field has invalid canonical quantity contract")


def require_closed_quantity(field, unit, low, high):
    bounds = field.get("bounds", {})
    expected_bounds = {"minimum": low, "maximum": high}
    if set(field) != quantity_members(field) or field.get("unit") != unit or not decimal_less(bounds.get("minimum"), bounds.get("maximum")) or bounds != expected_bounds:
        raise ValueError("field has invalid canonical quantity contract")


def validate_text_field(field):
    if set(field) != field_keys(field):
        raise ValueError("field has invalid canonical text contract")


def validate_symbol_field(field, symbols):
    actual_symbols = field.get("symbols")
    if set(field) != field_keys(field) | {"symbols"} or not isinstance(actual_symbols, list) or tuple(actual_symbols) != tuple(symbols) or len(actual_symbols) != len(set(actual_symbols)) or any(not isinstance(symbol, str) or SYMBOL.fullmatch(symbol) is None for symbol in actual_symbols):
        raise ValueError("field has invalid canonical symbol contract")


def definition_groups(catalog):
    definitions = catalog.get("definitions", {})
    if not isinstance(definitions, dict) or set(definitions) != DEFINITION_GROUPS:
        raise ValueError("definition groups must be exactly " + ", ".join(sorted(DEFINITION_GROUPS)))
    return definitions


def validate_defs(catalog):
    definitions = definition_groups(catalog)
    fields = refs(definitions.get("fields"), "fields", FIELD_CONTRACTS)
    for field in fields.values():
        validate_field(field)
    dimensions = refs(definitions.get("fact_dimensions"), "fact dimensions", DIMS)
    if any(dimension.get("value_kind") != "text" or set(dimension) != {"id", "ref", "value_kind", "order"} for dimension in dimensions.values()):
        raise ValueError("dimension has invalid value kind")
    validate_qualifier_dimensions(definitions)
    services = refs(definitions.get("services"), "services", SERVICE_DIMENSIONS)
    for identifier, service in services.items():
        if service.get("fact_key_dimension") != SERVICE_DIMENSIONS[identifier] or set(service) != {"id", "ref", "fact_key_dimension", "order"}:
            raise ValueError("service dimension association")
    relations = refs(definitions.get("relations"), "relations", RELATIONS)
    for identifier, relation in relations.items():
        if (relation.get("from"), relation.get("to"), relation.get("cardinality")) != RELATIONS[identifier] or set(relation) != {"id", "ref", "from", "to", "cardinality", "order"}:
            raise ValueError("topology relation association")
    capabilities = refs(definitions.get("capabilities"), "capabilities", CAPS)
    for identifier, capability in capabilities.items():
        service, constraints = CAPS[identifier]
        expected_keys = {"id", "ref", "service", "activation", "order"}
        if constraints is not None:
            expected_keys.add("constraints")
        if capability.get("service") != service or capability.get("activation") != "qualified_current_binding" or tuple(capability.get("constraints", ())) != (() if constraints is None else constraints) or set(capability) != expected_keys:
            raise ValueError("capability association")
    operations = refs(definitions.get("operations"), "operations", OPS)
    for identifier, operation in operations.items():
        capability, arguments, effect = OPS[identifier]
        if (operation.get("capability"), tuple(operation.get("arguments", ())), tuple(operation.get("argument_constraints", ())), operation.get("effect_rule")) != (capability, arguments, arguments, effect):
            raise ValueError("operation association")
        if operation.get("preconditions") != ["current_generation", "qualified_active_capability", "exact_route", "authority_admitted"] or operation.get("stages") != STAGES or operation.get("terminal_outcomes") != OUTCOMES or operation.get("readback") != "current_generation_exact_effect" or operation.get("retry") != "forbidden_after_indeterminate":
            raise ValueError("operation lacks admission/readback")
    effects = refs(definitions.get("effect_rules"), "effect rules", EFFECTS)
    for identifier, effect in effects.items():
        operation, fact = EFFECTS[identifier]
        if (effect.get("operation"), effect.get("fact"), effect.get("operator")) != (operation, fact, "equal") or FIELD_CONTRACTS[fact][0] != "quantity":
            raise ValueError("effect association")
    portal = refs(definitions.get("portal_contributions"), "Portal contributions", set(PORTAL_READS) | set(PORTAL_OPS))
    read_fields = set()
    for identifier, contribution in portal.items():
        if identifier in PORTAL_READS:
            service, expected_fields = PORTAL_READS[identifier]
            if contribution.get("kind") != "read" or contribution.get("service") != service or tuple(contribution.get("fields", ())) != expected_fields or set(contribution) != {"id", "ref", "kind", "service", "fields", "order"}:
                raise ValueError("Portal read association")
            read_fields.update(expected_fields)
        elif contribution.get("kind") != "operation" or contribution.get("operation") != PORTAL_OPS[identifier] or contribution.get("admission") != "current_only" or set(contribution) != {"id", "ref", "kind", "operation", "admission", "order"}:
            raise ValueError("Portal operation association")
    exact(read_fields, set(FIELD_CONTRACTS), "read descriptor field coverage")


def validate_qualifier_dimensions(definitions):
    qualifiers = refs(definitions.get("qualifier_dimensions"), "qualifier dimensions", QUALIFIER_SPECS)
    for ident, item in qualifiers.items():
        kind, payload = QUALIFIER_SPECS[ident]
        if kind == "symbol":
            if item.get("value_kind") != "symbol" or tuple(item.get("symbols", ())) != tuple(payload) or set(item) != {"id", "ref", "value_kind", "symbols", "order"}:
                raise ValueError("qualifier dimension")
        elif item.get("value_kind") != "quantity" or item.get("unit") != payload or set(item) != {"id", "ref", "value_kind", "unit", "order"}:
            raise ValueError("qualifier dimension")


def validate_catalog(catalog):
    if not isinstance(catalog, dict) or catalog.get("pack") != PACK or catalog.get("kernel_contract") != "helianthus.semantic.kernel/v1":
        raise ValueError("catalog lacks exact PackRef")
    exact({item.get("id"): (item.get("pack"), item.get("state")) for item in catalog.get("domain_catalog", []) if isinstance(item, dict)}, DOMAINS, "five-domain catalog")
    exact({item.get("id"): item.get("revision") for item in catalog.get("inputs", []) if isinstance(item, dict)}, PINS, "pinned public inputs")
    if set(catalog.get("lifecycle_axes", [])) != LIFECYCLE:
        raise ValueError("lifecycle axes")
    exact(catalog.get("publication_withdrawal_policy"), POLICY, "publication/withdrawal policy")
    exact(catalog.get("counter_policy"), COUNTER, "counter policy")
    exact(catalog.get("availability_policy"), AVAILABILITY, "availability policy")
    if set(catalog.get("loss_dispositions", [])) != LOSS:
        raise ValueError("projection-loss coverage")
    mapping_rows = catalog.get("candidate_mappings")
    if not isinstance(mapping_rows, list) or len({row.get("id") for row in mapping_rows if isinstance(row, dict)}) != len(mapping_rows):
        raise ValueError("mapping row IDs")
    exact({row.get("id"): row for row in mapping_rows if isinstance(row, dict)}, MAPPINGS, "native mapping boundary")
    validate_defs(catalog)


def resolve(document, path):
    current = document
    for part in path.split(".")[:-1]:
        current = current[int(part)] if isinstance(current, list) else current[part]
    final = path.split(".")[-1]
    return current, int(final) if isinstance(current, list) else final


def mutate(catalog, mutation):
    parent, key = resolve(catalog, mutation["path"])
    if mutation["op"] == "set":
        parent[key] = mutation.get("value")
    elif mutation["op"] == "delete":
        del parent[key]
    elif mutation["op"] == "remove_id":
        parent[key][:] = [item for item in parent[key] if (item.get("id") if isinstance(item, dict) else item) != mutation["id"]]
    else:
        raise ValueError("unknown vector mutation")


def validate_document(document):
    if document.get("contract") != "helianthus.semantic.pack.pv.acceptance/v1" or document.get("pack_contract") != "helianthus.pack.pv/v1":
        raise ValueError("contract ID")
    validate_catalog(document.get("catalog"))
    vectors = document.get("vectors", [])
    if not any(vector.get("polarity") == "positive" for vector in vectors) or not any(vector.get("polarity") == "negative" for vector in vectors):
        raise ValueError("positive and negative vectors")
    for vector in vectors:
        candidate = copy.deepcopy(document["catalog"])
        for mutation in vector.get("input", {}).get("mutations", []):
            mutate(candidate, mutation)
        if vector.get("polarity") == "positive":
            validate_catalog(candidate)
        else:
            try:
                validate_catalog(candidate)
            except ValueError as error:
                if vector.get("expect", {}).get("error") not in str(error):
                    raise ValueError(f"{vector.get('id')}: {error}") from error
            else:
                raise ValueError(f"{vector.get('id')}: accepted")


def validate_setting_constraints(text):
    """Check the two documented qualified PV watt admission forms."""
    expected = [
        ("Explicit empty list", "Typed watt argument within the setting route limits"),
        ("Scalar", "Typed watt argument within the setting route limits; the scalar records what was observed"),
    ]
    owner_check = "Exact qualified owner verifies manufacturer bounds and native representation"
    rows = []
    for line in text.splitlines():
        if line.startswith(("| Explicit empty list |", "| Scalar |")):
            rows.append(tuple(cell.strip() for cell in line.strip("|").split("|")))
    if rows != [(form, admission, owner_check) for form, admission in expected]:
        raise ValueError("qualified PV setting constraint forms")


def main():
    document = load_document(VECTORS)
    validate_document(document)
    text = DOCUMENT.read_text(encoding="utf-8")
    validate_setting_constraints(text)
    for definitions in document["catalog"]["definitions"].values():
        for definition in definitions:
            if definition["id"] not in text:
                raise ValueError(f"document misses {definition['id']}")
    print("PV/inverter pack v1: PASS")


if __name__ == "__main__":
    main()
