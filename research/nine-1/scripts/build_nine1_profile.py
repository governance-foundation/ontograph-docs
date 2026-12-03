"""Write the NINE-1 profile and claim boundary (issue #3803, epic #3801).

The profile pins down, in one file, what the first narrow OntoUML-to-gUFO
claim (NINE-1) is about:

* the nine cases, with their model and instance SHA-256 digests;
* the OntoUML constructs in profile, taken from the committed construct list
  (#3802, scripts/build_nine1_construct_list.py), which is first checked not to
  be stale against the models;
* the source schema (OntoUML exchange schema 1.0.2), against which every model
  is validated here;
* the gUFO pin, gufoshapes as shipped in that pin, and the tool versions;
* the constructs outside the profile (which must fail closed, proven by #3804),
  derived from the OntoUML metamodel enumerations and the exchange schema
  element types minus what the construct list records as used;
* the claim boundary: round trip (C5-N) not claimed, Windows only for C6-N,
  and the draft claim wording from the conformance plan.

Nothing in the in-profile or out-of-profile lists is typed by hand: they come
from the files named in the output, and an unknown schema element type or
construct-list dimension stops the script.

Profile v2 (#3806, owner decision NINE1-D2) is written alongside: v1 plus the
binding of the frozen C1-N expectations (scripts/build_nine1_expectations.py,
which must be current) and a pointer to v1, which stays the C0-N evidence.

Usage:
  python scripts/build_nine1_profile.py              write v1 and v2
  python scripts/build_nine1_profile.py --check      fail if the committed JSON is stale
  python scripts/build_nine1_profile.py --gufo PATH  also require the gUFO checkout at PATH
      to be at the pinned commit with the pinned gufo.ttl and gufoshapes bytes

Needs PyYAML and jsonschema (schema validation).  Exit status 1 on any failure.
"""
import argparse
import hashlib
import json
import subprocess
import sys
from collections import Counter
from pathlib import Path

import jsonschema
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import build_nine1_construct_list as construct_list  # noqa: E402
import build_nine1_expectations as expectations  # noqa: E402

OUTPUT = 'specs/ontouml/nine-1-profile.v1.json'
SCHEMA = 'ontograph.nine1.profile.v1'
OUTPUT_V2 = 'specs/ontouml/nine-1-profile.v2.json'
SCHEMA_V2 = 'ontograph.nine1.profile.v2'
STANDING_FALLBACK = ('Fallback: if Max withdraws this, the gate reverts to pending in a new profile version; '
                     'the frozen expectations do not change.')
CONSTRUCT_LIST = construct_list.OUTPUT
CASES = construct_list.FIXTURES + '/cases.v1.json'
CLASSIFIED_DIFFERENCES = construct_list.FIXTURES + '/reviewed-differences.v1.json'
EXCHANGE_SCHEMA = 'schemas/external/ontouml/ontouml-schema-v1.0.2.yaml'
EXCHANGE_MANIFEST = 'schemas/external/ontouml/ontouml-schema-v1.0.2.manifest.json'
METAMODEL_INVENTORY = 'fixtures/ontouml-metamodel-reconciliation/inventory.v1.json'
JENA_PIN = 'fixtures/gufo-interoperability/shacl-sparql/apache-jena-6.2.0.tool-pin.json'
INSTANCES_SCHEMA = 'ontograph.gufo.ontouml-examples.instances.v1'
PLAN = 'https://github.com/governance-foundation/ontograph-research/blob/main/docs/conformance-plan.md'
TOOLS_RECORD = 'ontograph-docs research/ontouml-to-gufo-check/expected.json (run completed 27 November 2026, 07:05:47 Australia/Sydney)'

