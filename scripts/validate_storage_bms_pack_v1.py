#!/usr/bin/env python3
"""Validate the exact storage/BMS v1.1 machine contract and catalog."""
from __future__ import annotations
import copy
import hashlib
import json
import re
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
VECTORS=ROOT/'api/v1/packs/storage-bms-acceptance-vectors.json'
TABLES=ROOT/'api/v1/packs/storage-bms-contract-tables.json'
DOCUMENT=ROOT/'api/v1/packs/storage-bms-v1.md'
PACK={'id':'helianthus.pack.storage','version':'1.1.0'}
COUNTS={'field_specs':106,'services':7,'capabilities':20,'relations':7,'operations':17,'effects':17,'portal_contributions':5,'events':2}
TABLE_MEMBERS={'capabilities','contract','definition_index','effects','events','field_specs','operations','portal_contributions','qualifier_dimensions','relations','services','supersession'}
RELATION_MEMBERS={'id','from','to','cardinality','order'}
DEFINITION_GROUPS={'dimensions','fields','operations','portal','qualifier_dimensions','relations'}
DOMAINS={'thermal_hvac':('helianthus.pack.thermal','accepted'),'pv_inverter':('helianthus.pack.pv','exact_head_review'),'storage_bms':('helianthus.pack.storage','accepted'),'evse':('helianthus.pack.evse','follow_on'),'infrastructure':('helianthus.pack.infrastructure','follow_on')}
PINS={'semantic_docs':'346cda9b675a03a7d1a8c886a3467eab84ce8fb2','semreg_projection':'cc9b324225e945598128eeabe977e7fa0af6dc93','can_docs':'665a5f22f78c349b5e3063bda158af250a3f44b6','canbusreg':'8c827ea26ffbad8b50aba2c6ae89028622ba4343','rs485_docs':'c9d37b7f7cd5ebc6c4125565648a7deb094aaa7a','modbusreg':'f1e593995576fdfbbc64fd879b47abff8bd2cc0e','eebus_ledger':'81cd647c834e88c88a3c82ef9fbc5a0194f6b0f1','matter_draft':'29b4768a513cf566011ab8cd60df1bc495204953'}
LOSS={'native_enum_bitfield','precision_range','cell_module_topology','signed_direction','aggregation_reference','counter_reset_wrap','unavailable_fields','conflicting_sources','vendor_extensions','unsupported_operations'}
LIFECYCLE={'source_epoch','driver_generation','semantic_revision','capability_qualification','activation','generation_fencing','partial_updates','stale_unknown_evidence','last_known_good_retention'}
OUTCOMES=['rejected','failed_no_contact','acknowledged_unverified','applied','no_effect','conflict','indeterminate']
TABLE_SHA256='b62b56c087d70f1f40775a0e18b42f2e3a591eb390201e2a9b52cc395ad19239'
MEASUREMENT_QUALIFIER='storage.dimension.measurement_type'
MEASUREMENT_SYMBOLS=['active_current','active_power','apparent_current','apparent_energy','apparent_power','electrical_energy','frequency','neutral_current','power_factor','reactive_current','reactive_energy','reactive_power','rms_current','rms_power','rms_voltage','unspecified','voltage']
QUALIFIER_DIMENSIONS=[{'id':MEASUREMENT_QUALIFIER,'kind':'symbol','symbols':MEASUREMENT_SYMBOLS}]
# The accuracy facts of the pack: each is on storage.dimension.pack, qualified by the measurement type, and carries no bound and no default.
ACCURACY_FIELDS={
 'storage.accuracy.measured':('boolean',None),
 'storage.accuracy.ratio_maximum':('quantity','unit.ratio'),
 'storage.accuracy.measured_minimum_active_current':('quantity','unit.ampere'),
 'storage.accuracy.measured_maximum_active_current':('quantity','unit.ampere'),
 'storage.accuracy.range_minimum_active_current':('quantity','unit.ampere'),
 'storage.accuracy.range_maximum_active_current':('quantity','unit.ampere'),
 'storage.accuracy.measured_minimum_active_power':('quantity','unit.watt'),
 'storage.accuracy.measured_maximum_active_power':('quantity','unit.watt'),
 'storage.accuracy.range_minimum_active_power':('quantity','unit.watt'),
 'storage.accuracy.range_maximum_active_power':('quantity','unit.watt'),
}
# The SI unit set of the unit rule in api/README.md (a working reading): a pack field declares no customary or prefixed unit.
CANONICAL_UNITS=frozenset({'unit.ampere','unit.ampere_hour','unit.cubic_metre_per_second','unit.hertz','unit.joule','unit.kelvin','unit.pascal','unit.ratio','unit.reciprocal_second','unit.volt','unit.volt_ampere','unit.volt_ampere_reactive','unit.watt', 'unit.second', 'unit.cubic_metre', 'unit.metre', 'unit.ohm', 'unit.radian', 'unit.one', 'unit.volt_ampere_reactive_second', 'unit.volt_ampere_second', 'unit.kilogram_per_cubic_metre', 'unit.becquerel_per_cubic_metre', 'unit.kilogram_per_joule', 'unit.watt_per_square_metre', 'unit.metre_per_joule', 'unit.currency', 'unit.currency_per_joule'})

