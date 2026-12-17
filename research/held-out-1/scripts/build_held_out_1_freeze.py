#!/usr/bin/env python3
"""Build the HELD-OUT-1 owner freeze (issue #3813) deterministically.

Reads the eight owner-selected OntoUML catalog models under .tmp/catalog/models
(bound to the catalog commit recorded in .tmp/catalog/COMMIT), converts each to
the exchange 1.0.2 form with scripts/convert_ontouml_catalog.py exactly as its
CLI does, and writes docs/acceptance/held-out-1/freeze/:

  manifest.v1.json              schemaVersion ontograph.held-out-1.freeze.v2
  cases/<model>/model.json        converted exchange model
  cases/<model>/conversion-report.json
  cases/<model>/instances.json    empty instance file (catalog has no instances)
  cases/<model>/expectations.v1.json  outsideProfile, ufoRuleErrors, oracleGraph,
                                      validators, queries, linkage
  cases/<model>/oracle.ttl        profile-reduced oracle graph (sorted N-Triples)
  README.md

The freeze is deterministic: ``--check`` re-derives everything and fails on any
byte difference.  Provider-dependent validator results (pySHACL, Pellet) are only
computed when provider paths are supplied; ``--no-providers`` writes everything
else and records the validators as ``not-computed``.  Nothing here is edited
after the signed merge; a result that changes needs a new issue and a re-run.

Uses the system python3 (rdflib, PyYAML, jsonschema).  Exit status 1 on failure.
"""
import argparse
import hashlib
import json
import re
import sys
from collections import Counter, OrderedDict
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))

import convert_ontouml_catalog as converter  # noqa: E402
import oracle_gufo_examples_ontouml as oracle  # noqa: E402

CATALOG = ROOT / '.tmp' / 'catalog'
CATALOG_URL = 'https://github.com/OntoUML/ontouml-models'
CATALOG_COMMIT = '5a11a84e2fcd2b45c87e7b77bd68ec6cd256b8da'
MODELS = [
    'bank-account2013', 'oliveira2026mortgage', 'guarino2018rea', 'internship',
    'soares2024fair', 'it-infrastructure', 'chartered-service', 'social-contract',
]
PROFILE_REL = 'specs/ontouml/nine-1-profile.v2.json'
CONVERTER_REL = 'scripts/convert_ontouml_catalog.py'
ORACLE_REL = 'scripts/oracle_gufo_examples_ontouml.py'
RUNNER_REL = 'scripts/run_held_out_1_v2.py'
FREEZE_REL = 'docs/acceptance/held-out-1/freeze'
SCHEMA_VERSION = 'ontograph.held-out-1.freeze.v2'
INSTANCES_SCHEMA = 'ontograph.gufo.ontouml-examples.instances.v1'
EXPECTATIONS_SCHEMA = 'ontograph.held-out-1.expectations.v1'
CATALOG_NS = 'https://w3id.org/ontouml-models/model/{slug}#'

TEN_RULES = sorted([
    'OG-UFO-SORTAL-IDENTITY', 'OG-UFO-KIND-SUPERTYPE', 'OG-UFO-RIGID-UNDER-ANTIRIGID',
    'OG-UFO-NONSORTAL-UNDER-SORTAL', 'OG-UFO-NATURE-COMPATIBLE', 'OG-UFO-GENERALIZATION-CYCLE',
    'OG-UFO-CATEGORIZER-TYPE', 'OG-UFO-PARTITION-DISJOINT', 'OG-UFO-STEREOTYPE-NATURE',
    'OG-UFO-INSTANTIATION-GENSET',
])

GUFO = 'http://purl.org/nemo/gufo#'
GUFO_METACLASSES = ['Kind', 'SubKind', 'Role', 'Phase', 'Category', 'Mixin',
                    'RoleMixin', 'PhaseMixin', 'Type']

CARTRIDGES = [
    'core-agents', 'core-time-events', 'core-roles-relators',
    'core-qualities-measurement', 'core-resources-objects', 'core-location',
    'business-organisation',
]


def sha(data):
    return 'sha256:' + hashlib.sha256(data).hexdigest()


def sha_hex(data):
    return hashlib.sha256(data).hexdigest()


def read_bytes(path):
    return Path(path).read_bytes()


def serialize(value):
    return json.dumps(value, indent=2, ensure_ascii=False, sort_keys=True) + '\n'


def load_json_bytes(raw):
    return json.loads(raw.decode('utf-8'))


# -------------------------------------------------------------------------- #
# Independent outside-profile scanner
# -------------------------------------------------------------------------- #

# Every dimension the profile bounds, and how it is read.  An in-profile value
# is any member of the profile's inProfile list; anything else is outside.  The
# pointer conventions follow rust/ontograph-cli/tests/nine1_profile_fail_closed.rs.
IN_PROFILE_KEYS = [
    'classStereotypes', 'relationStereotypes', 'classOntologicalNatures',
    'relationEndAggregationKinds', 'classOrders', 'generalizationSetKinds',
    'attributeTypeStereotypes', 'attributeMultiplicities', 'relationEndTypedBy',
    'relationEndMultiplicities', 'temporalProperties', 'elementTypes',
    'propertyStereotypes', 'flagsSetTrue', 'features',
]

# Stereotype -> the set of ontological natures it fixes (GEX-RULE-001,
# OG-UFO-STEREOTYPE-NATURE).  Base sortals and non-sortals are not checked.
STEREOTYPE_NATURE = {
    'kind': {'functional-complex'},
    'collective': {'collective'},
    'quantity': {'quantity'},
    'relator': {'relator'},
    'quality': {'quality'},
    'mode': {'intrinsic-mode', 'extrinsic-mode'},
    'event': {'event'},
    'situation': {'situation'},
    'type': {'type'},
}


def gset_kind(is_disjoint, is_complete):
    return 'isDisjoint=%s,isComplete=%s' % (
        json.dumps(is_disjoint, sort_keys=True), json.dumps(is_complete, sort_keys=True))