GUFO = {
    'repository': 'https://github.com/nemo-ufes/gufo',
    'commit': 'f4122544133544eb4c6c467ba316302ab20b754a',
    'ontology': {'path': 'gufo.ttl',
                 'sha256': 'sha256:0eb67c085a9ebf3bd559b1f19ca32cc9be1f4fd2d7f604eb7dfd92843f8dcc66'},
    'gufoshapes': {'path': 'examples/common/gufoshapes.ttl',
                   'sha256': 'sha256:84b56419cca76dd6b91ff368061706915f73ff75726b0f2a20a48a9d7b100033',
                   'note': 'gufoshapes as shipped inside the gUFO pin, not the separate nemo-ufes/gufoshapes repository.'},
    'licence': 'CC-BY-4.0',
}

# Exchange-schema element types that carry model semantics, versus diagram
# presentation and the container.  A schema element type in neither set stops
# the script, so a new schema type cannot slip past the profile silently.
SEMANTIC_ELEMENT_TYPES = ('Anchor', 'BinaryRelation', 'Class', 'Generalization', 'GeneralizationSet',
                          'Literal', 'NaryRelation', 'Note', 'Package', 'Property')
PRESENTATION_OR_CONTAINER_TYPES = ('AnchorView', 'BinaryRelationView', 'ClassView', 'Diagram', 'Diamond',
                                   'GeneralizationSetView', 'GeneralizationView', 'NaryRelationView', 'NoteView',
                                   'PackageView', 'Path', 'Project', 'Rectangle', 'Text')

# Construct-list union dimensions and the metamodel enumeration (if any) that
# gives their complement.  Every union dimension must be named here.
UNION_DIMENSIONS = {
    'classStereotypes': 'ClassStereotype',
    'relationStereotypes': 'RelationStereotype',
    'classOntologicalNatures': 'OntologicalNature',
    'relationEndAggregationKinds': 'AggregationKind',
    'classOrders': None,
    'generalizationSetKinds': None,
    'attributeTypeStereotypes': None,
    'attributeMultiplicities': None,
    'relationEndTypedBy': None,
    'relationEndMultiplicities': None,
    'temporalProperties': None,
    'elementCounts': None,
}

# Boolean features the construct list counts per case: true anywhere in the
# nine models puts "true" in profile; never true puts it outside.
FLAG_FEATURES = {'class': 'classFlagsTrue', 'relation': 'relationFlagsTrue', 'property': 'propertyFlagsTrue'}

CLAIM_WORDING = (
    'For the nine gUFO usage examples at gUFO commit `f412254`, modelled in OntoUML, OntoGraph build B '
    '(source commit S, binary digest D) generates gUFO that conforms to the gufoshapes shipped in that pin '
    'under pySHACL and Apache Jena, is consistent under Pellet, meets the recorded entailment and query '
    'expectations, and rejects both invalid examples for the expected UFO reasons. Differences from the '
    'upstream Turtle are classified and listed. This is a profile-qualified claim about these nine models '
    'only. It is not a claim of comprehensive OntoUML semantics, of round trip, or of review or endorsement '
    'by the gUFO authors.'
)

# Max Barrass's owner decisions on the questions the first profile left open
# (NINE1-D1..D6), recorded on 2 December 2026, 11:00 PM Australia/Melbourne.
DECIDED = {'decidedBy': 'Max Barrass (owner decision)', 'decidedOn': '2026-12-02T23:00:00+11:00'}
OWNER_DECISIONS = [
    dict(id='NINE1-D1', issue=3804,
         question='Fail-closed granularity for a construct outside the profile.',
         decision=('A construct outside the profile gets a typed, addressable diagnostic and the rest of the model is '
                   'still transformed. Nothing is silently dropped.'), **DECIDED),
    dict(id='NINE1-D2', issue=3806,
         question='How C1-N binds the frozen expectations digest.',
         decision=('The #3806 frozen expectations are bound in a new profile, nine-1-profile.v2. This v1 profile stays '
                   'the C0-N evidence.'), **DECIDED),
    dict(id='NINE1-D3', issue=3803,
         question='How a successor tool version is adopted.',
         decision='A successor tool can only be adopted through a new profile version with fresh evidence.', **DECIDED),
    dict(id='NINE1-D4', issue=3803,
         question='The situation stereotype and nature are outside the profile; case 06 has situations only as instance records.',
         decision=('Accepted. Case 06 models situations only as instance records (situation individuals in the OntoGraph '
                   'instance file), and the claim states this as a limit.'), **DECIDED),
    dict(id='NINE1-D5', issue=3806,
         question='Legacy "NEMO review pending" text in the fixtures.',
         decision=('Reworded now: there are no external reviewers and sign-off is Max\'s decision. Every digest that covers '
                   'the text is refreshed: construct list, profile and the ontograph-docs pack.'), **DECIDED),
    dict(id='NINE1-D6', issue=3803,
         question='When C0-N is recorded as passed.',
         decision='C0-N passes only after #3804 (the fail-closed proof) as well as #3803.', **DECIDED),
]

