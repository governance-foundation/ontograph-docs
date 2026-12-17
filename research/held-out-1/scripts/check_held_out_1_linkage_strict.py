#!/usr/bin/env python3
"""Strict HELD-OUT-1 cartridge linkage check.

The frozen runner (scripts/run_held_out_1_v2.py) only records whether the
engine produced a linkage surface; it does not compare states.  This check
compares, per case, per surface (cli, api) and per cartridge, the engine's
cartridgeLinkage entry against the frozen expectation:
  - state must equal expectedState,
  - matchedModelElementIds must equal exactly,
  - matchedCartridgeTermIds must equal exactly.
A missing surface or a missing cartridge entry is a failure, never a pass.
It reads only the freeze and the run's raw reports, and changes neither.
"""
import argparse
import hashlib
import json
from collections import OrderedDict
from pathlib import Path


def sha(path):
    return 'sha256:' + hashlib.sha256(Path(path).read_bytes()).hexdigest()


def check_surface(report, expected_entries):
    surface = report.get('cartridgeLinkage') if isinstance(report, dict) else None
    if surface is None:
        return OrderedDict([('status', 'not-produced'), ('passed', False), ('rows', [])])
    observed = {e.get('cartridgeId'): e for e in surface}
    rows = []
    for exp in expected_entries:
        obs = observed.get(exp['cartridgeId'])
        if obs is None:
            rows.append(OrderedDict([('cartridgeId', exp['cartridgeId']), ('passed', False),
                                     ('reason', 'cartridge entry missing')]))
            continue
        checks = OrderedDict([
            ('state', [exp['expectedState'], obs.get('state')]),
            ('matchedModelElementIds', [sorted(exp['matchedModelElementIds']),
                                        sorted(obs.get('matchedModelElementIds') or [])]),
            ('matchedCartridgeTermIds', [sorted(exp['matchedCartridgeTermIds']),
                                         sorted(obs.get('matchedCartridgeTermIds') or [])]),
        ])
        mismatches = [k for k, (a, b) in checks.items() if a != b]
        rows.append(OrderedDict([
            ('cartridgeId', exp['cartridgeId']),
            ('expectedState', exp['expectedState']),
            ('observedState', obs.get('state')),
            ('mismatches', mismatches),
            ('passed', not mismatches),
        ]))
    extra = sorted(set(observed) - {e['cartridgeId'] for e in expected_entries})
    passed = all(r['passed'] for r in rows) and not extra
    return OrderedDict([('status', 'produced'), ('passed', passed),
                        ('unexpectedCartridges', extra), ('rows', rows)])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--freeze', type=Path, required=True)
    ap.add_argument('--run', type=Path, required=True, help='run directory with raw/<case>/{cli,api}.json')
    ap.add_argument('--output', type=Path, required=True)
    args = ap.parse_args()
    manifest_path = args.freeze / 'manifest.v1.json'
    manifest = json.loads(manifest_path.read_text(encoding='utf-8'))
    out = OrderedDict([
        ('schemaVersion', 'ontograph.held-out-1.linkage-strict.v1'),
        ('freezeManifestSha256', sha(manifest_path)),
        ('freezeDigest', manifest.get('freezeDigest')),
        ('cases', []),
    ])
    for case in manifest['cases']:
        ref = case['caseRef']
        exp = json.loads((args.freeze / case['expectations']['path']).read_text(encoding='utf-8'))
        entries = exp['linkage']['cartridges']
        rec = OrderedDict([('caseRef', ref),
                           ('expectedProposed', sum(1 for e in entries if e['expectedState'] == 'proposed'))])
        for surface in ('cli', 'api'):
            raw = args.run / 'raw' / ref / (surface + '.json')
            report = json.loads(raw.read_text(encoding='utf-8')) if raw.exists() else None
            rec[surface] = check_surface(report, entries)
            if raw.exists():
                rec[surface]['rawSha256'] = sha(raw)
        rec['passed'] = rec['cli']['passed'] and rec['api']['passed']
        out['cases'].append(rec)
    out['passCount'] = sum(1 for c in out['cases'] if c['passed'])
    out['caseCount'] = len(out['cases'])
    args.output.write_text(json.dumps(out, indent=2) + '\n', encoding='utf-8')
    for c in out['cases']:
        def summ(s):
            if s['status'] != 'produced':
                return s['status']
            bad = [r for r in s['rows'] if not r['passed']]
            return 'ok' if s['passed'] else '%d cartridge mismatch(es)' % len(bad)
        print('%-22s cli=%s api=%s' % (c['caseRef'], summ(c['cli']), summ(c['api'])))
    print('strict linkage: %d of %d cases pass' % (out['passCount'], out['caseCount']))
    return 0 if out['passCount'] == out['caseCount'] else 1


if __name__ == '__main__':
    raise SystemExit(main())