def scan_outside(model, in_profile):
    """Return the list of outside-profile findings over the converted model.

    Each finding is {elementId, pointer, construct, value}.  ``construct`` uses
    the profile dimension name (flagsSetTrue is qualified by owner).  The
    element id and JSON pointer match what the engine reports in its
    OG-PROFILE-OUTSIDE findings.
    """
    known = set(IN_PROFILE_KEYS)
    present = set(in_profile.keys())
    missing = known - present
    if missing:
        raise SystemExit('profile is missing dimensions the scanner must check: ' + ', '.join(sorted(missing)))

    elements = model['elements']
    by_id = {e['id']: e for e in elements}
    owner = {}
    for element in elements:
        if element['type'] in ('Class', 'BinaryRelation', 'NaryRelation'):
            for ref in element.get('properties') or []:
                owner[ref] = element['type']

    class_st = set(in_profile['classStereotypes'])
    relation_st = set(in_profile['relationStereotypes'])
    natures = set(in_profile['classOntologicalNatures'])
    agg_kinds = set(in_profile['relationEndAggregationKinds'])
    orders = set(in_profile['classOrders'])
    gset_kinds = set(in_profile['generalizationSetKinds'])
    attr_type_st = set(in_profile['attributeTypeStereotypes'])
    attr_mult = set(in_profile['attributeMultiplicities'])
    end_typed_by = set(in_profile['relationEndTypedBy'])
    end_mult = set(in_profile['relationEndMultiplicities'])
    elem_types = set(in_profile['elementTypes'])
    prop_st = set(in_profile['propertyStereotypes'])
    flags_class = set(in_profile['flagsSetTrue']['class'])
    flags_relation = set(in_profile['flagsSetTrue']['relation'])
    flags_property = set(in_profile['flagsSetTrue']['property'])
    features = set(in_profile['features'])

    findings = []

    def add(element_id, pointer, construct, value):
        findings.append(OrderedDict([
            ('elementId', element_id), ('pointer', pointer),
            ('construct', construct), ('value', value),
        ]))

    for i, element in enumerate(elements):
        etype = element['type']
        if etype not in elem_types:
            add(element['id'], '/elements/%d/type' % i, 'elementTypes', etype)
            continue
        if etype == 'Class':
            st = element.get('stereotype')
            if st not in class_st:
                add(element['id'], '/elements/%d/stereotype' % i, 'classStereotypes', st)
            for k, nature in enumerate(element.get('restrictedTo') or []):
                if nature not in natures:
                    add(element['id'], '/elements/%d/restrictedTo/%d' % (i, k),
                        'classOntologicalNatures', nature)
            order = element.get('order')
            if order not in orders:
                add(element['id'], '/elements/%d/order' % i, 'classOrders', order)
            for flag in ('isAbstract', 'isDerived', 'isPowertype'):
                if element.get(flag) is True and flag not in flags_class:
                    add(element['id'], '/elements/%d/%s' % (i, flag), 'flagsSetTrue.class', flag)
        elif etype in ('BinaryRelation', 'NaryRelation'):
            st = element.get('stereotype')
            if st is not None and st not in relation_st:
                add(element['id'], '/elements/%d/stereotype' % i, 'relationStereotypes', st)
            for flag in ('isAbstract', 'isDerived'):
                if element.get(flag) is True and flag not in flags_relation:
                    add(element['id'], '/elements/%d/%s' % (i, flag), 'flagsSetTrue.relation', flag)
        elif etype == 'GeneralizationSet':
            kind = gset_kind(element.get('isDisjoint'), element.get('isComplete'))
            if kind not in gset_kinds:
                add(element['id'], '/elements/%d/isDisjoint' % i, 'generalizationSetKinds', kind)
        elif etype == 'Property':
            st = element.get('stereotype')
            if st is not None and st not in prop_st:
                add(element['id'], '/elements/%d/stereotype' % i, 'propertyStereotypes', st)
            for flag in ('isDerived', 'isOrdered', 'isReadOnly'):
                if element.get(flag) is True and flag not in flags_property:
                    add(element['id'], '/elements/%d/%s' % (i, flag), 'flagsSetTrue.property', flag)
            if (element.get('subsettedProperties') or element.get('redefinedProperties')):
                if 'propertySubsettingOrRedefinition' not in features:
                    add(element['id'], '/elements/%d/subsettedProperties' % i,
                        'features', 'propertySubsettingOrRedefinition')
            owner_type = owner.get(element['id'])
            if owner_type == 'Class':
                target = by_id.get(element.get('propertyType'))
                if target is None:
                    # Untyped attribute: the profile lists the allowed attribute
                    # type stereotypes and treats any value not listed as outside
                    # (outsideProfile.rule), so an absent type is a typed refusal,
                    # never a silent default (default taken, pending owner
                    # confirmation).
                    add(element['id'], '/elements/%d/propertyType' % i,
                        'attributeTypeStereotypes', None)
                elif target['type'] == 'Class' \
                        and target.get('stereotype') not in attr_type_st:
                    add(element['id'], '/elements/%d/propertyType' % i,
                        'attributeTypeStereotypes', target.get('stereotype'))
                cardinality = element.get('cardinality')
                if cardinality is not None and cardinality not in attr_mult:
                    add(element['id'], '/elements/%d/cardinality' % i, 'attributeMultiplicities', cardinality)
            elif owner_type in ('BinaryRelation', 'NaryRelation'):
                aggregation = element.get('aggregationKind')
                if aggregation is None:
                    aggregation = 'NONE'
                if aggregation not in agg_kinds:
                    add(element['id'], '/elements/%d/aggregationKind' % i,
                        'relationEndAggregationKinds', aggregation)
                cardinality = element.get('cardinality')
                if cardinality is None:
                    cardinality = '(unspecified)'
                if cardinality not in end_mult:
                    add(element['id'], '/elements/%d/cardinality' % i,
                        'relationEndMultiplicities', cardinality)
                target = by_id.get(element.get('propertyType'))
                target_type = target['type'] if target is not None else None
                if target_type not in end_typed_by:
                    add(element['id'], '/elements/%d/propertyType' % i,
                        'relationEndTypedBy', target_type)
    return findings


