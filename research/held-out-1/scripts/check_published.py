#!/usr/bin/env python3
"""Check the published HELD-OUT-1 evidence: every file listed in SHA256SUMS
matches, the per-model tables in README.md are the ones derived from
outputs/run-3, run-4 and run-5 results.v1.json and the frozen expectations,
and the strict linkage check re-run on outputs/run-4 and outputs/run-5 gives
the published linkage-strict.v1.json of each."""
import hashlib
import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BEGIN, END = '<!-- table:begin -->', '<!-- table:end -->'
LINKED_RUNS = ('run-4', 'run-5')


def table(run='run-3'):
    results = json.loads((ROOT / 'outputs' / run / 'results.v1.json').read_text(encoding='utf-8'))
    rows = ['| Model | Surface | Status exp / obs | Refusals exp / obs | SHACL exp / obs | Pellet exp / obs | Oracle | Linkage exp / obs | In-profile |',
            '| --- | --- | --- | --- | --- | --- | --- | --- | --- |']
    for case in results['cases']:
        exp = json.loads((ROOT / 'inputs/freeze/cases' / case['caseRef'] / 'expectations.v1.json').read_text(encoding='utf-8'))
        v = exp['validators']
        fs = ('conforms' if v['gufoshapes']['conforms'] else 'violations') if v.get('computed') else 'observe'
        fp = ('consistent' if v['pellet']['consistent'] else 'inconsistent') if v.get('computed') else 'observe'
        proposed = sum(1 for c in exp['linkage']['cartridges'] if c['expectedState'] == 'proposed')
        for surface in ('cli', 'api'):
            rec = case[surface]
            obs = case['validators'][surface].get('observed', {})
            if obs.get('computed'):
                os_ = 'conforms' if obs['gufoshapes']['conforms'] else 'violations'
                op = 'consistent' if obs['pellet']['consistent'] else 'inconsistent'
            else:
                os_ = op = 'no graph'
            if 'execution' in rec:
                diag = rec['execution']['diagnostic']
                status = ('refused (exit %s)' % diag['exitCode']) if 'exitCode' in diag else ('refused (HTTP %s)' % diag.get('httpStatus'))
                refusals = '%d / none' % len(exp['outsideProfile']['findings'])
                oracle = 'no graph'
                link = '%d proposed / not run' % proposed
            else:
                status = rec['observedStatus']
                out = rec['outsideProfile']
                refusals = '%d / %d%s' % (len(out['expected']), len(out['observed']), '' if out['passed'] else ' (mismatch)')
                oracle = rec['oracle'].get('status')
                link = '%d proposed / %s' % (proposed, rec['linkage']['status'])
            rows.append('| %s | %s | %s / %s | %s | %s / %s | %s / %s | %s | %s | %s |' % (
                case['caseRef'], surface.upper(), exp['expectedStatus'], status, refusals,
                fs, os_, fp, op, oracle, link, 'pass' if rec.get('passed') else 'FAIL'))
    return '\n'.join(rows)


def linkage_table(run='run-4'):
    data = json.loads((ROOT / 'outputs' / run / 'linkage-strict.v1.json').read_text(encoding='utf-8'))
    rows = ['| Model | Expected proposed | CLI | API |', '| --- | --- | --- | --- |']
    for case in data['cases']:
        def cell(s):
            if s['status'] != 'produced':
                return s['status']
            bad = sum(1 for r in s['rows'] if not r['passed'])
            return 'exact' if s['passed'] else '%d cartridge mismatch(es)' % bad
        rows.append('| %s | %d | %s | %s |' % (case['caseRef'], case['expectedProposed'], cell(case['cli']), cell(case['api'])))
    rows.append('')
    rows.append('Strict linkage: %d of %d models pass on both surfaces.' % (data['passCount'], data['caseCount']))
    return '\n'.join(rows)


def section(readme, begin, end):
    return readme.split(begin, 1)[1].split(end, 1)[0].strip()


def main():
    ok = True
    for line in (ROOT / 'SHA256SUMS').read_text(encoding='utf-8').splitlines():
        digest, rel = line.split('  ', 1)
        if hashlib.sha256((ROOT / rel).read_bytes()).hexdigest() != digest:
            print('digest mismatch:', rel)
            ok = False
    readme = (ROOT / 'README.md').read_text(encoding='utf-8')
    current = readme.split(BEGIN, 1)[1].split(END, 1)[0].strip()
    if current != table():
        print('README table differs from outputs/run-3/results.v1.json')
        ok = False
    for run in LINKED_RUNS:
        tb, te = '<!-- table:%s:begin -->' % run, '<!-- table:%s:end -->' % run
        lb, le = '<!-- linkage:%s:begin -->' % run, '<!-- linkage:%s:end -->' % run
        if section(readme, tb, te) != table(run):
            print('README %s table differs from outputs/%s/results.v1.json' % (run, run))
            ok = False
        if section(readme, lb, le) != linkage_table(run):
            print('README %s linkage table differs from outputs/%s/linkage-strict.v1.json' % (run, run))
            ok = False
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / 'linkage-strict.v1.json'
            subprocess.run([sys.executable, str(ROOT / 'scripts/check_held_out_1_linkage_strict.py'),
                            '--freeze', str(ROOT / 'inputs/freeze'), '--run', str(ROOT / 'outputs' / run),
                            '--output', str(out)], capture_output=True)
            if json.loads(out.read_text(encoding='utf-8')) != json.loads((ROOT / 'outputs' / run / 'linkage-strict.v1.json').read_text(encoding='utf-8')):
                print('strict linkage re-run differs from outputs/%s/linkage-strict.v1.json' % run)
                ok = False
    if '--print-table' in sys.argv:
        print(table())
        for run in LINKED_RUNS:
            print(table(run))
            print(linkage_table(run))
    print('PASS' if ok else 'FAIL')
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
