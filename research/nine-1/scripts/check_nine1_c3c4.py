#!/usr/bin/env python3
"""NINE-1 C3-N and C4-N: check the #3808 outputs against the frozen C1-N expectations (#3809).

Mechanical comparison, no hand judgement at run time:

1. the named build (source commit with clean engine source, binary SHA-256) must
   reproduce the #3808 outputs byte for byte (docs/acceptance/nine-1/c2-n);
2. `ontograph ontouml-ufo-rules` on every case model and on the supplementary
   table-3 fixture: all ten implemented OG-UFO rules run (the report lists them),
   and the error rule IDs equal the expectations exactly;
3. `ontouml-gufo-project` with constructProfile NINE-1: no OG-PROFILE-OUTSIDE finding;
4. scripts/run_gufo_examples_ontouml.py (pySHACL and OntoGraph's pinned Apache Jena
   route for gufoshapes, Pellet via owlready2, the frozen oracle entailments through
   OntoGraph's Pellet bridge, the oracle queries, the difference classification);
5. every observed value is compared with specs/ontouml/nine-1-expectations.v1.json.
   A difference passes only if it matches a typed explanation in EXPLANATIONS whose
   condition is re-verified here on the data; anything else fails the run.

Evidence: docs/acceptance/nine-1/c3-c4-n/evidence.v1.json. `--check` reruns and
fails if the evidence differs. Exit status is non-zero on any unexplained mismatch.
Sign-off is Max Barrass's recorded owner decision; there is no external reviewer.
"""
import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
from collections import Counter
from pathlib import Path

from rdflib import Graph, URIRef
from rdflib.namespace import OWL, RDF, RDFS

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'scripts'))
import build_nine1_expectations as frozen  # noqa: E402
import run_gufo_examples_ontouml as runner  # noqa: E402

PROFILE = ROOT / 'specs' / 'ontouml' / 'nine-1-profile.v2.json'
EXPECTATIONS = ROOT / 'specs' / 'ontouml' / 'nine-1-expectations.v1.json'
C2 = ROOT / 'docs' / 'acceptance' / 'nine-1' / 'c2-n' / 'evidence.v1.json'
EVIDENCE = ROOT / 'docs' / 'acceptance' / 'nine-1' / 'c3-c4-n' / 'evidence.v1.json'
ENGINE_PATHS = ['rust', 'Cargo.toml', 'Cargo.lock']
TEN_RULES = sorted(['OG-UFO-SORTAL-IDENTITY', 'OG-UFO-KIND-SUPERTYPE', 'OG-UFO-RIGID-UNDER-ANTIRIGID',
                    'OG-UFO-NONSORTAL-UNDER-SORTAL', 'OG-UFO-NATURE-COMPATIBLE', 'OG-UFO-GENERALIZATION-CYCLE',
                    'OG-UFO-CATEGORIZER-TYPE', 'OG-UFO-PARTITION-DISJOINT', 'OG-UFO-STEREOTYPE-NATURE',
                    'OG-UFO-INSTANTIATION-GENSET'])
STANDING = "decided under Max's standing instruction 2026-12-02"
PAIR = re.compile(r'Instances <?(\S+?)>? and <?(\S+?)>? of the partitioning type')
IRI = re.compile(r'https?://[^\s<>"]+')


def git(*args):
    return subprocess.run(['git', *args], cwd=ROOT, check=True, capture_output=True, text=True).stdout.strip()


def clean_env():
    return {k: v for k, v in os.environ.items() if k.upper() in ('SYSTEMROOT', 'WINDIR', 'PATH', 'TEMP', 'TMP')}


def cli(binary, args, cwd):
    p = subprocess.run([str(binary), '--json', *args], cwd=cwd, capture_output=True, timeout=300,
                       env={**clean_env(), 'ONTOGRAPH_INPUT_BASE': str(cwd), 'ONTOGRAPH_PROJECT_ROOT': str(cwd)})
    if p.returncode != 0:
        raise RuntimeError(f'{args}: exit {p.returncode}: {p.stderr.decode("utf-8", "replace")[-1500:]}')
    return json.loads(p.stdout)


def rule_report(binary, model_rel):
    rep = cli(binary, ['ontouml-ufo-rules', model_rel], ROOT)
    return dict(implementedRules=sorted(rep['implementedRules']),
                errorRuleIds=sorted({f['ruleId'] for f in rep['findings'] if f['severity'] == 'error'}),
                findings=len(rep['findings']))


