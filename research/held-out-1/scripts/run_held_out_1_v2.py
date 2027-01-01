#!/usr/bin/env python3
"""Run the HELD-OUT-1 expectation checks against a built binary (issue #3813).

Frozen with the expectations (its SHA-256 is recorded in the freeze manifest).
For every case in the freeze it runs the NINE-1 ontouml-gufo-project projector
through two surfaces -- the CLI (`ontograph --json ontouml-gufo-project
input.json`) and the loopback API (`POST /ontouml/gufo/project`) -- and compares
each observed report with the frozen expectations:

- status, OG-PROFILE-OUTSIDE findings (exact set of (sourceRef, sourcePointer)),
  rule findings;
- the engine graph against the frozen oracle contract (every oracle triple in
  the engine graph; every engine triple whose subject is a kept element in the
  oracle graph or explained by a disjointness pair);
- gufoshapes (pySHACL) and Pellet (owlready2) on the engine graph with the
  pinned providers;
- the two frozen SELECTs;
- linkage (whatever the engine output says about cartridges; a missing surface
  is reported as a gap);
- CLI-vs-API parity.

Never stops on the first failure; exit 1 if any expectation fails, 0 only if all
pass.  Provider paths are CLI options; omit them to skip the validator and
query-instrumentation steps that need the pinned providers.
"""
import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
from collections import OrderedDict
from pathlib import Path

from rdflib import Graph, URIRef
from rdflib.compare import to_canonical_graph, isomorphic
from rdflib.namespace import OWL, RDF, RDFS

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))

import oracle_gufo_examples_ontouml as oracle  # noqa: E402

GUFO = 'http://purl.org/nemo/gufo#'
PROFILE_REF = 'ontograph.gufo.ontouml-examples.v1'
DIGEST = re.compile(r'sha256:[a-f0-9]{64}')


def sha(data):
    return 'sha256:' + hashlib.sha256(data).hexdigest()


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, sort_keys=True, ensure_ascii=False) + '\n',
                    encoding='utf-8')


def require(condition, message):
    if not condition:
        raise ValueError(message)


def error_rule_ids(report):
    return sorted({f['ruleId'] for f in report.get('findings', []) if f.get('severity') == 'error'})


def outside_pairs(report):
    return sorted((f['sourceRef'], f['sourcePointer'])
                  for f in report.get('findings', []) if f.get('ruleId') == 'OG-PROFILE-OUTSIDE')


def run_cli(binary, request, work):
    req = work / 'input.json'
    req.write_text(json.dumps(request), encoding='utf-8')
    result = subprocess.run([str(binary), '--json', 'ontouml-gufo-project', 'input.json'],
                            cwd=work, capture_output=True, timeout=300)
    if result.returncode != 0:
        return dict(exitCode=result.returncode, stderr=result.stderr.decode('utf-8', 'replace')[-2000:])
    return json.loads(result.stdout)