INTERLOCK_FIELD={'id':'storage.status.interlock','kind':'symbol','dimension':'storage.dimension.interface','optional':True,'symbols':['storage.status.interlock.active','storage.status.interlock.clear']}
PRECONDITIONS=['current_generation','qualified_active_capability','exact_route','authority_admitted']
SUPERSESSION={'superseded_pack_ref':{'id':'helianthus.pack.storage','version':'1.0.0'},'operation_use':'superseded_non_implementable','reason':'required_precondition_without_source'}
PUBLICATION={'admission':['exact_source_epoch','current_driver_generation','exact_semantic_revision','qualified_active_capability'],'stale_generation':'reject','partial_publication':'supplied_valid_only_preserve_permitted_last_known_good','withdrawal':'explicit_generation_fenced','evidence':'stale_unknown_never_promote_or_authorize','tombstone':'retained_non_actionable'}

def load(): return json.loads(VECTORS.read_text())
def tables(): return json.loads(TABLES.read_text())
def exact(actual,expected,name):
 if actual!=expected: raise ValueError(name)
def canonical_digest(value): return hashlib.sha256(json.dumps(value,separators=(',',':'),ensure_ascii=True).encode()).hexdigest()
def decimal(value):
 if not isinstance(value,dict) or set(value)!={'coefficient','exponent10'} or not isinstance(value['coefficient'],str) or not re.fullmatch(r'0|-?[1-9][0-9]*',value['coefficient']) or type(value['exponent10']) is not int or not -18<=value['exponent10']<=18 or (value['coefficient']=='0' and value['exponent10']!=0) or (value['coefficient']!='0' and value['coefficient'].endswith('0')): raise ValueError('bounds must use canonical kernel Decimal')
 return int(value['coefficient'])*10**value['exponent10']

def si_bounds(field):
    """The bounds of a quantity field whose unit is in the canonical SI unit set."""
    if field['unit'] not in CANONICAL_UNITS:
        raise ValueError('field unit is outside the canonical SI unit set')
    return field['bounds']['minimum'], field['bounds']['maximum']


def check_plain_field(field):
    """Boolean and text fields carry identity, kind, dimension and optionality; an accuracy fact adds its qualifier."""
    members = {'id', 'kind', 'dimension', 'optional'} | ({'qualifiers'} if field.get('id') in ACCURACY_FIELDS else set())
    if field.get('kind') not in ('boolean', 'text') or set(field) != members:
        raise ValueError('field kind')


def check_accuracy_field(field):
    """An accuracy fact has its kind and unit, the pack dimension, the measurement-type qualifier and empty bounds."""
    kind, unit = ACCURACY_FIELDS[field['id']]
    if field.get('kind') != kind or field.get('dimension') != 'storage.dimension.pack' or field.get('qualifiers') != [MEASUREMENT_QUALIFIER]:
        raise ValueError('accuracy field')
    if kind == 'quantity' and (field.get('unit') != unit or field.get('bounds') != {'minimum': None, 'maximum': None}):
        raise ValueError('accuracy field')


def quantity_members(field):
    """The members of a quantity field record; an accuracy fact adds its qualifier."""
    return {'id','kind','unit','dimension','optional','bounds'}|({'qualifiers'} if field.get('id') in ACCURACY_FIELDS else set())


