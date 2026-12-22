"""Offline publication checks; no SDK or production converter is exercised."""

import copy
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
# Symbols a write of a Thermostat enumeration requests, and the feature each code needs.
ENUM_WRITES = {
    'thermal.operation.set_zone_mode': (
        {'0': 'off', '4': 'auto'}, {'0': 'Heating', '4': 'Heating'}),
    'thermal.operation.set_pump_operation_mode': (
        {'0': 'normal', '1': 'minimum', '2': 'maximum', '3': 'local'},
        {'1': 'SPD', '2': 'SPD', '3': 'LOCAL'}),
}
COOLING_FACTS = {'thermal.setpoint.occupied_cooling',
                 'thermal.limit.absolute_minimum_cooling_setpoint',
                 'thermal.limit.absolute_maximum_cooling_setpoint',
                 'thermal.limit.minimum_cooling_setpoint', 'thermal.limit.maximum_cooling_setpoint'}
# Facts carried only with the feature the conformance of their attribute or code names.
FEATURE_GATES = dict.fromkeys(COOLING_FACTS, 'Cooling') | dict.fromkeys([
    'thermal.limit.absolute_minimum_heating_setpoint',
    'thermal.limit.absolute_maximum_heating_setpoint',
    'thermal.limit.minimum_heating_setpoint', 'thermal.limit.maximum_heating_setpoint',
    'thermal.mode.zone'], 'Heating')
# Limits that a declared value replaces when nothing is published, and every limit that
# counts as not published when it would exclude the setpoint of its endpoint.
ABSOLUTE_LIMITS = {
    (0x0301, 0x0201, 0x0003): 'thermal.limit.absolute_minimum_heating_setpoint',
    (0x0301, 0x0201, 0x0004): 'thermal.limit.absolute_maximum_heating_setpoint',
    (0x050F, 0x0201, 0x0003): 'thermal.dhw.setpoint_temperature_minimum',
    (0x050F, 0x0201, 0x0004): 'thermal.dhw.setpoint_temperature_maximum'}
HEATING_LIMITS = set(ABSOLUTE_LIMITS.values()) | {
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
TRANSFORMED = {'evse.ac.current'} | set(QUANTITIES) | set(CODES) | set(BOOLEANS) | set(OPERATIONS)
# The rows whose target names a member of a list entry or of a struct.
FIELDS = {'thermal.mode.dhw_supported': 'SupportedModes.Mode',
          'thermal.energy.electrical_consumed': 'PeriodicEnergyImported.Energy',
          'energy.esa.adjustment_cause': 'PowerAdjustmentCapability.Cause'} | {
              ident: 'PowerAdjustmentCapability.PowerAdjustCapability.' + field
              for ident, field in RANGE_FIELDS.items()}
CITED_REASON = 'matter.cited_conversion.v1'

# Mandatory attributes of the four device types, literal from the conformance of
# the device types and of the features this target sets. Each entry is the
# serving device type, the cluster and the attribute.
IDENTIFY = [(0x0003, 0x0000), (0x0003, 0x0001), (0x0003, 0xFFFC), (0x0003, 0xFFFD)]
GLOBALS = [0xFFFC, 0xFFFD]
MANDATORY = {
    'Thermostat': (0x0301, 7, [(0x0301, c, a) for c, a in IDENTIFY + [
        (0x0004, a) for a in [0x0000] + GLOBALS] + [
        (0x0201, a) for a in [0x0000, 0x0011, 0x0012, 0x001B, 0x001C] + GLOBALS]]),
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
        (0x050D, 0x0098, a) for a in [0x0000, 0x0001, 0x0002, 0x0003, 0x0004, 0x0005, 0x0007] + GLOBALS]),
}
# Features the Heat Pump device type requires of its parts, by cluster and feature bit.
REQUIRED_FEATURES = {0x002F: 0, 0x0090: 1, 0x0098: 0}
# Endpoints of each device type: device type, revision, server clusters and parts.
# The server clusters are those of the attributes above, with Descriptor.
ENDPOINTS = {
    'Thermostat': [(0x0301, 7, [0x0003, 0x0004, 0x001D, 0x0201], [])],
    'Water Heater': [(0x050F, 1, [0x001D, 0x0094, 0x009E, 0x0201], [])],
    'Pump': [(0x0303, 4, [0x0003, 0x0006, 0x001D, 0x0200], [])],
    'Heat Pump': [(0x0309, 1, [0x001D], [0x0011, 0x0510, 0x050D]),
                  (0x0011, 1, [0x001D, 0x002F], []),
                  (0x0510, 1, [0x001D, 0x0090, 0x0091, 0x009C], []),
                  (0x050D, 3, [0x001D, 0x0098], [])],
}
# Mandatory Descriptor attributes, and the global lists of every cluster.
DESCRIPTOR = {0x0000: 'DeviceTypeList', 0x0001: 'ServerList', 0x0002: 'ClientList',
              0x0003: 'PartsList', 0xFFFC: 'FeatureMap', 0xFFFD: 'ClusterRevision'}