def outside_kind_summary(findings):
    counts = Counter()
    for finding in findings:
        counts['%s=%s' % (finding['construct'], finding['value'])] += 1
    return OrderedDict(sorted(counts.items()))


# -------------------------------------------------------------------------- #
# Independent reducer (profile-reduced copy for the oracle)
# -------------------------------------------------------------------------- #

def reduce_model(model, in_profile):
    """Return (reduced_model, dropped) where dropped maps id -> reason.

    Drops elements carrying an out-of-profile stereotype or type (classes,
    relations, NaryRelations), then transitively elements that reference dropped
    ones (generalizations, generalization-set entries, relation ends and
    relations typed by dropped classes, attributes typed by dropped classes).
    """
    class_st = set(in_profile['classStereotypes'])
    relation_st = set(in_profile['relationStereotypes'])
    elem_types = set(in_profile['elementTypes'])

    elements = model['elements']
    by_id = {e['id']: e for e in elements}
    dropped = OrderedDict()

    for element in elements:
        etype = element['type']
        reason = None
        if etype == 'Class':
            if element.get('stereotype') not in class_st:
                reason = 'class stereotype %r outside profile' % element.get('stereotype')
        elif etype == 'NaryRelation':
            reason = 'NaryRelation element type outside profile'
        elif etype == 'BinaryRelation':
            st = element.get('stereotype')
            if st is not None and st not in relation_st:
                reason = 'relation stereotype %r outside profile' % st
        elif etype not in elem_types:
            reason = 'element type %r outside profile' % etype
        if reason:
            dropped[element['id']] = reason

    changed = True
    while changed:
        changed = False
        for element in elements:
            if element['id'] in dropped:
                continue
            etype = element['type']
            reason = None
            if etype == 'Generalization':
                if element.get('general') in dropped or element.get('specific') in dropped:
                    reason = 'references a dropped element'
            elif etype == 'GeneralizationSet':
                if any(g in dropped for g in element.get('generalizations') or []):
                    reason = 'references a dropped generalization'
                elif element.get('categorizer') in dropped:
                    reason = 'categorizer was dropped'
            elif etype == 'Property':
                if element.get('propertyType') in dropped:
                    reason = 'typed by a dropped class'
            elif etype == 'BinaryRelation':
                if any(by_id.get(p, {}).get('propertyType') in dropped for p in element.get('properties') or []):
                    reason = 'a relation end is typed by a dropped class'
            elif etype == 'NaryRelation':
                if any(by_id.get(p, {}).get('propertyType') in dropped for p in element.get('properties') or []):
                    reason = 'a relation end is typed by a dropped class'
            if reason:
                dropped[element['id']] = reason
                changed = True

    kept = []
    for element in elements:
        if element['id'] in dropped:
            continue
        copy = dict(element)
        if element['type'] in ('Class', 'BinaryRelation', 'NaryRelation'):
            copy['properties'] = [p for p in (element.get('properties') or []) if p not in dropped]
        if element['type'] == 'Class':
            copy['literals'] = [l for l in (element.get('literals') or []) if l not in dropped]
        if element['type'] == 'GeneralizationSet':
            copy['generalizations'] = [g for g in (element.get('generalizations') or []) if g not in dropped]
        kept.append(copy)

    reduced = dict(model)
    reduced['elements'] = kept
    return reduced, dropped


def oracle_element_iris(reduced_model, namespace):
    """Map every kept element the oracle mints an IRI for to that IRI."""
    elements = {e['id']: e for e in reduced_model['elements']}
    base = namespace
    iris = OrderedDict()
    classes = [e for e in reduced_model['elements'] if e['type'] == 'Class' and not oracle.primitive(e)]
    owner = {}
    for c in classes:
        for ref in c.get('properties') or []:
            owner[ref] = c['id']
    for c in classes:
        iris[c['id']] = base + oracle.local(oracle.name(c))
    for ref in owner:
        prop = elements.get(ref)
        if prop is not None and oracle.name(prop) is not None:
            iris[ref] = base + oracle.local(oracle.name(prop))
    for r in reduced_model['elements']:
        if r['type'] == 'BinaryRelation' and oracle.name(r):
            iris[r['id']] = base + oracle.local(oracle.name(r))
    for e in reduced_model['elements']:
        if e['type'] == 'Literal' and oracle.name(e):
            iris[e['id']] = base + oracle.local(oracle.name(e))
    return iris


# -------------------------------------------------------------------------- #
# Independent UFO-rule predictor (GEX-RULE-001 and the rule READMEs)
# -------------------------------------------------------------------------- #

