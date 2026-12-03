#!/usr/bin/env python3
"""Write the NINE-1 C1-N frozen expectations (#3806).

Writes specs/ontouml/nine-1-expectations.v1.json from files in this repository and
the constants below. `--check` fails when the file is stale. Profile v2
(scripts/build_nine1_profile.py) binds this file by digest; profile v1 stays the
C0-N evidence (owner decision NINE1-D2).

Optional verification (run before freezing and whenever a pin changes):
  --verify-upstream --gufo PATH --owlready-java PATH
      recomputes, on the upstream gUFO example Turtle at the pin, the gufoshapes
      result (pySHACL, advanced, inference none, data = gufo.ttl + example, as the
      upstream examples/tests/test_examples.py does) and the Pellet result
      (owlready2), and checks them against the frozen values.
  --verify-docs-pack PATH
      recomputes the difference-classification baseline from an ontograph-docs
      checkout's research/ontouml-to-gufo-check/diffs and checks it.

Nothing here is reviewed or endorsed by Giancarlo Guizzardi or NEMO. Sign-off is
Max Barrass's recorded owner decision; there is no external reviewer.
"""
import argparse
import hashlib
import json
import sys
import tempfile
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'specs' / 'ontouml' / 'nine-1-expectations.v1.json'
CASES = ROOT / 'fixtures' / 'gufo-examples-ontouml' / 'cases.v1.json'
ORACLES = ROOT / 'specs' / 'ontouml' / 'gufo-nine-examples' / 'frozen-oracles.json'
REVIEWED = ROOT / 'fixtures' / 'gufo-examples-ontouml' / 'reviewed-differences.v1.json'
PROFILE_V1 = ROOT / 'specs' / 'ontouml' / 'nine-1-profile.v1.json'
RUNNER = ROOT / 'scripts' / 'run_gufo_examples_ontouml.py'
TABLE3 = ROOT / 'fixtures' / 'ontouml-ufo-rules' / 'table3-instantiation' / 'invalid-07-with-instantiation' / 'model.json'

STANDING = "decided under Max's standing instruction 2026-12-02"

# Rule IDs the OntoGraph UFO rules must report per case (the pitfall each invalid
# upstream example illustrates). Valid cases report none.
EXPECTED_RULES = {
    '01-endurant-types': [], '02-objects-and-parts': [], '03-qualities': [], '04-relators': [],
    '05-events': [], '06-situations': [], '07-higher-order-types': [],
    'invalid-01-endurant-types': ['OG-UFO-KIND-SUPERTYPE', 'OG-UFO-RIGID-UNDER-ANTIRIGID'],
    'invalid-07-higher-order-types': ['OG-UFO-PARTITION-DISJOINT'],
}
ORACLE_CASE = {
    '01-endurant-types': 'EXT-GUFO-001-ENDURANT-TYPES',
    '02-objects-and-parts': 'EXT-GUFO-002-OBJECTS-AND-PARTS',
    '03-qualities': 'EXT-GUFO-003-QUALITIES',
    '04-relators': 'EXT-GUFO-004-RELATORS',
    '05-events': 'EXT-GUFO-005-EVENTS',
    '06-situations': 'EXT-GUFO-006-SITUATIONS',
    '07-higher-order-types': 'EXT-GUFO-007-HIGHER-ORDER-TYPES',
    'invalid-01-endurant-types': 'EXT-GUFO-008-INVALID-ENDURANT-TYPES',
    'invalid-07-higher-order-types': 'EXT-GUFO-009-INVALID-HIGHER-ORDER-TYPES',
}

# Pellet (owlready2 0.51, Java 25) on gufo.ttl + the upstream example Turtle at the
# pin, computed 2026-12-02 and re-checked by --verify-upstream. Upstream asserts an
# empty list for valid examples only; for the invalid examples the empty list is
# OntoGraph's own frozen observation.
PELLET_UNSATISFIABLE = {case: [] for case in ORACLE_CASE}

