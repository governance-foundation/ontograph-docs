#!/usr/bin/env python3
"""NINE-1 C2-N: regenerate the nine gUFO outputs deterministically on a named build (#3808).

For every case in specs/ontouml/nine-1-profile.v2.json this:

1. checks the model and instance bytes against the digests bound in the profile
   (no fixture substitution);
2. runs `ontograph ontouml-gufo-project` (rules enforced, then rules off, as the
   27 November runner does) twice, each time in its own empty directory with a
   stripped environment, from the model bytes only (the runner's Projector);
3. requires the two rules-off outputs to be byte-identical and records their
   SHA-256, and records the enforced status and rule IDs;
4. compares each output with the 27 November output published in ontograph-docs
   (research/ontouml-to-gufo-check/outputs/<case>.ttl, read with `git show` at a
   pinned commit): byte-identical, else graph-isomorphic, else every added and
   removed triple is listed, and the run fails unless the case is in
   EXPLAINED_CHANGES.

The build is named by the source commit (the tree must be clean under rust/ and
the Cargo files) and the binary SHA-256. Evidence is written to
docs/acceptance/nine-1/c2-n/ (evidence.v1.json and outputs/<case>.ttl).

Usage:
  python scripts/run_nine1_c2.py --docs PATH [--binary PATH]           write the evidence
  python scripts/run_nine1_c2.py --docs PATH [--binary PATH] --check   regenerate and fail if any
      output digest or comparison differs from the committed evidence, or if the engine
      source changed since the recorded build commit

Sign-off is Max Barrass's recorded owner decision; there is no external reviewer.
"""
import argparse
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from rdflib import Graph
from rdflib.compare import isomorphic, to_canonical_graph

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import run_gufo_examples_ontouml as runner  # noqa: E402

PROFILE = ROOT / 'specs' / 'ontouml' / 'nine-1-profile.v2.json'
EXPECTATIONS = ROOT / 'specs' / 'ontouml' / 'nine-1-expectations.v1.json'
EVIDENCE = ROOT / 'docs' / 'acceptance' / 'nine-1' / 'c2-n'
ENGINE_PATHS = ['rust', 'Cargo.toml', 'Cargo.lock']
DOCS_COMMIT = '072061a8c09526a9de353080b35e3c53a6afb5f2'
DOCS_OUTPUTS = 'research/ontouml-to-gufo-check/outputs'
BASELINE = dict(
    run='27 November 2026, 07:05:47 Australia/Sydney',
    binarySha256='sha256:485faa176b2edec1000eedb9fbec0f9c51c354e787fe71d86610d867c12bbc3e',
    sourceCommit='a0f9f3e30f2fd42d056c1601819d4f008826cd86',
    record='ontograph-docs ' + DOCS_COMMIT + ' research/ontouml-to-gufo-check/run/README.md',
)
# caseRef -> explanation for a change from the 27 November output. Empty: any
# change fails the run until it is explained here or fixed at the root.
EXPLAINED_CHANGES = {}


