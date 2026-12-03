#!/usr/bin/env python3
"""NINE-1 C6-N: installed outside-checkout Windows run and portable re-check (#3810).

1. Takes an OntoGraph binary installed outside the source checkout with
   `cargo install --path rust/ontograph-cli --locked --root <install root>` (release
   profile) and records its SHA-256 and cargo's install record.
2. Builds a run kit outside the checkout from the committed bytes at the source
   commit (`git show`): the harness scripts, the case fixtures, the profile, the
   frozen expectations, the oracles and the #3808 evidence. The kit holds two
   engine source files only because the runner's static isolation check reads
   them; they never go into the check pack.
3. Runs scripts/check_nine1_c3c4.py from the kit (cwd = kit) with the installed
   binary and providers outside the checkout; the comparison with the frozen
   expectations must equal the committed C3-N/C4-N result (same cases, same
   explained differences, same gates), and every output must be the #3808 output.
4. Regenerates the portable check pack from that run (template: the current pack),
   rewrites expected.json and SHA256SUMS, runs the pack's own check.py on it, and
   checks that the pack contains no engine source.

Evidence: docs/acceptance/nine-1/c6-n/evidence.v1.json.
Sign-off is Max Barrass's recorded owner decision; there is no external reviewer.
"""
import argparse
import datetime
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
EVIDENCE = ROOT / 'docs' / 'acceptance' / 'nine-1' / 'c6-n' / 'evidence.v1.json'
C3C4 = ROOT / 'docs' / 'acceptance' / 'nine-1' / 'c3-c4-n' / 'evidence.v1.json'
KIT_FILES = [
    'scripts/run_gufo_examples_ontouml.py', 'scripts/check_nine1_c3c4.py', 'scripts/build_nine1_expectations.py',
    'specs/ontouml/nine-1-profile.v1.json', 'specs/ontouml/nine-1-profile.v2.json', 'specs/ontouml/nine-1-expectations.v1.json',
    'specs/ontouml/gufo-nine-examples/frozen-oracles.json',
    'docs/acceptance/nine-1/c2-n/evidence.v1.json', 'docs/acceptance/nine-1/c3-c4-n/evidence.v1.json',
    'fixtures/gufo-interoperability/shacl-sparql/apache-jena-6.2.0.tool-pin.json',
    'fixtures/gufo-interoperability/shacl-sparql/queries/shacl-report-normalize.rq',
    'fixtures/ontouml-ufo-rules/table3-instantiation/invalid-07-with-instantiation/model.json',
]
KIT_TREES = ['fixtures/gufo-examples-ontouml']
KIT_ENGINE_FILES = ['rust/ontograph-core/src/ontouml_gufo_examples.rs', 'rust/ontograph-core/src/ontouml_ufo_rules.rs']
SAME_AS_C3C4 = ('cases', 'supplementary', 'explanations', 'gates', 'tenRules', 'inputs', 'passed')
TIME_BEARING = {'run/summary.json', 'run/README.md', 'expected.json', 'SHA256SUMS', 'README.md'}
ENGINE_SUFFIXES = ('.rs', '.toml', '.lock')


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def git(*args, binary=False):
    out = subprocess.run(['git', *args], cwd=ROOT, check=True, capture_output=True).stdout
    return out if binary else out.decode('utf-8').strip()


def outside(path: Path, roots):
    p = path.resolve()
    for r in roots:
        try:
            p.relative_to(r)
            return False
        except ValueError:
            pass
    return True


def write_json(path: Path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, sort_keys=True, ensure_ascii=False) + '\n', encoding='utf-8', newline='\n')


def build_kit(kit: Path, commit: str):
    files = list(KIT_FILES) + list(KIT_ENGINE_FILES)
    for tree in KIT_TREES:
        files += git('ls-tree', '-r', '--name-only', commit, '--', tree).splitlines()
    manifest = {}
    for rel in sorted(set(files)):
        data = git('show', f'{commit}:{rel}', binary=True)
        dest = kit / rel
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(data)
        manifest[rel] = 'sha256:' + sha(data)
    return manifest


def install_record(binary: Path):
    root = binary.parent.parent
    rec = {}
    for name in ('.crates.toml', '.crates2.json'):
        p = root / name
        if p.exists():
            rec[name] = p.read_text(encoding='utf-8')
    if '.crates2.json' in rec:
        data = json.loads(rec['.crates2.json'])
        rec['crates2'] = {k: {kk: v.get(kk) for kk in ('version_req', 'bins', 'features', 'all_features', 'no_default_features', 'profile', 'target', 'rustc')}
                          for k, v in data.get('installs', {}).items()}
        del rec['.crates2.json']
    return rec