def predict_rules(model):
    """Predicted OG-UFO-* error rules per element.

    A rule whose published description is not precise enough to implement is
    recorded as ``not-predicted`` rather than guessed.  Predictions are
    {rule, prediction, reason, elementIds}.
    """
    elements = model['elements']
    by_id = {e['id']: e for e in elements}
    classes = {e['id']: e for e in elements if e['type'] == 'Class'}
    gens = [e for e in elements if e['type'] == 'Generalization']
    gsets = [e for e in elements if e['type'] == 'GeneralizationSet']

    # general -> set of specifics (parent -> children), and specific -> general
    parent_of = {}
    specific_of = {}
    for g in gens:
        parent_of.setdefault(g['general'], []).append(g['specific'])
        specific_of[g['specific']] = g['general']

    def ancestors(class_id):
        seen, todo = set(), [class_id]
        while todo:
            current = todo.pop()
            general = specific_of.get(current)
            if general is None or general in seen:
                continue
            seen.add(general)
            todo.append(general)
        return seen

    predictions = []
    per_element = {}

    def mark(rule, element_id):
        per_element.setdefault(element_id, []).append(rule)

    # OG-UFO-STEREOTYPE-NATURE (GEX-RULE-001, fully specified).
    stereo_nature_ids = []
    for class_id, c in classes.items():
        st = c.get('stereotype')
        allowed = STEREOTYPE_NATURE.get(st)
        if allowed is None:
            continue
        natures = set(c.get('restrictedTo') or [])
        if natures and not natures <= allowed:
            stereo_nature_ids.append(class_id)
            mark('OG-UFO-STEREOTYPE-NATURE', class_id)
    predictions.append(OrderedDict([
        ('rule', 'OG-UFO-STEREOTYPE-NATURE'),
        ('prediction', 'no-finding' if not stereo_nature_ids else 'findings'),
        ('elementIds', sorted(stereo_nature_ids)),
        ('reason', 'GEX-RULE-001: a stereotype that fixes a nature admits only it in restrictedTo'),
    ]))

    # OG-UFO-GENERALIZATION-CYCLE: a class reachable from itself via generalization.
    cycle_ids = sorted(class_id for class_id in classes if class_id in ancestors(class_id))
    for class_id in cycle_ids:
        mark('OG-UFO-GENERALIZATION-CYCLE', class_id)
    predictions.append(OrderedDict([
        ('rule', 'OG-UFO-GENERALIZATION-CYCLE'),
        ('prediction', 'no-finding' if not cycle_ids else 'findings'),
        ('elementIds', cycle_ids),
        ('reason', 'a generalization path from a class back to itself'),
    ]))

    # OG-UFO-KIND-SUPERTYPE (nine-1-expectations SHACL message): kinds cannot
    # specialize sortal types that set or inherit an identity principle.
    SORTALS = {'kind', 'subkind', 'collective', 'quantity', 'phase', 'role'}
    kind_supertype_ids = []
    for class_id, c in classes.items():
        if c.get('stereotype') != 'kind':
            continue
        bad = [a for a in ancestors(class_id)
               if a in classes and classes[a].get('stereotype') in SORTALS]
        if bad:
            kind_supertype_ids.append(class_id)
            mark('OG-UFO-KIND-SUPERTYPE', class_id)
    predictions.append(OrderedDict([
        ('rule', 'OG-UFO-KIND-SUPERTYPE'),
        ('prediction', 'no-finding' if not kind_supertype_ids else 'findings'),
        ('elementIds', sorted(kind_supertype_ids)),
        ('reason', 'kinds cannot specialize sortal types (identity principle)'),
    ]))

    # OG-UFO-RIGID-UNDER-ANTIRIGID (nine-1-expectations SHACL message): rigid and
    # semi-rigid types cannot specialize anti-rigid types.
    RIGID = {'kind', 'subkind', 'collective', 'quantity', 'category', 'relator',
             'mode', 'quality', 'mixin'}
    ANTIRIGID = {'role', 'phase', 'roleMixin', 'phaseMixin'}
    rigid_under_antirigid_ids = []
    for class_id, c in classes.items():
        if c.get('stereotype') not in RIGID:
            continue
        bad = [a for a in ancestors(class_id)
               if a in classes and classes[a].get('stereotype') in ANTIRIGID]
        if bad:
            rigid_under_antirigid_ids.append(class_id)
            mark('OG-UFO-RIGID-UNDER-ANTIRIGID', class_id)
    predictions.append(OrderedDict([
        ('rule', 'OG-UFO-RIGID-UNDER-ANTIRIGID'),
        ('prediction', 'no-finding' if not rigid_under_antirigid_ids else 'findings'),
        ('elementIds', sorted(rigid_under_antirigid_ids)),
        ('reason', 'rigid and semi-rigid types cannot specialize anti-rigid types'),
    ]))

    # OG-UFO-INSTANTIATION-GENSET (Table 3, CAiSE 2016; only when an
    # «instantiation» relation is present).
    instantiation_ids = []
    for r in elements:
        if r['type'] in ('BinaryRelation', 'NaryRelation') and r.get('stereotype') == 'instantiation':
            instantiation_ids.append(r['id'])
    instantiation_findings = []
    if instantiation_ids:
        # Table 3: target-end upper bound 1 with an overlapping set, or lower
        # bound 0 with a complete set, is invalid.  Only 1, 0..1, 1..*, 0..*/ *
        # are classified; the finding is on the generalization set.
        def end_bounds(cardinality):
            text = (cardinality or '').strip()
            low, _, high = text.partition('..')
            high = high or low
            return (int(low) if low and low != '*' else 0,
                    None if high in ('*', '') else int(high))
        for r in elements:
            if r['type'] not in ('BinaryRelation', 'NaryRelation') or r.get('stereotype') != 'instantiation':
                continue
            ends = [by_id.get(p) for p in r.get('properties') or []]
            for gs in gsets:
                for member in gs.get('generalizations') or []:
                    gen = by_id.get(member)
                    if gen is None:
                        continue
                    target_end = next((e for e in ends if e is not None
                                       and e.get('propertyType') == gen.get('general')), None)
                    if target_end is None:
                        continue
                    low, high = end_bounds(target_end.get('cardinality'))
                    overlapping = gs.get('isDisjoint') is False
                    complete = gs.get('isComplete') is True
                    if (overlapping and high == 1) or (complete and low == 0):
                        instantiation_findings.append(gs['id'])
                        mark('OG-UFO-INSTANTIATION-GENSET', gs['id'])
    predictions.append(OrderedDict([
        ('rule', 'OG-UFO-INSTANTIATION-GENSET'),
        ('prediction', 'no-finding' if not instantiation_findings else 'findings'),
        ('elementIds', sorted(set(instantiation_findings))),
        ('reason', 'CAiSE 2016 Table 3: «instantiation» target bound against generalization-set constraints'),
    ]))

    # Rules whose published description is not precise enough to implement
    # without guessing are recorded as not-predicted.
    not_predicted = [
        ('OG-UFO-SORTAL-IDENTITY',
         'the published description names the rule but does not specify the identity-principle trigger precisely enough to predict element-level findings'),
        ('OG-UFO-NONSORTAL-UNDER-SORTAL',
         'the published description names the rule but does not specify the non-sortal/sortal trigger precisely enough to predict element-level findings'),
        ('OG-UFO-NATURE-COMPATIBLE',
         'the published description names the rule but does not specify the nature-compatibility matrix precisely enough to predict element-level findings'),
        ('OG-UFO-CATEGORIZER-TYPE',
         'the published description names the rule but does not specify the categorizer type constraints precisely enough to predict element-level findings'),
        ('OG-UFO-PARTITION-DISJOINT',
         'the published pitfall (a partition member missing disjointness) is described but the exact trigger condition is not specified precisely enough to predict element-level findings'),
    ]
    for rule, reason in not_predicted:
        predictions.append(OrderedDict([
            ('rule', rule),
            ('prediction', 'not-predicted'),
            ('elementIds', []),
            ('reason', reason),
        ]))

    per_element_sorted = [
        OrderedDict([('elementId', k), ('predictedRules', sorted(set(v)))])
        for k, v in sorted(per_element.items())
    ]
    predicted_errors = [e for e in per_element_sorted if e['predictedRules']]
    return OrderedDict([
        ('predictions', predictions),
        ('perElement', per_element_sorted),
        ('predictedErrorRules', sorted({r for e in predicted_errors for r in e['predictedRules']})),
    ])