GLOBAL_LISTS = {0xFFF8: 'GeneratedCommandList', 0xFFF9: 'AcceptedCommandList',
                0xFFFB: 'AttributeList'}
# Clauses of Matter 1.6.1, literal from the published specifications. Every protocol
# declaration names the specification, its version, the clause and the clause title.
SOURCE = re.compile(r'Matter 1\.6\.1, (?:(?:Core|Application Cluster|Device Library) Specification'
                    r'|Standard Namespaces), \d+(?:\.\d+)* [A-Z]\w.*')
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
    0x009C: ('Power Topology', CORE, '11.8.3', '11.8.1', '11.8.4', '11.8.5', None),
    0x009E: ('Water Heater Mode', APP, '9.6.3', '9.6.1', '9.6.4', '9.6.6', '1.10.7'),
    0x0200: ('Pump Configuration and Control', APP, '4.2.3', '4.2.1', '4.2.4', '4.2.7', None),
    0x0201: ('Thermostat', APP, '4.3.3', '4.3.1', '4.3.4', '4.3.11', '4.3.12'),
}
# device type: name, classification, revision and conformance clauses.
REQUIREMENTS = 'Cluster Requirements'
DEVICE_CLAUSES = {
    0x0011: ('Power Source', '2.2.2', '2.2.1', ['2.2.3 ' + REQUIREMENTS]),
    0x0301: ('Thermostat', '9.1.2', '9.1.1', ['9.1.5 ' + REQUIREMENTS]),
    0x0303: ('Pump', '5.5.2', '5.5.1', ['5.5.5 ' + REQUIREMENTS]),
    0x0309: ('Heat Pump', '14.5.3', '14.5.2', [
        '14.5.5 ' + REQUIREMENTS, '14.5.6 Device Type Requirements',
        '14.5.6.1 Cluster Requirements on Component Device Types',
        '14.5.6.2 Element Requirements on Component Device Types']),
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
                        31: '32 EndpointList'}),
    0x0090: ('2.13.6', {0: '1 PowerMode', 1: '2 NumberOfMeasurementTypes', 2: '3 Accuracy',
                        4: '5 Voltage', 5: '6 ActiveCurrent', 8: '9 ActivePower'}),
    0x0091: ('2.12.6', {0: '1 Accuracy', 3: '4 PeriodicEnergyImported'}),
    0x0094: ('9.5.7', {0: '1 HeaterTypes', 1: '2 HeatDemand', 5: '6 BoostState'}),
    0x0098: ('9.2.8', {0: '1 ESAType', 1: '2 ESACanGenerate', 2: '3 ESAState', 3: '4 AbsMinPower',
                       4: '5 AbsMaxPower', 5: '6 PowerAdjustmentCapability', 7: '8 OptOutState'}),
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
                        24: '18 MaxCoolSetpointLimit', 27: '21 ControlSequenceOfOperation',
                        28: '22 SystemMode'}),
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