def validate_accuracy_tables(table):
    """The qualifier dimension and the accuracy facts, and only those facts, carry the measurement-type qualifier."""
    if table.get('qualifier_dimensions') != QUALIFIER_DIMENSIONS:
        raise ValueError('qualifier dimensions')
    qualified = {field['id'] for field in table['field_specs'] if 'qualifiers' in field}
    if qualified != set(ACCURACY_FIELDS):
        raise ValueError('accuracy field')
    for field in table['field_specs']:
        if field['id'] in ACCURACY_FIELDS:
            check_accuracy_field(field)


def validate_tables(table):
 if table.get('contract')!='helianthus.pack.storage.tables/v1': raise ValueError('table contract')
 for name,count in COUNTS.items():
  if len(table.get(name,[]))!=count: raise ValueError('exact counts')
 if table.get('supersession')!=SUPERSESSION: raise ValueError('supersession')
 fields=table['field_specs']
 if len({field.get('id') for field in fields})!=len(fields): raise ValueError('duplicate field')
 if fields[-1]!=INTERLOCK_FIELD: raise ValueError('interlock field')
 for field in fields:
  if field.get('optional') is not True: raise ValueError('field optionality')
  if field.get('kind')=='quantity':
   if set(field)!=quantity_members(field) or set(field.get('bounds',{}))!={'minimum','maximum'}: raise ValueError('field bounds')
   low,high=si_bounds(field)
   if low is not None: low=decimal(low)
   if high is not None: high=decimal(high)
   if low is not None and high is not None and low>high: raise ValueError('reversed bounds')
  elif field.get('kind') in ('symbol','symbols'):
   if set(field)!={'id','kind','dimension','optional','symbols'} or field['symbols']!=sorted(set(field['symbols'])): raise ValueError('field symbols')
  else: check_plain_field(field)
 index=table.get('definition_index',{}); expected={'fields':[x['id'] for x in fields],'services':[x['id'] for x in table['services']],'capabilities':[x['id'] for x in table['capabilities']],'operations':[x['id'] for x in table['operations']],'effect_rules':[x['id'] for x in table['effects']]}
 if index.get('pack')!=PACK: raise ValueError('DefinitionIndex PackRef')
 for category,ids in expected.items():
  refs=index.get(category)
  if not isinstance(refs,list) or [ref.get('id') for ref in refs]!=sorted(ids): raise ValueError('noncanonical DefinitionIndex order')
  if any(ref!={'pack':PACK,'id':identifier,'version':'1.1.0'} for ref,identifier in zip(refs,sorted(ids))): raise ValueError('DefinitionRef owner/version')
 cap=table['capabilities'][2]
 if cap!={'id':'storage.capability.read.interface','service':'storage.service.interface','field_ids':['storage.limit.charge_power','storage.limit.discharge_power','storage.status.interlock'],'operation':None,'binding':'qualified_current_semantic_evidence','order':30}: raise ValueError('qualified-current interface capability')
 portal=table['portal_contributions'][2]
 if portal!={'id':'storage.portal.read.interface','service':'storage.service.interface','capability':'storage.capability.read.interface','fields':['storage.limit.charge_power','storage.limit.discharge_power','storage.status.interlock'],'order':30}: raise ValueError('Portal interface contribution')
 effects={effect['id']:effect for effect in table['effects']}
 for operation in table['operations']:
  if operation.get('terminal_outcomes')!=OUTCOMES or operation.get('retry')!='forbidden_after_possible_side_effect_or_indeterminate': raise ValueError('kernel outcomes/no-blind-retry')
  if operation.get('preconditions')!=PRECONDITIONS: raise ValueError('generic preconditions')
  if any('interlock' in key or 'predicate' in key for key in operation): raise ValueError('operation predicate member')
  effect=effects.get(operation.get('effect'))
  if effect is None or effect.get('comparator')!='equal' or effect.get('fact_key_dimensions')!=['storage.dimension.interface']: raise ValueError('same-interface equal predicate')
 if canonical_digest(table)!=TABLE_SHA256: raise ValueError('exact contract tables')


def validate_relation_encoding(table,catalog):
 """One relation encoding: the table members, each relation's members and the catalog's definition groups."""
 if set(table)!=TABLE_MEMBERS:
  raise ValueError('exact table members')
 if any(set(entry)!=RELATION_MEMBERS for entry in table['relations']):
  raise ValueError('relation encoding')
 definitions=catalog.get('definitions',{})
 if not isinstance(definitions,dict) or set(definitions)!=DEFINITION_GROUPS:
  raise ValueError('definition groups')


