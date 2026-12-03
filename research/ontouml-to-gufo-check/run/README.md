# Retained run records

`summary.json` is the record of the installed NINE-1 C6-N run (ontograph #3810) completed at 2026-12-03T02:01:08+11:00
(Australia/Melbourne). Per-case `result.json` and `findings.json` files sit beside it. Jena store
directories, request files and other machine-local working data were not kept.

The OntoGraph binary was installed outside the source checkout with `cargo install --path rust/ontograph-cli --locked`
(release profile) from commit `f68dea2f5059958e513a484b0a7eb356c49e739f`; its SHA-256 is `4eef39c6d67c3f17f3511a39815e5fb8b09774776d5da50b9de2a7ee5930d2ef`.
Every output is byte-identical to the 27 November run and to the #3808 regeneration.

`extensions-summary.json` is the companion record for the two OntoGraph extensions of example 05 from the
27 November run. Those cases are not part of the acceptance suite and were not re-run.
