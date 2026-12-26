# HELD-OUT-1: eight unseen catalog models through OntoGraph (#3813)

**Result: not met.** run-5, on the binary relocked after the engine fixes ontograph#4019 and #4020, passes **1 of 8** models (it-infrastructure) on both surfaces, the same as run-4. The two fixes removed the `OG-GUFO-DEPENDENT-END` refusals in bank-account2013 and the `OG-GUFO-DERIVATION` refusal in social-contract, but the seven other models are still rejected or have a gap. The CLI and the loopback API agree on every case in every attempt. run-3 (0 of 8) is the first failure and stays below unchanged, as do the two runner failures and run-4. Strict cartridge linkage passes on all 8 models in run-4 and run-5.

## Bindings

- Owner selection: [#3813 comment 7740385797](https://github.com/governance-foundation/ontograph/issues/3813#issuecomment-7740385797).
- Catalog: [OntoUML/ontouml-models](https://github.com/OntoUML/ontouml-models) at `5a11a84e2fcd2b45c87e7b77bd68ec6cd256b8da`. Every model is CC BY 4.0; titles and contributors are in `inputs/freeze/manifest.v1.json`.
- Freeze: ontograph develop merge `6c70abb92` (#4009), freezeDigest `sha256:d280c3e7c420a626f3bbebef2cca1a56a541916271b4412fba0b882aff06a614`. A copy is in `inputs/freeze/`. The owner freeze line was posted on #3813 after run-3: [comment 7806552579](https://github.com/governance-foundation/ontograph/issues/3813#issuecomment-7806552579) (2026-12-17, about 23:53 AEDT). The freeze itself did not change.
- Converter: `scripts/convert_ontouml_catalog.py` (#4006, merge `3e836143f`).
- Engine: source `91eae8cc695ad4e990cd5655ff7e8b08ca4ce1d2` (develop after #4007), optimised release, binary `sha256:8c6369bb229aa8579a6a373ea7e74f3b8e43e86887a7ae3d73773dfe2c4ea4e0`, archive `ontograph-2026.12.17-91eae8c-x86_64-linux.tar.gz` `sha256:9bf87e53331d6a751cef6113b46c15997b857ac01ef08de893e8f906cd54ed01` (#4008, `inputs/executable-lock.v1.json`).
- Engine for run-4: source `a3a3746fb76da2641b9f473615f7a72c7354c78c` (develop after #4013, #4014, #4015, #4016 and #4017), optimised release, binary `sha256:b6831ca55bc4035c4238b091772adb5a244dfb2a88052cc40aaf4a1d87b9dfab`, archive `ontograph-2026.12.18-a3a3746-x86_64-linux.tar.gz` `sha256:3fec66e2f32a4f2344cc7e49994ffc3e6ba2b7883f30adf2b0d8f76345dbfd82` (#4018, merge `8b9f9e227`, `inputs/executable-lock.v2.json`). The engine line above applies to run-1 to run-3.
- Engine for run-5: source `dd2d9e4e68c0c1cae6156d3c1a3ccde0f206cad0` (develop after #4019 and #4020), optimised release, binary `sha256:8d23190590c4ebb6af15208a86eb0d963e410c44d41ce018796ea68331720c98`, archive `ontograph-2026.12.18-dd2d9e4-x86_64-linux.tar.gz` `sha256:68466fe64ffa523f90f940d094722fb8aada338422d0036fa63939371c5c8759` (#4022, merge `2f57adfa3`, `inputs/executable-lock.v3.json`).
- Surfaces: the CLI `ontograph --json ontouml-gufo-project` and the loopback API `POST /ontouml/gufo/project` (`ontograph serve --bind 127.0.0.1`).
- Request options: `profileRef ontograph.gufo.ontouml-examples.v1`, `iriPolicy name`, `enforceRules true`, `constructProfile NINE-1`, and `baseIri` set to the catalog namespace.
- Tools: gUFO and gufoshapes `f412254`, pySHACL 0.40.2 with rdflib 7.6.0, and Pellet via owlready2 0.51 on Java 25.

## Run attempts (all kept)

| Attempt | Runner | Outcome |
| --- | --- | --- |
| run-1, 22:06 AEDT | `6c70abb92` | Stopped in the runner's binding check: the runner rejected the empty frozen `oracle.ttl` even though its digest matched. No engine call was made. Fixed in #4010. |
| run-2, 22:08 AEDT | `24858292` | Every case on both surfaces was refused: "base IRI must be an absolute http(s) IRI ending in # or /". The converted models have no namespace. Fixed in #4012: the runner now passes the frozen catalog namespace as `baseIri`. |
| run-3, 22:09 AEDT | `db97fc9f6` | First failure: 0 of 8. Kept below as published. |
| run-4, 2026-12-18 01:42 AEDT | `d66919e46` (runner file unchanged since `db97fc9f6`) | 1 of 8 on the relocked binary (lock v2). See "Per-model result (run-4)". |
| run-5, 2026-12-18 02:29 AEDT | `2f57adfa3` (runner file unchanged since `db97fc9f6`) | 1 of 8 on the relocked binary (lock v3). See "Per-model result (run-5)". |

Times are AEDT (UTC+11); run-1 to run-3 were on 2026-12-17. No frozen file was changed between attempts.

## Per-model result (run-5)

Same columns as run-4. Per-case details are in `outputs/run-5/results.v1.json`.

<!-- table:run-5:begin -->
| Model | Surface | Status exp / obs | Refusals exp / obs | SHACL exp / obs | Pellet exp / obs | Oracle | Linkage exp / obs | In-profile |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| bank-account2013 | CLI | projected-with-findings / rejected | 2 / 2 | observe / no graph | observe / no graph | not-available | 3 proposed / produced | FAIL |
| bank-account2013 | API | projected-with-findings / rejected | 2 / 2 | observe / no graph | observe / no graph | not-available | 3 proposed / produced | FAIL |
| oliveira2026mortgage | CLI | projected-with-findings / projected-with-findings | 2 / 2 | observe / conforms | observe / consistent | not-available | 6 proposed / produced | pass |
| oliveira2026mortgage | API | projected-with-findings / projected-with-findings | 2 / 2 | observe / conforms | observe / consistent | not-available | 6 proposed / produced | pass |
| guarino2018rea | CLI | projected-with-findings / rejected | 4 / 4 | violations / no graph | consistent / no graph | not-available | 7 proposed / produced | FAIL |
| guarino2018rea | API | projected-with-findings / rejected | 4 / 4 | violations / no graph | consistent / no graph | not-available | 7 proposed / produced | FAIL |
| internship | CLI | projected-with-findings / rejected | 3 / 3 | observe / no graph | observe / no graph | not-available | 3 proposed / produced | FAIL |
| internship | API | projected-with-findings / rejected | 3 / 3 | observe / no graph | observe / no graph | not-available | 3 proposed / produced | FAIL |
| soares2024fair | CLI | projected-with-findings / rejected | 32 / 32 | observe / no graph | observe / no graph | not-available | 6 proposed / produced | FAIL |
| soares2024fair | API | projected-with-findings / rejected | 32 / 32 | observe / no graph | observe / no graph | not-available | 6 proposed / produced | FAIL |
| it-infrastructure | CLI | projected-with-findings / projected-with-findings | 4 / 4 | conforms / conforms | consistent / consistent | compared | 3 proposed / produced | pass |
| it-infrastructure | API | projected-with-findings / projected-with-findings | 4 / 4 | conforms / conforms | consistent / consistent | compared | 3 proposed / produced | pass |
| chartered-service | CLI | projected-with-findings / rejected | 6 / 6 | violations / no graph | consistent / no graph | not-available | 6 proposed / produced | FAIL |
| chartered-service | API | projected-with-findings / rejected | 6 / 6 | violations / no graph | consistent / no graph | not-available | 6 proposed / produced | FAIL |
| social-contract | CLI | projected-with-findings / rejected | 6 / 6 | conforms / no graph | inconsistent / no graph | not-available | 3 proposed / produced | FAIL |
| social-contract | API | projected-with-findings / rejected | 6 / 6 | conforms / no graph | inconsistent / no graph | not-available | 3 proposed / produced | FAIL |
<!-- table:run-5:end -->

### Strict cartridge linkage (run-5)

Same check as for run-4. Output: `outputs/run-5/linkage-strict.v1.json`.

<!-- linkage:run-5:begin -->
| Model | Expected proposed | CLI | API |
| --- | --- | --- | --- |
| bank-account2013 | 3 | exact | exact |
| oliveira2026mortgage | 6 | exact | exact |
| guarino2018rea | 7 | exact | exact |
| internship | 3 | exact | exact |
| soares2024fair | 6 | exact | exact |
| it-infrastructure | 3 | exact | exact |
| chartered-service | 6 | exact | exact |
| social-contract | 3 | exact | exact |

Strict linkage: 8 of 8 models pass on both surfaces.
<!-- linkage:run-5:end -->

### What changed from run-4 and what still fails

- Fixed by engine changes, each under its own issue, with no frozen file changed: a mediation between two relators now takes one relator as the dependent end instead of refusing the relation (#4019), and the ends of a derivation are read by type (material relation and truthmaker class), not by position (#4020). This removed `OG-GUFO-DEPENDENT-END` (2) in bank-account2013 and `OG-GUFO-DERIVATION` (1) in social-contract.
- Still failing, rejected under enforceRules where the freeze expects projected-with-findings: bank-account2013 (`OG-UFO-KIND-SUPERTYPE` 6, `OG-GUFO-IRI-COLLISION` 4), internship (`OG-UFO-KIND-SUPERTYPE` 4, `OG-UFO-SORTAL-IDENTITY` 1), guarino2018rea (`OG-GUFO-IRI-COLLISION` 3, `OG-GUFO-MISSING-NAME` 2, `OG-UFO-SORTAL-IDENTITY` 2), soares2024fair (`OG-GUFO-IRI-COLLISION` 5, `OG-GUFO-MISSING-NAME` 5), chartered-service (`OG-UFO-SORTAL-IDENTITY` 4, `OG-GUFO-IRI-COLLISION` 1) and social-contract (`OG-GUFO-IRI-COLLISION` 1). oliveira2026mortgage is in-profile but fails on the oracle gap.
- Two decisions are still open and were not changed for run-5: whether `OG-GUFO-MISSING-NAME` and `OG-GUFO-IRI-COLLISION` stay blocking under `iriPolicy name`, and whether «event» and «situation» count as identity providers for `OG-UFO-SORTAL-IDENTITY`. Both stay as they were (default taken, pending owner confirmation).

## Per-model result (run-4)

Same columns as run-3 below. "In-profile" is the runner's in-profile verdict; a case passes overall only when it also has no gap, so oliveira2026mortgage is in-profile but fails on the oracle gap. Per-case details are in `outputs/run-4/results.v1.json`.

<!-- table:run-4:begin -->
| Model | Surface | Status exp / obs | Refusals exp / obs | SHACL exp / obs | Pellet exp / obs | Oracle | Linkage exp / obs | In-profile |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| bank-account2013 | CLI | projected-with-findings / rejected | 2 / 2 | observe / no graph | observe / no graph | not-available | 3 proposed / produced | FAIL |
| bank-account2013 | API | projected-with-findings / rejected | 2 / 2 | observe / no graph | observe / no graph | not-available | 3 proposed / produced | FAIL |
| oliveira2026mortgage | CLI | projected-with-findings / projected-with-findings | 2 / 2 | observe / conforms | observe / consistent | not-available | 6 proposed / produced | pass |
| oliveira2026mortgage | API | projected-with-findings / projected-with-findings | 2 / 2 | observe / conforms | observe / consistent | not-available | 6 proposed / produced | pass |
| guarino2018rea | CLI | projected-with-findings / rejected | 4 / 4 | violations / no graph | consistent / no graph | not-available | 7 proposed / produced | FAIL |
| guarino2018rea | API | projected-with-findings / rejected | 4 / 4 | violations / no graph | consistent / no graph | not-available | 7 proposed / produced | FAIL |
| internship | CLI | projected-with-findings / rejected | 3 / 3 | observe / no graph | observe / no graph | not-available | 3 proposed / produced | FAIL |
| internship | API | projected-with-findings / rejected | 3 / 3 | observe / no graph | observe / no graph | not-available | 3 proposed / produced | FAIL |
| soares2024fair | CLI | projected-with-findings / rejected | 32 / 32 | observe / no graph | observe / no graph | not-available | 6 proposed / produced | FAIL |
| soares2024fair | API | projected-with-findings / rejected | 32 / 32 | observe / no graph | observe / no graph | not-available | 6 proposed / produced | FAIL |
| it-infrastructure | CLI | projected-with-findings / projected-with-findings | 4 / 4 | conforms / conforms | consistent / consistent | compared | 3 proposed / produced | pass |
| it-infrastructure | API | projected-with-findings / projected-with-findings | 4 / 4 | conforms / conforms | consistent / consistent | compared | 3 proposed / produced | pass |
| chartered-service | CLI | projected-with-findings / rejected | 6 / 6 | violations / no graph | consistent / no graph | not-available | 6 proposed / produced | FAIL |
| chartered-service | API | projected-with-findings / rejected | 6 / 6 | violations / no graph | consistent / no graph | not-available | 6 proposed / produced | FAIL |
| social-contract | CLI | projected-with-findings / rejected | 6 / 6 | conforms / no graph | inconsistent / no graph | not-available | 3 proposed / produced | FAIL |
| social-contract | API | projected-with-findings / rejected | 6 / 6 | conforms / no graph | inconsistent / no graph | not-available | 3 proposed / produced | FAIL |
<!-- table:run-4:end -->

### Strict cartridge linkage (run-4)

The frozen runner only records whether the engine produced a linkage surface. `scripts/check_held_out_1_linkage_strict.py` compares, per model, surface and cartridge, the state and the matched model element ids and cartridge term ids against the frozen expectations; a missing surface or entry fails. Output: `outputs/run-4/linkage-strict.v1.json`.

<!-- linkage:run-4:begin -->
| Model | Expected proposed | CLI | API |
| --- | --- | --- | --- |
| bank-account2013 | 3 | exact | exact |
| oliveira2026mortgage | 6 | exact | exact |
| guarino2018rea | 7 | exact | exact |
| internship | 3 | exact | exact |
| soares2024fair | 6 | exact | exact |
| it-infrastructure | 3 | exact | exact |
| chartered-service | 6 | exact | exact |
| social-contract | 3 | exact | exact |

Strict linkage: 8 of 8 models pass on both surfaces.
<!-- linkage:run-4:end -->

### What changed from run-3 and what still fails

- Fixed by engine changes, each under its own issue, with no frozen file changed: per-relation refusal for an unknown relation stereotype (#4013), typed refusal for untyped attributes (#4014), 4xx instead of HTTP 500 for admission errors (#4015), a null `aggregationKind` read as NONE in the profile check as the schema 1.0.2 normaliser already did (#4016), and fixed-rule proposed cartridge links (#4017). Refusals now match the freeze on all 8 models and no model is refused whole.
- Still failing, rejected under enforceRules where the freeze expects projected-with-findings: bank-account2013 (`OG-UFO-KIND-SUPERTYPE` 6, `OG-GUFO-IRI-COLLISION` 4, `OG-GUFO-DEPENDENT-END` 2), internship (`OG-UFO-KIND-SUPERTYPE` 4, `OG-UFO-SORTAL-IDENTITY` 1), guarino2018rea (`OG-GUFO-IRI-COLLISION` 3, `OG-GUFO-MISSING-NAME` 2, `OG-UFO-SORTAL-IDENTITY` 2), soares2024fair (`OG-GUFO-IRI-COLLISION` 5, `OG-GUFO-MISSING-NAME` 5), chartered-service (`OG-UFO-SORTAL-IDENTITY` 4, `OG-GUFO-IRI-COLLISION` 1) and social-contract (`OG-GUFO-DERIVATION` 1, `OG-GUFO-IRI-COLLISION` 1). Root-cause analysis is tracked on #3813.
- oliveira2026mortgage projects, and its engine graph conforms to gufoshapes and is Pellet-consistent, but the reference oracle stops on it, so the oracle comparison remains a gap.

## Per-model result (run-3, first failure)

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

## What failed in run-3 and why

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

- `inputs/`: the frozen cases, expectations and manifest, plus the executable locks (v1 for run-1 to run-3, v2 for run-4, v3 for run-5).
- `outputs/run-1..5/`: the runner log, `results.v1.json`, `table.md` and the raw CLI and API reports for each attempt.
- `diagnostics/`: engine admission reports for the three refused models.
- `scripts/`: the converter and its tests, the freeze builder, the runner, the unit tests, the unchanged oracle, `check_held_out_1_linkage_strict.py`, and `check_published.py`.
- To check: `python3 scripts/check_published.py` verifies `SHA256SUMS`, re-derives the run-3, run-4 and run-5 tables from their `results.v1.json`, and re-runs the strict linkage check on `outputs/run-4` and `outputs/run-5`.

Nothing here has been reviewed by anyone outside the repositories.