def attribute_clause(cluster, attribute):
    require(attribute in ATTRIBUTE_CLAUSES.get(cluster, ('', {}))[1], 'an attribute with a clause')
    base, attributes = ATTRIBUTE_CLAUSES[cluster]
    return '%s%s.%s Attribute' % (CLUSTERS[cluster][1], base, attributes[attribute])


def feature_clause(cluster):
    _, specification, _, _, features, _, _ = CLUSTERS[cluster]
    # A cluster without a Features clause has the feature map the Core Specification gives it.
    return specification + features + ' Features' if features else CORE + '7.13.2 FeatureMap Attribute'


def expected_evidence():
    clusters = []
    for ident, (name, spec, cluster, revision, _, attributes, commands) in CLUSTERS.items():
        entry = {'cluster_id': ident, 'name': name, 'identifier': spec + cluster + ' Cluster ID',
                 'revision': spec + revision + ' Revision History',
                 'features': feature_clause(ident), 'attributes': [spec + attributes + ' Attributes']}
        if ident == 0x009E:
            entry['attributes'].append(APP + '1.10.6 Attributes')
        if commands:
            entry['commands'] = spec + commands + ' Commands'
        clusters.append(entry)
    pump = sorted((spec[2], spec[4:]) for spec in QUANTITIES.values() if spec[1] == 0x0200)
    return {
        'device_types': [{'device_type_id': ident, 'name': name,
                          'identifier': LIBRARY + clause + ' Classification',
                          'revision': LIBRARY + revision + ' Revision History',
                          'conformance': [LIBRARY + title for title in conformance]}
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
    'MinSetpointDeadBand': 'thermal.limit.minimum_setpoint_deadband',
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
    return UNMAPPED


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
            require(cites_conversion(row),
                    'transformed row cites device type, cluster, element, factor, offset, rounding and bounds')
            if row['ref'] == POSITIVE_REF:
                require(row['kind'] == 'fact' and row['disposition'] == 'transformed'
                        and row['reason'] == POSITIVE_REASON, 'positive identity')
            continue
        outcome, reason = rule(element, kind)[:2]
        require(row['disposition'] == outcome and row['reason'] == reason and
                'target' not in row, 'no target payload or inferred mapping')
        construct = TOPOLOGY_CONSTRUCT if outcome == 'withheld' else None
        require(row.get('target_construct') == construct, 'target construct')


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


PILOT_UNSOURCED = [
    ('Power Topology', 156, 'FeatureMap', 65532),
    ('Electrical Power Measurement', 144, 'FeatureMap', 65532),
    ('Electrical Power Measurement', 144, 'PowerMode', 0),
    ('Electrical Power Measurement', 144, 'NumberOfMeasurementTypes', 1),
    ('Electrical Power Measurement', 144, 'Accuracy.MinMeasuredValue', 2),
    ('Electrical Power Measurement', 144, 'Accuracy.MaxMeasuredValue', 2),
    ('Electrical Power Measurement', 144, 'Accuracy.AccuracyRanges.RangeMin', 2),
    ('Electrical Power Measurement', 144, 'Accuracy.AccuracyRanges.RangeMax', 2),
    ('Electrical Power Measurement', 144, 'Accuracy.MeasurementType', 2),
    ('Electrical Power Measurement', 144, 'Accuracy.Measured', 2),
    ('Electrical Power Measurement', 144, 'ActivePower', 8),
]


def check_pilot(d):
    pilot = d['electrical_sensor_pilot']
    require(set(pilot) == {'device_type_id', 'declared_values', 'unsourced'}, 'pilot members')
    require(pilot['device_type_id'] == 1296, 'pilot device type')
    require(pilot['declared_values'] == [], 'no declared value without a recorded sentence')
    entries = pilot['unsourced']
    require([(e['cluster'], e['cluster_id'], e['attribute'], e['attribute_id'])
             for e in entries] == PILOT_UNSOURCED, 'unsourced values')
    for entry in entries:
        require(set(entry) == {'cluster', 'cluster_id', 'attribute', 'attribute_id',
                               'status', 'reason'}, 'unsourced entry members')
        require(entry['status'] == 'unsourced', 'unsourced status')
        require(isinstance(entry['reason'], str) and entry['reason'] != '', 'reason')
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
            ['command: %s %s Command' % (COMMAND_CLAUSES[r['command']], r['command'])
             for r in row['target']['value'].get('routes', []) if r['kind'] == 'command'],
            'each command cites its clause')
    return row['target'], row['target']['value']


def mapped_facts(d):
    # The EVSE pilot row has a sensor of its own and is no source of a heat pump attribute.
    return [(i, row) for i, row in enumerate(d['rows']) if row['disposition'] == 'transformed'
            and row['kind'] == 'fact' and row['ref'] != POSITIVE_REF]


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
        require((emission['absent'] == 'declared_value') is (ident in ABSOLUTE_LIMITS.values()),
                'a declared value stands in for an absolute heating limit')
        require(emission.get('must_admit') == (
            'OccupiedHeatingSetpoint' if ident in HEATING_LIMITS else None),
                'a limit that would exclude the setpoint is not reported')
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
    require(found == set(OPERATIONS), 'exact set of transformed operations')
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
        gate = 'Cooling' if argument in COOLING_FACTS else None
        require(all(r.get('only_with_feature') == gate for r in value['routes']),
                'each cooling route needs the Cooling feature')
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
    for entry in sources['device_types']:
        require(entry['endpoints'] == [
            {'device_type_list': [{'DeviceType': device, 'Revision': revision}],
             'server_list': servers, 'client_list': [], 'parts_list': parts}
            for device, revision, servers, parts in ENDPOINTS[entry['name']]], 'endpoints')
        used = {(device, cluster) for device, cluster, _ in MANDATORY[entry['name']][2]
                if cluster != 0x001D}
        listed = {(e[0], c) for e in ENDPOINTS[entry['name']] for c in e[2] if c != 0x001D}
        require(used == listed, 'every cluster with a mandatory attribute is a server')


def check_declared_source(value):
    # The first source defines the attribute; every source names version, clause and title.
    sources, cluster = value.get('source', []), value['cluster_id']
    require(bool(sources) and all(SOURCE.fullmatch(source) for source in sources),
            'a protocol declaration names specification, version and clause')
    if 'field' in value and value['field'] in FIELD_CLAUSES:
        first = APP + FIELD_CLAUSES[value['field']]
    elif value['attribute_id'] == 0xFFFC:
        first = feature_clause(cluster)
    elif value['attribute_id'] == 0xFFFD:
        first = CLUSTERS[cluster][1] + CLUSTERS[cluster][3] + ' Revision History'
    else:
        first = attribute_clause(cluster, value['attribute_id'])
    require(sources[0] == first, 'the clause of the declared attribute')


def check_device_types(d):
    sources = d['device_type_sources']
    require(set(sources) == {'evidence', 'composition', 'device_types'}, 'device type members')
    require(sources['evidence'] == expected_evidence(), 'specification, version and clause')
    require([(e['name'], e['device_type_id'], e['revision']) for e in sources['device_types']] ==
            [(name, spec[0], spec[1]) for name, spec in MANDATORY.items()], 'four device types')
    mapped = {target_ids(row['target']) for _, row in mapped_facts(d)}
    for entry in sources['device_types']:
        declared = {}
        for value in entry['declared_values']:
            require(value['basis'] in ('clause', 'design') and value['declared'].endswith('.'),
                    'a declared value carries its sentence')
            require(len({'value', 'values', 'cases', 'bits'} & set(value)) == 1, 'one declared value')
            key = target_ids(value)
            check_declared_source(value)
            require((key, value.get('field')) not in declared, 'one declaration per value')
            declared[key, value.get('field')] = value
            # Such a value stands only where the named fact of the same attribute does not.
            require(value.get('only_without') == ABSOLUTE_LIMITS.get(key), 'the fact it stands in for')
        require({key for key in ABSOLUTE_LIMITS if key[0] == entry['device_type_id']} <=
                {key for key, _ in declared}, 'no default range of the cluster')
        whole = {key for key, field in declared if field is None and key not in ABSOLUTE_LIMITS}
        require(not whole & mapped, 'an attribute has one source')
        for key in MANDATORY[entry['name']][2]:
            require(key in mapped or key in whole, 'mandatory attribute without a source')


CHECKS = [check_model, check_roster, check_dispositions, check_relations,
          check_source, check_target, check_phase, check_conversion,
          check_guards, check_loss, check_pilot, check_transformed_facts,
          check_transformed_operations, check_device_types, check_composition,
          check_required_qualifiers, check_pump_features, check_control_sequence_writes,
          check_shared_hot_water_mode, check_power_adjustment, check_required_features]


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
            if kind != 'event':
                continue
            seen += 1
            row = rows[(element['ref']['id'], 'event')]
            self.assertEqual(row['disposition'], 'unknown')
            self.assertEqual(row['reason'], 'matter.unmapped.v1')
            self.assertNotIn('target', row)
        self.assertGreater(seen, 0)

    def test_pilot_accuracy_rows_stay_unknown_without_a_target(self):
        # Expectations are literal ids from the Matter field list: no cited
        # one-target conversion exists for a field of the Accuracy struct.
        rows = {r['ref']['id']: r for r in self.document['rows']}
        for ident in ('pv.accuracy.measured', 'pv.accuracy.ratio_maximum',
                      'infrastructure.accuracy.measured',
                      'infrastructure.accuracy.ratio_maximum',
                      'evse.ac.active_power'):
            with self.subTest(ident=ident):
                row = rows[ident]
                self.assertEqual(row['disposition'], 'unknown')
                self.assertEqual(row['reason'], 'matter.unmapped.v1')
                self.assertNotIn('target', row)
        transformed = [r['ref']['id'] for r in self.document['rows']
                       if r['disposition'] in ('exact', 'transformed')]
        self.assertEqual(set(transformed), TRANSFORMED)

    def test_pilot_unsourced_values_are_named(self):
        pilot = self.document['electrical_sensor_pilot']
        self.assertEqual(pilot['declared_values'], [])
        named = {(e['cluster_id'], e['attribute']) for e in pilot['unsourced']}
        for key in [(156, 'FeatureMap'), (144, 'FeatureMap'), (144, 'PowerMode'),
                    (144, 'NumberOfMeasurementTypes')]:
            with self.subTest(value=key):
                self.assertIn(key, named)

    def test_pilot_unsourced_entry_field_mutants(self):
        # Each field of an entry is varied alone; the production mutation it
        # catches is the same field changed in the descriptor.
        # cluster: a value moved to the other cluster; cluster_id: a wrong id;
        # attribute: a renamed value; attribute_id: a wrong id; status: a
        # value called sourced; reason: an erased reason.
        for i, _ in enumerate(PILOT_UNSOURCED):
            for field, value in [('cluster', 'Other'), ('cluster_id', 1),
                                 ('attribute', 'Other'), ('attribute_id', 9999),
                                 ('status', 'declared'), ('reason', '')]:
                with self.subTest(entry=i, field=field):
                    self.reject(check_pilot,
                                ('electrical_sensor_pilot', 'unsourced', i, field), value)

    def test_pilot_declared_value_and_dropped_entry_mutants(self):
        self.reject(check_pilot, ('electrical_sensor_pilot', 'declared_values'),
                    [{'attribute': 'PowerMode', 'value': 0}])
        self.reject(check_pilot, ('electrical_sensor_pilot', 'unsourced'),
                    self.document['electrical_sensor_pilot']['unsourced'][1:])
        self.reject(check_pilot, ('electrical_sensor_pilot', 'device_type_id'), 1295)

    def test_pv_measured_range_and_accuracy_range_rows_are_unknown(self):
        """One unknown row per added element, each with its own subtests.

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
                self.assertEqual(row['disposition'], 'unknown')
                self.assertEqual(row['reason'], 'matter.unmapped.v1')
                self.assertNotIn('target', row)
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
        ref version, kind, disposition, reason, the target member, the loss source item, the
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
            (row['disposition'] == 'unknown', 'disposition'),
            (row['reason'] == 'matter.unmapped.v1', 'reason'),
            ('target' not in row, 'target member'),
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

    def test_storage_evse_and_meter_accuracy_rows_are_unknown(self):
        """One unknown row per added element; expectations are literal, never read from the catalog."""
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
        target member: adding one is reported.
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
            'disposition': (('disposition',), 'transformed'),
            'reason': (('reason',), 'matter.service_not_requested_item.v1'),
            'target member': (('target',), {'device_type_id': 1296}),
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
               'id': 'evse.ac.voltage', 'version': '1.0.0'}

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


class Matter161DeviceTypeSourceTests(unittest.TestCase):
    """Sources of Thermostat, Water Heater, Pump and Heat Pump."""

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

    def test_mandatory_attributes_have_a_transformed_or_declared_source(self):
        check_device_types(self.document)
        facts = {target_ids(row['target']): i for i, row in mapped_facts(self.document)}
        for position, entry in enumerate(self.document['device_type_sources']['device_types']):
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
        names = {1: 'Heating', 2: 'Cooling'}
        read = self.document['rows'][self.index('thermal.mode.zone')]['target']['value']['conversion']
        for feature, sequence in zip(cases['FeatureMap'], cases['ControlSequenceOfOperation']):
            with self.subTest(feature=names[feature]):
                # The only mapped mode is the heating mode, so Cooling has no code at all.
                active = set(read['codes'].values()) if feature == 1 else set()
                write = self.document['rows'][self.index('thermal.operation.set_zone_mode')][
                    'target']['value']['conversion']
                self.assertEqual({int(code) for code, name in write['code_features'].items()
                                  if name == names[feature]}, active)
                self.assertEqual(sequence, {1: 2, 2: 0}[feature])

    def test_writing_back_the_declared_control_sequence_requests_nothing(self):
        check_control_sequence_writes(self.document)
        ident = 'thermal.operation.set_control_sequence'
        position = self.index(ident)
        row = self.document['rows'][position]
        self.assertEqual((row['disposition'], row['reason']), UNMAPPED[:2])
        self.assertNotIn('target', row)
        # A zone configured for cooling and heating reads HeatingOnly and writes it back.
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
        section = page.split('## Thermostat, Water Heater, Pump and Heat Pump\n')[1].split('\n## ')[0]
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
        devices = self.document['device_type_sources']['device_types']
        for i, entry in enumerate(devices):
            for j, value in enumerate(entry['declared_values']):
                path = ('device_type_sources', 'device_types', i, 'declared_values', j, 'source')
                with self.subTest(device=entry['name'], attribute=value['attribute']):
                    self.refuse(check_device_types, path)
                    first = value['source'][0]
                    # No version, no clause number, no clause title, another specification.
                    for broken in [first.replace(' 1.6.1', ''), re.sub(r', \d[\d.]* ', ', ', first),
                                   first[:first.rindex(', ')], 'go-fabric']:
                        self.refuse(check_device_types, path + (0,), broken)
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

    def test_no_request_reaches_a_cooling_operation_without_the_cooling_feature(self):
        def reached(features, matches):
            return {ident for ident in OPERATIONS if OPERATIONS[ident][0] == 0x0301
                    for route in self.document['rows'][self.index(ident)]['target']['value']['routes']
                    if matches(ident, route) and
                    route.get('only_with_feature', 'Heating') in features}

        def both(_, route):
            return 2 in route.get('mode_values', [])

        def cooling_write(ident, route):
            return route['kind'] == 'attribute_write' and OPERATIONS[ident][2] in (0x11, 0x17, 0x18)
        # SetpointRaiseLower with mode Both on a heating-only endpoint with both setpoints.
        heating = {'thermal.operation.set_occupied_heating', 'thermal.operation.set_temperature'}
        self.assertEqual(reached({'Heating'}, both), heating)
        self.assertEqual(reached({'Heating'}, cooling_write), set())
        cooling = {ident for ident, spec in OPERATIONS.items() if spec[3] in COOLING_FACTS}
        self.assertEqual(reached({'Heating', 'Cooling'}, both),
                         heating | {'thermal.operation.set_occupied_cooling'})
        self.assertEqual(reached({'Heating', 'Cooling'}, cooling_write), cooling)
        for ident in cooling:
            routes = ('rows', self.index(ident), 'target', 'value', 'routes')
            for i, _ in enumerate(self.document['rows'][routes[1]]['target']['value']['routes']):
                with self.subTest(operation=ident, route=i):
                    self.refuse(check_transformed_operations, routes + (i, 'only_with_feature'))
                    self.refuse(check_transformed_operations,
                                routes + (i, 'only_with_feature'), 'Heating')

    def test_cooling_is_not_counted_as_mapped(self):
        facts = (set(QUANTITIES) | set(CODES) | set(BOOLEANS)) - COOLING_FACTS
        operations = [spec for spec in OPERATIONS.values() if spec[3] not in COOLING_FACTS]
        for name in ['api/v1/targets/matter-1.6.1-v1.md', 'CHANGELOG.md']:
            text = ' '.join((ROOT / name).read_text().split())
            with self.subTest(page=name):
                self.assertIn('Cooling is not exposed by this target yet', text)
                self.assertRegex(text, r'\b%d facts and %d operations (of this section )?are mapped'
                                 % (len(facts), len(operations)))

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
            for j, _ in enumerate(entry['endpoints']):
                path = ('device_type_sources', 'device_types', i, 'endpoints', j)
                for member in ['device_type_list', 'server_list', 'parts_list']:
                    with self.subTest(device=entry['name'], endpoint=j, member=member):
                        self.refuse(check_composition, path + (member,), [0x0016])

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
                self.refuse(check_loss, row + (0, 'source_items'), ['evse.ac.voltage'])

    def test_cooling_is_declared_only_with_a_cooling_element(self):
        values = {(v['cluster'], v['attribute']): v for v in
                  self.document['device_type_sources']['device_types'][0]['declared_values']}
        features = values['Thermostat', 'FeatureMap']['cases']
        sequence = values['Thermostat', 'ControlSequenceOfOperation']['cases']
        # One mode cannot tell Heat from Cool, so a zone with both kinds has Heating alone.
        self.assertEqual([c['value'] for c in features], [1, 2, 1])
        self.assertEqual([c['value'] for c in sequence], [2, 0, 2])
        self.assertEqual([c['when'] for c in features], [c['when'] for c in sequence])
        self.assertIn('no thermal.setpoint.occupied_cooling', features[0]['when'])
        for case in features[1:]:
            self.assertIn('publishes', case['when'])
            self.assertNotIn('no thermal.setpoint.occupied_cooling', case['when'])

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

    def test_setpoint_limit_mutants(self):
        for (device, _, attribute), ident in ABSOLUTE_LIMITS.items():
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
        for ident in HEATING_LIMITS:
            emission = ('rows', self.index(ident), 'target', 'value', 'emission')
            with self.subTest(setpoint_of=ident):
                self.refuse(check_transformed_facts, emission + ('must_admit',))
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
                (zone, 'comfort', 3, 'refused')]:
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
        self.assertEqual(set(re.findall(r'`([a-z_.]+)`', sentence)), set(FIELDS))
        self.assertIn('Seven rows use `field`:', page)

    def test_hot_water_modes_have_one_label_and_tag_list_each(self):
        values = {v.get('field'): v for v in
                  self.document['device_type_sources']['device_types'][1]['declared_values']}
        symbols = {'thermal.mode.dhw_supported.' + s for s in DHW_MODES}
        self.assertEqual(set(values['SupportedModes.Label']['values']), symbols)
        self.assertEqual(values['SupportedModes.ModeTags']['values'], {
            'thermal.mode.dhw_supported.off': [0x4000],
            'thermal.mode.dhw_supported.auto': [0, 0x4002],
            'thermal.mode.dhw_supported.eco': [4],
            'thermal.mode.dhw_supported.manual': [0x4001],
            'thermal.mode.dhw_supported.on': [0x4001],
            'thermal.mode.dhw_supported.timed': [0x4002],
            'thermal.mode.dhw_supported.vacation': [5]})

    def hot_water_entries(self, reported):
        """SupportedModes of a circuit that reports these symbols: number, label and tags."""
        values = {v.get('field'): v['values'] for v in self.document['device_type_sources'][
            'device_types'][1]['declared_values'] if 'values' in v}
        codes = self.value_of('thermal.mode.dhw_supported')['conversion']['codes']
        entries = {(codes[ident], values['SupportedModes.Label'][ident],
                    frozenset(values['SupportedModes.ModeTags'][ident]))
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
        for entry in self.document['device_type_sources']['device_types']:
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
        self.assertIn('does not deliver', self.text)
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

    def test_measurement_type_count_is_a_separate_unsourced_endpoint_requirement(self):
        _, _, pilot = self.text.partition('## Electrical Sensor pilot:')
        pilot = pilot.split('\n## ', 1)[0]
        _, _, count = pilot.partition('- `NumberOfMeasurementTypes`')
        count = ' '.join(count.split('\n- ', 1)[0].split())
        self.assertIn('a separate mandatory `uint8` count of measurement types', count)
        self.assertIn('no catalog count and no recorded design sentence', count)
        self.assertIn('gives no evidence of any measured flag', count)

    def test_unsourced_values_and_shape_are_stated(self):
        for text in ['electrical_sensor_pilot', 'declared_values', '`unsourced`',
                     'Power Topology `FeatureMap`',
                     'Electrical Power Measurement `FeatureMap`', '`PowerMode`',
                     '`NumberOfMeasurementTypes`', '`MinMeasuredValue`',
                     '`MaxMeasuredValue`', '`RangeMin`', '`RangeMax`',
                     '`ActivePower`', 'ActivePower` is null for the pilot',
                     '`field`', '`declared`', 'native_convention']:
            with self.subTest(text=text):
                self.assertIn(text, self.text)

    def test_no_false_unresolved_subject_schema_cause(self):
        self.assertNotIn('unresolved subject', self.text)
        self.assertNotIn('qualifier dimension only', self.text)

    def test_internal_table_names_are_not_cited_as_source(self):
        self.assertNotIn('PE03', self.text)
        self.assertNotIn('PE10', self.text)
        self.assertIn('The ratio association remains unverified as a complete target projection.',
                      self.text)

    def test_page_does_not_treat_unqualified_as_a_payload_guard(self):
        self.assertNotIn('unqualified', self.text)
        self.assertNotIn('SS01', self.text)
        contract = (ROOT / 'api/v1/driver-contract.md').read_text()
        self.assertEqual(contract.count('SS01'), 1)
        self.assertIn('SS01 removes\n  that northbound effect', contract)


if __name__ == '__main__':
    unittest.main()
