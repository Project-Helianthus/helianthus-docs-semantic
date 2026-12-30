"""Offline publication checks; no SDK or production converter is exercised."""

import copy
import csv
import json
import re
from fractions import Fraction
from functools import lru_cache
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]
LEDGER = ROOT / 'api/v1/targets/matter-1.6.1-v1.json'
CATALOG = ROOT / 'api/v1/element-catalog-v1.json'
HISTORICAL = ROOT / 'api/v1/targets/matter-1.7-ballot-0.9-v1.json'
KINDS = ['fact', 'capability', 'operation', 'service', 'relation', 'event']
GUARDS = ['stale', 'unavailable', 'conflicted', 'invalid',
          'revision_mismatch', 'nonrepresentable_value',
          'multiple_or_ambiguous_source_keys']
MODELS = [
    {'name': 'Electrical Sensor', 'device_type_id': 1296, 'revision': 1,
     'path': 'device/electrical_sensor_gen.go'},
    {'name': 'Power Topology', 'cluster_id': 156, 'revision': 1,
     'path': 'cluster/spec/powertopology/definition_gen.go'},
    {'name': 'Electrical Power Measurement', 'cluster_id': 144, 'revision': 3,
     'attribute_id': 5, 'attribute_name': 'ActiveCurrent',
     'path': 'cluster/spec/electricalpowermeasurement/definition_gen.go'},
]
VALUE = {
    'from_unit': 'unit.ampere', 'to_unit': 'amperage-mA',
    'conversion': {'algorithm': 'exact_multiply', 'factor': 1000, 'offset': 0,
                   'rounding': 'exact', 'require_integral_result': True},
    'representation': {'kind': 'signed_integer', 'minimum': -(2**62),
                       'maximum': 2**62, 'nullable': True},
    'emission': {'value_must_be_non_null': True, 'eligible_source_keys': 1,
                 'required_dimension': 'evse.dimension.phase'},
    'on_nonrepresentable': 'whole_document_no_payload',
}
POSITIVE_REF = {'pack': {'id': 'helianthus.pack.evse', 'version': '1.0.0'},
                'id': 'evse.ac.current', 'version': '1.0.0'}
POSITIVE_REASON = 'matter.phase_association_by_relation.v1'
HISTORICAL_POSITIVE_REASON = 'matter.phase_endpoint_identity_loss.v1'
UNMAPPED = ('unknown', 'matter.unmapped.v1', 'policy',
            'no target lookup, inferred fallback, authority, intent, route, or operation is created')
SERVICE = ('unsupported', 'matter.service_not_requested_item.v1', 'identity',
           'a service is not a kernel-v1 requested item; its subject has no allocated endpoint in this target and no endpoint correspondence is inferred')
TOPOLOGY = ('withheld', 'matter.power_topology_endpoint_unallocated.v1', 'identity',
            'the association needs allocated endpoints on the power topology construct; this target allocates none, so no association is emitted and no endpoint correspondence is inferred')
NOT_ADOPTED = ('unknown', 'matter.relation_construct_not_adopted.v1', 'identity',
               'the target construct for this relation type is outside the adopted model identities; no association is emitted and no endpoint composition is inferred')
TOPOLOGY_CONSTRUCT = {'cluster_id': 156, 'equivalence': 'Hypothesis'}
SCOPE = {'projection_items': KINDS,
         'derived_from': 'api/v1/element-catalog-v1.json',
         'not_requested': 'core-owned elements, dimensions, effect rules and presentations'}

# Independent expectation of every other transformed fact, literal and never read
# back from the descriptor: device type, cluster, attribute, factor, divisor,
# offset, minimum and maximum. Codes are the codes of the target enumeration.
ZONE = 'thermal.dimension.zone'
DHW = 'thermal.dimension.dhw'
PUMP = 'thermal.dimension.pump'
GENERATOR = 'thermal.dimension.heat_generator'
GENERATOR_FLOW = 'thermal.measurement.heat_generator_flow_temperature'
ZONE_AIR = 'thermal.measurement.air_temperature'
SUBJECT = 'energy.dimension.subject'
CENTI_CELSIUS = (100, 1, -27315, -27315, 32767)
PRESSURE = (1, 100, 0, -32767, 32767)
SPEED = (60, 1, 0, 0, 65534)
FLOW = (36000, 1, 0, 0, 65534)
QUANTITIES = {
    'thermal.measurement.air_temperature': (0x0301, 0x0201, 0x0000, ZONE) + CENTI_CELSIUS,
    'thermal.setpoint.occupied_heating': (0x0301, 0x0201, 0x0012, ZONE) + CENTI_CELSIUS,
    'thermal.setpoint.temperature_setpoint': (0x0301, 0x0201, 0x0012, ZONE) + CENTI_CELSIUS,
    'thermal.setpoint.occupied_cooling': (0x0301, 0x0201, 0x0011, ZONE) + CENTI_CELSIUS,
    'thermal.limit.absolute_minimum_heating_setpoint': (0x0301, 0x0201, 0x0003, ZONE) + CENTI_CELSIUS,
    'thermal.limit.absolute_maximum_heating_setpoint': (0x0301, 0x0201, 0x0004, ZONE) + CENTI_CELSIUS,
    'thermal.limit.absolute_minimum_cooling_setpoint': (0x0301, 0x0201, 0x0005, ZONE) + CENTI_CELSIUS,
    'thermal.limit.absolute_maximum_cooling_setpoint': (0x0301, 0x0201, 0x0006, ZONE) + CENTI_CELSIUS,
    'thermal.limit.minimum_heating_setpoint': (0x0301, 0x0201, 0x0015, ZONE) + CENTI_CELSIUS,
    'thermal.limit.maximum_heating_setpoint': (0x0301, 0x0201, 0x0016, ZONE) + CENTI_CELSIUS,
    'thermal.limit.minimum_cooling_setpoint': (0x0301, 0x0201, 0x0017, ZONE) + CENTI_CELSIUS,
    'thermal.limit.maximum_cooling_setpoint': (0x0301, 0x0201, 0x0018, ZONE) + CENTI_CELSIUS,
    'thermal.limit.minimum_setpoint_deadband': (0x0301, 0x0201, 0x0019, ZONE, 10, 1, 0, 0, 127),
    'thermal.measurement.dhw_temperature': (0x050F, 0x0201, 0x0000, DHW) + CENTI_CELSIUS,
    'thermal.setpoint.dhw_temperature_setpoint': (0x050F, 0x0201, 0x0012, DHW) + CENTI_CELSIUS,
    'thermal.dhw.setpoint_temperature_minimum': (0x050F, 0x0201, 0x0003, DHW) + CENTI_CELSIUS,
    'thermal.dhw.setpoint_temperature_maximum': (0x050F, 0x0201, 0x0004, DHW) + CENTI_CELSIUS,
    'thermal.nameplate.pump_maximum_pressure': (0x0303, 0x0200, 0x0000, PUMP) + PRESSURE,
    'thermal.nameplate.pump_maximum_speed': (0x0303, 0x0200, 0x0001, PUMP) + SPEED,
    'thermal.nameplate.pump_maximum_flow': (0x0303, 0x0200, 0x0002, PUMP) + FLOW,
    'thermal.nameplate.pump_minimum_constant_pressure': (0x0303, 0x0200, 0x0003, PUMP) + PRESSURE,
    'thermal.nameplate.pump_maximum_constant_pressure': (0x0303, 0x0200, 0x0004, PUMP) + PRESSURE,
    'thermal.nameplate.pump_minimum_compensated_pressure': (0x0303, 0x0200, 0x0005, PUMP) + PRESSURE,
    'thermal.nameplate.pump_maximum_compensated_pressure': (0x0303, 0x0200, 0x0006, PUMP) + PRESSURE,
    'thermal.nameplate.pump_minimum_constant_speed': (0x0303, 0x0200, 0x0007, PUMP) + SPEED,
    'thermal.nameplate.pump_maximum_constant_speed': (0x0303, 0x0200, 0x0008, PUMP) + SPEED,
    'thermal.nameplate.pump_minimum_constant_flow': (0x0303, 0x0200, 0x0009, PUMP) + FLOW,
    'thermal.nameplate.pump_maximum_constant_flow': (0x0303, 0x0200, 0x000A, PUMP) + FLOW,
    'thermal.nameplate.pump_minimum_constant_temperature': (0x0303, 0x0200, 0x000B, PUMP) + CENTI_CELSIUS,
    'thermal.nameplate.pump_maximum_constant_temperature': (0x0303, 0x0200, 0x000C, PUMP) + CENTI_CELSIUS,
    'thermal.measurement.pump_capacity': (0x0303, 0x0200, 0x0013, PUMP, 20000, 1, 0, 0, 32767),
    GENERATOR_FLOW: (0x0302, 0x0402, 0x0000, GENERATOR) + CENTI_CELSIUS,
    'thermal.measurement.electrical_power': (0x0510, 0x0090, 0x0008, GENERATOR, 1000, 1, 0, -(2**62), 2**62),
    'thermal.energy.electrical_consumed': (0x0510, 0x0091, 0x0003, GENERATOR, 5, 18, 0, 0, 2**62),
    'energy.esa.minimum_power': (0x050D, 0x0098, 0x0003, SUBJECT, 1000, 1, 0, -(2**63), 2**63 - 1),
    'energy.esa.maximum_power': (0x050D, 0x0098, 0x0004, SUBJECT, 1000, 1, 0, -(2**63), 2**63 - 1),
    'energy.esa.adjustment_minimum_power': (
        0x050D, 0x0098, 0x0005, SUBJECT, 1000, 1, 0, -(2**63), 2**63 - 1),
    'energy.esa.adjustment_maximum_power': (
        0x050D, 0x0098, 0x0005, SUBJECT, 1000, 1, 0, -(2**63), 2**63 - 1),
    'energy.esa.adjustment_minimum_duration': (
        0x050D, 0x0098, 0x0005, SUBJECT, 1, 1, 0, 0, 2**32 - 1),
    'energy.esa.adjustment_maximum_duration': (
        0x050D, 0x0098, 0x0005, SUBJECT, 1, 1, 0, 0, 2**32 - 1),
}
# Limits of one adjustment range: the four fields of one PowerAdjustStruct entry.
RANGE_FIELDS = {'energy.esa.adjustment_minimum_power': 'MinPower',
                'energy.esa.adjustment_maximum_power': 'MaxPower',
                'energy.esa.adjustment_minimum_duration': 'MinDuration',
                'energy.esa.adjustment_maximum_duration': 'MaxDuration'}
NULL_WHEN_ABSENT = {'thermal.measurement.air_temperature', 'thermal.measurement.dhw_temperature',
                    GENERATOR_FLOW,
                    'thermal.measurement.electrical_power', 'thermal.measurement.pump_capacity',
                    'thermal.energy.electrical_consumed',
                    'energy.esa.adjustment_cause'} | set(RANGE_FIELDS) | {
                        ident for ident in QUANTITIES if ident.startswith('thermal.nameplate.pump_')}
HEAT_SOURCES = {'immersion_element_1': 1, 'immersion_element_2': 2, 'heat_pump': 4,
                'boiler': 8, 'other': 16}
OPERATION_MODES = {'normal': 0, 'minimum': 1, 'maximum': 2, 'local': 3}
# manual and on have the same mode tags, so they are one mode.
DHW_MODES = {'off': 0, 'auto': 1, 'eco': 2, 'manual': 3, 'on': 3, 'timed': 5, 'vacation': 6}
CODES = {
    'thermal.mode.zone': (0x0301, 0x0201, 0x001C, ZONE,
                          {'off': 0, 'auto': 4, 'comfort': 4, 'eco': 4, 'on': 4}),
    'thermal.mode.zone_cooling': (0x0301, 0x0201, 0x001C, ZONE,
                                  {'off': 0, 'auto': 3, 'eco': 3, 'on': 3}),
    'thermal.mode.dhw': (0x050F, 0x009E, 0x0001, DHW, DHW_MODES),
    'thermal.mode.dhw_supported': (0x050F, 0x009E, 0x0000, DHW, DHW_MODES),
    'thermal.dhw.heater_types': (0x050F, 0x0094, 0x0000, DHW, HEAT_SOURCES),
    'thermal.dhw.heat_demand': (0x050F, 0x0094, 0x0001, DHW, HEAT_SOURCES),
    'thermal.dhw.boost_state': (0x050F, 0x0094, 0x0005, DHW, {'inactive': 0, 'active': 1}),
    'thermal.status.pump_running': (0x0303, 0x0006, 0x0000, PUMP, {'off': 0, 'on': 1}),
    'thermal.mode.pump_effective_operation': (0x0303, 0x0200, 0x0011, PUMP, OPERATION_MODES),
    'thermal.mode.pump_effective_control': (0x0303, 0x0200, 0x0012, PUMP, {
        'constant_speed': 0, 'constant_pressure': 1, 'proportional_pressure': 2,
        'constant_flow': 3, 'constant_temperature': 5, 'automatic': 7}),
    'thermal.mode.pump_operation': (0x0303, 0x0200, 0x0020, PUMP, OPERATION_MODES),
    'energy.esa.type': (0x050D, 0x0098, 0x0000, SUBJECT, {
        'evse': 0, 'space_heating': 1, 'water_heating': 2, 'space_cooling': 3,
        'space_heating_cooling': 4, 'battery_storage': 5, 'solar_pv': 6, 'fridge_freezer': 7,
        'washing_machine': 8, 'dishwasher': 9, 'cooking': 10, 'home_water_pump': 11,
        'irrigation_water_pump': 12, 'pool_pump': 13, 'other': 255}),
    'energy.esa.state': (0x050D, 0x0098, 0x0002, SUBJECT, {
        'offline': 0, 'online': 1, 'fault': 2, 'power_adjust_active': 3, 'paused': 1}),
    'energy.esa.adjustment_cause': (0x050D, 0x0098, 0x0005, SUBJECT, {
        'no_adjustment': 0, 'local_optimization': 1, 'grid_optimization': 2}),
    'energy.esa.opt_out': (0x050D, 0x0098, 0x0007, SUBJECT, {
        'no_opt_out': 0, 'local_opt_out': 1, 'grid_opt_out': 2, 'opt_out': 3}),
}
BOOLEANS = {'energy.esa.can_generate': (0x050D, 0x0098, 0x0001, SUBJECT)}
# operation: device type, cluster, attribute it changes, argument, commands.
OPERATIONS = {
    'thermal.operation.set_occupied_heating': (
        0x0301, 0x0201, 0x0012, 'thermal.setpoint.occupied_heating', ['SetpointRaiseLower']),
    'thermal.operation.set_temperature': (
        0x0301, 0x0201, 0x0012, 'thermal.setpoint.temperature_setpoint', ['SetpointRaiseLower']),
    'thermal.operation.set_occupied_cooling': (
        0x0301, 0x0201, 0x0011, 'thermal.setpoint.occupied_cooling', ['SetpointRaiseLower']),
    'thermal.operation.set_minimum_heating_setpoint': (
        0x0301, 0x0201, 0x0015, 'thermal.limit.minimum_heating_setpoint', []),
    'thermal.operation.set_maximum_heating_setpoint': (
        0x0301, 0x0201, 0x0016, 'thermal.limit.maximum_heating_setpoint', []),
    'thermal.operation.set_minimum_cooling_setpoint': (
        0x0301, 0x0201, 0x0017, 'thermal.limit.minimum_cooling_setpoint', []),
    'thermal.operation.set_maximum_cooling_setpoint': (
        0x0301, 0x0201, 0x0018, 'thermal.limit.maximum_cooling_setpoint', []),
    'thermal.operation.set_zone_mode': (0x0301, 0x0201, 0x001C, 'thermal.mode.zone', []),
    'thermal.operation.set_zone_cooling_mode': (
        0x0301, 0x0201, 0x001C, 'thermal.mode.zone_cooling', []),
    'thermal.operation.set_dhw_temperature': (
        0x050F, 0x0201, 0x0012, 'thermal.setpoint.dhw_temperature_setpoint', ['SetpointRaiseLower']),
    'thermal.operation.set_dhw_mode': (0x050F, 0x009E, 0x0001, 'thermal.mode.dhw', ['ChangeToMode']),
    'thermal.operation.set_dhw_boost': (
        0x050F, 0x0094, 0x0005, 'thermal.dhw.boost_state', ['Boost', 'CancelBoost']),
    'thermal.operation.set_pump_running': (
        0x0303, 0x0006, 0x0000, 'thermal.status.pump_running', ['Off', 'On', 'Toggle']),
    'thermal.operation.set_pump_operation_mode': (
        0x0303, 0x0200, 0x0020, 'thermal.mode.pump_operation', []),
    'energy.operation.adjust_power': (0x050D, 0x0098, 0x0002, 'energy.esa.requested_power', [
        'PowerAdjustRequest', 'CancelPowerAdjustRequest']),
}
# Conditions under which the cluster rejects a command, in order, with their status.
REFUSALS = {
    'PowerAdjustRequest': [
        ('PowerAdjustmentCapability is null', 'CONSTRAINT_ERROR'),
        ('no entry of PowerAdjustmentCapability admits both Power and Duration', 'CONSTRAINT_ERROR'),
        ('OptOutState does not permit Cause', 'CONSTRAINT_ERROR'),
        ('ESAState is neither Online nor PowerAdjustActive', 'FAILURE')],
    'CancelPowerAdjustRequest': [('ESAState is not PowerAdjustActive', 'INVALID_IN_STATE')],
}
# Operations no attribute write reaches, and the write that names another attribute.
COMMAND_ONLY = {'thermal.operation.set_dhw_boost', 'thermal.operation.set_pump_running',
                'energy.operation.adjust_power'}
OTHER_WRITE = {'thermal.operation.set_dhw_mode': (0x0201, 0x001C)}
# Features each SystemMode value of a zone needs.
ZONE_CODE_FEATURES = {'0': [], '1': ['Heating', 'Cooling'], '3': ['Cooling'], '4': ['Heating']}
# Symbols a write of a Thermostat enumeration requests, and the feature each code needs.
ENUM_WRITES = {
    'thermal.operation.set_zone_mode': (
        {'0': 'off', '1': 'auto', '3': 'off', '4': 'auto'}, ZONE_CODE_FEATURES),
    'thermal.operation.set_zone_cooling_mode': (
        {'0': 'off', '1': 'auto', '3': 'auto', '4': 'off'}, ZONE_CODE_FEATURES),
    'thermal.operation.set_pump_operation_mode': (
        {'0': 'normal', '1': 'minimum', '2': 'maximum', '3': 'local'},
        {'1': 'SPD', '2': 'SPD', '3': 'LOCAL'}),
}
COOLING_LIMITS = {'thermal.limit.absolute_minimum_cooling_setpoint',
                  'thermal.limit.absolute_maximum_cooling_setpoint',
                  'thermal.limit.minimum_cooling_setpoint', 'thermal.limit.maximum_cooling_setpoint'}
COOLING_FACTS = COOLING_LIMITS | {'thermal.setpoint.occupied_cooling', 'thermal.mode.zone_cooling'}
DEAD_BAND = 'thermal.limit.minimum_setpoint_deadband'
# Facts carried only with the feature the conformance of their attribute or code names.
FEATURE_GATES = dict.fromkeys(COOLING_FACTS, 'Cooling') | dict.fromkeys([
    'thermal.limit.absolute_minimum_heating_setpoint',
    'thermal.limit.absolute_maximum_heating_setpoint',
    'thermal.limit.minimum_heating_setpoint', 'thermal.limit.maximum_heating_setpoint',
    'thermal.setpoint.occupied_heating', 'thermal.setpoint.temperature_setpoint',
    'thermal.mode.zone'], 'Heating') | {DEAD_BAND: 'AutoMode'}
# Values that a declared value replaces when nothing is published.
DECLARED_FALLBACKS = {
    (0x0301, 0x0201, 0x0003): 'thermal.limit.absolute_minimum_heating_setpoint',
    (0x0301, 0x0201, 0x0004): 'thermal.limit.absolute_maximum_heating_setpoint',
    (0x0301, 0x0201, 0x0005): 'thermal.limit.absolute_minimum_cooling_setpoint',
    (0x0301, 0x0201, 0x0006): 'thermal.limit.absolute_maximum_cooling_setpoint',
    (0x0301, 0x0201, 0x0019): DEAD_BAND,
    (0x050F, 0x0201, 0x0003): 'thermal.dhw.setpoint_temperature_minimum',
    (0x050F, 0x0201, 0x0004): 'thermal.dhw.setpoint_temperature_maximum'}
# Water heater values with a rule for a circuit that does not publish them.
DHW_RULED = {(0x050F, 0x0094, 0x0000): 'thermal.dhw.heater_types',
             (0x050F, 0x0094, 0x0001): 'thermal.dhw.heat_demand',
             (0x050F, 0x0094, 0x0005): 'thermal.dhw.boost_state'}
# Every limit that counts as not published when it would exclude the setpoint of its side.
HEATING_LIMITS = (set(DECLARED_FALLBACKS.values()) - COOLING_LIMITS - {DEAD_BAND}) | {
    'thermal.limit.minimum_heating_setpoint', 'thermal.limit.maximum_heating_setpoint'}
# The hot water limits are those of the record that holds the published setpoint.
DHW_RECORD = {'qualifier': 'thermal.dimension.dhw_setpoint',
              'record_value': 'thermal.dhw.setpoint_temperature_value',
              'equals': 'thermal.setpoint.dhw_temperature_setpoint', 'records': 1}
# Operations that request a setpoint, with the kind of limits that bound it.
SETPOINT_OPERATIONS = {'thermal.operation.set_occupied_heating': 'Heat',
                       'thermal.operation.set_temperature': 'Heat',
                       'thermal.operation.set_dhw_temperature': 'Heat',
                       'thermal.operation.set_occupied_cooling': 'Cool'}
REPORTED_MODE = ('A write of the SystemMode value that the endpoint reports is accepted, sends no '
                 'request and changes nothing; only a different value requests a mode.')
SEQUENCE_WRITE = ('A write of any valid value of the enumeration is accepted and ignored: it sends '
                  'no request, and the declared value stays.')
# Limits of one pump control mode: the attribute exists with the feature of that mode or
# with AUTO, as its conformance states, and not at all without either.
PUMP_LIMITS = {
    'PRSCONST': ['minimum_constant_pressure', 'maximum_constant_pressure'],
    'PRSCOMP': ['minimum_compensated_pressure', 'maximum_compensated_pressure'],
    'SPD': ['minimum_constant_speed', 'maximum_constant_speed'],
    'FLW': ['minimum_constant_flow', 'maximum_constant_flow'],
    'TEMP': ['minimum_constant_temperature', 'maximum_constant_temperature'],
}
PUMP_GATES = {'thermal.nameplate.pump_' + limit: [feature, 'AUTO']
              for feature, limits in PUMP_LIMITS.items() for limit in limits}
# Control mode symbol that sets each feature of the pump.
PUMP_MODES = {'PRSCONST': 'constant_pressure', 'PRSCOMP': 'proportional_pressure',
              'SPD': 'constant_speed', 'FLW': 'constant_flow', 'TEMP': 'constant_temperature',
              'AUTO': 'automatic'}
# Fields of Boost that need a feature, and the field that bounds each one.
BOOST_GATES = {'BoostInfo.TargetPercentage': ('TankPercent', None),
               'BoostInfo.TargetReheat': ('TankPercent', 'BoostInfo.TargetPercentage')}
# Solar Power, Battery Storage, Energy EVSE, Electrical Sensor and the charger phase sensor.
# Literal expectations: cluster, attribute, factor, divisor, minimum, maximum, value when absent.
EPM, EEM, PS, EVSE, DEM = 0x0090, 0x0091, 0x002F, 0x0099, 0x0098
POWER = (EPM, 0x0008, 1000, 1, -(2**62), 2**62, 'null')
VOLTS = (EPM, 0x0004, 1000, 1, -(2**62), 2**62, 'null')
AMPS = (EPM, 0x0005, 1000, 1, -(2**62), 2**62, 'null')
HERTZ = (EPM, 0x000E, 1000, 1, 0, 1000000, 'null')
IMPORTED = (EEM, 0x0001, 5, 18, 0, 2**62, 'null')
EXPORTED = (EEM, 0x0002, 5, 18, 0, 2**62, 'null')
EPOCH = (1, 1, 0, 2**32 - 1, 'null')
ENERGY_QUANTITIES = {
    'pv.ac.aggregate_active_power': (EPM, 0x0008, -1000, 1, -(2**62), 2**62, 'null'),
    'pv.ac.aggregate_voltage': VOLTS,
    'pv.ac.aggregate_current': AMPS, 'pv.ac.frequency': HERTZ, 'pv.energy.generated': EXPORTED,
    'pv.dc.aggregate_power': (EPM, 0x0008, -1000, 1, -(2**62), 2**62, 'null'),
    'pv.dc.aggregate_voltage': VOLTS, 'pv.dc.aggregate_current': AMPS,
    'pv.dc.aggregate_energy': EXPORTED,
    'storage.interface.ac_power': POWER, 'storage.pack.power': POWER,
    'storage.pack.voltage': VOLTS, 'storage.pack.current': AMPS,
    'storage.energy.charged': IMPORTED, 'storage.energy.discharged': EXPORTED,
    'storage.state.soc': (PS, 0x000C, 200, 1, 0, 200, 'null'),
    'storage.state.time_remaining': (PS, 0x000D, 1, 1, 0, 2**32 - 2, 'null'),
    'storage.state.time_to_full': (PS, 0x001B, 1, 1, 0, 2**32 - 2, 'null'),
    'equipment.power.source_order': (PS, 0x0001, 1, 1, 0, 255, 'declared_value'),
    'equipment.power.battery_voltage': (PS, 0x000B, 1000, 1, 0, 2**32 - 2, 'null'),
    'equipment.power.battery_time_remaining': (PS, 0x000D, 1, 1, 0, 2**32 - 2, 'null'),
    'equipment.power.battery_capacity': (PS, 0x0018, 1000, 1, 0, 2**32 - 1, 'attribute_omitted'),
    'equipment.power.battery_time_to_full': (PS, 0x001B, 1, 1, 0, 2**32 - 2, 'null'),
    'equipment.power.battery_charging_current': (PS, 0x001D, 1000, 1, 0, 2**32 - 2, 'null'),
    'evse.ac.active_power': POWER, 'evse.ac.voltage': VOLTS,
    'evse.ac.total_active_power': POWER, 'evse.ac.frequency': HERTZ,
    'evse.energy.lifetime': IMPORTED,
    'evse.limit.configured_current': (EVSE, 0x0005, 1000, 1, 0, 2**63 - 1, 'declared_value'),
    'evse.limit.minimum_charge_current': (EVSE, 0x0006, 1000, 1, 0, 2**63 - 1, 'declared_value'),
    'evse.limit.allocated_current': (EVSE, 0x0007, 1000, 1, 0, 2**63 - 1, 'declared_value'),
    'evse.limit.user_maximum_charge_current': (EVSE, 0x0009, 1000, 1, 0, 2**63 - 1, 'attribute_omitted'),
    'evse.limit.charging_enabled_until': (EVSE, 0x0003) + EPOCH,
    'evse.target.next_start': (EVSE, 0x0023) + EPOCH,
    'evse.target.next_target_time': (EVSE, 0x0024) + EPOCH,
    'evse.target.next_required_energy': (EVSE, 0x0025, 5, 18, 0, 2**63 - 1, 'null'),
    'evse.target.next_state_of_charge': (EVSE, 0x0026, 100, 1, 0, 100, 'null'),
    'evse.session.duration': (EVSE, 0x0041, 1, 1, 0, 2**32 - 1, 'null'),
    'evse.energy.session': (EVSE, 0x0042, 5, 18, 0, 2**63 - 1, 'null'),
    'evse.vehicle.approximate_efficiency': (EVSE, 0x0027, 3600000, 1, 0, 65534, 'null'),
    'infrastructure.power.pcc': POWER, 'infrastructure.ac.frequency': HERTZ,
    'infrastructure.energy.import': IMPORTED, 'infrastructure.energy.export': EXPORTED,
    'infrastructure.ac.active_power': POWER, 'infrastructure.ac.voltage': VOLTS,
    'infrastructure.ac.current': AMPS,
}
TIMES = {'evse.limit.charging_enabled_until', 'evse.target.next_start', 'evse.target.next_target_time'}
# Signed facts: the catalog direction and the Matter factor; import is positive in Matter.
UNSTATED = 'quality.reason.direction_unstated'
SIGNED = {
    'pv.ac.aggregate_active_power': ('pv.relation.inverter_array', -1000),
    'storage.interface.ac_power': ('storage.relation.interface_supply', 1000),
    'storage.pack.power': ('storage.relation.interface_supply', 1000),
    'storage.pack.current': ('storage.relation.interface_supply', 1000),
    'evse.ac.active_power': ('evse.relation.connector_supply', 1000),
    'evse.ac.total_active_power': ('evse.relation.connector_supply', 1000),
    'infrastructure.power.pcc': ('infrastructure.relation.grid_connection_feeder', 1000),
    'infrastructure.ac.active_power': ('infrastructure.relation.grid_connection_feeder', 1000),
}


def sign_rule(ident):
    return {'reference': 'import_positive', 'sign_reference': SIGNED[ident][0],
            'unstated_reason': UNSTATED, 'source_sign_not_stated': 'null'}
ENERGY_CODES = {
    'storage.status.charge_level': (PS, 0x000E, 'declared_value', '', {
        'ok': 0, 'warning': 1, 'critical': 2}),
    'storage.status.faults': (PS, 0x0012, 'declared_value', '', {
        'unspecified': 0, 'over_temperature': 1, 'under_temperature': 2}),
    'storage.status.charge_faults': (PS, 0x001E, 'declared_value', '', {
        'unspecified': 0, 'ambient_too_hot': 1, 'ambient_too_cold': 2, 'battery_too_hot': 3,
        'battery_too_cold': 4, 'battery_absent': 5, 'battery_over_voltage': 6,
        'battery_under_voltage': 7, 'charger_over_voltage': 8, 'charger_under_voltage': 9,
        'safety_timeout': 10}),
    'equipment.power.source_status': (PS, 0x0000, 'declared_value', '', {
        'unspecified': 0, 'active': 1, 'standby': 2, 'unavailable': 3}),
    'equipment.power.wired_current_type': (PS, 0x0005, 'declared_value', '', {'ac': 0, 'dc': 1}),
    'equipment.power.battery_replaceability': (PS, 0x0010, 'declared_value', '', {
        'unspecified': 0, 'not_replaceable': 1, 'user_replaceable': 2, 'factory_replaceable': 3}),
    'equipment.power.battery_charge_state': (PS, 0x001A, 'declared_value', '', {
        'unknown': 0, 'charging': 1, 'full': 2, 'not_charging': 3}),
    'evse.status.state': (EVSE, 0x0000, 'null', 'evse.status.state.', {
        'not_plugged_in': 0, 'plugged_in_no_demand': 1, 'plugged_in_demand': 2,
        'plugged_in_charging': 3, 'session_ending': 5, 'fault': 6}),
    'evse.status.supply': (EVSE, 0x0001, 'declared_value', 'evse.status.supply.', {
        'disabled': 0, 'charging_enabled': 1, 'disabled_error': 3, 'disabled_diagnostics': 4,
        'enabled': 1, 'discharging_enabled': 0}),
    'evse.status.fault_cause': (EVSE, 0x0002, 'declared_value', 'evse.status.fault_cause.', {
        'no_error': 0, 'meter_failure': 1, 'over_voltage': 2, 'under_voltage': 3, 'over_current': 4,
        'contact_wet_failure': 5, 'contact_dry_failure': 6, 'ground_fault': 7, 'power_loss': 8,
        'power_quality': 9, 'pilot_short_circuit': 10, 'emergency_stop': 11, 'ev_disconnected': 12,
        'wrong_power_supply': 13, 'live_neutral_swap': 14, 'over_temperature': 15, 'other': 255}),
}
LIST_CODES = {'storage.status.faults': 8, 'storage.status.charge_faults': 16}
ENERGY_BOOLEANS = {
    'storage.status.replacement_needed': (PS, 0x000F, 'declared_value'),
    'equipment.power.battery_functional_while_charging': (PS, 0x001C, 'declared_value')}
# Texts: cluster, attribute, greatest size in bytes, value when absent.
ENERGY_TEXTS = {'equipment.power.source_description': (PS, 0x0002, 60, 'declared_value')}
# Published accuracy elements: the field of one Accuracy entry each one fills.
ACCURACY_SUBJECTS = {'pv': 'pv.dimension.inverter', 'storage': 'storage.dimension.pack',
                     'evse': 'evse.dimension.meter', 'infrastructure': 'infrastructure.dimension.meter'}
ACCURACY_LIMITS = {'measured_minimum': 'MinMeasuredValue', 'measured_maximum': 'MaxMeasuredValue',
                   'range_minimum': 'AccuracyRanges.RangeMin', 'range_maximum': 'AccuracyRanges.RangeMax'}
ACCURACY = {}
for _pack in ACCURACY_SUBJECTS:
    ACCURACY[_pack + '.accuracy.measured'] = ('Accuracy.Measured', None, 1, 0, 1)
    ACCURACY[_pack + '.accuracy.ratio_maximum'] = (
        'Accuracy.AccuracyRanges.PercentMax', None, 10000, 0, 10000)
    for _type in ('active_current', 'active_power'):
        for _name, _field in ACCURACY_LIMITS.items():
            ACCURACY['%s.accuracy.%s_%s' % (_pack, _name, _type)] = (
                'Accuracy.' + _field, _type, 1000, -(2**62), 2**62)
MEASUREMENT_TYPES = {'active_power': 5, 'voltage': 1, 'active_current': 2, 'frequency': 11}
# Relations that lead from the resource of an endpoint to the subject of a fact.
RELATED = {'pv.energy.generated': ['pv.relation.system_inverter'],
           'storage.interface.ac_power': ['storage.relation.pack_interface'],
           'evse.energy.lifetime': ['evse.relation.evse_meter'],
           'evse.status.state': ['evse.relation.evse_connector'],
           'evse.limit.minimum_charge_current': ['evse.relation.evse_connector'],
           'evse.limit.allocated_current': ['evse.relation.evse_connector'],
           'evse.session.duration': ['evse.relation.evse_connector', 'evse.relation.connector_session'],
           'evse.energy.session': ['evse.relation.evse_connector', 'evse.relation.connector_session'],
           'infrastructure.energy.import': ['infrastructure.relation.grid_connection_meter'],
           'infrastructure.energy.export': ['infrastructure.relation.grid_connection_meter']}
RELATED.update((ident, ['evse.relation.evse_meter' if ident.startswith('evse.') else
                        'infrastructure.relation.grid_connection_meter'])
               for ident in ACCURACY if ident.startswith(('evse.', 'infrastructure.')))
ENERGY_FACTS = (set(ENERGY_QUANTITIES) | set(ENERGY_CODES) | set(ENERGY_BOOLEANS)
                | set(ENERGY_TEXTS) | set(ACCURACY))
# operation: attribute, argument, routes as command or None for a write, feature and parameters.
ENERGY_OPERATIONS = {
    'evse.operation.set_supply': (0x0001, 'evse.status.supply', [
        ('Disable', 1, None, 'evse.status.supply.disabled', {}),
        ('EnableCharging', 2, None, 'evse.status.supply.charging_enabled', {
            'ChargingEnabledUntil': 'evse.limit.charging_enabled_until',
            'MinimumChargeCurrent': 'evse.limit.minimum_charge_current',
            'MaximumChargeCurrent': 'evse.limit.allocated_current'}),
        ('EnableDischarging', 3, 'V2X', 'evse.status.supply.discharging_enabled', {
            'DischargingEnabledUntil': 'evse.limit.discharging_enabled_until',
            'MaximumDischargeCurrent': 'evse.limit.maximum_discharge_current'})]),
    'evse.operation.set_user_maximum_charge_current': (
        0x0009, 'evse.limit.user_maximum_charge_current', [(None, None, None, None, {})]),
    'evse.operation.set_vehicle_efficiency': (
        0x0027, 'evse.vehicle.approximate_efficiency', [(None, None, None, None, {})]),
}
# Events. A sourced field names its catalog fact: an affine field also its factor,
# divisor, offset and bounds, a symbol field the fact row whose codes it repeats.
# A field is (field id, struct member id, name, kind, detail).
_SESSION_ID = (0, None, 'SessionID', 'null', 'evse.session.identifier')
_STATE = (1, None, 'State', 'codes', 'evse.status.state')
_V2X = 'feature V2X is not set'
_NOT_CARRIED = "the catalog event's payload does not carry it"
_TANK = 'feature TankPercent is not set'


def _energy(number, name):
    return (number, None, name, 'affine', ('evse.energy.session', 5, 18, 0, 0, 2**63 - 1))


MATTER_EVENTS = {
    'evse.event.ev_connected': (0x050C, 0x0099, 0x00, 'Energy EVSE', 'EVConnected', [_SESSION_ID]),
    'evse.event.ev_not_detected': (0x050C, 0x0099, 0x01, 'Energy EVSE', 'EVNotDetected', [
        _SESSION_ID, _STATE,
        (2, None, 'SessionDuration', 'affine', ('evse.session.duration', 1, 1, 0, 0, 2**32 - 1)),
        _energy(3, 'SessionEnergyCharged'),
        (4, None, 'SessionEnergyDischarged', 'left_out', _V2X)]),
    'evse.event.energy_transfer_started': (0x050C, 0x0099, 0x02, 'Energy EVSE', 'EnergyTransferStarted', [
        _SESSION_ID, _STATE,
        (2, None, 'MaximumCurrent', 'affine', ('evse.limit.allocated_current', 1000, 1, 0, 0, 2**63 - 1)),
        (3, None, 'MaximumDischargeCurrent', 'left_out', _V2X)]),
    'evse.event.energy_transfer_stopped': (0x050C, 0x0099, 0x03, 'Energy EVSE', 'EnergyTransferStopped', [
        _SESSION_ID, _STATE, (2, None, 'Reason', 'value', 2), _energy(4, 'EnergyTransferred'),
        (5, None, 'EnergyDischarged', 'left_out', _V2X)]),
    'evse.event.fault': (0x050C, 0x0099, 0x04, 'Energy EVSE', 'Fault', [
        _SESSION_ID, _STATE,
        (2, None, 'FaultStatePreviousState', 'codes', 'evse.status.fault_cause'),
        (4, None, 'FaultStateCurrentState', 'codes', 'evse.status.fault_cause')]),
    'energy.event.power_adjust_start': (
        0x050D, 0x0098, 0x00, 'Device Energy Management', 'PowerAdjustStart', []),
    'thermal.event.dhw_boost_started': (0x050F, 0x0094, 0x00, 'Water Heater Management', 'BoostStarted', [
        (0, 0, 'BoostInfo.Duration', 'affine', ('thermal.dhw.boost_duration', 1, 1, 0, 1, 2**32 - 1)),
        (0, 1, 'BoostInfo.OneShot', 'left_out', _NOT_CARRIED),
        (0, 2, 'BoostInfo.EmergencyBoost', 'left_out', _NOT_CARRIED),
        (0, 3, 'BoostInfo.TemporarySetpoint', 'affine',
         ('thermal.dhw.boost_temporary_setpoint', 100, 1, -27315, -27315, 32767)),
        (0, 4, 'BoostInfo.TargetPercentage', 'left_out', _TANK),
        (0, 5, 'BoostInfo.TargetReheat', 'left_out', _TANK)]),
    'thermal.event.dhw_boost_ended': (
        0x050F, 0x0094, 0x01, 'Water Heater Management', 'BoostEnded', []),
}
# Events the target names and does not emit: reason, device type, cluster, event, name,
# what is missing, and each field with its catalog source.
WITHHELD_EVENTS = {
    'evse.event.rfid': ('matter.event_feature_not_set.v1', 0x050C, 0x0099, 0x05, 'RFID',
                        {'feature': 'RFID'}, [('UID', 'evse.session.rfid_token')]),
    'energy.event.power_adjust_end': (
        'matter.event_field_unsourced.v1', 0x050D, 0x0098, 0x01, 'PowerAdjustEnd',
        {'unsourced_fields': ['Duration', 'EnergyUse']},
        [('Cause', 'energy.esa.adjustment_end_cause'), ('Duration', None), ('EnergyUse', None)]),
    'energy.event.paused': ('matter.event_feature_not_set.v1', 0x050D, 0x0098, 0x02, 'Paused',
                            {'feature': 'Pausable'}, []),
    'energy.event.resumed': ('matter.event_feature_not_set.v1', 0x050D, 0x0098, 0x03, 'Resumed',
                             {'feature': 'Pausable'}, [('Cause', 'energy.esa.adjustment_end_cause')]),
}
# Clusters whose event clause has a recorded number; the others are named by title.
EVENT_CLAUSES = {0x0094: '9.5.9 Events', 0x0098: '9.2.10 Events'}
WITHHELD_TEXT = {
    'evse.event.rfid': 'the event needs feature RFID, which is not set, and no octet encoding of the text token is stated',
    'energy.event.power_adjust_end': 'no source states the mandatory fields Duration and EnergyUse, so no event is emitted',
    'energy.event.paused': 'the event needs feature Pausable, which is not set, so no event is emitted',
    'energy.event.resumed': 'the event needs feature Pausable, which is not set, so no event is emitted',
}

ADDED_EVENTS = (
    'evse.event.ev_connected', 'evse.event.ev_not_detected', 'evse.event.energy_transfer_started',
    'evse.event.energy_transfer_stopped', 'energy.event.power_adjust_start', 'energy.event.power_adjust_end',
    'energy.event.paused', 'energy.event.resumed', 'energy.event.heartbeat_lost',
    'energy.event.failsafe_entered', 'thermal.event.dhw_boost_started', 'thermal.event.dhw_boost_ended')
TRANSFORMED = ({'evse.ac.current'} | set(QUANTITIES) | set(CODES) | set(BOOLEANS) | set(OPERATIONS)
               | ENERGY_FACTS | set(ENERGY_OPERATIONS) | set(MATTER_EVENTS))
# The rows whose target names a member of a list entry or of a struct.
FIELDS = {'thermal.mode.dhw_supported': 'SupportedModes.Mode',
          'thermal.energy.electrical_consumed': 'PeriodicEnergyImported.Energy',
          'energy.esa.adjustment_cause': 'PowerAdjustmentCapability.Cause'} | {
              ident: 'PowerAdjustmentCapability.PowerAdjustCapability.' + field
              for ident, field in RANGE_FIELDS.items()}
FIELDS.update((ident, 'CumulativeEnergy%s.Energy' % ('Imported' if spec[1] == 1 else 'Exported'))
              for ident, spec in ENERGY_QUANTITIES.items() if spec[0] == EEM)
FIELDS.update((ident, spec[0]) for ident, spec in ACCURACY.items())
CITED_REASON = 'matter.cited_conversion.v1'
SYSTEM_MODE_SOURCE = ['Matter 1.6.1, Application Cluster Specification, 4.3.11.22 SystemMode Attribute',
                      'Matter 1.6.1, Application Cluster Specification, 4.3.10.20 SystemModeEnum Type']

# Mandatory attributes of the four device types, literal from the conformance of
# the device types and of the features this target sets. Each entry is the
# serving device type, the cluster and the attribute.
IDENTIFY = [(0x0003, 0x0000), (0x0003, 0x0001), (0x0003, 0xFFFC), (0x0003, 0xFFFD)]
GLOBALS = [0xFFFC, 0xFFFD]
MANDATORY = {
    'Thermostat': (0x0301, 7, [(0x0301, c, a) for c, a in IDENTIFY + [
        (0x0004, a) for a in [0x0000] + GLOBALS] + [
        (0x0201, a) for a in [0x0000, 0x0011, 0x0012, 0x0019, 0x001B, 0x001C] + GLOBALS]]),
    'Water Heater': (0x050F, 1, [(0x050F, c, a) for c, a in [
        (0x0201, a) for a in [0x0000, 0x0012, 0x001B, 0x001C] + GLOBALS] + [
        (0x0094, a) for a in [0x0000, 0x0001, 0x0005] + GLOBALS] + [
        (0x009E, a) for a in [0x0000, 0x0001] + GLOBALS]]),
    'Pump': (0x0303, 4, [(0x0303, c, a) for c, a in IDENTIFY + [
        (0x0006, a) for a in [0x0000] + GLOBALS] + [
        (0x0200, a) for a in list(range(0x0000, 0x000D)) + [0x0011, 0x0012, 0x0013, 0x0020] + GLOBALS]]),
    'Heat Pump': (0x0309, 1, [
        (0x0011, 0x002F, a) for a in [0x0000, 0x0001, 0x0002, 0x0005, 0x001F] + GLOBALS] + [
        (0x0011, 0x001D, 0x0004)] + [
        (0x0510, 0x009C, a) for a in GLOBALS] + [
        (0x0510, 0x0090, a) for a in [0x0000, 0x0001, 0x0002, 0x0004, 0x0005, 0x0008] + GLOBALS] + [
        (0x0510, 0x0091, a) for a in [0x0000, 0x0003] + GLOBALS] + [
        (0x050D, 0x0098, a) for a in [0x0000, 0x0001, 0x0002, 0x0003, 0x0004, 0x0005, 0x0007] + GLOBALS] + [
        (0x0302, c, a) for c, a in IDENTIFY] + [
        (0x0302, 0x0402, a) for a in [0x0000, 0x0001, 0x0002] + GLOBALS] + [
        (0x0302, 0x001D, 0x0004)]),
}
# Features the Heat Pump device type requires of its parts, by cluster and feature bit.
REQUIRED_FEATURES = {0x002F: 0, 0x0090: 1, 0x0098: 0}
# Endpoints of each device type: device type, revision, server clusters and parts.
# The server clusters are those of the attributes above, with Descriptor.
ENDPOINTS = {
    'Thermostat': [(0x0301, 7, [0x0003, 0x0004, 0x001D, 0x0201], [])],
    'Water Heater': [(0x050F, 1, [0x001D, 0x0094, 0x009E, 0x0201], [])],
    'Pump': [(0x0303, 4, [0x0003, 0x0006, 0x001D, 0x0200], [])],
    'Heat Pump': [(0x0309, 1, [0x001D], [0x0011, 0x0510, 0x050D, 0x0302]),
                  (0x0011, 1, [0x001D, 0x002F], []),
                  (0x0510, 1, [0x001D, 0x0090, 0x0091, 0x009C], []),
                  (0x050D, 3, [0x001D, 0x0098], []),
                  (0x0302, 3, [0x0003, 0x001D, 0x0402], [])],
}
# Mandatory attributes of Solar Power, Battery Storage, Energy EVSE and Electrical Sensor, and
# their required parts, literal: for each endpoint the device type, its revision, its parts, the
# clusters with their mandatory attributes, and the elements that feed it.
POWER_SOURCE = [0x0000, 0x0001, 0x0002, 0x0005, 0x001F] + GLOBALS
MEASURED = [0x0000, 0x0001, 0x0002, 0x0004, 0x0005, 0x0008] + GLOBALS
BATTERY = [0x0000, 0x0001, 0x0002, 0x000B, 0x000C, 0x000D, 0x000E, 0x000F, 0x0010, 0x0012, 0x0018,
           0x001A, 0x001B, 0x001C, 0x001D, 0x001E, 0x001F] + GLOBALS
MANAGED = [0x0000, 0x0001, 0x0002, 0x0003, 0x0004, 0x0005, 0x0007] + GLOBALS
CHARGER = [0x0000, 0x0001, 0x0002, 0x0003, 0x0005, 0x0006, 0x0007, 0x0023, 0x0024, 0x0025, 0x0026,
           0x0040, 0x0041, 0x0042] + GLOBALS
# What the inverter, the pack or the charger publishes about its own power source.
PUBLISHED_SOURCE = ['equipment.power.' + i for i in (
    'source_status', 'source_order', 'source_description')]
WIRED_TYPE = ['equipment.power.wired_current_type']
PUBLISHED_BATTERY = ['equipment.power.battery_' + i for i in (
    'voltage', 'time_remaining', 'replaceability', 'capacity', 'charge_state', 'time_to_full',
    'functional_while_charging', 'charging_current')]
ESA = [i for i in list(QUANTITIES) + list(CODES) + list(BOOLEANS) if i.startswith('energy.esa.')]


def accuracy_of(pack, *kinds):
    """The accuracy elements of a pack, or those of a sensor that has only these types."""
    return [ident for ident, spec in ACCURACY.items() if ident.startswith(pack + '.')
            and (not kinds or spec[1] is None or spec[1] in kinds)]


ENERGY_DEVICES = {
    'Solar Power': (0x0017, 1, [
        (0x0017, 1, [0x0011, 0x0510, 0x0510], {}, []),
        (0x0011, 1, [], {PS: POWER_SOURCE}, PUBLISHED_SOURCE + WIRED_TYPE),
        (0x0510, 1, [], {EPM: MEASURED, EEM: [0x0000, 0x0002] + GLOBALS, 0x009C: GLOBALS},
         ['pv.ac.aggregate_active_power', 'pv.ac.aggregate_voltage', 'pv.ac.aggregate_current',
          'pv.ac.frequency', 'pv.energy.generated'] + accuracy_of('pv')),
        (0x0510, 1, [], {EPM: MEASURED, EEM: [0x0000, 0x0002] + GLOBALS, 0x009C: GLOBALS},
         ['pv.dc.aggregate_power', 'pv.dc.aggregate_voltage', 'pv.dc.aggregate_current',
          'pv.dc.aggregate_energy'])]),
    'Battery Storage': (0x0018, 2, [
        (0x0018, 2, [0x0011, 0x0011, 0x0510, 0x0510, 0x050D], {}, []),
        (0x0011, 1, [], {PS: POWER_SOURCE}, WIRED_TYPE),
        (0x0011, 1, [], {PS: BATTERY}, [
            'storage.state.soc', 'storage.status.charge_level', 'storage.status.replacement_needed',
            'storage.status.faults', 'storage.status.charge_faults', 'storage.state.time_remaining',
            'storage.state.time_to_full']
         + PUBLISHED_SOURCE + PUBLISHED_BATTERY),
        (0x0510, 1, [], {EPM: MEASURED, EEM: [0x0000, 0x0002] + GLOBALS, 0x009C: GLOBALS},
         ['storage.interface.ac_power']),
        (0x0510, 1, [], {EPM: MEASURED, EEM: [0x0000, 0x0001, 0x0002] + GLOBALS, 0x009C: GLOBALS},
         ['storage.pack.power', 'storage.pack.voltage', 'storage.pack.current',
          'storage.energy.charged', 'storage.energy.discharged'] + accuracy_of('storage')),
        (0x050D, 3, [], {DEM: MANAGED}, ESA)]),
    'Energy EVSE': (0x050C, 2, [
        (0x050C, 2, [0x0011, 0x0510, 0x050D], {EVSE: CHARGER, 0x009D: [0x0000, 0x0001] + GLOBALS},
         [i for i, spec in {**ENERGY_QUANTITIES, **ENERGY_CODES}.items() if spec[0] == EVSE]),
        (0x0011, 1, [], {PS: POWER_SOURCE}, PUBLISHED_SOURCE + WIRED_TYPE),
        (0x0510, 1, [], {EPM: [0x0000, 0x0001, 0x0002, 0x0008] + GLOBALS,
                         EEM: [0x0000, 0x0001] + GLOBALS, 0x009C: GLOBALS},
         ['evse.ac.total_active_power', 'evse.ac.frequency', 'evse.energy.lifetime']
         + accuracy_of('evse', 'active_power', 'frequency')),
        (0x050D, 3, [], {DEM: MANAGED + [0x0006]}, ESA)]),
    'Electrical Sensor': (0x0510, 1, [
        (0x0510, 1, [], {EPM: [0x0000, 0x0001, 0x0002, 0x0008] + GLOBALS,
                         EEM: [0x0000, 0x0001, 0x0002] + GLOBALS, 0x009C: GLOBALS},
         ['infrastructure.power.pcc', 'infrastructure.ac.frequency', 'infrastructure.energy.import',
          'infrastructure.energy.export']
         + accuracy_of('infrastructure', 'active_power', 'frequency')),
        (0x0510, 1, [], {EPM: [0x0000, 0x0001, 0x0002, 0x0008] + GLOBALS, 0x009C: GLOBALS},
         ['infrastructure.ac.active_power', 'infrastructure.ac.voltage',
          'infrastructure.ac.current'] + accuracy_of('infrastructure'))]),
}
# Feature bits each device type requires of an endpoint: endpoint, cluster, bits.
ENERGY_FEATURES = {
    'Solar Power': [(1, PS, 1), (2, EPM, 2), (2, EEM, 2), (3, EPM, 1), (3, EEM, 2)],
    'Battery Storage': [(1, PS, 1), (2, PS, 2), (3, EPM, 2), (3, EEM, 2), (4, EPM, 1), (4, EEM, 2),
                        (5, DEM, 1)],
    'Energy EVSE': [(0, EVSE, 1), (2, EPM, 2), (3, DEM, 2)],
    'Electrical Sensor': [(0, EPM, 2), (1, EPM, 2)],
}
# Current type of the elements beside each PowerMode: 1 is direct, 2 is alternating current.
DC_ELEMENTS = {'pv.dc.aggregate_power', 'pv.dc.aggregate_voltage', 'pv.dc.aggregate_current',
               'storage.pack.power', 'storage.pack.voltage', 'storage.pack.current'}
AC_ELEMENTS = {'pv.ac.aggregate_active_power', 'pv.ac.aggregate_voltage', 'pv.ac.aggregate_current',
               'pv.ac.frequency', 'storage.interface.ac_power', 'evse.ac.active_power',
               'evse.ac.voltage', 'evse.ac.current', 'evse.ac.total_active_power',
               'evse.ac.frequency', 'infrastructure.power.pcc', 'infrastructure.ac.frequency',
               'infrastructure.ac.active_power', 'infrastructure.ac.voltage',
               'infrastructure.ac.current'}
PILOT_ELEMENTS = (['evse.ac.active_power', 'evse.ac.voltage', 'evse.ac.current']
                  + accuracy_of('evse'))
PILOT_MANDATORY = {EPM: [0x0000, 0x0001, 0x0002, 0x0008] + GLOBALS, 0x009C: GLOBALS}
# Mandatory Descriptor attributes, and the global lists of every cluster.
DESCRIPTOR = {0x0000: 'DeviceTypeList', 0x0001: 'ServerList', 0x0002: 'ClientList',
              0x0003: 'PartsList', 0xFFFC: 'FeatureMap', 0xFFFD: 'ClusterRevision'}
GLOBAL_LISTS = {0xFFF8: 'GeneratedCommandList', 0xFFF9: 'AcceptedCommandList',
                0xFFFB: 'AttributeList'}
# Clauses of Matter 1.6.1, literal from the published specifications. Every protocol
# declaration names the specification, its version, the clause and the clause title.
SOURCE = re.compile(r'Matter 1\.6\.1, (?:(?:Core|Application Cluster|Device Library) Specification'
                    r'|Standard Namespaces), \d+(?:\.\d+)* [A-Z]\w.*')
# A clause whose number is not recorded is named by its cluster or device type and its title.
TITLED = re.compile(r'Matter 1\.6\.1, (?:Core|Application Cluster|Device Library) Specification, '
                    r'[A-Z][\w ]+ (?:Cluster|Device Type): [A-Z]\w.*')
APP, CORE, LIBRARY = ('Matter 1.6.1, %s Specification, ' % name
                      for name in ('Application Cluster', 'Core', 'Device Library'))
# cluster: name, specification, cluster ID, revision, features, attributes, commands.
CLUSTERS = {
    0x0003: ('Identify', APP, '1.2.3', '1.2.1', None, '1.2.5', None),
    0x0004: ('Groups', APP, '1.3.3', '1.3.1', '1.3.4', '1.3.6', '1.3.7'),
    0x0006: ('On/Off', APP, '1.5.3', '1.5.1', '1.5.4', '1.5.6', '1.5.7'),
    0x001D: ('Descriptor', CORE, '9.5.3', '9.5.1', '9.5.4', '9.5.6', None),
    0x002F: ('Power Source', CORE, '11.7.3', '11.7.1', '11.7.4', '11.7.7', None),
    0x0090: ('Electrical Power Measurement', APP, '2.13.3', '2.13.1', '2.13.4', '2.13.6', None),
    0x0091: ('Electrical Energy Measurement', APP, '2.12.3', '2.12.1', '2.12.4', '2.12.6', None),
    0x0094: ('Water Heater Management', APP, '9.5.3', '9.5.1', '9.5.4', '9.5.7', '9.5.8'),
    0x0098: ('Device Energy Management', APP, '9.2.3', '9.2.1', '9.2.4', '9.2.8', '9.2.9'),
    0x0099: ('Energy EVSE', APP, None, None, None, None, None),
    0x009C: ('Power Topology', CORE, '11.8.3', '11.8.1', '11.8.4', '11.8.5', None),
    0x009D: ('Energy EVSE Mode', APP, None, None, None, None, None),
    0x009E: ('Water Heater Mode', APP, '9.6.3', '9.6.1', '9.6.4', '9.6.6', '1.10.7'),
    0x0200: ('Pump Configuration and Control', APP, '4.2.3', '4.2.1', '4.2.4', '4.2.7', None),
    0x0201: ('Thermostat', APP, '4.3.3', '4.3.1', '4.3.4', '4.3.11', '4.3.12'),
    0x0402: ('Temperature Measurement', APP, '2.3.3', '2.3.1', None, '2.3.4', None),
}
# device type: name, classification, revision and conformance clauses.
REQUIREMENTS = 'Cluster Requirements'
PART_REQUIREMENTS = ['Device Type Requirements', 'Element Requirements on Component Device Types']
DEVICE_CLAUSES = {
    0x0011: ('Power Source', '2.2.2', '2.2.1', ['2.2.3 ' + REQUIREMENTS]),
    0x0017: ('Solar Power', None, None, [REQUIREMENTS] + PART_REQUIREMENTS),
    0x0018: ('Battery Storage', None, None, [REQUIREMENTS] + PART_REQUIREMENTS),
    0x0301: ('Thermostat', '9.1.2', '9.1.1', ['9.1.5 ' + REQUIREMENTS]),
    0x0302: ('Temperature Sensor', '7.4.2', '7.4.1', ['7.4.4 ' + REQUIREMENTS]),
    0x0303: ('Pump', '5.5.2', '5.5.1', ['5.5.5 ' + REQUIREMENTS]),
    0x0309: ('Heat Pump', '14.5.3', '14.5.2', [
        '14.5.5 ' + REQUIREMENTS, '14.5.6 Device Type Requirements',
        '14.5.6.1 Cluster Requirements on Component Device Types',
        '14.5.6.2 Element Requirements on Component Device Types',
        '14.5.6.3 Semantic Tag Requirements on Component Device Types']),
    0x050C: ('Energy EVSE', None, None, [REQUIREMENTS, 'Element Requirements'] + PART_REQUIREMENTS),
    0x050D: ('Device Energy Management', '2.7.2', '2.7.1', ['2.7.4 ' + REQUIREMENTS]),
    0x050F: ('Water Heater', '14.2.3', '14.2.2', [
        '14.2.5 ' + REQUIREMENTS, '14.2.6 Element Requirements']),
    0x0510: ('Electrical Sensor', '2.6.2', '2.6.1', ['2.6.3 ' + REQUIREMENTS]),
}
# Clause of each mapped or declared attribute, below the attribute clause of its cluster.
# Water Heater Mode takes its attributes from the Mode Base cluster.
ATTRIBUTE_CLAUSES = {
    0x0003: ('1.2.5', {0: '1 IdentifyTime', 1: '2 IdentifyType'}),
    0x0004: ('1.3.6', {0: '1 NameSupport'}),
    0x0006: ('1.5.6', {0: '2 OnOff'}),
    0x001D: ('9.5.6', {4: '5 TagList'}),
    0x002F: ('11.7.7', {0: '1 Status', 1: '2 Order', 2: '3 Description', 5: '6 WiredCurrentType',
                        11: '12 BatVoltage', 12: '13 BatPercentRemaining', 13: '14 BatTimeRemaining',
                        14: '15 BatChargeLevel', 15: '16 BatReplacementNeeded',
                        16: '17 BatReplaceability', 18: '19 ActiveBatFaults', 24: '25 BatCapacity',
                        26: '27 BatChargeState', 27: '28 BatTimeToFullCharge',
                        28: '29 BatFunctionalWhileCharging', 29: '30 BatChargingCurrent',
                        30: '31 ActiveBatChargeFaults', 31: '32 EndpointList'}),
    0x0090: ('2.13.6', {0: '1 PowerMode', 1: '2 NumberOfMeasurementTypes', 2: '3 Accuracy',
                        4: '5 Voltage', 5: '6 ActiveCurrent', 8: '9 ActivePower'}),
    0x0091: ('2.12.6', {0: '1 Accuracy', 3: '4 PeriodicEnergyImported'}),
    0x0094: ('9.5.7', {0: '1 HeaterTypes', 1: '2 HeatDemand', 5: '6 BoostState'}),
    0x0098: ('9.2.8', {0: '1 ESAType', 1: '2 ESACanGenerate', 2: '3 ESAState', 3: '4 AbsMinPower',
                       4: '5 AbsMaxPower', 5: '6 PowerAdjustmentCapability', 7: '8 OptOutState'}),
    0x009D: ('1.10.6', {0: '1 SupportedModes', 1: '2 CurrentMode'}),
    0x009E: ('1.10.6', {0: '1 SupportedModes', 1: '2 CurrentMode'}),
    0x0200: ('4.2.7', {0: '1 MaxPressure', 1: '2 MaxSpeed', 2: '3 MaxFlow', 3: '4 MinConstPressure',
                       4: '5 MaxConstPressure', 5: '6 MinCompPressure', 6: '7 MaxCompPressure',
                       7: '8 MinConstSpeed', 8: '9 MaxConstSpeed', 9: '10 MinConstFlow',
                       10: '11 MaxConstFlow', 11: '12 MinConstTemp', 12: '13 MaxConstTemp',
                       17: '15 EffectiveOperationMode', 18: '16 EffectiveControlMode',
                       19: '17 Capacity', 32: '22 OperationMode'}),
    0x0201: ('4.3.11', {0: '2 LocalTemperature', 3: '5 AbsMinHeatSetpointLimit',
                        4: '6 AbsMaxHeatSetpointLimit', 5: '7 AbsMinCoolSetpointLimit',
                        6: '8 AbsMaxCoolSetpointLimit', 17: '11 OccupiedCoolingSetpoint',
                        18: '12 OccupiedHeatingSetpoint', 21: '15 MinHeatSetpointLimit',
                        22: '16 MaxHeatSetpointLimit', 23: '17 MinCoolSetpointLimit',
                        24: '18 MaxCoolSetpointLimit', 25: '19 MinSetpointDeadBand', 27: '21 ControlSequenceOfOperation',
                        28: '22 SystemMode'}),
    0x0402: ('2.3.4', {0: '1 MeasuredValue', 1: '2 MinMeasuredValue', 2: '3 MaxMeasuredValue'}),
}
ATTRIBUTE_TITLES = {
    0x0090: {0x0E: 'Frequency'},
    0x0091: {0x01: 'CumulativeEnergyImported', 0x02: 'CumulativeEnergyExported'},
    0x0098: {0x06: 'Forecast'},
    0x0099: {0x00: 'State', 0x01: 'SupplyState', 0x02: 'FaultState', 0x03: 'ChargingEnabledUntil',
             0x05: 'CircuitCapacity', 0x06: 'MinimumChargeCurrent', 0x07: 'MaximumChargeCurrent',
             0x27: 'ApproximateEVEfficiency',
             0x09: 'UserMaximumChargeCurrent', 0x23: 'NextChargeStartTime',
             0x24: 'NextChargeTargetTime', 0x25: 'NextChargeRequiredEnergy',
             0x26: 'NextChargeTargetSoC', 0x40: 'SessionID', 0x41: 'SessionDuration',
             0x42: 'SessionEnergyCharged'},
}
FIELD_CLAUSES = {'SupportedModes.Label': '1.10.5.2.1 Label Field',
                 'SupportedModes.ModeTags': '1.10.5.2.3 ModeTags Field'}
COMMAND_CLAUSES = {'SetpointRaiseLower': '4.3.12.1', 'Off': '1.5.7.1', 'On': '1.5.7.2',
                   'Toggle': '1.5.7.3', 'Boost': '9.5.8.1', 'CancelBoost': '9.5.8.2',
                   'ChangeToMode': '1.10.7.1', 'PowerAdjustRequest': '9.2.9.1',
                   'CancelPowerAdjustRequest': '9.2.9.2'}
COMPOSITION_CLAUSES = {
    0x0000: '9.5.6.1 DeviceTypeList Attribute', 0x0001: '9.5.6.2 ServerList Attribute',
    0x0002: '9.5.6.3 ClientList Attribute', 0x0003: '9.5.6.4 PartsList Attribute',
    0xFFFC: '9.5.4.1 TagList Feature', 0xFFFD: '9.5.1 Revision History',
    0xFFF8: '7.13.5 GeneratedCommandList Attribute',
    0xFFF9: '7.13.4 AcceptedCommandList Attribute', 0xFFFB: '7.13.3 AttributeList Attribute'}
# Step and range of each mapped pump quantity, in the unit of the specification.
PUMP_SCALES = {
    PRESSURE: ('0.1 kPa', '-3276.7 to 3276.7 kPa'), SPEED: ('1 rpm', '0 to 65534 rpm'),
    FLOW: ('0.1 cubic metre per hour', '0 to 6553.4 cubic metre per hour'),
    CENTI_CELSIUS: ('0.01 degree Celsius', '-273.15 to 327.67 degree Celsius'),
    (20000, 1, 0, 0, 32767): ('0.005 percent', '0 to 163.835 percent')}


def titled(cluster, title):
    return '%s%s Cluster: %s' % (CLUSTERS[cluster][1], CLUSTERS[cluster][0], title)


def attribute_clause(cluster, attribute):
    if attribute in ATTRIBUTE_TITLES.get(cluster, {}):
        return titled(cluster, ATTRIBUTE_TITLES[cluster][attribute] + ' Attribute')
    require(attribute in ATTRIBUTE_CLAUSES.get(cluster, ('', {}))[1], 'an attribute with a clause')
    base, attributes = ATTRIBUTE_CLAUSES[cluster]
    return '%s%s.%s Attribute' % (CLUSTERS[cluster][1], base, attributes[attribute])


def feature_clause(cluster):
    _, specification, ident, _, features, _, _ = CLUSTERS[cluster]
    if ident is None:
        return titled(cluster, 'Features')
    # A cluster without a Features clause has the feature map the Core Specification gives it.
    return specification + features + ' Features' if features else CORE + '7.13.2 FeatureMap Attribute'


def revision_clause(cluster):
    if CLUSTERS[cluster][3] is None:
        return titled(cluster, 'Revision History')
    return CLUSTERS[cluster][1] + CLUSTERS[cluster][3] + ' Revision History'


def expected_evidence():
    clusters = []
    for ident, (name, spec, cluster, revision, _, attributes, commands) in CLUSTERS.items():
        if cluster is None:
            clusters.append({'cluster_id': ident, 'name': name} | {
                key: titled(ident, title) for key, title in [
                    ('identifier', 'Cluster ID'), ('revision', 'Revision History'),
                    ('features', 'Features')]} | {
                'attributes': [titled(ident, 'Attributes')] + (
                    [APP + '1.10.6 Attributes'] if ident == 0x009D else []),
                'commands': titled(ident, 'Commands')})
            continue
        entry = {'cluster_id': ident, 'name': name, 'identifier': spec + cluster + ' Cluster ID',
                 'revision': spec + revision + ' Revision History',
                 'features': feature_clause(ident), 'attributes': [spec + attributes + ' Attributes']}
        if ident == 0x009E:
            entry['attributes'].append(APP + '1.10.6 Attributes')
        if commands:
            entry['commands'] = spec + commands + ' Commands'
        clusters.append(entry)
    pump = sorted((spec[2], spec[4:]) for spec in QUANTITIES.values() if spec[1] == 0x0200)

    def library(name, clause, title):
        return LIBRARY + (clause + ' ' if clause else name + ' Device Type: ') + title
    return {
        'device_types': [{'device_type_id': ident, 'name': name,
                          'identifier': library(name, clause, 'Classification'),
                          'revision': library(name, revision, 'Revision History'),
                          'conformance': [LIBRARY + title if clause else library(name, None, title)
                                          for title in conformance]}
                         for ident, (name, clause, revision, conformance) in DEVICE_CLAUSES.items()],
        'clusters': clusters, 'global_elements': CORE + '7.13 Global Elements',
        'scales': [{'attribute': ATTRIBUTE_CLAUSES[0x0200][1][attribute].split()[1],
                    'attribute_id': attribute, 'step': PUMP_SCALES[scale][0],
                    'range': PUMP_SCALES[scale][1], 'source': attribute_clause(0x0200, attribute)}
                   for attribute, scale in pump]}


# Optional attributes that stay unmapped, with the element whose row says so.
OPTIONAL_UNMAPPED = {
    'OutdoorTemperature': 'thermal.measurement.outdoor_air_temperature',
    'Occupancy': 'thermal.status.occupancy',
    'LocalTemperatureCalibration': 'thermal.calibration.temperature_offset',
    'UnoccupiedCoolingSetpoint': 'thermal.setpoint.unoccupied_cooling',
    'UnoccupiedHeatingSetpoint': 'thermal.setpoint.unoccupied_heating',
    'RemoteSensing': 'thermal.configuration.remote_sensing',
    'ThermostatRunningMode': 'thermal.action.zone_state',
    'TemperatureSetpointHold': 'thermal.hold.state',
    'TemperatureSetpointHoldDuration': 'thermal.hold.duration',
    'ThermostatRunningState': 'thermal.status.zone_running_state',
    'SetpointChangeSource': 'thermal.setpoint.change_source',
    'SetpointChangeAmount': 'thermal.setpoint.change_amount',
    'SetpointChangeSourceTimestamp': 'thermal.setpoint.change_time',
    'EmergencyHeatDelta': 'thermal.configuration.emergency_heat_delta',
    'ACType': 'thermal.configuration.ac_type',
    'ACRefrigerantType': 'thermal.configuration.refrigerant_type',
    'ACCompressorType': 'thermal.configuration.compressor_type',
    'ACLouverPosition': 'thermal.measurement.louver_position',
    'ACCoilTemperature': 'thermal.measurement.coil_temperature',
    'ACCapacity': 'thermal.nameplate.cooling_capacity',
    'ACErrorCode': 'thermal.status.terminal_unit_errors',
    'PresetTypes': 'thermal.preset.supported_scenarios',
    'NumberOfPresets': 'thermal.preset.maximum_count',
    'ActivePresetHandle': 'thermal.preset.active_handle',
    'ScheduleTypes': 'thermal.program.supported_types',
    'NumberOfSchedules': 'thermal.program.maximum_count',
    'ActiveScheduleHandle': 'thermal.program.active_handle',
    'SetpointHoldExpiryTimestamp': 'thermal.hold.expiry',
    'MaxThermostatSuggestions': 'thermal.suggestion.maximum_count',
    'TankVolume': 'thermal.nameplate.store_volume',
    'EstimatedHeatRequired': 'thermal.dhw.estimated_heat_required',
    'TankPercentage': 'thermal.dhw.charge_ratio',
    'PumpStatus': 'thermal.status.pump',
    'Speed': 'thermal.measurement.pump_speed',
    'LifetimeRunningHours': 'thermal.measurement.pump_running_time',
    'Power': 'thermal.measurement.pump_power',
    'LifetimeEnergyConsumed': 'thermal.energy.pump_consumed',
    'ControlMode': 'thermal.mode.pump_control',
}


def load(path):
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError('duplicate JSON key')
            result[key] = value
        return result
    return json.loads(path.read_text(), object_pairs_hook=unique)


def require(condition, label):
    if not condition:
        raise ValueError(label)


def pack_ref(ref):
    # Catalog refs carry an owner; roster refs keep the pack-index shape.
    return {'pack': ref['owner']['pack'], 'id': ref['id'], 'version': ref['version']}


def identity(ref):
    return ref['pack']['id'], ref['pack']['version'], ref['id'], ref['version']


@lru_cache(maxsize=None)
def items():
    # The catalog does not change during a run, so it is parsed once.
    result = [(element, element['element_kind'])
              for element in load(CATALOG)['elements']
              if element['ref']['owner']['kind'] == 'pack'
              and element['element_kind'] in KINDS]
    return tuple(sorted(result, key=lambda pair: identity(pack_ref(pair[0]['ref']))))


@lru_cache(maxsize=None)
def catalog_attributes():
    return {element['ref']['id']: element['attributes'] for element in load(CATALOG)['elements']}


def packs():
    return {ref['pack']['id'].removeprefix('helianthus.pack.'): ref['pack']['version']
            for ref in (pack_ref(element['ref']) for element, _ in items())}


def positive(document):
    return next(row for row in document['rows'] if row['ref'] == POSITIVE_REF)


def phase_relation():
    # The catalog relation whose far endpoint is the positive row's phase key.
    matches = [element for element, kind in items() if kind == 'relation'
               and element['ref']['owner']['pack'] == POSITIVE_REF['pack']
               and element['attributes']['endpoint_dimensions']['to']['id']
               == VALUE['emission']['required_dimension']]
    require(len(matches) == 1, 'one phase association relation')
    return pack_ref(matches[0]['ref'])


def rule(element, kind):
    if kind == 'service':
        return SERVICE
    if kind == 'relation':
        attributes = element['attributes']
        electrical = (attributes['core_type'] == 'measures' or
                      (attributes['core_type'] == 'supplies' and
                       attributes.get('medium') == 'electrical'))
        return TOPOLOGY if electrical else NOT_ADOPTED
    ident = element['ref']['id']
    if ident in WITHHELD_EVENTS:
        return 'withheld', WITHHELD_EVENTS[ident][0], 'policy', WITHHELD_TEXT[ident]
    return UNMAPPED


def element_step(ident):
    return {'element': ident}


def while_any(value, *conditions):
    return {'value': value, 'while_any': [{'element': e, 'is': i} for e, i in conditions]}


# The rules of each attribute, literal: device type, endpoint, cluster and attribute.
ATTRIBUTE_RULES = {
    ('Battery Storage', 2, 0x002F, 0x0012): ('design', [
        element_step('storage.status.faults'),
        while_any([0], ('storage.status.protection', 'storage.status.protection.active'),
                  ('storage.status.alarm', 'storage.status.alarm.present')),
        {'value': []}]),
    ('Battery Storage', 2, 0x002F, 0x001E): ('design', [
        element_step('storage.status.charge_faults'), {'value': []}]),
    ('Battery Storage', 2, 0x002F, 0x000E): ('design', [
        element_step('storage.status.charge_level'), {'value': 0}]),
    ('Battery Storage', 2, 0x002F, 0x000F): ('design', [
        element_step('storage.status.replacement_needed'), {'value': False}]),
    ('Energy EVSE', 0, 0x0099, 0x0001): ('design', [
        element_step('evse.status.supply'),
        while_any(0, ('evse.limit.allocated_current', 0)), {'value': 1}]),
    ('Energy EVSE', 0, 0x0099, 0x0002): ('design', [
        element_step('evse.status.fault_cause'),
        while_any(255, ('evse.status.fault', 'evse.status.fault.present'),
                  ('evse.status.state', 'evse.status.state.fault')),
        {'value': 0}]),
    ('Energy EVSE', 0, 0x0099, 0x0005): ('design', [
        element_step('evse.limit.configured_current'), {'value': 0}]),
    ('Energy EVSE', 0, 0x0099, 0x0006): ('clause', [
        element_step('evse.limit.minimum_charge_current'), {'value': 6000}]),
    ('Energy EVSE', 0, 0x0099, 0x0007): ('design', [
        element_step('evse.limit.allocated_current'),
        element_step('evse.limit.configured_current'), {'value': 0}]),
    ('Water Heater', None, 0x0094, 0x0000): ('design', [
        element_step('thermal.dhw.heater_types'), {'value': 16}]),
    ('Water Heater', None, 0x0094, 0x0001): ('design', [
        element_step('thermal.dhw.heat_demand'), {'value': 0}]),
    ('Water Heater', None, 0x0094, 0x0005): ('design', [
        element_step('thermal.dhw.boost_state'), {'value': 0}]),
}
MANAGED_VALUES = ['energy.esa.' + name for name in (
    'type', 'can_generate', 'state', 'minimum_power', 'maximum_power', 'opt_out')]
# Device Energy Management parts: the subject of their sentence and their clause.
MANAGED_PARTS = {
    ('Heat Pump', 3): ('a heat pump', '14.5.6 Device Type Requirements'),
    ('Battery Storage', 5): ('a battery storage device',
                             'Battery Storage Device Type: Device Type Requirements'),
    ('Energy EVSE', 3): ('a charger', 'Energy EVSE Device Type: Device Type Requirements'),
}
PART_MEMBERS = ('when', 'requires', 'basis', 'declared', 'source')
FLOW_PART = ('Heat Pump', 4)


def check_model(d):
    require(d['contract'] == 'helianthus.gateway.matter-projection/v1', 'contract')
    require(d['status'] == 'adoption_projection_contract_pre_1_0', 'status')
    require(d['mapping_revision'] == 1, 'mapping revision')
    require(d['target'] == {'name': 'matter.data-model', 'version': '1.6.1'}, 'target')
    require(d['pins'] == {'packs': packs()}, 'catalog pack versions; no historical pins')
    require(d['model_source'] == {
        'repository': 'SukramJ/go-fabric', 'tag': 'v0.13.12',
        'report_title': 'go-fabric suitability for the Helianthus Matter binding',
        'inspection_grade': 'Proven',
        'inspection_basis': 'supplied graded report; upstream source not independently replayed here',
        'execution_grade': 'Unknown', 'standards_equivalence': 'Unknown',
        'models': MODELS}, 'graded model source')


def check_roster(d):
    expected = [(pack_ref(element['ref']), kind) for element, kind in items()]
    require([(r['ref'], r['kind']) for r in d['rows']] == expected, 'exact roster')
    require(d['scope'] == SCOPE, 'scope')


def cited_number(mapping, key):
    item = mapping.get(key)
    return (key in mapping and isinstance(item, (int, float)) and
            not isinstance(item, bool))


def cites_conversion(row):
    # A transformed row names one device type, one cluster, one element, and
    # one conversion that cites factor, offset, rounding and representation bounds.
    target = row.get('target')
    if not isinstance(target, dict):
        return False
    value = target.get('value')
    if not isinstance(value, dict):
        return False
    conversion = value.get('conversion')
    representation = value.get('representation')
    if not isinstance(conversion, dict) or not isinstance(representation, dict):
        return False
    rounding = conversion.get('rounding')
    return (cited_number(target, 'device_type_id') and
            cited_number(target, 'cluster_id') and
            cited_number(target, 'attribute_id') and
            cited_number(conversion, 'factor') and
            cited_number(conversion, 'offset') and
            isinstance(rounding, str) and rounding != '' and
            cited_number(representation, 'minimum') and
            cited_number(representation, 'maximum'))


def target_construct(element, kind):
    ident = element['ref']['id']
    if kind == 'event' and ident in WITHHELD_EVENTS:
        _, device, cluster, number, name, missing, fields = WITHHELD_EVENTS[ident]
        return {'device_type_id': device, 'cluster_id': cluster, 'event_id': number, 'event': name,
                **missing, 'fields': [{'field_id': i, 'field': n, 'source': source}
                                      for i, (n, source) in enumerate(fields)]}
    return TOPOLOGY_CONSTRUCT if rule(element, kind)[0] == 'withheld' else None


def cites_event(row):
    # A transformed event row names one device type, one cluster, one event, its
    # fields and the clause that declares the event.
    target = row.get('target')
    value = target.get('value') if isinstance(target, dict) else None
    return (isinstance(value, dict) and
            all(cited_number(target, key) for key in ('device_type_id', 'cluster_id', 'event_id')) and
            isinstance(value.get('fields'), list) and bool(value.get('event')) and
            bool(TITLED.fullmatch(value.get('citation', '')) or SOURCE.fullmatch(value.get('citation', ''))))


def event_mirror(element):
    attributes = element['attributes']
    result = {'service': attributes['service']['id'], 'trigger': attributes['trigger']['id'],
              'condition': attributes['condition']}
    if 'symbols' in attributes:
        result['symbols'] = attributes['symbols']
    result['payload'] = [item['id'] for item in attributes['payload']]
    result['origin'] = attributes['origin']
    return result


def check_event_field(rows, field, expected):
    number, member, name, kind, detail = expected
    require((field['field_id'], field.get('member_id'), field['field']) == (number, member, name), 'field identity')
    if kind == 'left_out':
        require(set(field) - {'member_id'} == {'field_id', 'field', 'left_out'} and
                field['left_out'] == detail, 'field left out for its reason')
    elif kind == 'null':
        require(field['source'] == detail and field['value'] is None and field['basis'] == 'design'
                and field['declared'].endswith('.'), 'a text identifier is a null number')
    elif kind == 'value':
        require('source' not in field and field['value'] == detail and field['basis'] == 'design'
                and field['declared'].endswith('.'), 'a declared field carries its sentence')
    elif kind == 'codes':
        conversion = dict(rows[detail]['target']['value']['conversion'])
        withheld = conversion.pop('null_symbols', None)
        if withheld:
            conversion['withheld_symbols'] = withheld
        require(field['source'] == detail and field['conversion'] == conversion, 'codes of the fact')
        require(field['representation'] == dict(rows[detail]['target']['value']['representation'],
                                                nullable=False), 'representation of the fact')
        require(field['absent'] == 'event_withheld', 'a mandatory field without a source value')
    else:
        source, factor, divisor, offset, minimum, maximum = detail
        conversion = field['conversion']
        require(field['source'] == source and conversion == {
            'algorithm': 'affine', 'factor': factor, 'divisor': divisor, 'offset': offset,
            'rounding': 'nearest_ties_to_even'}, 'field conversion')
        representation = field['representation']
        require((representation['minimum'], representation['maximum'], representation['nullable'])
                == (minimum, maximum, False), 'field bounds')
        require(field['absent'] == ('field_left_out' if name == 'BoostInfo.TemporarySetpoint'
                                    else 'event_withheld'), 'absent source value')


def check_events(d):
    rows = rows_by_id(d)
    for row, (element, kind) in zip(d['rows'], items()):
        if kind != 'event':
            require('event' not in row, 'event attributes only on events')
            continue
        ident = element['ref']['id']
        require(row['event'] == event_mirror(element), 'trigger, condition, symbols and payload from catalog')
        if ident in MATTER_EVENTS:
            device, cluster, number, cluster_name, name, fields = MATTER_EVENTS[ident]
            target, value = row['target'], row['target']['value']
            require(set(target) == {'device_type_id', 'cluster_id', 'event_id', 'value'} and
                    (target['device_type_id'], target['cluster_id'], target['event_id']) ==
                    (device, cluster, number), 'event tuple')
            require(value['event'] == name and value['citation'] == APP + EVENT_CLAUSES.get(
                cluster, '%s Cluster: %s Event' % (cluster_name, name)), 'event name and clause')
            require(len(value['fields']) == len(fields), 'every field of the event')
            for field, expected in zip(value['fields'], fields):
                check_event_field(rows, field, expected)
            trigger = catalog_attributes()[row['event']['trigger']]
            require(value['emission'] == {
                'eligible_source_keys': 1, 'required_dimension': trigger['subject']['dimension']['id'],
                'absent': 'event_withheld'} and value['on_nonrepresentable'] == 'event_withheld', 'emission')
            sources = {field.get('source') for field in value['fields']}
        elif ident in WITHHELD_EVENTS:
            require(row.get('target_construct') == target_construct(element, kind), 'named event')
            sources = {field['source'] for field in row['target_construct']['fields']}
        else:
            require('target' not in row and 'target_construct' not in row, 'no event without a table')
            continue
        require(set(row['event']['payload']) <= sources, 'each payload element feeds a field')


def check_dispositions(d):
    positives = [r['ref'] for r in d['rows']
                 if r['disposition'] in ('exact', 'transformed')]
    require(POSITIVE_REF in positives, 'evse.ac.current remains transformed')
    for row in d['rows']:
        if row['ref']['id'] in TRANSFORMED:
            require(row['disposition'] == 'transformed', 'a mapped row stays transformed, never exact')
    for row, (element, kind) in zip(d['rows'], items()):
        if row['disposition'] in ('exact', 'transformed'):
            require(kind in ('fact', 'capability', 'operation', 'event'),
                    'service and relation are not transformed')
            require(cites_event(row) if kind == 'event' else cites_conversion(row),
                    'transformed row cites device type, cluster, element, factor, offset, rounding and bounds')
            if row['ref'] == POSITIVE_REF:
                require(row['kind'] == 'fact' and row['disposition'] == 'transformed'
                        and row['reason'] == POSITIVE_REASON, 'positive identity')
            continue
        outcome, reason = rule(element, kind)[:2]
        require(row['disposition'] == outcome and row['reason'] == reason and
                'target' not in row, 'no target payload or inferred mapping')
        require(row.get('target_construct') == target_construct(element, kind), 'target construct')


def check_relations(d):
    for row, (element, kind) in zip(d['rows'], items()):
        if kind != 'relation':
            require('relation' not in row, 'relation attributes only on relations')
            continue
        attributes = element['attributes']
        expected = {'core_type': attributes['core_type']}
        if 'medium' in attributes:
            expected['medium'] = attributes['medium']
        require(row['relation'] == expected, 'relation type from catalog')


def fact_keys(element):
    ref = pack_ref(element['ref'])
    subject = element['attributes']['subject']
    dimension = pack_ref(subject.get('dimension') or subject['qualifier_dimension'])
    return [{'pack_id': ref['pack']['id'], 'pack_version': ref['pack']['version'],
             'fact_id': ref['id'],
             'dimensions': {'mode': 'exact_runtime_fact_key',
                            'definition': dimension}}]


def check_source(d):
    for row, (element, kind) in zip(d['rows'], items()):
        ref = pack_ref(element['ref'])
        requested = None
        if kind not in ('service', 'event'):
            requested = {'kind': kind, 'item_id': ref['id'],
                         'item_version': ref['version']}
        require(row['source'] == {
            'kernel_contract': 'helianthus.semantic.kernel/v1',
            'requested': requested,
            'revision_binding': {'snapshot_id': 'exact_input_snapshot',
                                 'revisions': 'exact_input_revisions'},
            'fact_keys': fact_keys(element) if kind == 'fact' else []},
            'exact source binding')


def check_target(d):
    target = positive(d)['target']
    require({k: v for k, v in target.items() if k != 'value'} ==
            {'device_type_id': 1296, 'cluster_id': 144, 'attribute_id': 5}, 'tuple')


def check_phase(d):
    row = positive(d)
    require(row['target']['value']['emission'] == VALUE['emission'],
            'one non-null phase-qualified source')
    cited = phase_relation()
    require(row['relations'] == [cited], 'phase association cites its relation')
    require(sum(1 for r in d['rows'] if r['ref'] == cited and
                r['kind'] == 'relation') == 1, 'cited relation has its own row')
    require(all('relations' not in r for r in d['rows'] if r is not row),
            'only the positive row cites a relation')


def check_conversion(d):
    value = positive(d)['target']['value']
    require({k: v for k, v in value.items() if k != 'emission'} ==
            {k: v for k, v in VALUE.items() if k != 'emission'}, 'exact mA refusal')


def check_guards(d):
    require(d['input_guards'] == {
        'whole_document_no_payload': GUARDS,
        'rule': 'all guards and every transformed-value representability rule must pass before any target payload exists'},
        'whole-document guards')


def check_loss(d):
    for row, (element, kind) in zip(d['rows'], items()):
        item = row['ref']['id']
        if row['disposition'] == 'transformed' and row['ref'] != POSITIVE_REF:
            require(bool(row['loss']), 'a transformed row declares its loss')
            for loss in row['loss']:
                require(set(loss) == {'kind', 'source_items', 'description', 'reversible'}
                        and loss['kind'] in ('precision', 'symbol', 'time', 'operation', 'provenance')
                        + (('identity',) if kind == 'event' else ())
                        and loss['source_items'] == [item] and loss['description'] != ''
                        and loss['reversible'] is False, 'explicit irreversible loss')
            continue
        if row['ref'] == POSITIVE_REF:
            expected = [
                {'kind': 'unit', 'source_items': ['evse.ac.current'],
                 'description': 'amperes are represented as integral milliamperes only when exact and representable',
                 'reversible': False}]
        else:
            loss_kind, description = rule(element, kind)[2:]
            expected = [{'kind': loss_kind, 'source_items': [item],
                         'description': description, 'reversible': False}]
        require(row['loss'] == expected, 'explicit irreversible loss')


def check_pilot(d):
    pilot = d['electrical_sensor_pilot']
    require(set(pilot) == {'device_type_id', 'elements', 'declared_values', 'unsourced'}, 'pilot members')
    require(pilot['device_type_id'] == 1296, 'pilot device type')
    require(sorted(pilot['elements']) == sorted(PILOT_ELEMENTS), 'pilot elements')
    require(pilot['unsourced'] == [], 'every mandatory value of the pilot has a source')
    check_endpoint_sources(d, 0x0510, PILOT_MANDATORY, pilot['elements'], pilot['declared_values'])
    for row in d['rows']:
        target = row.get('target', {})
        require('declared' not in target, 'a roster row is never a declared constant')
        require(target.get('field') == FIELDS.get(row['ref']['id']), 'field member of a row')


def rows_by_id(d):
    return {row['ref']['id']: row for row in d['rows'] if row['disposition'] == 'transformed'}


def transformed_target(rows, ident):
    row = rows[ident]
    require(row['reason'] == CITED_REASON, 'cited conversion reason')
    citation = row['target']['value'].get('citation', '').split('; ')
    require(citation[0] == attribute_clause(row['target']['cluster_id'],
                                            row['target']['attribute_id']), 'citation')
    require([part for part in citation if part.startswith('command: ')] ==
            [('command: %s %s Command' % (COMMAND_CLAUSES[r['command']], r['command']))
             if r['command'] in COMMAND_CLAUSES else
             'command: %s Cluster: %s Command' % (CLUSTERS[r['cluster_id']][0], r['command'])
             for r in row['target']['value'].get('routes', []) if r['kind'] == 'command'],
            'each command cites its clause')
    return row['target'], row['target']['value']


def mapped_facts(d):
    # The other electrical rows have endpoints of their own and are no source of a heat pump.
    return [(i, row) for i, row in enumerate(d['rows']) if row['disposition'] == 'transformed'
            and row['ref']['id'] in (set(QUANTITIES) | set(CODES) | set(BOOLEANS))]


def target_ids(target):
    return target['device_type_id'], target['cluster_id'], target['attribute_id']


def check_transformed_facts(d):
    rows = rows_by_id(d)
    require(set(rows) == TRANSFORMED, 'exact set of transformed rows')
    for ident in list(QUANTITIES) + list(CODES) + list(BOOLEANS):
        target, value = transformed_target(rows, ident)
        expected = {**QUANTITIES, **CODES, **BOOLEANS}[ident]
        require(rows[ident]['kind'] == 'fact' and target_ids(target) == expected[:3], 'fact target')
        emission = value['emission']
        require(emission['required_dimension'] == expected[3] and
                emission['eligible_source_keys'] == 1, 'one source key of the subject')
        nullable = ident in NULL_WHEN_ABSENT
        require(value['representation']['nullable'] is nullable and
                (emission['absent'] == 'null') is nullable and
                emission['value_must_be_non_null'] is not nullable, 'null rule')
        require(value['on_nonrepresentable'] == 'whole_document_no_payload', 'refusal')
        require(emission.get('only_with_feature') == FEATURE_GATES.get(ident),
                'a value is carried only with the feature it needs')
        require(emission.get('only_with_any_feature') == PUMP_GATES.get(ident),
                'a limit of one control mode needs its feature or AUTO')
        require((emission['absent'] == 'declared_value') is
                (ident in DECLARED_FALLBACKS.values() or ident in DHW_RULED.values()),
                'a declared value stands in for a limit, the dead band and a ruled value')
        require(emission.get('must_admit') == (
            'OccupiedHeatingSetpoint' if ident in HEATING_LIMITS else
            'OccupiedCoolingSetpoint' if ident in COOLING_LIMITS else None),
                'a limit that would exclude the setpoint is not reported')
        require(emission.get('must_be_kept_by') == (
            ['OccupiedHeatingSetpoint', 'OccupiedCoolingSetpoint'] if ident == DEAD_BAND else None),
                'a dead band that the setpoints do not keep is not reported')
        require(emission.get('selected_by_qualifier') == (
            DHW_RECORD if ident.startswith('thermal.dhw.setpoint_temperature_') else None),
                'hot water limits of the record of the setpoint')
        conversion, bounds = value['conversion'], value['representation']
        if ident in QUANTITIES:
            require((conversion['factor'], conversion['divisor'], conversion['offset'],
                     bounds['minimum'], bounds['maximum']) == expected[4:], 'quantity conversion')
            require(conversion['algorithm'] == 'affine' and
                    conversion['rounding'] == 'nearest_ties_to_even', 'quantity rounding')
            require((emission.get('only_with_feature') == 'Cooling') is (ident in COOLING_FACTS),
                    'cooling values need the Cooling feature')
        elif ident in CODES:
            require(conversion['codes'] == {ident + '.' + symbol: code for symbol, code in
                                            expected[4].items()}, 'symbol codes')
            total = sum(expected[4].values()) if bounds['kind'] == 'bitmap8' else max(expected[4].values())
            require(bounds['minimum'] == 0 and total <= bounds['maximum'], 'code bounds')
    require(rows['thermal.setpoint.temperature_setpoint']['target']['value']['emission'].get(
        'only_without') == 'thermal.setpoint.occupied_heating', 'one heating setpoint per zone')
    require(rows['thermal.energy.electrical_consumed']['target']['value']['emission'].get(
        'required_qualifiers') == {'thermal.dimension.period': 'day',
                                   'thermal.dimension.period_offset': 0}, 'one energy period')
    energy = rows['thermal.energy.electrical_consumed']['target']['value']['emission']
    require(energy.get('required_time_inputs') == {
        'timezone': 'equipment.time.timezone', 'observation_clock': 'clock.utc'} and
            energy.get('time_inputs_absent') == 'null', 'qualified time inputs or null')
    zone = rows['thermal.mode.zone']['target']['value']['conversion']
    require('cooling_codes' not in zone, 'the heating mode never becomes Cool')
    require(rows['thermal.mode.dhw']['target']['value']['emission'].get('member_of') ==
            'thermal.mode.dhw_supported', 'the current mode is a supported mode')
    state = rows['energy.esa.state']['target']['value']['representation']
    require(state['maximum'] == 3, 'no state of a feature that is not set')


def setpoint_limits(kind, outside):
    # The first limit of each list that the endpoint has is the one that counts.
    return {'minimum': ['Min%sSetpointLimit' % kind, 'AbsMin%sSetpointLimit' % kind],
            'maximum': ['Max%sSetpointLimit' % kind, 'AbsMax%sSetpointLimit' % kind],
            'outside': outside}


def check_transformed_operations(d):
    rows = rows_by_id(d)
    catalog = {pack_ref(element['ref'])['id']: element for element, _ in items()}
    found = {ident for ident, row in rows.items() if row['kind'] == 'operation'}
    require(found == set(OPERATIONS) | set(ENERGY_OPERATIONS), 'exact set of transformed operations')
    for ident, (device, cluster, attribute, argument, commands) in OPERATIONS.items():
        element = catalog.get(ident)
        require(element is not None and element['element_kind'] == 'operation', 'existing catalog operation')
        require(pack_ref(element['attributes']['argument'])['id'] == argument, 'catalog argument')
        target, value = transformed_target(rows, ident)
        require(target_ids(target) == (device, cluster, attribute), 'operation target')
        require(value['argument'] == pack_ref(element['attributes']['argument']), 'operation argument')
        require(value['conversion']['direction'] == 'target_to_source', 'operation direction')
        require([r['command'] for r in value['routes'] if r['kind'] == 'command'] == commands,
                'operation commands')
        gate = (('Cooling' if argument in COOLING_FACTS else 'Heating') if device == 0x0301 else None)
        require(all(r.get('only_with_feature') == gate for r in value['routes']),
                'each route of a side needs the feature of that side')
        writes = [(r.get('cluster_id', cluster), r.get('attribute_id', attribute))
                  for r in value['routes'] if r['kind'] == 'attribute_write']
        require(writes == ([] if ident in COMMAND_ONLY else
                           [OTHER_WRITE.get(ident, (cluster, attribute))]), 'operation write routes')
        if ident in ENUM_WRITES:
            symbols, features = ENUM_WRITES[ident]
            require(value['conversion']['symbols'] == {
                code: argument + '.' + symbol for code, symbol in symbols.items()} and
                    value['conversion']['code_features'] == features, 'symbol and feature of each code')
        parameters = {pack_ref(p)['id'] for p in element['attributes'].get('parameters', [])}
        named = [p['item']['id'] for r in value['routes'] for p in r.get('parameters', [])]
        require(sorted(named) == sorted(parameters), 'operation parameters')
        require(value.get('member_of') == ('thermal.mode.dhw_supported' if
                ident == 'thermal.operation.set_dhw_mode' else None), 'only a supported mode is requested')
        for route in value['routes']:
            write = route['kind'] == 'attribute_write'
            require(route.get('limits') == (setpoint_limits(
                SETPOINT_OPERATIONS[ident], 'CONSTRAINT_ERROR' if write else 'clamp')
                if ident in SETPOINT_OPERATIONS else None), 'a setpoint stays inside the limits')
            mode = write and (route.get('cluster_id', cluster),
                              route.get('attribute_id', attribute)) == (0x0201, 0x001C)
            require(route.get('reported_value') == (
                {'basis': 'design', 'declared': REPORTED_MODE} if mode else None),
                    'a write of the reported mode requests nothing')
            for parameter in route.get('parameters', []):
                require(parameter.get('limits') == (
                    setpoint_limits('Heat', 'refuse') if parameter['field'] ==
                    'BoostInfo.TemporarySetpoint' else None), 'a temporary setpoint inside the limits')
                require((parameter.get('only_with_feature'),
                         parameter['representation'].get('maximum_field')) ==
                        BOOST_GATES.get(parameter['field'], (None, None)), 'conformance of a Boost field')


def check_shared_hot_water_mode(d):
    # manual and on are one mode: manual is requested where the circuit offers it, else on.
    rows = rows_by_id(d)
    supported = rows['thermal.mode.dhw_supported']['target']['value']['conversion']
    require(supported['algorithm'] == 'one_entry_per_code', 'one entry per mode number')
    conversion = rows['thermal.operation.set_dhw_mode']['target']['value']['conversion']
    shared = {'thermal.mode.dhw.manual': 'thermal.mode.dhw.on'}
    require(conversion['symbols'] == {
        str(code): 'thermal.mode.dhw.' + symbol for symbol, code in DHW_MODES.items()
        if symbol != 'on'} and conversion.get('if_not_supported') == shared, 'request of each mode')


def check_power_adjustment(d):
    rows = rows_by_id(d)
    for ident in RANGE_FIELDS:
        emission = rows[ident]['target']['value']['emission']
        require((emission.get('one_entry_per_qualifier'), emission.get('maximum_entries')) ==
                ('energy.dimension.adjustment_range', 8), 'one entry per adjustment range')
    value = rows['energy.operation.adjust_power']['target']['value']
    request, cancel = value['routes']
    require((value['conversion']['factor'], value['conversion']['divisor'],
             value['conversion']['offset'], request['field']) == (1000, 1, 0, 'Power'), 'power field')
    for route in (request, cancel):
        require([(r['when'], r['status']) for r in route['refusals']] == REFUSALS[route['command']],
                'the status the specification gives')
    duration, cause = request['parameters']
    require((duration['field'], duration['item']['id'], duration['conversion']['factor'],
             duration['representation']) ==
            ('Duration', 'energy.esa.requested_duration', 1, {'minimum': 0, 'maximum': 2**32 - 1}),
            'duration field')
    prefix = 'energy.esa.request_cause'
    require((cause['field'], cause['item']['id'], cause['conversion']['symbols']) ==
            ('Cause', prefix, {'0': prefix + '.local_optimization', '1': prefix + '.grid_optimization'}),
            'cause field')
    require(cancel['argument_value'] == 'the observed argument value' and
            [(p['item']['id'], p['value']) for p in cancel['fixed_parameters']] ==
            [('energy.esa.requested_duration', 0)], 'a cancel ends the adjustment')


def check_zone_modes(d):
    # SystemMode is derived from both modes and written through the side that changes.
    rows = rows_by_id(d)
    combined = [rows[i]['target']['value']['emission'].get('combined_mode')
                for i in ('thermal.mode.zone', 'thermal.mode.zone_cooling')]
    require(combined[0] == combined[1] and combined[0] is not None, 'one derivation for both sides')
    require(set(combined[0]) == {'basis', 'declared', 'cases', 'source'} and
            combined[0]['basis'] == 'design' and combined[0]['declared'].endswith('.') and
            combined[0]['source'] == SYSTEM_MODE_SOURCE, 'a design sentence with its clauses')
    require([(c['heating'], c['cooling'], c['value']) for c in combined[0]['cases']] == [
        ('off', 'off', 0), ('not_off', 'off', 4), ('off', 'not_off', 3),
        ('not_off', 'not_off', 1)], 'SystemMode of the two modes')
    for ident in ('thermal.operation.set_zone_mode', 'thermal.operation.set_zone_cooling_mode'):
        routes = rows[ident]['target']['value']['routes']
        require(len(routes) == 1, 'one write of SystemMode')
        write = routes[0].get('combined_write', {})
        require(set(write) == {'basis', 'declared', 'refused_request_status', 'source'} and
                write['basis'] == 'design' and write['declared'].endswith('.') and
                write['source'] == SYSTEM_MODE_SOURCE, 'a design sentence with its clauses')
        require(write['refused_request_status'] == 'FAILURE', 'a refused request fails the write')


def check_dead_band(d):
    # The two setpoints of an AutoMode zone, through every route that requests one.
    rows = rows_by_id(d)
    heating = ['thermal.operation.set_occupied_heating', 'thermal.operation.set_temperature']
    cooling = ['thermal.operation.set_occupied_cooling']
    for operations, attribute, others, sign, stop in [
            (heating, 'OccupiedCoolingSetpoint', cooling, 1,
             ['MaxCoolSetpointLimit', 'AbsMaxCoolSetpointLimit']),
            (cooling, 'OccupiedHeatingSetpoint', heating, -1,
             ['MinHeatSetpointLimit', 'AbsMinHeatSetpointLimit'])]:
        for ident in operations:
            for route in rows[ident]['target']['value']['routes']:
                member = dict(route.get('dead_band', {}))
                declared = member.pop('declared', '')
                command = route['kind'] == 'command'
                require(member == {
                    'only_with_feature': 'AutoMode', 'other_attribute': attribute,
                    'other_operations': others, 'sign': sign, 'factor': 10, 'basis': 'design',
                    'source': [APP + '4.3.6 Setpoint Limits']} | (
                        {'stop_at': stop} if command else
                        {'outside_other_limits': 'CONSTRAINT_ERROR'}), 'dead band of a route')
                require(declared.endswith('.') and
                        ('SetpointRaiseLower' in declared) is command, 'its design sentence')
    for ident, row in rows.items():
        if row['kind'] == 'operation' and ident not in heating + cooling:
            require(all('dead_band' not in r for r in row['target']['value']['routes']),
                    'only a zone setpoint has a dead band')
    values = d['device_type_sources']['device_types'][0]['declared_values']
    offsets = {v['attribute_id']: v.get('offset_by') for v in values if v['cluster_id'] == 0x0201}
    require({a: o for a, o in offsets.items() if o} == {
        4: {'attribute': 'MinSetpointDeadBand', 'factor': -10},
        5: {'attribute': 'MinSetpointDeadBand', 'factor': 10}},
            'declared absolute limits keep the dead band apart')
    require({v['attribute_id']: v.get('only_with_feature') for v in values
             if v['cluster_id'] == 0x0201 and v['attribute_id'] in (3, 4, 5, 6, 25)} == {
                 3: 'Heating', 4: 'Heating', 5: 'Cooling', 6: 'Cooling', 25: 'AutoMode'},
            'a declared value of a side needs its feature')
    require(next(v['value'] for v in values if v['attribute_id'] == 25) == 0, 'no default dead band')


def check_mode_tags(d):
    # Each tag is a ModeTagStruct: the mandatory member Value, and no MfgCode.
    for entry in d['device_type_sources']['device_types']:
        for value in entry['declared_values']:
            if value.get('field') != 'SupportedModes.ModeTags':
                continue
            for tags in value['values'].values():
                require(bool(tags) and all(
                    type(tag) is dict and set(tag) == {'Value'} and type(tag['Value']) is int
                    for tag in tags), 'mode tags are structs')


def check_required_features(d):
    values = d['device_type_sources']['device_types'][3]['declared_values']
    for cluster, bit in REQUIRED_FEATURES.items():
        value = next(v['value'] for v in values
                     if (v['cluster_id'], v['attribute_id']) == (cluster, 0xFFFC))
        require(value >> bit & 1 == 1, 'a feature the device type requires')


def check_required_qualifiers(d):
    # A source key is selected by the values the catalog declares, spelled as it declares them.
    catalog = catalog_attributes()
    for ident, row in rows_by_id(d).items():
        if row['kind'] != 'fact':
            continue
        emission = row['target']['value']['emission']
        required = emission.get('required_qualifiers', {})
        # A qualifier has one wanted value, or each of its values gives one list entry.
        listed = {emission['one_entry_per_qualifier']} if 'one_entry_per_qualifier' in emission else set()
        if 'selected_by_qualifier' in emission:
            # The record is found by a value that the same qualifier selects.
            selection = emission['selected_by_qualifier']
            require(catalog[selection['record_value']].get('qualifiers') ==
                    catalog[ident].get('qualifiers'), 'one record for value and limits')
            listed.add(selection['qualifier'])
        declared = catalog[ident].get('qualifiers', [])
        require(not listed & set(required) and
                set(required) | listed == {ref['id'] for ref in declared}, 'each qualifier of the fact')
        for name, wanted in required.items():
            dimension = catalog[name]
            require(dimension['role'] == 'qualifier', 'a qualifier dimension')
            if dimension['value_kind'] == 'symbol':
                require(wanted in dimension['symbols'], 'a declared symbol of the qualifier')
            else:
                require(type(wanted) is int, 'a number for a quantity qualifier')


def check_pump_features(d):
    # Each operation mode a pump can report sets the feature its code requires.
    pump = d['device_type_sources']['device_types'][2]
    bits = next(v for v in pump['declared_values']
                if (v['cluster_id'], v['attribute']) == (0x0200, 'FeatureMap'))['bits']
    facts = 'its thermal.mode.pump_operation or thermal.mode.pump_effective_operation is '
    for feature, bit, symbols in [('SPD', 8, 'minimum or maximum'), ('LOCAL', 64, 'local')]:
        rules = [b for b in bits if b['feature'] == feature]
        require(len(rules) == 1 and rules[0]['bit'] == bit and
                rules[0]['when'].endswith(facts + symbols), 'a reported mode sets its feature')


def check_control_sequence_writes(d):
    # The specification has every write of the sequence ignored without an error.
    for entry in d['device_type_sources']['device_types'][:2]:
        value = next(v for v in entry['declared_values'] if v['attribute_id'] == 0x001B)
        require(value.get('write') == SEQUENCE_WRITE and 'refused' not in value['declared'],
                'a write of any valid sequence is accepted and ignored')
    for row in d['rows']:
        if row['disposition'] != 'transformed' or row['kind'] != 'operation':
            continue
        require(row['ref']['id'] != 'thermal.operation.set_control_sequence',
                'the control sequence operation stays unmapped')
        target = row['target']
        for route in target['value']['routes']:
            reached = (route.get('cluster_id', target['cluster_id']),
                       route.get('attribute_id', target['attribute_id']))
            require(reached != (0x0201, 0x001B), 'no route writes a control sequence')


def check_composition(d):
    # Descriptor attributes and global lists follow from the endpoints of a device type.
    sources = d['device_type_sources']
    composition = sources['composition']
    require(set(composition) == {'descriptor', 'every_cluster'}, 'composition members')
    for member, attributes in [('descriptor', DESCRIPTOR), ('every_cluster', GLOBAL_LISTS)]:
        require([(r['attribute_id'], r['attribute']) for r in composition[member]] ==
                list(attributes.items()), 'mandatory composition attribute without a source')
        for rule_ in composition[member]:
            require(rule_['basis'] in ('clause', 'design') and rule_['declared'].endswith('.'),
                    'a composition value carries its sentence')
            require(len({'member', 'value', 'cases'} & set(rule_)) == 1, 'one composition source')
            require(rule_.get('source') == [CORE + COMPOSITION_CLAUSES[rule_['attribute_id']]],
                    'a composition value names its clause')
    require([r.get('member') for r in composition['descriptor'][:4]] ==
            ['device_type_list', 'server_list', 'client_list', 'parts_list'], 'list members')
    for entry in sources['device_types'][:len(ENDPOINTS)]:
        require([{k: v for k, v in e.items() if k not in PART_MEMBERS}
                 for e in entry['endpoints']] == [
            {'device_type_list': [{'DeviceType': device, 'Revision': revision}],
             'server_list': servers, 'client_list': [], 'parts_list': parts}
            for device, revision, servers, parts in ENDPOINTS[entry['name']]], 'endpoints')
        used = {(device, cluster) for device, cluster, _ in MANDATORY[entry['name']][2]
                if cluster != 0x001D}
        listed = {(e[0], c) for e in ENDPOINTS[entry['name']] for c in e[2] if c != 0x001D}
        require(used == listed, 'every non-Descriptor server has mandatory attribute sources')


def check_declared_source(value):
    # The first source defines the attribute; every source names version, clause and title.
    sources, cluster = value.get('source', []), value['cluster_id']
    require(bool(sources) and all(SOURCE.fullmatch(source) or TITLED.fullmatch(source)
                                  for source in sources),
            'a protocol declaration names specification, version and clause')
    if 'field' in value and value['field'] in FIELD_CLAUSES:
        first = APP + FIELD_CLAUSES[value['field']]
    elif value['attribute_id'] == 0xFFFC:
        first = feature_clause(cluster)
    elif value['attribute_id'] == 0xFFFD:
        first = revision_clause(cluster)
    else:
        first = attribute_clause(cluster, value['attribute_id'])
    require(sources[0] == first, 'the clause of the declared attribute')


def check_device_types(d):
    sources = d['device_type_sources']
    require(set(sources) == {'evidence', 'composition', 'device_types', 'zone_temperature_sensor'},
            'device type members')
    require(sources['evidence'] == expected_evidence(), 'specification, version and clause')
    require([(e['name'], e['device_type_id'], e['revision']) for e in sources['device_types']] ==
            [(name, spec[0], spec[1]) for name, spec in {**MANDATORY, **ENERGY_DEVICES}.items()],
            'eight device types')
    mapped = {target_ids(row['target']) for _, row in mapped_facts(d)}
    for entry in sources['device_types'][:len(MANDATORY)]:
        declared = {}
        for value in entry['declared_values']:
            require(value['basis'] in ('clause', 'design') and value['declared'].endswith('.'),
                    'a declared value carries its sentence')
            require(len({'value', 'values', 'cases', 'bits', 'rules'} & set(value)) == 1,
                    'one declared value')
            key = target_ids(value)
            check_declared_source(value)
            require((key, value.get('field')) not in declared, 'one declaration per value')
            declared[key, value.get('field')] = value
            if 'rules' in value:
                require(value['rules'][0] == {'element': DHW_RULED.get(key)},
                        'the published value comes first')
            # Such a value stands only where the named fact of the same attribute does not.
            require(value.get('only_without') == DECLARED_FALLBACKS.get(key), 'the fact it stands in for')
        require({key for key in DECLARED_FALLBACKS if key[0] == entry['device_type_id']} <=
                {key for key, _ in declared}, 'no default range of the cluster')
        require({key for key in DHW_RULED if key[0] == entry['device_type_id']} <=
                {key for key, field in declared if 'rules' in declared[key, field]},
                'a rule for a value that a circuit need not publish')
        whole = {key for key, field in declared if field is None
                 and key not in DECLARED_FALLBACKS and key not in DHW_RULED}
        require(not whole & mapped, 'an attribute has one source')
        for key in MANDATORY[entry['name']][2]:
            require(key in mapped or key in whole, 'mandatory attribute without a source')


def check_endpoint_sources(d, device, mandatory, elements, values):
    """Each mandatory attribute of one endpoint has one source; returns the declared values."""
    rows = rows_by_id(d)
    require(all(i in rows for i in elements), 'an element of an endpoint is transformed')
    targets = [(rows[i]['target'], rows[i]['target']['value'].get('emission', {})) for i in elements]
    require(all(t['device_type_id'] == device and t['cluster_id'] in mandatory for t, _ in targets),
            'an element of an endpoint feeds a cluster of that endpoint')
    # A row with a declared fallback refines the declared value and does not replace it.
    mapped = {(t['cluster_id'], t['attribute_id']) for t, e in targets
              if e.get('absent') != 'declared_value'}
    refined = {(t['cluster_id'], t['attribute_id']) for t, e in targets
               if e.get('absent') == 'declared_value'}
    whole, fields = {}, {}
    for value in values:
        require(value['basis'] in ('clause', 'design') and value['declared'].endswith('.'),
                'a declared value carries its sentence')
        require(len({'value', 'cases', 'rules'} & set(value)) == 1, 'one declared value')
        require(value['device_type_id'] == device and
                value['cluster'] == CLUSTERS[value['cluster_id']][0], 'device type and cluster')
        check_declared_source(value)
        key = (value['cluster_id'], value['attribute_id'])
        place = fields if 'field' in value else whole
        require((key, value.get('field')) not in place, 'one declaration per value')
        place[key, value.get('field')] = value
    whole = {key: value for (key, _), value in whole.items()}
    require(not set(whole) & mapped, 'an attribute has one source')
    require(refined <= set(whole), 'a fallback for each refined attribute')
    needed = {(c, a) for c, attributes in mandatory.items() for a in attributes}
    require(needed <= mapped | set(whole), 'mandatory attribute without a source')
    require({key for key in whole if key[0] != 0x001D} <= needed, 'no other declared attribute')
    return whole


def energy_entries(d):
    return d['device_type_sources']['device_types'][len(MANDATORY):]


def endpoint_values(entry, number):
    return [v for v in entry['declared_values'] if v['endpoint'] == number]


def check_energy_devices(d):
    for entry in energy_entries(d):
        ident, revision, endpoints = ENERGY_DEVICES[entry['name']]
        require((entry['device_type_id'], entry['revision']) == (ident, revision), 'device type')
        require(len(entry['endpoints']) == len(endpoints) and
                {v['endpoint'] for v in entry['declared_values']} <= set(range(len(endpoints))),
                'endpoints')
        require('unsourced' not in entry, 'every mandatory attribute has a source')
        for number, (device, rev, parts, clusters, elements) in enumerate(endpoints):
            endpoint = entry['endpoints'][number]
            require({k: v for k, v in endpoint.items()
                     if k not in PART_MEMBERS + ('elements',)} == {
                'device_type_list': [{'DeviceType': device, 'Revision': rev}],
                'server_list': sorted([0x001D] + list(clusters)), 'client_list': [],
                'parts_list': parts}, 'endpoint with its parts')
            require(sorted(endpoint['elements']) == sorted(elements), 'elements of the endpoint')
            check_endpoint_sources(
                d, device, clusters, endpoint['elements'], endpoint_values(entry, number))
        for number, cluster, bits in ENERGY_FEATURES[entry['name']]:
            value = next(v['value'] for v in endpoint_values(entry, number)
                         if (v['cluster_id'], v['attribute_id']) == (cluster, 0xFFFC))
            require(value & bits == bits, 'a feature the device type requires')


def sensors(d):
    """Elements and declared values of every electrical sensor of this section and the pilot."""
    pilot = d['electrical_sensor_pilot']
    found = [(pilot['elements'], pilot['declared_values'])]
    for entry in energy_entries(d):
        found += [(e['elements'], endpoint_values(entry, i)) for i, e in enumerate(entry['endpoints'])
                  if e['device_type_list'][0]['DeviceType'] == 0x0510]
    return found


def declared_value(values, cluster, attribute):
    return next(v for v in values if (v['cluster_id'], v['attribute_id']) == (cluster, attribute)
                and 'field' not in v)


def check_power_modes(d):
    # The mode and the feature follow from the current type of the elements beside them.
    for elements, values in sensors(d):
        electrical = {i for i in elements if i in AC_ELEMENTS | DC_ELEMENTS}
        require(electrical <= AC_ELEMENTS or electrical <= DC_ELEMENTS, 'one current type')
        expected = 1 if electrical <= DC_ELEMENTS else 2
        require(bool(electrical) and declared_value(values, EPM, 0x0000)['value'] == expected,
                'PowerMode of the elements')
        require(declared_value(values, EPM, 0xFFFC)['value'] == expected, 'feature of the mode')


def widest_entry(kind):
    low, high = {11: (0, 1000000), 14: (0, 2**62)}.get(kind, (-(2**62), 2**62))
    return {'MeasurementType': kind, 'Measured': False, 'MinMeasuredValue': low,
            'MaxMeasuredValue': high,
            'AccuracyRanges': [{'RangeMin': low, 'RangeMax': high, 'PercentMax': 10000}]}


def check_accuracy(d):
    rows = rows_by_id(d)
    kinds = {0x0008: 5, 0x0004: 1, 0x0005: 2, 0x000E: 11}
    for elements, values in sensors(d):
        measured = {rows[i]['target']['attribute_id'] for i in elements
                    if rows[i]['target']['cluster_id'] == EPM and i not in ACCURACY}
        measured |= {v['attribute_id'] for v in values if v['cluster_id'] == EPM
                     and v['attribute_id'] in kinds and 'field' not in v}
        entries = declared_value(values, EPM, 0x0002)['value']
        require({e['MeasurementType'] for e in entries} == {kinds[a] for a in measured},
                'one entry for each measured attribute')
        require(entries == [widest_entry(e['MeasurementType']) for e in entries],
                'the widest accuracy where the source states none')
        require(declared_value(values, EPM, 0x0001)['value'] == len(entries),
                'the number of measurement types is the length of the list')
        published = next((i.split('.')[0] for i in elements if i in ACCURACY), None)
        if any(v['cluster_id'] == EEM for v in values):
            energy = declared_value(values, EEM, 0x0000)
            require(energy['value'] == widest_entry(14), 'the widest energy accuracy')
            require(energy.get('published') == (published and {
                'qualifier': {published + '.dimension.measurement_type': 'electrical_energy'},
                'Measured': published + '.accuracy.measured',
                'AccuracyRanges.PercentMax': published + '.accuracy.ratio_maximum'}),
                    'published energy accuracy')


def check_accuracy_entries(d):
    """Each published accuracy fills an entry of the sensors of its subject, and only an entry."""
    emissions = {i: rows_by_id(d)[i]['target']['value']['emission'] for i in ACCURACY}
    filled = set()
    for elements, values in sensors(d):
        entries = {e['MeasurementType'] for e in declared_value(values, EPM, 0x0002)['value']}
        packs = {i.split('.')[0] for i in elements}
        for ident in ACCURACY:
            emission = emissions[ident]
            kinds = ({MEASUREMENT_TYPES[k] for k in emission['required_qualifiers'].values()}
                     if 'required_qualifiers' in emission else set(emission['measurement_types'].values()))
            if ident in elements:
                require(bool(kinds & entries), 'a published accuracy has an entry to fill')
                filled |= {(ident, kind) for kind in kinds & entries}
            elif ident.split('.')[0] in packs & {'evse', 'infrastructure'}:
                # The meter states one accuracy for each type, for the whole and for its phases.
                require(not kinds & entries, 'a sensor takes the accuracy its meter states')
        if any(i in ACCURACY for i in elements):
            require('takes each published value of the accuracy elements'
                    in declared_value(values, EPM, 0x0002)['declared'], 'the stated accuracy is published')
    for ident, emission in emissions.items():
        kinds = (emission['required_qualifiers'].values() if 'required_qualifiers' in emission
                 else emission['measurement_types'])
        for kind in kinds:
            # The pack has no frequency element, so no sensor of it has such an entry.
            if (ident.split('.')[0], kind) != ('storage', 'frequency'):
                require((ident, MEASUREMENT_TYPES[kind]) in filled, 'an accuracy without an entry')


def check_signs(d):
    rows = rows_by_id(d)
    catalog = catalog_attributes()
    for ident in ENERGY_FACTS:
        value = rows[ident]['target']['value']
        require(value['emission'].get('sign_rule') == (
            sign_rule(ident) if ident in SIGNED else None), 'sign rule of a row')
        if ident in SIGNED:
            require(catalog[ident]['sign_reference']['id'] == SIGNED[ident][0], 'catalog direction')
            require(value['conversion']['factor'] == SIGNED[ident][1], 'factor of the direction')
    for elements, values in sensors(d):
        rule_ = [v for v in values if v.get('field') == 'ActivePower sign']
        require(len(rule_) == 1, 'one sign rule for each sensor')
        factors = {SIGNED[i][1] for i in elements if i in SIGNED}
        require(len(factors) <= 1, 'one direction for each sensor')
        expected = [('negated', None)]
        if factors:
            expected = [('the fact has no reason ' + UNSTATED,
                         'negated' if factors == {-1000} else 'unchanged'),
                        ('the fact has the reason ' + UNSTATED, None)]
            require([(c['when'], c['value']) for c in rule_[0]['cases']] == expected, 'sign cases')
        else:
            require([c['value'] for c in rule_[0]['cases']] == ['negated'], 'sign cases')


def check_energy_facts(d):
    rows = rows_by_id(d)
    catalog = catalog_attributes()
    expected = {**ENERGY_QUANTITIES, **ENERGY_CODES, **ENERGY_BOOLEANS, **ENERGY_TEXTS}
    for ident in ENERGY_FACTS:
        target, value = transformed_target(rows, ident)
        require(rows[ident]['kind'] == 'fact', 'a fact')
        cluster, attribute = expected[ident][:2] if ident in expected else (EPM, 0x0002)
        device = {EPM: 0x0510, EEM: 0x0510, PS: 0x0011, EVSE: 0x050C}[cluster]
        require(target_ids(target) == (device, cluster, attribute), 'fact target')
        emission, conversion, bounds = value['emission'], value['conversion'], value['representation']
        require(emission['required_dimension'] == catalog[ident]['subject']['dimension']['id'] and
                emission['eligible_source_keys'] == 1, 'one source key of the subject')
        require(emission.get('related_by') == RELATED.get(ident), 'relation to the subject')
        absent = {**{i: s[6] for i, s in ENERGY_QUANTITIES.items()},
                  **{i: s[2] for i, s in ENERGY_CODES.items()},
                  **{i: s[2] for i, s in ENERGY_BOOLEANS.items()},
                  **{i: s[3] for i, s in ENERGY_TEXTS.items()},
                  **dict.fromkeys(ACCURACY, 'declared_value')}[ident]
        nullable = absent == 'null'
        require(emission['absent'] == absent and bounds['nullable'] is nullable and
                emission['value_must_be_non_null'] is not nullable, 'null rule')
        require(value['on_nonrepresentable'] == 'whole_document_no_payload', 'refusal')
        if ident in ENERGY_QUANTITIES or ident in ACCURACY:
            factor, divisor, low, high = (ENERGY_QUANTITIES[ident][2:6] if ident in ENERGY_QUANTITIES
                                          else (ACCURACY[ident][2], 1) + ACCURACY[ident][3:])
            offset = -946684800 if ident in TIMES else 0
            require((conversion['factor'], conversion['divisor'], conversion['offset'],
                     bounds['minimum'], bounds['maximum']) == (factor, divisor, offset, low, high),
                    'quantity conversion')
            boolean = ident.endswith('.accuracy.measured')
            require((conversion['algorithm'], conversion['rounding']) == (
                ('boolean', 'exact') if boolean else
                ('epoch_seconds' if ident in TIMES else 'affine', 'nearest_ties_to_even')), 'rounding')
        if ident in ENERGY_TEXTS:
            require((conversion['algorithm'], conversion['rounding'], bounds['kind'],
                     bounds['minimum'], bounds['maximum']) ==
                    ('text', 'exact', 'string', 0, ENERGY_TEXTS[ident][2]), 'text of the source')
        if ident in ENERGY_CODES:
            _, _, _, prefix, symbols = ENERGY_CODES[ident]
            require(conversion['codes'] == {prefix + s: c for s, c in symbols.items()}, 'symbol codes')
            require((bounds['minimum'], bounds['maximum']) == (0, max(symbols.values())), 'code bounds')
            require(emission.get('maximum_entries') == LIST_CODES.get(ident) and
                    (conversion['algorithm'] == 'one_entry_per_code') is (ident in LIST_CODES),
                    'list of codes')
            nulls = ['evse.status.state.plugged_in_discharging'] if ident == 'evse.status.state' else None
            require(conversion.get('null_symbols') == nulls, 'a state without a code is null')
        if ident in ACCURACY:
            kind = ACCURACY[ident][1]
            qualifier = ident.split('.')[0] + '.dimension.measurement_type'
            require(emission.get('required_qualifiers') == ({qualifier: kind} if kind else None) and
                    emission.get('one_entry_per_qualifier') == (None if kind else qualifier) and
                    emission.get('measurement_types') == (None if kind else MEASUREMENT_TYPES),
                    'the entry of a measurement type')
        clock = ({'value_clock': 'clock.utc'} if ident in TIMES else
                 {'observation_clock': 'clock.utc'} if cluster == EEM else None)
        require(emission.get('required_time_inputs') == clock and
                emission.get('time_inputs_absent') == ('null' if clock else None), 'clock of a time')


def check_energy_operations(d):
    rows = rows_by_id(d)
    catalog = catalog_attributes()
    for ident, (attribute, argument, routes) in ENERGY_OPERATIONS.items():
        element = catalog[ident]
        target, value = transformed_target(rows, ident)
        require(rows[ident]['kind'] == 'operation' and
                target_ids(target) == (0x050C, EVSE, attribute), 'operation target')
        require(value['argument'] == pack_ref(element['argument']) and
                value['argument']['id'] == argument, 'operation argument')
        require(value['conversion']['direction'] == 'target_to_source' and
                value['on_nonrepresentable'] == 'refuse_request', 'operation direction')
        require([(r.get('command'), r.get('command_id'), r.get('only_with_feature'),
                  r.get('argument_symbol'), {p['field']: p['item']['id'] for p in r.get('parameters', [])})
                 for r in value['routes']] == routes, 'operation routes')
        require([r['kind'] for r in value['routes']] ==
                ['command' if r[0] else 'attribute_write' for r in routes], 'route kinds')
        named = [p['item'] for r in value['routes'] for p in r.get('parameters', [])]
        require(sorted(p['id'] for p in named) == sorted(
            pack_ref(p)['id'] for p in element.get('parameters', [])), 'operation parameters')
        for route in value['routes']:
            for parameter in route.get('parameters', []):
                time = parameter['field'].endswith('Until')
                require((parameter['conversion']['factor'], parameter['conversion']['offset'],
                         parameter['representation'], parameter.get('null_value')) == (
                    (1, -946684800, {'minimum': 0, 'maximum': 2**32 - 1}, 'no_parameter') if time else
                    (1000, 0, {'minimum': 0, 'maximum': 2**63 - 1}, None)), 'parameter conversion')
    supply = rows['evse.operation.set_supply']['target']['value']['conversion']
    require(supply['symbols'] == {'0': 'evse.status.supply.disabled',
                                  '1': 'evse.status.supply.charging_enabled',
                                  '2': 'evse.status.supply.discharging_enabled'} and
            supply['code_features'] == {'2': 'V2X'}, 'supply symbols')
    limit = rows['evse.operation.set_user_maximum_charge_current']['target']['value']
    require((limit['conversion']['factor'], limit['conversion']['divisor'], limit['conversion']['offset'],
             limit['representation']['minimum'], limit['representation']['maximum']) ==
            (1000, 1, 0, 0, 2**63 - 1), 'current limit conversion')
    efficiency = rows['evse.operation.set_vehicle_efficiency']['target']['value']
    require((efficiency['conversion']['factor'], efficiency['conversion']['divisor'],
             efficiency['conversion']['offset'], efficiency['conversion']['rounding'],
             efficiency['conversion']['decimal_places'], efficiency['representation']['minimum'],
             efficiency['representation']['maximum']) ==
            (3600000, 1, 0, 'nearest_ties_to_even', 12, 0, 65534), 'efficiency conversion')


# The eight quantities: cluster, attribute, field, unit of the element, the factor and divisor
# from the element to the Matter value, the decimal places of the reverse direction and whether
# the attribute is written. The factors are those of the units the Matter text states.
PI = Fraction('3.14159265358979323846264338327950288419716939937510')
GRID = ('Electrical Grid Conditions', 'CurrentConditions, ForecastConditions')
HARMONIC = 'Electrical Power Measurement'
UNIT_CONVERSIONS = {
    'storage.state.time_remaining': (
        'Power Source', 'BatTimeRemaining', None, '11.7.7.14 BatTimeRemaining Attribute',
        's', 'unit.second', 1, None, None, False),
    'storage.state.time_to_full': (
        'Power Source', 'BatTimeToFullCharge', None, '11.7.7.28 BatTimeToFullCharge Attribute',
        's', 'unit.second', 1, None, None, False),
    'evse.vehicle.approximate_efficiency': (
        'Energy EVSE', 'ApproximateEVEfficiency', None, '9.3.8.16 ApproximateEVEfficiency Attribute',
        'km/kWh x 1000', 'unit.metre_per_joule', 3600000, None, 12, True),
    'infrastructure.ac.harmonic_current': (
        HARMONIC, 'HarmonicCurrents', 'Measurement', '2.13.5.4.2 Measurement Field',
        'mA', 'unit.ampere', 1000, None, None, False),
    'infrastructure.ac.harmonic_phase': (
        HARMONIC, 'HarmonicPhases', 'Measurement', '2.13.5.4.2 Measurement Field',
        'millidegree', 'unit.radian', 180000, 'pi', 12, False),
    'energy.grid.carbon_intensity': GRID + (
        'GridCarbonIntensity', '9.13.5.2.3 GridCarbonIntensity Field',
        'g CO2e/kWh', 'unit.kilogram_per_joule', 3600000000, None, 15, False),
    'energy.grid.local_carbon_intensity': GRID + (
        'LocalCarbonIntensity', '9.13.5.2.5 LocalCarbonIntensity Field',
        'g CO2e/kWh', 'unit.kilogram_per_joule', 3600000000, None, 15, False),
    'energy.tariff.component_threshold': (
        'Commodity Tariff', 'TariffComponents', 'Threshold', '9.12.5.16.7 Threshold Field',
        'TariffUnit', None, 1, None, None, False),
}
CONVERSION_MEMBERS = ['ref', 'cluster', 'attribute', 'field', 'section', 'native_unit', 'semantic_unit',
                      'semantic_unit_by', 'conversion', 'writable', 'vector']
THRESHOLD_UNIT = {
    'fact': 'energy.tariff.unit_basis', 'dimension': 'energy.dimension.tariff',
    'units': {'energy.tariff.unit_basis.energy': 'kilowatt-hour',
              'energy.tariff.unit_basis.apparent_energy': 'kilovolt-ampere-hour'},
    'null_value': 'any level'}
POWER_SIGNS = ('energy.esa.minimum_power', 'energy.esa.maximum_power',
               'energy.esa.adjustment_minimum_power', 'energy.esa.adjustment_maximum_power',
               'thermal.measurement.electrical_power')


@lru_cache(maxsize=None)
def canonical_units():
    metadata = load(ROOT / 'api/v1/pack-metadata-v1.json')
    return {field['ref']['id']: field['canonical_unit'] and field['canonical_unit']['id']
            for pack in metadata['packs'] for field in pack['fields']}


def conversion_scale(conversion):
    require(conversion.get('divisor_constant') in (None, 'pi'), 'a known constant')
    return Fraction(conversion['factor'], conversion['divisor']) / (
        PI if conversion.get('divisor_constant') == 'pi' else 1)


def check_conversion_vector(entry):
    # Both directions with independent rational arithmetic; round() takes ties to even.
    conversion, vector = entry['conversion'], entry['vector']
    scale = conversion_scale(conversion)
    places = conversion.get('to_source_decimal_places')
    exact = vector['native'] / scale
    semantic = exact if places is None else Fraction(round(exact * 10**places), 10**places)
    stated = Fraction(int(vector['semantic']['coefficient'])) * Fraction(10) ** vector['semantic']['exponent10']
    require(stated == semantic, 'vector: native to semantic')
    require(round(stated * scale) == vector['native'], 'vector: semantic to native')


def check_unit_conversions(d):
    entries = {entry['ref']['id']: entry for entry in d['unit_conversions']}
    require(len(entries) == len(d['unit_conversions']) and set(entries) == set(UNIT_CONVERSIONS),
            'one conversion for each quantity')
    refs = {element['ref']['id']: pack_ref(element['ref']) for element, _ in items()}
    rows = rows_by_id(d)
    written = {row['target']['value']['argument']['id']: row for row in rows.values()
               if row['kind'] == 'operation' and
               any(r['kind'] == 'attribute_write' for r in row['target']['value']['routes'])}
    for ident, (cluster, attribute, field, section, native, unit, factor, constant, places,
                writable) in UNIT_CONVERSIONS.items():
        entry = entries[ident]
        require(list(entry) == [m for m in CONVERSION_MEMBERS if
                                (m != 'field' or field) and (m != 'semantic_unit_by' or not unit)],
                'members of a conversion')
        require(entry['ref'] == refs[ident], 'catalog reference')
        require((entry['cluster'], entry['attribute'], entry.get('field'), entry['native_unit']) ==
                (cluster, attribute, field, native), 'Matter element and unit')
        require(SOURCE.match(entry['section']) and entry['section'].endswith(', ' + section), 'section')
        require(entry['semantic_unit'] == unit == canonical_units()[ident], 'unit of the element')
        require(entry.get('semantic_unit_by') == (None if unit else THRESHOLD_UNIT), 'unit of the tariff')
        expected = {'factor': factor, 'divisor': 1,
                    'to_source_rounding': 'exact' if places is None else 'nearest_ties_to_even',
                    'to_target_rounding': 'nearest_ties_to_even'}
        if constant:
            expected['divisor_constant'] = constant
        if places is not None:
            expected['to_source_decimal_places'] = places
        require(entry['conversion'] == expected, 'factor')
        require(entry['writable'] is writable is (ident in written), 'writable attribute')
        check_conversion_vector(entry)
        if ident in rows:
            value = rows[ident]['target']['value']
            require((value['conversion']['factor'], value['conversion']['divisor'], value['from_unit']) ==
                    (factor, 1, unit), 'the row has the same conversion')


def check_power_signs(d):
    rows = rows_by_id(d)
    catalog = catalog_attributes()
    signed = {ident for ident in list(QUANTITIES) + list(CODES) + list(BOOLEANS)
              if 'sign_rule' in rows[ident]['target']['value']['emission']}
    require(signed == set(POWER_SIGNS), 'exact set of signed power rows')
    for ident in POWER_SIGNS:
        value = rows[ident]['target']['value']
        require(value['emission']['sign_rule'] == {
            'reference': 'import_positive', 'sign_reference': 'infrastructure.relation.feeder_circuit',
            'unstated_reason': UNSTATED, 'source_sign_not_stated': value['emission']['absent']},
                'sign rule of a row')
        require(catalog[ident]['direction'] == 'signed' and
                catalog[ident]['sign_reference']['id'] == 'infrastructure.relation.feeder_circuit',
                'catalog direction')
        require(value['conversion']['factor'] == 1000, 'factor of the direction')
    for ident in ('storage.state.time_remaining', 'storage.state.time_to_full'):
        other = ident.replace('storage.state.', 'equipment.power.battery_')
        require(rows[ident]['target']['value']['emission'].get('only_without') == other,
                'one source of a battery time')
        require(target_ids(rows[ident]['target']) == target_ids(rows[other]['target']), 'same attribute')


def check_attribute_rules(d):
    # The rules of each attribute in order, the published value first.
    found = {}
    for entry in d['device_type_sources']['device_types']:
        for value in entry['declared_values']:
            if 'rules' not in value:
                continue
            key = (entry['name'], value.get('endpoint'), value['cluster_id'], value['attribute_id'])
            require(key not in found, 'one rule list per attribute')
            found[key] = (value['basis'], value['rules'])
    require(found == {key: (basis, rules) for key, (basis, rules) in ATTRIBUTE_RULES.items()},
            'the rules of each attribute')
    rows = rows_by_id(d)
    ruled = {rules[0]['element'] for _, rules in ATTRIBUTE_RULES.values()}
    for ident in ruled:
        require(rows[ident]['target']['value']['emission']['absent'] == 'declared_value',
                'the row of a ruled attribute takes the rules')
    capacity = rows['equipment.power.battery_capacity']['target']
    require(capacity['value']['emission']['absent'] == 'attribute_omitted' and
            capacity['value']['citation'].startswith(attribute_clause(PS, 0x0018)),
            'the rated capacity is left out')


def check_managed_parts(d):
    # Device Energy Management exists only with every mandatory value of the cluster.
    rows = rows_by_id(d)
    withheld = {ident for ident, row in rows.items() if row['kind'] == 'fact'
                and row['target']['cluster_id'] == DEM
                and row['target']['value']['emission']['absent'] == 'endpoint_withheld'}
    require(withheld == set(MANAGED_VALUES), 'the mandatory values of the cluster')
    entries = {e['name']: e for e in d['device_type_sources']['device_types']}
    found = {(name, number) for name, e in entries.items()
             for number, part in enumerate(e['endpoints']) if 'requires' in part}
    require(found == {*MANAGED_PARTS, FLOW_PART}, 'the parts that depend on published values')
    for (name, number), (subject, clause) in MANAGED_PARTS.items():
        part = entries[name]['endpoints'][number]
        require(part['device_type_list'][0]['DeviceType'] == 0x050D, 'an energy management part')
        require({k: part.get(k) for k in PART_MEMBERS} == {
            'when': 'the device publishes every mandatory energy.esa.* value of the cluster',
            'requires': MANAGED_VALUES, 'basis': 'design',
            'declared': 'The Device Energy Management part of %s is present only while the device '
                        'publishes energy.esa.type, energy.esa.can_generate, energy.esa.state, '
                        'energy.esa.minimum_power, energy.esa.maximum_power and '
                        'energy.esa.opt_out, the two powers with a stated direction.' % subject,
            'source': [LIBRARY + clause]}, 'presence of the part')


def check_generator_flow(d):
    rows = rows_by_id(d)
    require(GENERATOR_FLOW in rows, 'an observed generator flow mapping')
    row = rows[GENERATOR_FLOW]
    value = row['target']['value']
    require(value['from_unit'] == canonical_units()[GENERATOR_FLOW] == 'unit.kelvin' and
            value['to_unit'] == 'temperature-0.01-celsius' and
            value['representation']['kind'] == 'signed_integer', 'temperature wire type')
    require(value['emission'] == {
        'value_must_be_non_null': False, 'eligible_source_keys': 1,
        'required_dimension': GENERATOR, 'required_assertion': 'observed', 'absent': 'null',
    }, 'one observed quantity on its own generator')
    require(value['citation'] == attribute_clause(0x0402, 0) + '; ' + CORE +
            '7.19.2.9 Temperature Type; target design rounds to nearest ties to even',
            'temperature attribute, type and rounding basis')
    require([r['ref']['id'] for r in rows.values()
             if r['target']['device_type_id'] == 0x0302 or r['target']['cluster_id'] == 0x0402]
            == [GENERATOR_FLOW], 'only generator flow readout on the Temperature Sensor')
    require(row['loss'] == [{
        'kind': 'precision', 'source_items': [GENERATOR_FLOW],
        'description': 'rounding to 0.01 degree Celsius loses sub-step precision of the observed quantity',
        'reversible': False,
    }], 'irreversible wire rounding')

    entry = next(e for e in d['device_type_sources']['device_types'] if e['name'] == FLOW_PART[0])
    require(entry['resource'] == 'resource.heat_generator' and
            entry['composed_device_type_ids'] == [0x0011, 0x0510, 0x050D, 0x0302],
            'part of an existing generator resource')
    require([e['name'] for e in d['device_type_sources']['device_types'] if 'flow_projection' in e]
            == ['Heat Pump'], 'flow admission applies only to Heat Pump')
    require(entry.get('flow_projection') == {
        'basis': 'design',
        'parent_admission': 'admitted_flow_sensor_or_independent_existing_admission',
        'flow_only_parts': [0x0302],
        'lifecycle': {
            'eligible_sample': 'mount_or_update_current_value',
            'absent_with_present_measurement': 'retain_admitted_sensor_with_null',
            'absent_without_presence_evidence': 'retain_admitted_sensor_with_null',
            'measurement_withdrawal': 'clear_flow_admission_and_remove_sensor',
            'eligibility_loss': 'clear_flow_admission_and_remove_sensor',
            'resource_withdrawal': 'remove_parent_and_parts_and_clear_flow_admission',
            'rejected_cut': 'whole_document_no_payload_without_lifecycle_update',
        },
    }, 'flow admission and lifecycle for an existing generator')
    part = entry['endpoints'][FLOW_PART[1]]
    require({k: part.get(k) for k in PART_MEMBERS} == {
        'when': 'a current published generator has an eligible observed flow sample or retains '
                'flow admission through an admitted cut with no sample',
        'requires': [GENERATOR_FLOW], 'basis': 'design',
        'declared': 'The first eligible measured flow can establish the Heat Pump and its flow '
                    'water Temperature Sensor for the current published generator.',
        'source': [LIBRARY + '14.5.1 Heat Pump Architecture',
                   LIBRARY + '14.5.6 Device Type Requirements'],
    }, 'observed flow controls optional part presence')
    declarations = [v for v in entry['declared_values'] if v['device_type_id'] == 0x0302]
    require([(v['cluster_id'], v['attribute_id'], v['basis'], v.get('value')) for v in declarations] == [
        (0x001D, 4, 'design', [{'MfgCode': None, 'NamespaceID': 7, 'Tag': 1,
                                'Label': 'Flow water temperature'}]),
        (0x0402, 1, 'clause', None), (0x0402, 2, 'clause', None),
        (0x0402, 0xFFFC, 'clause', 0), (0x0402, 0xFFFD, 'clause', 6),
        (0x0003, 0, 'design', 0), (0x0003, 1, 'design', 0),
        (0x0003, 0xFFFC, 'clause', 0), (0x0003, 0xFFFD, 'clause', 6),
    ] and all('value' in v for v in declarations), 'exact flow sensor tag and read attributes')
    require(declarations[0]['source'] == [
        CORE + '9.5.6.5 TagList Attribute', CORE + '7.19.2.46 SemanticTagStruct Type',
        CORE + '9.2.9 Disambiguation', LIBRARY + '14.5.6.2 Element Requirements on Component Device Types',
        'Matter 1.6.1, Standard Namespaces, 8 Common Number Semantic Tag Namespace',
    ], 'qualified standard tag basis')


def check_zone_temperature_sensor(d):
    in_rows = [r for r in d['rows'] if 'alternate_target' in r]
    require([r['ref']['id'] for r in in_rows] == [ZONE_AIR], 'one alternate target for ambient air')
    row = in_rows[0]
    target = row['alternate_target']
    require(set(target) == {'device_type_id', 'cluster_id', 'attribute_id', 'value'} and
            target_ids(target) == (0x0302, 0x0402, 0), 'only Temperature Measurement.MeasuredValue')
    require(target_ids(row['target']) == (0x0301, 0x0201, 0), 'retain Thermostat.LocalTemperature')
    require(target['value'] == {
        'from_unit': 'unit.kelvin', 'to_unit': 'temperature-0.01-celsius',
        'conversion': {'algorithm': 'affine', 'factor': 100, 'divisor': 1, 'offset': -27315,
                       'rounding': 'nearest_ties_to_even'},
        'representation': {'kind': 'signed_integer', 'minimum': -27315, 'maximum': 32767,
                           'nullable': True},
        'emission': {'value_must_be_non_null': False, 'eligible_source_keys': 1,
                     'required_dimension': ZONE, 'required_assertion': 'observed',
                     'required_qualification': 'qualified', 'absent': 'null'},
        'citation': attribute_clause(0x0402, 0) + '; ' + CORE +
        '7.19.2.9 Temperature Type; target design rounds to nearest ties to even',
        'on_nonrepresentable': 'whole_document_no_payload',
    }, 'read-only exact zone conversion and admission')
    require(row['loss'] == [{
        'kind': 'precision', 'source_items': [ZONE_AIR],
        'description': 'the value is rounded to the nearest step of the target type',
        'reversible': False,
    }], 'shared irreversible precision loss')

    sensor = d['device_type_sources']['zone_temperature_sensor']
    require((sensor['basis'], sensor['resource'], sensor['element']) ==
            ('design', 'resource.zone', ZONE_AIR), 'temperature sensor subjects are exact zones')
    require(sensor['endpoint'] == {
        'device_type_list': [{'DeviceType': 0x0302, 'Revision': 3}],
        'server_list': [0x0003, 0x001D, 0x0402], 'client_list': [], 'parts_list': [],
    }, 'standalone leaf with the mandatory servers only')
    require(sensor['placement'] == {'parent_endpoint': 0, 'source': [
        CORE + '9.2.1 Endpoint Requirements', CORE + '9.2.8 Root Node Endpoint',
        LIBRARY + '1.1.7 Cluster Requirements', LIBRARY + '7.4.4 Cluster Requirements',
    ]}, 'root placement is a design within the base and sensor requirements')
    require(sensor['descriptor_tag'] == {
        'basis': 'design', 'attribute_id': 4, 'feature_map': 1,
        'value': [{'MfgCode': None, 'NamespaceID': 6, 'Tag': 4, 'Label': 'Zone {endpoint_number}'}],
        'source': [attribute_clause(0x001D, 4), CORE + '9.5.4.1 TagList Feature',
                   CORE + '7.19.2.46 SemanticTagStruct Type', CORE + '9.2.9 Disambiguation',
                   LIBRARY + '1.1.8 Element Requirements',
                   'Matter 1.6.1, Standard Namespaces, 7 Common Location Semantic Tag Namespace'],
    }, 'standard zone tag, no manufacturer namespace, unique local label')
    require(sensor['identify'] == {
        'basis': 'clause', 'accepted_command_list': [0], 'generated_command_list': [],
        'source': [attribute_clause(0x0003, 0), APP + '1.2.6.1 Identify Command'],
    }, 'Identify is local and is the only accepted command')
    declarations = sensor['declared_values']
    require([(target_ids(v), v['basis'], v.get('value')) for v in declarations] == [
        ((0x0302, 0x0402, 1), 'clause', None), ((0x0302, 0x0402, 2), 'clause', None),
        ((0x0302, 0x0402, 0xFFFC), 'clause', 0), ((0x0302, 0x0402, 0xFFFD), 'clause', 6),
        ((0x0302, 0x0003, 0), 'design', 0), ((0x0302, 0x0003, 1), 'design', 0),
        ((0x0302, 0x0003, 0xFFFC), 'clause', 0), ((0x0302, 0x0003, 0xFFFD), 'clause', 6),
    ] and all('value' in v and v['declared'].endswith('.') for v in declarations),
        'all mandatory application attributes have a source and no optional ones are added')
    for value in declarations:
        check_declared_source(value)


def check_zone_readout_lifecycle(d):
    sensor = d['device_type_sources']['zone_temperature_sensor']
    require(sensor['selection'] == {
        'order': ['admitted_thermostat', 'qualified_ambient_observation', 'withheld'],
        'thermostat_device_type_id': 0x0301,
        'thermostat_admission': 'existing_same_zone_feature_rules',
        'thermostat_input_failure': 'existing_thermostat_absence_and_refusal_rules',
        'ambient_admission': 'first_admitted_observed_sample_until_measurement_or_zone_withdrawal',
    }, 'only loss of admission permits fallback from the thermostat')
    require(sensor['identity'] == {
        'key': ['matter_node', 'zone_resource_id'], 'basis': 'design',
        'allocation': 'binding_owned', 'active_zone_role_change': 'same_endpoint_address',
        'temporary_projection_failure': 'preserve_address_reservation',
        'removed_endpoint': 'retire_address',
        'source': [CORE + '9.2.10 Dynamic Endpoint Allocation',
                   CORE + '9.2.11 Node Configuration Changes'],
    }, 'address is scoped to the node and exact zone while exposed')
    require(sensor['lifecycle'] == {
        'update': 'replace_current_value',
        'absent_in_admitted_cut': 'retain_endpoint_and_emit_null_if_previously_admitted',
        'expiry_or_unavailability': 'absent_when_confirmed_in_an_admitted_cut',
        'rejected_cut': 'whole_document_no_payload',
        'measurement_withdrawal': 'clear_ambient_admission_and_remove_sensor_if_mounted',
        'zone_withdrawal': 'remove_zone_endpoint_and_clear_ambient_admission',
    }, 'admitted absence is null, rejected cuts refuse and withdrawals clear eligibility')


def converted_value(document, ident, source, *, target='target'):
    """The Matter value of a published element, as its row states."""
    value = rows_by_id(document)[ident][target]['value']
    conversion = value['conversion']

    def code(symbol):
        # A code is keyed by the token or by the whole symbol.
        codes = conversion['codes']
        return codes[symbol] if symbol in codes else codes[ident + '.' + symbol]
    if conversion['algorithm'] == 'one_entry_per_code':
        return [code(s) for s in source]
    if conversion['algorithm'] == 'symbols_to_bits':
        return sum(code(s) for s in source)
    if conversion['algorithm'] == 'symbol_code':
        return code(source)
    if conversion['algorithm'] in ('boolean', 'text'):
        return source
    return round(Fraction(str(source)) * conversion['factor'] / conversion['divisor']
                 + conversion['offset'])


def apply_rules(document, rules, published):
    """The first rule whose input is published applies."""
    for step in rules:
        if 'element' in step:
            if step['element'] in published:
                return converted_value(document, step['element'], published[step['element']])
        elif 'while_any' not in step or any(
                c['element'] in published and published[c['element']] == c['is']
                for c in step['while_any']):
            return step['value']
    raise ValueError('no rule applies')


def endpoint_sources(document, name, number):
    """Mandatory attributes, elements and declared values of one endpoint."""
    entry = next(e for e in document['device_type_sources']['device_types'] if e['name'] == name)
    endpoint = entry['endpoints'][number]
    if name in ENERGY_DEVICES:
        return ENERGY_DEVICES[name][2][number][3], endpoint['elements'], endpoint_values(entry, number)
    device = endpoint['device_type_list'][0]['DeviceType']
    clusters = {}
    for part, cluster, attribute in MANDATORY[name][2]:
        if part == device and cluster != 0x001D:
            clusters.setdefault(cluster, []).append(attribute)
    elements = [i for i, r in rows_by_id(document).items() if r['kind'] == 'fact'
                and r['target']['device_type_id'] == device
                and r['target']['cluster_id'] in clusters]
    values = [v for v in entry['declared_values'] if v.get('device_type_id', device) == device]
    return clusters, elements, values


def attribute_value(document, key, elements, values, published):
    """(True, value) of one attribute, (False, None) where it is left out; no source raises."""
    rows = rows_by_id(document)
    fed = [i for i in elements if target_ids(rows[i]['target'])[1:] == key]
    declared = [v for v in values
                if (v['cluster_id'], v['attribute_id']) == key and 'field' not in v]
    if declared and 'rules' in declared[0]:
        return True, apply_rules(document, declared[0]['rules'], published)
    present = [i for i in fed if i in published]
    if present:
        return True, converted_value(document, present[0], published[present[0]])
    if declared:
        constant = next(m for m in ('value', 'values', 'cases', 'bits') if m in declared[0])
        return True, declared[0][constant]
    absent = {rows[i]['target']['value']['emission']['absent'] for i in fed}
    if absent == {'null'}:
        return True, None
    require(absent == {'attribute_omitted'}, 'an attribute without a value')
    return False, None


def endpoint_attributes(document, name, number, published):
    """The attributes of one endpoint, or None where it is withheld."""
    clusters, elements, values = endpoint_sources(document, name, number)
    attributes = {}
    for key in [(c, a) for c, wanted in clusters.items() for a in wanted]:
        try:
            present, value = attribute_value(document, key, elements, values, published)
        except ValueError:
            return None
        if present:
            attributes[key] = value
    return attributes


def endpoints_of(document, name, published):
    """The attributes of each endpoint that the published elements give this device.

    An endpoint that is withheld or absent has no entry.
    """
    entry = next(e for e in document['device_type_sources']['device_types'] if e['name'] == name)
    found = {}
    available = set(published)
    for number, endpoint in enumerate(entry['endpoints']):
        if set(endpoint.get('requires', [])) <= available:
            attributes = endpoint_attributes(document, name, number, published)
            if attributes is not None:
                found[number] = attributes
    return found


CHECKS = [check_attribute_rules, check_managed_parts, check_generator_flow, check_zone_temperature_sensor,
          check_zone_readout_lifecycle,
          check_unit_conversions, check_power_signs, check_zone_modes, check_dead_band, check_mode_tags, check_model, check_roster, check_dispositions, check_relations,
          check_source, check_target, check_phase, check_conversion,
          check_guards, check_loss, check_pilot, check_transformed_facts,
          check_transformed_operations, check_device_types, check_composition,
          check_required_qualifiers, check_pump_features, check_control_sequence_writes,
          check_shared_hot_water_mode, check_power_adjustment, check_required_features,
          check_energy_devices, check_power_modes, check_accuracy, check_accuracy_entries, check_signs,
          check_energy_facts, check_energy_operations, check_events]


class Matter161TargetTests(unittest.TestCase):
    def setUp(self):
        self.document = load(LEDGER)

    def reject(self, checker, path, replacement):
        # The valid positive control passes the same independent checker first.
        checker(self.document)
        # Only the containers on the path are copied, so the document stays intact.
        candidate = node = copy.copy(self.document)
        for key in path[:-1]:
            node[key] = copy.copy(node[key])
            node = node[key]
        node[path[-1]] = replacement
        with self.assertRaises(ValueError):
            checker(candidate)

    def index(self, ref=POSITIVE_REF, kind=None):
        return next(i for i, r in enumerate(self.document['rows'])
                    if r['ref'] == ref and (kind is None or r['kind'] == kind))

    def first(self, kind, outcome=None):
        return next(i for i, r in enumerate(self.document['rows'])
                    if r['kind'] == kind and
                    (outcome is None or r['disposition'] == outcome))

    def test_baseline_independent_checks(self):
        for checker in CHECKS:
            with self.subTest(check=checker.__name__):
                checker(self.document)

    def test_roster_covers_every_requested_catalog_kind(self):
        # Every kind is present, so no kind can be dropped by a derived roster.
        self.assertEqual({r['kind'] for r in self.document['rows']}, set(KINDS))
        self.assertEqual(len(self.document['rows']), len(items()))

    def test_historical_accounting_preserved(self):
        historical = load(HISTORICAL)
        self.assertEqual(self.document['historical_input'], HISTORICAL.name)
        kept = [r for r in self.document['rows']
                if r['kind'] in ('fact', 'capability', 'operation')]
        historical_ids = {json.dumps(row['ref'], sort_keys=True) for row in historical['rows']}
        matched = [row for row in kept if json.dumps(row['ref'], sort_keys=True) in historical_ids]
        extra = [row for row in kept if json.dumps(row['ref'], sort_keys=True) not in historical_ids]
        self.assertEqual(len(matched), len(historical['rows']))
        for old, new in zip(historical['rows'], matched):
            expected = copy.deepcopy(new)
            if expected['ref'] == POSITIVE_REF:
                # The phase association now cites its relation definition.
                # Offset and rounding cite the same exact milliampere conversion.
                del expected['relations']
                expected['reason'] = HISTORICAL_POSITIVE_REASON
                conversion = expected['target']['value']['conversion']
                self.assertEqual(conversion['offset'], 0)
                self.assertEqual(conversion['rounding'], 'exact')
                del conversion['offset']
                del conversion['rounding']
            elif expected['ref']['id'] in TRANSFORMED:
                # Mapped after the historical ledger, which keeps the unmapped row.
                del expected['target']
                if expected['ref']['id'] == ZONE_AIR:
                    del expected['alternate_target']
                expected['disposition'], expected['reason'] = UNMAPPED[:2]
                expected['loss'] = [{'kind': UNMAPPED[2], 'source_items': [expected['ref']['id']],
                                     'description': UNMAPPED[3], 'reversible': False}]
            self.assertEqual(old, expected)
        pilot = {'pv.accuracy.measured', 'pv.accuracy.ratio_maximum',
                 'infrastructure.accuracy.measured', 'infrastructure.accuracy.ratio_maximum',
                 'storage.limit.charge_current', 'storage.limit.discharge_current'}
        ep01_pv_accuracy = {
            'pv.accuracy.measured_minimum_active_current',
            'pv.accuracy.measured_maximum_active_current',
            'pv.accuracy.range_minimum_active_current',
            'pv.accuracy.range_maximum_active_current',
            'pv.accuracy.measured_minimum_active_power',
            'pv.accuracy.measured_maximum_active_power',
            'pv.accuracy.range_minimum_active_power',
            'pv.accuracy.range_maximum_active_power',
        }
        cr02_accuracy = {
            'infrastructure.accuracy.measured_minimum_active_current',
            'infrastructure.accuracy.measured_maximum_active_current',
            'infrastructure.accuracy.range_minimum_active_current',
            'infrastructure.accuracy.range_maximum_active_current',
            'infrastructure.accuracy.measured_minimum_active_power',
            'infrastructure.accuracy.measured_maximum_active_power',
            'infrastructure.accuracy.range_minimum_active_power',
            'infrastructure.accuracy.range_maximum_active_power',
            'evse.accuracy.measured',
            'evse.accuracy.ratio_maximum',
            'evse.accuracy.measured_minimum_active_current',
            'evse.accuracy.measured_maximum_active_current',
            'evse.accuracy.range_minimum_active_current',
            'evse.accuracy.range_maximum_active_current',
            'evse.accuracy.measured_minimum_active_power',
            'evse.accuracy.measured_maximum_active_power',
            'evse.accuracy.range_minimum_active_power',
            'evse.accuracy.range_maximum_active_power',
            'storage.accuracy.measured',
            'storage.accuracy.ratio_maximum',
            'storage.accuracy.measured_minimum_active_current',
            'storage.accuracy.measured_maximum_active_current',
            'storage.accuracy.range_minimum_active_current',
            'storage.accuracy.range_maximum_active_current',
            'storage.accuracy.measured_minimum_active_power',
            'storage.accuracy.measured_maximum_active_power',
            'storage.accuracy.range_minimum_active_power',
            'storage.accuracy.range_maximum_active_power',
        }
        room = {
            'thermal.capability.read.room',
            'thermal.room.capability_set_occupied_cooling',
            'thermal.room.capability_set_occupied_heating',
            'thermal.room.capability_set_temperature',
            'thermal.room.capability_set_zone_cooling_mode',
            'thermal.room.capability_set_zone_mode',
            'thermal.room.limit_absolute_maximum_cooling_setpoint',
            'thermal.room.limit_absolute_maximum_heating_setpoint',
            'thermal.room.limit_absolute_minimum_cooling_setpoint',
            'thermal.room.limit_absolute_minimum_heating_setpoint',
            'thermal.room.limit_maximum_cooling_setpoint',
            'thermal.room.limit_maximum_heating_setpoint',
            'thermal.room.limit_minimum_cooling_setpoint',
            'thermal.room.limit_minimum_heating_setpoint',
            'thermal.room.limit_setpoint_step',
            'thermal.room.measurement_air_temperature',
            'thermal.room.mode_zone',
            'thermal.room.mode_zone_cooling',
            'thermal.room.operation_set_occupied_cooling',
            'thermal.room.operation_set_occupied_heating',
            'thermal.room.operation_set_temperature',
            'thermal.room.operation_set_zone_cooling_mode',
            'thermal.room.operation_set_zone_mode',
            'thermal.room.setpoint_occupied_cooling',
            'thermal.room.setpoint_occupied_heating',
            'thermal.room.setpoint_temperature_setpoint',
        }
        new_facts = {
            "infrastructure.ac.apparent_current",
            "infrastructure.ac.harmonic_current",
            "infrastructure.ac.harmonic_phase",
            "infrastructure.ac.neutral_current",
            "infrastructure.ac.phase_power_factor",
            "infrastructure.ac.reactive_current",
            "infrastructure.energy.apparent_export",
            "infrastructure.energy.apparent_import",
            "infrastructure.energy.phase_export",
            "infrastructure.energy.phase_import",
            "infrastructure.energy.reactive_export",
            "infrastructure.energy.reactive_import",
            "infrastructure.limit.pv_curtailment_factor",
            "infrastructure.load.active_power",
            "infrastructure.load.energy_consumed",
            "infrastructure.load.energy_produced",
            "infrastructure.load.phase_active_power",
            "infrastructure.meter.apparent_power_threshold",
            "infrastructure.meter.kind",
            "infrastructure.meter.point_of_delivery",
            "infrastructure.meter.power_threshold",
            "infrastructure.meter.power_threshold_source",
            "infrastructure.meter.protocol_version",
            "infrastructure.mgcp.ac_current",
            "infrastructure.mgcp.actor",
            "infrastructure.mgcp.committed_power_plan",
            "infrastructure.mgcp.per",
            "infrastructure.mgcp.slots",
            "infrastructure.mgcp.use_case_name",
            "infrastructure.mgcp.use_case_version",
            "infrastructure.mgcp.value_range_min",
            "infrastructure.mgcp.value_source",
            "infrastructure.mpc.ac_power",
            "infrastructure.mpc.ac_voltage",
            "infrastructure.mpc.actor",
            "infrastructure.mpc.one",
            "infrastructure.mpc.per",
            "infrastructure.mpc.slots",
            "infrastructure.mpc.use_case_name",
            "infrastructure.mpc.use_case_version",
            "infrastructure.mpc.value_range_min",
            "infrastructure.mpc.value_state",
            "infrastructure.status.supply_condition",
            "pv.ac.phase_energy_exported",
            "pv.ac.phase_energy_imported",
            "pv.ac.phase_power_factor",
            "pv.configuration.grid_code",
            "pv.dc.aggregate_energy",
            "pv.energy.apparent_exported",
            "pv.energy.apparent_imported",
            "pv.energy.consumed",
            "pv.energy.reactive_exported",
            "pv.energy.reactive_imported",
            "pv.energy.yield_history",
            "pv.moi.ac_yield_day",
            "pv.moi.ac_yield_day_historical",
            "pv.moi.ac_yield_month",
            "pv.moi.ac_yield_month_historical",
            "pv.moi.ac_yield_total",
            "pv.moi.ac_yield_year",
            "pv.moi.ac_yield_year_historical",
            "pv.moi.actor",
            "pv.moi.device_code",
            "pv.moi.device_name",
            "pv.moi.ec1",
            "pv.moi.hardware_revision",
            "pv.moi.manufacturer_label",
            "pv.moi.moi_016b",
            "pv.moi.moi_018",
            "pv.moi.moi_022",
            "pv.moi.serial_number",
            "pv.moi.software_revision",
            "pv.moi.timestamp",
            "pv.moi.use_case_name",
            "pv.moi.use_case_version",
            "pv.moi.vendor_code",
            "pv.moi.vendor_name",
            "pv.mps.actor",
            "pv.mps.ec1",
            "pv.mps.use_case_name",
            "pv.mps.use_case_version",
            "pv.nameplate.apparent_consumption_nominal_maximum",
            "pv.nameplate.apparent_production_nominal_maximum",
            "pv.nameplate.consumption_nominal_maximum",
            "pv.nameplate.peak_power",
            "pv.nameplate.production_nominal_maximum",
            "pv.status.battery_availability",
            "pv.status.failure_states",
            "pv.status.functional_states",
            "pv.status.grid_connection",
            "pv.status.string_availability",
            "pv.string.azimuth",
            "pv.string.current",
            "pv.string.insulation_resistance",
            "pv.string.power",
            "pv.string.temperature",
            "pv.string.tilt",
            "pv.string.voltage",
            "pv.system.active_power",
            "pv.vapd.ac_power_total",
            "pv.vapd.ac_yield_total",
            "pv.vapd.actor",
            "pv.vapd.ec1",
            "pv.vapd.use_case_name",
            "pv.vapd.use_case_version",
            "pv.vapd.vapd_004",
        }
        storage_rows = {
            "storage.capability.set_ac_charge_power_limit",
            "storage.capability.set_ac_discharge_power_limit",
            "storage.capability.set_ac_power",
            "storage.capability.set_control_mode",
            "storage.capability.set_dc_charge_power_limit",
            "storage.capability.set_dc_discharge_power_limit",
            "storage.capability.set_dc_power",
            "storage.capability.set_default_ac_power",
            "storage.capability.set_default_dc_power",
            "storage.capability.set_default_pcc_power",
            "storage.capability.set_failsafe_ac_power",
            "storage.capability.set_failsafe_dc_power",
            "storage.capability.set_failsafe_duration_minimum",
            "storage.capability.set_failsafe_pcc_power",
            "storage.capability.set_pcc_power",
            "storage.capacity.full_charge",
            "storage.capacity.remaining",
            "storage.cob.actor",
            "storage.cob.ec1",
            "storage.cob.heartbeat_counter",
            "storage.cob.heartbeat_timeout",
            "storage.cob.heartbeat_timestamp",
            "storage.cob.use_case_name",
            "storage.cob.use_case_version",
            "storage.configuration.battery_type",
            "storage.configuration.control_mode",
            "storage.configuration.default_ac_power",
            "storage.configuration.default_dc_power",
            "storage.configuration.default_pcc_power",
            "storage.configuration.failsafe_ac_power",
            "storage.configuration.failsafe_dc_power",
            "storage.configuration.failsafe_duration_minimum",
            "storage.configuration.failsafe_pcc_power",
            "storage.configuration.maximum_cycles_per_day",
            "storage.interface.ac_power",
            "storage.limit.ac_charge_power",
            "storage.limit.ac_discharge_power",
            "storage.limit.dc_charge_power",
            "storage.limit.dc_discharge_power",
            "storage.mob.actor",
            "storage.mob.device_code",
            "storage.mob.device_name",
            "storage.mob.ec1",
            "storage.mob.hardware_revision",
            "storage.mob.manufacturer_label",
            "storage.mob.moi_016b",
            "storage.mob.moi_018",
            "storage.mob.moi_022",
            "storage.mob.serial_number",
            "storage.mob.software_revision",
            "storage.mob.timestamp",
            "storage.mob.use_case_name",
            "storage.mob.use_case_version",
            "storage.mob.vendor_code",
            "storage.mob.vendor_name",
            "storage.nameplate.ac_charge_power_maximum",
            "storage.nameplate.ac_charge_power_nominal_maximum",
            "storage.nameplate.ac_charge_power_nominal_minimum",
            "storage.nameplate.ac_discharge_power_maximum",
            "storage.nameplate.ac_discharge_power_nominal_maximum",
            "storage.nameplate.ac_discharge_power_nominal_minimum",
            "storage.nameplate.dc_charge_power_maximum",
            "storage.nameplate.dc_discharge_power_maximum",
            "storage.nameplate.time_to_ac_charge_power_maximum",
            "storage.nameplate.time_to_ac_discharge_power_maximum",
            "storage.operation.set_ac_charge_power_limit",
            "storage.operation.set_ac_discharge_power_limit",
            "storage.operation.set_ac_power",
            "storage.operation.set_control_mode",
            "storage.operation.set_dc_charge_power_limit",
            "storage.operation.set_dc_discharge_power_limit",
            "storage.operation.set_dc_power",
            "storage.operation.set_default_ac_power",
            "storage.operation.set_default_dc_power",
            "storage.operation.set_default_pcc_power",
            "storage.operation.set_failsafe_ac_power",
            "storage.operation.set_failsafe_dc_power",
            "storage.operation.set_failsafe_duration_minimum",
            "storage.operation.set_failsafe_pcc_power",
            "storage.operation.set_pcc_power",
            "storage.setpoint.ac_power",
            "storage.setpoint.active",
            "storage.setpoint.dc_power",
            "storage.setpoint.duration",
            "storage.setpoint.pcc_power",
            "storage.state.cycle_count",
            "storage.status.charge_direction",
            "storage.status.charge_faults",
            "storage.status.charge_level",
            "storage.status.faults",
            "storage.status.replacement_needed",
            "storage.status.state",
            "storage.system.ac_power",
            "storage.system.energy_charged",
            "storage.system.energy_discharged",
            "storage.system.state_of_charge",
            "storage.vabd.actor",
            "storage.vabd.ec1",
            "storage.vabd.use_case_name",
            "storage.vabd.use_case_version",
            "storage.vabd.vabd_005",
        }
        evse_rows = {
            'evse.status.state',
            'evse.status.supply',
            'evse.status.fault_cause',
            'evse.limit.charging_enabled_until',
            'evse.limit.allocated_current_expiry',
            'evse.limit.discharging_enabled_until',
            'evse.limit.minimum_charge_current',
            'evse.limit.maximum_discharge_current',
            'evse.limit.user_maximum_charge_current',
            'evse.limit.failsafe_current',
            'evse.limit.recommended_current_phase',
            'evse.limit.allocated_current_phase_active',
            'evse.limit.recommended_current_phase_active',
            'evse.capability.change_vehicle_incentives',
            'evse.capability.change_vehicle_power_curve',
            'evse.capability.change_vehicle_tariff_description',
            'evse.capability.read.vehicle_charging_demand',
            'evse.capability.read.vehicle_charging_plan',
            'evse.capability.read.vehicle_incentives',
            'evse.capability.read.vehicle_power_curve',
            'evse.capability.read.vehicle_tariff_description',
            'evse.coordination.curve.duration',
            'evse.coordination.curve.end',
            'evse.coordination.curve.maximum_power',
            'evse.coordination.curve.nominal_power',
            'evse.coordination.curve.records',
            'evse.coordination.curve.removed_slots',
            'evse.coordination.curve.slot_count_max',
            'evse.coordination.curve.slot_present',
            'evse.coordination.tariff.boundary_records',
            'evse.coordination.tariff.incentive_records',
            'evse.coordination.tariff.interval_records',
            'evse.coordination.tariff.max_boundaries_per_tier',
            'evse.coordination.tariff.max_incentives_per_tier',
            'evse.coordination.tariff.max_tiers_per_tariff',
            'evse.coordination.tariff.slot_count_max',
            'evse.coordination.tariff.slot_ids_supported',
            'evse.coordination.tariff.tier_records',
            'evse.coordination.curve.slot_record',
            'evse.coordination.curve.slots_present',
            'evse.coordination.curve.start',
            'evse.coordination.curve.update_requested',
            'evse.coordination.demand.end',
            'evse.coordination.demand.maximum_energy',
            'evse.coordination.demand.minimum_energy',
            'evse.coordination.demand.optimum_energy',
            'evse.coordination.demand.start',
            'evse.coordination.key.boundary',
            'evse.coordination.key.incentive',
            'evse.coordination.key.series',
            'evse.coordination.key.series_slot',
            'evse.coordination.key.tariff',
            'evse.coordination.key.tier',
            'evse.coordination.key.time_slot',
            'evse.coordination.key.time_table',
            'evse.coordination.peer.counter',
            'evse.coordination.peer.last_error_code',
            'evse.coordination.peer.operating_state',
            'evse.coordination.peer.timeout',
            'evse.coordination.peer.timestamp',
            'evse.coordination.plan.duration',
            'evse.coordination.plan.end',
            'evse.coordination.plan.maximum_power',
            'evse.coordination.plan.minimum_power',
            'evse.coordination.plan.nominal_power',
            'evse.coordination.plan.slot_order',
            'evse.coordination.plan.start',
            'evse.coordination.tariff.absolute_cost',
            'evse.coordination.tariff.absolute_cost_per_energy',
            'evse.coordination.tariff.boundary_kind',
            'evse.coordination.tariff.carbon_intensity',
            'evse.coordination.tariff.currency',
            'evse.coordination.tariff.description_present',
            'evse.coordination.tariff.description_record',
            'evse.coordination.tariff.incentive_kind',
            'evse.coordination.tariff.lower_count',
            'evse.coordination.tariff.lower_energy',
            'evse.coordination.tariff.lower_power',
            'evse.coordination.tariff.relative_cost',
            'evse.coordination.tariff.renewable_ratio',
            'evse.coordination.tariff.slot_end',
            'evse.coordination.tariff.slot_start',
            'evse.coordination.tariff.tier_kind',
            'evse.coordination.tariff.update_requested',
            'evse.coordination.tariff.upper_count',
            'evse.coordination.tariff.upper_energy',
            'evse.coordination.tariff.upper_power',
            'evse.coordination.tariff.values_present',
            'evse.coordination.tariff.values_record',
            'evse.operation.change_vehicle_incentives',
            'evse.operation.change_vehicle_power_curve',
            'evse.operation.change_vehicle_tariff_description',
            'evse.limit.vehicle_minimum_current_phase',
            'evse.limit.vehicle_maximum_current_phase',
            'evse.configuration.randomization_delay_window',
            'evse.mode',
            'evse.mode_supported',
            'evse.ac.total_active_power',
            'evse.ac.connected_phases',
            'evse.energy.lifetime_exported',
            'evse.session.identifier',
            'evse.session.start',
            'evse.session.duration',
            'evse.energy.session_discharged',
            'evse.session.rfid_token',
            'evse.session.communication_standard',
            'evse.session.asymmetric_charging',
            'evse.demand.minimum_energy',
            'evse.demand.optimal_energy',
            'evse.demand.maximum_energy',
            'evse.demand.departure_time',
            'evse.summary.energy_grid',
            'evse.summary.energy_self_produced',
            'evse.summary.self_produced_ratio',
            'evse.summary.cost',
            'evse.summary.currency',
            'evse.summary.end',
            'evse.target.schedule_count',
            'evse.target.days',
            'evse.target.time_of_day',
            'evse.target.state_of_charge',
            'evse.target.added_energy',
            'evse.target.next_start',
            'evse.target.next_target_time',
            'evse.target.next_required_energy',
            'evse.target.next_state_of_charge',
            'evse.vehicle.approximate_efficiency',
            'evse.vehicle.state_of_charge',
            'evse.vehicle.battery_capacity',
            'evse.vehicle.state_of_health',
            'evse.vehicle.travel_range',
            'evse.vehicle.identifier',
            'evse.vehicle.minimum_power',
            'evse.vehicle.maximum_power',
            'evse.vehicle.standby_power',
            'evse.vehicle.sleep',
            'evse.vehicle.connection',
            'evse.vehicle.ac_power',
            'evse.operation.set_supply',
            'evse.operation.set_allocated_current_with_expiry',
            'evse.operation.set_user_maximum_charge_current',
            'evse.operation.set_randomization_delay_window',
            'evse.operation.set_vehicle_efficiency',
            'evse.operation.set_target',
            'evse.operation.clear_targets',
            'evse.operation.set_evse_mode',
            'evse.operation.set_allocated_current_phase',
            'evse.operation.set_recommended_current_phase',
            'evse.operation.set_failsafe_current',
            'evse.capability.set_supply',
            'evse.capability.set_allocated_current_with_expiry',
            'evse.capability.set_user_maximum_charge_current',
            'evse.capability.set_randomization_delay_window',
            'evse.capability.set_vehicle_efficiency',
            'evse.capability.set_target',
            'evse.capability.clear_targets',
            'evse.capability.set_evse_mode',
            'evse.capability.set_allocated_current_phase',
            'evse.capability.set_recommended_current_phase',
            'evse.capability.set_failsafe_current',
            'evse.capability.read.vehicle',
            'evse.cevc.actor',
            'evse.cevc.brand_name',
            'evse.cevc.cevc_001',
            'evse.cevc.cevc_007',
            'evse.cevc.cevc_012',
            'evse.cevc.cevc_015',
            'evse.cevc.cevc_023',
            'evse.cevc.cevc_028',
            'evse.cevc.cevc_054',
            'evse.cevc.device_code',
            'evse.cevc.earliest_time_series_start_time',
            'evse.cevc.electrical_connection_id',
            'evse.cevc.hardware_revision',
            'evse.cevc.heartbeat_counter',
            'evse.cevc.heartbeat_timeout',
            'evse.cevc.heartbeat_timestamp',
            'evse.cevc.incentive_slot',
            'evse.cevc.incentive_slot_constraints',
            'evse.cevc.incentive_table',
            'evse.cevc.incentive_table_constraints',
            'evse.cevc.incentive_table_description',
            'evse.cevc.manufacturer_label',
            'evse.cevc.measurement_id',
            'evse.cevc.operating_state',
            'evse.cevc.permitted_value_set',
            'evse.cevc.scope_type',
            'evse.cevc.serial_number',
            'evse.cevc.slot_count_max',
            'evse.cevc.slot_count_min',
            'evse.cevc.slot_duration_min',
            'evse.cevc.slot_value_max',
            'evse.cevc.slot_value_min',
            'evse.cevc.slot_value_step_size',
            'evse.cevc.software_revision',
            'evse.cevc.tariff_constraints',
            'evse.cevc.tariff_description',
            'evse.cevc.tier',
            'evse.cevc.time_period',
            'evse.cevc.time_series_constraints_data',
            'evse.cevc.time_series_description_data',
            'evse.cevc.time_series_id',
            'evse.cevc.time_series_slot',
            'evse.cevc.time_series_type',
            'evse.cevc.time_series_writeable',
            'evse.cevc.unit',
            'evse.cevc.use_case_name',
            'evse.cevc.use_case_version',
            'evse.cevc.vendor_code',
            'evse.cevc.vendor_name',
            'evse.evcc.actor',
            'evse.evcc.brand_name',
            'evse.evcc.device_code',
            'evse.evcc.device_name',
            'evse.evcc.electrical_connection_id',
            'evse.evcc.evcc_006',
            'evse.evcc.evcc_007',
            'evse.evcc.evcc_017',
            'evse.evcc.evcc_018',
            'evse.evcc.evcc_019',
            'evse.evcc.hardware_revision',
            'evse.evcc.identification_id',
            'evse.evcc.identification_value',
            'evse.evcc.iso15118',
            'evse.evcc.key_id',
            'evse.evcc.key_name',
            'evse.evcc.manufacturer_description',
            'evse.evcc.manufacturer_label',
            'evse.evcc.measurement_id',
            'evse.evcc.one',
            'evse.evcc.operating_state',
            'evse.evcc.parameter_id',
            'evse.evcc.permitted_value_set',
            'evse.evcc.scope_type',
            'evse.evcc.serial_number',
            'evse.evcc.software_revision',
            'evse.evcc.use_case_name',
            'evse.evcc.use_case_version',
            'evse.evcc.value_type',
            'evse.evcc.vendor_code',
            'evse.evcc.vendor_name',
            'evse.evcem.ac_measured_phases',
            'evse.evcem.ac_measurement_variant',
            'evse.evcem.actor',
            'evse.evcem.brand_name',
            'evse.evcem.current',
            'evse.evcem.device_code',
            'evse.evcem.electrical_connection_id',
            'evse.evcem.hardware_revision',
            'evse.evcem.manufacturer_label',
            'evse.evcem.measurement_constraints_data',
            'evse.evcem.measurement_id',
            'evse.evcem.measurement_type',
            'evse.evcem.parameter_id',
            'evse.evcem.permitted_value_set',
            'evse.evcem.scope_type',
            'evse.evcem.serial_number',
            'evse.evcem.software_revision',
            'evse.evcem.timestamp',
            'evse.evcem.use_case_name',
            'evse.evcem.use_case_version',
            'evse.evcem.value_range_min',
            'evse.evcem.value_source',
            'evse.evcem.vendor_code',
            'evse.evcem.vendor_name',
            'evse.evcem.voltage_type',
            'evse.evcs.actor',
            'evse.evcs.bill_constraints_data',
            'evse.evcs.bill_data',
            'evse.evcs.bill_description_data',
            'evse.evcs.bill_writeable',
            'evse.evcs.brand_name',
            'evse.evcs.device_code',
            'evse.evcs.electrical_connection_id',
            'evse.evcs.evcs_009',
            'evse.evcs.hardware_revision',
            'evse.evcs.manufacturer_label',
            'evse.evcs.permitted_value_set',
            'evse.evcs.position',
            'evse.evcs.position_count_max',
            'evse.evcs.position_count_min',
            'evse.evcs.scope_type',
            'evse.evcs.serial_number',
            'evse.evcs.software_revision',
            'evse.evcs.supported_bill_type',
            'evse.evcs.total',
            'evse.evcs.use_case_name',
            'evse.evcs.use_case_version',
            'evse.evcs.vendor_code',
            'evse.evcs.vendor_name',
            'evse.evsecc.actor',
            'evse.evsecc.brand_name',
            'evse.evsecc.device_code',
            'evse.evsecc.device_name',
            'evse.evsecc.electrical_connection_id',
            'evse.evsecc.hardware_revision',
            'evse.evsecc.manufacturer_label',
            'evse.evsecc.operating_state',
            'evse.evsecc.permitted_value_set',
            'evse.evsecc.scope_type',
            'evse.evsecc.serial_number',
            'evse.evsecc.software_revision',
            'evse.evsecc.use_case_name',
            'evse.evsecc.use_case_version',
            'evse.evsecc.vendor_code',
            'evse.evsecc.vendor_name',
            'evse.evsoc.actor',
            'evse.evsoc.brand_name',
            'evse.evsoc.characteristic_context',
            'evse.evsoc.commodity_type',
            'evse.evsoc.current',
            'evse.evsoc.device_code',
            'evse.evsoc.electrical_connection_id',
            'evse.evsoc.evsoc_002',
            'evse.evsoc.hardware_revision',
            'evse.evsoc.manufacturer_label',
            'evse.evsoc.measurement_constraints_data',
            'evse.evsoc.measurement_id',
            'evse.evsoc.measurement_type',
            'evse.evsoc.permitted_value_set',
            'evse.evsoc.scope_type',
            'evse.evsoc.serial_number',
            'evse.evsoc.software_revision',
            'evse.evsoc.timestamp',
            'evse.evsoc.use_case_name',
            'evse.evsoc.use_case_version',
            'evse.evsoc.value_range_min',
            'evse.evsoc.value_source',
            'evse.evsoc.value_state',
            'evse.evsoc.vendor_code',
            'evse.evsoc.vendor_name',
            'evse.opev.actor',
            'evse.opev.brand_name',
            'evse.opev.device_code',
            'evse.opev.electrical_connection_id',
            'evse.opev.hardware_revision',
            'evse.opev.heartbeat_counter',
            'evse.opev.heartbeat_timeout',
            'evse.opev.heartbeat_timestamp',
            'evse.opev.is_limit_changeable',
            'evse.opev.last_error_code',
            'evse.opev.limit_category',
            'evse.opev.limit_type',
            'evse.opev.load_control_limit_data',
            'evse.opev.load_control_limit_description_data',
            'evse.opev.manufacturer_label',
            'evse.opev.measurement_id',
            'evse.opev.opev_004',
            'evse.opev.parameter_id',
            'evse.opev.permitted_value_set',
            'evse.opev.scale',
            'evse.opev.scope_type',
            'evse.opev.serial_number',
            'evse.opev.software_revision',
            'evse.opev.unit',
            'evse.opev.use_case_name',
            'evse.opev.use_case_version',
            'evse.opev.vendor_code',
            'evse.opev.vendor_name',
            'evse.oscev.actor',
            'evse.oscev.brand_name',
            'evse.oscev.device_code',
            'evse.oscev.electrical_connection_id',
            'evse.oscev.hardware_revision',
            'evse.oscev.heartbeat_counter',
            'evse.oscev.heartbeat_timeout',
            'evse.oscev.heartbeat_timestamp',
            'evse.oscev.is_limit_changeable',
            'evse.oscev.limit_category',
            'evse.oscev.limit_type',
            'evse.oscev.load_control_limit_data',
            'evse.oscev.load_control_limit_description_data',
            'evse.oscev.manufacturer_label',
            'evse.oscev.measurement_id',
            'evse.oscev.operating_state',
            'evse.oscev.parameter_id',
            'evse.oscev.permitted_value_set',
            'evse.oscev.scale',
            'evse.oscev.scope_type',
            'evse.oscev.serial_number',
            'evse.oscev.software_revision',
            'evse.oscev.unit',
            'evse.oscev.use_case_name',
            'evse.oscev.use_case_version',
            'evse.oscev.vendor_code',
            'evse.oscev.vendor_name',
        }
        energy_rows = {
            "energy.capability.adjust_power",
            "energy.capability.adjust_start_time",
            "energy.capability.modify_series_slot",
            "energy.capability.read.subject",
            "energy.capability.schedule_sequence",
            "energy.capability.set_consumption_failsafe",
            "energy.capability.set_consumption_limit",
            "energy.capability.set_energy_balance",
            "energy.capability.set_esa_mode",
            "energy.capability.set_esa_state",
            "energy.capability.set_low_power_sensitivity",
            "energy.capability.set_production_failsafe",
            "energy.capability.set_production_limit",
            "energy.capability.set_sequence_state",
            "energy.esa.adjustment_cause",
            "energy.esa.adjustment_end_cause",
            "energy.esa.adjustment_maximum_duration",
            "energy.esa.adjustment_maximum_power",
            "energy.esa.adjustment_minimum_duration",
            "energy.esa.adjustment_minimum_power",
            "energy.esa.can_generate",
            "energy.esa.maximum_power",
            "energy.esa.minimum_power",
            "energy.esa.mode",
            "energy.esa.mode_supported",
            "energy.esa.opt_out",
            "energy.esa.request_cause",
            "energy.esa.requested_duration",
            "energy.esa.requested_power",
            "energy.esa.state",
            "energy.esa.type",
            "energy.heartbeat.status",
            "energy.heartbeat.timeout",
            "energy.limit.consumption_active",
            "energy.limit.consumption_active_power",
            "energy.limit.consumption_duration",
            "energy.limit.consumption_failsafe_duration_minimum",
            "energy.limit.consumption_failsafe_power",
            "energy.limit.production_active",
            "energy.limit.production_active_power",
            "energy.limit.production_duration",
            "energy.limit.production_failsafe_duration_minimum",
            "energy.limit.production_failsafe_power",
            "energy.limit.state",
            "energy.manager.state",
            "energy.nameplate.consumption_contractual_maximum",
            "energy.nameplate.consumption_nominal_maximum",
            "energy.nameplate.production_contractual_maximum",
            "energy.nameplate.production_nominal_maximum",
            "energy.operation.adjust_power",
            "energy.operation.adjust_start_time",
            "energy.operation.modify_series_slot",
            "energy.operation.schedule_sequence",
            "energy.operation.set_consumption_failsafe",
            "energy.operation.set_consumption_limit",
            "energy.operation.set_energy_balance",
            "energy.operation.set_esa_mode",
            "energy.operation.set_esa_state",
            "energy.operation.set_low_power_sensitivity",
            "energy.operation.set_production_failsafe",
            "energy.operation.set_production_limit",
            "energy.operation.set_sequence_state",
            "energy.preference.balance_label",
            "energy.preference.balance_step",
            "energy.preference.current_balance",
            "energy.preference.low_power_sensitivity",
            "energy.preference.priorities",
            "energy.sequence.active_duration_maximum",
            "energy.sequence.active_duration_minimum",
            "energy.sequence.earliest_start",
            "energy.sequence.latest_end",
            "energy.sequence.pausable",
            "energy.sequence.pause_duration_maximum",
            "energy.sequence.pause_duration_minimum",
            "energy.sequence.scheduled_start",
            "energy.sequence.slot_duration",
            "energy.sequence.slot_power_expected",
            "energy.sequence.slot_power_maximum",
            "energy.sequence.slot_power_minimum",
            "energy.sequence.state",
            "energy.sequence.stoppable",
            "energy.series.constraint_maximum_slots",
            "energy.series.constraint_minimum_slot_duration",
            "energy.series.constraint_slot_value_step",
            "energy.series.earliest_start",
            "energy.series.end",
            "energy.series.identifier",
            "energy.series.latest_end",
            "energy.series.pausable",
            "energy.series.slot_adjustment_maximum_duration",
            "energy.series.slot_adjustment_maximum_power",
            "energy.series.slot_adjustment_minimum_duration",
            "energy.series.slot_adjustment_minimum_power",
            "energy.series.slot_default_duration",
            "energy.series.slot_duration",
            "energy.series.slot_elapsed",
            "energy.series.slot_energy_nominal",
            "energy.series.slot_maximum_duration",
            "energy.series.slot_maximum_pause",
            "energy.series.slot_minimum_duration",
            "energy.series.slot_minimum_pause",
            "energy.series.slot_pausable",
            "energy.series.slot_power_maximum",
            "energy.series.slot_power_minimum",
            "energy.series.slot_power_nominal",
            "energy.series.slot_remaining",
            "energy.series.slot_start",
            "energy.series.slot_state",
            "energy.series.start",
            "energy.series.update_reason",
        }
        qu08_energy = {
            "energy.capability.read.tariff",
            "energy.capability.set_direct_control_activity_state",
            "energy.capability.set_direct_control_energy",
            "energy.capability.set_direct_control_energy_mode",
            "energy.capability.set_direct_control_power",
            "energy.capability.set_local_generation_available",
            "energy.capability.write_incentive_slot",
            "energy.direct_control.activity_state",
            "energy.direct_control.energy",
            "energy.direct_control.energy_mode",
            "energy.direct_control.energy_unit",
            "energy.direct_control.is_activity_state_changeable",
            "energy.direct_control.is_energy_changeable",
            "energy.direct_control.is_energy_mode_changeable",
            "energy.direct_control.is_power_changeable",
            "energy.direct_control.positive_energy_direction",
            "energy.direct_control.power",
            "energy.direct_control.power_unit",
            "energy.direct_control.sequence_id",
            "energy.direct_control.timestamp",
            "energy.grid.carbon_intensity",
            "energy.grid.carbon_level",
            "energy.grid.end",
            "energy.grid.local_carbon_intensity",
            "energy.grid.local_carbon_level",
            "energy.grid.local_generation_available",
            "energy.grid.start",
            "energy.incentive.boundary_lower",
            "energy.incentive.boundary_upper",
            "energy.incentive.co2_intensity",
            "energy.incentive.incentive_kind",
            "energy.incentive.incentive_value",
            "energy.incentive.maximum_slots",
            "energy.incentive.maximum_tiers",
            "energy.incentive.renewable_ratio",
            "energy.incentive.slot_end",
            "energy.incentive.slot_start",
            "energy.incentive.tier_kind",
            "energy.itpcm.actor",
            "energy.itpcm.committed_power_plan",
            "energy.itpcm.itpcm_031",
            "energy.itpcm.per",
            "energy.itpcm.simple_committed_incentive_table",
            "energy.itpcm.slots",
            "energy.itpcm.use_case_name",
            "energy.itpcm.use_case_version",
            "energy.itpcm.value_range_min",
            "energy.lpc.actor",
            "energy.lpc.committed_power_plan",
            "energy.lpc.heartbeat_counter",
            "energy.lpc.heartbeat_timestamp",
            "energy.lpc.per",
            "energy.lpc.slots",
            "energy.lpc.use_case_name",
            "energy.lpc.use_case_version",
            "energy.lpc.value_range_min",
            "energy.lpp.actor",
            "energy.lpp.committed_power_plan",
            "energy.lpp.heartbeat_counter",
            "energy.lpp.heartbeat_timestamp",
            "energy.lpp.per",
            "energy.lpp.slots",
            "energy.lpp.use_case_name",
            "energy.lpp.use_case_version",
            "energy.lpp.value_range_min",
            "energy.metering.maximum_quantities",
            "energy.metering.quantity",
            "energy.metering.timestamp",
            "energy.negotiation.request_timeout",
            "energy.negotiation.simulation_concurrent",
            "energy.negotiation.simulation_cycles_maximum",
            "energy.negotiation.writeable_wait",
            "energy.ohpcf.active_duration_min",
            "energy.ohpcf.actor",
            "energy.ohpcf.alternatives",
            "energy.ohpcf.alternatives_count",
            "energy.ohpcf.committed_power_plan",
            "energy.ohpcf.default_duration",
            "energy.ohpcf.earliest_start_time",
            "energy.ohpcf.elapsed_slot_time",
            "energy.ohpcf.flexibility",
            "energy.ohpcf.is_pausable",
            "energy.ohpcf.is_stoppable",
            "energy.ohpcf.latest_end_time",
            "energy.ohpcf.pause_duration_min",
            "energy.ohpcf.per",
            "energy.ohpcf.remaining_slot_time",
            "energy.ohpcf.sequence_id",
            "energy.ohpcf.slots",
            "energy.ohpcf.supports_reselection",
            "energy.ohpcf.total_sequences_count_max",
            "energy.ohpcf.use_case_name",
            "energy.ohpcf.use_case_version",
            "energy.ohpcf.value_range_min",
            "energy.operation.set_direct_control_activity_state",
            "energy.operation.set_direct_control_energy",
            "energy.operation.set_direct_control_energy_mode",
            "energy.operation.set_direct_control_power",
            "energy.operation.set_local_generation_available",
            "energy.operation.write_incentive_slot",
            "energy.podf.actor",
            "energy.podf.committed_power_plan",
            "energy.podf.per",
            "energy.podf.slots",
            "energy.podf.use_case_name",
            "energy.podf.use_case_version",
            "energy.podf.value_range_min",
            "energy.poen.actor",
            "energy.poen.committed_power_plan",
            "energy.poen.per",
            "energy.poen.slots",
            "energy.poen.use_case_name",
            "energy.poen.use_case_version",
            "energy.poen.value_range_min",
            "energy.price.current",
            "energy.price.current_description",
            "energy.price.current_end",
            "energy.price.current_level",
            "energy.price.current_start",
            "energy.price.forecast_end",
            "energy.price.forecast_level",
            "energy.price.forecast_price",
            "energy.price.forecast_start",
            "energy.tariff.block_mode",
            "energy.tariff.calendar_period_pattern",
            "energy.tariff.calendar_period_start",
            "energy.tariff.component_apparent_power_threshold",
            "energy.tariff.component_auxiliary_load",
            "energy.tariff.component_friendly_credit",
            "energy.tariff.component_label",
            "energy.tariff.component_peak_period",
            "energy.tariff.component_power_threshold",
            "energy.tariff.component_predicted",
            "energy.tariff.component_price",
            "energy.tariff.component_price_kind",
            "energy.tariff.component_threshold",
            "energy.tariff.currency",
            "energy.tariff.current_components",
            "energy.tariff.current_day",
            "energy.tariff.current_day_entry",
            "energy.tariff.current_day_entry_date",
            "energy.tariff.day_entry_duration",
            "energy.tariff.day_entry_randomization_offset",
            "energy.tariff.day_entry_start",
            "energy.tariff.day_pattern_days",
            "energy.tariff.day_pattern_entry",
            "energy.tariff.direction",
            "energy.tariff.individual_day_date",
            "energy.tariff.individual_day_entry",
            "energy.tariff.individual_day_kind",
            "energy.tariff.label",
            "energy.tariff.next_components",
            "energy.tariff.next_day",
            "energy.tariff.next_day_entry",
            "energy.tariff.next_day_entry_date",
            "energy.tariff.period_component",
            "energy.tariff.period_entry",
            "energy.tariff.period_label",
            "energy.tariff.price_kind",
            "energy.tariff.provider",
            "energy.tariff.randomization_kind",
            "energy.tariff.randomization_offset",
            "energy.tariff.start",
            "energy.tariff.status",
            "energy.tariff.unit_basis",
            "energy.task.description",
            "energy.task.direct_control_related",
            "energy.task.elapsed_time",
            "energy.task.hvac_related",
            "energy.task.hvac_related_overrun_id",
            "energy.task.job_id",
            "energy.task.job_source",
            "energy.task.job_state",
            "energy.task.jobs_active",
            "energy.task.label",
            "energy.task.load_control_releated",
            "energy.task.load_control_releated_event_id",
            "energy.task.power_sequences_related",
            "energy.task.power_sequences_related_sequence_id",
            "energy.task.remaining_time",
            "energy.task.remote_controllable",
            "energy.task.smart_energy_management_ps_related",
            "energy.task.smart_energy_management_ps_related_sequence_id",
            "energy.task.timestamp",
            "energy.tout.actor",
            "energy.tout.committed_power_plan",
            "energy.tout.per",
            "energy.tout.slots",
            "energy.tout.use_case_name",
            "energy.tout.use_case_version",
            "energy.tout.value_range_min",
        }
        qu09_thermal = {
            "thermal.action.zone_state",
            "thermal.calibration.temperature_offset",
            "thermal.capability.read.function",
            "thermal.capability.read.sensor",
            "thermal.capability.set_active_preset",
            "thermal.capability.set_active_program",
            "thermal.capability.set_control_sequence",
            "thermal.capability.set_display_unit",
            "thermal.capability.set_emergency_heat_delta",
            "thermal.capability.set_hold",
            "thermal.capability.set_keypad_lockout",
            "thermal.capability.set_maximum_cooling_setpoint",
            "thermal.capability.set_maximum_heating_setpoint",
            "thermal.capability.set_minimum_cooling_setpoint",
            "thermal.capability.set_minimum_heating_setpoint",
            "thermal.capability.set_occupied_cooling",
            "thermal.capability.set_occupied_heating",
            "thermal.capability.set_preset",
            "thermal.capability.set_program_entry",
            "thermal.capability.set_remote_sensing",
            "thermal.capability.set_schedule_programming",
            "thermal.capability.set_suggestion",
            "thermal.capability.set_temperature_calibration",
            "thermal.capability.set_unoccupied_cooling",
            "thermal.capability.set_unoccupied_heating",
            "thermal.capability.set_zone_cooling_mode",
            "thermal.capability.set_zone_mode",
            "thermal.configuration.control_sequence",
            "thermal.configuration.display_unit",
            "thermal.configuration.emergency_heat_delta",
            "thermal.configuration.keypad_lockout",
            "thermal.configuration.remote_sensing",
            "thermal.configuration.schedule_programming",
            "thermal.demand.cooling",
            "thermal.demand.heating",
            "thermal.hold.duration",
            "thermal.hold.expiry",
            "thermal.hold.setpoint",
            "thermal.hold.state",
            "thermal.limit.absolute_maximum_cooling_setpoint",
            "thermal.limit.absolute_maximum_heating_setpoint",
            "thermal.limit.absolute_minimum_cooling_setpoint",
            "thermal.limit.absolute_minimum_heating_setpoint",
            "thermal.limit.maximum_cooling_setpoint",
            "thermal.limit.maximum_heating_setpoint",
            "thermal.limit.minimum_cooling_setpoint",
            "thermal.limit.minimum_heating_setpoint",
            "thermal.limit.minimum_setpoint_deadband",
            "thermal.limit.setpoint_step",
            "thermal.measurement.sensor_humidity",
            "thermal.measurement.sensor_temperature",
            "thermal.mode.zone_cooling",
            "thermal.operation.set_active_preset",
            "thermal.operation.set_active_program",
            "thermal.operation.set_control_sequence",
            "thermal.operation.set_display_unit",
            "thermal.operation.set_emergency_heat_delta",
            "thermal.operation.set_hold",
            "thermal.operation.set_keypad_lockout",
            "thermal.operation.set_maximum_cooling_setpoint",
            "thermal.operation.set_maximum_heating_setpoint",
            "thermal.operation.set_minimum_cooling_setpoint",
            "thermal.operation.set_minimum_heating_setpoint",
            "thermal.operation.set_occupied_cooling",
            "thermal.operation.set_occupied_heating",
            "thermal.operation.set_preset",
            "thermal.operation.set_program_entry",
            "thermal.operation.set_remote_sensing",
            "thermal.operation.set_schedule_programming",
            "thermal.operation.set_suggestion",
            "thermal.operation.set_temperature_calibration",
            "thermal.operation.set_unoccupied_cooling",
            "thermal.operation.set_unoccupied_heating",
            "thermal.operation.set_zone_cooling_mode",
            "thermal.operation.set_zone_mode",
            "thermal.preset.active_handle",
            "thermal.preset.built_in",
            "thermal.preset.cooling_setpoint",
            "thermal.preset.heating_setpoint",
            "thermal.preset.maximum_count",
            "thermal.preset.name",
            "thermal.preset.scenario",
            "thermal.preset.supported_scenarios",
            "thermal.program.active_handle",
            "thermal.program.built_in",
            "thermal.program.entry_cooling_setpoint",
            "thermal.program.entry_days",
            "thermal.program.entry_end",
            "thermal.program.entry_heating_setpoint",
            "thermal.program.entry_preset",
            "thermal.program.entry_start",
            "thermal.program.entry_state",
            "thermal.program.entry_system_mode",
            "thermal.program.maximum_count",
            "thermal.program.maximum_entries",
            "thermal.program.maximum_entries_per_day",
            "thermal.program.name",
            "thermal.program.preset",
            "thermal.program.supported_types",
            "thermal.program.system_mode",
            "thermal.setpoint.change_amount",
            "thermal.setpoint.change_source",
            "thermal.setpoint.change_time",
            "thermal.status.occupancy",
            "thermal.status.window",
            "thermal.status.zone_running_state",
            "thermal.suggestion.active",
            "thermal.suggestion.current",
            "thermal.suggestion.effective_time",
            "thermal.suggestion.expiration",
            "thermal.suggestion.maximum_count",
            "thermal.suggestion.not_following_reason",
            "thermal.suggestion.preset",
        }
        qu10_thermal = {
            "thermal.capability.enable_detector_alarm",
            "thermal.capability.reset_water_tank",
            "thermal.capability.set_detector_sensitivity",
            "thermal.capability.set_dhw_boost",
            "thermal.capability.set_dhw_mode",
            "thermal.capability.set_dhw_temperature",
            "thermal.capability.set_pump_control_mode",
            "thermal.capability.set_pump_level",
            "thermal.capability.set_pump_operation_mode",
            "thermal.capability.set_pump_running",
            "thermal.capability.set_valve_default_open_duration",
            "thermal.capability.set_valve_default_open_level",
            "thermal.capability.set_valve_level",
            "thermal.capability.set_valve_state",
            "thermal.capability.suppress_detector_alarm",
            "thermal.configuration.valve_default_open_duration",
            "thermal.configuration.valve_default_open_level",
            "thermal.configuration.valve_level_step",
            "thermal.detector.alarms_active",
            "thermal.detector.alarms_enabled",
            "thermal.detector.alarms_supported",
            "thermal.detector.alarms_suppressed",
            "thermal.detector.default_sensitivity_level",
            "thermal.detector.sensitivity_level",
            "thermal.detector.sensor_fault",
            "thermal.detector.supported_sensitivity_levels",
            "thermal.dhw.boost_duration",
            "thermal.dhw.boost_emergency",
            "thermal.dhw.boost_one_shot",
            "thermal.dhw.boost_state",
            "thermal.dhw.boost_target_ratio",
            "thermal.dhw.boost_target_reheat_ratio",
            "thermal.dhw.boost_temporary_setpoint",
            "thermal.dhw.charge_ratio",
            "thermal.dhw.estimated_heat_required",
            "thermal.dhw.heat_demand",
            "thermal.dhw.heater_types",
            "thermal.energy.pump_consumed",
            "thermal.measurement.circuit_humidity",
            "thermal.measurement.circuit_return_temperature",
            "thermal.measurement.circuit_water_pressure",
            "thermal.measurement.collector_temperature",
            "thermal.measurement.dew_point",
            "thermal.measurement.dhw_circuit_flow_temperature",
            "thermal.measurement.dhw_circuit_return_temperature",
            "thermal.measurement.dhw_flow_rate",
            "thermal.measurement.heat_generator_flow_rate",
            "thermal.measurement.pump_capacity",
            "thermal.measurement.pump_flow_rate",
            "thermal.measurement.pump_medium_temperature",
            "thermal.measurement.pump_power",
            "thermal.measurement.pump_pressure",
            "thermal.measurement.pump_running_time",
            "thermal.measurement.solar_flow_temperature",
            "thermal.measurement.solar_power",
            "thermal.measurement.solar_return_temperature",
            "thermal.measurement.store_bottom_temperature",
            "thermal.measurement.store_top_temperature",
            "thermal.measurement.system_water_pressure",
            "thermal.measurement.valve_flow_rate",
            "thermal.measurement.valve_level",
            "thermal.mode.dhw",
            "thermal.mode.dhw_supported",
            "thermal.mode.pump_control",
            "thermal.mode.pump_effective_control",
            "thermal.mode.pump_effective_operation",
            "thermal.mode.pump_operation",
            "thermal.nameplate.pump_maximum_compensated_pressure",
            "thermal.nameplate.pump_maximum_constant_flow",
            "thermal.nameplate.pump_maximum_constant_pressure",
            "thermal.nameplate.pump_maximum_constant_speed",
            "thermal.nameplate.pump_maximum_constant_temperature",
            "thermal.nameplate.pump_maximum_flow",
            "thermal.nameplate.pump_maximum_pressure",
            "thermal.nameplate.pump_maximum_speed",
            "thermal.nameplate.pump_minimum_compensated_pressure",
            "thermal.nameplate.pump_minimum_constant_flow",
            "thermal.nameplate.pump_minimum_constant_pressure",
            "thermal.nameplate.pump_minimum_constant_speed",
            "thermal.nameplate.pump_minimum_constant_temperature",
            "thermal.nameplate.store_volume",
            "thermal.operation.enable_detector_alarm",
            "thermal.operation.reset_water_tank",
            "thermal.operation.set_detector_sensitivity",
            "thermal.operation.set_dhw_boost",
            "thermal.operation.set_dhw_mode",
            "thermal.operation.set_dhw_temperature",
            "thermal.operation.set_pump_control_mode",
            "thermal.operation.set_pump_level",
            "thermal.operation.set_pump_operation_mode",
            "thermal.operation.set_pump_running",
            "thermal.operation.set_valve_default_open_duration",
            "thermal.operation.set_valve_default_open_level",
            "thermal.operation.set_valve_level",
            "thermal.operation.set_valve_state",
            "thermal.operation.suppress_detector_alarm",
            "thermal.setpoint.pump_level",
            "thermal.setpoint.valve_target_level",
            "thermal.setpoint.valve_target_state",
            "thermal.status.freeze",
            "thermal.status.leak",
            "thermal.status.pump",
            "thermal.status.pump_alarms",
            "thermal.status.pump_running",
            "thermal.status.valve_faults",
            "thermal.status.valve_state",
            "thermal.valve.auto_close_time",
            "thermal.valve.open_duration",
            "thermal.valve.remaining_duration",
            "thermal.water_tank.change_indication",
            "thermal.water_tank.condition",
            "thermal.water_tank.degradation_direction",
            "thermal.water_tank.in_place",
            "thermal.water_tank.last_changed",
            "thermal.water_tank.replacement_product_identifier",
        }
        qu11_thermal = {
            "thermal.air.level",
            "thermal.air.mass_concentration",
            "thermal.air.measurement_medium",
            "thermal.air.radon_concentration",
            "thermal.air.statistic_window",
            "thermal.air.uncertainty",
            "thermal.air.volume_fraction",
            "thermal.capability.reset_filter",
            "thermal.capability.set_circuit_fixed_flow_temperature",
            "thermal.capability.set_circuit_flow_temperature_maximum",
            "thermal.capability.set_circuit_flow_temperature_minimum",
            "thermal.capability.set_fan_airflow_direction",
            "thermal.capability.set_fan_mode",
            "thermal.capability.set_fan_rock",
            "thermal.capability.set_fan_speed",
            "thermal.capability.set_fan_step",
            "thermal.capability.set_fan_wind",
            "thermal.capability.set_filter_last_changed",
            "thermal.capability.set_heat_generator_flow_temperature",
            "thermal.capability.set_louver_position",
            "thermal.capability.set_overrun_hvac_system_off",
            "thermal.capability.set_overrun_one_day_at_home",
            "thermal.capability.set_overrun_one_day_away",
            "thermal.capability.set_overrun_one_time_dhw",
            "thermal.capability.set_overrun_one_time_ventilation",
            "thermal.capability.set_overrun_party",
            "thermal.capability.set_overrun_sg_ready_condition_1",
            "thermal.capability.set_overrun_sg_ready_condition_3",
            "thermal.capability.set_overrun_sg_ready_condition_4",
            "thermal.capability.set_overrun_valve_kick",
            "thermal.capability.set_terminal_unit_cooling",
            "thermal.capability.set_terminal_unit_heating",
            "thermal.capability.set_terminal_unit_mode",
            "thermal.capability.set_terminal_unit_power",
            "thermal.capability.set_ventilation_level",
            "thermal.capability.set_ventilation_mode",
            "thermal.configuration.ac_type",
            "thermal.configuration.compressor_type",
            "thermal.configuration.refrigerant_type",
            "thermal.energy.electrical_consumed",
            "thermal.energy.solar_yield",
            "thermal.fan.airflow_direction",
            "thermal.fan.mode",
            "thermal.fan.mode_sequence",
            "thermal.fan.rock_setting",
            "thermal.fan.rock_support",
            "thermal.fan.speed_ratio",
            "thermal.fan.speed_setting",
            "thermal.fan.speed_step",
            "thermal.fan.speed_step_maximum",
            "thermal.fan.speed_step_setting",
            "thermal.fan.wind_setting",
            "thermal.fan.wind_support",
            "thermal.filter.change_indication",
            "thermal.filter.condition",
            "thermal.filter.degradation_direction",
            "thermal.filter.in_place",
            "thermal.filter.kind",
            "thermal.filter.last_changed",
            "thermal.filter.replacement_product_identifier",
            "thermal.filter.replacement_product_kind",
            "thermal.limit.circuit_flow_temperature_maximum",
            "thermal.limit.circuit_flow_temperature_minimum",
            "thermal.measurement.air_quality",
            "thermal.measurement.coil_temperature",
            "thermal.measurement.electrical_power",
            "thermal.measurement.exhaust_air_temperature",
            "thermal.measurement.extract_air_flow",
            "thermal.measurement.extract_air_temperature",
            "thermal.measurement.louver_position",
            "thermal.measurement.outdoor_air_temperature_average",
            "thermal.measurement.outdoor_intake_air_temperature",
            "thermal.measurement.supply_air_flow",
            "thermal.measurement.supply_air_temperature",
            "thermal.measurement.terminal_unit_air_temperature",
            "thermal.measurement.terminal_unit_humidity",
            "thermal.mode.ventilation",
            "thermal.nameplate.cooling_capacity",
            "thermal.operation.reset_filter",
            "thermal.operation.set_circuit_fixed_flow_temperature",
            "thermal.operation.set_circuit_flow_temperature_maximum",
            "thermal.operation.set_circuit_flow_temperature_minimum",
            "thermal.operation.set_fan_airflow_direction",
            "thermal.operation.set_fan_mode",
            "thermal.operation.set_fan_rock",
            "thermal.operation.set_fan_speed",
            "thermal.operation.set_fan_step",
            "thermal.operation.set_fan_wind",
            "thermal.operation.set_filter_last_changed",
            "thermal.operation.set_heat_generator_flow_temperature",
            "thermal.operation.set_louver_position",
            "thermal.operation.set_overrun_hvac_system_off",
            "thermal.operation.set_overrun_one_day_at_home",
            "thermal.operation.set_overrun_one_day_away",
            "thermal.operation.set_overrun_one_time_dhw",
            "thermal.operation.set_overrun_one_time_ventilation",
            "thermal.operation.set_overrun_party",
            "thermal.operation.set_overrun_sg_ready_condition_1",
            "thermal.operation.set_overrun_sg_ready_condition_3",
            "thermal.operation.set_overrun_sg_ready_condition_4",
            "thermal.operation.set_overrun_valve_kick",
            "thermal.operation.set_terminal_unit_cooling",
            "thermal.operation.set_terminal_unit_heating",
            "thermal.operation.set_terminal_unit_mode",
            "thermal.operation.set_terminal_unit_power",
            "thermal.operation.set_ventilation_level",
            "thermal.operation.set_ventilation_mode",
            "thermal.setpoint.circuit_fixed_flow_temperature",
            "thermal.setpoint.circuit_flow_temperature",
            "thermal.setpoint.heat_generator_flow_temperature",
            "thermal.setpoint.terminal_unit_cooling",
            "thermal.setpoint.terminal_unit_heating",
            "thermal.status.terminal_unit_errors",
            "thermal.status.terminal_unit_power",
        }
        qu12_equipment = {
            "equipment.capability.read.resource",
            "equipment.capability.read.unit",
            "equipment.capability.set_label",
            "equipment.diagnosis.last_error_code",
            "equipment.diagnosis.operating_state",
            "equipment.diagnosis.operating_time",
            "equipment.diagnosis.vendor_state_code",
            "equipment.identification.brand_name",
            "equipment.identification.hardware_revision",
            "equipment.identification.hardware_version",
            "equipment.identification.manufacturing_date",
            "equipment.identification.part_number",
            "equipment.identification.power_source_kind",
            "equipment.identification.product_code",
            "equipment.identification.product_description",
            "equipment.identification.product_label",
            "equipment.identification.product_name",
            "equipment.identification.product_url",
            "equipment.identification.serial_number",
            "equipment.identification.software_revision",
            "equipment.identification.software_version",
            "equipment.identification.vendor_code",
            "equipment.identification.vendor_name",
            "equipment.label.description",
            "equipment.label.name",
            "equipment.message.kind",
            "equipment.message.text",
            "equipment.message.time",
            "equipment.operation.set_label",
            "equipment.power.battery_ansi_designation",
            "equipment.power.battery_capacity",
            "equipment.power.battery_charge_faults",
            "equipment.power.battery_charge_level",
            "equipment.power.battery_charge_ratio",
            "equipment.power.battery_charge_state",
            "equipment.power.battery_charging_current",
            "equipment.power.battery_chemistry",
            "equipment.power.battery_common_designation",
            "equipment.power.battery_faults",
            "equipment.power.battery_functional_while_charging",
            "equipment.power.battery_iec_designation",
            "equipment.power.battery_present",
            "equipment.power.battery_quantity",
            "equipment.power.battery_replaceability",
            "equipment.power.battery_replacement_description",
            "equipment.power.battery_replacement_needed",
            "equipment.power.battery_time_remaining",
            "equipment.power.battery_time_to_full",
            "equipment.power.battery_voltage",
            "equipment.power.source_description",
            "equipment.power.source_order",
            "equipment.power.source_status",
            "equipment.power.wired_current",
            "equipment.power.wired_current_type",
            "equipment.power.wired_faults",
            "equipment.power.wired_input_frequency",
            "equipment.power.wired_input_voltage",
            "equipment.power.wired_maximum_current",
            "equipment.power.wired_nominal_voltage",
            "equipment.power.wired_present",
            "equipment.status.reachable",
            "equipment.time.current",
            "equipment.time.timezone",
        }
        supported_room_modes = {
            "thermal.room.mode_zone_supported",
            "thermal.room.mode_zone_cooling_supported",
        }
        expected_extra = (
            pilot | ep01_pv_accuracy | cr02_accuracy | room | new_facts
            | storage_rows | evse_rows | energy_rows | qu08_energy
            | qu09_thermal | qu10_thermal | qu11_thermal | qu12_equipment
            | supported_room_modes
            | {'storage.state.time_remaining', 'storage.state.time_to_full'}
            | {
                "evse.energy.station_lifetime_charged",
                "evse.energy.station_lifetime_discharged",
                "thermal.capability.set_heat_generator_dhw_charging_flow_temperature_maximum",
                "thermal.capability.set_heat_generator_heating_flow_temperature_maximum",
                "thermal.limit.heat_generator_dhw_charging_flow_temperature_maximum",
                "thermal.limit.heat_generator_heating_flow_temperature_maximum",
                "thermal.operation.set_heat_generator_dhw_charging_flow_temperature_maximum",
                "thermal.operation.set_heat_generator_heating_flow_temperature_maximum",
                "thermal.dhw.one_time_overrun",
                "thermal.dhw.capability_start_one_time_overrun",
                "thermal.dhw.capability_stop_one_time_overrun",
                "thermal.dhw.operation_start_one_time_overrun",
                "thermal.dhw.operation_stop_one_time_overrun",
                "thermal.room.capability_set_heating_setpoint",
                "thermal.room.key_heating_setpoint",
                "thermal.room.operation_set_heating_setpoint",
                "thermal.room.setpoint_heating_maximum",
                "thermal.room.setpoint_heating_minimum",
                "thermal.room.setpoint_heating_modes",
                "thermal.room.setpoint_heating_relation_complete",
                "thermal.room.setpoint_heating_step",
                "thermal.room.setpoint_heating_value",
                "thermal.dhw.capability_set_temperature_setpoint",
                "thermal.dhw.key_temperature_setpoint",
                "thermal.dhw.operation_set_temperature_setpoint",
                "thermal.dhw.setpoint_temperature_maximum",
                "thermal.dhw.setpoint_temperature_minimum",
                "thermal.dhw.setpoint_temperature_modes",
                "thermal.dhw.setpoint_temperature_relation_complete",
                "thermal.dhw.setpoint_temperature_step",
                "thermal.dhw.setpoint_temperature_value",
                "thermal.room.capability_set_cooling_setpoint",
                "thermal.room.key_cooling_setpoint",
                "thermal.room.operation_set_cooling_setpoint",
                "thermal.room.setpoint_cooling_maximum",
                "thermal.room.setpoint_cooling_minimum",
                "thermal.room.setpoint_cooling_modes",
                "thermal.room.setpoint_cooling_relation_complete",
                "thermal.room.setpoint_cooling_step",
                "thermal.room.setpoint_cooling_value",
                "thermal.capability.read.pump",
            }
        )
        self.assertEqual({row['ref']['id'] for row in extra}, expected_extra)
        for row in extra:
            if row['ref']['id'] in TRANSFORMED:
                continue
            self.assertEqual(row['disposition'], 'unknown')
            self.assertEqual(row['reason'], 'matter.unmapped.v1')
            self.assertNotIn('target', row)
        self.assertEqual(self.document['ownership'], historical['ownership'])
        self.assertEqual(self.document['non_claims'], historical['non_claims'])

    def test_model_version_and_revision_mutants(self):
        cases = [(('target', 'version'), '1.7')]
        cases += [(('model_source', 'models', i, 'revision'), revision)
                  for i, revision in enumerate([2, 2, 4])]
        cases += [(('pins', 'packs', 'storage'), '1.0.0')]
        for path, value in cases:
            with self.subTest(axis=path):
                self.reject(check_model, path, value)

    def test_second_positive_mutant(self):
        self.reject(check_dispositions, ('rows', 0, 'disposition'), 'transformed')
        for kind in ('service', 'relation'):
            with self.subTest(kind=kind):
                self.reject(check_dispositions,
                            ('rows', self.first(kind), 'disposition'), 'exact')

    def test_missing_requested_item_each_pack_and_kind_mutants(self):
        for pack in packs():
            for kind in KINDS:
                rows = copy.deepcopy(self.document['rows'])
                found = [i for i, r in enumerate(rows) if r['kind'] == kind and
                         r['ref']['pack']['id'] == 'helianthus.pack.' + pack]
                if not found:
                    continue
                del rows[found[0]]
                with self.subTest(pack=pack, kind=kind):
                    self.reject(check_roster, ('rows',), rows)

    def test_row_identity_axes_mutants(self):
        # Valid sibling components, one axis changed, every other field valid.
        cases = {
            self.index(): [(('ref', 'pack', 'id'), 'helianthus.pack.pv'),
                           (('ref', 'pack', 'version'), '1.1.0'),
                           (('kind',), 'capability'),
                           (('ref', 'id'), 'evse.ac.voltage'),
                           (('ref', 'version'), '1.1.0')],
            self.first('service'): [(('ref', 'pack', 'id'), 'helianthus.pack.pv'),
                                    (('ref', 'pack', 'version'), '1.1.0'),
                                    (('kind',), 'relation'),
                                    (('ref', 'id'), 'evse.service.evse'),
                                    (('ref', 'version'), '1.1.0')],
            self.first('relation'): [(('ref', 'pack', 'id'), 'helianthus.pack.pv'),
                                     (('ref', 'pack', 'version'), '1.1.0'),
                                     (('kind',), 'service'),
                                     (('ref', 'id'), 'evse.relation.evse_meter'),
                                     (('ref', 'version'), '1.1.0')]}
        for i, axes in cases.items():
            for path, value in axes:
                with self.subTest(row=i, axis=path):
                    self.reject(check_roster, ('rows', i) + path, value)

    def test_scope_mutants(self):
        self.reject(check_roster, ('scope', 'projection_items'), KINDS[:3])
        self.reject(check_roster, ('scope', 'derived_from'),
                    'api/v1/pack-metadata-v1.json')

    def test_fact_identity_and_dimension_axes_mutants(self):
        prefix = ('rows', self.index(), 'source', 'fact_keys', 0)
        cases = [(('pack_id',), 'helianthus.pack.pv'),
                 (('pack_version',), '1.1.0'),
                 (('fact_id',), 'evse.ac.voltage'),
                 (('dimensions', 'definition', 'pack', 'id'), 'helianthus.pack.pv'),
                 (('dimensions', 'definition', 'pack', 'version'), '1.1.0'),
                 (('dimensions', 'definition', 'id'), 'evse.dimension.evse'),
                 (('dimensions', 'definition', 'version'), '1.1.0')]
        for path, value in cases:
            with self.subTest(axis=path):
                self.reject(check_source, prefix + path, value)
        self.reject(check_source, prefix + ('dimensions', 'mode'), 'inferred')

    def test_request_and_revision_axes_mutants(self):
        for i in (self.index(), self.first('relation')):
            prefix = ('rows', i, 'source')
            cases = [(('requested', 'kind'), 'capability'),
                     (('requested', 'item_id'), 'evse.ac.voltage'),
                     (('requested', 'item_version'), '1.1.0'),
                     (('revision_binding', 'snapshot_id'), 'other_input_snapshot'),
                     (('revision_binding', 'revisions'), 'other_input_revisions')]
            for path, value in cases:
                with self.subTest(row=i, axis=path):
                    self.reject(check_source, prefix + path, value)

    def test_service_is_never_a_requested_item_mutant(self):
        i = self.first('service')
        row = self.document['rows'][i]
        self.reject(check_source, ('rows', i, 'source', 'requested'),
                    {'kind': 'service', 'item_id': row['ref']['id'],
                     'item_version': row['ref']['version']})

    def test_event_is_never_a_requested_item_mutant(self):
        # requested: installing an event request is rejected. The production
        # row keeps requested null because an event is not a kernel-v1 item.
        i = self.first('event')
        row = self.document['rows'][i]
        self.reject(check_source, ('rows', i, 'source', 'requested'),
                    {'kind': 'event', 'item_id': row['ref']['id'],
                     'item_version': row['ref']['version']})

    def test_catalog_events_stay_unmapped_without_a_target(self):
        rows = {(r['ref']['id'], r['kind']): r for r in self.document['rows']}
        seen = 0
        for element, kind in items():
            ident = element['ref']['id']
            if kind != 'event' or ident in MATTER_EVENTS or ident in WITHHELD_EVENTS:
                continue
            seen += 1
            row = rows[(ident, 'event')]
            self.assertEqual(row['disposition'], 'unknown')
            self.assertEqual(row['reason'], 'matter.unmapped.v1')
            self.assertNotIn('target', row)
            self.assertNotIn('target_construct', row)
        self.assertGreater(seen, 0)

    def test_transformed_rows_are_exactly_the_expected_ones(self):
        transformed = [r['ref']['id'] for r in self.document['rows']
                       if r['disposition'] in ('exact', 'transformed')]
        self.assertEqual(sorted(transformed), sorted(TRANSFORMED))

    def test_pilot_values_all_have_a_source(self):
        pilot = self.document['electrical_sensor_pilot']
        self.assertEqual(pilot['unsourced'], [])
        named = {(v['cluster_id'], v['attribute']) for v in pilot['declared_values']}
        for key in [(156, 'FeatureMap'), (144, 'FeatureMap'), (144, 'PowerMode'),
                    (144, 'NumberOfMeasurementTypes'), (144, 'Accuracy')]:
            with self.subTest(value=key):
                self.assertIn(key, named)
        # Power mode is never Unknown.
        self.assertEqual([v['value'] for v in pilot['declared_values']
                          if v['attribute'] == 'PowerMode'], [2])

    def test_pilot_field_mutants(self):
        """Fields of the pilot and the production mutation each one catches:

        device_type_id: another device type. elements: a dropped element.
        unsourced: a value called unsourced again.
        Of each declared value, device_type_id, cluster, cluster_id, attribute_id: a constant
        moved elsewhere; basis: neither clause nor design; declared: an erased sentence;
        source: no clause; the whole entry: a dropped constant.
        """
        pilot = 'electrical_sensor_pilot'
        self.reject(check_pilot, (pilot, 'device_type_id'), 1295)
        self.reject(check_pilot, (pilot, 'elements'), PILOT_ELEMENTS[1:])
        self.reject(check_pilot, (pilot, 'unsourced'), [{'attribute': 'PowerMode'}])
        values = self.document[pilot]['declared_values']
        for i, value in enumerate(values):
            for field, wrong in [('device_type_id', 1295), ('cluster', 'Other'), ('cluster_id', 6),
                                 ('attribute_id', 9999), ('basis', 'assumed'), ('declared', ''),
                                 ('source', [])]:
                with self.subTest(entry=value['attribute'], field=field):
                    self.reject(check_pilot, (pilot, 'declared_values', i, field), wrong)
            if 'field' not in value:
                with self.subTest(dropped=value['attribute']):
                    self.reject(check_pilot, (pilot, 'declared_values'), values[:i] + values[i + 1:])

    def test_pv_measured_range_and_accuracy_range_rows_are_transformed(self):
        """One transformed row per added element, each with its own subtests.

        Expectations are literal ids, never read back from the catalog.
        """
        rows = {r['ref']['id']: r for r in self.document['rows']}
        expected = [
            'pv.accuracy.measured_minimum_active_current',
            'pv.accuracy.measured_maximum_active_current',
            'pv.accuracy.range_minimum_active_current',
            'pv.accuracy.range_maximum_active_current',
            'pv.accuracy.measured_minimum_active_power',
            'pv.accuracy.measured_maximum_active_power',
            'pv.accuracy.range_minimum_active_power',
            'pv.accuracy.range_maximum_active_power',
        ]
        for ident in expected:
            with self.subTest(ident=ident):
                row = rows[ident]
                self.assertEqual(row['kind'], 'fact')
                self.assertEqual(row['disposition'], 'transformed')
                self.assertEqual(row['reason'], CITED_REASON)
                self.assertEqual(target_ids(row['target']), (0x0510, 0x0090, 0x0002))
                self.assertEqual(row['loss'][0]['source_items'], [ident])
                self.assertEqual(row['source']['requested']['item_id'], ident)
                self.assertEqual(row['source']['fact_keys'][0]['fact_id'], ident)
        transformed = [r['ref']['id'] for r in self.document['rows']
                       if r['disposition'] in ('exact', 'transformed')]
        self.assertEqual(set(transformed), TRANSFORMED)

    CR02_PACKS = {
        'infrastructure': ('helianthus.pack.infrastructure', '1.0.0', 'infrastructure.dimension.meter'),
        'evse': ('helianthus.pack.evse', '1.0.0', 'evse.dimension.meter'),
        'storage': ('helianthus.pack.storage', '1.1.0', 'storage.dimension.pack'),
    }
    CR02_VALUE_FACTS = [
        'accuracy.measured_minimum_active_current',
        'accuracy.measured_maximum_active_current',
        'accuracy.range_minimum_active_current',
        'accuracy.range_maximum_active_current',
        'accuracy.measured_minimum_active_power',
        'accuracy.measured_maximum_active_power',
        'accuracy.range_minimum_active_power',
        'accuracy.range_maximum_active_power',
    ]
    CR02_BASE_FACTS = ['accuracy.measured', 'accuracy.ratio_maximum']

    def cr02_expected(self):
        # Literal prefixes and suffixes; the infrastructure meter already has the base facts.
        result = []
        for prefix, (pack, version, dimension) in self.CR02_PACKS.items():
            names = self.CR02_VALUE_FACTS if prefix == 'infrastructure' else self.CR02_BASE_FACTS + self.CR02_VALUE_FACTS
            result.extend((prefix + '.' + name, pack, version, dimension) for name in names)
        return result

    @staticmethod
    def cr02_row_fault(row, ident, pack, version, dimension):
        """The first fault of one added row, or None.

        Every identity field of the row is compared: ref pack id, ref pack version, ref id,
        ref version, kind, disposition, reason, the target attribute, the loss source item, the
        requested item id, kind and version, and the fact key pack id, pack version, fact id,
        dimension definition pack id, pack version, id and version.
        """
        ref = row['ref']
        checks = [
            (ref['pack']['id'] == pack, 'ref pack id'),
            (ref['pack']['version'] == version, 'ref pack version'),
            (ref['id'] == ident, 'ref id'),
            (ref['version'] == version, 'ref version'),
            (row['kind'] == 'fact', 'kind'),
            (row['disposition'] == 'transformed', 'disposition'),
            (row['reason'] == CITED_REASON, 'reason'),
            (target_ids(row['target']) == (0x0510, 0x0090, 0x0002), 'target attribute'),
            (row['loss'][0]['source_items'] == [ident], 'loss source item'),
            (row['source']['requested']['item_id'] == ident, 'requested item id'),
            (row['source']['requested']['kind'] == 'fact', 'requested kind'),
            (row['source']['requested']['item_version'] == version, 'requested item version'),
            (row['source']['fact_keys'][0]['pack_id'] == pack, 'fact key pack id'),
            (row['source']['fact_keys'][0]['pack_version'] == version, 'fact key pack version'),
            (row['source']['fact_keys'][0]['fact_id'] == ident, 'fact key fact id'),
            (row['source']['fact_keys'][0]['dimensions']['definition']['pack']['id'] == pack, 'dimension pack id'),
            (row['source']['fact_keys'][0]['dimensions']['definition']['pack']['version'] == version, 'dimension pack version'),
            (row['source']['fact_keys'][0]['dimensions']['definition']['id'] == dimension, 'dimension id'),
            (row['source']['fact_keys'][0]['dimensions']['definition']['version'] == version, 'dimension version'),
        ]
        return next((label for ok, label in checks if not ok), None)

    def test_storage_evse_and_meter_accuracy_rows_are_transformed(self):
        """One transformed row per added element; expectations are literal, never read from the catalog."""
        rows = {r['ref']['id']: r for r in self.document['rows']}
        expected = self.cr02_expected()
        self.assertEqual(len(expected), 28)
        for ident, pack, version, dimension in expected:
            with self.subTest(ident=ident):
                self.assertIsNone(self.cr02_row_fault(rows[ident], ident, pack, version, dimension))
        for prefix in ('evse', 'storage'):
            with self.subTest(dimension=prefix):
                self.assertNotIn(prefix + '.dimension.measurement_type', rows)
        transformed = [r['ref']['id'] for r in self.document['rows']
                       if r['disposition'] in ('exact', 'transformed')]
        self.assertEqual(set(transformed), TRANSFORMED)

    def test_each_identity_field_of_an_accuracy_row_is_checked(self):
        """Each mutation below must be reported by cr02_row_fault.

        ref pack id, ref pack version, ref id and ref version: another value is reported.
        kind, disposition and reason: another value is reported.
        target attribute: another attribute is reported.
        loss source item, requested item id, kind and version: another value is reported.
        fact key pack id, pack version and fact id: another value is reported.
        dimension definition pack id, pack version, id and version: another value is reported.
        """
        ident, pack, version, dimension = 'storage.accuracy.measured', 'helianthus.pack.storage', '1.1.0', 'storage.dimension.pack'
        row = next(r for r in self.document['rows'] if r['ref']['id'] == ident)
        key = ('source', 'fact_keys', 0, 'dimensions', 'definition')
        mutations = {
            'ref pack id': (('ref', 'pack', 'id'), 'helianthus.pack.evse'),
            'ref pack version': (('ref', 'pack', 'version'), '1.0.0'),
            'ref id': (('ref', 'id'), 'storage.accuracy.ratio_maximum'),
            'ref version': (('ref', 'version'), '1.0.0'),
            'kind': (('kind',), 'service'),
            'disposition': (('disposition',), 'unknown'),
            'reason': (('reason',), 'matter.service_not_requested_item.v1'),
            'target attribute': (('target', 'attribute_id'), 8),
            'loss source item': (('loss', 0, 'source_items'), ['storage.accuracy.ratio_maximum']),
            'requested item id': (('source', 'requested', 'item_id'), 'storage.accuracy.ratio_maximum'),
            'requested kind': (('source', 'requested', 'kind'), 'capability'),
            'requested item version': (('source', 'requested', 'item_version'), '1.0.0'),
            'fact key pack id': (('source', 'fact_keys', 0, 'pack_id'), 'helianthus.pack.evse'),
            'fact key pack version': (('source', 'fact_keys', 0, 'pack_version'), '1.0.0'),
            'fact key fact id': (('source', 'fact_keys', 0, 'fact_id'), 'storage.accuracy.ratio_maximum'),
            'dimension pack id': (key + ('pack', 'id'), 'helianthus.pack.evse'),
            'dimension pack version': (key + ('pack', 'version'), '1.0.0'),
            'dimension id': (key + ('id',), 'storage.dimension.cell'),
            'dimension version': (key + ('version',), '1.0.0'),
        }
        for label, (path, value) in mutations.items():
            with self.subTest(field=label):
                candidate = copy.deepcopy(row)
                cursor = candidate
                for part in path[:-1]:
                    cursor = cursor[part]
                cursor[path[-1]] = value
                self.assertEqual(self.cr02_row_fault(candidate, ident, pack, version, dimension), label)

    def test_unqualified_is_not_a_whole_document_guard(self):
        guards = self.document['input_guards']['whole_document_no_payload']
        self.assertNotIn('unqualified', guards)
        self.assertEqual(guards, GUARDS)
        self.assertEqual(self.document['model_source']['repository'], 'SukramJ/go-fabric')
        self.assertEqual(self.document['model_source']['tag'], 'v0.13.12')

    def test_a_second_cited_transformed_row_is_admitted(self):
        """A second transformed row is admitted when every citation field is present.

        Fields and the production mutation each check catches:
        - device_type_id: deleting it is rejected as an uncited device type.
        - cluster_id: deleting it is rejected as an uncited cluster.
        - attribute_id: deleting it is rejected as an uncited element.
        - conversion.factor: deleting it is rejected as an uncited factor.
        - conversion.offset: deleting it is rejected as an uncited offset.
        - conversion.rounding: deleting it is rejected as an uncited rounding.
        - representation.minimum: deleting it is rejected as an uncited lower bound.
        - representation.maximum: deleting it is rejected as an uncited upper bound.
        - evse.ac.current disposition: demoting it is rejected while the second row stays.
        """
        ref = {'pack': {'id': 'helianthus.pack.evse', 'version': '1.0.0'},
               'id': 'evse.limit.advertised_current', 'version': '1.0.0'}

        def cited(document):
            row = document['rows'][self.index(ref)]
            row['disposition'] = 'transformed'
            row['reason'] = 'matter.cited_conversion.v1'
            row['target'] = {
                'device_type_id': 14, 'cluster_id': 156, 'attribute_id': 4,
                'value': {
                    'conversion': {'factor': 1, 'offset': 0, 'rounding': 'exact'},
                    'representation': {'minimum': 0, 'maximum': 100},
                },
            }
            return document

        check_dispositions(cited(copy.deepcopy(self.document)))
        fields = [
            ('device_type_id', ('target', 'device_type_id')),
            ('cluster_id', ('target', 'cluster_id')),
            ('attribute_id', ('target', 'attribute_id')),
            ('factor', ('target', 'value', 'conversion', 'factor')),
            ('offset', ('target', 'value', 'conversion', 'offset')),
            ('rounding', ('target', 'value', 'conversion', 'rounding')),
            ('minimum', ('target', 'value', 'representation', 'minimum')),
            ('maximum', ('target', 'value', 'representation', 'maximum')),
        ]
        for label, path in fields:
            candidate = cited(copy.deepcopy(self.document))
            node = candidate['rows'][self.index(ref)]
            for key in path[:-1]:
                node = node[key]
            del node[path[-1]]
            with self.subTest(field=label):
                with self.assertRaises(ValueError):
                    check_dispositions(candidate)
        demoted = cited(copy.deepcopy(self.document))
        positive = demoted['rows'][self.index()]
        positive['disposition'] = 'unknown'
        positive['reason'] = 'matter.unmapped.v1'
        del positive['target']
        with self.assertRaises(ValueError):
            check_dispositions(demoted)

    def test_relation_type_mutants(self):
        withheld = self.first('relation', 'withheld')
        self.reject(check_relations, ('rows', withheld, 'relation', 'core_type'),
                    'contains')
        supplies = next(i for i, r in enumerate(self.document['rows'])
                        if r.get('relation', {}).get('core_type') == 'supplies')
        self.reject(check_relations, ('rows', supplies, 'relation', 'medium'),
                    'refrigerant')

    def test_relation_and_service_outcome_mutants(self):
        cases = [(self.first('relation', 'withheld'), 'disposition', 'unknown'),
                 (self.first('relation', 'withheld'), 'reason', NOT_ADOPTED[1]),
                 (self.first('relation', 'unknown'), 'disposition', 'withheld'),
                 (self.first('relation', 'unknown'), 'reason', TOPOLOGY[1]),
                 (self.first('service'), 'disposition', 'unknown'),
                 (self.first('service'), 'reason', UNMAPPED[1])]
        for i, field, value in cases:
            with self.subTest(row=i, field=field):
                self.reject(check_dispositions, ('rows', i, field), value)

    def test_target_construct_mutants(self):
        prefix = ('rows', self.first('relation', 'withheld'), 'target_construct')
        self.reject(check_dispositions, prefix + ('cluster_id',), 144)
        self.reject(check_dispositions, prefix + ('equivalence',), 'Proven')
        self.reject(check_dispositions,
                    ('rows', self.first('relation', 'unknown'), 'target_construct'),
                    TOPOLOGY_CONSTRUCT)

    def test_target_identity_axes_mutants(self):
        # Valid sibling device, cluster and attribute identifiers, not sentinels.
        prefix = ('rows', self.index(), 'target')
        for axis, value in [('device_type_id', 14), ('cluster_id', 156),
                            ('attribute_id', 4)]:
            with self.subTest(axis=axis):
                self.reject(check_target, prefix + (axis,), value)

    def test_phase_restriction_mutants(self):
        prefix = ('rows', self.index(), 'target', 'value', 'emission')
        for axis, value in [('required_dimension', 'evse.dimension.evse'),
                            ('eligible_source_keys', 2),
                            ('value_must_be_non_null', False)]:
            with self.subTest(axis=axis):
                self.reject(check_phase, prefix + (axis,), value)
        self.reject(check_phase, prefix, {})

    def test_phase_association_citation_mutants(self):
        # Each axis of the cited relation identity is varied with a valid sibling.
        prefix = ('rows', self.index(), 'relations', 0)
        cases = [(('pack', 'id'), 'helianthus.pack.infrastructure'),
                 (('pack', 'version'), '1.1.0'),
                 (('id',), 'evse.relation.connector_session'),
                 (('version',), '1.1.0')]
        for path, value in cases:
            with self.subTest(axis=path):
                self.reject(check_phase, prefix + path, value)
        self.reject(check_phase, ('rows', self.index(), 'relations'), [])
        cited = self.index(phase_relation(), 'relation')
        rows = [r for k, r in enumerate(self.document['rows']) if k != cited]
        self.reject(check_phase, ('rows',), rows)
        self.reject(check_phase, ('rows', 0, 'relations'), [phase_relation()])

    def test_fractional_rounding_range_and_refusal_mutants(self):
        prefix = ('rows', self.index(), 'target', 'value')
        cases = [(('conversion', 'algorithm'), 'round'),
                 (('conversion', 'require_integral_result'), False),
                 (('conversion', 'factor'), 1),
                 (('conversion', 'offset'), 1),
                 (('conversion', 'rounding'), 'round'),
                 (('representation', 'minimum'), 0),
                 (('representation', 'maximum'), 2**63 - 1),
                 (('representation', 'nullable'), False),
                 (('on_nonrepresentable',), 'partial_payload')]
        for path, value in cases:
            with self.subTest(axis=path):
                self.reject(check_conversion, prefix + path, value)

    def test_whole_document_guard_mutants(self):
        for guard in GUARDS:
            with self.subTest(guard=guard):
                self.reject(check_guards, ('input_guards', 'whole_document_no_payload'),
                            [g for g in GUARDS if g != guard])

    def test_loss_erasure_mutants(self):
        i = self.index()
        self.reject(check_loss, ('rows', i, 'loss'), [])
        self.reject(check_loss, ('rows', i, 'loss', 0, 'reversible'), True)
        self.reject(check_loss, ('rows', 0, 'loss'), [])
        for kind in ('service', 'relation'):
            with self.subTest(kind=kind):
                self.reject(check_loss, ('rows', self.first(kind), 'loss'), [])
                self.reject(check_loss,
                            ('rows', self.first(kind), 'loss', 0, 'reversible'), True)

    def test_phase_identity_loss_is_not_reinstated_mutant(self):
        i = self.index()
        loss = copy.deepcopy(self.document['rows'][i]['loss'])
        loss.append({'kind': 'identity', 'source_items': ['evse.ac.current'],
                     'description': 'phase identity and endpoint association are lost',
                     'reversible': False})
        self.reject(check_loss, ('rows', i, 'loss'), loss)

    def test_every_other_item_stays_unpromoted_mutants(self):
        for i, row in enumerate(self.document['rows']):
            if row['ref'] == POSITIVE_REF:
                continue
            with self.subTest(item=row['ref']['id'], kind=row['kind']):
                self.reject(check_dispositions, ('rows', i, 'disposition'), 'exact')

    def test_each_unit_conversion_member_is_checked(self):
        """Each member of each conversion, changed alone, is refused.

        ref, cluster, attribute, field and section: another item or Matter element. native_unit
        and semantic_unit: another unit. semantic_unit_by: a unit of its own for the threshold.
        conversion: another factor, divisor, constant, rounding or number of places. writable:
        the other value. vector: another native or semantic value.
        """
        check_unit_conversions(self.document)
        for i, entry in enumerate(self.document['unit_conversions']):
            path = ('unit_conversions', i)
            conversion, vector = entry['conversion'], entry['vector']
            changes = [
                (('ref',), dict(entry['ref'], id='storage.state.soc')),
                (('ref',), dict(entry['ref'], version='9.0.0')),
                (('cluster',), 'Thermostat'), (('attribute',), 'Status'),
                (('section',), entry['section'] + ' x'), (('native_unit',), 'W'),
                (('semantic_unit',), 'unit.watt'), (('writable',), not entry['writable']),
                (('conversion',), dict(conversion, factor=conversion['factor'] * 10)),
                (('conversion',), dict(conversion, divisor=10)),
                (('conversion',), dict(conversion, to_target_rounding='floor')),
                (('conversion',), dict(conversion, to_source_rounding='floor')),
                (('conversion',), dict(conversion, to_source_decimal_places=2)),
                (('conversion',), dict(conversion, divisor_constant='e')),
                (('vector',), dict(vector, native=vector['native'] + 1)),
                (('vector',), dict(vector, semantic={'coefficient': '7', 'exponent10': 0})),
            ]
            if 'field' in entry:
                changes.append((('field',), 'Order'))
            if 'semantic_unit_by' in entry:
                changes.append((('semantic_unit_by',), None))
            for member, replacement in changes:
                with self.subTest(item=entry['ref']['id'], member=member[0], value=replacement):
                    self.reject(check_unit_conversions, path + member, replacement)
        self.reject(check_unit_conversions, ('unit_conversions',), self.document['unit_conversions'][1:])

    def test_each_signed_power_row_is_checked(self):
        check_power_signs(self.document)
        for ident in POWER_SIGNS:
            path = ('rows', self.index(self.ref_of(ident)), 'target', 'value', 'emission', 'sign_rule')
            rule_ = self.document['rows'][path[1]]['target']['value']['emission']['sign_rule']
            for member in rule_:
                with self.subTest(item=ident, member=member):
                    self.reject(check_power_signs, path + (member,), 'another')

    def ref_of(self, ident):
        return next(r['ref'] for r in self.document['rows'] if r['ref']['id'] == ident)

    def test_exact_arithmetic_examples_are_spec_oracles_only(self):
        # Independent rational arithmetic illustrates the contract, not runtime code.
        check_conversion(self.document)
        for amperes, expected in [('1.234', 1234), ('-1.234', -1234), ('0', 0),
                                  ('4611686018427387.904', 2**62),
                                  ('-4611686018427387.904', -(2**62)),
                                  ('0.0001', None),
                                  ('4611686018427387.905', None),
                                  ('-4611686018427387.905', None)]:
            with self.subTest(amperes=amperes):
                exact = Fraction(amperes) * 1000
                result = (int(exact) if exact.denominator == 1 and
                          -(2**62) <= exact <= 2**62 else None)
                self.assertEqual(result, expected)


class Matter161Refusals:
    """One document and the refusal of a changed copy of it."""

    @classmethod
    def setUpClass(cls):
        cls.document = load(LEDGER)

    def refuse(self, checker, path, *replacement):
        """Replace (or, without a replacement, delete) one node and expect a refusal."""
        def changed(node, keys):
            copied = copy.copy(node)
            if len(keys) > 1:
                copied[keys[0]] = changed(node[keys[0]], keys[1:])
            elif replacement:
                self.assertNotEqual(node.get(keys[0]) if isinstance(node, dict) else node[keys[0]],
                                    replacement[0])
                copied[keys[0]] = replacement[0]
            else:
                del copied[keys[0]]
            return copied
        with self.assertRaises(ValueError):
            checker(changed(self.document, list(path)))

    def index(self, ident):
        return next(i for i, r in enumerate(self.document['rows']) if r['ref']['id'] == ident)


class Matter161DeviceTypeSourceTests(Matter161Refusals, unittest.TestCase):
    """Sources of Thermostat, Water Heater, Pump and Heat Pump."""

    def test_mandatory_attributes_have_a_transformed_or_declared_source(self):
        check_device_types(self.document)
        facts = {target_ids(row['target']): i for i, row in mapped_facts(self.document)}
        for position, entry in enumerate(
                self.document['device_type_sources']['device_types'][:len(MANDATORY)]):
            declared = {target_ids(v): i for i, v in enumerate(entry['declared_values'])
                        if 'field' not in v}
            for key in MANDATORY[entry['name']][2]:
                with self.subTest(device=entry['name'], attribute=key):
                    self.assertTrue(key in facts or key in declared)
                    if key in declared:
                        self.refuse(check_device_types, ('device_type_sources', 'device_types',
                                    position, 'declared_values', declared[key]))

    def test_each_mandatory_mapped_attribute_needs_its_row(self):
        # Production mutation: the row goes back to unknown and nothing replaces it.
        needed = {key for spec in MANDATORY.values() for key in spec[2]}
        for key in needed:
            rows = [i for i, r in mapped_facts(self.document) if target_ids(r['target']) == key]
            if not rows:
                continue
            candidate = dict(self.document, rows=[
                dict(r, disposition='unknown') if i in rows else r
                for i, r in enumerate(self.document['rows'])])
            with self.subTest(attribute=key), self.assertRaises(ValueError):
                check_device_types(candidate)

    def test_declared_value_field_mutants(self):
        """Fields and the production mutation each one catches:

        device_type_id, cluster_id, attribute_id: a constant moved to another attribute.
        basis: a constant with neither clause nor design sentence.
        declared: an erased sentence.
        value: a constant without its value.
        """
        values = self.document['device_type_sources']['device_types'][0]['declared_values']
        place = next(i for i, v in enumerate(values) if v['attribute'] == 'ClusterRevision')
        prefix = ('device_type_sources', 'device_types', 0, 'declared_values', place)
        for field, value in [('device_type_id', 0x0303), ('cluster_id', 0x0006),
                             ('attribute_id', 0x0000), ('basis', 'assumed'), ('declared', '')]:
            with self.subTest(field=field):
                self.refuse(check_device_types, prefix + (field,), value)
        self.refuse(check_device_types, prefix + ('value',))
        for field, value in [('name', 'Fan'), ('device_type_id', 0x002B), ('revision', 9)]:
            with self.subTest(entry=field):
                self.refuse(check_device_types,
                            ('device_type_sources', 'device_types', 0, field), value)

    def test_transformed_operations_name_a_catalog_operation_and_its_argument(self):
        """Every identity field of an operation row is varied for every operation.

        argument pack id, pack version, id and version: another argument.
        device type, cluster, attribute: another target. direction: a read used as a write.
        routes: a dropped command. reason and citation: an uncited conversion.
        """
        check_transformed_operations(self.document)
        for ident, spec in OPERATIONS.items():
            row = ('rows', self.index(ident))
            value = row + ('target', 'value')
            cases = [(value + ('argument', 'pack', 'id'), 'helianthus.pack.evse'),
                     (value + ('argument', 'pack', 'version'), '9.0.0'),
                     (value + ('argument', 'id'), 'thermal.mode.system'),
                     (value + ('argument', 'version'), '9.0.0'),
                     (row + ('target', 'device_type_id'), 0x002B),
                     (row + ('target', 'cluster_id'), 0x0202),
                     (row + ('target', 'attribute_id'), 0x0055),
                     (value + ('conversion', 'direction'), 'source_to_target'),
                     (value + ('citation',), ''),
                     (row + ('reason',), 'matter.unmapped.v1'),
                     (row + ('disposition',), 'unknown')]
            cases.append((value + ('routes',), []))
            routes = self.document['rows'][self.index(ident)]['target']['value']['routes']
            writes = [r for r in routes if r['kind'] == 'attribute_write']
            if writes:
                cases.append((value + ('routes',), [r for r in routes if r not in writes]))
            if ident in ENUM_WRITES:
                cases += [(value + ('conversion', 'symbols'), {}),
                          (value + ('conversion', 'code_features'), {})]
            for path, replacement in cases:
                with self.subTest(operation=ident, field=path[2:]):
                    self.refuse(check_transformed_operations, path, replacement)

    def test_system_mode_and_control_sequence_agree_with_the_features(self):
        """Every feature map the target declares reads and accepts its own codes only."""
        zone = self.document['device_type_sources']['device_types'][0]['declared_values']
        cases = {v['attribute']: [c['value'] for c in v['cases']] for v in zone if 'cases' in v}
        combined = self.value_of('thermal.mode.zone')['emission']['combined_mode']['cases']
        codes = {side: set(self.value_of(ident)['conversion']['codes'].values()) for side, ident in [
            ('Heating', 'thermal.mode.zone'), ('Cooling', 'thermal.mode.zone_cooling')]}
        write = self.value_of('thermal.operation.set_zone_mode')['conversion']['code_features']
        for feature, sequence, read in zip(
                cases['FeatureMap'], cases['ControlSequenceOfOperation'],
                [codes['Heating'], codes['Cooling'], {c['value'] for c in combined}]):
            with self.subTest(feature=feature):
                features = {name for name, bit in FEATURE_BITS.items() if feature & bit}
                accepted = {int(code) for code, needed in write.items() if set(needed) <= features}
                self.assertEqual(accepted, read)
                self.assertEqual(sequence, {1: 2, 2: 0, 35: 4}[feature])
                self.assertEqual('AutoMode' in features, {'Heating', 'Cooling'} <= features)

    def test_writing_back_the_declared_control_sequence_requests_nothing(self):
        check_control_sequence_writes(self.document)
        ident = 'thermal.operation.set_control_sequence'
        position = self.index(ident)
        row = self.document['rows'][position]
        self.assertEqual((row['disposition'], row['reason']), UNMAPPED[:2])
        self.assertNotIn('target', row)
        # A zone configured with reheat reads a sequence without it and writes that back.
        mapped = dict(row, disposition='transformed')
        self.refuse(check_control_sequence_writes, ('rows', position), mapped)
        # The same write through a route of another operation.
        routes = ('rows', self.index('thermal.operation.set_zone_mode'), 'target', 'value', 'routes')
        self.refuse(check_control_sequence_writes, routes,
                    [{'kind': 'attribute_write', 'attribute_id': 0x001B}])
        for device, field in [(0, 'write'), (1, 'write')]:
            values = self.document['device_type_sources']['device_types'][device]['declared_values']
            place = next(i for i, v in enumerate(values) if v['attribute_id'] == 0x001B)
            self.refuse(check_control_sequence_writes, ('device_type_sources', 'device_types',
                        device, 'declared_values', place, field), 'HeatingOnly is requested.')

    def test_the_section_states_no_origin_of_its_protocol_data(self):
        """The section names the specification, and no tool, research file or repository."""
        page = (ROOT / 'api/v1/targets/matter-1.6.1-v1.md').read_text()
        section = '\n'.join(page.split('\n## %s\n' % title)[1].split('\n## ')[0] for title in [
            'Thermostat, Water Heater, Pump and Heat Pump',
            'Solar Power, Battery Storage, Energy EVSE and Electrical Sensor'])
        sources = self.document['device_type_sources']
        rows = [r for r in self.document['rows'] if r['ref']['id'] in TRANSFORMED - {'evse.ac.current'}]
        published = section + json.dumps(sources) + json.dumps(rows)
        for origin in ['connectedhomeip', 'SDK', 'target-research', 'go-fabric', 'github.com',
                       'source accounting', 'generated de', 'same source', 'model_source',
                       'schema.json', '_gen.go', 'not compared']:
            with self.subTest(origin=origin):
                self.assertNotIn(origin, published)
        # The page repeats the clause of every declaration beside it.
        def cell(source):
            return source.replace('Matter 1.6.1, ', '').replace(' Specification, ', ', ')
        lines = section.split('\n')
        for row in rows:
            line = next(x for x in lines if x.startswith('| `%s` |' % row['ref']['id']))
            with self.subTest(row=row['ref']['id']):
                self.assertIn(cell(row['target']['value']['citation'].split('; ')[0]), line)
        evidence = sources['evidence']
        named = [[e['identifier'], e['revision'], *e.get('conformance', []), *e.get('attributes', []),
                  *[e[k] for k in ('features', 'commands') if k in e]]
                 for e in evidence['device_types'] + evidence['clusters']]
        named += [[e['source']] for e in evidence['scales']] + [[evidence['global_elements']]]
        named += [v['source'] for e in sources['device_types'] for v in e['declared_values']
                  if v['attribute'] != 'ClusterRevision']
        named += [r['source'] for rules in sources['composition'].values() for r in rules]
        for group in named:
            with self.subTest(sources=group):
                self.assertTrue(any(all(cell(x) in line for x in group) for line in lines))

    def test_every_protocol_declaration_names_specification_version_and_clause(self):
        prefix = ('device_type_sources', 'evidence')
        evidence = self.document['device_type_sources']['evidence']
        check_device_types(self.document)
        for member in ('device_types', 'clusters', 'scales'):
            for i, entry in enumerate(evidence[member]):
                for key in entry:
                    with self.subTest(member=member, entry=i, key=key):
                        self.refuse(check_device_types, prefix + (member, i, key))
        self.refuse(check_device_types, prefix + ('global_elements',), 'established')
        for member, attributes in [('descriptor', DESCRIPTOR), ('every_cluster', GLOBAL_LISTS)]:
            for i, name in enumerate(attributes.values()):
                with self.subTest(attribute=name):
                    self.refuse(check_composition,
                                ('device_type_sources', 'composition', member, i, 'source'))
        for ident, checker in [('thermal.nameplate.pump_maximum_speed', check_transformed_facts),
                               ('thermal.operation.set_pump_running', check_transformed_operations)]:
            path = ('rows', self.index(ident), 'target', 'value', 'citation')
            with self.subTest(row=ident):
                self.refuse(checker, path, 'Matter 1.6.1, the cluster of the attribute')

    def test_every_declared_value_names_specification_version_and_clause(self):
        devices = self.document['device_type_sources']['device_types']
        for i, entry in enumerate(devices):
            checker = check_device_types if i < len(MANDATORY) else check_energy_devices
            for j, value in enumerate(entry['declared_values']):
                path = ('device_type_sources', 'device_types', i, 'declared_values', j, 'source')
                with self.subTest(device=entry['name'], attribute=value['attribute']):
                    self.refuse(checker, path)
                    first = value['source'][0]
                    # No version, no clause number, no clause title, another specification.
                    for broken in [first.replace(' 1.6.1', ''), re.sub(r', \d[\d.]* ', ', ', first),
                                   first[:first.rindex(', ')], 'go-fabric']:
                        if broken != first:
                            self.refuse(checker, path + (0,), broken)

    def pump_attributes(self, published, control):
        """Limit attributes of one pump as the descriptor emits them, with null for no value.

        published: the limit elements the pump publishes. control: its effective control mode.
        A pump with none of the five constant or compensated modes has no endpoint: None.
        """
        declared = next(v for v in self.document['device_type_sources']['device_types'][2][
            'declared_values'] if (v['cluster_id'], v['attribute']) == (0x0200, 'FeatureMap'))
        self.assertIn('at least one of the five constant or compensated modes, so a pump that '
                      'shows none has no endpoint.', declared['declared'])
        bits = declared['bits']
        when = {bit['feature']: bit['when'] for bit in bits}
        features = set()
        for feature, symbol in PUMP_MODES.items():
            limits = ['thermal.nameplate.pump_' + limit for limit in PUMP_LIMITS.get(feature, [])]
            for limit in limits:
                self.assertIn(limit, when[feature])
            self.assertIn('thermal.mode.pump_effective_control is ' + symbol, when[feature])
            if control == symbol or set(limits) & set(published):
                features.add(feature)
        if not features & set(PUMP_LIMITS):
            return None
        exposed = {}
        for ident in QUANTITIES:
            if not ident.startswith('thermal.nameplate.pump_'):
                continue
            target = self.document['rows'][self.index(ident)]['target']
            emission = target['value']['emission']
            needed = emission.get('only_with_any_feature')
            if needed is None or features & set(needed):
                self.assertEqual(emission['absent'], 'null')
                exposed[target['attribute_id']] = published.get(ident)
        return exposed

    def test_pump_limits_need_their_feature_or_auto(self):
        always = {0x0000: None, 0x0001: None, 0x0002: None}
        # A constant-speed pump without limits or automatic control: SPD alone.
        self.assertEqual(self.pump_attributes({}, 'constant_speed'),
                         always | {0x0007: None, 0x0008: None})
        # Its own feature: the limit the pump does not publish is null.
        self.assertEqual(
            self.pump_attributes({'thermal.nameplate.pump_maximum_compensated_pressure': 60000},
                                 'proportional_pressure'),
            always | {0x0005: None, 0x0006: 60000})
        # AUTO beside one mode exposes every limit; AUTO alone gives no endpoint.
        self.assertEqual(
            self.pump_attributes({'thermal.nameplate.pump_maximum_constant_speed': 50}, 'automatic'),
            dict.fromkeys(range(0x0000, 0x000D)) | {0x0008: 50})
        self.assertIsNone(self.pump_attributes({}, 'automatic'))
        self.assertEqual(len(PUMP_GATES), 10)
        for ident, gate in PUMP_GATES.items():
            path = ('rows', self.index(ident), 'target', 'value', 'emission', 'only_with_any_feature')
            with self.subTest(limit=ident):
                self.refuse(check_transformed_facts, path)
                self.refuse(check_transformed_facts, path, gate[:1])
                self.refuse(check_transformed_facts, path, ['LOCAL', 'AUTO'])

    def test_values_and_requests_stay_within_the_advertised_features(self):
        """Each case is the production mutation that lets one unadvertised value through."""
        def value(ident):
            return ('rows', self.index(ident), 'target', 'value')
        # A cooling-only zone with a heating limit or with a heating mode.
        for ident, feature in FEATURE_GATES.items():
            with self.subTest(fact=ident):
                gate = value(ident) + ('emission', 'only_with_feature')
                self.refuse(check_transformed_facts, gate)
                self.refuse(check_transformed_facts, gate,
                            'Cooling' if feature == 'Heating' else 'Heating')
        zone = value('thermal.operation.set_zone_mode') + ('conversion',)
        self.refuse(check_transformed_facts,
                    value('thermal.mode.zone') + ('conversion', 'cooling_codes'), {})
        self.refuse(check_transformed_operations, zone + ('symbols', '3'), 'thermal.mode.zone.auto')
        # A constant-pressure pump that reports Minimum, and a write of each gated mode.
        features = self.document['device_type_sources']['device_types'][2]['declared_values'][0]
        for position, rule_ in enumerate(features['bits']):
            if rule_['feature'] in ('SPD', 'LOCAL'):
                path = ('device_type_sources', 'device_types', 2, 'declared_values', 0, 'bits', position)
                with self.subTest(feature=rule_['feature']):
                    self.refuse(check_pump_features, path)
                    self.refuse(check_pump_features, path + ('when',),
                                'the pump publishes thermal.nameplate.pump_maximum_constant_speed')
        pump = value('thermal.operation.set_pump_operation_mode') + ('conversion', 'code_features')
        for code in ('1', '2', '3'):
            with self.subTest(pump_mode=code):
                self.refuse(check_transformed_operations, pump + (code,))
        # A hot water circuit that advertises only some of the modes.
        self.refuse(check_transformed_facts, value('thermal.mode.dhw') + ('emission', 'member_of'))
        self.refuse(check_transformed_operations,
                    value('thermal.operation.set_dhw_mode') + ('member_of',))
        # A Boost with tank percentages, and one with TargetReheat above TargetPercentage.
        management = [v['value'] for v in self.document['device_type_sources']['device_types'][1][
            'declared_values'] if (v['cluster_id'], v['attribute']) == (0x0094, 'FeatureMap')]
        self.assertEqual(management, [0])
        boost = value('thermal.operation.set_dhw_boost') + ('routes', 0, 'parameters')
        self.refuse(check_transformed_operations, boost + (4, 'only_with_feature'))
        self.refuse(check_transformed_operations, boost + (5, 'only_with_feature'))
        self.refuse(check_transformed_operations, boost + (5, 'representation', 'maximum_field'))

    def test_no_request_reaches_an_operation_of_a_side_without_its_feature(self):
        def reached(features, matches):
            return {ident for ident in OPERATIONS if OPERATIONS[ident][0] == 0x0301
                    for route in self.document['rows'][self.index(ident)]['target']['value']['routes']
                    if matches(ident, route) and route['only_with_feature'] in features}

        def mode(value):
            return lambda _, route: value in route.get('mode_values', [])

        def cooling_write(ident, route):
            return route['kind'] == 'attribute_write' and OPERATIONS[ident][3] in COOLING_FACTS
        heating = {'thermal.operation.set_occupied_heating', 'thermal.operation.set_temperature'}
        cooled = {'thermal.operation.set_occupied_cooling'}
        # SetpointRaiseLower modes Heat, Cool and Both on each kind of zone.
        for features, wanted in [({'Heating'}, [heating, set(), heating]),
                                 ({'Cooling'}, [set(), cooled, cooled]),
                                 ({'Heating', 'Cooling'}, [heating, cooled, heating | cooled])]:
            with self.subTest(features=sorted(features)):
                self.assertEqual([reached(features, mode(value)) for value in (0, 1, 2)], wanted)
        self.assertEqual(reached({'Heating'}, cooling_write), set())
        cooling = {ident for ident, spec in OPERATIONS.items() if spec[3] in COOLING_FACTS}
        self.assertEqual(reached({'Heating', 'Cooling'}, cooling_write), cooling)
        zone = {ident for ident, spec in OPERATIONS.items() if spec[0] == 0x0301}
        self.assertEqual(reached({'Heating'}, lambda *_: True), zone - cooling)
        self.assertEqual(reached({'Cooling'}, lambda *_: True), cooling)
        for ident in zone:
            routes = ('rows', self.index(ident), 'target', 'value', 'routes')
            other = 'Heating' if ident in cooling else 'Cooling'
            for i, _ in enumerate(self.document['rows'][routes[1]]['target']['value']['routes']):
                with self.subTest(operation=ident, route=i):
                    self.refuse(check_transformed_operations, routes + (i, 'only_with_feature'))
                    self.refuse(check_transformed_operations, routes + (i, 'only_with_feature'), other)

    def test_cooling_is_counted_as_mapped(self):
        facts = set(QUANTITIES) | set(CODES) | set(BOOLEANS)
        self.assertLessEqual(COOLING_FACTS | {DEAD_BAND}, facts)
        for name, count in [('api/v1/targets/matter-1.6.1-v1.md', len(facts)),
                            ('CHANGELOG.md', 55)]:
            text = ' '.join((ROOT / name).read_text().split())
            with self.subTest(page=name):
                self.assertNotIn('Cooling is not exposed', text)
                self.assertRegex(text, r'\b%d facts and %d operations (of [a-z ,]+ )?are mapped'
                                 % (count, len(OPERATIONS)))

    def test_source_keys_use_the_declared_qualifier_values(self):
        check_required_qualifiers(self.document)
        wanted = ('rows', self.index('thermal.energy.electrical_consumed'), 'target', 'value',
                  'emission', 'required_qualifiers')
        for value in ['thermal.dimension.period.day', 'lifetime']:
            self.refuse(check_required_qualifiers, wanted + ('thermal.dimension.period',), value)
        self.refuse(check_required_qualifiers, wanted + ('thermal.dimension.period_offset',), '0')
        for name in ['thermal.dimension.period', 'thermal.dimension.period_offset']:
            self.refuse(check_required_qualifiers, wanted + (name,))

    def test_energy_management_states_need_no_unset_feature(self):
        declared = next(v for v in self.document['device_type_sources']['device_types'][3][
            'declared_values'] if (v['cluster_id'], v['attribute']) == (0x0098, 'FeatureMap'))
        # PowerAdjustment alone: its state has its own code, and paused still has none.
        self.assertEqual(declared['value'], 1)
        row = ('rows', self.index('energy.esa.state'), 'target', 'value')
        for symbol, code in [('power_adjust_active', 1), ('paused', 4)]:
            with self.subTest(symbol=symbol):
                self.refuse(check_transformed_facts,
                            row + ('conversion', 'codes', 'energy.esa.state.' + symbol), code)
        self.refuse(check_transformed_facts, row + ('representation', 'maximum'), 4)

    def test_composition_values_have_a_source(self):
        prefix = ('device_type_sources', 'composition')
        check_composition(self.document)
        for member, attributes in [('descriptor', DESCRIPTOR), ('every_cluster', GLOBAL_LISTS)]:
            for i, name in enumerate(attributes.values()):
                with self.subTest(attribute=name):
                    self.refuse(check_composition, prefix + (member, i))
                    self.refuse(check_composition, prefix + (member, i, 'declared'), '')
        for i, entry in enumerate(self.document['device_type_sources']['device_types']):
            checker = check_composition if i < len(MANDATORY) else check_energy_devices
            for j, _ in enumerate(entry['endpoints']):
                path = ('device_type_sources', 'device_types', i, 'endpoints', j)
                for member in ['device_type_list', 'server_list', 'parts_list']:
                    with self.subTest(device=entry['name'], endpoint=j, member=member):
                        self.refuse(checker, path + (member,), [0x0016])

    def test_capacity_has_one_source_and_the_step_of_its_clause(self):
        row = self.document['rows'][self.index('thermal.measurement.pump_capacity')]
        self.assertEqual((row['disposition'], row['reason']), ('transformed', CITED_REASON))
        self.assertEqual([v for v in self.document['device_type_sources']['device_types'][2][
            'declared_values'] if v['attribute'] == 'Capacity'], [])
        scale = next(x for x in self.document['device_type_sources']['evidence']['scales']
                     if x['attribute'] == 'Capacity')
        self.assertEqual((scale['step'], scale['source']),
                         ('0.005 percent', APP + '4.2.7.17 Capacity Attribute'))
        # The step in the descriptor is the step of the clause: 1 / 20000 is 0.005 percent.
        conversion = row['target']['value']['conversion']
        self.assertEqual(Fraction(conversion['divisor'], conversion['factor']), Fraction(5, 100000))

    def test_energy_period_needs_qualified_time_inputs(self):
        period = next(v for v in self.document['device_type_sources']['device_types'][3][
            'declared_values'] if v['attribute'] == 'PeriodicEnergyImported')
        self.assertEqual([c['value'] for c in period['cases']],
                         ['start_of_day_and_observation_time', None])
        for name in ['equipment.time.timezone', 'clock.utc']:
            self.assertIn(name, period['cases'][0]['when'])
        emission = ('rows', self.index('thermal.energy.electrical_consumed'), 'target', 'value',
                    'emission')
        self.refuse(check_transformed_facts, emission + ('required_time_inputs',))
        self.refuse(check_transformed_facts, emission + ('required_time_inputs', 'timezone'))
        self.refuse(check_transformed_facts,
                    emission + ('required_time_inputs', 'observation_clock'), 'clock.source')
        self.refuse(check_transformed_facts, emission + ('time_inputs_absent',), 'attribute_omitted')

    def test_boost_fills_every_operation_parameter(self):
        value = ('rows', self.index('thermal.operation.set_dhw_boost'), 'target', 'value')
        node = self.document
        for key in value:
            node = node[key]
        self.assertEqual({p['field']: p['item']['id'] for p in node['routes'][0]['parameters']}, {
            'BoostInfo.Duration': 'thermal.dhw.boost_duration',
            'BoostInfo.OneShot': 'thermal.dhw.boost_one_shot',
            'BoostInfo.EmergencyBoost': 'thermal.dhw.boost_emergency',
            'BoostInfo.TemporarySetpoint': 'thermal.dhw.boost_temporary_setpoint',
            'BoostInfo.TargetPercentage': 'thermal.dhw.boost_target_ratio',
            'BoostInfo.TargetReheat': 'thermal.dhw.boost_target_reheat_ratio'})
        self.refuse(check_transformed_operations, value + ('routes', 0, 'parameters', 5))

    def test_fact_target_and_conversion_mutants(self):
        for ident in list(QUANTITIES) + list(CODES) + list(BOOLEANS):
            row = ('rows', self.index(ident))
            value = row + ('target', 'value')
            cases = [(row + ('target', 'device_type_id'), 0x002B),
                     (row + ('target', 'cluster_id'), 0x0202),
                     (row + ('target', 'attribute_id'), 0x0055),
                     (value + ('emission', 'required_dimension'), 'thermal.dimension.fan'),
                     (value + ('emission', 'eligible_source_keys'), 2),
                     (value + ('emission', 'value_must_be_non_null'), ident in NULL_WHEN_ABSENT),
                     (value + ('representation', 'nullable'), ident not in NULL_WHEN_ABSENT),
                     (value + ('on_nonrepresentable',), 'partial_payload'),
                     (value + ('citation',), ''),
                     (row + ('reason',), 'matter.unmapped.v1'),
                     (row + ('disposition',), 'unknown')]
            if ident in QUANTITIES:
                cases += [(value + ('conversion', 'factor'), 7), (value + ('conversion', 'divisor'), 7),
                          (value + ('conversion', 'offset'), 7), (value + ('conversion', 'rounding'), 'down'),
                          (value + ('representation', 'minimum'), 7),
                          (value + ('representation', 'maximum'), 7)]
            if ident in CODES:
                symbol = ident + '.' + next(iter(CODES[ident][4]))
                cases += [(value + ('conversion', 'codes', symbol), 77),
                          (value + ('representation', 'minimum'), 1),
                          (value + ('representation', 'maximum'), 0)]
            for path, replacement in cases:
                with self.subTest(fact=ident, field=path[2:]):
                    self.refuse(check_transformed_facts, path, replacement)

    def test_transformed_row_loss_mutants(self):
        for ident in sorted(TRANSFORMED - {'evse.ac.current'}):
            row = ('rows', self.index(ident), 'loss')
            with self.subTest(ident=ident):
                self.refuse(check_loss, row, [])
                self.refuse(check_loss, row + (0, 'reversible'), True)
                self.refuse(check_loss, row + (0, 'source_items'), ['evse.ac.current'])

    def test_a_feature_needs_the_setpoint_and_the_mode_of_its_side(self):
        values = {(v['cluster'], v['attribute']): v for v in
                  self.document['device_type_sources']['device_types'][0]['declared_values']}
        features = values['Thermostat', 'FeatureMap']['cases']
        sequence = values['Thermostat', 'ControlSequenceOfOperation']['cases']
        heating = ('a heating setpoint (thermal.setpoint.occupied_heating or '
                   'thermal.setpoint.temperature_setpoint) and thermal.mode.zone')
        cooling = 'thermal.setpoint.occupied_cooling and thermal.mode.zone_cooling'
        wanted = ['the zone publishes %s, and not both %s' % (heating, cooling),
                  'the zone publishes %s, and not both %s' % (cooling, heating),
                  'the zone publishes %s, and also %s' % (heating, cooling)]
        self.assertEqual([c['value'] for c in features], [1, 2, 35])
        self.assertEqual([c['value'] for c in sequence], [2, 0, 4])
        self.assertEqual([c['when'] for c in features], wanted)
        self.assertEqual([c['when'] for c in sequence], wanted)

    def declared(self, device, attribute, cluster=0x0201):
        return next(v for v in self.document['device_type_sources']['device_types'][device][
            'declared_values'] if (v['cluster_id'], v['attribute']) == (cluster, attribute))

    def centi(self, ident, celsius):
        """A published temperature after the conversion of its row."""
        conversion = self.value_of(ident)['conversion']
        return round((Fraction(str(celsius)) + Fraction('273.15')) * conversion['factor']
                     / conversion['divisor'] + conversion['offset'])

    def reported_limits(self, device, setpoint, published):
        """Limit attributes of a zone (device 0) or circuit (device 1), all in 0.01 degree."""
        reported = {}
        for ident in sorted(HEATING_LIMITS):
            row = self.document['rows'][self.index(ident)]['target']
            if row['device_type_id'] != (0x0301, 0x050F)[device]:
                continue
            emission = row['value']['emission']
            self.assertEqual(emission['must_admit'], 'OccupiedHeatingSetpoint')
            name = attribute_clause(0x0201, row['attribute_id']).split()[-2]
            value = self.centi(ident, published[ident]) if ident in published else None
            if value is not None and (value > setpoint if 'Min' in name else value < setpoint):
                value = None
            if value is None and emission['absent'] == 'declared_value':
                value = self.declared(device, name)['value']
            if value is not None:
                reported[name] = value
        return reported

    def raised(self, ident, setpoint, amount, reported):
        """Setpoint that SetpointRaiseLower requests, with the limits the row names."""
        route = next(r for r in self.value_of(ident)['routes'] if r['kind'] == 'command')
        low, high = (next(reported[name] for name in route['limits'][side] if name in reported)
                     for side in ('minimum', 'maximum'))
        self.assertEqual(route['limits']['outside'], 'clamp')
        step = Fraction(route['amount']['factor'], route['amount']['divisor']) * 100
        return min(max(setpoint + amount * step, low), high)

    def test_the_setpoint_is_inside_the_reported_limits(self):
        zone, dhw = 'thermal.setpoint.occupied_heating', 'thermal.setpoint.dhw_temperature_setpoint'
        lowest, highest = 'thermal.dhw.setpoint_temperature_minimum', 'thermal.dhw.setpoint_temperature_maximum'
        absolute = 'thermal.limit.absolute_%s_heating_setpoint'
        wide = {'AbsMinHeatSetpointLimit': -5000, 'AbsMaxHeatSetpointLimit': 15000}
        for name, device, ident, celsius, published, wanted in [
                ('hot water with limits', 1, dhw, 55, {lowest: 35, highest: 65},
                 {'AbsMinHeatSetpointLimit': 3500, 'AbsMaxHeatSetpointLimit': 6500}),
                ('hot water without limits', 1, dhw, 55, {}, wide),
                ('zone below 7', 0, zone, 5, {}, wide),
                ('zone above 30', 0, zone, 35, {}, wide),
                ('zone with one limit', 0, zone, 5, {'thermal.limit.maximum_heating_setpoint': 28},
                 wide | {'MaxHeatSetpointLimit': 2800}),
                ('zone with a limit that excludes it', 0, zone, 5, {absolute % 'minimum': 7,
                                                                 absolute % 'maximum': 30},
                 {'AbsMinHeatSetpointLimit': -5000, 'AbsMaxHeatSetpointLimit': 3000}),
                ('hot water with a limit that excludes it', 1, dhw, 55, {lowest: 35, highest: 50},
                 {'AbsMinHeatSetpointLimit': 3500, 'AbsMaxHeatSetpointLimit': 15000})]:
            with self.subTest(case=name):
                setpoint = self.centi(ident, celsius)
                reported = self.reported_limits(device, setpoint, published)
                self.assertEqual(reported, wanted)
                for limit, value in reported.items():
                    self.assertTrue(value <= setpoint if 'Min' in limit else value >= setpoint)

    def test_declared_limits_are_the_range_of_the_setpoint_in_the_pack(self):
        pack = (ROOT / 'api/v1/packs/thermal-hvac-v1.md').read_text().split('\n')
        for ident in ['thermal.setpoint.occupied_heating', 'thermal.setpoint.temperature_setpoint',
                      'thermal.setpoint.dhw_temperature_setpoint']:
            line = next(x for x in pack if x.startswith('| `%s` | quantity' % ident))
            bounds = line.split('|')[5].strip().split(' to ')
            wanted = [round(Fraction(kelvin) * 100 - 27315) for kelvin in bounds]
            for device in (0, 1):
                with self.subTest(setpoint=ident, device=device):
                    self.assertEqual([self.declared(device, 'Abs%sHeatSetpointLimit' % side)['value']
                                      for side in ('Min', 'Max')], wanted)
        line = next(x for x in pack if x.startswith('| `thermal.setpoint.occupied_cooling` | quantity'))
        bounds = line.split('|')[5].strip().split(' to ')
        self.assertEqual([self.declared(0, 'Abs%sCoolSetpointLimit' % side)['value']
                          for side in ('Min', 'Max')],
                         [round(Fraction(kelvin) * 100 - 27315) for kelvin in bounds])

    def test_setpoint_limit_mutants(self):
        for (device, _, attribute), ident in DECLARED_FALLBACKS.items():
            position = [0x0301, 0x050F].index(device)
            values = self.document['device_type_sources']['device_types'][position]['declared_values']
            place = next(i for i, v in enumerate(values)
                         if (v['cluster_id'], v['attribute_id']) == (0x0201, attribute))
            path = ('device_type_sources', 'device_types', position, 'declared_values', place)
            emission = ('rows', self.index(ident), 'target', 'value', 'emission')
            with self.subTest(limit=ident):
                # Without the declared value the default range of the cluster applies.
                self.refuse(check_device_types, path)
                self.refuse(check_device_types, path + ('only_without',))
                self.refuse(check_transformed_facts, emission + ('absent',), 'attribute_omitted')
        for ident in HEATING_LIMITS | COOLING_LIMITS:
            emission = ('rows', self.index(ident), 'target', 'value', 'emission')
            with self.subTest(setpoint_of=ident):
                self.refuse(check_transformed_facts, emission + ('must_admit',))
        kept = ('rows', self.index(DEAD_BAND), 'target', 'value', 'emission', 'must_be_kept_by')
        self.refuse(check_transformed_facts, kept)
        self.refuse(check_transformed_facts, kept, ['OccupiedHeatingSetpoint'])
        for side in ('minimum', 'maximum'):
            selection = ('rows', self.index('thermal.dhw.setpoint_temperature_' + side), 'target',
                         'value', 'emission', 'selected_by_qualifier')
            with self.subTest(record=side):
                self.refuse(check_transformed_facts, selection + ('records',), 2)
                self.refuse(check_required_qualifiers, selection)
                self.refuse(check_required_qualifiers, selection + ('record_value',),
                            'thermal.setpoint.dhw_temperature_setpoint')

    def test_raise_and_lower_stop_at_the_reported_limits(self):
        dhw, zone = 'thermal.operation.set_dhw_temperature', 'thermal.operation.set_occupied_heating'
        published = {'thermal.dhw.setpoint_temperature_minimum': 35,
                     'thermal.dhw.setpoint_temperature_maximum': 60}
        circuit = self.reported_limits(1, 5500, published)
        open_circuit = self.reported_limits(1, 5500, {})
        narrow = self.reported_limits(0, 2000, {
            'thermal.limit.minimum_heating_setpoint': 18, 'thermal.limit.maximum_heating_setpoint': 22,
            'thermal.limit.absolute_maximum_heating_setpoint': 28})
        for ident, setpoint, amount, reported, wanted in [
                (dhw, 5500, 20, circuit, 5700), (dhw, 5500, 100, circuit, 6000),
                (dhw, 4000, -100, circuit, 3500), (dhw, 5500, 100, open_circuit, 6500),
                (zone, 2000, 10, narrow, 2100), (zone, 2000, 30, narrow, 2200),
                (zone, 2000, -30, narrow, 1800)]:
            with self.subTest(operation=ident, amount=amount, wanted=wanted):
                self.assertEqual(self.raised(ident, setpoint, amount, reported), wanted)
        for ident in SETPOINT_OPERATIONS:
            routes = ('rows', self.index(ident), 'target', 'value', 'routes')
            for i in (0, 1):
                with self.subTest(operation=ident, route=i):
                    self.refuse(check_transformed_operations, routes + (i, 'limits'))
                    self.refuse(check_transformed_operations, routes + (i, 'limits', 'outside'), 'ignored')
        boost = ('rows', self.index('thermal.operation.set_dhw_boost'), 'target', 'value', 'routes', 0,
                 'parameters', 3)
        self.assertEqual(self.value_of('thermal.operation.set_dhw_boost')['routes'][0]['parameters'][3][
            'field'], 'BoostInfo.TemporarySetpoint')
        self.refuse(check_transformed_operations, boost + ('limits',))

    def written_mode(self, operation, current, code):
        """Symbol a SystemMode write requests, None for none, 'refused' for a refusal."""
        value = self.value_of(operation)
        route = next(r for r in value['routes'] if r['kind'] == 'attribute_write')
        if operation == 'thermal.operation.set_zone_mode':
            reported = self.value_of('thermal.mode.zone')['conversion']['codes'][
                'thermal.mode.zone.' + current]
            needed = value['conversion']['code_features'].get(str(code))
            if needed is None or not set(needed) <= {'Heating'}:
                return 'refused'
        else:
            off, other = self.declared(1, 'SystemMode')['cases']
            reported = off['value'] if off['when'] == 'thermal.mode.dhw is ' + current else other['value']
        if 'reported_value' in route and code == reported:
            return None
        symbols = route.get('symbols', value['conversion'].get('symbols'))
        return symbols[str(code)].rsplit('.', 1)[1] if str(code) in symbols else 'refused'

    def test_writing_the_reported_system_mode_requests_nothing(self):
        zone, dhw = 'thermal.operation.set_zone_mode', 'thermal.operation.set_dhw_mode'
        for operation, current, code, wanted in [
                (dhw, 'vacation', 4, None), (dhw, 'eco', 4, None), (dhw, 'manual', 4, None),
                (dhw, 'off', 0, None), (dhw, 'off', 4, 'auto'), (dhw, 'vacation', 0, 'off'),
                (zone, 'comfort', 4, None), (zone, 'eco', 4, None), (zone, 'on', 4, None),
                (zone, 'off', 0, None), (zone, 'off', 4, 'auto'), (zone, 'comfort', 0, 'off'),
                (zone, 'comfort', 3, 'refused'), (zone, 'comfort', 1, 'refused'),
                (zone, 'comfort', 5, 'refused')]:
            with self.subTest(operation=operation, current=current, code=code):
                self.assertEqual(self.written_mode(operation, current, code), wanted)
        for operation, place in [(zone, 0), (dhw, 1)]:
            with self.subTest(mutant=operation):
                self.refuse(check_transformed_operations, ('rows', self.index(operation), 'target',
                                                           'value', 'routes', place, 'reported_value'))

    def test_groups_cluster_and_grid_tag_are_declared(self):
        support = self.declared(0, 'NameSupport', 0x0004)['value']
        features = self.declared(0, 'FeatureMap', 0x0004)['value']
        # Bit 7 of NameSupport equals bit 0 of the feature map, and no other bit is set.
        self.assertEqual((support, features), (0x80, 1))
        # No fact holds a group table.
        self.assertEqual([r['ref']['id'] for _, r in mapped_facts(self.document)
                          if r['target']['cluster_id'] == 0x0004], [])
        entry = self.document['device_type_sources']['device_types'][3]
        tags = {v['device_type_id']: v['value'] for v in entry['declared_values']
                if v['attribute'] == 'TagList'}
        self.assertEqual(tags[0x0011], {'MfgCode': None, 'NamespaceID': 0x0F, 'Tag': 0x01})

    def test_page_names_the_rows_that_use_field(self):
        page = (ROOT / 'api/v1/targets/matter-1.6.1-v1.md').read_text()
        sentence = page.split('rows use `field`:')[1].split('No roster row uses')[0]
        self.assertEqual(set(re.findall(r'`([a-z_.]+)`', sentence)), set(FIELDS) - set(ACCURACY))
        self.assertIn('%d rows use `field`:' % len(FIELDS), page)
        self.assertIn('the %d accuracy facts named above' % len(ACCURACY), ' '.join(sentence.split()))

    def test_hot_water_modes_have_one_label_and_tag_list_each(self):
        values = {v.get('field'): v for v in
                  self.document['device_type_sources']['device_types'][1]['declared_values']}
        symbols = {'thermal.mode.dhw_supported.' + s for s in DHW_MODES}
        self.assertEqual(set(values['SupportedModes.Label']['values']), symbols)
        self.assertEqual(values['SupportedModes.ModeTags']['values'], {
            'thermal.mode.dhw_supported.' + symbol: [{'Value': tag} for tag in tags]
            for symbol, tags in [('off', [0x4000]), ('auto', [0, 0x4002]), ('eco', [4]),
                                 ('manual', [0x4001]), ('on', [0x4001]), ('timed', [0x4002]),
                                 ('vacation', [5])]})

    def test_mode_tag_mutants(self):
        """The one member of a ModeTagStruct entry, and the mutation each case catches.

        Value: a bare integer instead of the struct, a missing Value, a Value that is not an
        integer, and an MfgCode that no tag of the standard namespaces carries.
        """
        values = self.document['device_type_sources']['device_types'][1]['declared_values']
        place = next(i for i, v in enumerate(values) if v.get('field') == 'SupportedModes.ModeTags')
        for symbol, tags in values[place]['values'].items():
            path = ('device_type_sources', 'device_types', 1, 'declared_values', place, 'values',
                    symbol)
            for broken in [[tags[0]['Value']], [{}], [{'Value': '0'}],
                           [{'Value': tags[0]['Value'], 'MfgCode': 1}], []]:
                with self.subTest(symbol=symbol, broken=broken):
                    self.refuse(check_mode_tags, path, broken)

    def hot_water_entries(self, reported):
        """SupportedModes of a circuit that reports these symbols: number, label and tags."""
        values = {v.get('field'): v['values'] for v in self.document['device_type_sources'][
            'device_types'][1]['declared_values'] if 'values' in v}
        codes = self.value_of('thermal.mode.dhw_supported')['conversion']['codes']
        entries = {(codes[ident], values['SupportedModes.Label'][ident],
                    frozenset(tag['Value'] for tag in values['SupportedModes.ModeTags'][ident]))
                   for ident in ('thermal.mode.dhw_supported.' + s for s in reported)}
        # Number, label and tag set are each unique in the list.
        for part in zip(*entries):
            self.assertEqual(len(set(part)), len(entries))
        return entries

    def value_of(self, ident):
        return self.document['rows'][self.index(ident)]['target']['value']

    def requested_mode(self, code, reported):
        conversion = self.value_of('thermal.operation.set_dhw_mode')['conversion']
        symbol = conversion['symbols'].get(str(code))
        if symbol is None:
            return None
        if symbol.rsplit('.', 1)[1] not in reported:
            symbol = conversion['if_not_supported'].get(symbol, symbol)
        symbol = symbol.rsplit('.', 1)[1]
        return symbol if symbol in reported else None

    def test_manual_and_on_are_one_hot_water_mode(self):
        check_shared_hot_water_mode(self.document)
        manual = (3, 'Manual', frozenset([0x4001]))
        off = (0, 'Off', frozenset([0x4000]))
        read = self.value_of('thermal.mode.dhw')['conversion']['codes']
        for reported, wanted in [({'off', 'manual', 'on'}, 'manual'), ({'off', 'manual'}, 'manual'),
                                 ({'off', 'on'}, 'on'), ({'off', 'eco'}, None)]:
            with self.subTest(reported=sorted(reported)):
                entries = self.hot_water_entries(reported)
                self.assertEqual(manual in entries, wanted is not None)
                self.assertIn(off, entries)
                self.assertEqual(self.requested_mode(3, reported), wanted)
                self.assertIsNone(self.requested_mode(4, reported))
                for symbol in reported & {'manual', 'on'}:
                    self.assertEqual(read['thermal.mode.dhw.' + symbol], 3)
        self.assertEqual(len(self.hot_water_entries(DHW_MODES)), len(DHW_MODES) - 1)
        write = ('rows', self.index('thermal.operation.set_dhw_mode'), 'target', 'value', 'conversion')
        self.refuse(check_shared_hot_water_mode, write + ('if_not_supported',))
        self.refuse(check_shared_hot_water_mode, write + ('symbols', '3'), 'thermal.mode.dhw.on')
        self.refuse(check_shared_hot_water_mode, write + ('symbols', '4'), 'thermal.mode.dhw.on')
        self.refuse(check_shared_hot_water_mode, (
            'rows', self.index('thermal.mode.dhw_supported'), 'target', 'value', 'conversion',
            'algorithm'), 'one_entry_per_symbol')

    def capability(self, ranges, cause):
        """PowerAdjustmentCapability of a subject: ranges by index, limits in SI units."""
        declared = next(v for v in self.document['device_type_sources']['device_types'][3][
            'declared_values'] if v.get('field') == 'PowerAdjustmentCapability')
        self.assertEqual([c['value'] for c in declared['cases']], ['one_entry_per_complete_range', None])
        entries = []
        for index in sorted(ranges):
            if set(ranges[index]) == set(RANGE_FIELDS):
                entries.append({RANGE_FIELDS[ident]: limit * self.value_of(ident)['conversion']['factor']
                                for ident, limit in ranges[index].items()})
        if not entries or cause is None:
            return None
        codes = self.value_of('energy.esa.adjustment_cause')['conversion']['codes']
        return {'PowerAdjustCapability': entries, 'Cause': codes['energy.esa.adjustment_cause.' + cause]}

    def answer(self, command, state, capability=None, opt_out=0, fields=(0, 0, 0)):
        """Status of the first published refusal that holds, or the request that is sent."""
        power, duration, cause = fields
        value = self.value_of('energy.operation.adjust_power')
        route = next(r for r in value['routes'] if r['command'] == command)
        entries = (capability or {'PowerAdjustCapability': []})['PowerAdjustCapability']
        holds = {
            'PowerAdjustmentCapability is null': capability is None,
            'no entry of PowerAdjustmentCapability admits both Power and Duration': not any(
                e['MinPower'] <= power <= e['MaxPower'] and
                e['MinDuration'] <= duration <= e['MaxDuration'] for e in entries),
            'OptOutState does not permit Cause': bool(opt_out >> cause & 1),
            'ESAState is neither Online nor PowerAdjustActive': state not in (1, 3),
            'ESAState is not PowerAdjustActive': state != 3}
        for refusal in route['refusals']:
            if holds[refusal['when']]:
                return refusal['status']
        if 'fixed_parameters' in route:
            return route['fixed_parameters'][0]['value']
        return (Fraction(power, value['conversion']['factor']), duration,
                route['parameters'][1]['conversion']['symbols'][str(cause)].rsplit('.', 1)[1])

    def test_power_adjustment_without_a_published_range_is_null_and_refused(self):
        limits = dict(zip(RANGE_FIELDS, [500, 2000, 60, 3600]))
        partial = dict(list(limits.items())[:3])
        for ranges, cause in [({}, None), ({}, 'no_adjustment'), ({0: partial}, 'no_adjustment'),
                              ({0: limits}, None)]:
            with self.subTest(ranges=len(ranges), cause=cause):
                capability = self.capability(ranges, cause)
                self.assertIsNone(capability)
                self.assertEqual(self.answer('PowerAdjustRequest', 1, capability,
                                             fields=(1000000, 600, 0)), 'CONSTRAINT_ERROR')
        capability = self.capability({1: partial, 0: limits}, 'no_adjustment')
        self.assertEqual(capability, {'Cause': 0, 'PowerAdjustCapability': [
            {'MinPower': 500000, 'MaxPower': 2000000, 'MinDuration': 60, 'MaxDuration': 3600}]})
        for state, opt_out, fields, wanted in [
                (1, 0, (1000000, 600, 0), (1000, 600, 'local_optimization')),
                (3, 1, (1000000, 600, 1), (1000, 600, 'grid_optimization')),
                (1, 0, (3000000, 600, 0), 'CONSTRAINT_ERROR'),
                (1, 0, (1000000, 30, 0), 'CONSTRAINT_ERROR'),
                (1, 1, (1000000, 600, 0), 'CONSTRAINT_ERROR'),
                (1, 2, (1000000, 600, 1), 'CONSTRAINT_ERROR'),
                (1, 3, (1000000, 600, 1), 'CONSTRAINT_ERROR'),
                (0, 0, (1000000, 600, 0), 'FAILURE'), (2, 0, (1000000, 600, 0), 'FAILURE')]:
            with self.subTest(state=state, opt_out=opt_out, fields=fields):
                self.assertEqual(self.answer('PowerAdjustRequest', state, capability, opt_out, fields),
                                 wanted)
        self.assertEqual(self.answer('CancelPowerAdjustRequest', 1), 'INVALID_IN_STATE')
        self.assertEqual(self.answer('CancelPowerAdjustRequest', 3), 0)

    def test_power_adjustment_mutants(self):
        check_power_adjustment(self.document)
        for ident in RANGE_FIELDS:
            emission = ('rows', self.index(ident), 'target', 'value', 'emission')
            with self.subTest(limit=ident):
                self.refuse(check_power_adjustment, emission + ('maximum_entries',), 9)
                self.refuse(check_required_qualifiers, emission + ('one_entry_per_qualifier',))
        routes = ('rows', self.index('energy.operation.adjust_power'), 'target', 'value', 'routes')
        for path, value in [((0, 'refusals'), []), ((0, 'refusals', 0, 'status'), 'SUCCESS'),
                            ((1, 'refusals'), []), ((1, 'fixed_parameters'), []),
                            ((0, 'field'), 'Duration'), ((0, 'parameters', 0, 'conversion', 'factor'), 60),
                            ((0, 'parameters', 1, 'conversion', 'symbols', '0'),
                             'energy.esa.request_cause.grid_optimization')]:
            with self.subTest(path=path):
                self.refuse(check_power_adjustment, routes + path, value)

    def test_heat_pump_parts_have_the_required_features_and_attributes(self):
        entry = self.document['device_type_sources']['device_types'][3]
        for i, value in enumerate(entry['declared_values']):
            if value['attribute'] == 'FeatureMap' and value['cluster_id'] in REQUIRED_FEATURES:
                with self.subTest(cluster=value['cluster']):
                    self.refuse(check_required_features, ('device_type_sources', 'device_types', 3,
                                'declared_values', i, 'value'), 0)
        values = {v['attribute']: v for v in entry['declared_values'] if v['cluster_id'] == 0x0090}
        for name in ('Voltage', 'ActiveCurrent'):
            self.assertIsNone(values[name]['value'])
        # One accuracy entry for each measurement type of the sensor, ActivePower included.
        self.assertEqual([e['MeasurementType'] for e in values['Accuracy']['value']], [5, 1, 2])
        self.assertEqual(values['NumberOfMeasurementTypes']['value'], 3)
        # Neither forecast feature is set, so the cluster has no Forecast attribute.
        self.assertNotIn((0x0098, 0x0006), {(v['cluster_id'], v['attribute_id'])
                                            for v in entry['declared_values']})

    def test_optional_unmapped_attributes_keep_their_reason(self):
        rows = {r['ref']['id']: r for r in self.document['rows']}
        page = (ROOT / 'api/v1/targets/matter-1.6.1-v1.md').read_text()
        for attribute, ident in OPTIONAL_UNMAPPED.items():
            with self.subTest(attribute=attribute):
                self.assertEqual((rows[ident]['disposition'], rows[ident]['reason']), UNMAPPED[:2])
                self.assertNotIn('target', rows[ident])
                self.assertIn('| `%s` | `%s` | `matter.unmapped.v1` |' % (attribute, ident), page)

    def test_every_source_and_design_sentence_is_on_the_page(self):
        page = (ROOT / 'api/v1/targets/matter-1.6.1-v1.md').read_text()
        for ident in TRANSFORMED:
            with self.subTest(row=ident):
                self.assertIn('`%s`' % ident, page)
        entries = self.document['device_type_sources']['device_types'] + [
            {'name': 'pilot', **self.document['electrical_sensor_pilot']}]
        for entry in entries:
            for value in entry['declared_values']:
                if value['attribute'] != 'ClusterRevision':
                    with self.subTest(device=entry['name'], value=value['attribute']):
                        self.assertIn(value['declared'], page)
                        self.assertIn(value.get('write', ''), page)
        self.assertIn(REPORTED_MODE, page)

    def test_conversion_examples(self):
        # Independent rational arithmetic; round() on a Fraction takes ties to even.
        for ident, source, expected in [
                ('thermal.measurement.air_temperature', '293.15', 2000),
                ('thermal.measurement.air_temperature', '294.2125', 2106),
                ('thermal.measurement.air_temperature', '0', -27315),
                ('thermal.nameplate.pump_maximum_pressure', '60000', 600),
                ('thermal.nameplate.pump_maximum_speed', '50', 3000),
                ('thermal.nameplate.pump_maximum_flow', '0.001', 36),
                ('thermal.measurement.pump_capacity', '0.5', 10000),
                ('thermal.measurement.pump_capacity', '1.63835', 32767),
                ('thermal.measurement.electrical_power', '1234.5', 1234500),
                ('thermal.energy.electrical_consumed', '3600000', 1000000)]:
            with self.subTest(ident=ident, source=source):
                value = self.document['rows'][self.index(ident)]['target']['value']
                conversion = value['conversion']
                result = round(Fraction(source) * conversion['factor'] / conversion['divisor']
                               + conversion['offset'])
                self.assertEqual(result, expected)
                self.assertLessEqual(value['representation']['minimum'], result)
                self.assertLessEqual(result, value['representation']['maximum'])


HEATING_ATTRIBUTES = {0x0003, 0x0004, 0x0012, 0x0015, 0x0016}
COOLING_ATTRIBUTES = {0x0005, 0x0006, 0x0011, 0x0017, 0x0018}
FEATURE_BITS = {'Heating': 1, 'Cooling': 2, 'AutoMode': 32}
ZONE_KINDS = {'heating': {'Heating'}, 'cooling': {'Cooling'},
              'combined': {'Heating', 'Cooling', 'AutoMode'}}
HEATING_MODES = ['off', 'auto', 'comfort', 'eco', 'on']
COOLING_MODES = ['off', 'auto', 'eco', 'on']
MODE_FACTS = {'Heating': 'thermal.mode.zone', 'Cooling': 'thermal.mode.zone_cooling'}
MODE_OPERATIONS = {'Heating': 'thermal.operation.set_zone_mode',
                   'Cooling': 'thermal.operation.set_zone_cooling_mode'}


class Matter161ZoneTests(Matter161Refusals, unittest.TestCase):
    """Heating-only, cooling-only and combined zones, evaluated from the descriptor."""

    def value_of(self, ident):
        return self.document['rows'][self.index(ident)]['target']['value']

    def declared_values(self):
        return self.document['device_type_sources']['device_types'][0]['declared_values']

    def features(self, published):
        """Features of a zone that publishes these elements, from the declared feature map."""
        heating = ('thermal.mode.zone' in published and
                   bool({'thermal.setpoint.occupied_heating',
                         'thermal.setpoint.temperature_setpoint'} & set(published)))
        cooling = {'thermal.mode.zone_cooling',
                   'thermal.setpoint.occupied_cooling'} <= set(published)
        if not heating and not cooling:
            return None
        cases = next(v['cases'] for v in self.declared_values()
                     if (v['cluster_id'], v['attribute']) == (0x0201, 'FeatureMap'))
        value = cases[2 if heating and cooling else 0 if heating else 1]['value']
        return {name for name, bit in FEATURE_BITS.items() if value & bit}

    def converted(self, ident, source):
        conversion = self.value_of(ident)['conversion']
        return round(Fraction(str(source)) * conversion['factor'] / conversion['divisor']
                     + conversion['offset'])

    def carried(self, features, kelvin):
        """Attributes the published temperatures give under these features."""
        result = {}
        for ident, spec in QUANTITIES.items():
            if spec[0] != 0x0301 or spec[2] == 0 or ident not in kelvin:
                continue
            emission = self.value_of(ident)['emission']
            if (emission.get('only_with_feature') in features
                    and emission.get('only_without') not in kelvin):
                result[spec[2]] = self.converted(ident, kelvin[ident])
        return result

    def drop_excluding_limits(self, result, setpoints):
        for ident in HEATING_LIMITS | COOLING_LIMITS:
            spec = QUANTITIES[ident]
            if spec[0] != 0x0301 or spec[2] not in result:
                continue
            setpoint = setpoints[self.value_of(ident)['emission']['must_admit']]
            if result[spec[2]] > setpoint if 'minimum' in ident else result[spec[2]] < setpoint:
                del result[spec[2]]

    def add_fallbacks(self, result, features):
        fallbacks = [v for v in self.declared_values()
                     if 'only_without' in v and v['only_with_feature'] in features]
        # The dead band comes first: the declared absolute limits are offset by it.
        for value in sorted(fallbacks, key=lambda v: v['attribute_id'] != 0x19):
            if value['attribute_id'] in result:
                continue
            offset = value.get('offset_by')
            result[value['attribute_id']] = value['value'] + (
                offset['factor'] * result.get(0x19, 0) if offset else 0)

    def temperatures(self, published):
        """Thermostat limit, setpoint and dead band attributes of a zone; setpoints in Celsius."""
        features = self.features(published)
        kelvin = {i: v if i == DEAD_BAND else Fraction(str(v)) + Fraction('273.15')
                  for i, v in published.items() if not i.startswith('thermal.mode.')}
        result = self.carried(features, kelvin)
        setpoints = {'OccupiedHeatingSetpoint': result.get(0x12),
                     'OccupiedCoolingSetpoint': result.get(0x11)}
        self.drop_excluding_limits(result, setpoints)
        if 0x19 in result:
            low, high = (setpoints[n] for n in
                         self.value_of(DEAD_BAND)['emission']['must_be_kept_by'])
            if high - low < result[0x19] * 10:
                del result[0x19]
        self.add_fallbacks(result, features)
        return result

    def system_mode(self, features, modes):
        """SystemMode read from the modes of the advertised sides; None withholds the endpoint."""
        codes = {}
        for side in ('Heating', 'Cooling'):
            if side in features:
                if modes.get(side) is None:
                    self.assertEqual(self.value_of(MODE_FACTS[side])['emission']['absent'],
                                     'endpoint_withheld')
                    return None
                codes[side] = self.value_of(MODE_FACTS[side])['conversion']['codes'][
                    MODE_FACTS[side] + '.' + modes[side]]
        if len(codes) == 1:
            return next(iter(codes.values()))
        cases = self.value_of('thermal.mode.zone')['emission']['combined_mode']['cases']
        state = {side: 'off' if code == 0 else 'not_off' for side, code in codes.items()}
        return next(c['value'] for c in cases
                    if (c['heating'], c['cooling']) == (state['Heating'], state['Cooling']))

    def write_system_mode(self, features, modes, code):
        """Requests a SystemMode write makes, by side; 'refused' for a value without its feature."""
        needed = self.value_of(MODE_OPERATIONS['Heating'])['conversion']['code_features'].get(
            str(code))
        if needed is None or not set(needed) <= features:
            return 'refused'
        requests = {}
        for side, ident in MODE_OPERATIONS.items():
            value = self.value_of(ident)
            if value['routes'][0]['only_with_feature'] not in features:
                continue
            symbol = value['conversion']['symbols'][str(code)].rsplit('.', 1)[1]
            if (symbol == 'off') != (modes[side] == 'off'):
                requests[side] = symbol
        return requests

    def published(self, kind, **celsius):
        published = {}
        if kind != 'cooling':
            published.update({'thermal.mode.zone': 'auto',
                              'thermal.setpoint.occupied_heating': 20})
        if kind != 'heating':
            published.update({'thermal.mode.zone_cooling': 'auto',
                              'thermal.setpoint.occupied_cooling': 25})
        published.update({'thermal.' + name.replace('__', '.'): value
                          for name, value in celsius.items()})
        return published

    def test_features_and_control_sequence_of_each_zone(self):
        sequences = next(v['cases'] for v in self.declared_values()
                         if v['attribute'] == 'ControlSequenceOfOperation')
        for position, (kind, wanted) in enumerate(ZONE_KINDS.items()):
            with self.subTest(kind=kind):
                self.assertEqual(self.features(self.published(kind)), wanted)
                self.assertEqual(sequences[position]['value'], [2, 0, 4][position])
        combined = self.published('combined')
        # The single zone setpoint is the heating setpoint where no occupied one is published.
        single = self.published('heating')
        single['thermal.setpoint.temperature_setpoint'] = single.pop(
            'thermal.setpoint.occupied_heating')
        self.assertEqual(self.features(single), {'Heating'})
        self.assertEqual(self.temperatures(single)[0x12], 2000)
        # Without its mode or its setpoint a side has no feature.
        for missing, wanted in [('thermal.mode.zone', {'Cooling'}),
                                ('thermal.setpoint.occupied_heating', {'Cooling'}),
                                ('thermal.mode.zone_cooling', {'Heating'}),
                                ('thermal.setpoint.occupied_cooling', {'Heating'})]:
            with self.subTest(missing=missing):
                self.assertEqual(self.features(
                    {k: v for k, v in combined.items() if k != missing}), wanted)
        self.assertIsNone(self.features({'thermal.mode.zone': 'auto',
                                         'thermal.mode.zone_cooling': 'auto'}))

    def test_readout_yields_to_every_admitted_thermostat_feature_set(self):
        sensor = self.document['device_type_sources']['zone_temperature_sensor']
        order = sensor['selection']['order']
        sensor_type = sensor['endpoint']['device_type_list'][0]['DeviceType']

        def application_type(published, retained_ambient=False):
            eligible = {'withheld': None}
            if self.features(published):
                eligible['admitted_thermostat'] = sensor['selection']['thermostat_device_type_id']
            if ZONE_AIR in published or retained_ambient:
                eligible['qualified_ambient_observation'] = sensor_type
            return next(eligible[role] for role in order if role in eligible)

        generic_only = {'thermal.setpoint.temperature_setpoint': '294.65'}
        foreign_modes = {'thermal.mode.terminal_unit': 'auto', 'thermal.mode.system': 'auto'}
        without_zone_mode = generic_only | foreign_modes
        ambient = {ZONE_AIR: '294.65'}
        self.assertIsNone(application_type(without_zone_mode))
        self.assertEqual(application_type(without_zone_mode | ambient), 0x0302)
        for kind, features in ZONE_KINDS.items():
            with self.subTest(kind=kind):
                published = self.published(kind) | ambient
                self.assertEqual(self.features(published), features)
                self.assertEqual(application_type(published), 0x0301)
                self.assertEqual(application_type(self.published(kind), retained_ambient=True), 0x0301)
                self.assertEqual(self.converted(ZONE_AIR, published[ZONE_AIR]), 2150)
                # Missing values of advertised sides withhold their Thermostat output.
                self.assertIsNone(self.system_mode(features, {}))
                self.assertEqual(sensor['selection']['thermostat_input_failure'],
                                 'existing_thermostat_absence_and_refusal_rules')
        # Explicit loss of both admitted modes can fall back to the still-admitted measurement.
        self.assertEqual(application_type(without_zone_mode, retained_ambient=True), 0x0302)
        self.assertIsNone(application_type(without_zone_mode))

    def test_setpoints_and_limits_of_each_zone(self):
        wide = {'heating': {0x03: -5000, 0x04: 15000, 0x12: 2000},
                'cooling': {0x05: -5000, 0x06: 15000, 0x11: 2500},
                'combined': {0x03: -5000, 0x04: 15000, 0x05: -5000, 0x06: 15000, 0x11: 2500,
                             0x12: 2000, 0x19: 0}}
        for kind, wanted in wide.items():
            with self.subTest(kind=kind):
                self.assertEqual(self.temperatures(self.published(kind)), wanted)
        limits = {}
        for side, low, high in [('heating', 16, 24), ('cooling', 18, 30)]:
            for prefix, margin in [('absolute_', 1), ('', 0)]:
                limits['limit__%sminimum_%s_setpoint' % (prefix, side)] = low - margin
                limits['limit__%smaximum_%s_setpoint' % (prefix, side)] = high + margin
        heating = {0x03: 1500, 0x04: 2500, 0x12: 2000, 0x15: 1600, 0x16: 2400}
        cooling = {0x05: 1700, 0x06: 3100, 0x11: 2500, 0x17: 1800, 0x18: 3000}
        for kind, wanted in [('heating', heating), ('cooling', cooling),
                             ('combined', heating | cooling | {0x19: 0})]:
            with self.subTest(limits_of=kind):
                # Limits of the side a zone lacks are published and still not carried.
                got = self.temperatures(self.published(kind, **limits))
                self.assertEqual(got, wanted)
                attributes = set(got)
                self.assertEqual(bool(attributes & HEATING_ATTRIBUTES), kind != 'cooling')
                self.assertEqual(bool(attributes & COOLING_ATTRIBUTES), kind != 'heating')
        excluded = self.temperatures(self.published(
            'cooling', limit__minimum_cooling_setpoint=26, limit__maximum_cooling_setpoint=24,
            limit__absolute_minimum_cooling_setpoint=27,
            limit__absolute_maximum_cooling_setpoint=23))
        self.assertEqual(excluded, wide['cooling'])

    def test_dead_band_is_kept_by_the_setpoints_and_the_declared_limits(self):
        name = 'limit__minimum_setpoint_deadband'
        for kelvin, step in [(0, 0), ('2', 20), ('5', 50), ('5.1', 0), ('12.7', 0)]:
            with self.subTest(dead_band=kelvin):
                got = self.temperatures(self.published('combined', **{name: kelvin}))
                self.assertEqual(got[0x19], step)
                self.assertLessEqual(got[0x12], got[0x11] - 10 * step)
                for low, high in [(0x03, 0x05), (0x04, 0x06)]:
                    self.assertLessEqual(got[low], got[high] - 10 * step)
                self.assertEqual((got[0x04], got[0x05]), (15000 - 10 * step, -5000 + 10 * step))
        for kind in ('heating', 'cooling'):
            with self.subTest(kind=kind):
                self.assertNotIn(0x19, self.temperatures(self.published(kind, **{name: '2'})))

    def test_system_mode_of_every_combination_of_the_two_modes(self):
        for heating in HEATING_MODES:
            for cooling in COOLING_MODES:
                modes = {'Heating': heating, 'Cooling': cooling}
                wanted = {(True, True): 0, (False, True): 4,
                          (True, False): 3, (False, False): 1}[heating == 'off', cooling == 'off']
                with self.subTest(heating=heating, cooling=cooling):
                    self.assertEqual(self.system_mode(ZONE_KINDS['combined'], modes), wanted)
                    self.assertEqual(self.system_mode({'Heating'}, modes),
                                     0 if heating == 'off' else 4)
                    self.assertEqual(self.system_mode({'Cooling'}, modes),
                                     0 if cooling == 'off' else 3)
        for side, other in [('Heating', 'Cooling'), ('Cooling', 'Heating')]:
            with self.subTest(missing=side):
                # A missing mode is never taken from the other side.
                self.assertIsNone(self.system_mode(ZONE_KINDS['combined'], {other: 'auto'}))
                self.assertIsNone(self.system_mode({side}, {other: 'auto'}))

    def test_a_system_mode_write_reaches_exactly_the_sides_that_change(self):
        on = {0: (False, False), 1: (True, True), 3: (False, True), 4: (True, False)}
        for kind, features in ZONE_KINDS.items():
            accepted = {'heating': {0, 4}, 'cooling': {0, 3}, 'combined': {0, 1, 3, 4}}[kind]
            for heating in HEATING_MODES:
                for cooling in COOLING_MODES:
                    modes = {'Heating': heating, 'Cooling': cooling}
                    for code in [0, 1, 3, 4, 5, 6, 7, 8, 9]:
                        if code not in accepted:
                            wanted = 'refused'
                        else:
                            wanted = {side: 'auto' if target else 'off' for side, target in zip(
                                ('Heating', 'Cooling'), on[code])
                                if side in features and target != (modes[side] != 'off')}
                        with self.subTest(kind=kind, heating=heating, cooling=cooling, code=code):
                            self.assertEqual(
                                self.write_system_mode(features, modes, code), wanted)
                    with self.subTest(reported=(kind, heating, cooling)):
                        reported = self.system_mode(features, modes)
                        self.assertEqual(self.write_system_mode(features, modes, reported), {})

    def test_a_refused_request_leaves_the_values_read_back(self):
        features, before = ZONE_KINDS['combined'], {'Heating': 'comfort', 'Cooling': 'off'}
        requests = self.write_system_mode(features, before, 3)
        self.assertEqual(requests, {'Heating': 'off', 'Cooling': 'auto'})
        for refused, read in [('Heating', 1), ('Cooling', 0)]:
            after = before | {side: s for side, s in requests.items() if side != refused}
            with self.subTest(refused=refused):
                self.assertEqual(self.system_mode(features, after), read)
        write = self.value_of(MODE_OPERATIONS['Heating'])['routes'][0]['combined_write']
        self.assertEqual(write['refused_request_status'], 'FAILURE')

    def route(self, ident, kind):
        return next(r for r in self.value_of(ident)['routes'] if r['kind'] == kind)

    def write_setpoint(self, side, value, attributes):
        """A setpoint write of an AutoMode zone: the requests by attribute, or its status."""
        ident, own, other = {'heating': ('thermal.operation.set_occupied_heating', 0x12, 0x11),
                             'cooling': ('thermal.operation.set_occupied_cooling', 0x11, 0x12)}[side]
        low, high = {0x12: (0x15, 0x16), 0x11: (0x17, 0x18)}[own]

        def inside(attribute_value, minimum, maximum):
            absolute = {0x15: 0x03, 0x16: 0x04, 0x17: 0x05, 0x18: 0x06}
            return (attributes.get(minimum, attributes[absolute[minimum]]) <= attribute_value
                    <= attributes.get(maximum, attributes[absolute[maximum]]))
        if not inside(value, low, high):
            return 'CONSTRAINT_ERROR'
        band = self.route(ident, 'attribute_write')['dead_band']
        needed = value + band['sign'] * band['factor'] * attributes[0x19]
        if band['sign'] * (needed - attributes[other]) <= 0:
            return {own: value}
        low, high = {0x12: (0x15, 0x16), 0x11: (0x17, 0x18)}[other]
        if not inside(needed, low, high):
            return band['outside_other_limits']
        return {own: value, other: needed}

    def raise_lower(self, mode, amount, attributes):
        """SetpointRaiseLower of an AutoMode zone: the setpoints after it, by attribute."""
        band, result = 10 * attributes[0x19], {}
        heating = (attributes.get(0x15, attributes[0x03]), attributes.get(0x16, attributes[0x04]))
        cooling = (attributes.get(0x17, attributes[0x05]), attributes.get(0x18, attributes[0x06]))
        for ident, own, modes, (low, high) in [
                ('thermal.operation.set_occupied_heating', 0x12, (0, 2),
                 (heating[0], min(heating[1], cooling[1] - band))),
                ('thermal.operation.set_occupied_cooling', 0x11, (1, 2),
                 (max(cooling[0], heating[0] + band), cooling[1]))]:
            route = self.route(ident, 'command')
            self.assertEqual(route['mode_values'], list(modes))
            self.assertEqual(route['dead_band']['only_with_feature'], 'AutoMode')
            if mode in modes:
                result[own] = min(max(attributes[own] + amount * 10, low), high)
        heat = result.get(0x12, attributes[0x12])
        cool = result.get(0x11, attributes[0x11])
        if cool - heat < band:
            if mode == 0:
                result[0x11] = heat + band
            else:
                self.assertEqual(mode, 1)
                result[0x12] = cool - band
        return result

    def test_setpoint_routes_keep_the_dead_band(self):
        attributes = self.temperatures(self.published(
            'combined', limit__minimum_setpoint_deadband='2',
            limit__minimum_heating_setpoint=10, limit__maximum_heating_setpoint=28,
            limit__minimum_cooling_setpoint=16, limit__maximum_cooling_setpoint=30))
        for side, value, wanted in [
                ('heating', 2300, {0x12: 2300}), ('heating', 2400, {0x12: 2400, 0x11: 2600}),
                ('heating', 2900, 'CONSTRAINT_ERROR'), ('cooling', 2200, {0x11: 2200}),
                ('cooling', 2000, {0x11: 2000, 0x12: 1800}), ('cooling', 1500, 'CONSTRAINT_ERROR'),
                ('cooling', 3100, 'CONSTRAINT_ERROR')]:
            with self.subTest(side=side, value=value):
                self.assertEqual(self.write_setpoint(side, value, attributes), wanted)
        narrow = attributes | {0x18: 2600}
        self.assertEqual(self.write_setpoint('heating', 2500, narrow), 'CONSTRAINT_ERROR')
        floor = attributes | {0x15: 1900}
        self.assertEqual(self.write_setpoint('cooling', 2000, floor), 'CONSTRAINT_ERROR')
        for mode, amount, wanted in [
                (0, 10, {0x12: 2100}), (0, 40, {0x12: 2400, 0x11: 2600}),
                (0, 127, {0x12: 2800, 0x11: 3000}), (1, -40, {0x11: 2100, 0x12: 1900}),
                (1, -128, {0x11: 1600, 0x12: 1400}), (2, 10, {0x12: 2100, 0x11: 2600}),
                (2, 127, {0x12: 2800, 0x11: 3000}), (2, -128, {0x12: 1000, 0x11: 1600})]:
            with self.subTest(mode=mode, amount=amount):
                got = self.raise_lower(mode, amount, attributes)
                self.assertEqual(got, wanted)
                after = attributes | got
                self.assertGreaterEqual(after[0x11] - after[0x12], 10 * after[0x19])

    def test_zone_mode_mutants(self):
        """Each field of the new members, and the production mutation it catches.

        combined_mode: a combination read as another value, two derivations, no sentence or clause.
        combined_write: a refused request reported as success, no sentence or clause.
        """
        for ident in MODE_FACTS.values():
            path = ('rows', self.index(ident), 'target', 'value', 'emission', 'combined_mode')
            cases = [('cases', i, member) for i in range(4)
                     for member in ('value', 'heating', 'cooling')]
            for where in cases + [('basis',), ('declared',), ('source',)]:
                with self.subTest(fact=ident, member=where):
                    self.refuse(check_zone_modes, path + where, '')
        for ident in MODE_OPERATIONS.values():
            path = ('rows', self.index(ident), 'target', 'value', 'routes', 0, 'combined_write')
            for member, broken in [('basis', 'clause'), ('declared', ''), ('source', []),
                                   ('refused_request_status', 'SUCCESS')]:
                with self.subTest(operation=ident, member=member):
                    self.refuse(check_zone_modes, path + (member,), broken)

    def test_dead_band_route_mutants(self):
        """dead_band: another attribute, operation, direction, factor, feature, limit or status."""
        for ident in ('thermal.operation.set_occupied_heating',
                      'thermal.operation.set_temperature',
                      'thermal.operation.set_occupied_cooling'):
            for i, route in enumerate(self.value_of(ident)['routes']):
                path = ('rows', self.index(ident), 'target', 'value', 'routes', i, 'dead_band')
                last = 'stop_at' if route['kind'] == 'command' else 'outside_other_limits'
                for member, broken in [
                        ('only_with_feature', 'Heating'), ('other_attribute', 'LocalTemperature'),
                        ('other_operations', []), ('sign', 0), ('factor', 1), ('basis', 'clause'),
                        ('declared', ''), ('source', []), (last, None)]:
                    with self.subTest(operation=ident, route=i, member=member):
                        self.refuse(check_dead_band, path + (member,), broken)

    def test_declared_value_mutants_of_a_zone(self):
        """declared values: a limit without its feature, a lost offset, a default dead band."""
        for i, value in enumerate(self.declared_values()):
            if 'only_without' not in value:
                continue
            path = ('device_type_sources', 'device_types', 0, 'declared_values', i)
            broken = [('only_with_feature', 'Sleep')]
            if 'offset_by' in value:
                broken.append(('offset_by', None))
            if value['attribute'] == 'MinSetpointDeadBand':
                broken.append(('value', 20))
            for member, replacement in broken:
                with self.subTest(declared=value['attribute'], member=member):
                    self.refuse(check_dead_band, path + (member,), replacement)


class Matter161EnergyDeviceTests(Matter161Refusals, unittest.TestCase):
    """Sources of Solar Power, Battery Storage, Energy EVSE and Electrical Sensor."""

    def entry_path(self, name):
        devices = self.document['device_type_sources']['device_types']
        position = next(i for i, e in enumerate(devices) if e['name'] == name)
        return ('device_type_sources', 'device_types', position), devices[position]

    def test_mandatory_attributes_and_parts_have_a_transformed_or_declared_source(self):
        """Each mandatory attribute of each endpoint is transformed or declared.

        Production mutations: a deleted declared value, a transformed row back to unknown, an
        element dropped from its endpoint, a missing part and a missing endpoint are refused.
        """
        check_energy_devices(self.document)
        rows = rows_by_id(self.document)
        self.assertEqual([e['name'] for e in energy_entries(self.document)], list(ENERGY_DEVICES))
        for name, (_, _, endpoints) in ENERGY_DEVICES.items():
            path, entry = self.entry_path(name)
            for number, (_, _, parts, clusters, elements) in enumerate(endpoints):
                place = path + ('endpoints', number)
                declared = {(v['cluster_id'], v['attribute_id']): i
                            for i, v in enumerate(entry['declared_values'])
                            if v['endpoint'] == number and 'field' not in v}
                for cluster, attributes in clusters.items():
                    for attribute in attributes:
                        with self.subTest(device=name, endpoint=number, attribute=(cluster, attribute)):
                            key = (cluster, attribute)
                            fed = [i for i in elements if target_ids(rows[i]['target'])[1:] == key]
                            # A row whose fallback is the declared value refines that value.
                            feeds = [i for i in fed if rows[i]['target']['value']['emission'][
                                'absent'] != 'declared_value']
                            self.assertTrue((key in declared) != bool(feeds))
                            for ident in set(fed) - set(feeds):
                                self.refuse(check_energy_devices,
                                            ('rows', self.index(ident), 'disposition'), 'unknown')
                            if feeds:
                                for ident in feeds:
                                    self.refuse(check_energy_devices,
                                                ('rows', self.index(ident), 'disposition'), 'unknown')
                            else:
                                self.refuse(check_energy_devices,
                                            path + ('declared_values', declared[key]))
                if elements:
                    self.refuse(check_energy_devices, place + ('elements', 0))
                for part in range(len(parts)):
                    with self.subTest(device=name, part=parts[part]):
                        self.refuse(check_energy_devices, place + ('parts_list', part))
                with self.subTest(device=name, endpoint=number):
                    self.refuse(check_energy_devices, place)

    def test_power_mode_follows_from_the_element_it_accompanies(self):
        """Alternating current for ac elements, direct current for dc elements.

        Production mutations: each PowerMode set to every other value of the enumeration, and
        each FeatureMap set to the other current type, are refused.
        """
        check_power_modes(self.document)
        modes = {}
        for elements, values in sensors(self.document):
            for ident in elements:
                if ident in AC_ELEMENTS | DC_ELEMENTS:
                    modes[ident] = declared_value(values, EPM, 0x0000)['value']
        self.assertEqual(modes, {**dict.fromkeys(AC_ELEMENTS, 2), **dict.fromkeys(DC_ELEMENTS, 1)})
        # Every ac or dc element says so in its own name or by its subject.
        for ident in modes:
            if '.ac.' in ident or '.dc.' in ident:
                with self.subTest(element=ident):
                    self.assertEqual(modes[ident], 1 if '.dc.' in ident else 2)
        groups = [(('electrical_sensor_pilot',), self.document['electrical_sensor_pilot'])]
        groups += [self.entry_path(name) for name in ENERGY_DEVICES]
        seen = 0
        for path, holder in groups:
            for i, value in enumerate(holder['declared_values']):
                if value['cluster_id'] == EPM and value['attribute_id'] in (0x0000, 0xFFFC):
                    seen += 1
                    for wrong in {0, 1, 2} - {value['value']}:
                        with self.subTest(place=path[-1], value=value['attribute'], wrong=wrong):
                            self.refuse(check_power_modes, path + ('declared_values', i, 'value'), wrong)
        self.assertEqual(seen, 2 * len(sensors(self.document)))

    def test_declared_value_field_mutants(self):
        """Fields of each declared value and the production mutation each one catches:

        endpoint: a constant moved to another endpoint. device_type_id, cluster, cluster_id,
        attribute_id: a constant moved to another attribute. basis: neither clause nor design.
        declared: an erased sentence. value or cases: a constant without its value.
        """
        for name in ENERGY_DEVICES:
            path, entry = self.entry_path(name)
            for i, value in enumerate(entry['declared_values']):
                place = path + ('declared_values', i)
                for field, wrong in [('endpoint', 9), ('device_type_id', 0x002B), ('cluster', 'Other'),
                                     ('cluster_id', 0x0006), ('attribute_id', 0x0999),
                                     ('basis', 'assumed'), ('declared', '')]:
                    with self.subTest(device=name, value=value['attribute'], field=field):
                        self.refuse(check_energy_devices, place + (field,), wrong)
                member = next(m for m in ('value', 'cases', 'rules') if m in value)
                self.refuse(check_energy_devices, place + (member,))
            for field, wrong in [('name', 'Fan'), ('device_type_id', 0x002B), ('revision', 9)]:
                with self.subTest(device=name, field=field):
                    self.refuse(check_device_types, path + (field,), wrong)

    def test_required_features_mutants(self):
        for name, features in ENERGY_FEATURES.items():
            path, entry = self.entry_path(name)
            for number, cluster, bits in features:
                place = next(i for i, v in enumerate(entry['declared_values']) if (
                    v['endpoint'], v['cluster_id'], v['attribute_id']) == (number, cluster, 0xFFFC))
                with self.subTest(device=name, endpoint=number, cluster=cluster):
                    self.refuse(check_energy_devices, path + ('declared_values', place, 'value'),
                                entry['declared_values'][place]['value'] & ~bits)

    def test_no_mandatory_attribute_is_a_named_gap(self):
        for name in ENERGY_DEVICES:
            path, entry = self.entry_path(name)
            with self.subTest(device=name):
                self.assertNotIn('unsourced', entry)
                self.refuse(check_energy_devices, path + ('unsourced',), [
                    {'endpoint': 2, 'cluster_id': PS, 'attribute_id': 0x0018, 'status': 'unsourced',
                     'reason': 'no source'}])

    def test_published_power_source_values_reach_their_attributes(self):
        """An admitted equipment.power element of a mandatory attribute is never left unused.

        The reviewed equipment table names the attribute of each element, so a source that the
        descriptor overlooks, or replaces with a constant, is found from the table.
        """
        with (ROOT / 'acceptance/catalog-inputs/equipment/pe02-fields.tsv').open() as table:
            named = {row['matter_1_6_1'].removeprefix('PowerSource.'): row['id']
                     for row in csv.DictReader(table, delimiter='\t')
                     if row['matter_1_6_1'].startswith('PowerSource.')}
        titles = {number: title.split()[1] for number, title in ATTRIBUTE_CLAUSES[PS][1].items()}
        rows = rows_by_id(self.document)
        catalog = catalog_attributes()
        # The storage element of the same attribute is the one source.
        storage = {'BatPercentRemaining': 'storage.state.soc',
                   'BatChargeLevel': 'storage.status.charge_level',
                   'BatReplacementNeeded': 'storage.status.replacement_needed',
                   'ActiveBatFaults': 'storage.status.faults',
                   'ActiveBatChargeFaults': 'storage.status.charge_faults'}
        _, entry = self.entry_path('Battery Storage')
        battery = entry['endpoints'][2]['elements']
        for attribute in BATTERY:
            if attribute in GLOBALS + [0x001F]:
                continue
            with self.subTest(attribute=titles[attribute]):
                ident = storage.get(titles[attribute], named[titles[attribute]])
                self.assertIn(ident, catalog)
                self.assertEqual(target_ids(rows[ident]['target']), (0x0011, PS, attribute))
                self.assertIn(ident, battery)
        for name in ('Solar Power', 'Energy EVSE'):
            _, entry = self.entry_path(name)
            with self.subTest(device=name):
                self.assertEqual({titles[a] for a in POWER_SOURCE if a not in GLOBALS + [0x001F]},
                                 {t for t in named if named[t] in entry['endpoints'][1]['elements']})
        for ident, symbol, code in [
                ('equipment.power.battery_charge_state', 'charging', 1),
                ('equipment.power.battery_replaceability', 'user_replaceable', 2),
                ('equipment.power.source_status', 'active', 1)]:
            with self.subTest(ident=ident):
                codes = rows[ident]['target']['value']['conversion']['codes']
                self.assertEqual(set(codes), set(catalog[ident]['symbols']))
                self.assertEqual(codes[symbol], code)

    def test_accuracy_mutants(self):
        """Production mutations: a dropped entry, another count, a claimed precision, a claimed
        measurement and a narrower range are refused, and so is a lost published element."""
        for name in ENERGY_DEVICES:
            path, entry = self.entry_path(name)
            for i, value in enumerate(entry['declared_values']):
                place = path + ('declared_values', i)
                key = (value['cluster_id'], value['attribute_id'])
                with self.subTest(device=name, value=value['attribute'], endpoint=value['endpoint']):
                    if key == (EPM, 0x0001):
                        self.refuse(check_accuracy, place + ('value',), value['value'] + 1)
                    if key == (EPM, 0x0002):
                        self.refuse(check_accuracy, place + ('value', 0))
                    if key in [(EPM, 0x0002), (EEM, 0x0000)]:
                        first = place + (('value', 0) if key[0] == EPM else ('value',))
                        for field, wrong in [('Measured', True), ('MinMeasuredValue', 1),
                                             ('MaxMeasuredValue', 1), ('MeasurementType', 9)]:
                            self.refuse(check_accuracy, first + (field,), wrong)
                        for field, wrong in [('PercentMax', 100), ('RangeMin', 1), ('RangeMax', 1)]:
                            self.refuse(check_accuracy, first + ('AccuracyRanges', 0, field), wrong)
                    if 'published' in value:
                        self.refuse(check_accuracy, place + ('published',))

    def test_every_published_accuracy_has_an_entry_to_fill(self):
        """Production mutations: a current accuracy on a sensor without a current entry, a phase
        sensor that loses an element of its meter, and a phase that calls a stated accuracy absent."""
        check_accuracy_entries(self.document)
        path, entry = self.entry_path('Electrical Sensor')
        charger, evse = self.entry_path('Energy EVSE')
        current = '.accuracy.range_maximum_active_current'
        for place, elements, pack in [
                (path + ('endpoints', 0, 'elements'), entry['endpoints'][0]['elements'], 'infrastructure'),
                (charger + ('endpoints', 2, 'elements'), evse['endpoints'][2]['elements'], 'evse')]:
            with self.subTest(no_entry=place):
                self.refuse(check_accuracy_entries, place, elements + [pack + current])
        phases = [(path + ('endpoints', 1, 'elements'), entry['endpoints'][1]['elements']),
                  (('electrical_sensor_pilot', 'elements'),
                   self.document['electrical_sensor_pilot']['elements'])]
        for place, elements in phases:
            for ident in [i for i in elements if i in ACCURACY]:
                with self.subTest(lost=ident):
                    self.refuse(check_accuracy_entries, place, [i for i in elements if i != ident])
        for place, values in [(path, entry['declared_values']),
                              (('electrical_sensor_pilot',),
                               self.document['electrical_sensor_pilot']['declared_values'])]:
            for i, value in enumerate(values):
                if (value['cluster_id'], value['attribute_id']) == (EPM, 0x0002):
                    with self.subTest(sentence=place, value=i):
                        self.refuse(check_accuracy_entries, place + ('declared_values', i, 'declared'),
                                    'No element states the accuracy.')

    def test_sign_rule_mutants(self):
        """Production mutations: a dropped rule on a signed row, another sign reference or
        reference sense, a guessed sign, a reversed factor, and changed cases of a sensor."""
        check_signs(self.document)
        for ident in sorted(SIGNED):
            rule_ = ('rows', self.index(ident), 'target', 'value', 'emission', 'sign_rule')
            with self.subTest(ident=ident):
                self.refuse(check_signs, rule_)
                self.refuse(check_signs, rule_ + ('reference',), 'export_positive')
                self.refuse(check_signs, rule_ + ('sign_reference',), 'relation.electrical_supply')
                self.refuse(check_signs, rule_ + ('unstated_reason',), 'quality.reason.other')
                self.refuse(check_signs, rule_ + ('source_sign_not_stated',), 'unchanged')
                self.refuse(check_signs, rule_[:4] + ('conversion', 'factor'), -SIGNED[ident][1])
        for name in ENERGY_DEVICES:
            path, entry = self.entry_path(name)
            for i, value in enumerate(entry['declared_values']):
                if value.get('field') == 'ActivePower sign':
                    with self.subTest(device=name, endpoint=value['endpoint']):
                        self.refuse(check_signs, path + ('declared_values', i))
                        self.refuse(check_signs, path + ('declared_values', i, 'cases', 0, 'value'), None)

    def test_fact_target_and_conversion_mutants(self):
        """Every identity and conversion field of each row is varied alone."""
        for ident in sorted(ENERGY_FACTS):
            row = ('rows', self.index(ident))
            value = row + ('target', 'value')
            nullable = self.document['rows'][self.index(ident)]['target']['value']['representation'][
                'nullable']
            cases = [(row + ('target', 'device_type_id'), 0x002B),
                     (row + ('target', 'cluster_id'), 0x0202),
                     (row + ('target', 'attribute_id'), 0x0055),
                     (value + ('emission', 'required_dimension'), 'evse.dimension.vehicle'),
                     (value + ('emission', 'eligible_source_keys'), 2),
                     (value + ('emission', 'absent'), 'guessed'),
                     (value + ('emission', 'value_must_be_non_null'), nullable),
                     (value + ('emission', 'related_by'), ['evse.relation.asset_evse']),
                     (value + ('representation', 'nullable'), not nullable),
                     (value + ('on_nonrepresentable',), 'partial_payload'),
                     (value + ('citation',), ''), (row + ('reason',), 'matter.unmapped.v1')]
            if ident in ENERGY_CODES:
                prefix, symbols = ENERGY_CODES[ident][3:]
                cases += [(value + ('conversion', 'codes', prefix + s), 77) for s in symbols]
            elif ident in ENERGY_TEXTS:
                cases += [(value + ('conversion', 'algorithm'), 'guess'),
                          (value + ('conversion', 'rounding'), 'down'),
                          (value + ('representation', 'kind'), 'enum8')]
            elif ident not in ENERGY_BOOLEANS:
                cases += [(value + ('conversion', field), 7) for field in ('factor', 'divisor', 'offset')]
                cases += [(value + ('conversion', 'rounding'), 'down'),
                          (value + ('conversion', 'algorithm'), 'guess')]
            if ident not in ENERGY_BOOLEANS:
                cases += [(value + ('representation', 'minimum'), 7),
                          (value + ('representation', 'maximum'), 7)]
            for path, replacement in cases:
                with self.subTest(fact=ident, field=path[2:]):
                    self.refuse(check_energy_facts, path, replacement)
        for ident in sorted(ACCURACY):
            emission = ('rows', self.index(ident), 'target', 'value', 'emission')
            member = 'required_qualifiers' if ACCURACY[ident][1] else 'one_entry_per_qualifier'
            with self.subTest(accuracy=ident):
                self.refuse(check_energy_facts, emission + (member,))

    def test_charger_operations_enable_disable_and_limit_charging(self):
        """Identity fields of each operation row and the production mutation each one catches:

        argument pack id, pack version, id, version: another argument. device type, cluster,
        attribute: another target. direction: a read used as a write. routes: a dropped route.
        command, command_id, argument_symbol: another command. parameters: a dropped field.
        """
        check_energy_operations(self.document)
        for ident, (_, _, routes) in ENERGY_OPERATIONS.items():
            row = ('rows', self.index(ident))
            value = row + ('target', 'value')
            cases = [(value + ('argument', 'pack', 'id'), 'helianthus.pack.pv'),
                     (value + ('argument', 'pack', 'version'), '9.0.0'),
                     (value + ('argument', 'id'), 'evse.mode'),
                     (value + ('argument', 'version'), '9.0.0'),
                     (row + ('target', 'device_type_id'), 0x002B),
                     (row + ('target', 'cluster_id'), 0x0202),
                     (row + ('target', 'attribute_id'), 0x0055),
                     (value + ('conversion', 'direction'), 'source_to_target'),
                     (value + ('on_nonrepresentable',), 'partial_payload'),
                     (value + ('citation',), ''), (row + ('reason',), 'matter.unmapped.v1')]
            for i, (command, _, feature, _, parameters) in enumerate(routes):
                route = value + ('routes', i)
                cases.append((route + ('kind',), 'none'))
                if command:
                    cases += [(route + ('command',), 'Pause'), (route + ('command_id',), 77),
                              (route + ('argument_symbol',), 'evse.status.supply.enabled')]
                if feature:
                    cases.append((route + ('only_with_feature',), 'RFID'))
                for j in range(len(parameters)):
                    cases += [(route + ('parameters', j, 'field'), 'Other'),
                              (route + ('parameters', j, 'item', 'id'), 'evse.mode'),
                              (route + ('parameters', j, 'conversion', 'factor'), 7),
                              (route + ('parameters', j, 'representation'), {})]
                    self.refuse(check_energy_operations, route + ('parameters', j))
                self.refuse(check_energy_operations, route)
            for path, replacement in cases:
                with self.subTest(operation=ident, field=path[2:]):
                    self.refuse(check_energy_operations, path, replacement)

    def test_conversion_examples(self):
        # Independent rational arithmetic; round() on a Fraction takes ties to even.
        for ident, source, expected in [
                ('pv.ac.aggregate_voltage', '230.4', 230400), ('pv.ac.frequency', '50.01', 50010),
                ('pv.dc.aggregate_power', '1500', -1500000), ('pv.energy.generated', '3600000', 1000000),
                ('storage.state.soc', '0.505', 101), ('storage.state.soc', '1', 200),
                ('equipment.power.battery_capacity', '100', 100000),
                ('equipment.power.battery_voltage', '51.2', 51200),
                ('equipment.power.battery_charging_current', '12.5', 12500),
                ('equipment.power.battery_time_to_full', '5400', 5400),
                ('evse.limit.allocated_current', '16', 16000),
                ('evse.target.next_state_of_charge', '0.8', 80),
                ('evse.limit.charging_enabled_until', '946684800', 0),
                ('pv.accuracy.ratio_maximum', '0.02', 200)]:
            with self.subTest(ident=ident, source=source):
                value = self.document['rows'][self.index(ident)]['target']['value']
                conversion = value['conversion']
                result = round(Fraction(source) * conversion['factor'] / conversion['divisor']
                               + conversion['offset'])
                self.assertEqual(result, expected)
                self.assertLessEqual(value['representation']['minimum'], result)
                self.assertLessEqual(result, value['representation']['maximum'])

    def test_state_of_a_vehicle_that_supplies_power_needs_no_unset_feature(self):
        # Discharging codes 2, 4 and 5 of the charger need feature V2X, which is not set.
        path, entry = self.entry_path('Energy EVSE')
        features = next(v for v in entry['declared_values']
                        if (v['cluster_id'], v['attribute']) == (EVSE, 'FeatureMap'))
        self.assertEqual(features['value'] & 1 << 4, 0)
        rows = rows_by_id(self.document)
        for ident, codes in [('evse.status.state', {4}), ('evse.status.supply', {2, 5})]:
            with self.subTest(ident=ident):
                used = set(rows[ident]['target']['value']['conversion']['codes'].values())
                self.assertFalse(used & codes)


class Matter161UnpublishedValueTests(Matter161Refusals, unittest.TestCase):
    """What an attribute shows when a device does not publish its value."""

    BATTERY = {'storage.state.soc': '0.5', 'storage.pack.voltage': '51.2',
               'storage.pack.current': '10', 'storage.pack.power': '512'}
    CHARGER = {'evse.limit.allocated_current': '16', 'evse.limit.configured_current': '32'}
    CIRCUIT = {'thermal.setpoint.dhw_temperature_setpoint': '323.15',
               'thermal.mode.dhw': 'auto', 'thermal.mode.dhw_supported': ['off', 'auto']}
    MANAGED = {'energy.esa.type': 'battery_storage', 'energy.esa.can_generate': True,
               'energy.esa.state': 'online', 'energy.esa.minimum_power': '-5000',
               'energy.esa.maximum_power': '5000', 'energy.esa.opt_out': 'no_opt_out'}

    def place(self, key):
        """Path of the declared value of one rule list."""
        name, number, cluster, attribute = key
        devices = self.document['device_type_sources']['device_types']
        position = next(i for i, e in enumerate(devices) if e['name'] == name)
        index = next(i for i, v in enumerate(devices[position]['declared_values'])
                     if (v.get('endpoint'), v['cluster_id'], v['attribute_id'])
                     == (number, cluster, attribute))
        return ('device_type_sources', 'device_types', position, 'declared_values', index)

    def value(self, key, published):
        """One attribute, by the rules that the JSON document holds for it."""
        node = self.document
        for step in self.place(key):
            node = node[step]
        return apply_rules(self.document, node['rules'], published)

    def test_every_rule_list_is_checked_member_by_member(self):
        """Members of each rule list and the production mutation each one catches:

        rules: a lost list. step order: a rule that replaces a published value. element: another
        source. value: another constant. while_any: a lost or unconditional condition.
        condition element and is: another input or another state. basis, declared, source and
        attribute_id: a list without its sentence, its clause or its attribute.
        """
        check_attribute_rules(self.document)
        for key, (_, rules) in ATTRIBUTE_RULES.items():
            path = self.place(key)
            checker = check_device_types if key[1] is None else check_energy_devices
            with self.subTest(attribute=key):
                self.refuse(check_attribute_rules, path + ('rules',))
                self.refuse(check_attribute_rules, path + ('rules',), rules[::-1])
                self.refuse(check_attribute_rules, path + ('basis',), 'assumed')
                self.refuse(check_attribute_rules, path + ('attribute_id',), 0x0999)
                self.refuse(checker, path + ('declared',), '')
                self.refuse(checker, path + ('source',), [])
            for i, step in enumerate(rules):
                place = path + ('rules', i)
                with self.subTest(attribute=key, step=i):
                    self.refuse(check_attribute_rules, place)
                    if 'element' in step:
                        self.refuse(check_attribute_rules, place + ('element',), 'evse.mode')
                        continue
                    self.refuse(check_attribute_rules, place + ('value',), 'guessed')
                    if 'while_any' in step:
                        self.refuse(check_attribute_rules, place + ('while_any',))
                for j in range(len(step.get('while_any', []))):
                    condition = place + ('while_any', j)
                    with self.subTest(attribute=key, step=i, condition=j):
                        self.refuse(check_attribute_rules, condition)
                        self.refuse(check_attribute_rules, condition + ('element',), 'evse.mode')
                        self.refuse(check_attribute_rules, condition + ('is',), 'clear')

    def test_every_managed_part_is_checked_member_by_member(self):
        """when, requires, basis, declared and source of each part: a part without its condition.

        Each element of requires: a part that exists without one mandatory value. A row that no
        longer withholds the part is refused too.
        """
        check_managed_parts(self.document)
        devices = self.document['device_type_sources']['device_types']
        for name, number in MANAGED_PARTS:
            position = next(i for i, e in enumerate(devices) if e['name'] == name)
            path = ('device_type_sources', 'device_types', position, 'endpoints', number)
            for member in PART_MEMBERS:
                with self.subTest(device=name, member=member):
                    self.refuse(check_managed_parts, path + (member,))
            for i in range(len(MANAGED_VALUES)):
                with self.subTest(device=name, value=MANAGED_VALUES[i]):
                    self.refuse(check_managed_parts, path + ('requires', i))
        for ident in MANAGED_VALUES:
            with self.subTest(row=ident):
                self.refuse(check_managed_parts, ('rows', self.index(ident), 'target', 'value',
                                                  'emission', 'absent'), 'null')

    def test_a_published_value_is_never_replaced(self):
        faults = ('Battery Storage', 2, 0x002F, 0x0012)
        raised = {'storage.status.protection': 'storage.status.protection.active',
                  'storage.status.alarm': 'storage.status.alarm.present'}
        self.assertEqual(self.value(faults, {}), [])
        for ident, symbol in raised.items():
            self.assertEqual(self.value(faults, {ident: symbol}), [0])
        self.assertEqual(self.value(faults, {
            'storage.status.protection': 'storage.status.protection.clear',
            'storage.status.alarm': 'storage.status.alarm.clear'}), [])
        # A published empty set says that no fault is active, also beside an alarm.
        self.assertEqual(self.value(faults, raised | {'storage.status.faults': []}), [])
        self.assertEqual(self.value(faults, {'storage.status.faults': ['over_temperature']}), [1])

        supply = ('Energy EVSE', 0, 0x0099, 0x0001)
        self.assertEqual(self.value(supply, {}), 1)
        self.assertEqual(self.value(supply, {'evse.limit.allocated_current': 0}), 0)
        self.assertEqual(self.value(supply, {'evse.limit.allocated_current': '16'}), 1)
        self.assertEqual(self.value(supply, {'evse.limit.allocated_current': '16',
                                             'evse.status.supply': 'disabled_error'}), 3)

        fault = ('Energy EVSE', 0, 0x0099, 0x0002)
        self.assertEqual(self.value(fault, {}), 0)
        self.assertEqual(self.value(fault, {'evse.status.fault': 'evse.status.fault.present'}), 255)
        self.assertEqual(self.value(fault, {'evse.status.state': 'evse.status.state.fault'}), 255)
        self.assertEqual(self.value(fault, {'evse.status.fault': 'evse.status.fault.present',
                                            'evse.status.fault_cause': 'ground_fault'}), 7)

        maximum = ('Energy EVSE', 0, 0x0099, 0x0007)
        self.assertEqual(self.value(maximum, {}), 0)
        self.assertEqual(self.value(maximum, {'evse.limit.configured_current': '32'}), 32000)
        self.assertEqual(self.value(maximum, self.CHARGER), 16000)
        self.assertEqual(self.value(('Energy EVSE', 0, 0x0099, 0x0005), {}), 0)
        self.assertEqual(self.value(('Energy EVSE', 0, 0x0099, 0x0006), {}), 6000)

        heater = ('Water Heater', None, 0x0094, 0x0000)
        self.assertEqual(self.value(heater, {}), 16)
        self.assertEqual(self.value(heater, {'thermal.dhw.heater_types': []}), 0)
        self.assertEqual(self.value(heater, {'thermal.dhw.heater_types': ['boiler']}), 8)

    def test_a_battery_without_faults_has_its_endpoints(self):
        found = endpoints_of(self.document, 'Battery Storage', self.BATTERY)
        self.assertEqual(sorted(found), [0, 1, 2, 3, 4])
        battery = found[2]
        self.assertEqual((battery[0x002F, 0x000C], battery[0x002F, 0x000E],
                          battery[0x002F, 0x000F], battery[0x002F, 0x0012],
                          battery[0x002F, 0x001E]), (100, 0, False, [], []))
        self.assertNotIn((0x002F, 0x0018), battery)
        self.assertEqual((found[4][0x0090, 0x0004], found[4][0x0090, 0x0005],
                          found[4][0x0090, 0x0008]), (51200, 10000, 512000))
        for missing in MANAGED_VALUES:
            with self.subTest(missing=missing):
                part = dict(self.MANAGED)
                del part[missing]
                self.assertNotIn(5, endpoints_of(self.document, 'Battery Storage',
                                                 self.BATTERY | part))
        self.assertIn(5, endpoints_of(self.document, 'Battery Storage', self.BATTERY | self.MANAGED))

    def test_a_charger_with_two_currents_has_its_endpoints(self):
        found = endpoints_of(self.document, 'Energy EVSE', self.CHARGER)
        self.assertEqual(sorted(found), [0, 1, 2])
        self.assertEqual([found[0][0x0099, a] for a in (0x0001, 0x0002, 0x0005, 0x0006, 0x0007)],
                         [1, 0, 32000, 6000, 16000])
        self.assertIn(3, endpoints_of(self.document, 'Energy EVSE', self.CHARGER | self.MANAGED))

    def test_a_heat_pump_and_a_hot_water_circuit_have_their_endpoints(self):
        self.assertEqual(sorted(endpoints_of(self.document, 'Heat Pump', {})), [0, 1, 2])
        self.assertEqual(sorted(endpoints_of(self.document, 'Heat Pump', self.MANAGED)),
                         [0, 1, 2, 3])
        circuit = endpoints_of(self.document, 'Water Heater', self.CIRCUIT)
        self.assertEqual([circuit[0][0x0094, a] for a in (0x0000, 0x0001, 0x0005)], [16, 0, 0])

    def test_the_page_has_every_rule_and_names_what_is_not_met(self):
        page = (ROOT / 'api/v1/targets/matter-1.6.1-v1.md').read_text()
        flat = ' '.join(page.split())
        section = page.partition('\n## Values that a device does not publish\n')[2]
        section = section.partition('\n## ')[0]
        for key, (basis, _) in ATTRIBUTE_RULES.items():
            node = self.document
            for step in self.place(key):
                node = node[step]
            with self.subTest(attribute=node['attribute']):
                line = next(line for line in section.split('\n')
                            if line.startswith('| %s `%s` |' % (node['cluster'], node['attribute'])))
                self.assertIn('| %s | %s |' % (basis, node['declared']), line)
        self.assertIn('| Power Source `BatCapacity` | `equipment.power.battery_capacity`; '
                      'attribute left out |', section)
        devices = {e['name']: e for e in self.document['device_type_sources']['device_types']}
        for name, number in MANAGED_PARTS:
            self.assertIn(devices[name]['endpoints'][number]['declared'], section)
        unmet = ' '.join(page.partition('\n### Requirements that are not met\n')[2]
                         .partition('\n### ')[0].split())
        self.assertIn('the device type requires a Device Energy Management part', unmet)
        gaps = ' '.join(page.partition('\n### Gaps and requirements that are not met\n')[2]
                        .partition('\n## ')[0].split())
        self.assertIn('`BatCapacity`', gaps)
        self.assertIn('Energy EVSE: the device type requires a Device Energy Management part', gaps)
        self.assertNotIn('endpoint withheld', gaps)
        self.assertNotIn('has that endpoint withheld', flat)
        # The last column of each element table states the rule of its row.
        words = {'null': 'null', 'declared_value': 'declared value',
                 'endpoint_withheld': 'endpoint withheld', 'attribute_omitted': 'attribute left out'}
        rows = rows_by_id(self.document)
        for ident in ENERGY_FACTS:
            absent = rows[ident]['target']['value']['emission']['absent']
            with self.subTest(row=ident):
                line = next(line for line in page.split('\n') if line.startswith('| `%s` | ' % ident))
                self.assertIn('| %s |' % words[absent], line)


class Matter161GeneratorFlowTests(Matter161Refusals, unittest.TestCase):
    def flow_projection(self, published, *, admitted=False, resource='resource.heat_generator',
                        evidence='absent_without_presence_evidence', guard=None, independent=None):
        """Evaluate the target's flow decision for one generator in a synthetic cut."""
        name, number = FLOW_PART
        entry = next(e for e in self.document['device_type_sources']['device_types'] if e['name'] == name)
        policy = entry['flow_projection']
        if guard in self.document['input_guards']['whole_document_no_payload']:
            evidence = 'rejected_cut'
        elif resource != entry['resource']:
            evidence = 'resource_withdrawal'
        elif set(entry['endpoints'][number]['requires']) <= published.keys():
            evidence = 'eligible_sample'

        action = policy['lifecycle'][evidence]
        if action == 'whole_document_no_payload_without_lifecycle_update':
            return admitted, None
        if action == 'remove_parent_and_parts_and_clear_flow_admission':
            return False, {}
        mounted = (action == 'mount_or_update_current_value'
                   or (admitted and action == 'retain_admitted_sensor_with_null'))
        endpoints = dict(independent or {})
        if mounted:
            endpoints.setdefault(0, {})
            endpoints[number] = endpoint_attributes(self.document, name, number, published)
        return mounted, endpoints

    def test_flow_sensor_has_identify_sources(self):
        _, number = FLOW_PART
        admitted, parts = self.flow_projection({GENERATOR_FLOW: '318.15'})
        self.assertTrue(admitted)
        self.assertEqual(set(parts), {0, number})
        self.assertEqual(parts[0], {})
        attributes = parts[number]
        self.assertEqual({key: value for key, value in attributes.items() if key[0] == 0x0003},
                         {(0x0003, 0x0000): 0, (0x0003, 0x0001): 0,
                          (0x0003, 0xFFFC): 0, (0x0003, 0xFFFD): 6})
        self.assertEqual(attributes[0x0402, 0], 4500)

    def test_exact_fact_selector_rejects_rebinding(self):
        # Each field mutation redirects the request, changes its cut, or binds another FactKey.
        mutants = {
            ('kernel_contract',): 'helianthus.semantic.kernel/v2',
            ('requested', 'kind'): 'operation',
            ('requested', 'item_id'): 'thermal.measurement.heat_generator_return_temperature',
            ('requested', 'item_version'): '2.0.0',
            ('revision_binding', 'snapshot_id'): 'latest',
            ('revision_binding', 'revisions'): 'latest',
            ('fact_keys', 0, 'pack_id'): 'helianthus.pack.equipment',
            ('fact_keys', 0, 'pack_version'): '2.0.0',
            ('fact_keys', 0, 'fact_id'): 'thermal.setpoint.heat_generator_flow_temperature',
            ('fact_keys', 0, 'dimensions', 'mode'): 'any_subject',
            ('fact_keys', 0, 'dimensions', 'definition', 'id'): 'thermal.dimension.dhw',
            ('fact_keys', 0, 'dimensions', 'definition', 'version'): '2.0.0',
            ('fact_keys', 0, 'dimensions', 'definition', 'pack', 'id'): 'helianthus.pack.equipment',
            ('fact_keys', 0, 'dimensions', 'definition', 'pack', 'version'): '2.0.0',
        }
        for index in (self.index(GENERATOR_FLOW), self.index(ZONE_AIR)):
            for field, replacement in mutants.items():
                with self.subTest(row=index, field=field):
                    self.refuse(check_source, ('rows', index, 'source') + field, replacement)

    def test_part_rejects_wrong_admission_and_tag(self):
        # Origin, subject dimension and key count: an inferred, foreign or ambiguous source.
        row = ('rows', self.index(GENERATOR_FLOW), 'target', 'value', 'emission')
        check_generator_flow(self.document)
        for member, bad in [('required_assertion', 'inferred'), ('required_dimension', DHW),
                            ('eligible_source_keys', 2), ('absent', 'declared_value'),
                            ('value_must_be_non_null', True)]:
            with self.subTest(member=member):
                self.refuse(check_generator_flow, row + (member,), bad)

        entries = self.document['device_type_sources']['device_types']
        position = next(i for i, e in enumerate(entries) if e['name'] == FLOW_PART[0])
        prefix = ('device_type_sources', 'device_types', position)
        self.refuse(check_generator_flow, prefix + ('resource',), 'resource.zone')
        self.refuse(check_generator_flow, prefix + ('endpoints', FLOW_PART[1], 'requires', 0),
                    'thermal.measurement.circuit_flow_temperature')

        index = next(i for i, v in enumerate(entries[position]['declared_values'])
                     if target_ids(v) == (0x0302, 0x001D, 4))
        tag = prefix + ('declared_values', index, 'value')
        # Vendor namespace, wrong standard namespace, renumbering and ambiguous labeling.
        for field, bad in [('MfgCode', 0xFFF1), ('NamespaceID', 0x0F), ('Tag', 2), ('Label', None)]:
            with self.subTest(field=field):
                self.refuse(check_generator_flow, tag + (0, field), bad)
        self.refuse(check_generator_flow, tag, [])

    def test_flow_projection_policy_rejects_weakened_lifecycle(self):
        entries = self.document['device_type_sources']['device_types']
        position = next(i for i, e in enumerate(entries) if e['name'] == FLOW_PART[0])
        prefix = ('device_type_sources', 'device_types', position, 'flow_projection')
        mutants = {
            ('basis',): 'clause',
            ('parent_admission',): 'independent_existing_admission_only',
            ('flow_only_parts',): [0x0302, 0x0510],
            ('lifecycle', 'eligible_sample'): 'retain_admitted_sensor_with_null',
            ('lifecycle', 'absent_with_present_measurement'): 'mount_or_update_current_value',
            ('lifecycle', 'absent_without_presence_evidence'): 'clear_flow_admission_and_remove_sensor',
            ('lifecycle', 'measurement_withdrawal'): 'retain_admitted_sensor_with_null',
            ('lifecycle', 'eligibility_loss'): 'retain_admitted_sensor_with_null',
            ('lifecycle', 'resource_withdrawal'): 'clear_flow_admission_and_remove_sensor',
            ('lifecycle', 'rejected_cut'): 'retain_admitted_sensor_with_null',
        }
        for field, replacement in mutants.items():
            with self.subTest(field=field):
                self.refuse(check_generator_flow, prefix + field, replacement)

    def test_flow_page_matches_admission_and_conformance(self):
        page = (ROOT / 'api/v1/targets/matter-1.6.1-v1.md').read_text()
        entry = next(e for e in self.document['device_type_sources']['device_types'] if e['name'] == FLOW_PART[0])
        section = page.split('#### Measured generator flow water temperature\n', 1)[1].split('### Operations')[0]
        self.assertIn(entry['endpoints'][FLOW_PART[1]]['declared'], ' '.join(section.split()))
        self.assertIn('availability `withdrawn`', section)
        self.assertIn('requirements that are not met', section)
        self.assertIn('The flow-only composition falls short of Device Library §14.5.6.',
                      ' '.join(page.split()))

    def test_exact_wire_conversion_and_bounds(self):
        value = rows_by_id(self.document)[GENERATOR_FLOW]['target']['value']
        bounds = value['representation']
        for kelvin, expected in [('0', -27315), ('273.15', 0), ('318.15', 4500),
                                 ('318.155', 4500), ('318.165', 4502), ('600.82', 32767),
                                 ('-0.01', -27316), ('600.83', 32768)]:
            with self.subTest(kelvin=kelvin):
                wire = converted_value(self.document, GENERATOR_FLOW, kelvin)
                self.assertEqual(wire, expected)
                if kelvin in ('-0.01', '600.83'):
                    self.assertFalse(bounds['minimum'] <= wire <= bounds['maximum'])
                    self.assertEqual(value['on_nonrepresentable'], 'whole_document_no_payload')
                else:
                    self.assertTrue(bounds['minimum'] <= wire <= bounds['maximum'])
        check_guards(self.document)

    def test_other_temperatures_do_not_mount_a_flow_sensor(self):
        for other in (
                'thermal.measurement.heat_generator_return_temperature',
                'thermal.setpoint.heat_generator_flow_temperature',
                'thermal.measurement.circuit_flow_temperature',
                'thermal.measurement.dhw_circuit_flow_temperature',
                'thermal.measurement.store_temperature',
                'thermal.measurement.dhw_temperature',
                'thermal.limit.heat_generator_heating_flow_temperature_maximum',
                'thermal.limit.heat_generator_dhw_charging_flow_temperature_maximum'):
            with self.subTest(other=other):
                self.assertEqual(self.flow_projection({other: '318.15'}), (False, {}))
        for resource in (None, 'resource.zone'):
            with self.subTest(resource=resource):
                self.assertEqual(self.flow_projection({GENERATOR_FLOW: '318.15'}, resource=resource),
                                 (False, {}))

    def test_only_the_measurement_establishes_a_generator_with_two_limits(self):
        limits = {
            'thermal.limit.heat_generator_heating_flow_temperature_maximum': '333.15',
            'thermal.limit.heat_generator_dhw_charging_flow_temperature_maximum': '343.15',
        }
        self.assertEqual(self.flow_projection(limits), (False, {}))
        admitted, parts = self.flow_projection({**limits, GENERATOR_FLOW: '318.15'})
        self.assertTrue(admitted)
        self.assertEqual(set(parts), {0, FLOW_PART[1]})
        self.assertEqual(parts[FLOW_PART[1]][0x0402, 0], 4500)
        self.assertIsNone(parts[FLOW_PART[1]][0x0402, 1])
        self.assertIsNone(parts[FLOW_PART[1]][0x0402, 2])

    def test_two_generators_keep_separate_readouts_and_part_lifetimes(self):
        admissions = {}
        sensor = FLOW_PART[1]

        def sensors(cuts):
            values = {}
            for generator, (sample, evidence) in cuts.items():
                published = {GENERATOR_FLOW: sample} if sample is not None else {}
                admissions[generator], endpoints = self.flow_projection(
                    published, admitted=admissions.get(generator, False), evidence=evidence)
                self.assertEqual(set(endpoints), {0, sensor} if admissions[generator] else set())
                if sensor in endpoints:
                    values[generator] = endpoints[sensor][0x0402, 0]
            return values

        self.assertEqual(sensors({'generator-a': (None, 'absent_with_present_measurement'),
                                  'generator-b': (None, 'absent_without_presence_evidence')}), {})
        self.assertEqual(sensors({'generator-a': ('318.15', 'eligible_sample'),
                                  'generator-b': ('323.159', 'eligible_sample')}),
                         {'generator-a': 4500, 'generator-b': 5001})
        self.assertEqual(sensors({'generator-b': ('323.159', 'eligible_sample'),
                                  'generator-a': ('323.159', 'eligible_sample')}),
                         {'generator-a': 5001, 'generator-b': 5001})
        self.assertEqual(sensors({'generator-a': (None, 'absent_without_presence_evidence'),
                                  'generator-b': (None, 'absent_with_present_measurement')}),
                         {'generator-a': None, 'generator-b': None})
        self.assertEqual(sensors({'generator-a': (None, 'measurement_withdrawal'),
                                  'generator-b': ('323.159', 'eligible_sample')}), {'generator-b': 5001})
        self.assertEqual(sensors({'generator-a': (None, 'absent_with_present_measurement')}), {})
        self.assertEqual(sensors({'generator-a': ('318.15', 'eligible_sample'),
                                  'generator-b': (None, 'resource_withdrawal')}), {'generator-a': 4500})
        self.assertEqual(sensors({'generator-b': (None, 'absent_with_present_measurement')}), {})
        self.assertEqual(sensors({'generator-b': ('323.159', 'eligible_sample')}), {'generator-b': 5001})

    def test_refused_cut_neither_supplies_a_sample_nor_updates_admission(self):
        for guard in GUARDS:
            for admitted in (False, True):
                with self.subTest(guard=guard, admitted=admitted):
                    self.assertEqual(self.flow_projection({GENERATOR_FLOW: '318.15'},
                                                          admitted=admitted, guard=guard),
                                     (admitted, None))

    def test_loss_of_flow_admission_preserves_independent_parent_values(self):
        electrical = {'thermal.measurement.electrical_power': '1200'}
        independent = {0: {}, 2: endpoint_attributes(self.document, 'Heat Pump', 2, electrical)}
        self.assertEqual(independent[2][0x0090, 8], 1200000)
        admitted, parts = self.flow_projection({GENERATOR_FLOW: '318.15'}, independent=independent)
        self.assertTrue(admitted)
        self.assertEqual(set(parts), {0, 2, FLOW_PART[1]})
        self.assertEqual(parts[2], independent[2])
        for evidence in ('eligibility_loss', 'measurement_withdrawal'):
            with self.subTest(evidence=evidence):
                self.assertEqual(self.flow_projection({}, admitted=admitted, evidence=evidence),
                                 (False, {}))
                self.assertEqual(self.flow_projection({}, admitted=admitted, evidence=evidence,
                                                      independent=independent), (False, independent))
        self.assertEqual(self.flow_projection({}, admitted=admitted, evidence='resource_withdrawal',
                                              independent=independent), (False, {}))


class Matter161ZoneTemperatureSensorTests(Matter161Refusals, unittest.TestCase):
    def test_alternate_readout_rejects_foreign_source_or_destination(self):
        prefix = ('rows', self.index(ZONE_AIR), 'alternate_target')
        mutants = {
            ('device_type_id',): 0x0301,
            ('cluster_id',): 0x0201,
            ('attribute_id',): 1,
            ('value', 'emission', 'required_dimension'): GENERATOR,
            ('value', 'emission', 'eligible_source_keys'): 2,
            ('value', 'emission', 'required_assertion'): 'inferred',
            ('value', 'emission', 'required_qualification'): 'unknown',
            ('value', 'emission', 'absent'): 'declared_value',
            ('value', 'emission', 'value_must_be_non_null'): True,
        }
        for path, replacement in mutants.items():
            with self.subTest(field=path):
                self.refuse(check_zone_temperature_sensor, prefix + path, replacement)

    def test_endpoint_and_descriptor_reject_other_identities(self):
        prefix = ('device_type_sources', 'zone_temperature_sensor')
        mutants = {
            ('resource',): 'resource.room',
            ('element',): 'thermal.setpoint.temperature_setpoint',
            ('placement', 'parent_endpoint'): 7,
            ('endpoint', 'device_type_list', 0, 'DeviceType'): 0x0301,
            ('endpoint', 'device_type_list', 0, 'Revision'): 2,
            ('endpoint', 'server_list'): [0x001D, 0x0402],
            ('endpoint', 'client_list'): [0x0201],
            ('endpoint', 'parts_list'): [7],
            ('descriptor_tag', 'attribute_id'): 5,
            ('descriptor_tag', 'feature_map'): 0,
            ('descriptor_tag', 'value', 0, 'MfgCode'): 0xFFF1,
            ('descriptor_tag', 'value', 0, 'NamespaceID'): 7,
            ('descriptor_tag', 'value', 0, 'Tag'): 1,
            ('descriptor_tag', 'value', 0, 'Label'): 'Zone',
            ('identify', 'accepted_command_list'): [],
            ('identify', 'generated_command_list'): [0],
        }
        for path, replacement in mutants.items():
            with self.subTest(field=path):
                self.refuse(check_zone_temperature_sensor, prefix + path, replacement)

    def test_fallback_rejects_changes_to_identity_precedence_and_absence(self):
        prefix = ('device_type_sources', 'zone_temperature_sensor')
        mutants = {
            ('identity', 'key', 0): 'fabric',
            ('identity', 'key', 1): 'zone_label',
            ('identity', 'active_zone_role_change'): 'reallocate',
            ('identity', 'temporary_projection_failure'): 'retire_address',
            ('identity', 'removed_endpoint'): 'reuse_address',
            ('selection', 'order'): ['qualified_ambient_observation', 'admitted_thermostat', 'withheld'],
            ('selection', 'thermostat_device_type_id'): 0x0302,
            ('selection', 'thermostat_admission'): 'terminal_or_system_mode',
            ('selection', 'thermostat_input_failure'): 'fall_back_to_sensor',
            ('selection', 'ambient_admission'): 'unqualified_sample',
            ('lifecycle', 'update'): 'keep_first_value',
            ('lifecycle', 'absent_in_admitted_cut'): 'last_known_good',
            ('lifecycle', 'expiry_or_unavailability'): 'withdraw_zone',
            ('lifecycle', 'rejected_cut'): 'emit_null',
            ('lifecycle', 'measurement_withdrawal'): 'keep_ambient_admission',
            ('lifecycle', 'zone_withdrawal'): 'keep_endpoint',
        }
        for path, replacement in mutants.items():
            with self.subTest(field=path):
                self.refuse(check_zone_readout_lifecycle, prefix + path, replacement)

    def test_exact_conversion_rounding_and_explicit_refusal(self):
        value = self.document['rows'][self.index(ZONE_AIR)]['alternate_target']['value']
        bounds = value['representation']
        for kelvin, expected in [('0', -27315), ('273.15', 0), ('294.655', 2150),
                                 ('294.665', 2152), ('600.82', 32767),
                                 ('-0.01', -27316), ('600.83', 32768)]:
            with self.subTest(kelvin=kelvin):
                wire = converted_value(self.document, ZONE_AIR, kelvin, target='alternate_target')
                self.assertEqual(wire, expected)
                self.assertEqual(bounds['minimum'] <= wire <= bounds['maximum'],
                                 kelvin not in ('-0.01', '600.83'))
        self.assertEqual(value['on_nonrepresentable'], 'whole_document_no_payload')
        check_guards(self.document)

    def test_two_zone_readouts_keep_separate_current_values_and_tag_sets(self):
        sensor = self.document['device_type_sources']['zone_temperature_sensor']
        template, = sensor['descriptor_tag']['value']
        known_zones = {'zone-a': 4, 'zone-b': 7}
        observations = {('zone-a', ZONE_AIR): '294.655', ('zone-b', ZONE_AIR): '297.15'}

        def render(zone):
            address = known_zones[zone]
            source = observations.get((zone, sensor['element']))
            wire = None if source is None else converted_value(
                self.document, sensor['element'], source, target='alternate_target')
            return address, template['Label'].format(endpoint_number=address), wire

        self.assertEqual(render('zone-a'), (4, 'Zone 4', 2150))
        self.assertEqual(render('zone-b'), (7, 'Zone 7', 2400))
        observations['zone-a', ZONE_AIR] = '297.15'
        self.assertEqual(render('zone-a'), (4, 'Zone 4', 2400))
        del observations['zone-a', ZONE_AIR]
        observations['zone-a', 'thermal.setpoint.temperature_setpoint'] = '297.15'
        self.assertEqual(render('zone-a'), (4, 'Zone 4', None))
        # Withdrawing A retires its address and leaves B's identity and readout intact.
        del known_zones['zone-a']
        self.assertEqual({zone: render(zone) for zone in known_zones}, {'zone-b': (7, 'Zone 7', 2400)})


class Matter161ProjectionPageTests(unittest.TestCase):
    PAGE = ROOT / 'api/v1/targets/matter-1.6.1-v1.md'

    def setUp(self):
        self.text = self.PAGE.read_text()

    def test_chemistry_gap_is_distinct_from_the_eebus_battery_type(self):
        chemistry = 'storage.attribute.chemistry'
        battery_type = 'storage.configuration.battery_type'
        catalog = {element['ref']['id']: element
                   for element in load(CATALOG)['elements']}
        roster = {}
        for row in load(LEDGER)['rows']:
            roster.setdefault(row['ref']['id'], []).append(row)
        self.assertNotIn(chemistry, catalog)
        self.assertNotIn(chemistry, roster)
        self.assertEqual(catalog[battery_type]['disposition'], 'member')
        self.assertEqual(catalog[battery_type]['admission']['arm'], 'eebus')
        self.assertEqual(len(roster[battery_type]), 1)
        row = roster[battery_type][0]
        self.assertEqual(row['disposition'], 'unknown')
        self.assertEqual(row['reason'], 'matter.unmapped.v1')
        self.assertNotIn('target', row)
        self.assertEqual(row['loss'][0]['source_items'], [battery_type])
        flat = ' '.join(self.text.split())
        self.assertIn('The pilot added neither `%s` nor `%s`.' % (chemistry, battery_type),
                      flat)
        self.assertIn('`%s` is still not a catalog member and has no roster row, '
                      'so the CAN chemistry gap remains.' % chemistry, flat)
        self.assertIn('`%s` was admitted later and separately through the eeBUS arm.'
                      % battery_type, flat)
        self.assertIn('It is a catalog member with one `unknown` row, reason '
                      '`matter.unmapped.v1`, and no target member.', flat)
        self.assertIn('Neither id substitutes for the other, and chemistry is not '
                      'inferred from the battery type.', flat)
        self.assertNotIn('are not added', flat)
        for ident in ['storage.limit.charge_current', 'storage.limit.discharge_current',
                      'pv.accuracy.measured', 'pv.accuracy.ratio_maximum',
                      'infrastructure.accuracy.measured', 'infrastructure.accuracy.ratio_maximum',
                      'pv.dimension.measurement_type', 'infrastructure.dimension.measurement_type']:
            with self.subTest(ident=ident):
                self.assertIn(ident, self.text)
        for ident in [
                'pv.accuracy.measured_minimum_active_current',
                'pv.accuracy.measured_maximum_active_current',
                'pv.accuracy.range_minimum_active_current',
                'pv.accuracy.range_maximum_active_current',
                'pv.accuracy.measured_minimum_active_power',
                'pv.accuracy.measured_maximum_active_power',
                'pv.accuracy.range_minimum_active_power',
                'pv.accuracy.range_maximum_active_power']:
            with self.subTest(ident=ident):
                self.assertIn(ident, self.text)
        for field in ['MinMeasuredValue', 'MaxMeasuredValue', 'RangeMin', 'RangeMax']:
            with self.subTest(field=field):
                self.assertIn(field, self.text)
        self.assertIn('PV inverter', self.text)
        self.assertIn('have no roster row', self.text)
        self.assertIn('matter.unmapped.v1', self.text)
        self.assertIn('no struct is published', self.text)
        self.assertIn('withheld', self.text)

    def test_storage_evse_and_meter_accuracy_facts_are_stated(self):
        for ident in ['infrastructure.accuracy.measured_minimum_active_current',
                      'infrastructure.accuracy.range_maximum_active_power',
                      'evse.accuracy.measured', 'evse.accuracy.ratio_maximum',
                      'evse.accuracy.measured_maximum_active_current',
                      'evse.accuracy.range_minimum_active_power',
                      'storage.accuracy.measured', 'storage.accuracy.ratio_maximum',
                      'storage.accuracy.measured_minimum_active_power',
                      'storage.accuracy.range_maximum_active_current',
                      'evse.dimension.measurement_type', 'storage.dimension.measurement_type']:
            with self.subTest(ident=ident):
                self.assertIn(ident, self.text)
        self.assertIn('Fixed Label', self.text)

    def test_measured_boolean_uses_the_measurement_type_from_the_same_entry(self):
        _, _, measured = self.text.partition('For the PV inverter and infrastructure meter,')
        measured = ' '.join(measured.split('\n\n', 1)[0].split())
        self.assertIn(
            'the measured boolean is `ElectricalPowerMeasurement.Accuracy.Measured` or '
            '`ElectricalEnergyMeasurement.Accuracy.Measured`, qualified by `MeasurementType` '
            'in the same `Accuracy` entry',
            measured,
        )
        self.assertNotIn('NumberOfMeasurementTypes', measured)

    def test_measurement_type_count_is_the_length_of_the_accuracy_list(self):
        flat = ' '.join(self.text.split())
        self.assertIn('`NumberOfMeasurementTypes` is the length of the `Accuracy` list', flat)

    def test_chosen_power_mode_and_sign_rule_are_stated(self):
        flat = ' '.join(self.text.split())
        for text in ['electrical_sensor_pilot', 'declared_values', '`field`', '`declared`',
                     '`PowerMode` follows from the element it accompanies: alternating current for ac '
                     'elements and direct current for dc elements',
                     'Import is positive in `ActivePower`',
                     'declares the widest accuracy range the attribute allows, over the full value range']:
            with self.subTest(text=text):
                self.assertIn(text, flat)
        # The two statements the chosen rules replace.
        for text in ['Unknown value of the specification is not selected',
                     'ActivePower` is null for the pilot', '`native_convention`, and no cited fact',
                     'is therefore not a complete endpoint']:
            with self.subTest(replaced=text):
                self.assertNotIn(text, flat)

    def test_the_source_of_the_battery_capacity_is_on_the_page(self):
        flat = ' '.join(self.text.split())
        self.assertIn('`BatCapacity` is a rating in mAh and not nullable. Its source is '
                      '`equipment.power.battery_capacity`.', flat)
        self.assertIn('a pack that publishes no rated capacity has the attribute left out', flat)

    def test_the_battery_section_names_only_catalog_elements(self):
        _, _, section = self.text.partition('\n### Power source\n')
        section = section.partition('\n### Energy EVSE\n')[0]
        named = set(re.findall(r'(?:storage|equipment|pv)\.[a-z_]+\.[a-z_]+', section))
        self.assertIn('equipment.power.battery_time_remaining', named)
        self.assertEqual(named - set(catalog_attributes()), set())
        # Statements that denied the equipment.power elements.
        for text in ['No element states whether a battery pack', 'No element with a Matter correspondence',
                     'No element states the supply state of a battery', 'names no unit']:
            with self.subTest(text=text):
                self.assertNotIn(text, self.text)

    def test_no_false_unresolved_subject_schema_cause(self):
        self.assertNotIn('unresolved subject', self.text)
        self.assertNotIn('qualifier dimension only', self.text)

    def test_internal_table_names_are_not_cited_as_source(self):
        self.assertNotIn('PE03', self.text)
        self.assertNotIn('PE10', self.text)
        self.assertNotIn('unverified as a complete target projection', self.text)

    def test_page_does_not_treat_unqualified_as_a_payload_guard(self):
        self.assertNotIn('unqualified', self.text)
        self.assertNotIn('SS01', self.text)
        contract = (ROOT / 'api/v1/driver-contract.md').read_text()
        self.assertEqual(contract.count('SS01'), 1)
        self.assertIn('SS01 removes\n  that northbound effect', contract)


class Matter161EventTests(Matter161Refusals, unittest.TestCase):
    def test_the_twelve_added_events_are_in_the_roster(self):
        rows = {row['ref']['id']: row for row in self.document['rows'] if row['kind'] == 'event'}
        for ident in ADDED_EVENTS:
            with self.subTest(event=ident):
                self.assertIn(ident, rows)
        self.assertEqual({rows[i]['disposition'] for i in ('energy.event.heartbeat_lost',
                                                           'energy.event.failsafe_entered')}, {'unknown'})

    def test_mirrored_catalog_members_cannot_change(self):
        """service, trigger, condition, symbols, payload and origin, each changed on every row."""
        for ident in ADDED_EVENTS:
            row = ('rows', self.index(ident), 'event')
            with self.subTest(event=ident):
                self.refuse(check_events, row + ('service',), 'evse.service.phase')
                self.refuse(check_events, row + ('trigger',), 'evse.status.supply')
                self.refuse(check_events, row + ('condition',), 'changed')
                self.refuse(check_events, row + ('symbols',), ['evse.status.supply.disabled'])
                self.refuse(check_events, row + ('payload',), ['evse.status.supply'])
                self.refuse(check_events, row + ('origin',), 'declared')

    def test_event_tuple_and_field_mutants(self):
        """device type, cluster, event id, event name, and each field's id, name, source and value."""
        for ident in MATTER_EVENTS:
            target = ('rows', self.index(ident), 'target')
            with self.subTest(event=ident):
                for key in ('device_type_id', 'cluster_id', 'event_id'):
                    self.refuse(check_events, target + (key,), 0x0999)
                self.refuse(check_events, target + ('value', 'event'), 'Other')
                self.refuse(check_events, target + ('value', 'citation'), APP + 'Energy EVSE Cluster: Other Event')
                self.refuse(check_events, target + ('value', 'emission', 'required_dimension'), 'evse.dimension.meter')
            fields = self.document['rows'][self.index(ident)]['target']['value']['fields']
            for number, field in enumerate(fields):
                path = target + ('value', 'fields', number)
                with self.subTest(event=ident, field=field['field']):
                    self.refuse(check_events, path + ('field_id',), 99)
                    self.refuse(check_events, path + ('field',), 'Other')
                    if 'source' in field:
                        self.refuse(check_events, path + ('source',), 'evse.status.supply')
                    if 'value' in field:
                        self.refuse(check_events, path + ('value',), 1)
                    if 'conversion' in field:
                        self.refuse(check_events, path + ('conversion', 'factor'), 7)
                    if 'left_out' in field:
                        self.refuse(check_events, path + ('left_out',), 'no reason')

    def test_withheld_event_mutants(self):
        """device type, cluster, event id, name, missing feature or field, and each field source."""
        for ident in WITHHELD_EVENTS:
            row = ('rows', self.index(ident))
            construct = self.document['rows'][self.index(ident)]['target_construct']
            with self.subTest(event=ident):
                for key in ('device_type_id', 'cluster_id', 'event_id'):
                    self.refuse(check_events, row + ('target_construct', key), 0x0999)
                self.refuse(check_events, row + ('target_construct', 'event'), 'Other')
                for key in ('feature', 'unsourced_fields'):
                    if key in construct:
                        self.refuse(check_events, row + ('target_construct', key))
                for number in range(len(construct['fields'])):
                    self.refuse(check_events, row + ('target_construct', 'fields', number, 'source'),
                                'evse.status.supply')
                self.refuse(check_dispositions, row + ('disposition',), 'unknown')
                self.refuse(check_loss, row + ('loss', 0, 'description'), 'other')


if __name__ == '__main__':
    unittest.main()
