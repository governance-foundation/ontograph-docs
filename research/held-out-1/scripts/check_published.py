#!/usr/bin/env python3
"""Check the published HELD-OUT-1 evidence: every file listed in SHA256SUMS
matches, and the per-model table in README.md is the one derived from
outputs/run-3/results.v1.json and the frozen expectations."""
import hashlib
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BEGIN, END = '<!-- table:begin -->', '<!-- table:end -->'


def table():
    results = json.loads((ROOT / 'outputs/run-3/results.v1.json').read_text(encoding='utf-8'))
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
    if '--print-table' in sys.argv:
        print(table())
    print('PASS' if ok else 'FAIL')
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