# Difference classification of the 27 Nov 2026 run (ontograph-docs commit below),
# per case: counts and the sha256 of the sorted [side, s, p, o, reason] rows (notes
# excluded, so a reworded note does not change it). Regression baseline for #3809.
DOCS_COMMIT = '94dd4c2b81dd88d00c5813e5c419f3daa8dfb498'
DIFF_BASELINE = {'01-endurant-types': {'classificationSha256': 'sha256:498d0de20f8bd1f030eaee8e4a079c25b9b1bd5efee25f721b10677f83780eb1',
                       'extra': 5,
                       'matched': 57,
                       'missing': 32,
                       'reasons': {'extra': {'ANNOTATION': 4, 'ONTOLOGY-HEADER': 1},
                                   'missing': {'ANNOTATION': 21,
                                               'INSTANCE-NOT-IN-PROSE': 8,
                                               'ONTOLOGY-HEADER': 3}},
                       'unclassified': 0},
 '02-objects-and-parts': {'classificationSha256': 'sha256:b2b0a24319186257191306e256ff987cf3afabde7cff3c48e5660df5c928b8cf',
                          'extra': 52,
                          'matched': 95,
                          'missing': 58,
                          'reasons': {'extra': {'ANNOTATION': 21,
                                                'AXIOM-FORM-DIFFERENCE': 16,
                                                'ONTOLOGY-HEADER': 1,
                                                'UFO-DERIVED-AXIOM': 14},
                                      'missing': {'ANNOTATION': 37,
                                                  'AXIOM-FORM-DIFFERENCE': 12,
                                                  'INSTANCE-NOT-IN-PROSE': 6,
                                                  'ONTOLOGY-HEADER': 3}},
                          'unclassified': 0},
 '03-qualities': {'classificationSha256': 'sha256:59dddc12835aa2b52bd441baadc040536c93ec27a849f3b1c0efffaf01cc5884',
                  'extra': 59,
                  'matched': 81,
                  'missing': 44,
                  'reasons': {'extra': {'ANNOTATION': 18,
                                        'ONTOLOGY-HEADER': 1,
                                        'ONTOUML-STEREOTYPE-REQUIRED': 3,
                                        'STRUCTURALLY-EQUAL': 15,
                                        'UFO-DERIVED-AXIOM': 22},
                              'missing': {'ANNOTATION': 21,
                                          'ENTAILED-BY-ONTOGRAPH': 5,
                                          'ONTOLOGY-HEADER': 3,
                                          'STRUCTURALLY-EQUAL': 15}},
                  'unclassified': 0},
 '04-relators': {'classificationSha256': 'sha256:d3ea4772e0d2d3c45dd1afb65a2d4a054da7eabc5304b11eb178fc039ba7c884',
                 'extra': 36,
                 'matched': 80,
                 'missing': 24,
                 'reasons': {'extra': {'ANNOTATION': 13,
                                       'ONTOLOGY-HEADER': 1,
                                       'ONTOUML-STEREOTYPE-REQUIRED': 6,
                                       'UFO-DERIVED-AXIOM': 16},
                             'missing': {'ANNOTATION': 17, 'ENTAILED-BY-ONTOGRAPH': 4, 'ONTOLOGY-HEADER': 3}},
                 'unclassified': 0},
 '05-events': {'classificationSha256': 'sha256:35a367b0803cdf8231cb46a3cd4ac993d5414988209181ecc9079d38210f776e',
               'extra': 25,
               'matched': 61,
               'missing': 28,
               'reasons': {'extra': {'ANNOTATION': 18,
                                     'ONTOLOGY-HEADER': 1,
                                     'ONTOUML-STEREOTYPE-REQUIRED': 1,
                                     'REVIEWED-MODELLING-DIFFERENCE': 4,
                                     'UFO-DERIVED-AXIOM': 1},
                           'missing': {'ANNOTATION': 23,
                                       'ENTAILED-BY-ONTOGRAPH': 1,
                                       'ONTOLOGY-HEADER': 3,
                                       'REVIEWED-MODELLING-DIFFERENCE': 1}},
               'unclassified': 0},
 '06-situations': {'classificationSha256': 'sha256:e44b9dfe44fdc6d2e91fc3c9193d4840cbdee5da55aaffbad053609ea8c93fe1',
                   'extra': 39,
                   'matched': 97,
                   'missing': 40,
                   'reasons': {'extra': {'ANNOTATION': 28,
                                         'ONTOLOGY-HEADER': 1,
                                         'ONTOUML-STEREOTYPE-REQUIRED': 1,
                                         'UFO-DERIVED-AXIOM': 9},
                               'missing': {'ANNOTATION': 36,
                                           'ONTOLOGY-HEADER': 3,
                                           'REVIEWED-MODELLING-DIFFERENCE': 1}},
                   'unclassified': 0},
 '07-higher-order-types': {'classificationSha256': 'sha256:63c1e4941361eda9dfc8a8efe632a67e0a6100e64b787a259cf9eb2dad2b3f97',
                           'extra': 8,
                           'matched': 56,
                           'missing': 10,
                           'reasons': {'extra': {'ANNOTATION': 4,
                                                 'ONTOLOGY-HEADER': 1,
                                                 'ONTOUML-STEREOTYPE-REQUIRED': 3},
                                       'missing': {'ANNOTATION': 7, 'ONTOLOGY-HEADER': 3}},
                           'unclassified': 0},
 'invalid-01-endurant-types': {'classificationSha256': 'sha256:9a8741ed112684147e21faf350fc29da0073497e95c1367160e812bd6603d1c9',
                               'extra': 47,
                               'matched': 14,
                               'missing': 6,
                               'reasons': {'extra': {'ANNOTATION': 11,
                                                     'INVALID-CASE-SCOPE': 24,
                                                     'ONTOLOGY-HEADER': 1,
                                                     'UFO-DERIVED-AXIOM': 11},
                                           'missing': {'ANNOTATION': 1,
                                                       'INSTANCE-NOT-IN-PROSE': 3,
                                                       'ONTOLOGY-HEADER': 2}},
                               'unclassified': 0},
 'invalid-07-higher-order-types': {'classificationSha256': 'sha256:a9ab9dd59edc8af4a33eb9a79a03c5fd97ab004d02d680d2e9a426c54c9536c2',
                                   'extra': 52,
                                   'matched': 21,
                                   'missing': 4,
                                   'reasons': {'extra': {'ANNOTATION': 13,
                                                         'INVALID-CASE-SCOPE': 26,
                                                         'ONTOLOGY-HEADER': 1,
                                                         'ONTOUML-STEREOTYPE-REQUIRED': 3,
                                                         'REVIEWED-MODELLING-DIFFERENCE': 1,
                                                         'UFO-DERIVED-AXIOM': 8},
                                               'missing': {'ANNOTATION': 1,
                                                           'AXIOM-FORM-DIFFERENCE': 1,
                                                           'ONTOLOGY-HEADER': 2}},
                                   'unclassified': 0}}

