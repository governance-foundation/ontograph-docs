"""Check that native receipts bind to the frozen M3 Linux build."""
from hashlib import sha256
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def read(path):
    return json.loads((ROOT / path).read_bytes())


def check(condition, message):
    if not condition:
        raise ValueError(message)


def check_build(receipt, lock, label, fields=None):
    fields = fields or {key: key for key in ('sourceCommit', 'binarySha256', 'archiveSha256', 'manifestSha256')}
    for field, key in fields.items():
        check(receipt[field] == lock[key], f'{label} {field} differs from the pin')


def outcomes(checks):
    result = {}
    for row in checks.values():
        result[row['status']] = result.get(row['status'], 0) + 1
    return result


def main():
    lock = read('build/pins-optimized.json')
    build = lock['linuxArchive']
    executable = read('build/m3-optimized-executable.json')
    check_build(executable, build, 'executable', {'sourceCommit': 'sourceCommit', 'binarySha256': 'binarySha256'})
    custody = read('custody.json')
    for path, binding in custody.items():
        actual = 'sha256:' + sha256((ROOT / path).read_bytes()).hexdigest()
        check(actual == binding['publishedSha256'], f'Published digest changed for {path}')
    journey = read('journey/receipt.json')
    check_build(journey['candidate'], build, 'GA-1')
    check(journey['inputs'] == lock['inputs'] and journey['canon'] == lock['canon'], 'GA-1 input pins differ')
    observed = {surface: sum(row['match'] for row in record['answers']) for surface, record in journey['runs'].items()}
    check(set(observed) == {'cli', 'api'}, 'GA-1 needs two surface receipts')
    if journey['outcome'] == 'pass':
        check(all(count == 6 for count in observed.values()), 'Pass needs six exact matches on each surface')
        check(all(record['reopened']['exactParity'] for record in journey['runs'].values()),
              'Pass needs exact reopened transport parity')
    print(f'GA-1 oracle matches {observed}')
    controls = read('controls/receipt.json')
    check_build(controls['binary'], build, 'GA-2 and GA-5')
    check(len(controls['items']) == 12, 'Product promise receipt is incomplete')
    families = dict(controls['negativeControls'])
    promotion = {surface: entry.get('operations', {}).get('missing-validation', {})
                 for surface, entry in journey['runs'].items()}
    if all(promotion.values()):
        check(promotion['cli']['exit'] == 66 and promotion['api']['http'] == 409,
              'Missing validation propagation did not return the expected CLI and API refusals')
        for refusal in promotion.values():
            evidence = refusal['control']
            check(evidence['before'] == evidence['after'] and evidence['answerStatus'] == 'unknown',
                  'Missing validation refusal did not preserve the prior unknown state')
        families['governed-promotion-missing-validation'] = {'status': 'pass'}
    print(f"GA-2 {outcomes(families)}")
    print(f"GA-5 {outcomes(controls['items'])}")
    for label in ('perspectives', 'inferred'):
        path = ROOT / label / 'receipt.json'
        if path.is_file():
            check_build(json.loads(path.read_bytes())['binary'], build, label)
    for kind in ('stock', 'linked'):
        path = ROOT / 's05' / f'{kind}.json'
        if not path.is_file():
            continue
        report = json.loads(path.read_bytes())
        check(report['sourceCommit'] == build['sourceCommit'], f'S05 {kind} source pin differs')
        check_build(report['custodyBefore'], build, f'S05 {kind}', {key: key for key in
                    ('archiveSha256', 'binarySha256', 'manifestSha256')})
        check(report['custodyBefore'] == report['custodyAfter'], 'S05 installed bytes changed')
        if kind == 'linked' and 'inputGovernedReceiptDigest' in report:
            check(report['inputGovernedReceiptDigest'] == custody['journey/receipt.json']['nativeSha256'],
                  'Linked S05 belongs to a different journey')
        print(f"S05 {kind} {report.get('outcome', 'unobserved')}")
    path = ROOT / 'standards/receipt.json'
    if path.is_file():
        report = json.loads(path.read_bytes())
        check_build(report['runtime'], build, 'standards', {'sourceCommit': 'sourceCommit', 'executable': 'binarySha256',
                    'archive': 'archiveSha256', 'manifest': 'manifestSha256'})
    print('Recorded runtime bindings match the frozen build')


if __name__ == '__main__':
    main()
