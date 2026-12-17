#!/usr/bin/env python3
"""Replay the frozen NINE-1 expectations with an extracted Linux archive."""

import argparse
from datetime import datetime
from importlib.metadata import version
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import tarfile
import zipfile
from zoneinfo import ZoneInfo

from run_nine1_c6 import ROOT, SAME_AS_C3C4, build_kit, git, outside, sha, write_json


PROFILE = 'specs/ontouml/nine-1-profile.v2.json'
C3C4 = 'docs/acceptance/nine-1/c3-c4-n/evidence.v1.json'
BRIDGE = 'fixtures/gufo-interoperability/full-reasoner/tool-pin.v1.json'


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(data):
    return 'sha256:' + sha(data)


def binding(data, entry):
    return len(data) == entry['bytes'] and digest(data) == 'sha256:' + entry['sha256'].removeprefix('sha256:')


def repack_bridge(source, tools):
    """Assemble the same pinned classes in the manifest's portable order."""
    entry = json.loads(git('show', f'{source}:{BRIDGE}', binary=True))['bridge']
    target = tools / entry['file']
    if binding(target.read_bytes(), entry):
        return
    candidate = tools / (entry['file'] + '.pinned-order')
    with zipfile.ZipFile(target) as native, zipfile.ZipFile(candidate, 'x') as ordered:
        expected = {item['path'] for item in entry['emittedClasses']}
        require(sorted(native.namelist()) == sorted(expected), 'bridge class inventory differs from pin')
        for item in entry['emittedClasses']:
            data = native.read(item['path'])
            require(binding(data, item), f"bridge class differs from pin: {item['path']}")
            info = zipfile.ZipInfo(item['path'], (2020, 1, 1, 0, 0, 0))
            info.create_system = 0
            ordered.writestr(info, data)
    require(binding(candidate.read_bytes(), entry), 'bridge digest still differs from pin')
    target.replace(tools / (entry['file'] + '.native-order'))
    candidate.replace(target)


def file_sha(path):
    return digest(path.read_bytes())


def verify_install(args):
    manifest = (args.install / 'release-manifest.json').read_bytes()
    with tarfile.open(args.archive, 'r:gz') as archive:
        member = next(m for m in archive if m.name.removeprefix('./') == 'release-manifest.json')
        require(archive.extractfile(member).read() == manifest, 'archive and install manifest differ')
    package = json.loads(manifest)
    require(package['gitCommit'] == args.source, 'archive source commit differs')
    require(package['targetTriple'] == 'x86_64-linux', 'archive target differs')
    require(file_sha(args.archive) == args.archive_sha256, 'archive digest differs')
    for item in package['files']:
        path = (args.install / item['path']).resolve()
        require(path.is_relative_to(args.install) and binding(path.read_bytes(), item),
                f"installed manifest member differs: {item['path']}")
    return package, digest(manifest)


def verify_inputs(kit, providers):
    profile = json.loads((kit / PROFILE).read_bytes())
    expectation_file = profile['expectations']['file']
    expectation_bytes = (kit / expectation_file['path']).read_bytes()
    require(digest(expectation_bytes) == expectation_file['sha256'], 'frozen expectation digest mismatch')
    expectations = json.loads(expectation_bytes)
    artifacts = [*expectations['inputs'].values(), expectations['supplementary']['fixture'],
                 profile['tools']['shaclSecondEngine']['pin']]
    artifacts.extend(case[key] for case in profile['cases'] for key in ('model', 'instances'))
    for item in artifacts:
        require(file_sha(kit / item['path']) == item['sha256'], f"frozen input drift: {item['path']}")
    pins = profile['pins']['gufo']
    actual = subprocess.check_output(['git', '-C', providers / 'gufo', 'rev-parse', 'f412254'], text=True).strip()
    require(actual == pins['commit'], 'gUFO revision differs')
    for item in (pins['ontology'], pins['gufoshapes']):
        data = subprocess.check_output(['git', '-C', providers / 'gufo', 'show', f"{actual}:{item['path']}"])
        require(digest(data) == item['sha256'], f"upstream file digest differs: {item['path']}")
    expected = {'pyshacl': '0.40.2', 'rdflib': '7.6.0', 'owlready2': '0.51'}
    observed = {name: version(name) for name in expected}
    require(observed == expected, f'Python provider version mismatch: {observed}')
    return pins, observed