# -------------------------------------------------------------------------- #
# Oracle graph
# -------------------------------------------------------------------------- #

def build_oracle(reduced_model, instances, namespace):
    """Run the independent oracle unchanged; return (graph_bytes, pairs, iris_map)."""
    from rdflib.compare import to_canonical_graph
    reduced = dict(reduced_model)
    reduced['namespace'] = namespace
    iris_map = oracle_element_iris(reduced, namespace)
    graph, pairs = oracle.expected(reduced, instances)
    canonical = to_canonical_graph(graph)
    lines = sorted(canonical.serialize(format='nt').encode('utf-8').decode('utf-8').splitlines())
    text = '\n'.join(lines) + ('\n' if lines else '')
    sorted_pairs = sorted([sorted([str(a), str(b)]) for a, b in pairs])
    return text.encode('utf-8'), sorted_pairs, iris_map


def build_queries(graph, namespace):
    """Two frozen SELECTs: gufo metaclass typing, and model subclass edges."""
    rows_classifications = []
    for row in graph.query(
        'SELECT ?c ?gufoType WHERE { VALUES ?gufoType { '
        + ' '.join('<%s%s>' % (GUFO, m) for m in GUFO_METACLASSES)
        + ' } ?c a ?gufoType . }'
    ):
        rows_classifications.append([row['c'].n3(), row['gufoType'].n3()])
    rows_classifications.sort(key=repr)
    rows_subclass = []
    for row in graph.query(
        'SELECT ?sub ?super WHERE { ?sub rdfs:subClassOf ?super . '
        '?sub a owl:Class . ?super a owl:Class . '
        'FILTER(!STRSTARTS(STR(?sub), "%s")) '
        'FILTER(!STRSTARTS(STR(?super), "%s")) '
        'FILTER(!STRSTARTS(STR(?super), "http://www.w3.org/")) }' % (GUFO, GUFO)
    ):
        rows_subclass.append([row['sub'].n3(), row['super'].n3()])
    rows_subclass.sort(key=repr)
    return [
        OrderedDict([
            ('name', 'gufo-metaclass-types'),
            ('text', 'SELECT ?c ?gufoType WHERE { VALUES ?gufoType { '
             + ' '.join('<%s%s>' % (GUFO, m) for m in GUFO_METACLASSES)
             + ' } ?c a ?gufoType . }'),
            ('variables', ['c', 'gufoType']),
            ('rows', rows_classifications),
        ]),
        OrderedDict([
            ('name', 'model-subclass-edges'),
            ('text', 'SELECT ?sub ?super WHERE { ?sub rdfs:subClassOf ?super . '
             '?sub a owl:Class . ?super a owl:Class . '
             'FILTER(!STRSTARTS(STR(?sub), "%s")) '
             'FILTER(!STRSTARTS(STR(?super), "%s")) '
             'FILTER(!STRSTARTS(STR(?super), "http://www.w3.org/")) }' % (GUFO, GUFO)),
            ('variables', ['sub', 'super']),
            ('rows', rows_subclass),
        ]),
    ]


# -------------------------------------------------------------------------- #
# Linkage
# -------------------------------------------------------------------------- #

def cartridge_terms():
    terms = {}
    for cartridge in CARTRIDGES:
        path = ROOT / 'cartridges' / cartridge / 'models' / (cartridge + '.json')
        model = json.loads(path.read_text(encoding='utf-8'))
        names, stereotypes, ids = [], [], []
        for element in model['elements']:
            if element['type'] != 'Class':
                continue
            name = element.get('name')
            if isinstance(name, dict):
                name = name.get('en')
            names.append(name)
            stereotypes.append(element.get('stereotype'))
            ids.append(element['id'])
        terms[cartridge] = OrderedDict([
            ('names', names), ('stereotypes', stereotypes), ('ids', ids),
        ])
    return terms


def model_class_terms(model):
    names, stereotypes, ids = [], [], []
    for element in model['elements']:
        if element['type'] != 'Class':
            continue
        name = element.get('name')
        if isinstance(name, dict):
            name = name.get('en')
        names.append(name)
        stereotypes.append(element.get('stereotype'))
        ids.append(element['id'])
    return names, stereotypes, ids


def norm(value):
    return re.sub(r'[^a-z0-9]', '', (value or '').lower())


