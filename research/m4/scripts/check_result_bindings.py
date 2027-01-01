"""Verify that the published M4 receipt bytes bind to the reported Linux results."""
import argparse
import gzip
import hashlib
import json
import subprocess
from pathlib import Path

from source_custody import git_tree

ROOT = Path(__file__).resolve().parents[1]


def read(path):
    return json.loads((ROOT / path).read_bytes())


def digest(data):
    return 'sha256:' + hashlib.sha256(data).hexdigest()


def require(value, reason):
    if not value:
        raise ValueError(reason)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--trusted-fingerprint', help='Trusted project OpenPGP fingerprint already in the local keyring')
    args = parser.parse_args()
    result = read('results.json')
    carrier = result['carrier']
    payload = gzip.decompress((ROOT / 'custody/source-references.json.gz').read_bytes())
    require(digest(payload) == carrier['referenceManifestSha256'], 'Signed reference inventory bytes differ')
    require(digest((ROOT / 'custody/source-references.sig').read_bytes()) == carrier['referenceSignatureSha256'],
            'Detached signature bytes differ')
    if args.trusted_fingerprint:
        signature = ROOT / 'custody/source-references.sig'
        verified = subprocess.run(['gpg', '--batch', '--no-auto-key-retrieve', '--status-fd', '1',
                                   '--verify', signature, '-'], input=payload, capture_output=True, check=True)
        signatures = [row.split()[2] for row in verified.stdout.decode().splitlines()
                      if row.startswith('[GNUPG:] VALIDSIG ')]
        require(signatures == [args.trusted_fingerprint.upper()], 'Source signature did not match the trusted fingerprint')
    inventory = json.loads(payload)
    commit = gzip.decompress((ROOT / 'custody/source-commit.txt.gz').read_bytes())
    git_commit = hashlib.sha1(b'commit ' + str(len(commit)).encode() + b'\0' + commit).hexdigest()
    require(git_commit == carrier['sourceCommit'] and commit.startswith(f"tree {carrier['sourceTree']}\n".encode()),
            'The signed inventory source binding differs from the retained Git commit object')
    require(git_tree(row[:3] for row in inventory['files']) == carrier['sourceTree'],
            'The manifest paths, modes and blobs did not reproduce the exact Git tree')
    require(all(inventory[k] == carrier[k] for k in ('sourceCommit', 'sourceTree'))
            and 'sha256:' + inventory['archiveSha256'] == carrier['archiveSha256'],
            'Source carrier binding differs')
    require(len(inventory['files']) == carrier['referencedTrackedFiles'] and carrier['archiveBytes'] <= carrier['limitBytes'],
            'Source custody inventory or size differs')
    final = read('build/final-native-lock.json')['linuxArchive']
    frozen = result['frozenM3Regression']['binary']
    for scope, key, candidate in [('frozen-m3', 'frozenPackage', frozen), ('final', 'finalPackage', final)]:
        package = read(f'package/{scope}/manifest.json')
        receipt = read(f'package/{scope}/ui7.json')
        require(package['sourceSha'] == result[key]['consoleSourceCommit'], 'Console source differs')
        require(package['acceptance'] == result[key]['packageAcceptance'] == 'verified', 'Package result differs')
        require(receipt['result'] == result[key]['ui7Result'] == 'verified-live-journey', 'Live receipt result differs')
        require(receipt['declaredRuntimeSourceSha'] == candidate['sourceCommit'] and
                'sha256:' + receipt['binarySha256'] == candidate['binarySha256'], 'Native source and digest differ')
        ui7_browser = read(f'package/{scope}/ui7-browser.json')
        require(ui7_browser['browserErrors'] == [] and sum(row['status'] == 'verified' for row in ui7_browser['checks'].values())
                == result[key]['ui7BrowserCheckCount'], 'Live browser proof binding differs')
        require(sum(row['status'] == 'verified' for row in receipt['checks'].values()) == result[key]['liveChecks'],
                'Live check count differs')
    reopening = read('package/final/reopen.json')
    require(reopening['result'] == 'passed' and len(reopening['passes']) == 2
            and 'sha256:' + reopening['packageSha256'] == result['finalPackage']['zipSha256'],
            'The final archive does not bind the installed reopen receipt')
    replay = result['finalRegression']
    require(replay['binary']['binarySha256'] == final['binarySha256'], 'Final regression used a substituted binary')
    require(all(code == 0 for code in replay['exitCodes'].values()) and replay['oracleMatches'] == {'cli': 6, 'api': 6},
            'Final regression did not meet acceptance')
    browser = read('browser/final-result.json')
    require(browser['native']['binarySha256'] == final['binarySha256'] and browser['outcome'] == 'pass',
            'Final browser proof differs from the native lock')
    package_assets = read('package/final/ui7-browser.json')['builtAssetsSha256']
    require(browser['assets'] == {name: 'sha256:' + value for name, value in package_assets.items()},
            'The M4 view browser readback used different assets from the packaged Console')
    for path, binding in read('custody.json').items():
        require(digest((ROOT / path).read_bytes()) == binding['publishedSha256'], f'Published bytes differ for {path}')
    print('Published custody, both package receipts, installed regression and browser proof agree')


if __name__ == '__main__':
    main()
