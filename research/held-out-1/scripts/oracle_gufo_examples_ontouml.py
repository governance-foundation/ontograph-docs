"""Independent oracle for the OntoUML -> gUFO examples profile.

Recomputes, from the OntoUML model JSON and the OntoGraph instance file only,
the graph that specs/ontouml/gufo-examples-ontouml.md (GEX-MAP) prescribes, and
compares it with what `ontograph ontouml-gufo-project` produced.  It shares no
code with the Rust projector and never reads upstream gUFO example Turtle.

Comparison:
- every non-disjointness triple must match exactly (graph isomorphism of the
  remainder, so restriction blank nodes are compared structurally);
- disjointness is compared as the set of disjoint class pairs, and the form is
  checked separately (a group of two is one owl:disjointWith, a larger group
  one owl:AllDisjointClasses), because GEX-MAP-003 fixes the form per group
  but not how overlapping groups are merged.

Usage: python scripts/oracle_gufo_examples_ontouml.py [--binary target/debug/ontograph.exe]
Exit status 1 if any case differs.
"""
import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

from rdflib import BNode, Graph, Literal, Namespace, URIRef
from rdflib.collection import Collection
from rdflib.compare import graph_diff, isomorphic, to_canonical_graph
from rdflib.namespace import OWL, RDF, RDFS, XSD

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / 'fixtures' / 'gufo-examples-ontouml'
PROFILE = 'ontograph.gufo.ontouml-examples.v1'
GUFO = Namespace('http://purl.org/nemo/gufo#')
IDENTITY = {'kind', 'collective', 'quantity', 'relator', 'quality', 'mode', 'intrinsicMode', 'extrinsicMode'}
XSD_NAMES = {'string', 'boolean', 'decimal', 'integer', 'nonNegativeInteger', 'positiveInteger', 'double', 'float',
             'date', 'dateTime', 'time', 'anyURI'}
MOMENTS = {'quality', 'intrinsic-mode', 'extrinsic-mode', 'relator'}
METACLASS = {'quality': 'Kind', 'mode': 'Kind', 'intrinsicMode': 'Kind', 'extrinsicMode': 'Kind', 'relator': 'Kind',
             'collective': 'Kind', 'quantity': 'Kind', 'kind': 'Kind', 'subkind': 'SubKind', 'role': 'Role', 'phase': 'Phase', 'category': 'Category',
             'mixin': 'Mixin', 'roleMixin': 'RoleMixin', 'phaseMixin': 'PhaseMixin'}
NATURE = {'functional-complex': 'FunctionalComplex', 'quantity': 'Quantity', 'quality': 'Quality',
          'intrinsic-mode': 'IntrinsicMode', 'extrinsic-mode': 'ExtrinsicMode', 'relator': 'Relator'}
OBJECT_NATURES = {'functional-complex', 'collective', 'quantity'}
RELATION = {'componentOf': 'isComponentOf', 'memberOf': 'isCollectionMemberOf', 'subCollectionOf': 'isSubCollectionOf',
            'subQuantityOf': 'isSubQuantityOf', 'historicalDependence': 'historicallyDependsOn',
            'characterization': 'inheresIn', 'mediation': 'mediates', 'externalDependence': 'externallyDependsOn',
            'participational': 'isEventProperPartOf', 'participation': 'participatedIn',
            'manifestation': 'manifestedIn', 'creation': 'wasCreatedIn', 'termination': 'wasTerminatedIn',
            'bringsAbout': 'broughtAbout', 'triggers': 'contributedToTrigger'}
EVENT_RELATIONS = {'participation', 'manifestation', 'creation', 'termination'}
SITUATION_CLASS = {'qualityValueAttribution': 'QualityValueAttributionSituation',
                   'temporaryInstantiation': 'TemporaryInstantiationSituation',
                   'temporaryParthood': 'TemporaryParthoodSituation',
                   'temporaryConstitution': 'TemporaryConstitutionSituation',
                   'temporaryRelationship': 'TemporaryRelationshipSituation'}