def linkage(model):
    names, stereotypes, ids = model_class_terms(model)
    model_terms_norm = {norm(n) for n in names}
    model_stereotypes = set(st for st in stereotypes if st)
    entries = []
    for cartridge in CARTRIDGES:
        terms = cartridge_terms()[cartridge]
        matched_model_ids = []
        matched_term_ids = []
        for idx, cid in enumerate(terms['ids']):
            if terms['stereotypes'][idx] in model_stereotypes \
                    or norm(terms['names'][idx]) in model_terms_norm:
                if terms['stereotypes'][idx] in model_stereotypes:
                    matched_term_ids.append(cid)
                    matched_model_ids.extend(
                        ids[i] for i, s in enumerate(stereotypes)
                        if s == terms['stereotypes'][idx])
                if norm(terms['names'][idx]) in model_terms_norm:
                    if cid not in matched_term_ids:
                        matched_term_ids.append(cid)
                    matched_model_ids.extend(
                        ids[i] for i, n in enumerate(names)
                        if norm(n) == norm(terms['names'][idx]))
        matched_model_ids = sorted(set(matched_model_ids))
        matched_term_ids = sorted(set(matched_term_ids))
        state = 'proposed' if matched_model_ids else 'absent'
        entries.append(OrderedDict([
            ('cartridgeId', 'cartridge:governance-foundation:' + cartridge),
            ('expectedState', state),
            ('basis', 'default taken, pending owner confirmation: no governed connection '
                      'decision exists for catalog models, so never "connected"; "proposed" '
                      'when the model has a class whose stereotype or name matches a term the '
                      'cartridge declares, else "absent"'),
            ('matchedModelElementIds', matched_model_ids),
            ('matchedCartridgeTermIds', matched_term_ids),
        ]))
    return OrderedDict([
        ('expectedEngineSurface',
         'the observed engine output must be compared against this; a missing surface is reported as a gap'),
        ('cartridges', entries),
    ])


# -------------------------------------------------------------------------- #
# Conversion
# -------------------------------------------------------------------------- #

def convert_case(slug):
    src_dir = CATALOG / 'models' / slug
    ontology_bytes = (src_dir / 'ontology.json').read_bytes()
    metadata_bytes = (src_dir / 'metadata.yaml').read_bytes()
    nested = json.loads(ontology_bytes.decode('utf-8'))
    created, created_source = converter.resolve_created(
        None, str(src_dir / 'metadata.yaml'), str(src_dir / 'ontology.json'))
    project, report = converter.convert(nested, created, keep_packages=False)
    output_bytes = converter._serialize(project).encode('utf-8')
    report['sourceBasename'] = 'ontology.json'
    report['createdSource'] = created_source
    report['sourceSha256'] = sha(ontology_bytes)
    report['outputSha256'] = sha(output_bytes)
    metadata = yaml.safe_load(metadata_bytes.decode('utf-8')) or {}
    report['unrepresentedField'] = report.get('unrepresentedField', [])
    return project, report, ontology_bytes, metadata_bytes, metadata


def build_instances(project_id):
    return OrderedDict([
        ('schemaVersion', INSTANCES_SCHEMA),
        ('statement', 'OntoGraph-specific instance data. The catalog has no instance level; '
                      'individuals is empty (default taken, pending owner confirmation).'),
        ('modelRef', project_id),
        ('individuals', []),
        ('links', []),
        ('attributeValues', []),
    ])


# -------------------------------------------------------------------------- #
# Manifest
# -------------------------------------------------------------------------- #

def build_manifest(profile, cases):
    pins = profile['pins']['gufo']
    tools = profile['tools']
    manifest = OrderedDict([
        ('schemaVersion', SCHEMA_VERSION),
        ('issue', 3813),
        ('catalog', OrderedDict([
            ('repository', CATALOG_URL),
            ('commit', CATALOG_COMMIT),
        ])),
        ('profile', OrderedDict([
            ('path', PROFILE_REL),
            ('sha256', sha(read_bytes(ROOT / PROFILE_REL))),
        ])),
        ('scripts', OrderedDict([
            ('converter', OrderedDict([
                ('path', CONVERTER_REL), ('sha256', sha(read_bytes(ROOT / CONVERTER_REL)))])),
            ('oracle', OrderedDict([
                ('path', ORACLE_REL), ('sha256', sha(read_bytes(ROOT / ORACLE_REL)))])),
            ('runner', OrderedDict([
                ('path', RUNNER_REL), ('sha256', sha(read_bytes(ROOT / RUNNER_REL)))])),
        ])),
        ('pins', OrderedDict([
            ('gufo', OrderedDict([
                ('repository', pins['repository']),
                ('commit', pins['commit']),
                ('ontology', OrderedDict([
                    ('path', pins['ontology']['path']),
                    ('sha256', pins['ontology']['sha256'])])),
                ('gufoshapes', OrderedDict([
                    ('path', pins['gufoshapes']['path']),
                    ('sha256', pins['gufoshapes']['sha256'])])),
            ])),
            ('pyshacl', tools['shacl']['version']),
            ('rdflib', '7.6.0'),
            ('jena', tools['shaclSecondEngine']['version']),
            ('pellet', tools['owlReasoner']['version']),
        ])),
        ('cases', cases),
    ])
    canonical = json.dumps(manifest, indent=2, ensure_ascii=False, sort_keys=True).encode('utf-8')
    manifest['freezeDigest'] = sha(canonical)
    return manifest


# -------------------------------------------------------------------------- #
# Main
# -------------------------------------------------------------------------- #

