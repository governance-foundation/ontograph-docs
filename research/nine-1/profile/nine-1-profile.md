# NINE-1 profile and claim boundary

- Issue: #3803 (C0-N), epic #3801
- Plan: [OntoUML-to-gUFO conformance plan](https://github.com/governance-foundation/ontograph-research/blob/main/docs/conformance-plan.md), section 7
- Machine-readable profile: [`nine-1-profile.v1.json`](nine-1-profile.v1.json), written by
  [`scripts/build_nine1_profile.py`](../../scripts/build_nine1_profile.py)
- Status: C0-N passed (#3803 and #3804 merged, NINE1-D6); C1-N passed on the merge of #3806 (see "Gate status" below). This page is not the NINE-1 claim; the claim is published under #3811.

NINE-1 is the first, narrow OntoUML-to-gUFO claim: nine models, one
direction, Windows. This page says in plain words what the JSON pins down.
Where the two differ, the JSON is the record.

## Sign-off

A NINE-1 gate passes when its exit criteria are met, the PR is merged, and
Max Barrass records the owner decision on the issue. That is the only
sign-off. There is no external, second or independent reviewer, and
Giancarlo Guizzardi's review is not part of any gate. All checks run locally
on Max's PC; CI is not a gate.

## The nine cases

The seven valid and two invalid gUFO usage examples at gUFO `f412254`,
modelled in OntoUML by OntoGraph from the prose and pitfall sections of each
upstream example page (`fixtures/gufo-examples-ontouml/cases.v1.json`). The
models and the oracle are derived from Giancarlo Guizzardi's and NEMO's
published examples and are not reviewed by them.

| Case | Expected |
| --- | --- |
| 01-endurant-types | valid |
| 02-objects-and-parts | valid |
| 03-qualities | valid |
| 04-relators | valid |
| 05-events | valid |
| 06-situations | valid |
| 07-higher-order-types | valid |
| invalid-01-endurant-types | invalid |
| invalid-07-higher-order-types | invalid |

Each model and instance file is bound by SHA-256 in the JSON. The digests
are the ones in the construct list (#3802) and in the ontograph-docs
`research/ontouml-to-gufo-check/expected.json` run record.

## Source and target

- Source: OntoUML exchange schema v1.0.2
  (`https://w3id.org/ontouml/schema/v1.0.2`,
  `schemas/external/ontouml/ontouml-schema-v1.0.2.yaml`). The script
  validates all nine models against it. Instance data is OntoGraph's own
  `ontograph.gufo.ontouml-examples.instances.v1` format; OntoUML has no
  instance level.
- Target: gUFO at `f4122544133544eb4c6c467ba316302ab20b754a`, `gufo.ttl`
  sha256 `0eb67c08...f8dcc66`.
- Shapes: gufoshapes as shipped in that pin,
  `examples/common/gufoshapes.ttl`, sha256 `84b56419...b100033` (not the
  separate nemo-ufes/gufoshapes repository).

## Tools

| Role | Tool | Version |
| --- | --- | --- |
| SHACL | pySHACL (advanced, inference none) | 0.40.2 |
| SHACL, second engine | Apache Jena (pin file in `fixtures/gufo-interoperability/shacl-sparql/`), Java 21 | 6.2.0 |
| OWL reasoning | Pellet via owlready2, Java 25 | 0.51 |

Versions are as recorded by the 27 November 2026 run. A successor tool can
only be adopted through a new profile version with fresh evidence (owner
decision NINE1-D3); the same holds for a different gUFO pin or gufoshapes
digest.

## Constructs in the profile

Taken from the construct list `gufo-nine-examples/nine-1-construct-list.v1.json`
(#3802), which the script first re-derives from the models and requires to
be current.

- 16 class stereotypes: category, collective, datatype, enumeration, event,
  kind, mode, phase, phaseMixin, quality, quantity, relator, role, roleMixin,
  subkind, type.
- 16 relation stereotypes: characterization, comparative, componentOf,
  creation, derivation, externalDependence, historicalDependence,
  manifestation, material, mediation, memberOf, participation,
  participational, subCollectionOf, subQuantityOf, termination. Relations
  without a stereotype (6) are also used.
- 10 ontological natures (all except situation); classifier orders 1 and 2.
- Element types: Class, BinaryRelation, Generalization, GeneralizationSet,
  Property, Literal.
- Generalization sets: the four disjoint/complete combinations the models
  use, with a categorizer in 07 and invalid 07.
- Relation-end multiplicities unspecified, `0..1`, `1`, `1..*`; attribute
  multiplicities unspecified; aggregation COMPOSITE and NONE; isReadOnly
  properties; class custom properties.
- Instance level: individuals, anonymous individuals, situation individuals,
  links, attribute values, and the four gUFO begin/end point properties.

## Outside the profile: fails closed

Anything not listed in the JSON's `constructs.inProfile` is outside NINE-1.
A model that uses it fails closed for that construct (owner decision
NINE1-D1): it gets a typed, addressable diagnostic, the rest of the model is
still transformed, and nothing is silently dropped or passed through as if
supported. #3804 proves this: a projection request with
`constructProfile: "NINE-1"` gets one `OG-PROFILE-OUTSIDE` finding (severity
`outside-profile`) per outside construct, on the element and field that carry
it, and its other findings and gUFO output equal those of the same request
without the profile (`rust/ontograph-cli/tests/nine1_profile_fail_closed.rs`,
`cargo test -p ontograph-cli --test nine1_profile_fail_closed -j 1`). Known outside values,
derived from the OntoUML metamodel enumerations and the exchange-schema
element types:

- Class stereotypes abstract, historicalRole, historicalRoleMixin, mixin,
  situation; the situation nature.
- Relation stereotypes bringsAbout, instantiation, triggers; property
  stereotypes begin, end.
- Element types NaryRelation, Package, Note, Anchor.
- SHARED aggregation; isAbstract, isDerived or isPowertype on a class;
  isAbstract or isDerived on a relation; isDerived or isOrdered on a
  property; subsetting or redefinition.
- Any multiplicity, generalization-set combination, order or temporal
  property not listed above.

## Claim boundary

- Direction: OntoUML to gUFO only.
- Round trip (C5-N) is **not claimed**; it is planned for NINE-2 (#3812).
- Only Windows is claimed for the installed run (C6-N).
- Not claimed: constructs outside the profile, comprehensive OntoUML
  semantics, or review or endorsement by the gUFO authors.
- Limit (owner decision NINE1-D4): case 06-situations models situations only
  as instance records (situation individuals in the OntoGraph instance
  file). The OntoUML «situation» stereotype and situation nature are outside
  the profile and not claimed.

Draft claim wording (from the plan; not yet made):

> For the nine gUFO usage examples at gUFO commit `f412254`, modelled in
> OntoUML, OntoGraph build B (source commit S, binary digest D) generates gUFO
> that conforms to the gufoshapes shipped in that pin under pySHACL and Apache
> Jena, is consistent under Pellet, meets the recorded entailment and query
> expectations, and rejects both invalid examples for the expected UFO
> reasons. Differences from the upstream Turtle are classified and listed.
> This is a profile-qualified claim about these nine models only. It is not a
> claim of comprehensive OntoUML semantics, of round trip, or of review or
> endorsement by the gUFO authors.

## Bound for later gates

- Classified differences: `fixtures/gufo-examples-ontouml/reviewed-differences.v1.json`
  (7 `REVIEWED-MODELLING-DIFFERENCE` rows: 05-events 5, 06-situations 1,
  invalid 07 1). A decision on each is recorded under #3806.
- Expected results: not frozen yet. #3806 freezes them before the #3808 run
  and binds them in a new `nine-1-profile.v2`; this v1 stays the C0-N
  evidence (owner decision NINE1-D2).

## Owner decisions

Max Barrass decided the six questions the first version left open on
2 December 2026, 11:00 PM Australia/Melbourne. They are recorded in the JSON
under `ownerDecisions`.

- **NINE1-D1** (#3804): a construct outside the profile gets a typed,
  addressable diagnostic and the rest of the model is still transformed.
  Nothing is silently dropped.
- **NINE1-D2** (#3806): the frozen expectations are bound in a new profile
  v2; this v1 stays the C0-N evidence.
- **NINE1-D3**: a successor tool can only be adopted through a new profile
  version with fresh evidence.
- **NINE1-D4**: case 06 modelling situations only as instance records is
  accepted and stated as a claim limit.
- **NINE1-D5**: the "NEMO review pending" text is reworded now (there are no
  external reviewers; sign-off is Max's decision), and every digest covering
  it is refreshed: construct list, this profile and the ontograph-docs pack.
- **NINE1-D6**: C0-N passes only after #3804 as well as #3803.

### Decided under Max's standing instruction 2026-12-02

- **NINE1-S1** (D5, ontograph-docs pack): the refreshed ontograph-docs pack
  (`research/ontouml-to-gufo-check/`: models, `cases.v1.json`,
  `reviewed-differences.v1.json`, `expected.json` digests, `SHA256SUMS`) is
  committed (signed, `d2a0eca`) on the local branch `docs/3803-d5-signoff-reword`
  in ontograph-docs and **not pushed**.
  Reason: Max put publishing on hold, and ontograph-docs develop feeds the
  public docs site. The run outputs in that pack are unchanged (the reworded
  text is not projected into gUFO). Fallback: push and merge that branch
  through the ontograph-docs develop flow when publishing resumes, or fold
  it into the #3808 regeneration, which rewrites the pack anyway.

- **NINE1-S2** (ontograph-docs `independent-review.json`): this hand-written
  provenance file, not run output, is reworded in the same local branch:
  `reviewStatus` and the three `pendingQuestions` statuses now say the
  questions are closed by Max's recorded owner decision under #3806
  (judgements NINE1-J1, NINE1-J2) and were not put to NEMO; "yet" is dropped
  from the review limitation. `independent` stays `false`. The run evidence
  files (diffs, findings, outputs) are not edited. Fallback: as NINE1-S1.

## Profile v2 and the C1-N expectations (#3806)

`nine-1-profile.v2.json` is v1 plus the frozen C1-N expectations
(`nine-1-expectations.v1.json`, written by
`scripts/build_nine1_expectations.py`) bound by SHA-256, and a pointer to v1
by SHA-256. v1 stays the C0-N evidence (NINE1-D2); its only change in #3806 is
the refreshed digest of the reworded `reviewed-differences.v1.json` (NINE1-S5,
under D5), so its constructs, pins and decisions are as merged in #3819. The
constructs in and outside the profile are the same in both versions.

Per case the expectations fix: the exact OntoGraph UFO rule IDs (none for
the seven valid cases; `OG-UFO-KIND-SUPERTYPE` and
`OG-UFO-RIGID-UNDER-ANTIRIGID` for invalid-01; `OG-UFO-PARTITION-DISJOINT`
for invalid-07); no `OG-PROFILE-OUTSIDE` finding with `constructProfile`
`NINE-1`; the gufoshapes verdict and result set; Pellet consistency and
unsatisfiable classes; the frozen entailments and query rows of
`gufo-nine-examples/frozen-oracles.json` (bound by digest); and the
difference-classification baseline of the 27 November run. A result that
differs from them is a C3-N finding to explain, not a re-freeze; changing an
expectation needs a new profile version with fresh evidence (NINE1-D3).

The expectations are derived from the gUFO usage examples published by
Giancarlo Guizzardi and NEMO; they have not reviewed them.

### Decided under Max's standing instruction 2026-12-02 (#3806)

Each choice keeps the result truthful and has a fallback. The reasoning is
also in the expectations file under `judgements`.

- **NINE1-J1** accept invalid-07's extra `gufo:categorizes`: the OntoUML
  encoding of the missing-disjointness pitfall needs a second, non-disjoint
  set; the pitfall is still detected. Fallback: re-encode in a later version.
- **NINE1-J2** accept the five 05-events rows (MatchParticipation as an
  «event» class projected under `gufo:Participation`, linked with
  `gufo:participatedIn` instead of the page's `participatedInMatch`): same
  participation, OntoUML encoding. Whether the upstream range `:Match` was
  intended is not put to NEMO; the decision does not depend on it. The two
  reviewed-difference notes that said "Reported to NEMO …; pending review"
  are reworded to say so (NINE1-S5). Fallback: add the named relation in a
  later version.
- **NINE1-J3** 06-situations' missing begin point of `SepsisAlert20240202`
  is a claim limit (NINE1-D4), not an accepted equivalence. Fallback: model
  situation temporal facts in a later version.
- **NINE1-J4** the 17 INSTANCE-NOT-IN-PROSE rows (01: 8, 02: 6, invalid-01:
  3) are a claim limit; no individuals are copied from the upstream Turtle,
  so the models stay prose-derived. Fallback: a labelled instance-data
  revision from the upstream Turtle in a later version.
- **NINE1-J5** invalid-07 keeps no «instantiation» relation (the upstream
  example has none); the table-3 fixture `invalid-07-with-instantiation` is
  recorded as supplementary and outside the claim. Fallback: add it in a new
  profile version.
- **NINE1-S3** gufoshapes results are compared as a multiset of focus node,
  constraint component, path, value and message, with angle brackets removed
  from the message: pySHACL versions add or drop them around IRIs in SPARQL
  messages (the frozen upstream output has `<…>`, pySHACL 0.40.2 does not).
  This is the rule the ontograph-docs `check.py` already uses. Without the
  message, the three invalid-07 partition results share one key and a lost
  result would go unnoticed (checked by removing one). Fallback: compare
  raw messages under a pinned pySHACL version.
- **NINE1-S4** Pellet unsatisfiable classes for the two invalid cases are
  frozen as empty from OntoGraph's own Pellet run on the upstream invalid
  Turtle (2 December 2026); upstream asserts only consistency for them.
  Fallback: `--verify-upstream` recomputes them; if a pin changes and they
  differ, a new profile version records the new value.

- **NINE1-S5** the two 05-events notes in `reviewed-differences.v1.json`
  ended "Reported to NEMO as a possible modelling slip in the upstream
  example; pending review." D5 missed them in #3820. They now end "Recorded
  as a possible modelling slip in the upstream example; not put to NEMO. The
  classification is Max Barrass's owner decision (#3806, NINE1-J2)."
  Neither ontograph nor ontograph-docs records a report to NEMO beyond these
  notes, so the earlier claim is not kept. Fallback: if Max knows of such a report, restore the fact in a note.

## Gate status (#3806)

Recorded in `nine-1-profile.v2.json` under `gates`; v1 is left as written.

- **C0-N: passed.** NINE1-D6 made C0-N pass once #3804 as well as #3803 is
  merged. The construct list (#3802), profile v1 (#3803, PR #3819), the
  D1-D6 decisions and D5 reword (PR #3820) and the fail-closed diagnostics
  (#3804, PR #3823) are all on develop, and their checks pass locally
  (listed below, plus `cargo test -p ontograph-core -j 1 --test
  nine1_profile_fail_closed`).
- **C1-N: passed on the merge of the #3806 PR**, recorded under Max's
  standing instruction 2026-12-02. Fallback: if Max withdraws it, a new
  profile version records the gate as pending; the frozen expectations do
  not change.
- **NINE1-S6** (decided under Max's standing instruction 2026-12-02): the
  status table in the research conformance plan (ontograph-research
  `docs/conformance-plan.md` section 8) is not edited here. The plan assigns
  that table to #3811 (C7-N), and publishing is on hold. Fallback: update it
  in a research docs PR as soon as publishing resumes.

## Checks

Run locally on Max's PC:

```
python scripts/build_nine1_construct_list.py --check
python scripts/build_nine1_expectations.py --check
python scripts/build_nine1_profile.py --check --gufo D:\projects\governance-foundation\gufo
python scripts/build_nine1_expectations.py --check --verify-upstream --gufo D:\projects\governance-foundation\gufo --owlready-java <java 25>
python scripts/build_nine1_expectations.py --check --verify-docs-pack <ontograph-docs checkout with the NINE1-S1 commit>
```

`--check` fails if the committed JSON is stale; `--gufo` also requires the
gUFO checkout to be at the pinned commit with the pinned `gufo.ttl` and
gufoshapes bytes.
