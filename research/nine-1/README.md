# NINE-1: the published claim, its profile and its evidence

The formal NINE-1 claim is the page at
https://governance-foundation.github.io/ontograph-docs/research/nine-1/
(`index.html` in this folder). This folder also holds the
profile, the frozen expectations and the gate evidence the claim rests on. The files
are copied byte for byte from the private ontograph repository at commit
`8d4ce28b7029bc1729083649f70ff44629a2cd35` (develop after the C6-N merge).
They are data, documentation and check scripts. No engine source is published;
the scripts call the OntoGraph runtime, which is not public, so they are here
to show exactly what was checked, not to be run without it.

## The claim

For the nine gUFO usage examples at gUFO commit `f412254`, modelled in
OntoUML under profile NINE-1 (`profile/nine-1-profile.v2.json`), the OntoGraph
release binary with SHA-256
`4eef39c6d67c3f17f3511a39815e5fb8b09774776d5da50b9de2a7ee5930d2ef`, built with
`cargo install --locked` from ontograph commit
`f68dea2f5059958e513a484b0a7eb356c49e739f` (engine source identical to the
C2-N build `136a04f43`), installed and run outside the source checkout on
Windows, generates gUFO that conforms to the gufoshapes shipped in that pin
under pySHACL 0.40.2 and Apache Jena 6.2.0, is consistent under Pellet
(owlready2 0.51), meets the expectations frozen before the run apart from five
typed, mechanically re-checked explained differences (NINE1-C4-E1, C3-E2,
C3-E3, C4-E4, C4-E5), and rejects both invalid examples for the expected UFO
reasons. Differences from the upstream Turtle are classified and listed.

This is a profile-qualified claim about these nine models only. It is not a
claim of comprehensive OntoUML semantics, of constructs outside the profile,
of round trip (C5-N, planned for NINE-2), of any platform other than Windows,
or of review or endorsement by the gUFO authors (Giancarlo Guizzardi, NEMO).
Sign-off is Max Barrass's recorded owner decision; there is no external
reviewer.

## Pins and tools

- gUFO `f4122544133544eb4c6c467ba316302ab20b754a`: `gufo.ttl` SHA-256
  `0eb67c085a9ebf3bd559b1f19ca32cc9be1f4fd2d7f604eb7dfd92843f8dcc66`.
- gufoshapes: `examples/common/gufoshapes.ttl` at that pin, SHA-256
  `84b56419cca76dd6b91ff368061706915f73ff75726b0f2a20a48a9d7b100033`.
- Source schema: OntoUML exchange schema v1.0.2.
- pySHACL 0.40.2 with rdflib 7.6.0; Apache Jena 6.2.0 on Java 21.0.7; Pellet
  via owlready2 0.51 on Java 25.0.1; OntoGraph's full-OWL Pellet bridge on
  Java 17.0.6. Build: rustc 1.98.1, x86_64-pc-windows-msvc, release profile.

## Gates

| Gate | What | ontograph PR | Status |
| --- | --- | --- | --- |
| C0-N | Construct list, profile and claim boundary, fail-closed outside the profile | #3817, #3819, #3820, #3823 | Passed |
| C1-N | Expected results frozen before the run (`profile/nine-1-expectations.v1.json`) | #3826 | Passed |
| C2-N | Nine outputs regenerated deterministically (`evidence/c2-n/`) | #3827 | Passed |
| C3-N | UFO rules and gufoshapes against the frozen expectations (`evidence/c3-c4-n/`) | #3828 | Passed |
| C4-N | Pellet, entailments and queries against the frozen expectations (`evidence/c3-c4-n/`) | #3828 | Passed |
| C5-N | Round trip | none | Not claimed |
| C6-N | Installed outside-checkout Windows run and portable re-check (`evidence/c6-n/`) | #3833 | Passed |
| C7-N | This publication | see `../evidence-index.json` | Passed when this folder is published |

## Layout

- `profile/`: the profile (`nine-1-profile.md`, `nine-1-profile.v1.json`,
  `nine-1-profile.v2.json`), the construct list and the frozen expectations
  (`nine-1-expectations.v1.json`). Paths inside them refer to the ontograph
  repository.
- `evidence/c2-n/`, `evidence/c3-c4-n/`, `evidence/c6-n/`: the gate evidence
  and its README. The C2-N outputs are byte-identical to
  `../ontouml-to-gufo-check/outputs/*.ttl` and are not copied again.
- `scripts/`: the scripts that wrote the profile, the expectations and the
  evidence. They need the private ontograph checkout and runtime.

The portable re-check of the published outputs is
`../ontouml-to-gufo-check/` (also `../downloads/ontouml-to-gufo-check.zip`):
`python -m pip install -r requirements.txt && python check.py`. It was
regenerated from the C6-N installed run and needs only Python.
