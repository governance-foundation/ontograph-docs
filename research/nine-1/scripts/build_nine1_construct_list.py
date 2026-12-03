"""Derive the NINE-1 OntoUML construct list from the nine gUFO example models (issue #3802).

Reads the nine OntoUML model files and instance files under
fixtures/gufo-examples-ontouml (the same bytes as ontograph-docs
research/ontouml-to-gufo-check/models/, whose SHA-256 digests are recorded in
that directory's expected.json) and writes, for each case, its model and
instance SHA-256 and the OntoUML constructs it uses, with per-case counts,
plus the union over the nine cases.  Nothing is listed by hand: every
stereotype, feature and count comes from the files.

Usage:
  python scripts/build_nine1_construct_list.py            write the JSON
  python scripts/build_nine1_construct_list.py --check    fail if the committed JSON is stale
  python scripts/build_nine1_construct_list.py --expected PATH_TO/expected.json
      additionally require every model and instance digest to equal the digest
      recorded in that expected.json (the ontograph-docs run record)

Standard library only.  Exit status 1 on any failure.
"""
import argparse
import hashlib
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = 'fixtures/gufo-examples-ontouml'
OUTPUT = 'specs/ontouml/gufo-nine-examples/nine-1-construct-list.v1.json'
SCHEMA = 'ontograph.nine1.construct-list.v1'
ELEMENT_TYPES = ('Class', 'BinaryRelation', 'Generalization', 'GeneralizationSet', 'Property', 'Literal')
INSTANCE_SECTIONS = ('individuals', 'links', 'attributeValues', 'temporalValues')
UNSPECIFIED = '(unspecified)'


def fail(message):
    raise SystemExit('nine-1 construct list: ' + message)


def require(condition, message):
    if not condition:
        fail(message)


def digest(raw):
    return 'sha256:' + hashlib.sha256(raw).hexdigest()


def load(relative):
    raw = (ROOT / relative).read_bytes()
    return raw, json.loads(raw.decode('utf-8'))


def sorted_counts(counter):
    return {key: counter[key] for key in sorted(counter)}


def canonical(value):
    """A stable text key for a scalar or list feature value."""
    return json.dumps(value, sort_keys=True, ensure_ascii=False)