def build_case(slug, profile, in_profile, args):
    project, report, ontology_bytes, metadata_bytes, metadata = convert_case(slug)
    instances = build_instances(project['id'])
    namespace = CATALOG_NS.format(slug=slug)

    outside = scan_outside(project, in_profile)
    rule_predictions = predict_rules(project)

    expected_status = 'rejected' if rule_predictions['predictedErrorRules'] else \
        ('projected-with-findings' if outside else 'projected')

    reduced, dropped = reduce_model(project, in_profile)

    oracle_record = OrderedDict()
    oracle_record['namespace'] = namespace
    oracle_record['dropped'] = dropped
    try:
        graph_bytes, pairs, iris_map = build_oracle(reduced, instances, namespace)
        oracle_record['status'] = 'oracle-computed'
        oracle_record['elementIris'] = iris_map
        oracle_record['disjointPairs'] = pairs
    except Exception as error:
        oracle_record['status'] = 'oracle-not-applicable'
        oracle_record['error'] = repr(error)
        # Fallback expectation (default taken, pending owner confirmation):
        # typed refusals must match the profile scan exactly, the engine graph
        # is checked with the pinned SHACL and Pellet and recorded as observed,
        # and the oracle comparison is a gap, never a pass.
        oracle_record['comparison'] = ('not available (oracle stops on untyped '
                                       'attribute or structured datatype)')
        oracle_record['fallback'] = OrderedDict([
            ('outsideProfile', 'exact match with the profile scan'),
            ('engineGraphValidators', 'observed with pinned pySHACL and Pellet; recorded, not judged'),
            ('oracleComparison', 'gap'),
        ])
        graph_bytes = b''
        pairs = []
        iris_map = {}

    # Validators and queries are computed over the oracle graph only when it
    # computed and providers were requested.
    validators = OrderedDict([('computed', False)])
    queries = []
    if oracle_record['status'] == 'oracle-computed':
        from rdflib import Graph
        graph = Graph().parse(data=graph_bytes, format='nt')
        queries = build_queries(graph, namespace)
        if not args.no_providers:
            from run_gufo_examples_ontouml import shacl as _shacl, owl_check as _owl_check
            gufo_ttl = _pinned_gufo(args, profile)
            shapes_ttl = _pinned_gufoshapes(args, profile)
            shacl_result = _shacl(graph.serialize(format='turtle'), gufo_ttl, shapes_ttl)
            import tempfile
            with tempfile.TemporaryDirectory() as work:
                pellet_result = _owl_check(
                    graph.serialize(format='turtle'), gufo_ttl, Path(work), args.owlready_java)
            # Blank-node shape labels and Java log timestamps change on every
            # run; keep only the stable parts so --check is byte-deterministic.
            if isinstance(shacl_result, dict) and isinstance(shacl_result.get('results'), list):
                for row in shacl_result['results']:
                    shape = row.get('sourceShape')
                    if isinstance(shape, str) and not shape.startswith(('http://', 'https://')):
                        row['sourceShape'] = '_:blank'
                shacl_result['results'] = sorted(
                    shacl_result['results'], key=lambda row: json.dumps(row, sort_keys=True))
            if isinstance(pellet_result, dict) and 'detail' in pellet_result:
                pellet_result['detail'] = '\n'.join(
                    line for line in str(pellet_result['detail']).splitlines()
                    if line.startswith(('ERROR', 'WARNING')))
            validators = OrderedDict([
                ('computed', True),
                ('gufoshapes', shacl_result),
                ('pellet', pellet_result),
            ])

    expectations = OrderedDict([
        ('schemaVersion', EXPECTATIONS_SCHEMA),
        ('caseRef', slug),
        ('expectedStatus', expected_status),
        ('outsideProfile', OrderedDict([
            ('findings', outside),
            ('perKind', outside_kind_summary(outside)),
        ])),
        ('ufoRuleErrors', rule_predictions),
        ('oracleGraph', oracle_record),
        ('validators', validators),
        ('queries', queries),
        ('linkage', linkage(project)),
    ])

    case = OrderedDict([
        ('caseRef', slug),
        ('source', OrderedDict([
            ('path', '.tmp/catalog/models/%s/ontology.json' % slug),
            ('sha256', sha(ontology_bytes)),
        ])),
        ('metadata', OrderedDict([
            ('path', '.tmp/catalog/models/%s/metadata.yaml' % slug),
            ('sha256', sha(metadata_bytes)),
            ('title', metadata.get('title')),
            ('licence', metadata.get('license')),
            ('contributors', metadata.get('contributor') or []),
        ])),
        ('convertedModel', OrderedDict([
            ('path', 'cases/%s/model.json' % slug),
            ('sha256', sha(converter._serialize(project).encode('utf-8'))),
        ])),
        ('conversionReport', OrderedDict([
            ('path', 'cases/%s/conversion-report.json' % slug),
            ('sha256', sha(converter._serialize(report).encode('utf-8'))),
        ])),
        ('instances', OrderedDict([
            ('path', 'cases/%s/instances.json' % slug),
            ('sha256', sha(serialize(instances).encode('utf-8'))),
        ])),
        ('expectations', OrderedDict([
            ('path', 'cases/%s/expectations.v1.json' % slug),
            ('sha256', sha(serialize(expectations).encode('utf-8'))),
        ])),
        ('oracle', OrderedDict([
            ('path', 'cases/%s/oracle.ttl' % slug),
            ('sha256', sha(graph_bytes)),
        ])),
    ])

    artifacts = OrderedDict([
        ('model.json', converter._serialize(project).encode('utf-8')),
        ('conversion-report.json', converter._serialize(report).encode('utf-8')),
        ('instances.json', serialize(instances).encode('utf-8')),
        ('expectations.v1.json', serialize(expectations).encode('utf-8')),
        ('oracle.ttl', graph_bytes),
    ])
    return case, artifacts, expectations


def _pinned_gufo(args, profile):
    if not args.gufo:
        raise SystemExit('--gufo is required to compute validator results')
    import subprocess
    pin = profile['pins']['gufo']['commit']
    subprocess.run(['git', '-C', str(args.gufo), 'rev-parse', '--verify', pin + '^{commit}'],
                   check=True, capture_output=True)
    return subprocess.run(['git', '-C', str(args.gufo), 'show', pin + ':gufo.ttl'],
                          check=True, capture_output=True).stdout


def _pinned_gufoshapes(args, profile):
    if not args.gufo:
        raise SystemExit('--gufo is required to compute validator results')
    import subprocess
    pin = profile['pins']['gufo']['commit']
    return subprocess.run(['git', '-C', str(args.gufo), 'show', pin + ':examples/common/gufoshapes.ttl'],
                          check=True, capture_output=True).stdout


def build(args):
    commit = (CATALOG / 'COMMIT').read_text(encoding='utf-8').strip()
    if commit != CATALOG_COMMIT:
        raise SystemExit('catalog commit is %r, expected %r' % (commit, CATALOG_COMMIT))
    profile = json.loads(read_bytes(ROOT / PROFILE_REL).decode('utf-8'))
    in_profile = profile['constructs']['inProfile']

    freeze_dir = ROOT / FREEZE_REL
    cases = []
    all_artifacts = {}
    for slug in MODELS:
        case, artifacts, expectations = build_case(slug, profile, in_profile, args)
        cases.append(case)
        all_artifacts[slug] = (case, artifacts, expectations)

    manifest = build_manifest(profile, cases)
    return manifest, all_artifacts, profile


