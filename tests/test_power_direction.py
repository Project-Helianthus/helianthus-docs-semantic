#!/usr/bin/env python3
"""Check the direction vectors against the catalog and the two targets (graph EN-4)."""
import copy
import json
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
UNSTATED = 'quality.reason.direction_unstated'
# Literal expectations of EN-4: device kind -> (element, positive flow, negative flow).
GRID = ('into_premises', 'into_public_grid')
INVERTER = ('out_of_inverter', 'into_inverter')
BATTERY = ('charging', 'discharging')
CHARGER = ('into_vehicle', 'from_vehicle')
DEVICES = {
    'grid_connection': ('infrastructure.power.pcc',) + GRID,
    'grid_phase': ('infrastructure.ac.active_power',) + GRID,
    'inverter': ('pv.ac.aggregate_active_power',) + INVERTER,
    'inverter_phase': ('pv.ac.active_power',) + INVERTER,
    'photovoltaic_system': ('pv.system.active_power',) + INVERTER,
    'battery': ('storage.interface.ac_power',) + BATTERY,
    'battery_pack': ('storage.pack.power',) + BATTERY,
    'charger': ('evse.ac.total_active_power',) + CHARGER,
    'charger_phase': ('evse.ac.active_power',) + CHARGER,
    'vehicle': ('evse.vehicle.ac_power',) + CHARGER,
}
# The four kinds of device that must give a non-null Matter ActivePower.
MATTER_DEVICES = {'grid_connection', 'grid_phase', 'inverter', 'battery', 'battery_pack',
                  'charger', 'charger_phase'}


def load(path):
    return json.loads((ROOT / path).read_text(encoding='utf-8'))


VECTORS = load('api/v1/direction-acceptance-vectors.json')
CATALOG = {e['ref']['id']: e for e in load('api/v1/element-catalog-v1.json')['elements']}
MATTER = {r['ref']['id']: r for r in load('api/v1/targets/matter-1.6.1-v1.json')['rows']}
EEBUS = {r['ref']['id']: r for r in load('api/v1/targets/eebus-spine-1.3.0-v1.json')['rows']}


def require(condition, label):
    if not condition:
        raise ValueError(label)


def convert(device, source):
    """The driver keeps or negates the source value; an unstated direction keeps it with a reason."""
    value = int(source['value'])
    stated = source['positive_flow']
    if stated is None:
        return value, [UNSTATED]
    require(stated in (device['positive_flow'], device['negative_flow']), 'source flow')
    return (value if stated == device['positive_flow'] else -value), []


def check(document):
    require(document['unstated_reason'] == UNSTATED, 'reason')
    devices = {d['device']: d for d in document['devices']}
    require(len(devices) == len(document['devices']), 'one record for each device')
    require({n: (d['element'], d['positive_flow'], d['negative_flow']) for n, d in devices.items()}
            == DEVICES, 'device kinds, elements and flows')
    for device in devices.values():
        attributes = CATALOG[device['element']]['attributes']
        require(attributes['direction'] == 'signed', 'signed element')
        require(attributes['sign_reference']['id'] == device['sign_reference'], 'sign reference')
    identifiers = [v['id'] for v in document['vectors']]
    require(len(set(identifiers)) == len(identifiers), 'unique vector identifiers')
    covered = {name: set() for name in devices}
    for vector in document['vectors']:
        device = devices[vector['device']]
        expect = vector['expect']
        value, reasons = convert(device, vector['source'])
        require((expect['value'], expect['reasons']) == (str(value), reasons), 'converted value')
        if reasons:
            require(vector['flow'] is None, 'an unstated source establishes no flow')
        else:
            require(vector['flow'] == (device['positive_flow'] if value > 0 else device['negative_flow']),
                    'sign of the flow')
        covered[vector['device']].add((vector['flow'], vector['source']['positive_flow']))

        row = MATTER[device['element']]
        require((row['disposition'] == 'transformed') == ('matter_active_power' in expect), 'Matter row')
        if 'matter_active_power' in expect:
            target = row['target']
            require((target['cluster_id'], target['attribute_id']) == (0x0090, 0x0008), 'ActivePower')
            rule = target['value']['emission']['sign_rule']
            require((rule['sign_reference'], rule['unstated_reason']) ==
                    (device['sign_reference'], UNSTATED), 'Matter sign rule')
            factor = target['value']['conversion']['factor']
            require(expect['matter_active_power'] == (None if reasons else str(value * factor)),
                    'Matter value')

        direction = EEBUS[device['element']]['target']['direction']
        require(direction['sign_reference'] == device['sign_reference'], 'eeBUS sign reference')
        require(expect['eebus'] == (direction['unstated'] if reasons
                                    else direction['positive_energy_direction']), 'eeBUS direction')
    for name, device in devices.items():
        flows = (device['positive_flow'], device['negative_flow'])
        require(covered[name] == {(f, s) for f in flows for s in flows} | {(None, None)},
                'each flow under each source convention, and a source that states none')
    require({name for name, d in devices.items() if MATTER[d['element']]['disposition'] == 'transformed'}
            == MATTER_DEVICES, 'Matter ActivePower for every mapped kind of device')