def case_constructs(case_ref, model, instances):
    require(model.get('type') == 'Project', case_ref + ': model is not a Project')
    elements = model['elements']
    by_id = {}
    for element in elements:
        require(element['type'] in ELEMENT_TYPES, case_ref + ': unknown element type ' + element['type'])
        require(element['id'] not in by_id, case_ref + ': duplicate id ' + element['id'])
        by_id[element['id']] = element
    kinds = Counter(element['type'] for element in elements)

    # Property ownership: an attribute is owned by a Class, a relation end by a BinaryRelation.
    owner = {}
    for element in elements:
        if element['type'] in ('Class', 'BinaryRelation'):
            for ref in element['properties']:
                require(ref in by_id and by_id[ref]['type'] == 'Property', case_ref + ': unresolved property ' + str(ref))
                require(ref not in owner, case_ref + ': property owned twice ' + ref)
                owner[ref] = element
    classes = [e for e in elements if e['type'] == 'Class']
    relations = [e for e in elements if e['type'] == 'BinaryRelation']
    properties = [e for e in elements if e['type'] == 'Property']
    require(all(p['id'] in owner for p in properties), case_ref + ': property without an owner')

    class_stereotypes = Counter(c['stereotype'] for c in classes)
    require(None not in class_stereotypes, case_ref + ': class without a stereotype')
    relation_stereotypes = Counter(r['stereotype'] for r in relations if r['stereotype'] is not None)
    attributes = [p for p in properties if owner[p['id']]['type'] == 'Class']
    ends = [p for p in properties if owner[p['id']]['type'] == 'BinaryRelation']

    attribute_types = Counter()
    for attribute in attributes:
        target = by_id.get(attribute['propertyType'])
        require(target is not None and target['type'] == 'Class', case_ref + ': attribute type does not resolve')
        attribute_types[target['stereotype']] += 1
    end_target_kinds = Counter()
    for end in ends:
        target = by_id.get(end['propertyType'])
        require(target is not None and target['type'] in ('Class', 'BinaryRelation'),
                case_ref + ': relation end type does not resolve')
        end_target_kinds[target['type']] += 1
    for relation in relations:
        require(len(relation['properties']) == 2, case_ref + ': relation without exactly two ends')

    generalizations = [e for e in elements if e['type'] == 'Generalization']
    for g in generalizations:
        require(g['general'] in by_id and g['specific'] in by_id, case_ref + ': unresolved generalization')
    gen_sets = [e for e in elements if e['type'] == 'GeneralizationSet']
    for gs in gen_sets:
        require(all(ref in by_id for ref in gs['generalizations']), case_ref + ': unresolved generalization set member')
        require(gs['categorizer'] is None or by_id[gs['categorizer']]['type'] == 'Class', case_ref + ': bad categorizer')

    def flag_counts(items, names):
        return {name: sum(1 for item in items if item[name] is True) for name in names}

    instance_rows = {section: instances.get(section, []) for section in INSTANCE_SECTIONS}
    link_relation_stereotypes = Counter()
    for link in instance_rows['links']:
        relation = by_id.get(link['relationRef'])
        require(relation is not None and relation['type'] == 'BinaryRelation', case_ref + ': link relation does not resolve')
        link_relation_stereotypes[relation['stereotype'] or UNSPECIFIED] += 1

    return {
        'elementCounts': sorted_counts(kinds),
        'classStereotypes': sorted_counts(class_stereotypes),
        'classOntologicalNatures': sorted_counts(Counter(n for c in classes for n in c['restrictedTo'])),
        'classOrders': sorted_counts(Counter(c['order'] for c in classes)),
        'classFlagsTrue': flag_counts(classes, ('isAbstract', 'isDerived', 'isPowertype')),
        'classesWithCustomProperties': sum(1 for c in classes if c['customProperties']),
        'relationStereotypes': sorted_counts(relation_stereotypes),
        'relationsWithoutStereotype': sum(1 for r in relations if r['stereotype'] is None),
        'relationFlagsTrue': flag_counts(relations, ('isAbstract', 'isDerived')),
        'generalizations': len(generalizations),
        'generalizationSets': {
            'count': len(gen_sets),
            'disjointnessAndCompleteness': sorted_counts(Counter(
                'isDisjoint=%s,isComplete=%s' % (canonical(gs['isDisjoint']), canonical(gs['isComplete'])) for gs in gen_sets)),
            'withCategorizer': sum(1 for gs in gen_sets if gs['categorizer'] is not None),
        },
        'attributes': {
            'count': len(attributes),
            'typeStereotypes': sorted_counts(attribute_types),
            'multiplicities': sorted_counts(Counter(a['cardinality'] or UNSPECIFIED for a in attributes)),
        },
        'relationEnds': {
            'count': len(ends),
            'typedBy': sorted_counts(end_target_kinds),
            'aggregationKinds': sorted_counts(Counter(e['aggregationKind'] or UNSPECIFIED for e in ends)),
            'multiplicities': sorted_counts(Counter(e['cardinality'] or UNSPECIFIED for e in ends)),
        },
        'propertyFlagsTrue': flag_counts(properties, ('isDerived', 'isOrdered', 'isReadOnly')),
        'propertiesWithSubsettingOrRedefinition': sum(
            1 for p in properties if p['subsettedProperties'] or p['redefinedProperties']),
        'propertyStereotypes': sorted_counts(Counter(p['stereotype'] for p in properties if p['stereotype'] is not None)),
        'literals': kinds['Literal'],
        'instanceData': {
            'individuals': len(instance_rows['individuals']),
            'situationIndividuals': sum(1 for i in instance_rows['individuals'] if i.get('situation')),
            'anonymousIndividuals': sum(1 for i in instance_rows['individuals'] if i.get('anonymous')),
            'links': len(instance_rows['links']),
            'linkRelationStereotypes': sorted_counts(link_relation_stereotypes),
            'attributeValues': len(instance_rows['attributeValues']),
            'temporalValues': len(instance_rows['temporalValues']),
            'temporalProperties': sorted_counts(Counter(v['property'] for v in instance_rows['temporalValues'])),
        },
    }


def merge_counts(case_rows, getter):
    total = Counter()
    for row in case_rows:
        total.update(getter(row))
    return sorted_counts(total)


def union_of(rows, getter):
    """For each value: total uses and the cases that use it."""
    total = Counter()
    cases = {}
    for row in rows:
        for key, count in getter(row['constructs']).items():
            total[key] += count
            cases.setdefault(key, []).append(row['caseRef'])
    return {key: {'total': total[key], 'cases': sorted(cases[key])} for key in sorted(total)}


