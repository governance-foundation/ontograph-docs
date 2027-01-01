# NINE-2 native Linux qualified lower-bound recheck

The [result page](../index.html) compares the initial run with this recheck
under the [frozen equivalence contract](../specs/ontouml/nine-2-profile.md).
The nine input pairs and expectations are pinned by the
[NINE-1 profile](../specs/ontouml/nine-1-profile.v2.json). The initial
[NINE-2 evidence](../initial-result.html) predates the typed lower-bound
correction. The [published NINE-1 claim](../../#claim) keeps its original scope.

## Evidence

- [Before and after case cross-check](case-crosscheck.json), [round-trip report](roundtrip-report.json) and [per-case requests, diagnostics
  and observations](roundtrip-observations.zip).
- [Installed Linux receipt](linux-receipt.json), [frozen forward
  comparison](linux-comparison.json), [raw case observations](linux-observations.zip),
  [stdout](check.stdout.txt) and [stderr](check.stderr.txt).
- [Historical candidate replay report](historical-replay-report.json) and
  [raw replay outputs](historical-replay-observations.zip).
- [Independent qualified lower-bound comparison](qualified-lower-bound-report.json)
  and [control requests and outputs](qualified-lower-bound-controls.zip).
- [Focused Rust source-admission receipt](source-admission-test.json) and [raw stdout](source-admission-test.zip).
- [GA-4 Rust and Python comparison](ga4-comparison.json) and
  [original GA-4 evidence](../../m1/ga-4/).
- [Installed release manifest](release-manifest.json) and [SHA-256 checksums](SHA256SUMS).

The pinned source, tool and binary identities are in the receipts. The
round-trip and lower-bound comparison records retain the raw command output
digests. The public Linux and GA-4 receipts use portable placeholders for
local paths and carry the original receipt digest where paths changed.
All case data and comparison fields retain their observed values. The
[attributed pinned gUFO material](https://github.com/nemo-ufes/gufo/tree/f412254)
is available under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).

## Reproduction

From this evidence directory, verify the data and check scripts with
`sha256sum -c SHA256SUMS`. The [input checksums](../SHA256SUMS) cover the
separately staged model and instance files. Reproduce the product commands from
the private product source checkout at [the exact integrated commit](https://github.com/governance-foundation/ontograph/commit/3a545a329983db4540d13645888173e205bd5c1d) with the pinned dependencies. The product checkout supplies the harness dependencies and pin files. The [public NINE-1 portable checks](../../ontouml-to-gufo-check/README.md) provide a separate forward-projection reproduction. Extract the matching Linux archive outside the checkout and use
fresh output directories. The archive and binary digests appear in the
[round-trip report](roundtrip-report.json).

```sh
python3 -B scripts/run_nine2_roundtrip.py \
  --binary "$INSTALL/ontograph" --archive "$LINUX_ARCHIVE" \
  --output "$WORK/roundtrip" --gufo "$PROVIDERS/gufo" \
  --java "$PROVIDERS/java17/bin/java" --tools "$PROVIDERS/full-owl" \
  --owlready-java "$PROVIDERS/java25/bin/java" \
  --jena-home "$PROVIDERS/apache-jena-6.2.0" --jena-java "$PROVIDERS/java21/bin/java"

python3 -B scripts/run_nine2_linux.py replay \
  --source "$SOURCE_COMMIT" --providers "$PROVIDERS" \
  --install "$INSTALL" --archive "$LINUX_ARCHIVE" \
  --work "$WORK/linux" --archive-sha256 "$ARCHIVE_SHA256"

python3 -B scripts/oracle_gufo_qualified_lower_bounds.py \
  --roundtrip "$WORK/roundtrip" --binary "$INSTALL/ontograph" \
  --output "$WORK/oracle"
```

The `ARCHIVE_SHA256` argument includes the `sha256:` prefix. The
`PROVIDERS` layout and its pinned Python environment follow the [installed
Linux reproduction notes](../docs/acceptance/nine-2/linux/README.md). Use
that environment for the Python commands. The independent lower-bound check
can also run outside the product checkout. Extract the
[round-trip observations](roundtrip-observations.zip) to a fresh directory,
then run the [published standalone check](scripts/oracle_gufo_qualified_lower_bounds.py)
against that directory and the matching installed executable.

Reproduce the GA-4 comparison with the bound test executable built at
the source commit. Its executable SHA-256 and exact test invocation appear in
the [GA-4 receipt](ga4-comparison.json).

```sh
CARGO_PROFILE_DEV_DEBUG=0 CARGO_INCREMENTAL=0 cargo test -p ontograph-core -j 1 \
  --locked --test rust_core_parity --test gufo_source_admission --no-run
python3 -B scripts/check_ga4_core_parity.py \
  --rust-test "$RUST_TEST" --rust-source-commit "$SOURCE_COMMIT" \
  --out "$WORK/ga4-comparison.json"
```

The [historical replay check](scripts/check_nine2_historical_replay.py)
uses the [initial report](../docs/acceptance/nine-2/roundtrip/report.json) and
[initial observations](../docs/acceptance/nine-2/roundtrip/raw-observations.zip)
from their published directory. It replays exactly the seven stored candidates
whose initial round trip completed.

```sh
python3 scripts/check_nine2_historical_replay.py \
  "$BASELINE_ROUNDTRIP_DIR" "$LINUX_ARCHIVE" "$INSTALL/ontograph" "$WORK/historical-replay"
```

The public check scripts are the [NINE-2 round trip](../scripts/run_nine2_roundtrip.py),
[installed Linux run](../scripts/run_nine2_linux.py),
[qualified lower-bound comparison](scripts/oracle_gufo_qualified_lower_bounds.py)
and [GA-4 comparison](../../m1/ga-4/scripts/check_ga4_core_parity.py).