DEPENDENCE = {'characterization', 'mediation', 'externalDependence'}
PARTHOOD = {'componentOf', 'memberOf', 'subCollectionOf', 'subQuantityOf', 'participational'}
RELATIONSHIP_TYPE = {'material': 'MaterialRelationshipType', 'comparative': 'ComparativeRelationshipType'}
POINTS = {'hasBeginPointInXSDDate': 'date', 'hasEndPointInXSDDate': 'date',
          'hasBeginPointInXSDDateTimeStamp': 'dateTimeStamp', 'hasEndPointInXSDDateTimeStamp': 'dateTimeStamp'}


def local(name):
    text = re.sub(r'[^A-Za-z0-9_-]', '', name)
    return '_' + text if text[:1].isdigit() else text


def name(element):
    value = element.get('name')
    if isinstance(value, dict):
        value = value.get('en') or next(iter(value.values()), None)
    return value


def bounds(cardinality):
    text = (cardinality or '').strip()
    if not text:
        return None
    low, _, high = text.partition('..')
    high = high or low
    return int(low) if low != '*' else 0, None if high == '*' else int(high)


def primitive(element):
    return (element['type'] == 'Class' and element.get('stereotype') == 'datatype' and not element.get('properties')
            and name(element) in XSD_NAMES)