def profile_outside(binary, model_text, instance_text, scratch: Path, ref):
    work = scratch / f'{ref}-nine1'
    work.mkdir(parents=True)
    req = dict(modelSource=model_text, instanceSource=instance_text,
               options=dict(profileRef=runner.PROFILE, iriPolicy='name', enforceRules=False, constructProfile='NINE-1'))
    (work / 'request.json').write_text(json.dumps(req), encoding='utf-8')
    rep = cli(binary, ['ontouml-gufo-project', 'request.json'], work)
    return sum(1 for f in rep['findings'] if f['ruleId'] == 'OG-PROFILE-OUTSIDE')


def tool_version(java):
    if not java:
        return None
    p = subprocess.run([str(java), '-version'], capture_output=True, text=True)
    return (p.stderr or p.stdout).splitlines()[0].strip()


def mapped(result, sig):
    base, up = result['iriMapping']['ontograph'], result['iriMapping']['upstream']
    return {k: (None if sig.get(k) in (None, 'None') else str(sig[k]).replace(base, up)) for k in frozen.SHACL_FIELDS}


def graph_terms(graph):
    return {str(t) for triple in graph for t in triple if isinstance(t, URIRef)}


def disjoint(graph, a, b):
    a, b = URIRef(a), URIRef(b)
    if (a, OWL.disjointWith, b) in graph or (b, OWL.disjointWith, a) in graph:
        return True
    for node in graph.subjects(RDF.type, OWL.AllDisjointClasses):
        members = set(runner.rdf_list(graph, graph.value(node, OWL.members)))
        if a in members and b in members:
            return True
    return False


def superclasses(graph, cls):
    seen, todo = set(), [URIRef(cls)]
    while todo:
        for s in graph.objects(todo.pop(), RDFS.subClassOf):
            if s not in seen:
                seen.add(s)
                todo.append(s)
    return seen


# ------------------------------------------------------------ explanations ----
# Each explanation names the case and check it covers, a typed reason, and a
# condition re-verified on the data. None changes an expectation.

def ex_kind_disjointness(ctx, item):
    """Pellet: the class is unsatisfiable only because of the Kind disjointness axiom OntoGraph states."""
    g, cls = ctx['ours'], item['value']
    axioms = [n for n in g.subjects(RDF.type, OWL.AllDisjointClasses)
              if URIRef(cls) in set(runner.rdf_list(g, g.value(n, OWL.members)))]
    if not axioms:
        return False
    members = {m for n in axioms for m in runner.rdf_list(g, g.value(n, OWL.members))}
    if not (superclasses(g, cls) & (members - {URIRef(cls)})):
        return False
    stripped = Graph()
    drop = set()
    for n in axioms:
        drop.add(n)
        node = g.value(n, OWL.members)
        while node and node != RDF.nil:
            drop.add(node)
            node = g.value(node, RDF.rest)
    for t in g:
        if t[0] not in drop:
            stripped.add(t)
    work = Path(tempfile.mkdtemp(prefix='nine1-c4-strip-'))
    res = runner.owl_check(stripped.serialize(format='turtle').encode('utf-8'), ctx['gufo_ttl'], work, ctx['owlready_java'])
    return res['consistent'] is ctx['expected']['pellet']['consistent'] and res['unsatisfiable'] == ctx['expected']['pellet']['unsatisfiableClasses']


def ex_term_not_upstream(ctx, item):
    """gufoshapes extra result: it names an example term that the upstream Turtle does not contain."""
    names = set(IRI.findall(json.dumps(item['value']))) - {item['value']['constraintComponent']}
    absent = [n for n in names if n.startswith(runner.EXAMPLES) and n not in ctx['up_terms']]
    return bool(absent) and all(n in ctx['our_terms'] for n in absent)


def ex_one_way_disjoint(ctx, item):
    """gufoshapes expected result missing: upstream declares the pair disjoint one way only, and OntoGraph declares it disjoint."""
    m = PAIR.search(item['value']['message'] or '')
    if not m:
        return False
    a, b = m.group(1), m.group(2)
    return disjoint(ctx['up'], a, b) and disjoint(ctx['ours'], a, b)


