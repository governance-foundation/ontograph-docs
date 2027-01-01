# GA-4 executable core parity

[M1 issue #3909](https://github.com/governance-foundation/ontograph/issues/3909)
compares the Rust core with the Python semantic oracle on the same canonical
thin slices and reference query fixtures.

Use the seven canonical acceptance and refusal fixtures exercised by
`validates_current_fixtures_and_rejects_invalids` in the Rust parity suite, and
every JSON fixture in `fixtures/queries/`. For validation, compare each runtime's
actual boundary verdict with the expected acceptance or refusal and retain
its diagnostics. For queries, compare the independent runtime values and the
frozen fixture expectation. Compare object fields by name, preserve array order
and compare primitive types and values. Keep runtime-only observations
outside the shared pass count and identify each affected case.

Record the exact source commit, test executable hash, Python tool identity,
input hashes and raw outcomes. A runner failure or missing result needs a
disposition before a parity claim. Retain all differences, including the
initial outcome and subsequent proof after a root correction. Comparison
logic cannot erase domain fields or replace output with the fixture's expected
value.

Run formatting, package-scoped warnings-denied lint, applicable package tests
and CLI and server release builds locally. Record the command and outcome of
each check separately from the differential receipt. Apply the release
candidate gate again when the release candidate is fixed.