class Server:
    def __init__(self, binary, workspace_root):
        self.binary = binary
        self.workspace_root = workspace_root
        self.process = None
        self.base = None

    def start(self, port):
        self.process = subprocess.Popen(
            [str(self.binary), 'serve', '--bind', '127.0.0.1', '--port', str(port),
             '--workspace-root', str(self.workspace_root), '--output', 'json'],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        # Read the startup provenance line to learn the bound port.
        line = self.process.stdout.readline().decode('utf-8', 'replace').strip()
        m = re.search(r'127\.0\.0\.1:(\d+)', line)
        if not m:
            raise RuntimeError('could not read loopback port from serve output: %r' % line)
        self.base = 'http://127.0.0.1:' + m.group(1)

    def post(self, path, body):
        import urllib.request
        req = urllib.request.Request(
            self.base + path, data=json.dumps(body).encode('utf-8'),
            headers={'Content-Type': 'application/json'}, method='POST')
        try:
            with urllib.request.urlopen(req, timeout=300) as response:
                return response.status, json.loads(response.read().decode('utf-8'))
        except urllib.error.HTTPError as error:
            return error.code, error.read().decode('utf-8', 'replace')

    def stop(self):
        if self.process is not None:
            self.process.terminate()
            try:
                self.process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                self.process.kill()
            self.process = None


def run_api(server, request):
    return server.post('/ontouml/gufo/project', request)


# ---------------------------------------------------------------- oracle ---

def remap_graph(graph, iri_map):
    out = Graph()
    for s, p, o in graph:
        out.add((iri_map.get(s, s), iri_map.get(p, p), iri_map.get(o, o)))
    return out


def compare_oracle(engine_turtle, engine_mappings, base_iri, expectations, oracle_bytes):
    """Compare the engine graph with the frozen oracle contract.  Returns a dict."""
    oracle_record = expectations['oracleGraph']
    if oracle_record['status'] == 'oracle-not-applicable':
        return dict(status='not-applicable', reason=oracle_record.get('error'))
    oracle_graph = Graph().parse(data=oracle_bytes, format='nt')
    engine_graph = Graph().parse(data=engine_turtle.encode('utf-8'), format='turtle')

    # Crosswalk: element id -> oracle IRI (frozen) and element id -> engine IRI.
    oracle_iris = oracle_record.get('elementIris', {})
    engine_iris = {m['sourceRef']: m['iri'] for m in engine_mappings}
    engine_to_oracle = {}
    for element_id, engine_iri in engine_iris.items():
        oracle_iri = oracle_iris.get(element_id)
        if oracle_iri is not None and isinstance(engine_iri, str) and isinstance(oracle_iri, str):
            engine_to_oracle[URIRef(engine_iri)] = URIRef(oracle_iri)

    # Map oracle graph into the engine namespace and check subset.
    oracle_to_engine = {v: k for k, v in engine_to_oracle.items()}
    remapped_oracle = remap_graph(oracle_graph, oracle_to_engine)
    oracle_triples = set(remapped_oracle)
    engine_triples = set(engine_graph)
    missing = sorted(' '.join(t.n3() for t in tpl) for tpl in oracle_triples - engine_triples)

    # Split the engine graph's disjointness; compare pairs against the frozen set.
    rest, engine_pairs, problems = oracle.split_disjointness(engine_graph)
    engine_pairs_mapped = set()
    for pair in engine_pairs:
        mapped = frozenset(engine_to_oracle.get(x, x) for x in pair)
        engine_pairs_mapped.add(mapped)
    frozen_pairs = {frozenset(URIRef(x) for x in pair) for pair in oracle_record.get('disjointPairs', [])}
    pairs_extra = sorted(sorted(str(x) for x in p) for p in engine_pairs_mapped - frozen_pairs)
    pairs_missing = sorted(sorted(str(x) for x in p) for p in frozen_pairs - engine_pairs_mapped)

    # Kept subject IRIs (in the oracle namespace), mapped to engine namespace.
    kept_engine_iris = {oracle_to_engine[URIRef(iri)] for iri in oracle_iris.values()
                        if URIRef(iri) in oracle_to_engine}
    rest_triples = set(rest)
    extra_kept = []
    dropped_notes = []
    for tpl in rest_triples:
        s, p, o = tpl
        if s in kept_engine_iris and tpl not in oracle_triples:
            extra_kept.append(' '.join(t.n3() for t in tpl))
        else:
            if isinstance(s, URIRef) and str(s).startswith(base_iri) and s not in kept_engine_iris:
                dropped_notes.append(' '.join(t.n3() for t in tpl))
    return dict(
        status='compared',
        missing=missing,
        disjointPairsExtra=pairs_extra,
        disjointPairsMissing=pairs_missing,
        disjointFormProblems=problems,
        engineTriplesOutsideKeptSubjects=dropped_notes,
        extraKeptSubjectTriples=extra_kept,
        passed=not missing and not extra_kept and not pairs_extra and not pairs_missing and not problems,
    )


# ---------------------------------------------------------------- checks ----

def check_queries(engine_turtle, queries):
    engine_graph = Graph().parse(data=engine_turtle.encode('utf-8'), format='turtle')
    out = []
    for query in queries:
        rows = []
        for row in engine_graph.query(query['text']):
            rows.append([None if term is None else term.n3() for term in row])
        rows.sort(key=repr)
        expected = sorted(query['rows'], key=repr)
        out.append(OrderedDict([
            ('name', query['name']),
            ('expectedRows', len(expected)),
            ('observedRows', len(rows)),
            ('passed', rows == expected),
            ('missingRows', sorted([r for r in expected if r not in rows], key=repr)),
            ('extraRows', sorted([r for r in rows if r not in expected], key=repr)),
        ]))
    return out


def check_rule_findings(report, ufo_rules):
    observed = set(error_rule_ids(report))
    predicted_errors = set(ufo_rules.get('predictedErrorRules', []))
    predicted = {p['rule']: p for p in ufo_rules.get('predictions', [])}
    predicted_no_finding = {r for r, p in predicted.items() if p['prediction'] == 'no-finding'}
    predicted_errors_observed = predicted_errors & observed
    no_finding_but_observed = predicted_no_finding & observed
    unpredicted_observed = observed - set(predicted.keys())
    not_predicted = {r for r, p in predicted.items() if p['prediction'] == 'not-predicted'}
    return OrderedDict([
        ('predictedErrorRules', sorted(predicted_errors)),
        ('observedErrorRules', sorted(observed)),
        ('predictedErrorsMissing', sorted(predicted_errors - observed)),
        ('predictedNoFindingButObserved', sorted(no_finding_but_observed)),
        ('unpredictedObserved', sorted(unpredicted_observed)),
        ('notPredictedRules', sorted(not_predicted)),
        ('notPredictedObserved', sorted(not_predicted & observed)),
        ('notPredictedNote', 'observed only; not counted as pass or fail'),
        ('passed', not (predicted_errors - observed) and not no_finding_but_observed),
    ])


def check_linkage(report, expectations):
    observed_surface = report.get('cartridgeLinkage') or report.get('linkage') or report.get('cartridges')
    expected_entries = expectations['linkage']['cartridges']
    if observed_surface is None:
        return OrderedDict([
            ('status', 'not-produced'),
            ('passed', False),
            ('note', 'engine output reports nothing about cartridges; missing surface is a gap'),
        ])
    # Record whatever the engine said; compare states where present.
    observed_by_id = {}
    if isinstance(observed_surface, list):
        for entry in observed_surface:
            cid = entry.get('cartridgeId') or entry.get('id')
            if cid:
                observed_by_id[cid] = entry
    elif isinstance(observed_surface, dict):
        observed_by_id = observed_surface
    rows = []
    for expected in expected_entries:
        observed = observed_by_id.get(expected['cartridgeId'])
        rows.append(OrderedDict([
            ('cartridgeId', expected['cartridgeId']),
            ('expectedState', expected['expectedState']),
            ('observed', observed),
        ]))
    return OrderedDict([
        ('status', 'produced'),
        ('passed', True),
        ('rows', rows),
        ('note', 'engine surface observed; states recorded, not re-judged (gap reporting only)'),
    ])


# ---------------------------------------------------------------- case -----

def capture_surface(args, case_ref, request, expectations, oracle_bytes, server):
    """Run one surface and compare against the frozen expectations."""
    work = args.scratch / case_ref
    work.mkdir(parents=True, exist_ok=True)
    if server is not None:
        status, body = run_api(server, request)
        raw = body if isinstance(body, dict) else dict(httpStatus=status, body=body)
    else:
        raw = run_cli(args.binary, request, work)

    record = OrderedDict([('surface', 'api' if server else 'cli')])
    if not isinstance(raw, dict) or 'status' not in raw:
        record['execution'] = OrderedDict([('ok', False), ('diagnostic', raw)])
        record['passed'] = False
        return record

    record['raw'] = raw
    record['observedStatus'] = raw.get('status')
    record['statusMatches'] = raw.get('status') == expectations['expectedStatus']
    expected_outside = sorted((f['elementId'], f['pointer'])
                              for f in expectations['outsideProfile']['findings'])
    observed_outside = outside_pairs(raw)
    record['outsideProfile'] = OrderedDict([
        ('expected', expected_outside),
        ('observed', observed_outside),
        ('passed', expected_outside == observed_outside),
    ])
    record['rules'] = check_rule_findings(raw, expectations['ufoRuleErrors'])

    if expectations['oracleGraph']['status'] == 'oracle-computed' and isinstance(raw.get('turtle'), str):
        record['oracle'] = compare_oracle(
            raw['turtle'], raw.get('iriMappings', []), raw.get('baseIri', ''),
            expectations, oracle_bytes)
    else:
        record['oracle'] = OrderedDict([
            ('status', 'not-available'),
            ('reason', expectations['oracleGraph'].get(
                'comparison', 'not available (oracle stops on untyped attribute or structured datatype)')),
            ('gap', True),
        ])

    if isinstance(raw.get('turtle'), str):
        record['queries'] = check_queries(raw['turtle'], expectations['queries'])
    else:
        record['queries'] = []

    record['linkage'] = check_linkage(raw, expectations)
    record['gaps'] = []
    if record['oracle'].get('gap'):
        record['gaps'].append('oracle comparison ' + record['oracle']['reason'])
    if record['linkage']['status'] == 'not-produced':
        record['gaps'].append('cartridge linkage not produced by the engine')
    if isinstance(raw.get('turtle'), str):
        record['validators'] = run_validators(args, raw['turtle'].encode('utf-8'), case_ref)
    else:
        record['validators'] = OrderedDict([('computed', False), ('reason', 'no gUFO output')])

    record['passed'] = bool(
        record['statusMatches'] and record['outsideProfile']['passed']
        and record['rules']['passed']
        and record['oracle'].get('passed', record['oracle'].get('status') == 'not-available')
        and all(q['passed'] for q in record['queries'])
    )
    return record


def run_validators(args, turtle_bytes, case_ref):
    from run_gufo_examples_ontouml import shacl as _shacl, owl_check as _owl_check
    if not args.gufo or not args.owlready_java:
        return OrderedDict([('computed', False)])
    pin = args.pin
    gufo_ttl = subprocess.run(['git', '-C', str(args.gufo), 'show', pin + ':gufo.ttl'],
                              check=True, capture_output=True).stdout
    shapes_ttl = subprocess.run(['git', '-C', str(args.gufo), 'show', pin + ':examples/common/gufoshapes.ttl'],
                                check=True, capture_output=True).stdout
    shacl_result = _shacl(turtle_bytes, gufo_ttl, shapes_ttl)
    with tempfile.TemporaryDirectory() as work:
        pellet_result = _owl_check(turtle_bytes, gufo_ttl, Path(work), args.owlready_java)
    # Same clean-up as the freeze builder: blank-node shape labels and Java log
    # timestamps change per run.
    if isinstance(shacl_result, dict) and isinstance(shacl_result.get('results'), list):
        for row in shacl_result['results']:
            shape = row.get('sourceShape')
            if isinstance(shape, str) and not shape.startswith(('http://', 'https://')):
                row['sourceShape'] = '_:blank'
        shacl_result['results'] = sorted(shacl_result['results'], key=lambda row: json.dumps(row, sort_keys=True))
    if isinstance(pellet_result, dict) and 'detail' in pellet_result:
        pellet_result['detail'] = '\n'.join(
            line for line in str(pellet_result['detail']).splitlines() if line.startswith(('ERROR', 'WARNING')))
    return OrderedDict([('computed', True), ('gufoshapes', shacl_result), ('pellet', pellet_result)])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--freeze', type=Path, required=True)
    parser.add_argument('--binary', type=Path, required=True)
    parser.add_argument('--binary-sha256', required=True)
    parser.add_argument('--source-commit', required=True)
    parser.add_argument('--api-base', help='http://127.0.0.1:PORT; omit to start `ontograph serve`')
    parser.add_argument('--gufo', type=Path, help='nemo-ufes/gufo checkout at the pin')
    parser.add_argument('--owlready-java', type=Path, help='Java for owlready2 Pellet')
    parser.add_argument('--jena-home', type=Path)
    parser.add_argument('--jena-java', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--owner-record', help='optional owner record file to note the #3813 freeze line')
    parser.add_argument('--pin', default='f412254')
    args = parser.parse_args()

    freeze = args.freeze.resolve()
    manifest = json.loads((freeze / 'manifest.v1.json').read_text(encoding='utf-8'))
    require(manifest['schemaVersion'] == 'ontograph.held-out-1.freeze.v2', 'not a held-out-1 v2 freeze')

    binary_bytes = args.binary.resolve().read_bytes()
    require(sha(binary_bytes) == args.binary_sha256, 'binary SHA-256 mismatch')
    require(DIGEST.fullmatch(args.binary_sha256), 'malformed binary SHA-256')
    require(re.fullmatch(r'[a-f0-9]{40}', args.source_commit), 'malformed source commit')

    # Verify every freeze binding against the files on disk.
    for case in manifest['cases']:
        for key in ('convertedModel', 'conversionReport', 'instances', 'expectations', 'oracle'):
            binding = case[key]
            # An empty bound file is valid when its digest matches (the oracle
            # file is empty where the oracle stops; #4010).
            require(sha((freeze / binding['path']).read_bytes()) == binding['sha256'],
                    case['caseRef'] + ': ' + key + ' digest mismatch')

    require(not args.output.exists(), 'use a fresh --output directory')
    args.output.mkdir(parents=True)
    args.scratch = args.output / 'scratch'
    args.scratch.mkdir()

    server = None
    api_base = args.api_base
    if api_base:
        import urllib.request
        server = Server(args.binary, args.scratch)
        server.base = api_base
    else:
        server = Server(args.binary, args.scratch)
        server.start(0)
        api_base = server.base

    results = OrderedDict([('schemaVersion', 'ontograph.held-out-1.run.v2'), ('cases', [])])
    expectations_by_case = {}
    try:
        for case in manifest['cases']:
            ref = case['caseRef']
            model_text = (freeze / case['convertedModel']['path']).read_text(encoding='utf-8')
            instance_text = (freeze / case['instances']['path']).read_text(encoding='utf-8')
            expectations = json.loads((freeze / case['expectations']['path']).read_text(encoding='utf-8'))
            expectations_by_case[ref] = expectations
            request = dict(
                modelSource=model_text, instanceSource=instance_text,
                options=dict(profileRef=PROFILE_REF, iriPolicy='name',
                             enforceRules=True, constructProfile='NINE-1',
                             # The converted catalog model has no namespace; use
                             # the frozen catalog namespace the oracle used.
                             baseIri=expectations['oracleGraph']['namespace']))
            oracle_bytes = (freeze / case['oracle']['path']).read_bytes()
            cli = capture_surface(args, ref, request, expectations, oracle_bytes, None)
            api = capture_surface(args, ref, request, expectations, oracle_bytes, server)
            # CLI-vs-API parity on the semantic fields.
            parity = OrderedDict([
                ('statusEqual', cli.get('raw', {}).get('status') == api.get('raw', {}).get('status')),
                ('outsideEqual', cli.get('outsideProfile', {}).get('observed')
                 == api.get('outsideProfile', {}).get('observed')),
                ('graphDigestEqual', cli.get('raw', {}).get('graphDigest')
                 == api.get('raw', {}).get('graphDigest')),
                ('tripleCountEqual', cli.get('raw', {}).get('tripleCount')
                 == api.get('raw', {}).get('tripleCount')),
            ])
            parity['passed'] = all(v for k, v in parity.items())

            # Validators on each surface's engine graph. Where the freeze holds
            # validator results (oracle computed) the conforms/consistent values
            # must equal the frozen ones, including frozen failures; otherwise
            # they are recorded as observed (fallback) and not judged.
            frozen = expectations['validators']
            validators = OrderedDict()
            for name, surf in (('cli', cli), ('api', api)):
                observed = surf.get('validators', OrderedDict([('computed', False)]))
                row = OrderedDict([('observed', observed)])
                if frozen.get('computed') and observed.get('computed'):
                    row['mode'] = 'compare-with-frozen'
                    row['frozenShaclConforms'] = frozen['gufoshapes']['conforms']
                    row['frozenPelletConsistent'] = frozen['pellet']['consistent']
                    row['shaclMatches'] = observed['gufoshapes']['conforms'] == frozen['gufoshapes']['conforms']
                    row['pelletMatches'] = (observed['pellet']['consistent'] == frozen['pellet']['consistent']
                                            and sorted(observed['pellet'].get('unsatisfiable', []))
                                            == sorted(frozen['pellet'].get('unsatisfiable', [])))
                    row['passed'] = row['shaclMatches'] and row['pelletMatches']
                elif observed.get('computed'):
                    row['mode'] = 'observed-only (fallback)'
                else:
                    row['mode'] = 'not-computed'
                    row['passed'] = False if frozen.get('computed') else None
                validators[name] = row
            validators['passed'] = all(v.get('passed') is not False for v in validators.values() if isinstance(v, dict))
            gaps = sorted(set(cli.get('gaps', []) + api.get('gaps', [])))
            entry = OrderedDict([
                ('caseRef', ref),
                ('expectedStatus', expectations['expectedStatus']),
                ('cli', cli),
                ('api', api),
                ('parity', parity),
                ('validators', validators),
                ('inProfilePassed', cli['passed'] and api['passed'] and parity['passed']
                 and validators['passed']),
                ('gaps', gaps),
                ('passed', cli['passed'] and api['passed'] and parity['passed']
                 and validators['passed'] and not gaps),
            ])
            results['cases'].append(entry)
    finally:
        if api_base is None or args.api_base is None:
            server.stop()

    raw_dir = args.output / 'raw'
    raw_dir.mkdir()
    for entry in results['cases']:
        case_raw = raw_dir / entry['caseRef']
        case_raw.mkdir()
        write_json(case_raw / 'cli.json', entry['cli'].get('raw', {}))
        write_json(case_raw / 'api.json', entry['api'].get('raw', {}))
        entry['cli']['raw'] = 'raw/%s/cli.json' % entry['caseRef']
        entry['api']['raw'] = 'raw/%s/api.json' % entry['caseRef']

    results['passCount'] = sum(1 for c in results['cases'] if c['passed'])
    results['failCount'] = len(results['cases']) - results['passCount']
    results['ownerFreezeLine'] = 'owner freeze line: pending'
    if args.owner_record and Path(args.owner_record).exists():
        text = Path(args.owner_record).read_text(encoding='utf-8')
        m = re.search(r'HELD-OUT-1 freeze (sha256:[a-f0-9]{64})', text)
        if m:
            results['ownerFreezeLine'] = m.group(1)
    results['inProfilePassCount'] = sum(1 for c in results['cases'] if c['inProfilePassed'])
    results['gapCount'] = sum(len(c['gaps']) for c in results['cases'])
    results['passed'] = results['failCount'] == 0
    results['heldOut1Met'] = results['passed']

    write_json(args.output / 'results.v1.json', results)
    def vstate(row):
        obs = row.get('observed', {})
        if not obs.get('computed'):
            return 'not computed', 'not computed'
        return ('conforms' if obs['gufoshapes']['conforms'] else 'violations (%d)' % len(obs['gufoshapes'].get('results') or []),
                'consistent' if obs['pellet']['consistent'] else 'inconsistent')

    def frozen_v(exp):
        v = exp['validators']
        if not v.get('computed'):
            return 'observe only', 'observe only'
        return ('conforms' if v['gufoshapes']['conforms'] else 'violations',
                'consistent' if v['pellet']['consistent'] else 'inconsistent')

    lines = ['| case | surface | status exp / obs | refusals exp / obs | rules | SHACL exp / obs | Pellet exp / obs | oracle | linkage exp / obs | in-profile | gaps |',
             '| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |']
    for entry in results['cases']:
        exp = expectations_by_case[entry['caseRef']]
        fs, fp = frozen_v(exp)
        proposed = sum(1 for c in exp['linkage']['cartridges'] if c['expectedState'] == 'proposed')
        for surface in ('cli', 'api'):
            rec = entry[surface]
            obs_status = rec.get('observedStatus', 'n/a')
            out = rec.get('outsideProfile', {})
            vs, vp = vstate(entry['validators'][surface])
            lines.append('| %s | %s | %s / %s | %d / %d %s | %s | %s / %s | %s / %s | %s | %d proposed / %s | %s | %d |' % (
                entry['caseRef'], surface.upper(), entry['expectedStatus'], obs_status,
                len(out.get('expected', [])), len(out.get('observed', [])), 'ok' if out.get('passed') else 'MISMATCH',
                'ok' if rec.get('rules', {}).get('passed') else 'FAIL',
                fs, vs, fp, vp, rec.get('oracle', {}).get('status', 'n/a'),
                proposed, rec.get('linkage', {}).get('status', 'n/a'),
                'pass' if rec.get('passed') else 'FAIL', len(rec.get('gaps', []))))
    (args.output / 'table.md').write_text('\n'.join(lines) + '\n', encoding='utf-8')

    print('HELD-OUT-1 observed %d pass, %d fail' % (results['passCount'], results['failCount']))
    for entry in results['cases']:
        print('  %s: %s' % (entry['caseRef'], 'pass' if entry['passed'] else 'FAIL'))
    return 0 if results['passed'] else 1


if __name__ == '__main__':
    sys.exit(main())
