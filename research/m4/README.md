# M4 Linux Console preview

The Console previews live, read-only evidence on the installed Linux loopback API. The original [M3 frozen evidence](../m3-fix-pass/) remains available. M4 used the frozen executable for an independent baseline, then rebuilt and pinned the optimized candidate for the final installed checks.

The signed source carrier is **3,215,360 bytes**, down from 2,221,762,560 bytes against a 2,147,483,648-byte ceiling. It contains 300 tracked build and runtime files. Its signed inventory covers 53,188 tracked files. The package verifier checked the signature, source tree, selected bytes and size on both runs. [Carrier inventory](custody/source-references.json.gz) · [Detached signature](custody/source-references.sig)

The frozen M3 and final optimized executables independently passed `--live-receipt` and `--require-live`, each with 15 UI7 checks and 13 live browser checks. Both shipped packages passed independent install, start, stop and reopen with two native readbacks of unchanged canonical identity each. [Frozen manifest](package/frozen-m3/manifest.json) · [Frozen reopen](package/frozen-m3/reopen.json) · [Final manifest](package/final/manifest.json) · [Final reopen](package/final/reopen.json)

The earlier live runs remain in the record. Two runs exposed response-body loss in the recorder, and one confirmed the bridge refused GET discovery without Chromium Fetch Metadata. The qualified run retained exact POST response bytes and kept GET discovery on the original browser transport. On the rebuilt executable, Chromium also dropped one GET response body on the first run. An unchanged retry completed. The packed consumer then failed byte identity because the two npm packs omitted the explicit Tailwind scan inputs. The qualified package carries both scan inputs. [First](package/first-capture-failure.json) · [Second](package/second-capture-failure.json) · [Third](package/third-capture-failure.json) · [Asset mismatch](package/packed-asset-mismatch.json) · [Final first attempt](package/final-first-capture-failure.json)

The standard optimized release changed the Linux executable to `sha256:339cbaa00aa17345e82c8973acb6beae5c9954500fc10af04044a8389381ae64` before acceptance. The full M3 suite passed on the original and rebuilt pins. Each matched all six GA-1 answers on both CLI and API and passed nine GA-2 negative controls, all twelve GA-5 items, 38 transport comparisons, GA-10, GA-11, stock and linked S05, and 28 standards checks. [New native lock](build/final-native-lock.json) · [Frozen M3 replay](regression/frozen-m3/summary.json) · [Final M3 replay](regression/final/summary.json)

Headless Chromium 156.0.8078.4 captured 11 live API responses and passed 7 view and nonmutation checks plus 4 basic accessibility checks. [Final browser receipt](browser/final-result.json)

| Console view | Installed result |
| --- | --- |
| GA-1 source-to-promotion | All six records match the installed M3 API with provenance, exact pins and digests. Unknown stays unknown. |
| GA-2 connection state | The exact challenge stays withheld with or without proposed results. Proposed results require explicit opt-in and remain unconfirmed. |
| GA-10 perspectives | Conceptual, organisational and OWL/gUFO selectors match the three scoped M3 views of shared records. |
| GA-11 inferred outputs | The Evidence view shows origin, reason and gaps on validated derived records. Output rejected by the native validator is unavailable. |
| Canonical state | Canonical observations stayed unchanged across Console reads and package reopen. Canonical writes require explicit, governed Promotion through the API. |


## Source custody

**Default taken, pending owner confirmation.** The Console source tar keeps the committed build and runtime inputs. Evidence, acceptance and specification records stay in their original locations and are referenced by byte digest in the signed source inventory. The checker verifies the detached signature, complete Git tree, selected member list, member hashes, modes and size. If a runtime or reproduction dependency requires an excluded record, the fallback is a split carrier with a signed inventory and byte-identical reassembly verification. No published evidence was removed.

The full signed inventory is distributed here as gzip-compressed data. Verify the signature over the decompressed bytes with the trusted project OpenPGP key. The [earlier carrier measurement](../m3-fix-pass/console-carrier/README.md) retains the history of the over-limit tar.

## Preview usage

Start the package against an explicit HTTP loopback API origin. Select the retained workspace and open **Evidence**. Supply an exact query descriptor for that workspace. The supported top level keys are `journey`, `traversal`, `perspectives` and `inferred`. The perspectives input maps `conceptual`, `organisational`, and `owl-gufo` to exact viewpoint queries. Each read uses the selected workspace. Proposed results require the explicit checkbox and appear as unconfirmed. An unavailable record stays unknown. Existing explicit Promotion remains a separate governed API operation.

The [browser checker](scripts/m4_preview.py), [DOM assertions](scripts/m4-preview-browser.mjs) and [accessibility checks](scripts/m4-preview-a11y.mjs) run against a clean product checkout with built Console assets, the signed archive and retained M3 proof workspaces. The package checker consumes a separately recorded UI7 live receipt by exact SHA-256. Never infer package acceptance from a preview screenshot or an incomplete build manifest.

```sh
python3 -B scripts/check_publication.py
python3 -B scripts/check_result_bindings.py
python3 -B scripts/check_publication.py --served https://governance-foundation.github.io/ontograph-docs/research/m4/
```

## Post-GA Console issues

- Complete shell review remains open in Post-GA. [#3027](https://github.com/governance-foundation/ontograph/issues/3027)
- Full shell custody and guarded editing remains open in Post-GA. [#3031](https://github.com/governance-foundation/ontograph/issues/3031)
- Natural expiry and workspace recovery matrix remains open in Post-GA. [#3037](https://github.com/governance-foundation/ontograph/issues/3037)
- OWL import and capability matrix remains open in Post-GA. [#3038](https://github.com/governance-foundation/ontograph/issues/3038)
- Resumed editing and explicit Promotion journey remains open in Post-GA. [#3039](https://github.com/governance-foundation/ontograph/issues/3039)
- Historical worktree and runtime custody and disposal remains open in Post-GA. [#3040](https://github.com/governance-foundation/ontograph/issues/3040)
- Full stale-state, RTL and theme matrix remains open in Post-GA. [#3041](https://github.com/governance-foundation/ontograph/issues/3041)
- Complete prepared, pending and lost-operation transition matrix remains open in Post-GA. [#3042](https://github.com/governance-foundation/ontograph/issues/3042)
