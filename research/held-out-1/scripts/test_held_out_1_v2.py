#!/usr/bin/env python3
"""Unit tests for the HELD-OUT-1 scanner and reducer (scripts/build_held_out_1_freeze.py).

- The scanner reports zero outside-profile constructs for all nine NINE-1
  development models and the reducer drops nothing.
- Synthetic tiny models exercise each outside construct kind for the scanner,
  and a couple of reduction cases for the reducer.
"""
import json
import sys
import unittest
from collections import OrderedDict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))

import build_held_out_1_freeze as freeze  # noqa: E402

PROFILE_PATH = ROOT / 'specs/ontouml/nine-1-profile.v2.json'
DEV_CASES = ROOT / 'fixtures/gufo-examples-ontouml/cases.v1.json'


def profile():
    return json.loads(PROFILE_PATH.read_text(encoding='utf-8'))


def in_profile():
    return profile()['constructs']['inProfile']


def dev_models():
    cases = json.loads(DEV_CASES.read_text(encoding='utf-8'))['cases']
    for case in cases:
        yield case['caseRef'], json.loads((ROOT / 'fixtures/gufo-examples-ontouml'
                                           / case['model']).read_text(encoding='utf-8'))


def common(element_id):
    return OrderedDict([
        ('id', element_id), ('name', {'en': 'X'}), ('type', 'Class'),
        ('stereotype', 'kind'), ('isDerived', False), ('isAbstract', False),
        ('properties', []), ('literals', []), ('restrictedTo', ['functional-complex']),
        ('isPowertype', False), ('order', '1'),
    ])


def project(elements):
    return OrderedDict([('id', 'project:test'), ('type', 'Project'), ('elements', elements)])


def scan_first(model):
    findings = freeze.scan_outside(model, in_profile())
    return findings


class ScannerNineCases(unittest.TestCase):
    def test_nine_dev_models_have_zero_outside_constructs(self):
        for ref, model in dev_models():
            findings = scan_first(model)
            self.assertEqual(findings, [], '%s: unexpected outside findings: %s' % (ref, findings))

    def test_reducer_drops_nothing_on_nine_dev_models(self):
        for ref, model in dev_models():
            reduced, dropped = freeze.reduce_model(model, in_profile())
            self.assertEqual(dropped, OrderedDict(), '%s: reducer dropped: %s' % (ref, list(dropped)))
            self.assertEqual([e['id'] for e in reduced['elements']],
                             [e['id'] for e in model['elements']], ref)