def fail(message):
    raise SystemExit('nine-1 profile: ' + message)


def require(condition, message):
    if not condition:
        fail(message)


def file_ref(relative):
    raw = (ROOT / relative).read_bytes()
    return raw, {'path': relative, 'sha256': construct_list.digest(raw)}


def schema_element_types(schema):
    types = set()
    for name, definition in schema['$defs'].items():
        candidates = [definition.get('properties') or {}]
        candidates += [part.get('properties') or {} for part in definition.get('allOf', [])]
        for properties in candidates:
            const = (properties.get('type') or {}).get('const')
            if const is not None:
                require(const == name, 'schema $defs/' + name + ' declares type ' + const)
                types.add(const)
    return types


def validate_models(schema, rows):
    validator_class = jsonschema.validators.validator_for(schema)
    validator_class.check_schema(schema)
    validator = validator_class(schema)
    for row in rows:
        model = json.loads((ROOT / row['model']['path']).read_bytes().decode('utf-8'))
        errors = sorted(validator.iter_errors(model), key=lambda e: list(e.absolute_path))
        require(not errors, row['caseRef'] + ': model is not valid OntoUML exchange schema 1.0.2: '
                + (errors[0].message[:200] if errors else ''))
        instances = json.loads((ROOT / row['instances']['path']).read_bytes().decode('utf-8'))
        require(instances.get('schemaVersion') == INSTANCES_SCHEMA, row['caseRef'] + ': unexpected instance schema')
        require(instances.get('modelRef') == model['id'], row['caseRef'] + ': instances are bound to another model')