def validate(catalog,table=None):
 table=tables() if table is None else table
 validate_relation_encoding(table,catalog)
 validate_accuracy_tables(table)
 validate_tables(table)
 if catalog.get('pack')!=PACK or catalog.get('kernel_contract')!='helianthus.semantic.kernel/v1': raise ValueError('PackRef')
 exact(catalog.get('supersession'),SUPERSESSION,'supersession')
 exact({x.get('id'):(x.get('pack'),x.get('state')) for x in catalog.get('domain_catalog',[])},DOMAINS,'five-domain catalog')
 exact({x.get('id'):x.get('revision') for x in catalog.get('inputs',[])},PINS,'pins')
 if set(catalog.get('lifecycle_axes',[]))!=LIFECYCLE or set(catalog.get('loss_dispositions',[]))!=LOSS: raise ValueError('lifecycle/loss')
 if catalog.get('counter_policy')!={'decrease':'never_infer_reset_or_wrap','continuity':'native_reset_or_wrap_evidence_required'}: raise ValueError('counter')
 exact(catalog.get('publication_withdrawal_policy'),PUBLICATION,'publication lifecycle')
 d=catalog.get('definitions',{}); outline=[{key:field[key] for key in ('id','kind','unit','dimension','qualifiers','symbols') if key in field} for field in table['field_specs']]
 exact(d.get('fields'),outline,'field catalog')
 exact(d.get('dimensions'),['system','battery','pack','module','cell','string','interface'],'dimensions')
 exact(d.get('qualifier_dimensions'),['measurement_type'],'qualifier dimensions')
 exact(d.get('relations'),[entry['id'].removeprefix('storage.relation.') for entry in table['relations']],'relations')
 exact(d.get('operations'),[entry['id'].removeprefix('storage.operation.') for entry in table['operations']],'operations')
 exact(d.get('portal'),{'read':'all_fields_exactly_once','operation':'current_admission_only'},'Portal')
 expected=[{'id':'storage.mapping.growatt.can.v104','native_owner':'helianthus-docs-canbus','source_refs':['can_docs','canbusreg'],'state':'candidate','qualification':'synthetic_offline_selected_interface_only','physical_qualified':False,'control_route':False,'loss':'unknown'},{'id':'storage.mapping.growatt.rs485.1xsxxp','native_owner':'helianthus-docs-modbus','source_refs':['rs485_docs','modbusreg'],'state':'candidate','qualification':'observation_fixture_no_runtime_or_command','physical_qualified':False,'control_route':False,'loss':'unknown'},{'id':'storage.mapping.eebus','native_owner':'helianthus-docs-eebus','source_refs':['eebus_ledger'],'state':'unknown_pending_normative_source','qualification':'unresolved','loss':'unknown'}]
 exact(catalog.get('candidate_mappings'),expected,'mapping boundary')

def mutate(target,mutation):
 cursor=target; path=mutation['path'].split('.')
 for segment in path[:-1]: cursor=cursor[int(segment)] if isinstance(cursor,list) else cursor[segment]
 cursor[int(path[-1]) if isinstance(cursor,list) else path[-1]]=mutation['value']

POWER_OPERATIONS=(
 'storage.operation.set_ac_power',
 'storage.operation.set_dc_power',
 'storage.operation.set_pcc_power',
)
DURATION_PARAMETERS=['storage.setpoint.active','storage.setpoint.duration']
EXPLICIT_ZERO={'coefficient':'0','exponent10':0}

def check_duration_effect(vector, presence):
    """Omitted duration stays empty. Explicit zero deactivates the setpoint."""
    if presence == 'omitted':
        if vector.get('duration') is not None:
            raise ValueError('duration value')
        omitted = vector.get('setpoint_effect') != 'omitted_validity'
        waiting = vector.get('starts_at_receipt') is not False
        if omitted or waiting:
            raise ValueError('duration effect')
        return
    if vector.get('duration') != EXPLICIT_ZERO:
        raise ValueError('duration value')
    held = vector.get('setpoint_effect') != 'deactivate_setpoint'
    started = vector.get('starts_at_receipt') is not True
    if held or started:
        raise ValueError('duration effect')


