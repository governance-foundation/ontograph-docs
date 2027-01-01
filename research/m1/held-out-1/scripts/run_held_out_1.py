#!/usr/bin/env python3
"""Run the HELD-OUT-1 expectation checks after Max records the freeze."""

import argparse
from datetime import datetime
import hashlib
from importlib.metadata import version
import json
from pathlib import Path
import re
import subprocess
import sys
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo


ROOT = Path(__file__).resolve().parents[1]
PROFILE = ROOT / 'specs/ontouml/nine-1-profile.v2.json'
PROFILE_DIGEST = 'sha256:840ee11638edc1328d8930bced3477c1f840129b7ca930d1fddd2bc10e94a37b'
DIGEST = re.compile(r'sha256:[a-f0-9]{64}')
SLUG = re.compile(r'[a-z0-9]+(?:-[a-z0-9]+)*')
REPO_API = 'repos/governance-foundation/ontograph'
ISSUE = 'https://github.com/governance-foundation/ontograph/issues/3813'
COMMENT = re.compile(re.escape(ISSUE) + r'#issuecomment-([1-9][0-9]*)')
OWNER_ACCOUNT = ('wildone', 170312)
SHACL_FIELDS = ('focusNode', 'constraintComponent', 'resultPath', 'value', 'message')
INSTANCE_FIELDS = ('individuals', 'links', 'attributeValues')


def require(condition, message):
    if not condition:
        raise ValueError(message)


def sha(data):
    return 'sha256:' + hashlib.sha256(data).hexdigest()


def check_bytes(data, digest, label):
    require(isinstance(digest, str) and DIGEST.fullmatch(digest), f'{label}: malformed SHA-256')
    require(sha(data) == digest, f'{label}: SHA-256 mismatch')
    return data


def object_fields(data, fields, label):
    require(isinstance(data, dict) and data.keys() == set(fields), f'{label}: missing or unexpected fields')


def parse(data):
    def pairs(entries):
        obj = dict(entries)
        require(len(obj) == len(entries), 'duplicate JSON key')
        return obj

    def invalid(value):
        raise ValueError(f'non-finite JSON value {value}')

    return json.loads(data.decode('utf-8'), object_pairs_hook=pairs, parse_constant=invalid)


def read_binding(binding, directory):
    object_fields(binding, ('path', 'sha256'), 'input binding')
    name = binding['path']
    require(isinstance(name, str) and name and not any(char in name for char in '\\:\x00'), 'invalid input path')
    path = Path(name)
    require(not path.is_absolute() and '..' not in path.parts, f'input path outside freeze: {name}')
    path = directory / path
    resolved = path.resolve()
    require(resolved == path and resolved.is_relative_to(directory) and resolved.is_file(),
            f'input must be a regular local file: {name}')
    return check_bytes(path.read_bytes(), binding['sha256'], name)


def absolute_iri(value):
    if not isinstance(value, str) or re.search(r'[\s<>"{}|\\\x00-\x1f]', value):
        return False
    parsed = urlsplit(value)
    return bool(parsed.scheme and (parsed.netloc if parsed.scheme in ('http', 'https') else parsed.path))


def strings_unique(values):
    return isinstance(values, list) and all(isinstance(v, str) for v in values) and len(values) == len(set(values))