def ex_not_in_prose(ctx, item):
    """Entailment or query row out of scope: it names an example individual that OntoGraph's model does not contain (NINE1-J4)."""
    names = [n for n in IRI.findall(json.dumps(item['value'])) if n.startswith(runner.EXAMPLES)]
    return bool(names) and any(n not in ctx['our_terms'] for n in names)


EXPLANATIONS = [
    dict(id='NINE1-C4-E1', caseRef='invalid-01-endurant-types', check='pellet.unsatisfiable.extra',
         reason='KIND-DISJOINTNESS-AXIOM', verify=ex_kind_disjointness,
         text=('OntoGraph projects the UFO axiom that kinds are pairwise disjoint as owl:AllDisjointClasses over the '
               'model\'s kinds. The invalid model makes Manager a kind under Employee (a role of the kind Person), so '
               'Manager is disjoint from a superclass and Pellet reports it unsatisfiable. The upstream invalid excerpt '
               'omits the disjointness axiom, hence no unsatisfiable class there. Re-verified: removing that axiom '
               'from OntoGraph\'s output gives exactly the frozen Pellet result. Not an engine defect; the invalid '
               'output is only produced with rules off (rules enforced reject it).'),
         fallback='If Max prefers, a later profile version freezes the OntoGraph-output Pellet result for invalid-01 with fresh evidence.'),
    dict(id='NINE1-C3-E2', caseRef='invalid-07-higher-order-types', check='gufoshapes.extra',
         reason='TERM-NOT-IN-UPSTREAM', verify=ex_term_not_upstream,
         text=('Extra partition-disjointness results name Elephant, a partition member in OntoGraph\'s model that the '
               'minimal upstream invalid excerpt does not contain. They report the same pitfall (Tiger is not declared '
               'disjoint) for that member.'),
         fallback='Drop Elephant from the model in a later profile version if Max wants an exact result set.'),
    dict(id='NINE1-C3-E3', caseRef='invalid-07-higher-order-types', check='gufoshapes.missing',
         reason='UPSTREAM-ONE-WAY-DISJOINTWITH', verify=ex_one_way_disjoint,
         text=('The upstream excerpt states Hyena owl:disjointWith Lion in one direction; gufoshapes checks the '
               'declaration in one direction and reports Lion/Hyena although OWL disjointness is symmetric. OntoGraph '
               'declares the pair disjoint (owl:AllDisjointClasses), so the result does not arise. The pitfall (Tiger) '
               'is reported in both directions as expected.'),
         fallback='Report the shape directionality upstream when publishing resumes; no engine change.'),
    dict(id='NINE1-C4-E4', caseRef='*', check='entailments.outOfScope', reason='INSTANCE-NOT-IN-PROSE',
         verify=ex_not_in_prose, text='Claim limit NINE1-J4: the entailment names an individual that appears only in the upstream Turtle.',
         fallback='As NINE1-J4.'),
    dict(id='NINE1-C4-E5', caseRef='*', check='queries.outOfScopeMissing', reason='INSTANCE-NOT-IN-PROSE',
         verify=ex_not_in_prose, text='Claim limit NINE1-J4: the expected query row names an individual that appears only in the upstream Turtle.',
         fallback='As NINE1-J4.'),
]


def explain(ctx, item):
    for e in EXPLANATIONS:
        if e['check'] == item['check'] and e['caseRef'] in ('*', item['caseRef']) and e['verify'](ctx, item):
            return e['id']
    return None


