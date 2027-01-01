# Installed Linux M3 fix pass

The [original M3 run](../m3/) preserves the first installed failures, including the six unknown GA-1 answers per surface and the [stock S05 refusal](../m3/proposed/s05-stock-host.json). The fixture, its eight inputs, and the [six-answer oracle](../m3/fixture/expected-answers.json) retain their original hashes.

The final optimized Linux replay passed using source `063f5363ce9a92c7623baa0e4d1eb523507aad9c` and executable `sha256:530f3753aa4aeb03b5051b4848218ef0347a391842aa01bd3661c672210152ab`. The executable was pinned before packaging. The [archive lock](build/pins-optimized.json) binds the executable, manifest, canon recipe and six packaged standards and toolchain assets. [#3971](https://github.com/governance-foundation/ontograph/issues/3971) · [Pin PR](https://github.com/governance-foundation/ontograph/pull/3976) · [Signed pin merge](https://github.com/governance-foundation/ontograph/commit/bdf21a0829c324138c714072cf7a127858a6a0ef)

- GA-1 matched 6/6 on the CLI and 6/6 on the loopback API. Both read the exact reopened results in 2/2 workspaces. The independently authored histories carry their own durable identifiers.
- GA-2 passed 9/9 control families, 8 on both surfaces. GA-5 passed 12/12 items and recorded 38 matching comparisons.
- GA-10 returned three source-traced viewpoints over one shared workspace. The GA-11 validator accepted 32 marked records and refused ten negative cases on both surfaces.
- Stock S05 and linked shared execution each passed eight HTTP probes.
- Pinned catalogue standards recorded 28 passes and 0 failing or unexecuted checks.

### GA-1 oracle

| Frozen question | Original CLI / API | Final CLI / API | Observed answer |
| --- | --- | --- | --- |
| Why is it believed? | Unknown / unknown | Match / Match | The instances at `/relators/1` and the registrar clarification on line 3 support the appointment end at 00:00 AEDT on 1 March 2024. |
| What challenges it? | Unknown / unknown | Match / Match | Line 3 of the challenge records 22:45 AEDT on 29 February 2024. The clarification assigns that time to room access and the original challenge remains in lineage. |
| Which ChangeSet proposes it? | Unknown / unknown | Match / Match | Each run has one `appointmentEffectiveEnd` create ChangeSet in `package:ga-1-appointment`. Its Proposal cites the genesis base and preview leaves current unchanged. |
| Which validations were required? | Unknown / unknown | Match / Match | Source and artifact integrity, evidence and locator resolution, typed appointment and interval, and ChangeSet base and lineage all passed. |
| Who reviewed and decided? | Unknown / unknown | Match / Match | `actor:ga-1-reviewer` reviewed the exact Proposal and validations. `actor:ga-1-decider` approved it and cited that Review. |
| Which Promotion made it canonical? | Unknown / unknown | Match / Match | `actor:ga-1-promoter` explicitly promoted the approved ChangeSet. Durable reopen returned the current Version with the accepted assertion and challenge lineage. |

[Final journey](journey/receipt.json) · [Earlier run](journey/before.json.gz) · [Early custody failure audit](journey/legacy-custody-audit.json)

### GA-2 refusal controls

| Control | Original | Final | Surfaces |
| --- | --- | --- | --- |
| Substituted cartridge digest | Pass | Pass | CLI, loopback API |
| Missing active dependency | Pass | Pass | CLI, loopback API |
| Rejected bridge traversal | Pass | Pass | CLI, loopback API |
| Unsafe legacy acceptance remains unconfirmed | Pass | Pass | CLI, loopback API |
| Exact challenged alignment, default and opt-in | Typed gap | Pass | CLI, loopback API |
| Proposal relying on unexecuted validation | Pass | Pass | CLI, loopback API |
| Missing promotion target | Pass | Pass | CLI, loopback API |
| Existing schema proposal without validation | Pass | Pass | loopback API |
| Approved candidate with absent required validation rule | Gap in two-surface proof | Pass | CLI and loopback API |

[Control receipt](controls/receipt.json) · [Active traversal](controls/active-traversal.json) · [Original controls](../m3/controls/README.md)

### GA-5 installed promise

| Item | Original | Final |
| --- | --- | --- |
| 1. Install and verify the packaged product | Pass | Pass |
| 2. Create or reopen a durable workspace | Pass | Pass |
| 3. Validate, install, activate, version and inspect official OntoUML canon | Typed gap | Pass |
| 4. Inspect canon concepts, authority, scope, constraints, patterns and limits | Pass | Pass |
| 5. Import an OntoUML model as a source-local artifact | Pass | Pass |
| 6. Validate a model using adopted canon rules | Pass | Pass |
| 7. Query and explain results with lineage | Pass | Pass |
| 8. See gaps, unsupported or ambiguous constructs and caveats | Typed gap | Pass |
| 9. Receive non-assertive suggestions or review questions | Pass | Pass |
| 10. Transform or export supported artifacts with explicit loss and limits | Typed gap | Pass |
| 11. Use equivalent versioned CLI and loopback API operations | Typed gap | Pass |
| 12. Reproduce a bounded result with the exact product, canon and coverage versions | Pass | Pass |

[Final promise](controls/receipt.json) · [Raw operations](controls/operations.tar.gz) · [Original promise](../m3/controls/README.md)

### Perspectives, marking and regeneration

- The conceptual view returned `class:researcher`. The organisational view returned `membership:one` and `membership:two`. The OWL/gUFO view returned all three as proposed projections. Every observed result carried exact source lineage, and out-of-scope records returned unknown. [Viewpoint receipt](perspectives/receipt.json)
- The validator checked specialization answers, dependency selections, association candidates, temporal and live Brain questions, model-aware questions, and canon guidance and active-model review actions and questions. The standalone refinement-question preview remains outside installed M3. [Validator receipt](inferred/receipt.json)
- The linked S05 proof reopens the exact current Version after recovery. Both transports preserve the retry and retained artifact lineage. The fixture-level proof leaves autonomous S04 extraction and the general mixed-class scheduler open. [Stock S05](s05/stock.json) · [Linked S05](s05/linked.json) · [First linked checker failure](first-pass/linked-s05-checker-correction.json) · [Original stock failure](../m3/proposed/s05-stock-host.json)
- Seven pinned catalogue graphs ran native and external standards checks with pySHACL 0.40.2, Jena 6.2.0 and Pellet 2.3.1. [Standards receipt](standards/receipt.json)

## Root causes and delivery

| Work | Cause and repair | Issue, PR and signed merge |
| --- | --- | --- |
| GA-1 governed journey | The installed path had no source-linked typed question for the conflicting appointment end. The shared temporal owner now discovers that conflict, pins the clarification to that question and exact source bytes, and carries the ChangeSet through validation, Review, Decision, and explicit Promotion. The reopened lineage includes the ChangeSet-targeted validation and the original challenge. | [#3960](https://github.com/governance-foundation/ontograph/issues/3960) · [#3969](https://github.com/governance-foundation/ontograph/pull/3969) · [13dfba78](https://github.com/governance-foundation/ontograph/commit/13dfba78c5946459ba6937fee999290f9c1af4a6) |
| GA-5 vocabulary | The projection used an older gUFO digest and the composition path embedded a historical vocabulary copy. Both now use the same f412254 gUFO and gufoshapes inputs. Compile-time byte assertions and archive checks refuse a substituted copy. | [#3956](https://github.com/governance-foundation/ontograph/issues/3956) · [#3962](https://github.com/governance-foundation/ontograph/pull/3962) · [f80ce24e](https://github.com/governance-foundation/ontograph/commit/f80ce24e00c9f63c879f6553637aeef74cd47ff0) |
| GA-5 transport parity | Standalone API install did not write the shared registry. The CLI bridge did not expose constructs omitted by OWL import. The API now persists through the registry owner and both transports use the same bounded OWL omission scanner. | [#3959](https://github.com/governance-foundation/ontograph/issues/3959) · [#3963](https://github.com/governance-foundation/ontograph/pull/3963) · [d6be1c5a](https://github.com/governance-foundation/ontograph/commit/d6be1c5aa199b60d89e72db6ce8102e62330cf67) |
| GA-2 challenged alignment | A cartridge declaration could express accepted and rejected dispositions. It now also exposes a challenged disposition. Exact challenges now retain their evidence and withhold the edge in both default and opt-in traversal, including lower-layer fallbacks. | [#3955](https://github.com/governance-foundation/ontograph/issues/3955) · [#3965](https://github.com/governance-foundation/ontograph/pull/3965) · [fdc4fa18](https://github.com/governance-foundation/ontograph/commit/fdc4fa185e364c0b8f9bb4fb16f6a6c63b3bf82d) |
| GA-10 perspectives | The three views existed as retained source but neither surface resolved a selector over the shared workspace. A common read-only query now resolves the pinned view and its lineage. | [#3900](https://github.com/governance-foundation/ontograph/issues/3900) · [#3964](https://github.com/governance-foundation/ontograph/pull/3964) · [44147635](https://github.com/governance-foundation/ontograph/commit/441476359ace622b287ec3659775a212700d6150) |
| GA-11 derived marking | Scoped derived objects lacked an origin, reason and gap contract with installed validation. The producers attach those fields and the validator rejects missing or invalid marks through both surfaces. | [#3901](https://github.com/governance-foundation/ontograph/issues/3901) · [#3966](https://github.com/governance-foundation/ontograph/pull/3966) · [1350d1a0](https://github.com/governance-foundation/ontograph/commit/1350d1a05a448a209685a9e4c7b36384774fdd8a) |
| S05 installed toolchain | Two stock system libraries had newer bytes than the S05 pin. Linux release packaging now carries the exact Node, TypeScript and two libraries. The product verifies the private toolchain before use and keeps explicit exact resolution available. | [#3954](https://github.com/governance-foundation/ontograph/issues/3954) · [#3967](https://github.com/governance-foundation/ontograph/pull/3967) · [d46d8bf8](https://github.com/governance-foundation/ontograph/commit/d46d8bf8b0431cae5f264cff5b4dde0f2405d0fa) |
| Shared execution | The S05 submission, retry and retained output did not bind to a real governed predecessor. They now bind the exact retained Promotion receipt, accepted assertion and current Version of that same workspace, and refuse a substituted predecessor pin. | [#3957](https://github.com/governance-foundation/ontograph/issues/3957) · [#3968](https://github.com/governance-foundation/ontograph/pull/3968) · [1a666a51](https://github.com/governance-foundation/ontograph/commit/1a666a5139e7fd231e61a8a8ad4b3d723c7e8141) |
| Console custody measurement | Read-only size verification against the original carrier and its tracked inventory. | [#3958](https://github.com/governance-foundation/ontograph/issues/3958) · [#3961](https://github.com/governance-foundation/ontograph/pull/3961) · [f5bc1be3](https://github.com/governance-foundation/ontograph/commit/f5bc1be3b3da205537ad39fb21060a84e1f6e6ff) |


The first fix-pass archive recorded the initial perspective custody error, successful scope replay, and native linked-regeneration results before its negative-control checker failed. The perspective runner now supplies the required repository and revision pair, and its loopback endpoint reports a typed HTTP 422 for invalid selectors. The linked checker now verifies Denied at HTTP 404 and Stale at HTTP 409, with matching response bodies and no new receipt. The final run includes the added missing-validation Promotion check on both surfaces. [First fix-pass pin #3972](https://github.com/governance-foundation/ontograph/pull/3972) · [Perspective follow-up #3974](https://github.com/governance-foundation/ontograph/pull/3974) · [S05 checker #3975](https://github.com/governance-foundation/ontograph/pull/3975) · [Promotion control #3970](https://github.com/governance-foundation/ontograph/pull/3970) · [Live producer marking #3973](https://github.com/governance-foundation/ontograph/pull/3973)

## Defaults

**Default taken, pending owner confirmation.** Use an explicitly promoted, successfully validated path for canon. Withhold an exact challenged alignment while carrying its evidence. Keep an unknown result when source, validation or authority is missing. Preserve the original oracle and recorded stock failure. Prefer the exact bundled S05 toolchain and retain separately resolved, byte-verified tools for an explicit replay. Bind composed S05 to the reopened exact Promotion and keep the standalone pinned path available.

## Console carrier measurement

The existing source custody tar is **2,221,762,560 bytes**, which is **74,278,912 bytes** over the 2,147,483,648-byte limit. The [size breakdown and check](console-carrier/README.md) bind the counts to the original tar, tracked manifest, source and executable. M4 first needs an agreed tracked-source custody boundary, or split carriers with a manifest that verifies complete reassembly, before a live-receipt acceptance run.

## Replay

From a clean checkout at the source commit in the [archive lock](build/pins-optimized.json), use the installed Linux archive whose SHA-256 matches that lock. For the governed journey, controls, perspectives and inferred marking, provide the signed integration commit of the archive lock as `--pin-commit` and use an empty output directory outside the checkout. For stock S05, pass the unchanged packaged archive summary and a private output under the source checkout’s `.tmp`. The linked S05 replay consumes the same-run GA-1 receipt and retained CLI workspace. The standards check uses pySHACL 0.40.2, Jena 6.2.0 and Pellet 2.3.1, with gUFO and gufoshapes at f412254.

[Journey check](scripts/check_m3_governed_journey.py) · [Controls and product promise](scripts/check_m3_installed_promise.py) · [Perspectives](scripts/check_m3_workspace_perspectives.py) · [Inferred marking](scripts/check_m3_inferred_marking.py) · [S05](scripts/check_m3_s05_linux.py) · [Catalogue standards](scripts/check_catalogue_standards.py)

The [custody manifest](custody.json) records native and publication hashes for the outputs. Published copies use portable labels for workstation paths. The native receipts bind the run to the product source and executable. All run times use AEDT. Frozen source literals keep their original time offsets.

```sh
python3 -B scripts/check_result_bindings.py
python3 -B scripts/check_m3_publication.py
python3 -B scripts/check_m3_publication.py --served https://governance-foundation.github.io/ontograph-docs/research/m3-fix-pass/
```