# Judgements on difference rows that are not mechanical. Each row is decided under
# Max's standing instruction with its reasoning and fallback.
JUDGEMENTS = [
    {
        'id': 'NINE1-J1', 'caseRef': 'invalid-07-higher-order-types', 'reason': 'REVIEWED-MODELLING-DIFFERENCE',
        'rows': [['extra', '<https://purl.org/nemo/gufo-examples/higher-order-types-invalid#AnimalSpecies>',
                  '<http://purl.org/nemo/gufo#categorizes>',
                  '<https://purl.org/nemo/gufo-examples/higher-order-types-invalid#Animal>']],
        'decision': 'accept',
        'reasoning': ('OntoUML cannot add a member to a disjoint generalization set while omitting only the OWL '
                      'disjointness, so the pitfall is a second, non-disjoint set with the same categorizer; under the '
                      'profile rule that set projects to gufo:categorizes. The pitfall itself (missing disjointness) is '
                      'still detected: gufoshapes non-conformance and OG-UFO-PARTITION-DISJOINT.'),
        'fallback': 'A later profile version may encode the pitfall differently; this row is then re-decided there.',
    },
    {
        'id': 'NINE1-J2', 'caseRef': '05-events', 'reason': 'REVIEWED-MODELLING-DIFFERENCE',
        'rows': [
            ['missing', '<https://purl.org/nemo/gufo-examples/events#JordanLee>',
             '<https://purl.org/nemo/gufo-examples/events#participatedInMatch>',
             '<https://purl.org/nemo/gufo-examples/events#JordanLeeParticipationInFinal>'],
            ['extra', '<https://purl.org/nemo/gufo-examples/events#JordanLee>',
             '<http://purl.org/nemo/gufo#participatedIn>',
             '<https://purl.org/nemo/gufo-examples/events#JordanLeeParticipationInFinal>'],
            ['extra', '<https://purl.org/nemo/gufo-examples/events#JordanLeeParticipationInFinal>',
             '<http://www.w3.org/1999/02/22-rdf-syntax-ns#type>',
             '<https://purl.org/nemo/gufo-examples/events#MatchParticipation>'],
            ['extra', '<https://purl.org/nemo/gufo-examples/events#MatchParticipation>',
             '<http://www.w3.org/1999/02/22-rdf-syntax-ns#type>', '<http://www.w3.org/2002/07/owl#Class>'],
            ['extra', '<https://purl.org/nemo/gufo-examples/events#MatchParticipation>',
             '<http://www.w3.org/2000/01/rdf-schema#subClassOf>', '<http://purl.org/nemo/gufo#Participation>'],
        ],
        'decision': 'accept',
        'reasoning': ('OntoUML has no instance level, so the reified participation is an «event» class '
                      'MatchParticipation (projected as a subclass of gufo:Participation) and the player is linked with '
                      'gufo:participatedIn, rather than the page\'s participatedInMatch, whose range :Match would also '
                      'classify the participation as a Match. The same participation is stated in the OntoUML encoding. '
                      'Whether the upstream range was intended is not put to NEMO; this decision does not depend on it.'),
        'fallback': ('If Max wants the upstream property name, add a named relation in a later profile version and '
                     're-freeze; NINE-1 results are unaffected.'),
    },
    {
        'id': 'NINE1-J3', 'caseRef': '06-situations', 'reason': 'REVIEWED-MODELLING-DIFFERENCE',
        'rows': [['missing', '<https://purl.org/nemo/gufo-examples/situations#SepsisAlert20240202>',
                  '<http://purl.org/nemo/gufo#hasBeginPointInXSDDateTimeStamp>',
                  '"2024-02-02T14:05:00Z"^^<http://www.w3.org/2001/XMLSchema#dateTimeStamp>']],
        'decision': 'claim limit',
        'reasoning': ('Case 06 situations are instance records only (owner decision NINE1-D4); the begin point of '
                      'the alert situation is not produced. Stated as a limit, not accepted as equivalent.'),
        'fallback': 'A later profile version that models situation temporal facts closes the limit.',
    },
    {
        'id': 'NINE1-J4', 'caseRef': '*', 'reason': 'INSTANCE-NOT-IN-PROSE',
        'rows': '17 rows: 01-endurant-types 8 (AcmeUniversity, Bob, Carol), 02-objects-and-parts 6 (Car001 wheels, Car002), invalid-01-endurant-types 3 (Dana)',
        'decision': 'claim limit',
        'reasoning': ('The three models are authored from the example prose (the cases file records readUpstreamTurtle '
                      'false for 01, 02 and invalid-01). '
                      'Adding individuals that appear only in the upstream Turtle would make the models partly '
                      'copied from the expected answer. These rows are stated as a limit and counted in the baseline.'),
        'fallback': ('A labelled instance-data revision taken from the upstream Turtle, in a later profile version '
                     'with fresh evidence.'),
    },
    {
        'id': 'NINE1-J5', 'caseRef': 'invalid-07-higher-order-types', 'reason': 'model content',
        'rows': [],
        'decision': 'keep the NINE-1 model without an «instantiation» relation',
        'reasoning': ('The upstream invalid example has no instantiation statement, and «instantiation» is checked '
                      'separately by the supplementary fixture below, which is not part of the NINE-1 claim.'),
        'fallback': 'Add the relation in a new profile version with fresh evidence.',
    },
]


