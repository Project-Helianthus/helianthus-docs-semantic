"""The entered and left events of the catalog, their trigger symbols and their vectors."""

import copy
import importlib.util
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import event_transition_vectors as transitions  # noqa: E402
import validate_element_catalog_v1 as catalog_rules  # noqa: E402

CHARGE = ['plugged_in_charging', 'plugged_in_discharging']
# event: service, trigger, condition, symbols, payload, origin
EVENTS = {
    'evse.event.ev_connected': (
        'evse.service.connector', 'evse.status.connection', 'entered', ['connected'],
        ['evse.session.identifier'], 'emitted'),
    'evse.event.ev_not_detected': (
        'evse.service.connector', 'evse.status.connection', 'entered', ['disconnected'],
        ['evse.energy.session', 'evse.session.duration', 'evse.session.identifier'], 'emitted'),
    'evse.event.energy_transfer_started': (
        'evse.service.connector', 'evse.status.state', 'entered', CHARGE,
        ['evse.limit.allocated_current', 'evse.session.identifier'], 'emitted'),
    'evse.event.energy_transfer_stopped': (
        'evse.service.connector', 'evse.status.state', 'left', CHARGE,
        ['evse.energy.session', 'evse.session.identifier'], 'emitted'),
    'energy.event.power_adjust_start': (
        'energy.service.subject', 'energy.esa.state', 'entered', ['power_adjust_active'], [], 'emitted'),
    'energy.event.power_adjust_end': (
        'energy.service.subject', 'energy.esa.state', 'left', ['power_adjust_active'],
        ['energy.esa.adjustment_end_cause'], 'emitted'),
    'energy.event.paused': (
        'energy.service.subject', 'energy.esa.state', 'entered', ['paused'], [], 'emitted'),
    'energy.event.resumed': (
        'energy.service.subject', 'energy.esa.state', 'left', ['paused'],
        ['energy.esa.adjustment_end_cause'], 'emitted'),
    'energy.event.heartbeat_lost': (
        'energy.service.subject', 'energy.heartbeat.status', 'entered', ['timeout'], [], 'derived'),
    'energy.event.failsafe_entered': (
        'energy.service.subject', 'energy.limit.state', 'entered', ['failsafe'], [], 'derived'),
    'thermal.event.dhw_boost_started': (
        'thermal.service.dhw', 'thermal.dhw.boost_state', 'entered', ['active'],
        ['thermal.dhw.boost_duration', 'thermal.dhw.boost_temporary_setpoint'], 'emitted'),
    'thermal.event.dhw_boost_ended': (
        'thermal.service.dhw', 'thermal.dhw.boost_state', 'left', ['active'], [], 'emitted'),
}
TRIGGER_SYMBOLS = {
    'evse.status.connection': ['connected', 'disconnected'],
    'evse.status.state': ['fault', 'not_plugged_in', 'plugged_in_charging', 'plugged_in_demand',
                          'plugged_in_discharging', 'plugged_in_no_demand', 'session_ending'],
    'energy.esa.state': ['fault', 'offline', 'online', 'paused', 'power_adjust_active'],
    'energy.heartbeat.status': ['ok', 'timeout', 'unknown'],
    'energy.limit.state': ['failsafe', 'init', 'limited', 'unlimited_autonomous', 'unlimited_controlled'],
    'thermal.dhw.boost_state': ['active', 'inactive'],
}
PACKS = ('evse', 'energy-management', 'thermal-hvac')


def load(path):
    return json.loads((ROOT / path).read_text(encoding='utf-8'))


def pack_validator(name):
    stem = 'validate_%s_pack_v1' % name.replace('-', '_')
    spec = importlib.util.spec_from_file_location(stem, ROOT / 'scripts' / (stem + '.py'))
    module = importlib.util.module_from_spec(spec)
    sys.modules[stem] = module
    spec.loader.exec_module(module)
    return module


def vectors(name):
    return load('api/v1/packs/%s-acceptance-vectors.json' % name)


