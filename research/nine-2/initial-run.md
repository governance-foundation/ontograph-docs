# Initial NINE-2 outcome and reproduction

The round trip yielded 7 passes and 2 failures. The separate installed Linux
forward comparison passed 9/9 and its supplementary control passed 1/1.
The [initial result page](initial-result.html) gives the case counts and typed diagnoses.

The bundle contains the frozen [comparison contract](specs/ontouml/nine-2-profile.md),
[report](docs/acceptance/nine-2/roundtrip/report.json) and [raw round-trip records](docs/acceptance/nine-2/roundtrip/raw-observations.zip).
The installed Linux [receipt](docs/acceptance/nine-2/linux/linux-receipt.json),
[frozen comparison](docs/acceptance/nine-2/linux/expectation-comparison.json) and
[run records](docs/acceptance/nine-2/linux/raw-observations.zip) come from the separate installed run.
The [checksums](SHA256SUMS) bind the published files.

## Provenance

- The frozen contract is from the [signed comparison merge](https://github.com/governance-foundation/ontograph/commit/512bf364de0163ba9e1abb1efc4ffc3ca1dba605).
- The report, raw round-trip ZIP, run notes and round-trip check script are exact copies from the [signed round-trip merge](https://github.com/governance-foundation/ontograph/commit/fcd64c70c).
- The installed comparison, run notes and replay script are exact copies from the [signed installed Linux merge](https://github.com/governance-foundation/ontograph/commit/8b2d7b2f755d8cf48975943c27daa94b3d090251). Inside the Linux archive, local working-root paths in the receipt and console output appear as `$WORK` and `$PROVIDERS`. The receipt binds the original receipt bytes by SHA-256. The raw per-case observations are byte copies.
- The published nine model files and nine instance files are the exact product fixtures bound by [NINE-1 v2](specs/ontouml/nine-1-profile.v2.json). The earlier public NINE-1 pack remains available separately. The [source gUFO examples and gufoshapes](https://github.com/nemo-ufes/gufo/tree/f412254) are attributed to the gUFO project and licensed under CC BY 4.0.

## Reproduce the checks

Follow the [round-trip commands](docs/acceptance/nine-2/roundtrip/README.md) and
[installed Linux commands](docs/acceptance/nine-2/linux/README.md) from the product checkout using
the exact archived executable and separately obtained pinned tools. The
published [round-trip](scripts/run_nine2_roundtrip.py) and
[Linux replay](scripts/run_nine2_linux.py) scripts preserve the original
check logic and require the corresponding product checkout files. The
case data, observations and checksums can be inspected without running
the product.

Verify the published bytes from this directory with `sha256sum -c SHA256SUMS`.