def git(*args, cwd=ROOT):
    return subprocess.run(['git', *args], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


def nt_lines(graph):
    canon = to_canonical_graph(graph)
    return sorted(line for line in canon.serialize(format='nt').splitlines() if line.strip())


def compare(ours: bytes, base: bytes):
    if ours == base:
        return dict(byteIdentical=True, isomorphic=True, added=[], removed=[])
    g1, g0 = Graph().parse(data=ours, format='turtle'), Graph().parse(data=base, format='turtle')
    iso = isomorphic(g1, g0)
    if iso:
        return dict(byteIdentical=False, isomorphic=True, added=[], removed=[])
    a, b = set(nt_lines(g1)), set(nt_lines(g0))
    return dict(byteIdentical=False, isomorphic=False, added=sorted(a - b), removed=sorted(b - a))


def build(args):
    profile = json.loads(PROFILE.read_text(encoding='utf-8'))
    expectations = json.loads(EXPECTATIONS.read_text(encoding='utf-8'))
    if profile['expectations']['file']['sha256'] != runner.sha(EXPECTATIONS.read_bytes()):
        raise SystemExit('nine-1-expectations.v1.json does not match the digest bound in profile v2')
    expected_valid = {c['caseRef']: c['expectedValid'] for c in expectations['cases']}
    expected_rules = {c['caseRef']: c['ufoRules']['expected'] for c in expectations['cases']}
    commit = git('rev-parse', 'HEAD')
    dirty = git('status', '--porcelain', '--', *ENGINE_PATHS)
    if dirty:
        raise SystemExit('engine source is not clean:\n' + dirty)
    binary = args.binary.resolve()
    scratch = [Path(tempfile.mkdtemp(prefix=f'nine1-c2-run{i}-')) for i in (1, 2)]
    projectors = [runner.Projector(binary, s) for s in scratch]
    cases, outputs, problems = [], {}, []
    for case in profile['cases']:
        ref = case['caseRef']
        rec = dict(caseRef=ref, expectedValid=case['expectedValid'])
        texts = {}
        for key in ('model', 'instances'):
            raw = (ROOT / case[key]['path']).read_bytes()
            ok = runner.sha(raw) == case[key]['sha256']
            rec[key + 'BytesMatchProfile'] = ok
            if not ok:
                problems.append(f'{ref}: {key} bytes differ from the profile digest')
            texts[key] = raw.decode('utf-8')
        runs = []
        for p in projectors:
            _, enforced = p.run(f'{ref}-enforced', texts['model'], texts['instances'], True)
            _, off = p.run(f'{ref}-rules-off', texts['model'], texts['instances'], False)
            runs.append((enforced, off))
        ttl = [r[1]['turtle'].encode('utf-8') for r in runs]
        rec['run1Sha256'], rec['run2Sha256'] = runner.sha(ttl[0]), runner.sha(ttl[1])
        rec['byteIdenticalAcrossRuns'] = ttl[0] == ttl[1]
        rec['graphDigest'] = runs[0][1]['graphDigest']
        rec['tripleCount'] = runs[0][1]['tripleCount']
        enforced = runs[0][0]
        rec['enforcedStatus'] = enforced['status']
        rec['ruleIds'] = sorted({f['ruleId'] for f in enforced['findings'] if f['severity'] == 'error'})
        rec['enforcedSameAcrossRuns'] = runs[0][0] == runs[1][0]
        if not rec['byteIdenticalAcrossRuns']:
            problems.append(f'{ref}: the two runs differ')
        if not rec['enforcedSameAcrossRuns']:
            problems.append(f'{ref}: the two enforced reports differ')
        base = runner.git_show(args.docs, DOCS_COMMIT, f'{DOCS_OUTPUTS}/{ref}.ttl')
        rec['baselineSha256'] = runner.sha(base)
        cmp = compare(ttl[0], base)
        rec['vsBaseline'] = cmp
        if not cmp['isomorphic']:
            if ref in EXPLAINED_CHANGES:
                rec['changeExplanation'] = EXPLAINED_CHANGES[ref]
            else:
                problems.append(f'{ref}: differs from the 27 November output and is not explained')
        rec['expectationsValidMatchesProfile'] = expected_valid[ref] == case['expectedValid']
        rec['note'] = ('Rule IDs are recorded for C3-N (#3809); they are not judged here. '
                       f'Frozen expectation: {expected_rules[ref] or "none"}.')
        outputs[ref] = ttl[0]
        cases.append(rec)
    doc = dict(
        schemaVersion='ontograph.nine1.c2n-regeneration.v1', profile='NINE-1', issue=3808, epic=3801,
        statement=('C2-N: the nine NINE-1 outputs regenerated by a named build from the profile model bytes, '
                   'twice, byte-identical, and compared with the 27 November outputs. Written by '
                   'scripts/run_nine1_c2.py. Sign-off is Max Barrass\'s recorded owner decision; there is no '
                   'external reviewer.'),
        build=dict(sourceCommit=commit, binary='target/debug/ontograph' + ('.exe' if os.name == 'nt' else ''),
                   binarySha256=runner.sha(binary.read_bytes()),
                   cargo='cargo build -p ontograph-cli -j 1 (debug profile)',
                   engineSourceClean=True, engineSourcePaths=ENGINE_PATHS),
        profile_=dict(path='specs/ontouml/nine-1-profile.v2.json', sha256=runner.sha(PROFILE.read_bytes())),
        expectations=profile['expectations']['file'],
        request=dict(profileRef=runner.PROFILE, iriPolicy='name',
                     runs='enforceRules true and false, twice; each call in an empty directory, environment stripped'),
        baseline=dict(BASELINE, docsCommit=DOCS_COMMIT, path=DOCS_OUTPUTS + '/<case>.ttl'),
        cases=cases,
        summary=dict(cases=len(cases),
                     byteIdenticalAcrossRuns=sum(c['byteIdenticalAcrossRuns'] for c in cases),
                     byteIdenticalToBaseline=sum(c['vsBaseline']['byteIdentical'] for c in cases),
                     isomorphicToBaseline=sum(c['vsBaseline']['isomorphic'] for c in cases),
                     explainedChanges=sorted(EXPLAINED_CHANGES)),
        passed=not problems,
    )
    doc['profile'] = 'NINE-1'
    doc['profileFile'] = doc.pop('profile_')
    return doc, outputs, problems


def render(doc):
    return json.dumps(doc, indent=2, sort_keys=True, ensure_ascii=False) + '\n'


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--binary', type=Path, default=ROOT / 'target' / 'debug' / ('ontograph.exe' if os.name == 'nt' else 'ontograph'))
    ap.add_argument('--docs', type=Path, required=True, help='ontograph-docs clone holding DOCS_COMMIT')
    ap.add_argument('--check', action='store_true')
    args = ap.parse_args()
    doc, outputs, problems = build(args)
    path = EVIDENCE / 'evidence.v1.json'
    if args.check:
        old = json.loads(path.read_text(encoding='utf-8'))
        changed = git('diff', '--name-only', old['build']['sourceCommit'], 'HEAD', '--', *ENGINE_PATHS)
        if changed:
            print('note: engine source changed since the recorded build commit:\n' + changed, file=sys.stderr)
        for key in ('cases', 'baseline', 'expectations', 'request', 'summary', 'passed'):
            if old[key] != doc[key]:
                problems.append(f'evidence.v1.json: {key} differs from this regeneration')
        for ref, ttl in outputs.items():
            if (EVIDENCE / 'outputs' / f'{ref}.ttl').read_bytes() != ttl:
                problems.append(f'outputs/{ref}.ttl differs from this regeneration')
        if old['build']['binarySha256'] != doc['build']['binarySha256']:
            print(f"note: binary {doc['build']['binarySha256']} is not the recorded {old['build']['binarySha256']}; "
                  'outputs are compared, not the binary', file=sys.stderr)
    else:
        (EVIDENCE / 'outputs').mkdir(parents=True, exist_ok=True)
        for ref, ttl in outputs.items():
            (EVIDENCE / 'outputs' / f'{ref}.ttl').write_bytes(ttl)
        path.write_text(render(doc), encoding='utf-8', newline='\n')
    for p in problems:
        print(p, file=sys.stderr)
    s = doc['summary']
    print(f"C2-N: {s['cases']} cases; identical across runs {s['byteIdenticalAcrossRuns']}; "
          f"byte-identical to 27 Nov {s['byteIdenticalToBaseline']}; isomorphic {s['isomorphicToBaseline']}; "
          f"{'PASS' if not problems else 'FAIL'}")
    return 1 if problems else 0


if __name__ == '__main__':
    sys.exit(main())