class PowerDirectionTests(unittest.TestCase):
    def reject(self, mutate):
        document = copy.deepcopy(VECTORS)
        mutate(document)
        with self.assertRaises(ValueError):
            check(document)

    def test_vectors(self):
        check(VECTORS)

    def test_device_fields_are_independent(self):
        """Production mutations of each device member: the element of another direction, another
        reference, and exchanged or renamed flows."""
        for n, device in enumerate(VECTORS['devices']):
            other = 'storage.pack.power' if not device['element'].startswith('storage.') else 'pv.system.active_power'
            for member, wrong in [('device', 'other'), ('element', other),
                                  ('sign_reference', 'relation.electrical_supply'),
                                  ('positive_flow', device['negative_flow']),
                                  ('negative_flow', 'other')]:
                def mutate(d, n=n, member=member, wrong=wrong):
                    d['devices'][n][member] = wrong
                    if member == 'device':
                        for vector in d['vectors']:
                            if vector['device'] == VECTORS['devices'][n]['device']:
                                vector['device'] = wrong
                with self.subTest(device=device['device'], member=member):
                    self.reject(mutate)

    def test_vector_fields_are_independent(self):
        """Production mutations of each vector member: a value kept where it is negated, a dropped
        or invented reason, a value emitted for an unstated direction, and a missing case."""
        for n, vector in enumerate(VECTORS['vectors']):
            unstated = vector['source']['positive_flow'] is None
            wrong = {
                ('id',): VECTORS['vectors'][n - 1]['id'],
                ('device',): VECTORS['vectors'][(n + 5) % len(VECTORS['vectors'])]['device'],
                ('flow',): 'other',
                ('source', 'positive_flow'): 'other',
                ('source', 'value'): str(-int(vector['source']['value'])),
                ('expect', 'value'): str(-int(vector['expect']['value'])),
                ('expect', 'reasons'): [] if unstated else [UNSTATED],
                ('expect', 'eebus'): 'consume' if unstated else 'not_emitted',
            }
            if 'matter_active_power' in vector['expect']:
                wrong[('expect', 'matter_active_power')] = '0'
            for path, value in wrong.items():
                def mutate(d, n=n, path=path, value=value):
                    target = d['vectors'][n]
                    for member in path[:-1]:
                        target = target[member]
                    target[path[-1]] = value
                with self.subTest(vector=vector['id'], member=path):
                    self.reject(mutate)
            with self.subTest(vector=vector['id'], member='absent'):
                self.reject(lambda d, n=n: d['vectors'].pop(n))

    def test_no_element_keeps_a_source_convention(self):
        for ident, entry in CATALOG.items():
            with self.subTest(ident=ident):
                self.assertNotEqual(entry['attributes'].get('sign_reference'), 'native_convention')


if __name__ == '__main__':
    unittest.main()
