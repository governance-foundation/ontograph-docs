# NINE-1 C3-N and C4-N: rules, shapes, reasoning and queries against the frozen expectations (#3809)

- Issue: #3809 (C3-N and C4-N), epic #3801. Written by `scripts/check_nine1_c3c4.py`.
- Status: C3-N and C4-N passed on the merge of #3809, with the explained
  differences below (recorded under Max's standing instruction 2026-12-02).
  Sign-off is Max Barrass's recorded owner decision only; there is no
  external reviewer.

## What was run

- Build: source commit `e96be56224588e4aed71255463de87991b03d811` (develop
  after #3808, engine source clean), `cargo build -p ontograph-cli -j 1`,
  binary SHA-256 `c210683e5301fd92bd633dc6e80e28ca0bb6bac9b0f05199694c2bd21986f748`.
  The engine source is the same as the #3808 build (`136a04f43`); the debug
  binary bytes differ because the build directory differs, and the script
  requires every output to be byte-identical to the #3808 output, which holds
  for all nine cases.
- Tools: pySHACL 0.40.2 and rdflib 7.6.0; Apache Jena 6.2.0 (OntoGraph's
  pinned `gufo-shacl-sparql` route, Java 21.0.7); Pellet via owlready2 0.51
  (Java 25.0.1); OntoGraph's full-OWL Pellet bridge for the oracle
  entailments (Java 17.0.6). Versions are in `evidence.v1.json`.
- Checks: `ontograph ontouml-ufo-rules` on every model (the report lists all
  ten implemented OG-UFO rules); `ontouml-gufo-project` with
  `constructProfile` NINE-1; `scripts/run_gufo_examples_ontouml.py` for
  gufoshapes, Pellet, the oracle entailments and queries and the difference
  classification; each value compared with
  `specs/ontouml/nine-1-expectations.v1.json` (bound in profile v2).

## Result

| Case | UFO rule IDs | Outside-profile | gufoshapes (pySHACL = Jena) | Pellet | Entailments held / in scope / frozen | Difference baseline |
| --- | --- | --- | --- | --- | --- | --- |
| 01-endurant-types | none | 0 | conforms | consistent, none unsat | 3 / 3 / 6 | equal |
| 02-objects-and-parts | none | 0 | conforms | consistent, none unsat | 3 / 3 / 3 | equal |
| 03-qualities | none | 0 | conforms | consistent, none unsat | 3 / 3 / 3 | equal |
| 04-relators | none | 0 | conforms | consistent, none unsat | 4 / 4 / 4 | equal |
| 05-events | none | 0 | conforms | consistent, none unsat | 4 / 4 / 4 | equal |
| 06-situations | none | 0 | conforms | consistent, none unsat | 4 / 4 / 4 | equal |
| 07-higher-order-types | none | 0 | conforms | consistent, none unsat | 4 / 4 / 4 | equal |
| invalid-01-endurant-types | KIND-SUPERTYPE, RIGID-UNDER-ANTIRIGID | 0 | 2 violations, as expected | consistent; Manager unsat (E1) | 1 / 1 / 3 | equal |
| invalid-07-higher-order-types | PARTITION-DISJOINT | 0 | 6 violations vs 5 expected (E2, E3) | consistent, none unsat | 4 / 4 / 4 | equal |

The supplementary table-3 fixture `invalid-07-with-instantiation` (outside
the claim) gives `OG-UFO-INSTANTIATION-GENSET` and `OG-UFO-PARTITION-DISJOINT`,
as expected. All query rows in scope hold.

## Explained differences

No expectation was changed. Every difference below is matched to a typed
explanation whose condition the script re-checks on the data; any other
difference fails the run (tested by removing an expected result, changing the
rule IDs and removing a disjointness axiom: each fails).

- **NINE1-C4-E1** `KIND-DISJOINTNESS-AXIOM` (invalid-01, Pellet): OntoGraph
  states that kinds are pairwise disjoint (`owl:AllDisjointClasses` over
  Person, Organization and Manager). The invalid model puts the kind Manager
  under Employee, a role of Person, so Manager is unsatisfiable. The upstream
  invalid excerpt has no such axiom. Removing it from OntoGraph's output gives
  exactly the frozen result (consistent, no unsatisfiable class). Not an
  engine defect; this output exists only with rules off. Fallback: a later
  profile version freezes OntoGraph's own Pellet result for this case.
- **NINE1-C3-E2** `TERM-NOT-IN-UPSTREAM` (invalid-07, gufoshapes, 2 extra):
  the extra results name Elephant, a partition member in OntoGraph's model
  that the minimal upstream excerpt lacks; they report the same pitfall
  (Tiger not declared disjoint). Fallback: drop Elephant in a later profile
  version.
- **NINE1-C3-E3** `UPSTREAM-ONE-WAY-DISJOINTWITH` (invalid-07, gufoshapes, 1
  missing): upstream states `Hyena owl:disjointWith Lion` one way, and the
  shape reports Lion/Hyena even though OWL disjointness is symmetric.
  OntoGraph declares the pair disjoint, so that result does not arise.
  Fallback: report the shape directionality upstream when publishing resumes.
- **NINE1-C4-E4 / E5** `INSTANCE-NOT-IN-PROSE` (01, 02, invalid-01: 5
  entailments and 17 query rows out of scope): claim limit NINE1-J4; each
  names an individual found only in the upstream Turtle.

## Decided under Max's standing instruction 2026-12-02

- C3-N and C4-N are recorded as passed with these explained differences,
  because each is re-verified mechanically and none is an engine defect or a
  changed expectation. Fallback: if Max wants exact equality, the gates revert
  to pending and E1-E3 are closed in a new profile version with fresh
  evidence.
- The plan status table (ontograph-research) is left to #3811, as in
  NINE1-S6.

## Check

```
cargo build -p ontograph-cli -j 1
python scripts/check_nine1_c3c4.py --check --gufo <gufo at f412254> --java <java 17> --tools <full-owl tools> --owlready-java <java 25> --jena-home <apache-jena-6.2.0> --jena-java <java 21>
```