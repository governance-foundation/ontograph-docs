# HELD-OUT-1 owner freeze and check contract

[#3912](https://github.com/governance-foundation/ontograph/issues/3912) prepares
the harness for [HELD-OUT-1](https://github.com/governance-foundation/ontograph/issues/3813).
Max Barrass selects unseen OntoUML models within the frozen
[NINE-1 v2 profile](nine-1-profile.v2.json), supplies instance data and
freezes the expected observations before execution. Model selection,
execution and outcome sign-off are owner gates.

## Freeze format

Create a private directory with the manifest, model files, instance files and
case expectations. Paths in the manifest are relative to its directory, stay
inside it and name regular, non-symlink files. Each binding hashes the original
UTF-8 bytes. Input and expectation JSON forbids duplicate keys. The manifest
uses the following required fields.

| Manifest field | Value |
| --- | --- |
| `schemaVersion` | `ontograph.held-out-1.freeze.v1` |
| `profileSha256` | SHA-256 of NINE-1 v2, currently `sha256:840ee11638edc1328d8930bced3477c1f840129b7ca930d1fddd2bc10e94a37b` |
| `cases` | Nonempty array. Each case has a unique lowercase hyphenated `caseRef` and `model`, `instances` and `expectations` bindings. |

Each binding is an object with `path` and `sha256`, using a
`sha256:<64 lowercase hex digits>` digest. At least one case must expect
successful guarded projection. Max may also supply refusal cases limited to
the same constructs.

After deciding and freezing the directory, Max posts the following exact
line with the computed digest in an
[#3813](https://github.com/governance-foundation/ontograph/issues/3813)
comment from his GitHub account:

```text
HELD-OUT-1 freeze sha256:<64 lowercase hex digits>
```

Invoke the harness with the manifest and that comment's URL. The harness
fetches the comment through the authenticated GitHub CLI and verifies the
issue, author identity and exact digest line. Only the digest is recorded
in the public issue. It verifies the shape, uniqueness and bytes of all
cases before retrieving the owner record or invoking tools.

For eligibility, the harness checks that no case uses a frozen NINE-1
identifier or known model/instance bytes. It also compares case payloads
after JSON canonicalization and ignoring top-level descriptive fields.
These are checks against accidental reuse of the known corpus. Max's
recorded freeze attests that the cases are unseen.

## Case expectations

Each expectation document has exactly these fields.

| Field | Value |
| --- | --- |
| `status` | `projected` for an accepted source or `rejected` for an expected refusal |
| `ruleIds` | Unique array of expected `OG-UFO-*` error rule IDs. Accepted cases have an empty array and refusal cases have at least one rule. |
| `shacl` | `conforms` boolean and `results` array. Each result has `focusNode`, `constraintComponent`, `resultPath`, `value` and `message` fields. Use null for absent fields. Preserve multiplicity of equal rows. |
| `pellet` | `consistent` boolean and unique array of `unsatisfiable` class IRIs |
| `entailments` | Array of unique claims with `subject`, `predicate`, `object` absolute IRIs and boolean `expected`. An empty array explicitly omits entailment checks. |
| `queries` | Nonempty array of unique named local SPARQL SELECT queries. Each has `name`, `text`, `variables` in expected column order, and `rows` with that width. Row terms are RDF N3 strings and null denotes an unbound column. Row order is immaterial and duplicate rows are significant. |

The freeze must use the projected namespace and IRIs. Expected refusal cases
freeze the same validator and query observations for their separate
diagnostic projection with rule enforcement disabled. Guarded refusal emits
no Turtle. Diagnostic projection preserves the exact rule IDs and witnesses.
Out-of-profile and unsupported findings always fail. The projection is
checked for the original input digests and exact output digest. The harness
records exit status, diagnostics, validator observations, cases that failed
and any operations that were unexecuted because a prerequisite failed.

The harness uses gUFO and gufoshapes at `f412254`, pySHACL, Apache Jena,
Pellet and the Java runtimes pinned by the NINE-1 evidence. It compares both
SHACL engines, the Pellet consistency and unsatisfiability result, each frozen
entailment and the exact SELECT row multiset. Queries are local SELECT only.
SPARQL dataset clauses, service graphs and updates are outside the contract.
Every run requires the full installed source commit, executable SHA-256 and
archive SHA-256, checked against the installed manifest and archive contents.
These identify the candidate in the receipt independently of the owner freeze,
so a corrected candidate can be tested against the same frozen expectations.
Generated output and typed findings are evidence. The owner inputs and
the archive stay in the owner's custody.

The synthetic controls exercise manifest and owner-reference validation.
The HELD-OUT-1 profile requires the owner's unseen cases and their observed results.