def expected(model, instances):
    g = Graph()
    elements = {e['id']: e for e in model['elements']}
    order = [e['id'] for e in model['elements']]
    base = model['namespace']
    iri = {}

    def mint(element):
        iri[element['id']] = URIRef(base + local(name(element)))
        g.add((iri[element['id']], RDFS.label, Literal(name(element), lang='en')))
        return iri[element['id']]

    onto = URIRef(base.rstrip('#/'))
    g.add((onto, RDF.type, OWL.Ontology))
    g.add((onto, OWL.imports, URIRef(str(GUFO))))

    classes = [e for e in model['elements'] if e['type'] == 'Class' and not primitive(e)]
    owner = {ref: c['id'] for c in classes for ref in c.get('properties') or []}
    is_quality = lambda cid: (elements[cid].get('restrictedTo') or []) == ['quality']
    value_types = {elements[ref]['propertyType'] for ref, o in owner.items() if is_quality(o)}
    gens = [e for e in model['elements'] if e['type'] == 'Generalization']
    has_super = {gen['specific'] for gen in gens}
    participation_types = set()   # GEX-MAP-014
    for r in model['elements']:
        if r['type'] == 'BinaryRelation' and r.get('stereotype') == 'participational':
            part = [elements[p] for p in r['properties'] if elements[p].get('aggregationKind') not in ('COMPOSITE', 'SHARED')]
            participation_types.add(part[0]['propertyType'])
    pairs, groups = set(), []
    for c in classes:
        c_iri = mint(c)
        g.add((c_iri, RDF.type, OWL.Class))
        st = c['stereotype']
        if st in METACLASS:
            g.add((c_iri, RDF.type, GUFO[METACLASS[st]]))
            if c['id'] not in has_super:
                natures = set(c.get('restrictedTo') or [])
                if len(natures) == 1 and natures <= set(NATURE):
                    g.add((c_iri, RDFS.subClassOf, GUFO[NATURE[next(iter(natures))]]))
                elif natures == {'collective'}:
                    ext = (c.get('customProperties') or {}).get('isExtensional')
                    target = {False: 'VariableCollection', True: 'FixedCollection'}.get(ext, 'Collection')
                    g.add((c_iri, RDFS.subClassOf, GUFO[target]))
                elif len(natures) > 1 and natures <= OBJECT_NATURES:
                    g.add((c_iri, RDFS.subClassOf, GUFO.Object))
        elif st == 'situation':   # GEX-MAP-015
            assert (c.get('restrictedTo') or []) == ['situation']
            if c['id'] not in has_super:
                g.add((c_iri, RDFS.subClassOf, GUFO.Situation))
        elif st == 'event':   # GEX-MAP-014
            assert (c.get('restrictedTo') or []) == ['event']
            if c['id'] in participation_types:
                g.add((c_iri, RDFS.subClassOf, GUFO.Participation))
            elif c['id'] not in has_super:
                g.add((c_iri, RDFS.subClassOf, GUFO.Event))
        elif st == 'type':
            g.add((c_iri, RDF.type, GUFO.Type))
            g.add((c_iri, RDFS.subClassOf, GUFO.Type))
        elif st == 'datatype':
            assert c['id'] in value_types, 'oracle maps structured datatypes only as quality value types'
            g.add((c_iri, RDFS.subClassOf, GUFO.QualityValue))
        elif st == 'enumeration':
            if c['id'] in value_types:
                g.add((c_iri, RDFS.subClassOf, GUFO.QualityValue))
            literal_iris = []
            for ref in c.get('literals') or []:
                lit = mint(elements[ref])
                g.add((lit, RDF.type, c_iri))
                literal_iris.append(lit)
            node, items = BNode(), BNode()
            g.add((c_iri, OWL.equivalentClass, node))
            g.add((node, RDF.type, OWL.Class))
            Collection(g, items, literal_iris)
            g.add((node, OWL.oneOf, items))
        else:
            raise ValueError(f'oracle has no rule for stereotype {st}')
    for gen in gens:
        g.add((iri[gen['specific']], RDFS.subClassOf, iri[gen['general']]))

    # GEX-MAP-003: kinds with the same nature, and disjoint generalization sets.
    by_nature = {}
    for c in classes:
        if c['stereotype'] in IDENTITY:
            by_nature.setdefault(tuple(sorted(c.get('restrictedTo') or [])), []).append(c['id'])
    groups += [members for members in by_nature.values() if len(members) > 1]
    for gs in (e for e in model['elements'] if e['type'] == 'GeneralizationSet'):
        specifics = [elements[ref]['specific'] for ref in gs['generalizations']]
        general = elements[gs['generalizations'][0]]['general']
        if gs.get('isDisjoint') and len(specifics) > 1:
            groups.append(specifics)
        if gs.get('categorizer'):
            cat = iri[gs['categorizer']]
            for s in specifics:
                g.add((iri[s], RDF.type, cat))
            link = GUFO.partitions if gs.get('isDisjoint') and gs.get('isComplete') else GUFO.categorizes
            g.add((cat, link, iri[general]))
    for members in groups:
        pairs |= {frozenset((iri[a], iri[b])) for i, a in enumerate(members) for b in members[i + 1:]}

    # GEX-MAP-005: relations, projected part -> whole.
    direction = {}
    derivations = []
    moment = lambda end: (elements[end['propertyType']].get('type') == 'Class'
                          and set(elements[end['propertyType']].get('restrictedTo') or []) <= MOMENTS
                          and bool(elements[end['propertyType']].get('restrictedTo')))
    for r in (e for e in model['elements'] if e['type'] == 'BinaryRelation'):
        src, tgt = (elements[p] for p in r['properties'])
        st = r.get('stereotype') or ''
        if st == 'derivation':
            derivations.append((src['propertyType'], tgt['propertyType']))
            continue
        aggregated = any(e.get('aggregationKind') in ('COMPOSITE', 'SHARED') for e in (src, tgt))
        event = lambda end: (elements[end['propertyType']].get('type') == 'Class'
                             and (elements[end['propertyType']].get('restrictedTo') or []) == ['event'])
        if not st and aggregated and moment(src) and moment(tgt):
            st = 'aspectParthood'   # GEX-MAP-010
        elif not st and aggregated and event(src) and event(tgt):
            st = 'participational'  # GEX-MAP-014: unstereotyped event parthood, same gUFO property
        if st in PARTHOOD | {'aspectParthood'} and src.get('aggregationKind') in ('COMPOSITE', 'SHARED'):
            subj_end, obj_end, swapped = tgt, src, True
        elif r['stereotype'] in DEPENDENCE and not set(elements[src['propertyType']].get('restrictedTo') or []) <= MOMENTS:
            subj_end, obj_end, swapped = tgt, src, True
        elif st in EVENT_RELATIONS and event(src):
            subj_end, obj_end, swapped = tgt, src, True
        elif (st == 'bringsAbout' and not event(src)) or (st == 'triggers' and event(src)):
            subj_end, obj_end, swapped = tgt, src, True
        else:
            subj_end, obj_end, swapped = src, tgt, False
        direction[r['id']] = swapped
        gufo_prop = GUFO['isAspectProperPartOf'] if st == 'aspectParthood' else (
            GUFO[RELATION[st]] if st in RELATION else None)
        if not name(r):
            iri[r['id']] = gufo_prop
            if st in DEPENDENCE:   # GEX-MAP-012: class-local multiplicities on the gUFO property
                domain, rng = iri[subj_end['propertyType']], iri[obj_end['propertyType']]
                ob = bounds(obj_end.get('cardinality'))
                if ob and (ob[0] > 0 or ob[1] is not None):
                    restriction(g, domain, gufo_prop, rng, ob[0], ob[1], inverse=False)
                sb = bounds(subj_end.get('cardinality'))
                if sb and (sb[0] > 0 or sb[1] is not None):
                    restriction(g, rng, gufo_prop, domain, sb[0], sb[1], inverse=True)
            continue
        p = mint(r)
        g.add((p, RDF.type, OWL.ObjectProperty))
        if gufo_prop is not None:
            g.add((p, RDFS.subPropertyOf, gufo_prop))
        if st in RELATIONSHIP_TYPE:   # GEX-MAP-011
            g.add((p, RDF.type, GUFO[RELATIONSHIP_TYPE[st]]))
            # GEX-MAP-016: named ends give role-specific qualified relationship properties.
            for end, prefix, base_prop, axis in ((subj_end, 'standsAs', GUFO.standsInQualifiedRelationship, RDFS.domain),
                                                 (obj_end, 'concerns', GUFO.concernsRelatedEndurant, RDFS.range)):
                if name(end):
                    generated = prefix + name(end)[0].upper() + name(end)[1:]
                    q = iri[end['id']] = URIRef(base + local(generated))
                    g.add((q, RDFS.label, Literal(generated, lang='en')))
                    g.add((q, RDF.type, OWL.ObjectProperty))
                    g.add((q, RDFS.subPropertyOf, base_prop))
                    g.add((q, axis, iri[end['propertyType']]))
        domain, rng = iri[subj_end['propertyType']], iri[obj_end['propertyType']]
        g.add((p, RDFS.domain, domain))
        g.add((p, RDFS.range, rng))
        if st in PARTHOOD | {'aspectParthood'}:
            g.add((p, RDF.type, OWL.IrreflexiveProperty))
            g.add((p, RDF.type, OWL.AsymmetricProperty))
        ob = bounds(obj_end.get('cardinality'))
        if ob:
            if ob[1] == 1:
                g.add((p, RDF.type, OWL.FunctionalProperty))
            if ob[0] > 0:
                restriction(g, domain, p, rng, ob[0], None, inverse=False)
        sb = bounds(subj_end.get('cardinality'))
        if sb and (sb[0] > 0 or sb[1] is not None):
            restriction(g, rng, p, domain, sb[0], sb[1], inverse=True)

    for derived, truthmaker in derivations:   # GEX-MAP-011
        g.add((iri[derived], GUFO.isDerivedFrom, iri[truthmaker]))

    # Attributes.
    for ref, o in owner.items():
        prop = elements[ref]
        rng = elements[prop['propertyType']]
        p = mint(prop)
        g.add((p, RDFS.domain, iri[o]))
        if primitive(rng):
            g.add((p, RDF.type, OWL.DatatypeProperty))
            g.add((p, RDFS.range, XSD[name(rng)]))
            if is_quality(o):
                g.add((p, RDFS.subPropertyOf, GUFO.hasQualityValue))
            elif o in value_types:
                g.add((p, RDFS.subPropertyOf, GUFO.hasValueComponent))
        else:
            g.add((p, RDF.type, OWL.ObjectProperty))
            g.add((p, RDFS.range, iri[rng['id']]))
            if is_quality(o):
                g.add((p, RDFS.subPropertyOf, GUFO.hasReifiedQualityValue))
        b = bounds(prop.get('cardinality'))
        if b and b[1] == 1:
            g.add((p, RDF.type, OWL.FunctionalProperty))

    # GEX-MAP-006: instance data.
    if instances:
        for ind in instances.get('individuals', []):
            if ind.get('anonymous'):
                i = iri[ind['id']] = BNode()
            else:
                i = iri[ind['id']] = URIRef(base + local(ind['name']))
                g.add((i, RDFS.label, Literal(ind['name'], lang='en')))
            for ref in ind['classRefs']:
                g.add((i, RDF.type, iri[ref]))
        for ind in instances.get('individuals', []):   # GEX-MAP-015
            sit = ind.get('situation')
            if not sit:
                continue
            x = iri[ind['id']]
            g.add((x, RDF.type, GUFO[SITUATION_CLASS[sit['kind']]]))
            kind = sit['kind']
            if kind == 'qualityValueAttribution':
                g.add((x, GUFO.concernsQualityType, iri[sit['qualityTypeRef']]))
                if 'valueLiteral' in sit:
                    g.add((x, GUFO.concernsQualityValue,
                           Literal(sit['valueLiteral'], datatype=XSD[name(elements[sit['valueDatatypeRef']])])))
                else:
                    g.add((x, GUFO.concernsReifiedQualityValue, iri[sit['valueRef']]))
                g.add((iri[sit['bearerRef']], GUFO.standsInQualifiedAttribution, x))
            elif kind == 'temporaryInstantiation':
                g.add((x, GUFO.concernsNonRigidType, iri[sit['typeRef']]))
                g.add((iri[sit['instanceRef']], GUFO.standsInQualifiedInstantiation, x))
            elif kind == 'temporaryParthood':
                g.add((x, GUFO.concernsTemporaryWhole, iri[sit['wholeRef']]))
                g.add((iri[sit['partRef']], GUFO.standsInQualifiedParthood, x))
            elif kind == 'temporaryConstitution':
                g.add((x, GUFO.concernsConstitutedEndurant, iri[sit['constitutedRef']]))
                g.add((iri[sit['constituentRef']], GUFO.standsInQualifiedConstitution, x))
            elif kind == 'temporaryRelationship':
                rel = elements[sit['relationRef']]
                src_end, tgt_end = rel['properties']
                g.add((x, GUFO.concernsRelationshipType, iri[rel['id']]))
                g.add((iri[sit['sourceRef']], iri.get(src_end, GUFO.standsInQualifiedRelationship), x))
                g.add((x, iri.get(tgt_end, GUFO.concernsRelatedEndurant), iri[sit['targetRef']]))
            if sit.get('broughtAboutByRef'):
                g.add((iri[sit['broughtAboutByRef']], GUFO.broughtAbout, x))
            for e in sit.get('contributedToTriggerRefs', []):
                g.add((x, GUFO.contributedToTrigger, iri[e]))
        for link in instances.get('links', []):
            s, o = iri[link['sourceRef']], iri[link['targetRef']]
            if direction[link['relationRef']]:
                s, o = o, s
            g.add((s, iri[link['relationRef']], o))
        for value in instances.get('attributeValues', []):
            if 'valueLiteral' in value:
                rng = elements[elements[value['attributeRef']]['propertyType']]
                obj = Literal(value['valueLiteral'], datatype=XSD[name(rng)])
            else:
                obj = iri[value['valueRef']]
            g.add((iri[value['subjectRef']], iri[value['attributeRef']], obj))
        for point in instances.get('temporalValues', []):   # GEX-MAP-013
            g.add((iri[point['subjectRef']], GUFO[point['property']],
                   Literal(point['valueLiteral'], datatype=XSD[POINTS[point['property']]])))
    return g, pairs


