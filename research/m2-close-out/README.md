# Linux M2 close-out evidence

This page follows the [first Linux M2 evidence](../m2/). The earlier archive,
receipts, scripts and checksums remain at their original paths.

## Installed Linux lifecycle

The previous installer expected a cognitive capability envelope. A sealed
template instead has a top-level model-package manifest, which led to
`ONTOGRAPH_MALFORMED_FIXTURE`. A byte-preserving cognitive wrapper lacked the
required cognitive capabilities, and its digest covered a different envelope.
The supported typed path now validates and installs sealed model packages
with their original pins and normalized payloads. The existing cognitive
canon path remains available.

| Cartridge | Before pass / fail / blocked | After pass / fail / blocked |
| --- | ---: | ---: |
| `business-organisation` | 1 / 2 / 5 | 7 / 0 / 0 |
| `core-agents` | 1 / 2 / 4 | 7 / 0 / 0 |
| `core-location` | 1 / 2 / 5 | 7 / 0 / 0 |
| `core-qualities-measurement` | 1 / 2 / 5 | 7 / 0 / 0 |
| `core-resources-objects` | 1 / 2 / 5 | 7 / 0 / 0 |
| `core-roles-relators` | 1 / 2 / 5 | 7 / 0 / 0 |
| `core-time-events` | 1 / 2 / 4 | 7 / 0 / 0 |
| `ontouml-canon` | 6 / 0 / 0 | 7 / 0 / 0 |

The successor run counts validation or canon build, installation, inactive
readback, exact-pin activation, reopened exact-pin readback, substituted-pin
refusal and idempotent reinstall for every cartridge. The historical count
included the two unsuccessful install paths and their blocked follow-ups.
The separate trust and missing-dependency controls also passed.

The integrated source-tree replay at 23:51:52 AEDT matched all 56 cartridge
observations and three shared controls. It reused the observed proof archive
whose runtime source matches the integrated runtime bytes. The local release
build used optimization level zero for the installed proof.
The installed executable came from `011460359db9a57b5f83d7b2c165bc5d5a2a2263`, with
binary digest `sha256:b0b8bff82125d5e182c0e6412c54e7a928839e4feb687cf7e632f7ba2ffab559` and archive digest
`sha256:72d265eb8a941a8e1928c7342dff0a7ee1020b95b374c8265fe28b5a157d7961`.
The portable operations replace the single local run-directory prefix with
`$RUN`. The receipt retains the original-byte operation digest.
[Receipt](lifecycle/receipt.json) · [Native operation observations](lifecycle/portable-operations.json) ·
[Integrated replay receipt](lifecycle/replay-receipt.json) · [Replay observations](lifecycle/portable-replay-operations.json) ·
[Check script](scripts/check_ga_template_lifecycle.py) ·
[Install issue #3936](https://github.com/governance-foundation/ontograph/issues/3936) ·
[PR #3942](https://github.com/governance-foundation/ontograph/pull/3942) ·
[Signed merge](https://github.com/governance-foundation/ontograph/commit/4e3c89c8923bbd85a93aa5e22d6de5ff98223310)

## Pinned standards replay

On the same installer archive, the seven template closures and one bounded
canon witness passed 32 of 32 checks. Each row includes the native package
or projection check, pySHACL 0.40.2, Apache Jena 6.2.0 SHACL and pinned
Pellet 2.3.1 consistency. Both gUFO and gufoshapes use
`f4122544133544eb4c6c467ba316302ab20b754a`. This verifies the materialized
closures and the Batch 039 canon witness. Class-by-class satisfiability and
pilot populations remain separate claims. The portable receipt substitutes
`$RUN` and `$PINNED_TOOLS` for local path prefixes.
[Portable results](standards/portable-receipt.json) ·
[Original native receipt digest](standards/native-receipt-sha256.txt) ·
[Standards check](scripts/check_m2_cartridge_standards.py)

## Source, authoring and authority

- **Source dispositions.** The review matched all 44 served template files,
  seven sealed package digests and 236 retained research distributions. It
  also matched the official canon package and the historical authority register.
  The exact-package licence and distribution disposition remains open for the
  seven templates under CP0. The source audit does not grant additional rights.
  [Receipt](sources/ga-source-disposition-receipt.json) ·
  [Check script](scripts/check-ga-source-dispositions.py) ·
  [Product #2149](https://github.com/governance-foundation/ontograph/issues/2149#issuecomment-7698970340)
- **Deterministic authoring.** Two sealing runs passed all 14 package checks,
  and all 44 file paths matched the original source bytes. The executable was
  built from `3a545a329983db4540d13645888173e205bd5c1d` with SHA-256
  `33d49e9927fe9b750bc0b6b6c39c63ec84d5fd3ae293f4846c9b34dd93f42369`.
  CP1 remains open for reviewed production authoring inputs and capability maps.
  [Receipt](authoring/receipt.json) ·
  [Product #2150](https://github.com/governance-foundation/ontograph/issues/2150#issuecomment-7698930758)
- **Research #880.** Three existing rights-restricted corpus records lacked
  their source-body and authority-register joins. The repair records each
  artifact's identity and rights boundary and regenerates the coverage
  summary. The full validator went from seven errors to zero. All six
  installed GeneralizationSet fixture outputs still matched their exact
  earlier digests. The five formal defaults and fallbacks remain on record.
  [Before](authority/before.txt) · [After](authority/after.txt) ·
  [Fixture observations](authority/linux-fixture-observations.json) ·
  [Replay script](scripts/check-linux-fixtures.py) ·
  [Closed research #880](https://github.com/governance-foundation/ontograph-research/issues/880) ·
  [Signed merge](https://github.com/governance-foundation/ontograph-research/commit/05ea0c2cc82771c32f4264586c8a7f006827ac61)

The [Post-GA programme issue](https://github.com/governance-foundation/ontograph/issues/3938)
tracks the wider historical portfolio, the remaining non-GA pilot families,
Windows qualification, connected upgrade and removal, and broader catalog
deployment and experience. Its disposition is **default taken, pending owner
confirmation**. The [GA-7 issue](https://github.com/governance-foundation/ontograph/issues/2148)
tracks the Linux qualification of the official canon and the seven fixed
catalogue packages.