def build():
    cases_raw, cases_doc = load(FIXTURES + '/cases.v1.json')
    refs = [c['caseRef'] for c in cases_doc['cases']]
    require(len(refs) == 9 and len(set(refs)) == 9, 'cases.v1.json must list nine distinct cases')
    on_disk = sorted(p.name for p in (ROOT / FIXTURES).iterdir() if p.is_dir())
    require(on_disk == sorted(refs), 'fixture directories differ from cases.v1.json: %s' % on_disk)

    rows = []
    for case in cases_doc['cases']:
        ref = case['caseRef']
        model_path = FIXTURES + '/' + case['model']
        instances_path = FIXTURES + '/' + case['instances']
        model_raw, model = load(model_path)
        instances_raw, instances = load(instances_path)
        require(instances['modelRef'] == model['id'], ref + ': instance file does not refer to its model')
        rows.append({
            'caseRef': ref,
            'expectedValid': case['expectedValid'],
            'model': {'path': model_path, 'sha256': digest(model_raw)},
            'instances': {'path': instances_path, 'sha256': digest(instances_raw)},
            'constructs': case_constructs(ref, model, instances),
        })

    union = {
        'classStereotypes': union_of(rows, lambda c: c['classStereotypes']),
        'relationStereotypes': union_of(rows, lambda c: c['relationStereotypes']),
        'classOntologicalNatures': union_of(rows, lambda c: c['classOntologicalNatures']),
        'classOrders': union_of(rows, lambda c: c['classOrders']),
        'generalizationSetKinds': union_of(rows, lambda c: c['generalizationSets']['disjointnessAndCompleteness']),
        'attributeTypeStereotypes': union_of(rows, lambda c: c['attributes']['typeStereotypes']),
        'attributeMultiplicities': union_of(rows, lambda c: c['attributes']['multiplicities']),
        'relationEndTypedBy': union_of(rows, lambda c: c['relationEnds']['typedBy']),
        'relationEndAggregationKinds': union_of(rows, lambda c: c['relationEnds']['aggregationKinds']),
        'relationEndMultiplicities': union_of(rows, lambda c: c['relationEnds']['multiplicities']),
        'temporalProperties': union_of(rows, lambda c: c['instanceData']['temporalProperties']),
        'elementCounts': merge_counts(rows, lambda r: r['constructs']['elementCounts']),
    }
    summary = {
        'cases': len(rows),
        'distinctClassStereotypes': len(union['classStereotypes']),
        'distinctRelationStereotypes': len(union['relationStereotypes']),
        'distinctStereotypes': len(union['classStereotypes']) + len(union['relationStereotypes']),
        'distinctClassOntologicalNatures': len(union['classOntologicalNatures']),
        'generalizationSets': sum(r['constructs']['generalizationSets']['count'] for r in rows),
        'generalizations': sum(r['constructs']['generalizations'] for r in rows),
        'attributes': sum(r['constructs']['attributes']['count'] for r in rows),
        'relationEnds': sum(r['constructs']['relationEnds']['count'] for r in rows),
        'literals': sum(r['constructs']['literals'] for r in rows),
        'relationsWithoutStereotype': sum(r['constructs']['relationsWithoutStereotype'] for r in rows),
        'classes': union['elementCounts'].get('Class', 0),
        'relations': union['elementCounts'].get('BinaryRelation', 0),
    }
    require(set(union['classStereotypes']).isdisjoint(union['relationStereotypes']), 'class and relation stereotype names overlap')
    return {
        'schemaVersion': SCHEMA,
        'issue': 3802,
        'epic': 3801,
        'statement': ('Constructs used by the nine gUFO example OntoUML models, derived mechanically by '
                      'scripts/build_nine1_construct_list.py from the files named below. It lists what the '
                      'models use; it is not a conformance claim.'),
        'source': {
            'casesFile': {'path': FIXTURES + '/cases.v1.json', 'sha256': digest(cases_raw)},
            'gufoPin': cases_doc['upstream']['commit'],
            'counterpart': 'ontograph-docs research/ontouml-to-gufo-check/models/ (digests in expected.json)',
        },
        'summary': summary,
        'cases': rows,
        'union': union,
    }


def check_expected(result, expected_path):
    expected = json.loads(Path(expected_path).read_bytes().decode('utf-8'))
    recorded = {c['id']: c for c in expected['cases']}
    require(sorted(recorded) == sorted(r['caseRef'] for r in result['cases']), 'expected.json lists different cases')
    for row in result['cases']:
        want = recorded[row['caseRef']]
        require(row['model']['sha256'] == 'sha256:' + want['modelSha256'].removeprefix('sha256:'),
                row['caseRef'] + ': model digest differs from expected.json')
        require(row['instances']['sha256'] == 'sha256:' + want['instancesSha256'].removeprefix('sha256:'),
                row['caseRef'] + ': instances digest differs from expected.json')


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--check', action='store_true', help='fail if the committed JSON is stale')
    parser.add_argument('--expected', help='path to ontograph-docs expected.json; require equal digests')
    args = parser.parse_args()
    result = build()
    if args.expected:
        check_expected(result, args.expected)
    raw = (json.dumps(result, indent=2, ensure_ascii=False) + '\n').encode('utf-8')
    path = ROOT / OUTPUT
    if args.check:
        require(path.exists() and path.read_bytes() == raw, OUTPUT + ' is stale; run scripts/build_nine1_construct_list.py')
    else:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(raw)
    print(json.dumps(result['summary'], sort_keys=True))


if __name__ == '__main__':
    sys.exit(main())