def sha(path):
    return 'sha256:' + hashlib.sha256(Path(path).read_bytes()).hexdigest()


def ref(path):
    return {'path': Path(path).relative_to(ROOT).as_posix(), 'sha256': sha(path)}


def load(path):
    return json.loads(Path(path).read_text(encoding='utf-8'))


def classification(rows):
    cl = sorted([r['side'], *r['triple'], r['reason']] for r in rows)
    return 'sha256:' + hashlib.sha256(json.dumps(cl, separators=(',', ':'), ensure_ascii=False).encode()).hexdigest()


SHACL_FIELDS = ('focusNode', 'constraintComponent', 'resultPath', 'value', 'message')


def shacl_key(sig):
    return {k: sig[k] for k in SHACL_FIELDS}


def shacl_tuple(sig):
    """Comparison key: the message loses angle brackets, which pySHACL versions add or drop around IRIs."""
    return tuple((sig[k] or '').replace('<', '').replace('>', '') if k == 'message' else sig[k] for k in SHACL_FIELDS)


def build():
    cases = load(CASES)['cases']
    oracles = {c['caseRef']: c for c in load(ORACLES)['cases']}
    profile = load(PROFILE_V1)
    in_relations = set(profile['constructs']['inProfile'].get('relationStereotypes', []))
    reviewed = load(REVIEWED)['entries']
    if sorted(c['caseRef'] for c in cases) != sorted(EXPECTED_RULES):
        raise SystemExit('cases file and EXPECTED_RULES disagree')
    out_cases = []
    for case in cases:
        name = case['caseRef']
        oracle = oracles[ORACLE_CASE[name]]
        valid = case['expectedValid']
        if valid != (not EXPECTED_RULES[name]) or valid != oracle['shaclConforms']:
            raise SystemExit(f'{name}: validity, rules and gufoshapes oracle disagree')
        base = DIFF_BASELINE[name]
        out_cases.append({
            'caseRef': name,
            'oracleCaseRef': ORACLE_CASE[name],
            'expectedValid': valid,
            'constructProfile': {'option': 'NINE-1', 'outsideFindings': 0},
            'ufoRules': {'expected': EXPECTED_RULES[name], 'exact': True,
                         'status': 'projected' if valid else 'rejected (enforceRules true); projected-with-findings when enforceRules is false'},
            'gufoshapes': {
                'conforms': oracle['shaclConforms'],
                'results': [shacl_key(s) for s in oracle['shaclSignatures']],
                'compare': ('multiset of (focusNode, constraintComponent, resultPath, value, message); messages are '
                            'compared after removing angle brackets, which pySHACL versions add or drop around IRIs in '
                            'SPARQL messages'),
                'source': 'frozen-oracles.json shaclSignatures (upstream output at the pin), re-checked by --verify-upstream',
            },
            'pellet': {
                'consistent': oracle['owlConsistent'],
                'unsatisfiableClasses': PELLET_UNSATISFIABLE[name],
                'source': ('upstream examples/tests/test_examples.py asserts consistent and no unsatisfiable classes'
                           if valid else
                           'upstream asserts consistency only; the empty unsatisfiable list is OntoGraph\'s frozen Pellet observation on the upstream invalid Turtle'),
            },
            'entailments': {'count': len(oracle['entailments']),
                            'positive': sum(1 for e in oracle['entailments'] if e['expected']),
                            'forbidden': sum(1 for e in oracle['entailments'] if not e['expected']),
                            'source': 'frozen-oracles.json (bound by digest)'},
            'queries': {q['name']: len(q['rows']) for q in oracle['queries']},
            'differenceBaseline': {**base, 'reviewedEntries': sum(1 for e in reviewed if e['caseRef'] == name)},
        })
    table3 = load(TABLE3)
    used = sorted({e.get('stereotype') for e in table3['elements']
                   if e.get('type', '').endswith('Relation') and e.get('stereotype') and e['stereotype'] not in in_relations})
    return {
        'schemaVersion': 'ontograph.nine1.expectations.v1',
        'profile': 'NINE-1',
        'issue': 3806,
        'epic': 3801,
        'statement': ('C1-N frozen expected results for NINE-1, fixed before the #3808 run. Derived from the gUFO usage '
                      'examples published by Giancarlo Guizzardi and NEMO at the gUFO pin; not reviewed or endorsed '
                      'by them. Sign-off is Max Barrass\'s recorded owner decision; there is no external reviewer. '
                      'Written by scripts/build_nine1_expectations.py.'),
        'inputs': {
            'cases': ref(CASES), 'oracles': ref(ORACLES), 'classifiedDifferences': ref(REVIEWED),
            'profileV1': ref(PROFILE_V1), 'runner': ref(RUNNER),
        },
        'gufoPin': profile['pins']['gufo'],
        'passRule': ('The #3808 run meets these expectations when, for every case: the UFO rule IDs equal ufoRules.expected; '
                     'with constructProfile NINE-1 there are no OG-PROFILE-OUTSIDE findings; the gufoshapes result set and '
                     'conformance equal gufoshapes; Pellet consistency and unsatisfiable classes equal pellet; every '
                     'frozen entailment and query row holds; and the difference classification equals differenceBaseline '
                     '(unclassified 0). Any other result is a C3-N finding to explain, not a re-freeze.'),
        'cases': out_cases,
        'differenceBaselineSource': {
            'repository': 'https://github.com/governance-foundation/ontograph-docs',
            'commit': DOCS_COMMIT, 'path': 'research/ontouml-to-gufo-check/diffs',
            'run': '2026-11-27 (ontograph-docs commit time 2026-11-27T12:03:35+11:00)',
            'classification': 'sha256 of the JSON array of sorted [side, subject, predicate, object, reason] rows',
            'note': ('A regression baseline, not an upstream oracle. The owner decisions recorded since (D5 reword) '
                     'change only model descriptions and difference notes, which are not in the projected gUFO.'),
        },
        'judgements': [{**j, 'decidedUnder': STANDING} for j in JUDGEMENTS],
        'claimLimits': [
            'Case 06 situations are instance records only; situation types and temporal facts are not claimed (NINE1-D4, NINE1-J3).',
            'Individuals that appear only in the upstream Turtle are not modelled (NINE1-J4).',
        ],
        'supplementary': {
            'note': 'Not part of the NINE-1 claim: the fixture uses relation stereotypes outside the profile.',
            'fixture': ref(TABLE3),
            'outsideRelationStereotypes': used,
            'expectedRules': ['OG-UFO-INSTANTIATION-GENSET', 'OG-UFO-PARTITION-DISJOINT'],
            'source': 'fixtures/ontouml-ufo-rules/table3-instantiation/README.md',
        },
    }