def regenerate_pack(template: Path, pack: Path, kit: Path, run: Path, profile, build, now):
    shutil.copytree(template, pack)
    before = {p.relative_to(pack).as_posix(): sha(p.read_bytes()) for p in pack.rglob('*') if p.is_file()}
    fx = kit / 'fixtures' / 'gufo-examples-ontouml'
    expected = json.loads((pack / 'expected.json').read_text(encoding='utf-8'))
    by_id = {c['id']: c for c in expected['cases']}
    summary = json.loads((run / 'summary.json').read_text(encoding='utf-8'))
    template_note = json.loads((template / 'oracles' / '01-endurant-types.json').read_text(encoding='utf-8'))['note']
    run_findings_keys = list(json.loads((template / 'run' / '01-endurant-types' / 'findings.json').read_text(encoding='utf-8')))
    recorded = dict(completedAt=now, timeZone='Australia/Melbourne', binarySha256='sha256:' + build['binarySha256'],
                    builtFromCommit=build['sourceCommit'], install=build['install'],
                    gufoPin=profile['pins']['gufo']['commit'], gufoshapes=expected['recordedRun']['gufoshapes'],
                    tools=build['tools'], issue=3810)
    for case in profile['cases']:
        ref = case['caseRef']
        r = run / ref
        result = json.loads((r / 'result.json').read_text(encoding='utf-8'))
        enforced = json.loads((r / 'report-enforced.json').read_text(encoding='utf-8'))
        for key in ('model', 'instances'):
            src = kit / case[key]['path']
            shutil.copyfile(src, pack / 'models' / ref / Path(case[key]['path']).name)
        shutil.copyfile(r / 'ontograph-output.ttl', pack / 'outputs' / f'{ref}.ttl')
        shutil.copyfile(r / 'ontograph-output-iri-mapped.ttl', pack / 'outputs' / f'{ref}.iri-mapped.ttl')
        shutil.copyfile(r / 'diff.json', pack / 'diffs' / f'{ref}.diff.json')
        shutil.copyfile(r / 'result.json', pack / 'run' / ref / 'result.json')
        write_json(pack / 'findings' / f'{ref}.json', dict(caseRef=ref, findings=enforced['findings']))
        write_json(pack / 'run' / ref / 'findings.json', {k: enforced[k] for k in run_findings_keys})
        write_json(pack / 'oracles' / f'{ref}.json', dict(caseRef=ref, shaclConforms=result['oracleShaclConforms'],
                   entailments=result.get('oracleEntailments', []), queries=result['oracleQueries'], note=template_note))
        c = by_id[ref]
        h = lambda rel: sha((pack / rel).read_bytes())
        c.update(modelSha256=h(c['model']), instancesSha256=h(c['instances']), outputSha256=h(c['output']),
                 iriMappedOutputSha256=h(c['iriMappedOutput']), comparisonSha256=h(c['comparison']),
                 expectedUfoFindingCount=len(enforced['findings']),
                 expectedUfoFindingRuleIds=sorted({f['ruleId'] for f in enforced['findings']}),
                 expectedConforms=result['gufoshapes']['conforms'],
                 expectedViolations=[{k: v.get(k) for k in ('focusNode', 'resultPath', 'value', 'message')} for v in result['gufoshapes']['results']],
                 recordedJenaConforms=result['gufoshapesJena']['conforms'], recordedJenaAgrees=result['gufoshapesEnginesAgree'],
                 recordedOwlConsistent=result['owl']['consistent'], recordedOwlUnsatisfiable=result['owl']['unsatisfiable'],
                 recordedOwlTool=result['owl']['tool'], diffSummary=result['diff'])
    expected['recordedRun'] = recorded
    expected['description'] = ('Expected results for the portable re-check of OntoGraph\'s OntoUML-to-gUFO projection of the nine gUFO '
                               f'usage examples. Numbers come from the installed run of {now} (NINE-1 C6-N, ontograph #3810). '
                               'The portable script does not run OntoGraph, Jena, or Pellet.')
    write_json(pack / 'expected.json', expected)
    write_json(pack / 'run' / 'summary.json', dict(summary, recordedRun=recorded))
    (pack / 'run' / 'README.md').write_text(
        '# Retained run records\n\n'
        f'`summary.json` is the record of the installed NINE-1 C6-N run (ontograph #3810) completed at {now}\n'
        '(Australia/Melbourne). Per-case `result.json` and `findings.json` files sit beside it. Jena store\n'
        'directories, request files and other machine-local working data were not kept.\n\n'
        f'The OntoGraph binary was installed outside the source checkout with `cargo install --path rust/ontograph-cli --locked`\n'
        f'(release profile) from commit `{build["sourceCommit"]}`; its SHA-256 is `{build["binarySha256"]}`.\n'
        'Every output is byte-identical to the 27 November run and to the #3808 regeneration.\n\n'
        '`extensions-summary.json` is the companion record for the two OntoGraph extensions of example 05 from the\n'
        '27 November run. Those cases are not part of the acceptance suite and were not re-run.\n', encoding='utf-8', newline='\n')
    readme = (pack / 'README.md').read_text(encoding='utf-8')
    old_start = readme.index('The retained run finished at')
    old_end = readme.index('## Re-run the portable checks')
    readme = readme[:old_start] + (
        f'The retained run is the installed NINE-1 C6-N run of {now} (Australia/Melbourne,\n'
        'ontograph #3810): a release binary installed outside the source checkout, run from a kit\n'
        'outside the checkout. pySHACL 0.40.2 and Apache Jena 6.2.0 agreed on all nine cases. Pellet (via\n'
        'owlready2 0.51) found all nine graphs consistent, including the two invalid ones. Every output is\n'
        'byte-identical to the 27 November 2026 run. Regenerating the outputs needs the OntoGraph runtime,\n'
        'which is not public. This bundle checks the published outputs, not the pipeline that produced them.\n\n'
        'A separate October 2026 check, in `../gufo-examples-check/`, admits and\n'
        'regenerates the upstream Turtle itself (808/808 assertions preserved). That is\n'
        'not this result.\n\n'
        'On 2 December 2026 the model descriptions, `cases.v1.json`,\n'
        '`reviewed-differences.v1.json` and `independent-review.json` were reworded:\n'
        'there is no external reviewer, and sign-off is Max Barrass\'s recorded owner\n'
        'decision. The installed run read the reworded models, so `run/*/findings.json`\n'
        'now record the digests of the models in this bundle.\n\n') + readme[old_end:]
    (pack / 'README.md').write_text(readme, encoding='utf-8', newline='\n')
    files = sorted(p.relative_to(pack).as_posix() for p in pack.rglob('*') if p.is_file() and p.name != 'SHA256SUMS')
    (pack / 'SHA256SUMS').write_text(''.join(f'{sha((pack / f).read_bytes())}  {f}\n' for f in files), encoding='utf-8', newline='\n')
    after = {p.relative_to(pack).as_posix(): sha(p.read_bytes()) for p in pack.rglob('*') if p.is_file()}
    changed = sorted(k for k in after if before.get(k) != after[k])
    return changed, after