def validate_expectations(exp):
    object_fields(exp, ('status', 'ruleIds', 'shacl', 'pellet', 'entailments', 'queries'), 'expectations')
    require(exp['status'] in ('projected', 'rejected'), 'invalid expected guard verdict')
    rules = exp['ruleIds']
    require(strings_unique(rules) and all(re.fullmatch(r'OG-UFO-[A-Z0-9-]+', r) for r in rules)
            and bool(rules) == (exp['status'] == 'rejected'), 'invalid expected rule IDs for guard verdict')

    shacl = exp['shacl']
    object_fields(shacl, ('conforms', 'results'), 'SHACL expectations')
    results = shacl['results']
    require(type(shacl['conforms']) is bool and isinstance(results, list)
            and shacl['conforms'] == (not results), 'invalid expected SHACL verdict or result list')
    for row in results:
        object_fields(row, SHACL_FIELDS, 'SHACL result')
        require(all(isinstance(value, str) or value is None for value in row.values())
                and all(row[key] is not None for key in SHACL_FIELDS[:2]), 'invalid expected SHACL row')

    pellet = exp['pellet']
    object_fields(pellet, ('consistent', 'unsatisfiable'), 'Pellet expectations')
    require(type(pellet['consistent']) is bool and strings_unique(pellet['unsatisfiable'])
            and all(absolute_iri(iri) for iri in pellet['unsatisfiable']), 'invalid Pellet results')
    require(isinstance(exp['entailments'], list), 'expected entailment claims array')
    claims = set()
    for claim in exp['entailments']:
        object_fields(claim, ('subject', 'predicate', 'object', 'expected'), 'entailment')
        terms = tuple(claim[key] for key in ('subject', 'predicate', 'object'))
        require(all(absolute_iri(term) for term in terms) and type(claim['expected']) is bool
                and terms not in claims, 'invalid or duplicate entailment')
        claims.add(terms)

    require(isinstance(exp['queries'], list) and exp['queries'], 'expected nonempty queries array')
    names = set()
    for query in exp['queries']:
        object_fields(query, ('name', 'text', 'variables', 'rows'), 'query')
        name, text, variables, rows = (query[k] for k in ('name', 'text', 'variables', 'rows'))
        require(isinstance(name, str) and SLUG.fullmatch(name) and name not in names
                and isinstance(text, str) and text.strip(), 'invalid or duplicate query name or text')
        names.add(name)
        require(strings_unique(variables) and variables and all(re.fullmatch(r'[a-zA-Z_][a-zA-Z_0-9]*', v) for v in variables),
                'expected unique SPARQL result columns')
        require(isinstance(rows, list) and all(
            isinstance(row, list) and len(row) == len(variables)
            and all(cell is None or isinstance(cell, str) for cell in row) for row in rows
        ), 'expected query row width or type differs')


def fingerprint(data, key):
    obj = parse(data)
    if key == 'model':
        require(isinstance(obj, dict) and obj.get('type') == 'Project' and isinstance(obj.get('elements'), list)
                and obj['elements'], 'expected a nonempty OntoUML exchange project')
        payload = (obj['elements'],)
    else:
        require(isinstance(obj, dict) and obj.get('schemaVersion') == 'ontograph.gufo.ontouml-examples.instances.v1'
                and all(isinstance(obj.get(field), list) for field in INSTANCE_FIELDS),
                'expected OntoGraph instance data')
        payload = tuple(obj[field] for field in INSTANCE_FIELDS)
    rows = [sorted(json.dumps(row, sort_keys=True, ensure_ascii=False) for row in part) for part in payload]
    return sha(json.dumps(rows, ensure_ascii=False).encode('utf-8'))


