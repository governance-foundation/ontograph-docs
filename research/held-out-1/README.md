# HELD-OUT-1: eight unseen catalog models through OntoGraph (#3813)

**Result: not met.** None of the eight cases passes on either surface. The CLI and the loopback API agree on every case. The first two run attempts failed in the runner and are kept below with their fixes. The figures here come from the third attempt.

## Bindings

- Owner selection: [#3813 comment 7740385797](https://github.com/governance-foundation/ontograph/issues/3813#issuecomment-7740385797).
- Catalog: [OntoUML/ontouml-models](https://github.com/OntoUML/ontouml-models) at `5a11a84e2fcd2b45c87e7b77bd68ec6cd256b8da`. Every model is CC BY 4.0; titles and contributors are in `inputs/freeze/manifest.v1.json`.
- Freeze: ontograph develop merge `6c70abb92` (#4009), freezeDigest `sha256:d280c3e7c420a626f3bbebef2cca1a56a541916271b4412fba0b882aff06a614`. A copy is in `inputs/freeze/`. The owner freeze line on #3813 is **pending**.
- Converter: `scripts/convert_ontouml_catalog.py` (#4006, merge `3e836143f`).
- Engine: source `91eae8cc695ad4e990cd5655ff7e8b08ca4ce1d2` (develop after #4007), optimised release, binary `sha256:8c6369bb229aa8579a6a373ea7e74f3b8e43e86887a7ae3d73773dfe2c4ea4e0`, archive `ontograph-2026.12.17-91eae8c-x86_64-linux.tar.gz` `sha256:9bf87e53331d6a751cef6113b46c15997b857ac01ef08de893e8f906cd54ed01` (#4008, `inputs/executable-lock.v1.json`).
- Surfaces: the CLI `ontograph --json ontouml-gufo-project` and the loopback API `POST /ontouml/gufo/project` (`ontograph serve --bind 127.0.0.1`).
- Request options: `profileRef ontograph.gufo.ontouml-examples.v1`, `iriPolicy name`, `enforceRules true`, `constructProfile NINE-1`, and `baseIri` set to the catalog namespace.
- Tools: gUFO and gufoshapes `f412254`, pySHACL 0.40.2 with rdflib 7.6.0, and Pellet via owlready2 0.51 on Java 25.

## Run attempts (all kept)

| Attempt | Runner | Outcome |
| --- | --- | --- |
| run-1, 22:06 AEDT | `6c70abb92` | Stopped in the runner's binding check: the runner rejected the empty frozen `oracle.ttl` even though its digest matched. No engine call was made. Fixed in #4010. |
| run-2, 22:08 AEDT | `24858292` | Every case on both surfaces was refused: "base IRI must be an absolute http(s) IRI ending in # or /". The converted models have no namespace. Fixed in #4012: the runner now passes the frozen catalog namespace as `baseIri`. |
| run-3, 22:09 AEDT | `db97fc9f6` | The result below. |

All times are on 2026-12-17, AEDT (UTC+11). No frozen file was changed between attempts.

## Per-model result (run-3)

"Observe" means the oracle could not build a graph for that model, so the engine's own graph is checked and recorded rather than compared. "No graph" means the engine produced no gUFO output (status rejected or refused), so the validators had nothing to run on.

<!-- table:begin -->
| Model | Surface | Status exp / obs | Refusals exp / obs | SHACL exp / obs | Pellet exp / obs | Oracle | Linkage exp / obs | In-profile |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| bank-account2013 | CLI | projected-with-findings / rejected | 2 / 0 (mismatch) | observe / no graph | observe / no graph | not-available | 3 proposed / not-produced | FAIL |
| bank-account2013 | API | projected-with-findings / rejected | 2 / 0 (mismatch) | observe / no graph | observe / no graph | not-available | 3 proposed / not-produced | FAIL |
| oliveira2026mortgage | CLI | projected-with-findings / projected-with-findings | 2 / 1 (mismatch) | observe / conforms | observe / consistent | not-available | 6 proposed / not-produced | FAIL |
| oliveira2026mortgage | API | projected-with-findings / projected-with-findings | 2 / 1 (mismatch) | observe / conforms | observe / consistent | not-available | 6 proposed / not-produced | FAIL |
| guarino2018rea | CLI | projected-with-findings / rejected | 4 / 4 | violations / no graph | consistent / no graph | not-available | 7 proposed / not-produced | FAIL |
| guarino2018rea | API | projected-with-findings / rejected | 4 / 4 | violations / no graph | consistent / no graph | not-available | 7 proposed / not-produced | FAIL |
| internship | CLI | projected-with-findings / rejected | 3 / 3 (mismatch) | observe / no graph | observe / no graph | not-available | 3 proposed / not-produced | FAIL |
| internship | API | projected-with-findings / rejected | 3 / 3 (mismatch) | observe / no graph | observe / no graph | not-available | 3 proposed / not-produced | FAIL |
| soares2024fair | CLI | projected-with-findings / rejected | 32 / 8 (mismatch) | observe / no graph | observe / no graph | not-available | 6 proposed / not-produced | FAIL |
| soares2024fair | API | projected-with-findings / rejected | 32 / 8 (mismatch) | observe / no graph | observe / no graph | not-available | 6 proposed / not-produced | FAIL |
| it-infrastructure | CLI | projected-with-findings / refused (exit 66) | 4 / none | conforms / no graph | consistent / no graph | no graph | 3 proposed / not run | FAIL |
| it-infrastructure | API | projected-with-findings / refused (HTTP 500) | 4 / none | conforms / no graph | consistent / no graph | no graph | 3 proposed / not run | FAIL |
| chartered-service | CLI | projected-with-findings / refused (exit 66) | 6 / none | violations / no graph | consistent / no graph | no graph | 6 proposed / not run | FAIL |
| chartered-service | API | projected-with-findings / refused (HTTP 500) | 6 / none | violations / no graph | consistent / no graph | no graph | 6 proposed / not run | FAIL |
| social-contract | CLI | projected-with-findings / refused (exit 66) | 6 / none | conforms / no graph | inconsistent / no graph | no graph | 3 proposed / not run | FAIL |
| social-contract | API | projected-with-findings / refused (HTTP 500) | 6 / none | conforms / no graph | inconsistent / no graph | no graph | 3 proposed / not run | FAIL |
<!-- table:end -->

## What failed and why

1. **Whole-model refusal instead of typed refusals.** it-infrastructure, chartered-service and social-contract use the catalog relation stereotype `Formal`. The engine does not give that relation a typed `OG-PROFILE-OUTSIDE` refusal. It refuses the whole document at admission: normalisation is `unsupported` because `Formal` is an `unknown-extension` (`diagnostics/normalize-*.json`). The CLI exits 66; the API returns HTTP 500. The expectation that each out-of-profile construct gets a typed refusal and the rest of the model stays intact is not met. The 500 should be a 4xx, as for other invalid input.
2. **Untyped attributes get no refusal.** The profile lists the allowed attribute type stereotypes (datatype and enumeration) and treats anything not listed as outside, so the freeze expects a typed refusal for each attribute with no type. The engine emits none. Missing refusals: bank-account2013 2, oliveira2026mortgage 1, internship 2, soares2024fair 24.
3. **Relation end with an unset aggregationKind (internship).** The engine flags 2 relation ends with an unset `aggregationKind` as outside. The freeze scanner read an unset value as `NONE`.
4. **Rejected under enforceRules:**
   - bank-account2013: `OG-UFO-KIND-SUPERTYPE` (the freeze predicted it would not fire), plus `OG-GUFO-DEPENDENT-END` and `OG-GUFO-IRI-COLLISION`;
   - internship: `OG-UFO-KIND-SUPERTYPE` and `OG-UFO-SORTAL-IDENTITY`;
   - guarino2018rea: `OG-UFO-SORTAL-IDENTITY`, a rule the freeze does not predict;
   - guarino2018rea and soares2024fair: `OG-GUFO-MISSING-NAME` and `OG-GUFO-IRI-COLLISION` errors, because the catalog models have unnamed or same-named elements.
   With status rejected there is no gUFO output, so SHACL and Pellet were not run on those models.
5. **The oracle stops on four models** (bank-account2013, internship, oliveira2026mortgage, soares2024fair: an untyped attribute or a structured datatype). The oracle comparison is a gap, not a pass.
6. **Cartridge linkage is not produced.** The engine has no surface that links a model to the GA cartridges. Every expected "proposed" link is reported as a gap.

oliveira2026mortgage is the only model that projected. Its engine graph conforms to gufoshapes and Pellet finds it consistent. It still fails on the missing untyped-attribute refusal and on the two gaps.

## Defaults taken, pending owner confirmation

- `created` is taken from `metadata.yaml` `issued`. An unset order reads as first-order and an unset isPowertype as false. Packages are not emitted.
- Instance files are empty; the catalog has no instance level.
- An untyped attribute gets a typed refusal, following the profile rule. This adds to the owner selection counts.
- Where the oracle stops, the fallback applies: refusals must match exactly, engine-graph SHACL and Pellet are observed only, and the oracle comparison is a gap.
- The five UFO rules the freeze does not predict are observed only.
- Linkage expectations are fixed-rule "proposed" or "absent". When the engine produces nothing, that is a gap.
- `baseIri` is set to the catalog namespace.
- The executable lock is scoped to HELD-OUT-1. The GA-1 pins and the GA-7 rights lock are unchanged.

## Contents and checks

- `inputs/`: the frozen cases, expectations and manifest, plus the executable lock.
- `outputs/run-1..3/`: the runner log, `results.v1.json`, `table.md` and the raw CLI and API reports for each attempt.
- `diagnostics/`: engine admission reports for the three refused models.
- `scripts/`: the converter and its tests, the freeze builder, the runner, the unit tests, the unchanged oracle, and `check_published.py`.
- To check: `python3 scripts/check_published.py` verifies `SHA256SUMS` and re-derives the table above from `outputs/run-3/results.v1.json`.

Nothing here has been reviewed by anyone outside the repositories.