def _blank_shapes(value):
    if isinstance(value, dict):
        return {k: ('_:b' if k == 'sourceShape' and isinstance(v, str) and not v.startswith('http') else _blank_shapes(v))
                for k, v in value.items()}
    if isinstance(value, list):
        return [_blank_shapes(v) for v in value]
    return value


def stable_digest(rel: str, path: Path) -> str:
    """Digest that ignores what rdflib and pySHACL vary between runs: blank-node labels and
    Turtle statement order in the IRI-mapped copies, and blank-node shape ids in result.json."""
    if rel.endswith('.iri-mapped.ttl'):
        from rdflib import Graph
        from rdflib.compare import to_canonical_graph
        lines = sorted(l for l in to_canonical_graph(Graph().parse(path, format='turtle')).serialize(format='nt').splitlines() if l.strip())
        return 'graph:' + sha('\n'.join(lines).encode('utf-8'))
    if rel.startswith('run/') and rel.endswith('/result.json'):
        return 'json:' + sha(json.dumps(_blank_shapes(json.loads(path.read_text(encoding='utf-8'))), sort_keys=True).encode('utf-8'))
    return sha(path.read_bytes())


def engine_scan(pack: Path, commit: str):
    blobs = {}
    for line in git('ls-tree', '-r', commit, '--', 'rust', 'Cargo.toml', 'Cargo.lock').splitlines():
        meta, path = line.split('\t', 1)
        blobs[meta.split()[2]] = path
    hits = []
    for p in pack.rglob('*'):
        if not p.is_file():
            continue
        data = p.read_bytes()
        blob = hashlib.sha1(b'blob %d\0' % len(data) + data).hexdigest()
        rel = p.relative_to(pack).as_posix()
        if blob in blobs or p.suffix in ENGINE_SUFFIXES or p.name.lower() in ('cargo.toml', 'cargo.lock'):
            hits.append(rel)
    return dict(engineFilesInTree=len(blobs), packFiles=sum(1 for p in pack.rglob('*') if p.is_file()), hits=sorted(hits),
                passed=not hits)


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--binary', type=Path, required=True, help='installed ontograph binary (outside the checkout)')
    ap.add_argument('--work', type=Path, required=True, help='fresh work directory outside the checkout')
    ap.add_argument('--template-pack', type=Path, required=True, help='current portable check pack (research/ontouml-to-gufo-check)')
    ap.add_argument('--gufo', type=Path, required=True)
    ap.add_argument('--java', type=Path, required=True)
    ap.add_argument('--tools', type=Path, required=True)
    ap.add_argument('--owlready-java', type=Path, required=True)
    ap.add_argument('--jena-home', type=Path, required=True)
    ap.add_argument('--jena-java', type=Path, required=True)
    ap.add_argument('--check', action='store_true', help='rerun and compare the result-bearing parts with the committed evidence')
    args = ap.parse_args()
    commit = git('rev-parse', 'HEAD')
    checkouts = [ROOT.resolve(), Path(git('rev-parse', '--path-format=absolute', '--git-common-dir')).resolve().parent]
    problems = []
    binary, work = args.binary.resolve(), args.work.resolve()
    for label, p in (('binary', binary), ('work', work), ('tools', args.tools), ('jena-home', args.jena_home)):
        if not outside(p, checkouts):
            problems.append(f'{label} {p} is inside the source checkout')
    if problems:
        raise SystemExit('\n'.join(problems))
    if work.exists():
        raise SystemExit('use a fresh --work directory')
    kit, pack = work / 'kit', work / 'pack'
    run = kit / '.tmp' / 'nine1-c3c4'  # inside the kit: the Jena route takes kit-relative paths
    kit.mkdir(parents=True)
    kit_manifest = build_kit(kit, commit)
    cmd = [sys.executable, str(kit / 'scripts' / 'check_nine1_c3c4.py'), '--binary', str(binary), '--gufo', str(args.gufo),
           '--java', str(args.java), '--tools', str(args.tools), '--owlready-java', str(args.owlready_java),
           '--jena-home', str(args.jena_home), '--jena-java', str(args.jena_java), '--source-commit', commit, '--run-dir', str(run)]
    proc = subprocess.run(cmd, cwd=kit, capture_output=True, text=True)
    (work / 'c3c4-stdout.txt').write_text(proc.stdout, encoding='utf-8')
    (work / 'c3c4-stderr.txt').write_text(proc.stderr, encoding='utf-8')
    if proc.returncode != 0:
        problems.append(f'installed check exited {proc.returncode}: {proc.stderr[-1500:]}')
    kit_ev = json.loads((kit / 'docs' / 'acceptance' / 'nine-1' / 'c3-c4-n' / 'evidence.v1.json').read_text(encoding='utf-8'))
    repo_ev = json.loads(C3C4.read_text(encoding='utf-8'))
    same = {k: kit_ev[k] == repo_ev[k] for k in SAME_AS_C3C4}
    for k, ok in same.items():
        if not ok:
            problems.append(f'installed run: {k} differs from the committed C3-N/C4-N evidence')
    tools = dict(kit_ev['tools'])
    build = dict(sourceCommit=commit, binarySha256=hashlib.sha256(binary.read_bytes()).hexdigest(), install=install_record(binary),
                 tools=tools)
    now = datetime.datetime.now().astimezone().isoformat(timespec='seconds')
    changed, pack_files = regenerate_pack(args.template_pack.resolve(), pack, kit, run / 'run', json.loads((kit / 'specs/ontouml/nine-1-profile.v2.json').read_text(encoding='utf-8')), build, now)
    chk = subprocess.run([sys.executable, 'check.py', '--json', str(work / 'check-results.json')], cwd=pack, capture_output=True, text=True)
    (work / 'check-stdout.txt').write_text(chk.stdout, encoding='utf-8')
    if chk.returncode != 0:
        problems.append(f'pack check.py exited {chk.returncode}: {(chk.stdout + chk.stderr)[-1500:]}')
    # Turtle in the pack: the raw outputs must be byte-identical to the template; the
    # IRI-mapped copies are re-serialised by rdflib and must be graph-isomorphic.
    from rdflib import Graph
    from rdflib.compare import isomorphic
    turtle = {}
    for rel in sorted(k for k in pack_files if k.startswith('outputs/') and k.endswith('.ttl')):
        tpl = args.template_pack.resolve() / rel
        if rel.endswith('.iri-mapped.ttl'):
            iso = isomorphic(Graph().parse(tpl, format='turtle'), Graph().parse(pack / rel, format='turtle'))
            turtle[rel] = 'graph-identical (rdflib re-serialisation)' if iso else 'DIFFERENT GRAPH'
            ok = iso
        else:
            ok = rel not in changed
            turtle[rel] = 'byte-identical' if ok else 'CHANGED'
        if not ok:
            problems.append(f'pack {rel}: {turtle[rel]}')
    scan = engine_scan(pack, commit)
    if not scan['passed']:
        problems.append(f'engine source in pack: {scan["hits"]}')
    tpl_root = args.template_pack.resolve()
    stable = {k: stable_digest(k, pack / k) for k in pack_files if k not in TIME_BEARING}
    semantic_changed = sorted(k for k in pack_files if k in TIME_BEARING or not (tpl_root / k).exists()
                              or stable_digest(k, tpl_root / k) != stable[k])
    doc = dict(
        schemaVersion='ontograph.nine1.c6n-installed.v1', profile='NINE-1', issue=3810, epic=3801,
        statement=('C6-N: the NINE-1 cases run by a release binary installed outside the source checkout, from a kit outside '
                   'the checkout, compared with the frozen expectations, and the portable check pack regenerated from that '
                   'run and re-checked with its check.py. Written by scripts/run_nine1_c6.py. Sign-off is Max Barrass\'s '
                   'recorded owner decision; there is no external reviewer.'),
        build=dict(build, cargo='cargo install --path rust/ontograph-cli --locked --root <outside install root> -j 1 (release profile)',
                   binaryOutsideCheckout=True, binarySha256='sha256:' + build['binarySha256']),
        kit=dict(files=len(kit_manifest), manifest=kit_manifest, engineFilesForRunnerIsolationScanOnly=KIT_ENGINE_FILES,
                 note='Committed bytes at the source commit, read with git show; the kit is outside the checkout and is not published.'),
        installedComparison=dict(sameAsC3C4Evidence=same, gates=kit_ev['gates'], c3c4Passed=kit_ev['passed'],
                                 casesPassed=sum(c['passed'] for c in kit_ev['cases']),
                                 outputsAreC2Outputs=all(c['observed']['outputIsC2Output'] for c in kit_ev['cases'])),
        pack=dict(template='ontograph-docs research/ontouml-to-gufo-check (local branch docs/3803-d5-signoff-reword)',
                  files=len(pack_files), changedFromTemplate=semantic_changed, bytesChangedFromTemplate=len(changed), stableFileSha256=stable,
                  checkPy=dict(exitCode=chk.returncode, lastLine=(chk.stdout.strip().splitlines() or [''])[-1]),
                  turtle=turtle, engineSourceScan=scan, sha256sums=sha((pack / 'SHA256SUMS').read_bytes())),
        passed=not problems,
    )
    if args.check:
        old = json.loads(EVIDENCE.read_text(encoding='utf-8'))
        for path in (('installedComparison',), ('pack', 'turtle'), ('pack', 'stableFileSha256'), ('pack', 'changedFromTemplate'), ('pack', 'engineSourceScan'), ('kit', 'manifest'), ('passed',)):
            a, b = old, doc
            for k in path:
                a, b = a[k], b[k]
            if a != b:
                problems.append(f'evidence.v1.json: {".".join(path)} differs from this run')
    else:
        write_json(EVIDENCE, doc)
    for p in problems:
        print(p, file=sys.stderr)
    print(f"C6-N: installed comparison {'equal' if all(same.values()) else 'DIFFERENT'}; cases passed "
          f"{doc['installedComparison']['casesPassed']}/9; pack check.py exit {chk.returncode}; engine scan "
          f"{'clean' if scan['passed'] else 'HITS'}; pack files changed {len(changed)}; {'PASS' if not problems else 'FAIL'}")
    print(f'work: {work}')
    return 1 if problems else 0


if __name__ == '__main__':
    sys.exit(main())