def compare_case(ref, exp, result, diff, rules, outside, ctx):
    items, obs = [], {}

    def add(check, value):
        items.append(dict(caseRef=ref, check=check, value=value))

    # C3: rules
    obs['ufoRules'] = rules
    if rules['implementedRules'] != TEN_RULES:
        add('ufoRules.implemented', rules['implementedRules'])
    if rules['errorRuleIds'] != sorted(exp['ufoRules']['expected']):
        add('ufoRules.ids', rules['errorRuleIds'])
    obs['enforcedStatus'] = result['status']
    if result['status'] != ('projected' if exp['expectedValid'] else 'rejected'):
        add('ufoRules.status', result['status'])
    obs['profileOutsideFindings'] = outside
    if outside != exp['constructProfile']['outsideFindings']:
        add('constructProfile.outside', outside)
    # C3: gufoshapes, pySHACL and Jena
    py = result['gufoshapes']
    ours = Counter(frozen.shacl_tuple(mapped(result, s)) for s in py['results'])
    want = Counter(frozen.shacl_tuple(s) for s in exp['gufoshapes']['results'])
    obs['gufoshapes'] = dict(pyshaclConforms=py['conforms'], pyshaclResults=sum(ours.values()), expectedResults=sum(want.values()),
                             jenaConforms=result['gufoshapesJena'].get('conforms') if isinstance(result['gufoshapesJena'], dict) else None,
                             enginesAgree=result['gufoshapesEnginesAgree'], tool=py['tool'])
    if py['conforms'] is not exp['gufoshapes']['conforms']:
        add('gufoshapes.conforms', py['conforms'])
    if result['gufoshapesEnginesAgree'] is not True:
        add('gufoshapes.jenaAgrees', result['gufoshapesJena'])
    for t in sorted((ours - want).elements(), key=str):
        add('gufoshapes.extra', dict(zip(frozen.SHACL_FIELDS, t)))
    for t in sorted((want - ours).elements(), key=str):
        add('gufoshapes.missing', dict(zip(frozen.SHACL_FIELDS, t)))
    # C4: Pellet
    owl = result['owl']
    obs['pellet'] = dict(consistent=owl['consistent'], unsatisfiable=owl['unsatisfiable'])
    if owl['consistent'] is not exp['pellet']['consistent']:
        add('pellet.consistent', owl['consistent'])
    for c in sorted(set(owl['unsatisfiable']) - set(exp['pellet']['unsatisfiableClasses'])):
        add('pellet.unsatisfiable.extra', c)
    for c in sorted(set(exp['pellet']['unsatisfiableClasses']) - set(owl['unsatisfiable'])):
        add('pellet.unsatisfiable.missing', c)
    # C4: oracle entailments
    ent, oos = result.get('oracleEntailments', []), result.get('oracleEntailmentsOutOfScope', [])
    obs['entailments'] = dict(expected=exp['entailments']['count'], run=len(ent), held=sum(e['matchesOracle'] for e in ent), outOfScope=len(oos))
    if len(ent) + len(oos) != exp['entailments']['count']:
        add('entailments.count', len(ent) + len(oos))
    for e in ent:
        if not e['matchesOracle']:
            add('entailments.failed', e['claim'])
    for c in oos:
        add('entailments.outOfScope', c)
    # C4: oracle queries
    obs['queries'] = {}
    for q in result['oracleQueries']:
        name = q['name']
        obs['queries'][name] = dict(expected=q['expectedRows'], missingInScope=len(q['missingRows']), extra=len(q['extraRows']),
                                   outOfScopeMissing=len(q['outOfScopeMissing']), explainedByClassifiedDifference=len(q['explainedByDiff']))
        if q['expectedRows'] != exp['queries'].get(name):
            add('queries.count', [name, q['expectedRows']])
        for row in q['missingRows']:
            if row not in q['explainedByDiff']:
                add('queries.missing', [name, row])
        for row in q['outOfScopeMissing']:
            add('queries.outOfScopeMissing', [name, row])
    # Difference classification
    got = {k: diff[k] for k in ('matched', 'missing', 'extra', 'unclassified', 'reasons')}
    got['classificationSha256'] = frozen.classification(diff['rows'])
    want_d = {k: exp['differenceBaseline'][k] for k in got}
    obs['differenceBaseline'] = got == want_d
    if got != want_d:
        add('differenceBaseline', got)
    for it in items:
        it['explainedBy'] = explain(ctx, it)
    return obs, items


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument('--binary', type=Path, default=ROOT / 'target' / 'debug' / ('ontograph.exe' if os.name == 'nt' else 'ontograph'))
    ap.add_argument('--gufo', type=Path, required=True)
    ap.add_argument('--java', type=Path, required=True, help='Java for OntoGraph full-owl tools')
    ap.add_argument('--tools', type=Path, required=True, help='prepared OntoGraph full-owl tools directory')
    ap.add_argument('--owlready-java', type=Path, required=True, help='Java 25 for owlready2 Pellet')
    ap.add_argument('--jena-home', type=Path, required=True)
    ap.add_argument('--jena-java', type=Path, required=True)
    ap.add_argument('--check', action='store_true')
    ap.add_argument('--source-commit', help='record this source commit instead of reading git; for an installed run from a '
                    'kit outside the checkout (scripts/run_nine1_c6.py), where there is no engine source to check')
    ap.add_argument('--run-dir', type=Path, help='fresh directory for the runner output (default: a new one under .tmp)')
    args = ap.parse_args()
    binary = args.binary.resolve()
    profile = json.loads(PROFILE.read_text(encoding='utf-8'))
    if profile['expectations']['file']['sha256'] != runner.sha(EXPECTATIONS.read_bytes()):
        raise SystemExit('expectations digest differs from profile v2')
    expectations = {c['caseRef']: c for c in json.loads(EXPECTATIONS.read_text(encoding='utf-8'))['cases']}
    supplementary = json.loads(EXPECTATIONS.read_text(encoding='utf-8'))['supplementary']
    c2 = {c['caseRef']: c for c in json.loads(C2.read_text(encoding='utf-8'))['cases']}
    if args.source_commit:
        commit, clean = args.source_commit, 'not applicable: installed run from a kit without engine source'
    else:
        dirty = git('status', '--porcelain', '--', *ENGINE_PATHS)
        if dirty:
            raise SystemExit('engine source is not clean:\n' + dirty)
        commit, clean = git('rev-parse', 'HEAD'), True
    if args.run_dir:
        out = args.run_dir.resolve()
        out.mkdir(parents=True)
    else:
        (ROOT / '.tmp').mkdir(exist_ok=True)
        out = Path(tempfile.mkdtemp(prefix='nine1-c3c4-', dir=ROOT / '.tmp'))
    run_dir = out / 'run'
    proc = subprocess.run([sys.executable, str(ROOT / 'scripts' / 'run_gufo_examples_ontouml.py'), '--binary', str(binary),
                           '--gufo', str(args.gufo), '--output', str(run_dir), '--java', str(args.java), '--tools', str(args.tools),
                           '--owlready-java', str(args.owlready_java), '--jena-home', str(args.jena_home), '--jena-java', str(args.jena_java)],
                          cwd=ROOT, capture_output=True, text=True)
    pin = profile['pins']['gufo']['commit']
    gufo_ttl = runner.git_show(args.gufo, pin, 'gufo.ttl')
    manifest = {c['caseRef']: c for c in json.loads((runner.FIXTURES / 'cases.v1.json').read_text(encoding='utf-8'))['cases']}
    problems, cases, all_items = [], [], []
    if proc.returncode != 0:
        problems.append(f'runner exited {proc.returncode}: {proc.stderr[-1500:]}')
    scratch = out / 'nine1'
    for case in profile['cases']:
        ref = case['caseRef']
        result = json.loads((run_dir / ref / 'result.json').read_text(encoding='utf-8'))
        diff = json.loads((run_dir / ref / 'diff.json').read_text(encoding='utf-8'))
        ttl = (run_dir / ref / 'ontograph-output.ttl').read_bytes()
        same_as_c2 = runner.sha(ttl) == c2[ref]['run1Sha256']
        if not same_as_c2:
            problems.append(f'{ref}: output is not the #3808 output')
        rules = rule_report(binary, case['model']['path'])
        model_text = (ROOT / case['model']['path']).read_text(encoding='utf-8')
        inst_text = (ROOT / case['instances']['path']).read_text(encoding='utf-8')
        outside = profile_outside(binary, model_text, inst_text, scratch, ref)
        up = Graph().parse(data=runner.git_show(args.gufo, pin, manifest[ref]['upstream']['comparisonOnly']), format='turtle')
        ours = Graph().parse(run_dir / ref / 'ontograph-output-iri-mapped.ttl', format='turtle')
        ctx = dict(ours=ours, up=up, our_terms=graph_terms(ours), up_terms=graph_terms(up), gufo_ttl=gufo_ttl,
                   owlready_java=args.owlready_java, expected=expectations[ref])
        obs, items = compare_case(ref, expectations[ref], result, diff, rules, outside, ctx)
        obs['outputIsC2Output'] = same_as_c2
        unexplained = [i for i in items if not i['explainedBy']]
        for i in unexplained:
            problems.append(f"{ref}: {i['check']}: {json.dumps(i['value'], ensure_ascii=False)[:300]}")
        cases.append(dict(caseRef=ref, observed=obs, differences=items, passed=not unexplained and same_as_c2))
        all_items += items
    # Supplementary table-3 fixture (outside the claim)
    sup = rule_report(binary, supplementary['fixture']['path'])
    sup_ok = sup['implementedRules'] == TEN_RULES and sup['errorRuleIds'] == sorted(supplementary['expectedRules'])
    if not sup_ok:
        problems.append(f'supplementary table-3 fixture: {sup}')
    used = Counter(i['explainedBy'] for i in all_items if i['explainedBy'])
    c3_checks = ('ufoRules', 'constructProfile', 'gufoshapes')
    c3_items = [i for i in all_items if i['check'].startswith(c3_checks)]
    c4_items = [i for i in all_items if not i['check'].startswith(c3_checks)]
    doc = dict(
        schemaVersion='ontograph.nine1.c3c4n-check.v1', profile='NINE-1', issue=3809, epic=3801,
        statement=('C3-N and C4-N: the #3808 outputs checked mechanically against the frozen C1-N expectations. Written by '
                   'scripts/check_nine1_c3c4.py. Derived from the published gUFO examples; not reviewed by Giancarlo Guizzardi '
                   'or NEMO. Sign-off is Max Barrass\'s recorded owner decision; there is no external reviewer.'),
        build=dict(sourceCommit=commit, binarySha256=runner.sha(binary.read_bytes()),
                   cargo=('cargo build -p ontograph-cli -j 1 (debug profile)' if not args.source_commit
                          else 'installed binary; see docs/acceptance/nine-1/c6-n'), engineSourceClean=clean),
        inputs=dict(expectations=profile['expectations']['file'],
                    profile=dict(path='specs/ontouml/nine-1-profile.v2.json', sha256=runner.sha(PROFILE.read_bytes())),
                    c2Evidence=dict(path='docs/acceptance/nine-1/c2-n/evidence.v1.json', sha256=runner.sha(C2.read_bytes())),
                    runner=dict(path='scripts/run_gufo_examples_ontouml.py', sha256=runner.sha((ROOT / 'scripts' / 'run_gufo_examples_ontouml.py').read_bytes()))),
        tools=dict(pyshacl=__import__('pyshacl').__version__, rdflib=__import__('rdflib').__version__,
                   owlready2=str(__import__('owlready2').VERSION), owlreadyJava=tool_version(args.owlready_java),
                   jena='Apache Jena 6.2.0 (' + profile['tools']['shaclSecondEngine']['pin']['path'] + ')', jenaJava=tool_version(args.jena_java),
                   fullOwlJava=tool_version(args.java)),
        tenRules=TEN_RULES,
        cases=cases,
        supplementary=dict(fixture=supplementary['fixture'], observed=sup, expectedRules=supplementary['expectedRules'], passed=sup_ok),
        explanations=[{k: v for k, v in e.items() if k != 'verify'} | dict(decidedUnder=STANDING, appliedTo=used.get(e['id'], 0))
                      for e in EXPLANATIONS],
        gates=dict(
            C3N=dict(status='passed' if not [i for i in c3_items if not i['explainedBy']] and sup_ok else 'failed',
                     explainedDifferences=len(c3_items)),
            C4N=dict(status='passed' if not [i for i in c4_items if not i['explainedBy']] else 'failed',
                     explainedDifferences=len(c4_items))),
        passed=not problems,
    )
    text = json.dumps(doc, indent=2, sort_keys=True, ensure_ascii=False) + '\n'
    if args.check:
        old = json.loads(EVIDENCE.read_text(encoding='utf-8'))
        for key in ('cases', 'supplementary', 'explanations', 'gates', 'inputs', 'tenRules', 'passed'):
            if old[key] != doc[key]:
                problems.append(f'evidence.v1.json: {key} differs from this run')
        if old['build'] != doc['build']:
            print(f"note: build differs from the recorded build {old['build']}", file=sys.stderr)
    else:
        EVIDENCE.parent.mkdir(parents=True, exist_ok=True)
        EVIDENCE.write_text(text, encoding='utf-8', newline='\n')
    for p in problems:
        print(p, file=sys.stderr)
    for c in cases:
        print(f"{c['caseRef']}: {'pass' if c['passed'] else 'FAIL'}; differences {len(c['differences'])} "
              f"({', '.join(sorted({str(i['explainedBy']) for i in c['differences']})) or 'none'})")
    print(f"C3-N {doc['gates']['C3N']['status']}; C4-N {doc['gates']['C4N']['status']}; run dir {out.as_posix()}")
    return 1 if problems else 0


if __name__ == '__main__':
    sys.exit(main())