def check_one_duration_vector(vector, operations, seen, canonical):
    """One power operation's duration vector matches the table and is not a deadline."""
    operation_id = vector.get('operation')
    if operation_id not in POWER_OPERATIONS:
        raise ValueError('duration operation')
    operation = operations[operation_id]
    if vector.get('argument') != operation.get('input'):
        raise ValueError('duration argument')
    parameters = vector.get('parameters')
    if parameters != operation.get('parameters') or parameters != DURATION_PARAMETERS:
        raise ValueError('duration parameters')
    presence = vector.get('presence')
    if presence not in ('omitted', 'explicit_zero'):
        raise ValueError('duration presence')
    identity = (operation_id, presence)
    if identity in seen:
        raise ValueError('duration distinct')
    seen.add(identity)
    if vector.get('command_deadline') is not False or 'deadline' in vector:
        raise ValueError('duration deadline')
    check_duration_effect(vector, presence)
    canonical[identity] = json.dumps(vector.get('duration'), separators=(',', ':'), sort_keys=True)


def check_duration_vectors(data, table):
    """Omitted validity duration and explicit zero are distinct and neither is a command deadline."""
    vectors = data.get('duration_vectors')
    if not isinstance(vectors, list) or len(vectors) != 6:
        raise ValueError('duration vectors')
    operations = {item['id']: item for item in table['operations']}
    seen = set()
    canonical = {}
    for vector in vectors:
        check_one_duration_vector(vector, operations, seen, canonical)
    if len(seen) != 6:
        raise ValueError('duration distinct')
    for operation_id in POWER_OPERATIONS:
        omitted = canonical[(operation_id, 'omitted')]
        explicit = canonical[(operation_id, 'explicit_zero')]
        if omitted == explicit:
            raise ValueError('duration distinct')


def check_setting_owner_vectors(data, table):
    """Pin owner-validated and fixed instance settings for both watt limits."""
    operations = {item['id']: item for item in table['operations']}
    expected = []
    for direction in ('charge', 'discharge'):
        operation = f'storage.operation.set_{direction}_limit'
        argument = operations[operation]['input']
        def watts(coefficient):
            return {'id': argument, 'unit': 'unit.watt',
                    'number': {'coefficient': coefficient, 'exponent10': 3}}
        for case, fixed, request, outcome in (
            ('native_range', [], '4', 'admitted_for_dispatch'),
            ('route_maximum', [], '7', 'rejected'),
            ('fixed_value', [watts('3')], '4', 'rejected'),
        ):
            expected.append({'case': case, 'operation': operation,
                             'constraints': fixed, 'argument': watts(request),
                             'route_maximum': watts('6'), 'expected': outcome})
    exact(data.get('setting_owner_vectors'), expected, 'storage setting owner vectors')


def document(data,table=None):
 if data.get('contract')!='helianthus.semantic.pack.storage.acceptance/v1' or data.get('pack_contract')!='helianthus.pack.storage/v1': raise ValueError('contract')
 table=tables() if table is None else table; check_duration_vectors(data,table)
 check_setting_owner_vectors(data,table)
 validate(data['catalog'],table)
 for vector in data['vectors']:
  catalog=copy.deepcopy(data['catalog'])
  for mutation in vector.get('input',{}).get('mutations',[]): mutate(catalog,mutation)
  if vector['polarity']=='positive': validate(catalog,table)
  else:
   try: validate(catalog,table)
   except ValueError as error:
    if vector['expect']['error'] not in str(error): raise
   else: raise ValueError(vector['id']+' accepted')

def main():
 document(load())
 text=DOCUMENT.read_text()
 for token in ('storage.status.interlock.active','storage.status.interlock.clear','qualified-current','superseded','unknown_pending_normative_source','No generic contactor','unbounded maximum','no live authority','storage.energy.remaining','storage.energy.usable_capacity','storage.energy.nominal_capacity','may omit validity duration','starts counting at receipt','deactivates the setpoint','explicit zero','command execution deadline','storage.operation.set_ac_power','storage.operation.set_dc_power','storage.operation.set_pcc_power','storage.setpoint.active','storage.setpoint.duration',MEASUREMENT_QUALIFIER,*ACCURACY_FIELDS):
  if token not in text: raise ValueError('document boundary')
 print('storage/BMS pack v1.1: PASS')
if __name__=='__main__': main()
