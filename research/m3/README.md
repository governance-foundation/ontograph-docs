# M3 installed CLI and loopback API evidence

The Linux x86-64 candidate was built with the standard optimized release profile from product source commit `67717d8113065eae231ac532a039a89005a2e121`. Its executable digest is `sha256:38c25f00fba19c23fc59ccc8d68933c3d05c7c9b8971d81e226fba482342c4b4`. It differed from the earlier nonoptimized executable. The executable was pinned before packaging and the complete archive was frozen before acceptance runs. [Refreeze issue #3945](https://github.com/governance-foundation/ontograph/issues/3945) · [Refreeze PR #3949](https://github.com/governance-foundation/ontograph/pull/3949)

The [optimized lock](build/pins-optimized.json) binds the archive, release manifest, canon recipe and eight unchanged inputs. The [original lock](build/pins-original.json) preserves the M2 digests. The [fixture](fixture/), [six-answer oracle](fixture/expected-answers.json) and adjacent data are the exact frozen inputs. The canon cartridge remains at version `0.36.0` with content digest `sha256:70bf44c201c79a5dcf071f93ea797a88c8677a836a282ebe32d7d5b2b7cc4bb9`.

## Installed results

- **GA-1 and the evidence-to-answer journey failed the exit.** Both surfaces matched zero of six governed oracle answers and recorded all six as unknown. The exact earlier query returned both appointments, and the later query returned only `appointment:two` with the frozen instance digest and pointer `/relators/1`. Source-only custody retained the original register and challenge. Neither Brain run produced the question needed to admit the clarification, so recalculation, validated ChangeSet, approval and promotion remained blocked. [Journey observations and original output receipts](journey/README.md)
- **GA-2 passed seven refusal families.** Six were exercised on both surfaces, and the schema API refused explicit promotion of an existing proposal without validation. The exact challenged alignment remains a typed traversal gap. The rejected link and unsafe legacy acceptance controls retained their dispositions and did not become canon. [GA-2 control details](controls/README.md#ga-2-refusal-controls)
- **GA-5 recorded eight passes and four typed gaps.** Standalone API installation, CLI OWL omission reporting, the embedded vocabulary pin and full operation parity are outstanding. The separate file-import API passed the supported and unsupported readback controls in #2791. [All 12 product-promise items](controls/README.md#ga-5-product-promise)
- **Shared execution remains a typed gap.** The installed loopback jobs and events reads succeeded. The composed submission, retry and retained-output lineage contract was unavailable through an installed common interface. [Scoped observations](journey/README.md#shared-execution)
- **GA-10 remains a typed gap.** The baseline interval results matched, but all three named viewpoint selectors were rejected on both surfaces. **GA-11 remains a typed gap.** Both surfaces returned the authored connection as proposed and unconfirmed when queried with opt-in. The inferred origin, reason and gap fields and the required validator were unavailable. [Proposed coverage](proposed/README.md)
- **S05 passed with the exact Linux toolchain in a private namespace.** The stock host failed before native compilation because two updated library hashes differed. With all nine frozen host files matching, the CLI and API agreed and all eight generated HTTP probes passed. Empty input returned 204 for the base permit and 400 with `reference_required` for the required permit. [Stock failure and pinned replay](proposed/README.md#s05--stock-linux-host-failure)
- **Seven exact sealed catalogue graphs passed supplemental standards verification.** Each passed the native catalogue check, pySHACL 0.40.2, Jena 6.2.0 and Pellet 2.3.1 using gUFO and gufoshapes at `f4122544133544eb4c6c467ba316302ab20b754a`. The run produced 28 passes and zero failures. GA-5 item 10 concerns a different projection path. [Catalogue receipt](standards/receipt.json) · [Native receipt digest and path labels](standards/custody.json)

## Delivery records

| Check | Issue | PR | Signed merge |
| --- | --- | --- | --- |
| Optimized archive freeze | [#3945](https://github.com/governance-foundation/ontograph/issues/3945) | [#3949](https://github.com/governance-foundation/ontograph/pull/3949) | [b3ff720b](https://github.com/governance-foundation/ontograph/commit/b3ff720b5514ab2e6b6e9646b5522e5b1007c978) |
| GA-1 and shared execution | [#3946](https://github.com/governance-foundation/ontograph/issues/3946) | [#3952](https://github.com/governance-foundation/ontograph/pull/3952) | [22a21277](https://github.com/governance-foundation/ontograph/commit/22a212776dc9fad099ef71c5f0a40e216d2ebd60) |
| GA-2 and GA-5 | [#3947](https://github.com/governance-foundation/ontograph/issues/3947) | [#3951](https://github.com/governance-foundation/ontograph/pull/3951) | [b8d0662d](https://github.com/governance-foundation/ontograph/commit/b8d0662d02b325752e5fd15b66e6acfe64c3db8a) |
| GA-10, GA-11 and S05 | [#3948](https://github.com/governance-foundation/ontograph/issues/3948) | [#3950](https://github.com/governance-foundation/ontograph/pull/3950) | [d0240b7e](https://github.com/governance-foundation/ontograph/commit/d0240b7ed92320a7cb071cba19b121ef8122aca4) |

The recorded status is **default taken, pending owner confirmation** for the source-bundle custody fallback, resolved API activation scope, unknown governed answers, exact toolchain replay, exclusion of operations that select a different embedded vocabulary, and evidence-only fallbacks for the proposed claims.

## Reproduction

Use the product checkout and an independently obtained installed Linux archive matching the [optimized lock](build/pins-optimized.json). The publication contains inputs, outputs, scripts and digests. The prerequisite product checkout supplies the native check dependencies. Run the [journey](journey/README.md), [controls](controls/README.md) and [proposed coverage](proposed/README.md) checks with the pinned inputs. The repository stores the compiled-binary and archive digests.

The [raw GA-2 and GA-5 operations archive](controls/raw-operations.tar.gz) replaces the local runtime root with `<evidence-runtime>`. The [custody mapping](controls/raw-operations-custody.json) binds the original and published archives and every member. The build and catalogue receipt copies similarly use local path labels and record original hashes. S05 retains the frozen inputs and per-output source and raw digests. The two GA-1 output bundles are exact copies of the portable native receipts.

From this directory, run:

```sh
python3 -B scripts/check_m3_results.py
python3 -B scripts/check_m3_publication.py
python3 -B scripts/check_m3_publication.py --served https://governance-foundation.github.io/ontograph-docs/research/m3/
```

All observation times use AEDT. Source event timestamps retain their original offsets.