def validate_freeze(manifest, directory, profile, known_root):
    keys = ('schemaVersion', 'profileSha256', 'cases')
    object_fields(manifest, keys, 'owner freeze')
    require(manifest['schemaVersion'] == 'ontograph.held-out-1.freeze.v1'
            and manifest['profileSha256'] == PROFILE_DIGEST, 'owner freeze must select frozen NINE-1 v2')
    require(isinstance(manifest['cases'], list) and manifest['cases'], 'owner freeze has no cases')

    known_refs = {case['caseRef'] for case in profile['cases']}
    known_digests = {key: set() for key in ('model', 'instances')}
    known_payloads = {key: set() for key in known_digests}
    for case in profile['cases']:
        for key in known_digests:
            binding = case[key]
            known_payloads[key].add(fingerprint(read_binding(binding, known_root), key))
            known_digests[key].add(binding['sha256'])
    seen_refs, seen_paths = set(), set()
    seen_payloads = {key: set() for key in known_digests}
    validated = []
    for case in manifest['cases']:
        object_fields(case, ('caseRef', 'model', 'instances', 'expectations'), 'case binding')
        ref = case['caseRef']
        require(isinstance(ref, str) and SLUG.fullmatch(ref) and ref not in seen_refs and ref not in known_refs,
                'invalid, duplicate or known NINE-1 case ref')
        seen_refs.add(ref)
        data = {}
        for key in ('model', 'instances', 'expectations'):
            binding = case[key]
            data[key] = read_binding(binding, directory)
            bound = directory / binding['path']
            require(bound not in seen_paths, f'{ref}: duplicate bound file path')
            seen_paths.add(bound)
            if key in known_digests:
                actual = fingerprint(data[key], key)
                require(binding['sha256'] not in known_digests[key] and actual not in known_payloads[key],
                        f'{ref}: reused NINE-1 {key}')
                require(actual not in seen_payloads[key], f'{ref}: duplicate {key} payload')
                seen_payloads[key].add(actual)
        exp = parse(data['expectations'])
        validate_expectations(exp)
        validated.append((case, data, exp))
    require(any(exp['status'] == 'projected' for _, _, exp in validated), 'owner freeze lacks an accepted control case')
    return validated


def owner_comment_id(url):
    matched = COMMENT.fullmatch(url) if isinstance(url, str) else None
    require(matched, 'supply the #3813 owner comment URL')
    return matched.group(1)


def verify_owner(comment, comment_id, freeze_digest):
    user = comment.get('user') or {}
    marks = [line for line in (comment.get('body') or '').splitlines() if line.startswith('HELD-OUT-1 freeze ')]
    require(str(comment.get('id')) == comment_id and comment.get('issue_url') ==
            f'https://api.github.com/{REPO_API}/issues/3813' and
            (user.get('login'), user.get('id')) == OWNER_ACCOUNT and marks == [f'HELD-OUT-1 freeze {freeze_digest}'],
            'owner comment does not bind this freeze')
    return {key: comment[key] for key in ('id', 'node_id', 'html_url', 'created_at', 'updated_at')}


def pinned_tools(args, profile, gate, validators):
    gufo = profile['pins']['gufo']
    ontology, shapes = (
        check_bytes(validators.git_show(args.gufo, gufo['commit'], gufo[key]['path']),
                    gufo[key]['sha256'], gufo[key]['path']) for key in ('ontology', 'gufoshapes')
    )
    required = {'pyshacl': '0.40.2', 'rdflib': '7.6.0', 'owlready2': '0.51'}
    observed = {name: version(name) for name in required}
    require(observed == required, f'Python tool versions differ from pin: {observed}')
    java = {}
    java_digests = {}
    for key, expected in (('java', '17.0.6'), ('jena_java', '21.0.7'), ('owlready_java', '25.0.1')):
        executable = getattr(args, key)
        completed = subprocess.run([executable, '-version'], capture_output=True, check=True, timeout=10)
        first_line = (completed.stderr or completed.stdout).decode('utf-8').splitlines()[0]
        require(f'"{expected}"' in first_line, f'{key}: required Java {expected}')
        java[key] = first_line
        java_digests[key] = sha(executable.read_bytes())
    jena = profile['tools']['shaclSecondEngine']['pin']
    jena_data = read_binding(jena, ROOT)
    query = json.loads(jena_data)['normalizationQuery']
    normalizer = {'path': query['path'], 'sha256': 'sha256:' + query['sha256']}
    for binding in (jena, normalizer):
        copied = gate / binding['path']
        copied.parent.mkdir(parents=True, exist_ok=True)
        copied.write_bytes(read_binding(binding, ROOT))
    validators.ROOT = gate
    pin_path = ROOT / 'fixtures/gufo-interoperability/full-reasoner/tool-pin.v1.json'
    pin_data = pin_path.read_bytes()
    bridge = json.loads(pin_data)
    check_bytes((args.tools / bridge['bridge']['file']).read_bytes(),
                'sha256:' + bridge['bridge']['sha256'], 'Pellet bridge')
    for jar in bridge['jars']:
        check_bytes((args.tools / 'pellet' / jar['file']).read_bytes(), 'sha256:' + jar['sha256'], jar['file'])
    inventory = dict(gufoCommit=gufo['commit'], ontologySha256=sha(ontology), shapesSha256=sha(shapes),
                     python=observed, java=java, javaBinarySha256=java_digests,
                     jenaPinSha256=sha(jena_data), pelletPinSha256=sha(pin_data))
    return ontology, shapes, inventory