def run(args):
    require(platform.system() == 'Linux' and platform.machine() == 'x86_64', 'requires native x86_64 Linux')
    roots = [ROOT.resolve(), Path(git('rev-parse', '--path-format=absolute', '--git-common-dir')).resolve().parent]
    for path in (args.work, args.install, args.providers):
        require(outside(path, roots), f'path must be outside source checkout: {path}')
    require(git('rev-parse', args.source) == args.source, 'use the full source commit')
    package, manifest_hash = verify_install(args)
    binary = args.install / 'ontograph'
    require(any(item['path'] == binary.name for item in package['files']), 'installed binary missing from manifest')
    args.work.mkdir()
    kit = args.work / 'kit'
    kit.mkdir()
    kit_files = build_kit(kit, args.source)
    tmp = args.work / 'tmp'
    tmp.mkdir()
    pins, python_tools = verify_inputs(kit, args.providers)
    command = [
        sys.executable, str(kit / 'scripts/check_nine1_c3c4.py'), '--binary', str(binary),
        '--gufo', str(args.providers / 'gufo'), '--java', str(args.providers / 'java17/bin/java'),
        '--tools', str(args.providers / 'full-owl'), '--owlready-java', str(args.providers / 'java25/bin/java'),
        '--jena-home', str(args.providers / 'apache-jena-6.2.0'),
        '--jena-java', str(args.providers / 'java21/bin/java'),
        '--source-commit', args.source, '--run-dir', str(kit / '.tmp/nine1-c3c4'),
    ]
    baseline_bytes = (kit / C3C4).read_bytes()
    completed = subprocess.run(command, cwd=kit, capture_output=True,
                               env={**os.environ, 'TZ': 'Australia/Melbourne', 'TMPDIR': str(tmp)})
    evidence = args.work / 'evidence'
    evidence.mkdir()
    (evidence / 'check.stdout.txt').write_bytes(completed.stdout)
    (evidence / 'check.stderr.txt').write_bytes(completed.stderr)
    after = (kit / C3C4).read_bytes()
    result = json.loads(after) if after != baseline_bytes else None
    delta = None
    if result is not None:
        require(result['build']['sourceCommit'] == args.source and
                result['build']['binarySha256'] == file_sha(binary), 'fresh observation build binding differs')
        (evidence / 'expectation-comparison.json').write_bytes(after)
        baseline = json.loads(baseline_bytes)
        delta = [key for key in (*SAME_AS_C3C4, 'tools') if result[key] != baseline[key]]
    raw = kit / '.tmp/nine1-c3c4/run'
    if raw.exists():
        shutil.copytree(raw, evidence / 'run', ignore=shutil.ignore_patterns('store', 'owl', 'refine'))
    passed = result is not None and result['passed'] and not delta and completed.returncode == 0
    write_json(evidence / 'linux-receipt.json', {
        'schemaVersion': 'ontograph.nine2.installed-linux.v1',
        'recordedAt': datetime.now(ZoneInfo('Australia/Melbourne')).isoformat(timespec='seconds'),
        'timeZone': 'Australia/Melbourne', 'issue': 3905,
        'sourceCommit': args.source, 'target': package['targetTriple'], 'nativeOS': platform.system(),
        'nativeArchitecture': platform.machine(), 'archive': args.archive.name,
        'archiveSha256': args.archive_sha256, 'archiveManifestSha256': manifest_hash,
        'verifiedInstallFiles': len(package['files']), 'binarySha256': file_sha(binary),
        'gufo': pins, 'pythonProviders': python_tools, 'kitFiles': kit_files,
        'frozenComparisonSha256': digest(baseline_bytes), 'frozenComparisonFieldsDiffering': delta,
        'command': command, 'cwd': str(kit), 'exitCode': completed.returncode,
        'freshExpectationComparison': result is not None,
        'casePassCount': sum(c['passed'] for c in result['cases']) if result else None,
        'caseFailCount': sum(not c['passed'] for c in result['cases']) if result else None,
        'supplementaryPassed': result['supplementary']['passed'] if result else None,
        'passed': passed,
    })
    for path in (evidence / 'check.stdout.txt', evidence / 'check.stderr.txt'):
        print(path.read_text(encoding='utf-8'), end='')
    if delta:
        print(f'Frozen expectation evidence differs: {delta}', file=sys.stderr)
    return completed.returncode or (0 if passed else 1)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest='action', required=True)
    replay = commands.add_parser('replay')
    bridge = commands.add_parser('repack-bridge')
    for command in (replay, bridge):
        command.add_argument('--source', required=True)
    for flag in ('archive', 'install', 'providers', 'work'):
        replay.add_argument(f'--{flag}', type=lambda value: Path(value).resolve(), required=True)
    replay.add_argument('--archive-sha256', required=True)
    bridge.add_argument('--tools', type=Path, required=True)
    args = parser.parse_args()
    if args.action == 'repack-bridge':
        repack_bridge(args.source, args.tools)
        return 0
    return run(args)


if __name__ == '__main__':
    sys.exit(main())