def restriction(g, cls, prop, filler, low, high, inverse):
    on = prop
    if inverse:
        on = BNode()
        g.add((on, OWL.inverseOf, prop))
    def add(kind, n):
        node = BNode()
        g.add((cls, RDFS.subClassOf, node))
        g.add((node, RDF.type, OWL.Restriction))
        g.add((node, OWL.onProperty, on))
        g.add((node, OWL.onClass, filler))
        g.add((node, kind, Literal(n, datatype=XSD.nonNegativeInteger)))
    if high is not None and low == high:
        add(OWL.qualifiedCardinality, low)
    else:
        if low > 0:
            add(OWL.minQualifiedCardinality, low)
        if high is not None:
            add(OWL.maxQualifiedCardinality, high)


def split_disjointness(g):
    """Remove disjointness axioms; return (remaining graph, pairs, form problems)."""
    rest, pairs, problems = Graph(), set(), []
    drop = set()
    for s, o in g.subject_objects(OWL.disjointWith):
        pairs.add(frozenset((s, o)))
        drop.add((s, OWL.disjointWith, o))
    for node in g.subjects(RDF.type, OWL.AllDisjointClasses):
        head = g.value(node, OWL.members)
        members = list(Collection(g, head))
        if len(members) < 3:
            problems.append(f'AllDisjointClasses with {len(members)} members')
        pairs |= {frozenset((a, b)) for i, a in enumerate(members) for b in members[i + 1:]}
        drop |= {(node, RDF.type, OWL.AllDisjointClasses), (node, OWL.members, head)}
        cell = head
        while cell != RDF.nil:
            drop |= {(cell, RDF.first, g.value(cell, RDF.first)), (cell, RDF.rest, g.value(cell, RDF.rest))}
            cell = g.value(cell, RDF.rest)
    for t in g:
        if t not in drop:
            rest.add(t)
    return rest, pairs, problems


