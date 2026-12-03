# NINE-1 C2-N: deterministic regeneration of the nine outputs (#3808)

- Issue: #3808 (C2-N), epic #3801. Written by `scripts/run_nine1_c2.py`.
- Status: C2-N passed on the merge of #3808 (recorded under Max's standing
  instruction 2026-12-02; see below). Sign-off is Max Barrass's recorded owner
  decision only; there is no external reviewer.

## What was run

A named build regenerated all nine NINE-1 outputs from the model and instance
bytes bound in `specs/ontouml/nine-1-profile.v2.json`:

- build: source commit `136a04f4363b9b36e69b5c9e758a3f2105b31e22` (develop
  after #3806, engine source clean), `cargo build -p ontograph-cli -j 1`
  (debug), `target/debug/ontograph.exe` SHA-256
  `2a5638422e6145dbd3c8f025eabaab5a9496dd48acab488457921833849f2682`;
- every case projected twice (rules enforced and rules off), each call in an
  empty directory with a stripped environment and the model text only, so no
  fixture substitution and no upstream triples;
- each output compared with the 27 November output published in
  ontograph-docs `072061a` (`research/ontouml-to-gufo-check/outputs/`; binary
  `485faa17…`, source `a0f9f3e3…`).

## Result

| Case | Rules-enforced status | Rule IDs | Triples | Two runs identical | Same bytes as 27 Nov |
| --- | --- | --- | --- | --- | --- |
| 01-endurant-types | projected | none | 62 | yes | yes |
| 02-objects-and-parts | projected | none | 147 | yes | yes |
| 03-qualities | projected | none | 140 | yes | yes |
| 04-relators | projected | none | 116 | yes | yes |
| 05-events | projected | none | 86 | yes | yes |
| 06-situations | projected | none | 136 | yes | yes |
| 07-higher-order-types | projected | none | 64 | yes | yes |
| invalid-01-endurant-types | rejected | KIND-SUPERTYPE, RIGID-UNDER-ANTIRIGID | 61 | yes | yes |
| invalid-07-higher-order-types | rejected | PARTITION-DISJOINT | 73 | yes | yes |

There is no change from the 27 November outputs, so nothing needed explaining
or fixing. Output digests are in `evidence.v1.json`; the outputs are in
`outputs/`. Rule IDs are recorded here and judged in C3-N (#3809).

## Decided under Max's standing instruction 2026-12-02

- **NINE1-S7**: gate status for C2-N onwards is recorded in the evidence for
  each gate, not by editing `nine-1-profile.v2.json`, which stays as frozen in
  #3806. Fallback: a later profile version can collect the gate statuses.
- **NINE1-S8**: `--check` compares the regenerated outputs and comparisons,
  not the binary digest, because a debug binary rebuilt elsewhere may differ
  in bytes; a different binary digest is reported, and a change to the engine
  source since the recorded build commit is reported too. Fallback: rerun
  without `--check` to bind a new named build.
- C2-N is recorded as passed on this merge. Fallback: if Max withdraws it,
  the gate reverts to pending; the evidence stays.

## Check

```
cargo build -p ontograph-cli -j 1
python scripts/run_nine1_c2.py --docs D:\projects\governance-foundation\ontograph-docs --check
```