def render(doc):
    return json.dumps(doc, indent=2, ensure_ascii=False) + '\n'


def verify_upstream(doc, gufo, java):
    import owlready2
    import pyshacl
    import rdflib
    owlready2.JAVA_EXE = java
    pin = doc['gufoPin']
    oracles = {c['caseRef']: c for c in load(ORACLES)['cases']}
    if sha(gufo / 'gufo.ttl') != pin['ontology']['sha256']:
        raise SystemExit('gufo.ttl does not match the pin')
    shapes = rdflib.Graph().parse(gufo / 'examples' / 'common' / 'gufoshapes.ttl', format='turtle')
    SH = rdflib.Namespace('http://www.w3.org/ns/shacl#')
    bad = []
    for case in doc['cases']:
        oracle = oracles[case['oracleCaseRef']]
        data = rdflib.Graph()
        data.parse(gufo / 'gufo.ttl', format='turtle')
        data.parse(gufo / oracle['source']['upstreamPath'], format='turtle')
        conforms, report, _ = pyshacl.validate(data, shacl_graph=shapes, inference='none', advanced=True)
        got = Counter()
        for r in report.subjects(rdflib.RDF.type, SH.ValidationResult):
            val = (lambda p: None if report.value(r, p) is None else str(report.value(r, p)))
            got[shacl_tuple({'focusNode': val(SH.focusNode), 'constraintComponent': val(SH.sourceConstraintComponent),
                             'resultPath': val(SH.resultPath), 'value': val(SH.value),
                             'message': val(SH.resultMessage)})] += 1
        want = Counter(shacl_tuple(x) for x in case['gufoshapes']['results'])
        if bool(conforms) != case['gufoshapes']['conforms'] or got != want:
            bad.append(f"{case['caseRef']}: gufoshapes differs")
        with tempfile.TemporaryDirectory() as tmp:
            merged = Path(tmp) / 'merged.owl'
            data.serialize(destination=str(merged), format='xml')
            world = owlready2.World()
            world.get_ontology(f'file://{merged}').load()  # owlready2 opens the text after file:// as a path
            try:
                owlready2.sync_reasoner_pellet(world, infer_property_values=False,
                                               infer_data_property_values=False, debug=0)
                consistent = True
                unsat = sorted(c.iri for c in world.classes()
                               if c is not owlready2.Nothing and owlready2.Nothing in c.equivalent_to)
            except owlready2.OwlReadyInconsistentOntologyError:
                consistent, unsat = False, None
        if consistent != case['pellet']['consistent'] or unsat != case['pellet']['unsatisfiableClasses']:
            bad.append(f"{case['caseRef']}: Pellet differs (consistent={consistent}, unsatisfiable={unsat})")
    return bad