def build():
    # The construct list must be current for the models before it is bound here.
    current = construct_list.build()
    list_raw, list_ref = file_ref(CONSTRUCT_LIST)
    require(list_raw == (json.dumps(current, indent=2, ensure_ascii=False) + '\n').encode('utf-8'),
            CONSTRUCT_LIST + ' is stale; run scripts/build_nine1_construct_list.py')
    rows = current['cases']
    require(len(rows) == 9, 'expected nine cases, found ' + str(len(rows)))

    cases_raw, cases_ref = file_ref(CASES)
    require(cases_ref == current['source']['casesFile'], 'cases file differs from the construct list binding')
    cases_doc = json.loads(cases_raw.decode('utf-8'))
    require(GUFO['commit'].startswith(cases_doc['upstream']['commit']), 'cases file names another gUFO commit')
    pages = {c['caseRef']: c['upstream']['page'] for c in cases_doc['cases']}

    schema_raw, schema_ref = file_ref(EXCHANGE_SCHEMA)
    schema = yaml.safe_load(schema_raw.decode('utf-8'))
    manifest_raw, manifest_ref = file_ref(EXCHANGE_MANIFEST)
    manifest = json.loads(manifest_raw.decode('utf-8'))
    require(manifest['artifact']['sha256'] == schema_ref['sha256'].removeprefix('sha256:'),
            'exchange schema bytes differ from its manifest')
    require(schema.get('$id') == manifest['artifact']['schemaId'], 'exchange schema id differs from its manifest')
    validate_models(schema, rows)

    inventory_raw, inventory_ref = file_ref(METAMODEL_INVENTORY)
    inventory = json.loads(inventory_raw.decode('utf-8'))
    require(inventory['exchangeSchema']['sha256'] == schema_ref['sha256'].removeprefix('sha256:'),
            'metamodel inventory was reconciled against another exchange schema')
    enums = {e['metamodelEnum']: e['values'] for e in inventory['enumComparisons']}

    union = current['union']
    require(set(union) == set(UNION_DIMENSIONS), 'construct-list union dimensions changed: ' + ', '.join(sorted(set(union) ^ set(UNION_DIMENSIONS))))
    in_profile = {}
    outside = {}
    for dimension, enum in UNION_DIMENSIONS.items():
        used = sorted(union[dimension])
        in_profile[dimension] = used
        if enum is not None:
            # The construct list keeps aggregation kinds in the exchange spelling (upper case).
            upper = dimension == 'relationEndAggregationKinds'
            values = sorted(v.upper() if upper else v for v in enums[enum])
            unknown = sorted(set(used) - set(values))
            require(not unknown, dimension + ' uses values outside metamodel ' + enum + ': ' + ', '.join(unknown))
            outside[dimension] = sorted(set(values) - set(used))
    in_profile['elementTypes'] = in_profile.pop('elementCounts')

    schema_types = schema_element_types(schema)
    unclassified = sorted(schema_types - set(SEMANTIC_ELEMENT_TYPES) - set(PRESENTATION_OR_CONTAINER_TYPES))
    require(not unclassified, 'exchange schema element types not classified: ' + ', '.join(unclassified))
    require(set(SEMANTIC_ELEMENT_TYPES) | set(PRESENTATION_OR_CONTAINER_TYPES) <= schema_types,
            'classified element types missing from the exchange schema')
    require(set(in_profile['elementTypes']) <= set(SEMANTIC_ELEMENT_TYPES), 'models use a non-semantic element type')
    outside['elementTypes'] = sorted(set(SEMANTIC_ELEMENT_TYPES) - set(in_profile['elementTypes']))
    outside['propertyStereotypes'] = sorted(set(enums['PropertyStereotype'])
                                            - {s for r in rows for s in r['constructs']['propertyStereotypes']})
    in_profile['propertyStereotypes'] = sorted({s for r in rows for s in r['constructs']['propertyStereotypes']})

    flags_in, flags_out = {}, {}
    for owner, key in FLAG_FEATURES.items():
        names = sorted({n for r in rows for n in r['constructs'][key]})
        flags_in[owner] = [n for n in names if sum(r['constructs'][key][n] for r in rows) > 0]
        flags_out[owner] = [n for n in names if n not in flags_in[owner]]
    in_profile['flagsSetTrue'] = flags_in
    outside['flagsSetTrue'] = flags_out

    def used_anywhere(path):
        total = 0
        for r in rows:
            value = r['constructs']
            for part in path:
                value = value[part]
            total += value
        return total > 0

    features = {
        'relationsWithoutStereotype': ('relationsWithoutStereotype',),
        'generalizationSetCategorizer': ('generalizationSets', 'withCategorizer'),
        'classCustomProperties': ('classesWithCustomProperties',),
        'propertySubsettingOrRedefinition': ('propertiesWithSubsettingOrRedefinition',),
        'anonymousIndividuals': ('instanceData', 'anonymousIndividuals'),
        'situationIndividuals': ('instanceData', 'situationIndividuals'),
    }
    in_profile['features'] = sorted(k for k, p in features.items() if used_anywhere(p))
    outside['features'] = sorted(k for k, p in features.items() if not used_anywhere(p))

    jena_raw, jena_ref = file_ref(JENA_PIN)
    jena = json.loads(jena_raw.decode('utf-8'))
    require(jena['distribution']['version'] == '6.2.0', 'Jena pin is not 6.2.0')
    diffs_raw, diffs_ref = file_ref(CLASSIFIED_DIFFERENCES)
    diffs = json.loads(diffs_raw.decode('utf-8'))
    reasons = Counter(entry['reason'] for entry in diffs['entries'])
    diff_cases = Counter(entry['caseRef'] for entry in diffs['entries'])
    require(set(diff_cases) <= {r['caseRef'] for r in rows}, 'classified differences name an unknown case')

    return {
        'schemaVersion': SCHEMA,
        'profile': 'NINE-1',
        'issue': 3803,
        'epic': 3801,
        'plan': PLAN + ' (section 7)',
        'statement': ('Profile and claim boundary for NINE-1, the first profile-qualified OntoUML-to-gUFO claim. '
                      'Written by scripts/build_nine1_profile.py from the files it names. This file is not the claim '
                      'and records no gate as passed.'),
        'gatePassRule': ('A NINE-1 gate passes when its exit criteria are met, the PR is merged, and Max Barrass records '
                         'the owner decision on the issue. That is the only sign-off; there is no external, second or '
                         'independent reviewer, and Giancarlo Guizzardi\'s review is not part of any gate. All checks run '
                         'locally on Max\'s PC; CI is not a gate.'),
        'provenance': ('The nine OntoUML models are OntoGraph-authored from the prose and pitfall sections of the gUFO '
                       'usage example pages at the gUFO pin (see cases file). They and the oracle are derived from '
                       'Giancarlo Guizzardi\'s and NEMO\'s published examples and are not reviewed by them.'),
        'cases': [{
            'caseRef': r['caseRef'],
            'expectedValid': r['expectedValid'],
            'model': r['model'],
            'instances': r['instances'],
            'upstreamPage': pages[r['caseRef']],
        } for r in rows],
        'casesFile': cases_ref,
        'sourceSchema': {
            'name': 'OntoUML exchange schema',
            'version': manifest['releaseVersion'],
            'schemaId': manifest['artifact']['schemaId'],
            'upstreamCommit': manifest['commitSha'],
            'file': schema_ref,
            'manifest': manifest_ref,
            'allModelsValidate': True,
            'instanceData': INSTANCES_SCHEMA + ' (OntoGraph-specific; OntoUML has no instance level)',
        },
        'constructs': {
            'constructList': dict(list_ref, schemaVersion=current['schemaVersion'], issue=current['issue']),
            'summary': current['summary'],
            'inProfile': in_profile,
        },
        'outsideProfile': {
            'rule': ('Any OntoUML construct, value or feature not listed under constructs.inProfile is outside NINE-1. '
                     'A model using one fails closed for that construct (owner decision NINE1-D1): it produces a typed, '
                     'addressable diagnostic, the rest of the model is still transformed, and nothing is silently '
                     'dropped or passed through as if supported. Multiplicities, generalization-set kinds, classifier '
                     'orders and temporal properties other than those listed are outside too.'),
            'knownComplement': outside,
            'complementSources': {
                'metamodelEnumerations': dict(inventory_ref, metamodel=inventory['source']['repository'] + '@' + inventory['source']['commit']),
                'elementTypes': schema_ref['path'] + ' $defs type constants (diagram, view, shape and Project types excluded as presentation or container)',
            },
            'failClosedProof': {
                'issue': 3804,
                'engineCheck': ('rust/ontograph-core/src/nine1_profile.rs: request option constructProfile "NINE-1" '
                                'adds an OG-PROFILE-OUTSIDE finding (severity outside-profile) per outside construct'),
                'test': 'rust/ontograph-cli/tests/nine1_profile_fail_closed.rs',
                'command': 'cargo test -p ontograph-cli --test nine1_profile_fail_closed -j 1',
            },
        },
        'pins': {'gufo': GUFO},
        'tools': {
            'shacl': {'name': 'pySHACL', 'version': '0.40.2', 'mode': 'advanced, inference none; data = gufo.ttl + output'},
            'shaclSecondEngine': {'name': 'Apache Jena', 'version': jena['distribution']['version'], 'pin': jena_ref,
                                  'runtime': 'Java 21 (recorded: 21.0.7)'},
            'owlReasoner': {'name': 'Pellet via owlready2', 'version': '0.51', 'runtime': 'Java 25 (owlready2 0.51 jars need class file 69)'},
            'recordedIn': TOOLS_RECORD,
            'successorPolicy': ('A successor tool can only be adopted through a new profile version with fresh '
                                'evidence (owner decision NINE1-D3). The same holds for a different gUFO pin or '
                                'gufoshapes digest; this file is never edited to follow a tool.'),
        },
        'classifiedDifferences': {
            'file': diffs_ref,
            'entriesByReason': construct_list.sorted_counts(reasons),
            'entriesByCase': construct_list.sorted_counts(diff_cases),
            'decisions': 'Recorded under #3806 (C1-N): accept, change the model, or record as a limit.',
        },
        'expectations': {
            'status': 'not frozen',
            'issue': 3806,
            'note': ('C1-N freezes the expected results before the run in #3808 and binds their digest in '
                     'nine-1-profile.v2; this v1 stays the C0-N evidence (owner decision NINE1-D2).'),
        },
        'claimBoundary': {
            'direction': 'OntoUML to gUFO only',
            'platforms': ['Windows'],
            'notClaimed': [
                'Round trip (C5-N); planned for NINE-2 (#3812).',
                'Platforms other than Windows for the installed run (C6-N).',
                'Constructs outside this profile.',
                'Comprehensive OntoUML semantics.',
                'Review or endorsement by the gUFO authors (Giancarlo Guizzardi, NEMO).',
            ],
            'limits': [
                ('Case 06-situations models situations only as instance records (situation individuals in the '
                 'OntoGraph instance file); the OntoUML situation stereotype and situation nature are outside the '
                 'profile and not claimed (owner decision NINE1-D4).'),
            ],
            'draftClaimWording': CLAIM_WORDING,
            'draftClaimStatus': 'draft, not yet made',
        },
        'ownerDecisions': OWNER_DECISIONS,
        'c0Pass': 'C0-N is recorded as passed only after #3804 as well as #3803 merge and Max records it (NINE1-D6).',
        'gates': [
            {'gate': 'C0-N', 'issues': [3802, 3803, 3804]},
            {'gate': 'C1-N', 'issues': [3806]},
            {'gate': 'C2-N', 'issues': [3808]},
            {'gate': 'C3-N', 'issues': [3809]},
            {'gate': 'C4-N', 'issues': [3809]},
            {'gate': 'C5-N', 'issues': [], 'status': 'not claimed'},
            {'gate': 'C6-N', 'issues': [3810]},
            {'gate': 'C7-N', 'issues': [3811]},
        ],
    }