def prepare_queries(cases):
    from pyparsing import ParseResults
    from rdflib.plugins.sparql import prepareQuery
    from rdflib.plugins.sparql.parser import parseQuery
    from rdflib.plugins.sparql.parserutils import CompValue

    def local_only(node):
        if isinstance(node, CompValue):
            require(node.name not in ('ServiceGraphPattern', 'DatasetClause'), 'query must not access external graphs')
            for child in node.values():
                local_only(child)
        elif isinstance(node, (ParseResults, tuple, list)):
            for child in node:
                local_only(child)

    prepared = {}
    for case, _, exp in cases:
        for query in exp['queries']:
            syntax = parseQuery(query['text'])
            require(syntax[1].name == 'SelectQuery', 'only SPARQL SELECT is allowed')
            local_only(syntax)
            prepared[(case['caseRef'], query['name'])] = prepareQuery(query['text'])
    return prepared


def shacl_rows(rows, projected):
    plain = lambda s: re.sub(r'<([^<>\s]+)>', r'\1', s)
    def row_tuple(row):
        values = [row[key] for key in SHACL_FIELDS]
        if projected:
            values = [None if value == 'None' else value for value in values]
            if values[-1] is not None:
                values[-1] = plain(values[-1])
        return values

    return sorted((row_tuple(row) for row in rows), key=repr)