class ScannerOutsideKinds(unittest.TestCase):
    def test_class_stereotype_outside(self):
        c = common('c1'); c['stereotype'] = 'mixin'
        findings = scan_first(project([c]))
        self.assertIn(('c1', '/elements/0/stereotype', 'classStereotypes', 'mixin'),
                      [(f['elementId'], f['pointer'], f['construct'], f['value']) for f in findings])

    def test_class_nature_outside(self):
        c = common('c1'); c['stereotype'] = 'category'; c['restrictedTo'] = ['situation']
        findings = scan_first(project([c]))
        self.assertIn(('c1', '/elements/0/restrictedTo/0', 'classOntologicalNatures', 'situation'),
                      [(f['elementId'], f['pointer'], f['construct'], f['value']) for f in findings])

    def test_class_order_outside(self):
        c = common('c1'); c['order'] = '3'
        findings = scan_first(project([c]))
        self.assertIn(('c1', '/elements/0/order', 'classOrders', '3'),
                      [(f['elementId'], f['pointer'], f['construct'], f['value']) for f in findings])

    def test_class_flag_outside(self):
        c = common('c1'); c['isAbstract'] = True
        findings = scan_first(project([c]))
        self.assertIn(('c1', '/elements/0/isAbstract', 'flagsSetTrue.class', 'isAbstract'),
                      [(f['elementId'], f['pointer'], f['construct'], f['value']) for f in findings])

    def test_relation_stereotype_outside(self):
        p1 = OrderedDict([('id', 'p1'), ('type', 'Property'), ('stereotype', None),
                          ('propertyType', 'c1'), ('aggregationKind', 'NONE'),
                          ('cardinality', None), ('isOrdered', False), ('isDerived', False),
                          ('isReadOnly', False), ('subsettedProperties', []), ('redefinedProperties', [])])
        p2 = OrderedDict(p1); p2['id'] = 'p2'
        r = OrderedDict([('id', 'r1'), ('type', 'BinaryRelation'), ('stereotype', 'Formal'),
                         ('isAbstract', False), ('isDerived', False), ('properties', ['p1', 'p2'])])
        findings = scan_first(project([common('c1'), common('c2'), p1, p2, r]))
        self.assertIn(('r1', '/elements/4/stereotype', 'relationStereotypes', 'Formal'),
                      [(f['elementId'], f['pointer'], f['construct'], f['value']) for f in findings])

    def test_relation_end_aggregation_outside(self):
        c1, c2 = common('c1'), common('c2')
        p1 = OrderedDict([('id', 'p1'), ('type', 'Property'), ('stereotype', None),
                          ('propertyType', 'c1'), ('aggregationKind', 'SHARED'),
                          ('cardinality', None), ('isOrdered', False), ('isDerived', False),
                          ('isReadOnly', False), ('subsettedProperties', []), ('redefinedProperties', [])])
        p2 = OrderedDict([('id', 'p2'), ('type', 'Property'), ('stereotype', None),
                          ('propertyType', 'c2'), ('aggregationKind', 'NONE'),
                          ('cardinality', None), ('isOrdered', False), ('isDerived', False),
                          ('isReadOnly', False), ('subsettedProperties', []), ('redefinedProperties', [])])
        r = OrderedDict([('id', 'r1'), ('type', 'BinaryRelation'), ('stereotype', 'componentOf'),
                         ('isAbstract', False), ('isDerived', False), ('properties', ['p1', 'p2'])])
        findings = scan_first(project([c1, c2, p1, p2, r]))
        self.assertIn(('p1', '/elements/2/aggregationKind', 'relationEndAggregationKinds', 'SHARED'),
                      [(f['elementId'], f['pointer'], f['construct'], f['value']) for f in findings])

    def test_relation_end_multiplicity_outside(self):
        c1, c2 = common('c1'), common('c2')
        p1 = OrderedDict([('id', 'p1'), ('type', 'Property'), ('stereotype', None),
                          ('propertyType', 'c1'), ('aggregationKind', 'NONE'),
                          ('cardinality', '2..*'), ('isOrdered', False), ('isDerived', False),
                          ('isReadOnly', False), ('subsettedProperties', []), ('redefinedProperties', [])])
        p2 = OrderedDict([('id', 'p2'), ('type', 'Property'), ('stereotype', None),
                          ('propertyType', 'c2'), ('aggregationKind', 'NONE'),
                          ('cardinality', None), ('isOrdered', False), ('isDerived', False),
                          ('isReadOnly', False), ('subsettedProperties', []), ('redefinedProperties', [])])
        r = OrderedDict([('id', 'r1'), ('type', 'BinaryRelation'), ('stereotype', 'componentOf'),
                         ('isAbstract', False), ('isDerived', False), ('properties', ['p1', 'p2'])])
        findings = scan_first(project([c1, c2, p1, p2, r]))
        self.assertIn(('p1', '/elements/2/cardinality', 'relationEndMultiplicities', '2..*'),
                      [(f['elementId'], f['pointer'], f['construct'], f['value']) for f in findings])

    def test_generalization_set_kind_outside(self):
        c1, c2 = common('c1'), common('c2')
        g = OrderedDict([('id', 'g1'), ('type', 'Generalization'), ('general', 'c1'), ('specific', 'c2')])
        gs = OrderedDict([('id', 'gs1'), ('type', 'GeneralizationSet'),
                          ('isDisjoint', False), ('isComplete', True),
                          ('generalizations', ['g1']), ('categorizer', None)])
        findings = scan_first(project([c1, c2, g, gs]))
        self.assertIn(('gs1', '/elements/3/isDisjoint', 'generalizationSetKinds',
                       'isDisjoint=false,isComplete=true'),
                      [(f['elementId'], f['pointer'], f['construct'], f['value']) for f in findings])

    def test_nary_relation_type_outside(self):
        c1, c2, c3 = common('c1'), common('c2'), common('c3')
        ends = []
        for i, cid in enumerate(('c1', 'c2', 'c3')):
            ends.append(OrderedDict([('id', 'e%d' % i), ('type', 'Property'), ('stereotype', None),
                                     ('propertyType', cid), ('aggregationKind', 'NONE'),
                                     ('cardinality', None), ('isOrdered', False), ('isDerived', False),
                                     ('isReadOnly', False), ('subsettedProperties', []),
                                     ('redefinedProperties', [])]))
        r = OrderedDict([('id', 'n1'), ('type', 'NaryRelation'), ('stereotype', None),
                         ('isAbstract', False), ('isDerived', False),
                         ('properties', ['e0', 'e1', 'e2'])])
        findings = scan_first(project([c1, c2, c3] + ends + [r]))
        self.assertIn(('n1', '/elements/6/type', 'elementTypes', 'NaryRelation'),
                      [(f['elementId'], f['pointer'], f['construct'], f['value']) for f in findings])

    def test_attribute_multiplicity_outside(self):
        dt = OrderedDict([('id', 'dt1'), ('name', {'en': 'Int'}), ('type', 'Class'),
                          ('stereotype', 'datatype'), ('isDerived', False), ('isAbstract', False),
                          ('properties', []), ('literals', []), ('restrictedTo', []),
                          ('isPowertype', False), ('order', '1')])
        c = common('c1'); c['stereotype'] = 'kind'
        attr = OrderedDict([('id', 'a1'), ('type', 'Property'), ('stereotype', None),
                            ('propertyType', 'dt1'), ('aggregationKind', None),
                            ('cardinality', '1'), ('isOrdered', False), ('isDerived', False),
                            ('isReadOnly', False), ('subsettedProperties', []), ('redefinedProperties', [])])
        c['properties'] = ['a1']
        findings = scan_first(project([dt, c, attr]))
        self.assertIn(('a1', '/elements/2/cardinality', 'attributeMultiplicities', '1'),
                      [(f['elementId'], f['pointer'], f['construct'], f['value']) for f in findings])

    def test_property_flag_and_feature_outside(self):
        c1, c2 = common('c1'), common('c2')
        p1 = OrderedDict([('id', 'p1'), ('type', 'Property'), ('stereotype', None),
                          ('propertyType', 'c1'), ('aggregationKind', 'NONE'),
                          ('cardinality', None), ('isOrdered', True), ('isDerived', False),
                          ('isReadOnly', False), ('subsettedProperties', ['p2']),
                          ('redefinedProperties', [])])
        p2 = OrderedDict([('id', 'p2'), ('type', 'Property'), ('stereotype', None),
                          ('propertyType', 'c2'), ('aggregationKind', 'NONE'),
                          ('cardinality', None), ('isOrdered', False), ('isDerived', False),
                          ('isReadOnly', False), ('subsettedProperties', []), ('redefinedProperties', [])])
        r = OrderedDict([('id', 'r1'), ('type', 'BinaryRelation'), ('stereotype', 'componentOf'),
                         ('isAbstract', False), ('isDerived', False), ('properties', ['p1', 'p2'])])
        findings = scan_first(project([c1, c2, p1, p2, r]))
        tuples = [(f['elementId'], f['pointer'], f['construct'], f['value']) for f in findings]
        self.assertIn(('p1', '/elements/2/isOrdered', 'flagsSetTrue.property', 'isOrdered'), tuples)
        self.assertIn(('p1', '/elements/2/subsettedProperties', 'features', 'propertySubsettingOrRedefinition'), tuples)