def build_v2(v1, v1_raw):
    """v1 plus the frozen C1-N expectations; v1 itself is left as the C0-N evidence."""
    exp_path = ROOT / expectations.OUT
    want = expectations.render(expectations.build())
    require(exp_path.exists() and exp_path.read_text(encoding='utf-8') == want,
            expectations.OUT.relative_to(ROOT).as_posix() + ' is stale; run scripts/build_nine1_expectations.py, then this script')
    exp = json.loads(want)
    doc = json.loads(json.dumps(v1))
    doc['schemaVersion'] = SCHEMA_V2
    doc['issue'] = 3806
    doc['statement'] = doc['statement'] + ' Version 2 (#3806) binds the frozen C1-N expectations; version 1 stays the C0-N evidence (NINE1-D2).'
    doc['previousVersion'] = {'path': OUTPUT, 'sha256': construct_list.digest(v1_raw),
                              'role': 'C0-N evidence (owner decision NINE1-D2); unchanged by v2'}
    doc['expectations'] = {
        'status': 'frozen',
        'issue': 3806,
        'file': {'path': expectations.OUT.relative_to(ROOT).as_posix(), 'sha256': construct_list.digest(want.encode('utf-8'))},
        'schemaVersion': exp['schemaVersion'],
        'oracles': exp['inputs']['oracles'],
        'judgements': [j['id'] for j in exp['judgements']],
        'note': ('Frozen before the #3808 run. A result that differs is a C3-N finding to explain; changing an '
                 'expectation needs a new profile version with fresh evidence (NINE1-D3).'),
    }
    # Gate status (#3806). C0-N: NINE1-D6 made it pass on #3803 and #3804; both are
    # merged into develop (#3819, #3823), so v2 records it as passed. v1 is left as
    # written. C1-N passes on the merge of the PR that adds this file.
    status = {
        'C0-N': {'status': 'passed', 'evidence': [
            'construct list #3802 (scripts/build_nine1_construct_list.py --check)',
            'profile v1 #3803, merged in PR #3819 (scripts/build_nine1_profile.py --check --gufo)',
            'owner decisions D1-D6 and the D5 reword, merged in PR #3820',
            'fail-closed diagnostics #3804, merged in PR #3823 (cargo test -p ontograph-core --test nine1_profile_fail_closed)'],
            'decision': 'NINE1-D6: C0-N passes after #3804 as well as #3803 (Max Barrass, 2026-12-02); the condition is met.'},
        'C1-N': {'status': 'passed on merge of the #3806 PR', 'evidence': [
            expectations.OUT.relative_to(ROOT).as_posix() + ' bound above by SHA-256',
            'scripts/build_nine1_expectations.py --check --verify-upstream (gufoshapes and Pellet recomputed on the upstream Turtle at the pin)',
            'scripts/build_nine1_expectations.py --check --verify-docs-pack (difference baseline recomputed)'],
            'decision': ('Recorded under Max Barrass\'s standing instruction of 2026-12-02 (make the call that keeps the result '
                         'truthful, with a fallback). ' + STANDING_FALLBACK)},
    }
    for gate in doc['gates']:
        if gate['gate'] in status:
            gate.update(status[gate['gate']])
    doc['c0Pass'] = 'C0-N is passed: #3803 and #3804 are merged (NINE1-D6).'
    doc['classifiedDifferences']['decisions'] = ('Recorded in the expectations file as judgements ' +
                                                 ', '.join(j['id'] for j in exp['judgements']) + '.')
    doc['claimBoundary']['limits'] = doc['claimBoundary']['limits'] + [
        limit for limit in exp['claimLimits'] if limit not in doc['claimBoundary']['limits']]
    return doc