def project(binary, model_text, instance_text):
    with tempfile.TemporaryDirectory() as work:
        Path(work, 'request.json').write_text(json.dumps(dict(
            modelSource=model_text, instanceSource=instance_text,
            options=dict(profileRef=PROFILE, iriPolicy='name', enforceRules=False))), encoding='utf-8')
        out = subprocess.run([str(binary), '--json', 'ontouml-gufo-project', 'request.json'], cwd=work,
                             capture_output=True, check=True)
    return json.loads(out.stdout)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--binary', type=Path,
                        default=ROOT / 'target' / 'debug' / ('ontograph.exe' if os.name == 'nt' else 'ontograph'))
    args = parser.parse_args()
    manifest = json.loads((FIXTURES / 'cases.v1.json').read_text(encoding='utf-8'))
    failed = False
    for case in manifest['cases']:
        model_text = (FIXTURES / case['model']).read_text(encoding='utf-8')
        instance_text = (FIXTURES / case['instances']).read_text(encoding='utf-8')
        report = project(args.binary.resolve(), model_text, instance_text)
        want, want_pairs = expected(json.loads(model_text), json.loads(instance_text))
        got = Graph().parse(data=report['turtle'], format='nt')
        got_rest, got_pairs, problems = split_disjointness(got)
        same = isomorphic(got_rest, want)
        line = dict(caseRef=case['caseRef'], ontographTriples=len(got), oracleTriplesExDisjointness=len(want),
                    nonDisjointnessIsomorphic=same, disjointPairsEqual=got_pairs == want_pairs,
                    disjointPairs=len(want_pairs), formProblems=problems)
        if not same:
            _, only_want, only_got = graph_diff(to_canonical_graph(want), to_canonical_graph(got_rest))
            line['onlyOracle'] = sorted(' '.join(x.n3() for x in t) for t in only_want)
            line['onlyOntoGraph'] = sorted(' '.join(x.n3() for x in t) for t in only_got)
        if got_pairs != want_pairs:
            line['pairsOnlyOracle'] = sorted(sorted(map(str, p)) for p in want_pairs - got_pairs)
            line['pairsOnlyOntoGraph'] = sorted(sorted(map(str, p)) for p in got_pairs - want_pairs)
        ok = same and got_pairs == want_pairs and not problems
        failed |= not ok
        print(json.dumps(line, indent=1))
    sys.exit(1 if failed else 0)


if __name__ == '__main__':
    main()
