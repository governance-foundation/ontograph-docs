"""CP-SRC-001..007: deterministic observations, never review/adoption."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess


def digest(data):
    return hashlib.sha256(data).hexdigest()


def git(root, *args):
    # Trust only the explicitly supplied source root for this subprocess.
    return subprocess.check_output(
        ['git', '-c', f'safe.directory={root.resolve().as_posix()}', '-C', str(root), *args]
    )


def tree(root, revision):
    result = {}
    for entry in git(root, 'ls-tree', '-rz', revision).split(b'\0'):
        if not entry:
            continue
        header, name = entry.split(b'\t', 1)
        mode, kind, oid = header.decode().split()
        if kind != 'blob' or mode not in ('100644', '100755'):
            raise ValueError(f'Unsafe/non-file source: {name!r}')
        result[name.decode('utf-8')] = oid
    return result


def source_bytes(root, path, oid):
    target = root / path
    for part in [target, *target.parents]:
        if part == root:
            break
        if part.is_symlink() or (hasattr(part, 'is_junction') and part.is_junction()):
            raise ValueError(f'Unsafe source path: {target}')
    raw = target.read_bytes()
    actual = hashlib.sha1(b'blob ' + str(len(raw)).encode() + b'\0' + raw).hexdigest()
    if actual != oid:
        # Git may legitimately check out text with CRLF. Preserve those bytes
        # separately, but use committed source bytes as the authoritative input.
        raw = git(root, 'cat-file', 'blob', oid)
        actual = hashlib.sha1(b'blob ' + str(len(raw)).encode() + b'\0' + raw).hexdigest()
        if actual != oid:
            raise ValueError(f'Source object drift: {path}')
    return raw


def inspect_artifact(path, raw, oid):
    row = {'path': path, 'gitBlob': oid, 'sha256': digest(raw), 'bytes': len(raw)}
    ext = Path(path).suffix.lower()
    row['kind'] = ('metadata' if Path(path).name.startswith('metadata') else
                   {'.json': 'model-json', '.ttl': 'turtle', '.vpp': 'opaque-vpp',
                    '.png': 'diagram', '.jpg': 'diagram', '.svg': 'diagram'}.get(
                       ext, 'other'))
    if ext == '.json':
        row['kind'] = 'model-json'
    if ext in ('.json', '.ttl', '.yaml', '.md', '.bib', '.txt', '.svg'):
        try:
            value = raw.decode('utf-8-sig')
            row['encoding'] = 'utf-8-bom' if raw.startswith(b'\xef\xbb\xbf') else 'utf-8'
        except UnicodeDecodeError:
            row['encoding'] = 'undecodable-as-utf-8'
            return row
        if ext == '.json':
            try:
                parsed = json.loads(value)
                row['jsonStatus'] = 'parsed-not-semantically-qualified'
                row['schemaDeclaration'] = {k: parsed[k] for k in
                                            ('$schema', 'schemaVersion', 'version', 'type')
                                            if isinstance(parsed, dict) and k in parsed}
            except (ValueError, TypeError):
                row['jsonStatus'] = 'malformed'
        if row['kind'] == 'metadata':
            row['licenseDeclarations'] = sorted(set(
                re.findall(r'dct:license\s+<([^>]+)>', value) +
                re.findall(r'^license:\s*(\S.*?)\s*$', value, re.M)))
    else:
        row['encoding'] = 'binary-or-uninterpreted'
    return row


def reconcile_sets(frozen, current):
    if len(frozen) != len(set(frozen)):
        raise ValueError('Duplicate frozen model identity')
    return {'added': sorted(set(current) - set(frozen)),
            'removed': sorted(set(frozen) - set(current))}


def build_report(product, catalog, research, baseline):
    frozen_path = 'docs/plans/cartridge-creation-inventory.v1.json'
    frozen_raw = (product / frozen_path).read_bytes()
    frozen = json.loads(frozen_raw)
    pins = {name: git(root, 'rev-parse', 'HEAD').decode().strip()
            for name, root in [('catalog', catalog), ('research', research)]}
    for root in (catalog, research):
        if git(root, 'status', '--porcelain', '--untracked-files=no').strip():
            raise ValueError(f'Tracked source changes must be separately reconciled: {root}')
    ct, rt, pt = tree(catalog, pins['catalog']), tree(research, pins['research']), tree(product, baseline)
    observed = sorted({p.split('/')[1] for p in ct if p.startswith('models/')})
    ids = [r['candidateId'] for r in frozen['modelCandidates']]
    names = [r['sourcePath'].removeprefix('models/') for r in frozen['modelCandidates']]
    if len(ids) != len(set(ids)):
        raise ValueError('Duplicate frozen candidate ID')
    changes = reconcile_sets(names, observed)
    research_prefix = 'docs/ontouml/reference-artifacts/ontouml-external-test-corpus-v1/sources/ontouml-models/'
    rows = []
    for entry in frozen['modelCandidates']:
        prefix = entry['sourcePath'] + '/'
        artifacts, comparisons = [], []
        for path, oid in sorted(ct.items()):
            if not path.startswith(prefix):
                continue
            raw = source_bytes(catalog, path, oid)
            art = inspect_artifact(path, raw, oid)
            artifacts.append(art)
            retained = research_prefix + path
            if retained in rt:
                other = source_bytes(research, retained, rt[retained])
                comparisons.append({'repository': 'research', 'path': retained,
                                    'sha256': digest(other),
                                    'comparison': 'equal' if other == raw else 'changed'})
            # Exact source-path suffix only. Similar labels are not identity.
            for product_path in pt:
                if product_path.endswith('/' + path):
                    other = source_bytes(product, product_path, pt[product_path])
                    comparisons.append({'repository': 'product', 'path': product_path,
                                        'sha256': digest(other),
                                        'comparison': 'equal' if other == raw else 'changed'})
        # Retained filenames can disappear or be renamed upstream. Account for
        # them independently; equal bytes suggest a distribution rename only.
        for repository, root, objects, retained_prefix in (
                ('research', research, rt, research_prefix), ('product', product, pt, None)):
            compared = {r['path'] for r in comparisons if r['repository'] == repository}
            for retained, oid in sorted(objects.items()):
                marker = '/' + prefix
                relevant = (retained.startswith(retained_prefix + prefix) if retained_prefix
                            else marker in retained)
                if not relevant or retained in compared:
                    continue
                raw = source_bytes(root, retained, oid)
                comparisons.append({'repository': repository, 'path': retained,
                                    'sha256': digest(raw), 'comparison': 'absent-at-original-path',
                                    'equalBytePaths': [a['path'] for a in artifacts
                                                       if a['sha256'] == digest(raw)]})
        licenses = [{'path': a['path'], 'declarations': a['licenseDeclarations']}
                    for a in artifacts if a.get('licenseDeclarations')]
        rows.append({'id': entry['candidateId'], 'sourcePath': entry['sourcePath'],
                     'sourceState': 'present' if artifacts else 'removed',
                     'artifacts': artifacts, 'retainedCopies': comparisons,
                     'retainedCopyCoverage': 'present' if comparisons else 'no-exact-path-copy',
                     'licenseObservations': licenses,
                     'rightsReview': 'pending', 'proposedDisposition': None,
                     'review': {'status': 'pending', 'reviewer': None, 'decisionRef': None},
                     'packageTargets': [], 'deliveryState': 'unqualified',
                     'mandatoryScope': 'not-yet-reviewed-no-exclusion',
                     'openObligations': ['review-purpose-and-package-boundary',
                                         'review-rights-and-research-handoff',
                                         'map-semantic-requirements', 'qualify-user-capabilities']})
    families = []
    for entry in frozen['sourceFamilies']:
        src = entry['sourcePath']
        paths = [p for p in pt if p == src or p.startswith(src + '/')]
        artifacts = []
        for p in sorted(paths):
            raw = source_bytes(product, p, pt[p])
            artifacts.append({'path': p, 'gitBlob': pt[p], 'sha256': digest(raw), 'bytes': len(raw)})
        families.append({'id': entry['id'], 'sourcePath': src, 'artifacts': artifacts,
                         'planningDisposition': entry['disposition'],
                         'frozenSha256': entry.get('sha256'),
                         'frozenHashMatches': (artifacts[0]['sha256'] == entry['sha256'])
                         if entry.get('sha256') and len(artifacts) == 1 else None,
                         'review': {'status': 'pending', 'reviewer': None, 'decisionRef': None},
                         'qualifiedByProgramme': False, 'packageTargets': []})
    if len({r['id'] for r in families}) != len(families):
        raise ValueError('Duplicate family identity')
    return {'schemaVersion': 'ontograph.cartridge-source-observation.v1',
            'status': 'observed-not-reviewed-or-qualified',
            'frozenInventory': {'path': frozen_path, 'sha256': digest(frozen_raw),
                                'modelCount': len(rows), 'familyCount': len(families)},
            'sourcePins': {**pins, 'productBaseline': baseline,
                           'frozenCatalog': frozen['catalogSource']['commit']},
            'catalogChanges': changes, 'currentModelCount': len(observed),
            'artifactCount': sum(len(r['artifacts']) for r in rows),
            'sourceFamilies': families, 'modelCandidates': rows,
            'programmeGates': {f'CP{i}': 'not-passed' for i in range(7)},
            'reviewedDispositions': 0, 'qualifiedPackages': 0}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--product', type=Path, default=Path('.'))
    parser.add_argument('--catalog', type=Path, required=True)
    parser.add_argument('--research', type=Path, required=True)
    parser.add_argument('--product-baseline', required=True)
    parser.add_argument('--output', type=Path, required=True)
    parser.add_argument('--matrix', type=Path)
    args = parser.parse_args()
    report = build_report(args.product.resolve(), args.catalog.resolve(),
                          args.research.resolve(), args.product_baseline)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2, ensure_ascii=False) + '\n', encoding='utf-8', newline='\n')
    if args.matrix:
        args.matrix.parent.mkdir(parents=True, exist_ok=True)
        args.matrix.write_text(render_matrix(report), encoding='utf-8', newline='\n')
    print(json.dumps({k: report[k] for k in ('currentModelCount', 'artifactCount', 'catalogChanges',
                                            'reviewedDispositions', 'qualifiedPackages')}))


def render_matrix(report):
    lines = ['# Every-entry cartridge readiness matrix', '',
             'Generated from [source observations](source-observations.v1.json).',
             'Every row is pending independent disposition review; no package is',
             'qualified by this matrix. Undecided targets do not remove delivery scope.', '',
             '| Entry | Artifacts | License declarations observed | Retained copies | Review / package state |',
             '| --- | ---: | --- | ---: | --- |']
    for row in report['sourceFamilies']:
        lines.append(f"| {row['id']} | {len(row['artifacts'])} | Review source notices | Baseline | Pending / existing-or-undecided |")
    pin = report['sourcePins']['catalog']
    for row in report['modelCandidates']:
        name = row['id'].removeprefix('ontouml-model:')
        rights = sorted({license for a in row['licenseObservations'] for license in a['declarations']})
        licenses = ', '.join(rights) or 'None extracted; review required'
        link = f'https://github.com/OntoUML/ontouml-models/tree/{pin}/{row["sourcePath"]}'
        lines.append(f'| [{name}]({link}) | {len(row["artifacts"])} | {licenses} | {len(row["retainedCopies"])} | Pending / unqualified |')
    return '\n'.join(lines) + '\n'


if __name__ == '__main__':
    main()