def check_gufo(path):
    checkout = Path(path)
    head = subprocess.run(['git', '-C', str(checkout), 'rev-parse', 'HEAD'], capture_output=True, text=True, check=True).stdout.strip()
    require(head == GUFO['commit'], 'gUFO checkout is at ' + head + ', not ' + GUFO['commit'])
    for key in ('ontology', 'gufoshapes'):
        rel = GUFO[key]['path']
        committed = subprocess.run(['git', '-C', str(checkout), 'show', 'HEAD:' + rel], capture_output=True, check=True).stdout
        require(construct_list.digest(committed) == GUFO[key]['sha256'], rel + ' at the pin has another digest')
        require(construct_list.digest((checkout / rel).read_bytes()) == GUFO[key]['sha256'], rel + ' in the working tree differs from the pin')


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--check', action='store_true', help='fail if the committed JSON is stale')
    parser.add_argument('--gufo', help='path to a nemo-ufes/gufo checkout; require the pinned commit and bytes')
    args = parser.parse_args()
    result = build()
    if args.gufo:
        check_gufo(args.gufo)
    raw = (json.dumps(result, indent=2, ensure_ascii=False) + '\n').encode('utf-8')
    path = ROOT / OUTPUT
    if args.check:
        require(path.exists() and path.read_bytes() == raw, OUTPUT + ' is stale; run scripts/build_nine1_profile.py')
    else:
        path.write_bytes(raw)
    raw2 = (json.dumps(build_v2(result, raw), indent=2, ensure_ascii=False) + '\n').encode('utf-8')
    path2 = ROOT / OUTPUT_V2
    if args.check:
        require(path2.exists() and path2.read_bytes() == raw2, OUTPUT_V2 + ' is stale; run scripts/build_nine1_profile.py')
    else:
        path2.write_bytes(raw2)
    print(json.dumps({'cases': len(result['cases']), 'outsideProfile': result['outsideProfile']['knownComplement']}, sort_keys=True))


if __name__ == '__main__':
    sys.exit(main())
