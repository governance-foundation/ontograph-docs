# GA-3 memory and file byte determinism

[GA-3 acceptance](../release/ga-1.0.md) and the [adapter contract](backend-adapter-contract.md)
govern this proof. [#3908](https://github.com/governance-foundation/ontograph/issues/3908)
tracks the local evidence.

## Frozen corpus

Each path under `fixtures/canonical/` uses the exact committed UTF-8 bytes.
The cases exercise the [memory/file conformance suite](../../tests/conformance/memory-file-adapter-conformance.json)
flows for loading the thin slice, supersession and promotion history, and a
governed write with queryable loss.

| Case | Source fixture | SHA-256 |
| --- | --- | --- |
| thin-slice | `assertion-evidence-thin-slice.json` | `ebe489c0b5dbdcc490aca7bf76516d3e988e4eaa49ab172500532f003ef6902d` |
| supersession | `contradiction-supersession-thin-slice.json` | `96e6e5f4031a8239aaa916979e07c622281b7e3cb6d0ff4e814a6ad868a24d9c` |
| governed-loss | `derivation-loss-extension.json`, applied to the thin slice using the governed command path | `b8d8aa4960d0b10f4a881cfda39a434f4da7c3e24e9aa83bbf4680051651502d` |

## Exact comparison

For each case, start with the validated canonical graph, write it to a fresh
Rust memory adapter and read it back. Capture its bytes using the product
canonical JSON serializer. Write that readback to a fresh file adapter and
capture its raw `canonical.json` bytes. Reopen with a new file adapter,
capture the reopened graph's canonical bytes, write it again and capture the
actual file bytes after the second write. All four outputs must be byte-equal
to the input graph's canonical serialization. Compare the source and recovered
graphs for exact semantic equality. The raw fixture is an input and its own
layout is independent of the product serialization. Comparisons neither
normalize newlines nor reserialize stored files.

In the governed-loss case the affected evidence query must return the same
explicit `AdapterHydrationReport` from memory and the reopened file. Preserve
its stable ID, adapter and operation, affected evidence and field, warning
severity, approximated loss classification, accepted gap decision and
capability gap. That declared loss is part of the pinned fixture and remains
queryable. The round-trip observation reports any newly observed loss
separately.

Run at least twice from separate processes and fresh storage on native Linux
and native Windows. Within and across platforms compare the complete artifact
bytes for each case and path, including both loss query responses. Retain the
output files and bind receipts to the same source commit, fixture digests,
check harness, exact native test executable digest, host OS and architecture,
Rust toolchain and commands. Cross-platform acceptance requires both native
receipts and byte comparison. A smaller passing observation has the scope of
those receipts, and missing or failed observations remain explicit.