class ReducerCases(unittest.TestCase):
    def test_drops_out_of_profile_class_and_transitive_references(self):
        c1 = common('c1'); c1['stereotype'] = 'kind'
        c2 = common('c2'); c2['stereotype'] = 'mixin'  # outside
        c3 = common('c3'); c3['stereotype'] = 'kind'
        g1 = OrderedDict([('id', 'g1'), ('type', 'Generalization'), ('general', 'c2'), ('specific', 'c3')])
        g2 = OrderedDict([('id', 'g2'), ('type', 'Generalization'), ('general', 'c1'), ('specific', 'c2')])
        model = project([c1, c2, c3, g1, g2])
        reduced, dropped = freeze.reduce_model(model, in_profile())
        self.assertIn('c2', dropped)
        self.assertIn('g1', dropped)
        self.assertIn('g2', dropped)
        kept = [e['id'] for e in reduced['elements']]
        self.assertEqual(kept, ['c1', 'c3'])

    def test_drops_relation_end_typed_by_dropped_class(self):
        c1 = common('c1'); c1['stereotype'] = 'kind'
        c2 = common('c2'); c2['stereotype'] = 'mixin'  # outside
        p1 = OrderedDict([('id', 'p1'), ('type', 'Property'), ('stereotype', None),
                          ('propertyType', 'c1'), ('aggregationKind', 'NONE'),
                          ('cardinality', None), ('isOrdered', False), ('isDerived', False),
                          ('isReadOnly', False), ('subsettedProperties', []), ('redefinedProperties', [])])
        p2 = OrderedDict([('id', 'p2'), ('type', 'Property'), ('stereotype', None),
                          ('propertyType', 'c2'), ('aggregationKind', 'NONE'),
                          ('cardinality', None), ('isOrdered', False), ('isDerived', False),
                          ('isReadOnly', False), ('subsettedProperties', []), ('redefinedProperties', [])])
        r = OrderedDict([('id', 'r1'), ('type', 'BinaryRelation'), ('stereotype', 'componentOf'),
                         ('isAbstract', False), ('isDerived', False), ('properties', ['p1', 'p2'])])
        model = project([c1, c2, p1, p2, r])
        reduced, dropped = freeze.reduce_model(model, in_profile())
        self.assertIn('c2', dropped)
        self.assertIn('p2', dropped)
        self.assertIn('r1', dropped)
        kept = [e['id'] for e in reduced['elements']]
        self.assertNotIn('p2', kept)
        self.assertNotIn('r1', kept)


if __name__ == '__main__':
    unittest.main(verbosity=2)