def write_freeze(manifest, all_artifacts):
    freeze_dir = ROOT / FREEZE_REL
    (freeze_dir / 'cases').mkdir(parents=True, exist_ok=True)
    (freeze_dir / 'manifest.v1.json').write_bytes(
        serialize(manifest).encode('utf-8'))
    for slug, (case, artifacts, expectations) in all_artifacts.items():
        case_dir = freeze_dir / 'cases' / slug
        case_dir.mkdir(parents=True, exist_ok=True)
        for name, data in artifacts.items():
            (case_dir / name).write_bytes(data)
    (freeze_dir / 'README.md').write_text(readme_text(), encoding='utf-8')


def readme_text():
    lines = [
        '# HELD-OUT-1 freeze (#3813)',
        '',
        'Freeze built deterministically by `scripts/build_held_out_1_freeze.py`.',
        'Schema version `%s`.' % SCHEMA_VERSION,
        '',
        '## Contents',
        '',
        '- `manifest.v1.json`: catalog, profile, script and pin bindings plus per-case',
        '  source, metadata, model, report, instance, expectation and oracle digests.',
        '  `freezeDigest` is the SHA-256 of the canonical manifest minus that field.',
        '- `cases/<model>/model.json`: the catalog `ontology.json` converted to the',
        '  OntoUML exchange 1.0.2 form by `scripts/convert_ontouml_catalog.py` `convert()`,',
        '  created from `metadata.yaml` `issued` (packages not emitted).',
        '- `cases/<model>/conversion-report.json`: conversion report incl. unrepresented',
        '  fields (`isExtensional`).',
        '- `cases/<model>/instances.json`: `%s` with empty `individuals`' % INSTANCES_SCHEMA,
        '  (the catalog has no instance level).',
        '- `cases/<model>/expectations.v1.json`: outsideProfile, ufoRuleErrors, oracleGraph,',
        '  validators, queries and linkage.',
        '- `cases/<model>/oracle.ttl`: profile-reduced oracle graph (sorted N-Triples).',
        '',
        '## Defaults taken (pending owner confirmation)',
        '',
        '- No instance level: `individuals` is empty.',
        '- Oracle namespace: `%s` (the catalog published' % CATALOG_NS,
        '  namespace), because the converter emits `namespace: null`.',
        '- Linkage is never `connected` (no governed connection decision exists for',
        '  catalog models).',
        '- Validator results are only frozen when provider paths are supplied',
        '  (pySHACL, Pellet); otherwise recorded as `not-computed`.',
        '',
        '- Untyped attributes: the profile lists the allowed attribute type stereotypes (datatype, enumeration) and treats any value not listed as outside, so an attribute with no type gets a typed refusal (OG-PROFILE-OUTSIDE at /elements/{i}/propertyType), not a warning and not a silent default. This adds to the owner selection counts: bank-account2013 +2, oliveira2026mortgage +1, internship +2, soares2024fair +24 (default taken, pending owner confirmation).',
        '- Where the oracle stops (bank-account2013, internship, oliveira2026mortgage, soares2024fair: untyped attribute or structured datatype) the oracle and models are not patched. Fallback: the typed refusals must match the profile scan exactly; the engine graph is checked with the pinned SHACL and Pellet and recorded as observed; the oracle comparison is a gap, never a pass (default taken, pending owner confirmation).',
        '- The five UFO rules the predictor does not cover stay "not predicted": the runner records what it observes for them and they count as neither pass nor fail (default taken, pending owner confirmation).',
        '- Linkage expectations are fixed-rule "proposed" or "absent", never "connected". An observed "not-produced" is a gap and leaves HELD-OUT-1 unmet (default taken, pending owner confirmation).',
        '- The owner freeze line `HELD-OUT-1 freeze <freezeDigest>` on #3813 is pending; it is not posted on the owner\'s behalf.',
        '',
        '## Immutability',
        '',
        'Nothing under this directory is edited after the signed merge. A changed result',
        'needs a new issue and a re-run; the first failure stays in the evidence.',
        '',
    ]
    return '\n'.join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true',
                        help='re-derive and fail on any byte difference')
    parser.add_argument('--no-providers', action='store_true',
                        help='write everything except validator results')
    parser.add_argument('--gufo', help='path to a nemo-ufes/gufo checkout at the pin')
    parser.add_argument('--owlready-java', help='Java for owlready2 Pellet')
    args = parser.parse_args()

    manifest, all_artifacts, profile = build(args)
    freeze_dir = ROOT / FREEZE_REL

    if args.check:
        written = (freeze_dir / 'manifest.v1.json').read_bytes()
        if written != serialize(manifest).encode('utf-8'):
            raise SystemExit('manifest.v1.json differs; re-run without --check')
        for slug, (case, artifacts, expectations) in all_artifacts.items():
            case_dir = freeze_dir / 'cases' / slug
            for name, data in artifacts.items():
                existing = (case_dir / name).read_bytes()
                if existing != data:
                    raise SystemExit('cases/%s/%s differs; re-run without --check' % (slug, name))
        readme = (freeze_dir / 'README.md').read_text(encoding='utf-8')
        if readme != readme_text():
            raise SystemExit('README.md differs; re-run without --check')
        print('HELD-OUT-1 freeze check: all %d cases match' % len(MODELS))
        return 0

    write_freeze(manifest, all_artifacts)
    summary = []
    for slug, (case, artifacts, expectations) in all_artifacts.items():
        summary.append('%s: %s (%d outside, %d dropped)' % (
            slug, expectations['expectedStatus'], len(expectations['outsideProfile']['findings']),
            len(expectations['oracleGraph'].get('dropped', {}))))
    print('HELD-OUT-1 freeze written: %s' % freeze_dir)
    for line in summary:
        print('  ' + line)
    print('freezeDigest: %s' % manifest['freezeDigest'])
    return 0


if __name__ == '__main__':
    sys.exit(main())