def capture_case(args, case_dir, case, data, exp, prepared, ontology, shapes, validators, nine):
    from check_nine1_c3c4 import TEN_RULES

    operations = []
    record = dict(caseRef=case['caseRef'], bindings={key: case[key] for key in ('model', 'instances', 'expectations')},
                  failures=[], operations=operations, stages={key: 'not-run' for key in ('guarded', 'diagnostic', 'rules',
                                                                                          'shacl', 'pellet', 'entailments', 'queries')})
    def observe(key, result, ok):
        record['stages'][key] = result
        if not ok:
            record['failures'].append(key)

    def rules(report):
        return sorted({f['ruleId'] for f in report['findings'] if f['severity'] == 'error'})

    def scoped(report):
        return not any(f['severity'] in ('outside-profile', 'unsupported') or f['ruleId'] == 'OG-PROFILE-OUTSIDE'
                       for f in report['findings'])

    def bound(report):
        return report['modelDigest'] == sha(data['model']) and report['instanceDigest'] == sha(data['instances'])

    def check_semantics(projected):
        from rdflib import Graph, NORMALIZE_LITERALS
        import rdflib

        rdflib.NORMALIZE_LITERALS = False
        try:
            ttl = projected['turtle'].encode('utf-8')
            graph = Graph().parse(data=ttl, format='turtle')
        finally:
            rdflib.NORMALIZE_LITERALS = NORMALIZE_LITERALS
        contract = projected['graphDigest'] == sha(ttl) and projected['tripleCount'] == len(graph)
        observe('outputBinding', dict(turtleSha256=sha(ttl), triples=len(graph)), contract)
        if not contract:
            return

        (case_dir / 'projected.ttl').write_bytes(ttl)
        py = validators.shacl(ttl, ontology, shapes)
        jena = validators.shacl_jena(args, case_dir, case['caseRef'], ttl, ontology, shapes)
        agree = validators.jena_agrees(jena, py)
        receipt_path = case_dir / 'jena/stdout.json'
        jena_receipt = parse(receipt_path.read_bytes())['receipt'] if jena.get('executed') else {}
        expected_shacl = exp['shacl']
        observe('shacl', dict(pyshacl=py, jena=jena, agree=agree),
                agree is True and py['conforms'] == expected_shacl['conforms']
                and jena_receipt.get('actualStandardsExecution') is True
                and shacl_rows(py['results'], True) == shacl_rows(expected_shacl['results'], False))

        owl_dir = case_dir / 'owl'
        owl_dir.mkdir()
        pellet = validators.owl_check(ttl, ontology, owl_dir, args.owlready_java)
        observe('pellet', pellet, all(pellet[key] == value for key, value in
                                     {**exp['pellet'], 'unsatisfiable': sorted(exp['pellet']['unsatisfiable'])}.items()))
        entailments = validators.entailments_cli(args, ttl, ontology, owl_dir, exp['entailments']) if exp['entailments'] else []
        observe('entailments', entailments, all(claim['matchesOracle'] for claim in entailments))
        query_records = []
        for query in exp['queries']:
            found = graph.query(prepared[(case['caseRef'], query['name'])])
            rows = sorted(([term.n3() if term is not None else None for term in row] for row in found), key=repr)
            columns = [str(column) for column in found.vars]
            query_records.append(dict(name=query['name'], variables=columns, rows=rows,
                                      passed=columns == query['variables'] and rows == sorted(query['rows'], key=repr)))
        observe('queries', query_records, all(row['passed'] for row in query_records))

    options = dict(profileRef=validators.PROFILE, iriPolicy='name', enforceRules=True, constructProfile='NINE-1')
    request = dict(modelSource=data['model'].decode('utf-8'), instanceSource=data['instances'].decode('utf-8'), options=options)
    expected_valid = exp['status'] == 'projected'
    try:
        guard = nine.invoke(args.binary, case_dir, 'guarded', 'ontouml-gufo-project', request, operations)
        guarded_ok = (guard is not None and guard['status'] == exp['status'] and rules(guard) == sorted(exp['ruleIds'])
                      and scoped(guard) and bound(guard) and (isinstance(guard['turtle'], str) if expected_valid
                                                              else guard['turtle'] is None))
        observe('guarded', dict(status=guard['status'], ruleIds=rules(guard)) if guard else 'failed', guarded_ok)
        if not guarded_ok:
            return record

        rule_report = nine.invoke(args.binary, case_dir, 'rules', 'ontouml-ufo-rules', parse(data['model']), operations)
        observe('rules', rule_report or 'failed', rule_report is not None and rules(rule_report) == sorted(exp['ruleIds'])
                and sorted(rule_report['implementedRules']) == TEN_RULES)
        projected = guard
        if not expected_valid:
            options['enforceRules'] = False
            projected = nine.invoke(args.binary, case_dir, 'diagnostic', 'ontouml-gufo-project', request, operations)
            diagnostic_ok = (projected is not None and projected['status'] == 'projected-with-findings'
                             and scoped(projected) and bound(projected) and isinstance(projected['turtle'], str)
                             and rules(projected) == sorted(exp['ruleIds']))
            observe('diagnostic', dict(status=projected['status'], ruleIds=rules(projected)) if projected else 'failed',
                    diagnostic_ok)
            if not diagnostic_ok:
                return record
        check_semantics(projected)
    except Exception as error:  # Retain one case's failure and continue with the remaining frozen cases.
        record['failures'].append('case-execution')
        record['executionDiagnostic'] = repr(error)
    finally:
        record['passed'] = not record['failures']
        nine.write(case_dir / 'result.json', record)
    return record


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--owner-record', required=True)
    parser.add_argument('--source-commit', required=True)
    parser.add_argument('--binary-sha256', required=True)
    parser.add_argument('--archive-sha256', required=True)
    for key in ('freeze', 'binary', 'archive', 'output', 'gufo', 'java', 'tools', 'owlready-java', 'jena-home', 'jena-java'):
        parser.add_argument('--' + key, required=True, type=lambda value: Path(value).resolve())
    args = parser.parse_args()
    owner_id = owner_comment_id(args.owner_record)
    require(re.fullmatch(r'[a-f0-9]{40}', args.source_commit), 'expected a full source commit')
    require(DIGEST.fullmatch(args.binary_sha256) and DIGEST.fullmatch(args.archive_sha256), 'expected executable and archive SHA-256 digests')
    freeze = args.freeze.read_bytes()
    manifest = parse(freeze)
    profile = parse(check_bytes(PROFILE.read_bytes(), PROFILE_DIGEST, 'frozen NINE-1 v2'))
    cases = validate_freeze(manifest, args.freeze.parent, profile, ROOT)
    require(not args.output.exists(), 'use a fresh evidence directory')
    require(not args.binary.is_relative_to(ROOT) and not args.output.is_relative_to(ROOT),
            'use an installed binary and evidence directory outside the source checkout')
    for root in (*args.binary.parents, *args.output.parents):
        require(not (root / '.git').exists(), 'runtime and evidence cannot be inside a git checkout')
    contract_sha = sha(freeze)
    response = subprocess.check_output(['gh', 'api', f'{REPO_API}/issues/comments/{owner_id}'], timeout=30)
    owner = verify_owner(parse(response), owner_id, contract_sha)

    import run_gufo_examples_ontouml as validators
    import run_nine2_roundtrip as nine

    prepared = prepare_queries(cases)
    measured = nine.package(args.binary, args.archive)
    expected_package = dict(sourceCommit=args.source_commit, binarySha256=args.binary_sha256, archiveSha256=args.archive_sha256)
    for key, expected in expected_package.items():
        require(measured[key] == expected, f'installed package does not match the declared {key}')
    args.output.mkdir(parents=True)
    ontology, shapes, tools = pinned_tools(args, profile, args.output, validators)
    report = dict(schemaVersion='ontograph.held-out-1.run.v1', evidenceKind='owner-frozen-held-out',
                  startedAt=datetime.now(ZoneInfo('Australia/Melbourne')).isoformat(timespec='seconds'),
                  ownerRecord=owner, freezeSha256=contract_sha, profileSha256=PROFILE_DIGEST,
                  harnessSha256=sha(Path(__file__).read_bytes()), executable=measured, tools=tools, cases=[])
    for case, data, exp in cases:
        directory = args.output / ('case-' + case['caseRef'])
        directory.mkdir()
        report['cases'].append(capture_case(args, directory, case, data, exp, prepared, ontology, shapes, validators, nine))
    report['passCount'] = sum(case['passed'] for case in report['cases'])
    report['failCount'] = len(report['cases']) - report['passCount']
    report['executableBindingPreserved'] = sha(args.binary.read_bytes()) == measured['binarySha256']
    if not report['executableBindingPreserved']:
        report['integrityFailure'] = 'installed executable digest changed during observation'
    report['passed'] = report['failCount'] == 0 and report['executableBindingPreserved']
    nine.write(args.output / 'report.json', report)
    print(f"HELD-OUT-1 observed {report['passCount']} pass, {report['failCount']} fail")
    return int(not report['passed'])


if __name__ == '__main__':
    try:
        sys.exit(main())
    except (ValueError, OSError, subprocess.SubprocessError) as failure:
        print(f'HELD-OUT-1 precondition failed: {failure}', file=sys.stderr)
        sys.exit(2)