def verify_docs_pack(path):
    bad = []
    for name, base in DIFF_BASELINE.items():
        d = load(Path(path) / 'research' / 'ontouml-to-gufo-check' / 'diffs' / f'{name}.diff.json')
        got = {k: d[k] for k in ('matched', 'missing', 'extra', 'unclassified', 'reasons')}
        got['classificationSha256'] = classification(d['rows'])
        if got != base:
            bad.append(f'{name}: difference baseline differs')
    return bad


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--check', action='store_true')
    ap.add_argument('--verify-upstream', action='store_true')
    ap.add_argument('--gufo', type=Path)
    ap.add_argument('--owlready-java')
    ap.add_argument('--verify-docs-pack', type=Path)
    args = ap.parse_args()
    doc = build()
    text = render(doc)
    problems = []
    if args.check:
        if not OUT.exists() or OUT.read_text(encoding='utf-8') != text:
            problems.append(f'{OUT.relative_to(ROOT).as_posix()} is stale; run scripts/build_nine1_expectations.py')
    else:
        OUT.write_text(text, encoding='utf-8', newline='\n')
    if args.verify_upstream:
        if not args.gufo or not args.owlready_java:
            raise SystemExit('--verify-upstream needs --gufo and --owlready-java')
        problems += verify_upstream(doc, args.gufo, args.owlready_java)
    if args.verify_docs_pack:
        problems += verify_docs_pack(args.verify_docs_pack)
    for p in problems:
        print(p, file=sys.stderr)
    if problems:
        return 1
    print(f'{OUT.relative_to(ROOT).as_posix()}: {"current" if args.check else "written"}; {len(doc["cases"])} cases')
    return 0


if __name__ == '__main__':
    sys.exit(main())