class CatalogEvents(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = load('api/v1/element-catalog-v1.json')
        cls.entries = {entry['ref']['id']: entry for entry in cls.catalog['elements']}

    def test_twelve_events_have_the_admitted_members(self):
        for ident, expected in EVENTS.items():
            with self.subTest(event=ident):
                entry = self.entries[ident]
                attributes = entry['attributes']
                trigger = expected[1]
                self.assertEqual((
                    attributes['service']['id'], attributes['trigger']['id'], attributes['condition'],
                    attributes['symbols'], [item['id'] for item in attributes['payload']],
                    attributes['origin']),
                    (expected[0], trigger, expected[2], ['%s.%s' % (trigger, s) for s in expected[3]],
                     expected[4], expected[5]))
                self.assertEqual(entry['disposition'], 'member')
                self.assertEqual(entry['planes'], self.entries[trigger]['planes'])

    def test_each_trigger_fact_carries_its_symbols(self):
        for ident, tokens in TRIGGER_SYMBOLS.items():
            with self.subTest(fact=ident):
                self.assertEqual(self.entries[ident]['attributes']['symbols'],
                                 ['%s.%s' % (ident, token) for token in tokens])

    def test_an_event_symbol_outside_its_trigger_is_refused(self):
        for ident in EVENTS:
            with self.subTest(event=ident):
                attributes = copy.deepcopy(self.entries[ident]['attributes'])
                trigger = self.entries[attributes['trigger']['id']]
                self.assertIsNone(catalog_rules.symbol_problem(attributes, trigger))
                attributes['symbols'] = [attributes['trigger']['id'] + '.zz_not_declared']
                self.assertEqual(catalog_rules.symbol_problem(attributes, trigger),
                                 'symbols are not a subset of the trigger symbols')

    def test_the_string_relation_and_the_pump_capability(self):
        relation = self.entries['pv.relation.inverter_string']
        self.assertEqual(relation['planes'], ['physical', 'energy'])
        attributes = relation['attributes']
        self.assertEqual(
            (attributes['core_type'], attributes['from_kinds'], attributes['to_kinds'],
             attributes['cardinality'], attributes['basis_classes'],
             attributes['endpoint_dimensions']['from']['id'], attributes['endpoint_dimensions']['to']['id'],
             relation['admission']['arm']),
            ('contains', ['resource.inverter'], ['resource.pv_string'], 'one_to_many', ['gate_rule'],
             'pv.dimension.inverter', 'pv.dimension.string', 'eebus'))
        for lens in self.catalog['lenses']:
            names = [item['id'] for item in lens.get('relations', [])]
            self.assertEqual('pv.relation.inverter_string' in names, 'pv.relation.inverter_input' in names,
                             lens['id'])
        capability = self.entries['thermal.capability.read.pump']
        self.assertEqual(capability['attributes']['service']['id'], 'thermal.service.pump')
        self.assertEqual(capability['planes'], self.entries['thermal.service.pump']['planes'])

    def test_the_kernel_page_shows_the_events_of_the_definition_index(self):
        page = (ROOT / 'api/v1/kernel.md').read_text(encoding='utf-8')
        self.assertIn('Events       []DefinitionRef `json:"events,omitempty"`', page)
        self.assertNotIn('No pack in this contract declares an event', page)


class TransitionVectors(unittest.TestCase):
    def test_each_pack_has_a_raised_entered_and_left_event(self):
        for name in PACKS:
            document = vectors(name)
            definitions = document['catalog']['definitions']
            with self.subTest(pack=name):
                transitions.check_event_vectors(
                    document['event_vectors'], definitions['events'], definitions['fields'])
                conditions = {item['id']: item['condition'] for item in definitions['events']}
                self.assertEqual({conditions[v['event']] for v in document['event_vectors'] if v['raised']},
                                 {'entered', 'left'})

    def test_every_vector_member_is_checked(self):
        """id: a repeated id; event: another or an unknown event; previous and current:
        a value that changes the outcome and one that is no symbol; raised: the opposite."""
        for name in PACKS:
            document = vectors(name)
            definitions = document['catalog']['definitions']
            rows = document['event_vectors']
            for number, row in enumerate(rows):
                mutants = [('raised', not row['raised']), ('event', 'evse.event.fault'),
                           ('previous', 'zz.not_declared'), ('current', 'zz.not_declared')]
                if number:
                    mutants.append(('id', rows[0]['id']))
                if row['raised']:
                    mutants += [('previous', row['current']), ('current', row['previous'])]
                for member, wrong in mutants:
                    changed = copy.deepcopy(rows)
                    changed[number][member] = wrong
                    with self.subTest(pack=name, vector=row['id'], member=member, value=wrong):
                        with self.assertRaises(ValueError):
                            transitions.check_event_vectors(
                                changed, definitions['events'], definitions['fields'])

    def test_a_missing_condition_is_refused(self):
        for name in PACKS:
            document = vectors(name)
            definitions = document['catalog']['definitions']
            conditions = {item['id']: item['condition'] for item in definitions['events']}
            for condition in ('entered', 'left'):
                kept = [v for v in document['event_vectors'] if conditions[v['event']] != condition]
                with self.subTest(pack=name, condition=condition):
                    with self.assertRaises(ValueError):
                        transitions.check_event_vectors(kept, definitions['events'], definitions['fields'])


class PackEventDeclarations(unittest.TestCase):
    def test_each_member_of_an_added_pack_event_is_checked(self):
        """service, trigger, condition, symbols, payload and origin of each added event."""
        for name in PACKS:
            validator = pack_validator(name)
            document = vectors(name)
            events = document['catalog']['definitions']['events']
            added = [n for n, item in enumerate(events) if item['id'] in EVENTS]
            self.assertTrue(added)
            check = self.event_check(name, validator)
            check(events)
            for number in added:
                for member, wrong in (('service', 'other.service'), ('trigger', 'other.fact'),
                                      ('condition', 'changed'), ('symbols', ['other.symbol']),
                                      ('payload', ['other.fact']), ('origin', 'declared')):
                    changed = copy.deepcopy(events)
                    changed[number][member] = wrong
                    with self.subTest(event=events[number]['id'], member=member):
                        with self.assertRaises(ValueError):
                            check(changed)

    @staticmethod
    def event_check(name, validator):
        if name == 'evse':
            return lambda events: validator.check_events({'events': events})
        if name == 'thermal-hvac':
            return validator.validate_events
        return validator.check_events


if __name__ == '__main__':
    unittest.main()
