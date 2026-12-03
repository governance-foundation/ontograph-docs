# NINE-1 C6-N: installed outside-checkout Windows run and portable re-check (#3810)

- Issue: #3810 (C6-N), epic #3801. Written by `scripts/run_nine1_c6.py`.
- Status: C6-N passed on the merge of #3810 (recorded under Max's standing
  instruction 2026-12-02). Publishing the pack is #3811 and stays on hold.
  Sign-off is Max Barrass's recorded owner decision only; there is no
  external reviewer.

## What was run

- **Installed binary.** `cargo install --path rust/ontograph-cli --locked
  --root %LOCALAPPDATA%\OntoGraph\nine1-c6\install -j 1` (release profile,
  rustc 1.98.1, x86_64-pc-windows-msvc), with its target directory outside
  the checkout too. `ontograph.exe` SHA-256
  `4eef39c6d67c3f17f3511a39815e5fb8b09774776d5da50b9de2a7ee5930d2ef`. Source
  commit `f68dea2f5`; its engine source (`rust/`, Cargo files) is identical
  to the #3808 build commit `136a04f43` (`git diff` is empty), so this is
  the release build of the #3808 source. Cargo's install record is in
  `evidence.v1.json`.
- **Kit outside the checkout.** 35 files written from the committed bytes at
  the source commit (`git show`): harness scripts, case fixtures, profile,
  frozen expectations, oracles, #3808 and #3809 evidence, the Jena tool pin
  and its normalization query. Two engine source files are in the kit only
  because the runner's static isolation check reads them; they are not in the
  pack. Providers (full-OWL tools, Apache Jena 6.2.0) were copied outside the
  checkout as well.
- **Installed run.** `scripts/check_nine1_c3c4.py` ran from the kit with the
  installed binary (every call's working directory outside the checkout).

## Result

- All nine outputs are the #3808 outputs byte for byte.
- The comparison with the frozen expectations is identical to the committed
  C3-N/C4-N evidence: same per-case observations, the same five typed
  explanations (NINE1-C4-E1, C3-E2, C3-E3, C4-E4, C4-E5) and the same gates;
  9/9 cases pass. pySHACL and Jena agree on all nine cases.
- **Portable pack regenerated** from that run (template: the current pack on
  the local ontograph-docs branch `docs/3803-d5-signoff-reword`), 119 files;
  its own `check.py` passes ("All expectations reproduced.";
  `pack-check-results.json`, `pack-SHA256SUMS`).
- What changed in the pack: the raw outputs (`outputs/*.ttl`) are
  byte-identical; the IRI-mapped copies are graph-identical (rdflib
  re-serialises them); the run records, findings, oracles and diffs are
  rewritten from the installed run: same content, except that they now
  carry the reworded 05-events notes (NINE1-S5), the current model digests
  and the runner's full isolation record; `expected.json`, both READMEs and
  `SHA256SUMS` describe the new run. `run/extensions-summary.json` and
  `extensions/` are the 27 November extension run, unchanged (not acceptance
  cases).
- **No engine source in the pack**: no `.rs`, `.toml` or `.lock` file, and
  no file equal to any of the 704 tracked files under `rust/` and the Cargo
  files.

## Decided under Max's standing instruction 2026-12-02

- **NINE1-S9**: "the release binary from #3808" did not exist (#3808 used a
  debug build), so the release binary is built from the same engine source
  and must reproduce the #3808 outputs byte for byte. Fallback: none needed;
  if the engine source changes, a new installed run is needed.
- **NINE1-S10**: the regenerated pack is not written into ontograph-docs and
  nothing is pushed, because publishing (#3811) is on hold. The pack is
  reproducible with `run_nine1_c6.py`; its file digests are here. Fallback:
  #3811 reruns the script and copies the pack into the docs branch.
- **NINE1-S11**: `--check` compares the IRI-mapped Turtle copies by graph and
  `run/*/result.json` with pySHACL's blank-node shape ids normalised, because
  rdflib and pySHACL vary those between runs; raw outputs are compared by
  bytes. Fallback: make the runner serialise canonically in a later profile
  version.
- The kit carries two engine source files for the runner's isolation scan
  rather than changing the runner, whose digest is bound in the frozen
  expectations. Fallback: none needed; the kit is never published.
- C6-N is recorded as passed on this merge; the research plan status table is
  left to #3811 (NINE1-S6). Fallback: if Max withdraws it, the gate reverts to
  pending.

## Check

```
cargo install --path rust/ontograph-cli --locked --root <outside root> -j 1
python scripts/run_nine1_c6.py --check --binary <outside root>\bin\ontograph.exe --work <fresh outside dir> --template-pack <ontograph-docs>\research\ontouml-to-gufo-check --gufo <gufo at f412254> --java <java 17> --tools <full-owl tools> --owlready-java <java 25> --jena-home <apache-jena-6.2.0> --jena-java <java 21>
```