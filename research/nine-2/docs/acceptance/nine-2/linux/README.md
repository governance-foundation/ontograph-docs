# NINE-2.3 installed Linux verification

[#3905](https://github.com/governance-foundation/ontograph/issues/3905) runs
the frozen NINE-1 expectations against a native Linux archive extracted
outside the checkout. This evidence covers the Linux installed projection
and validation leg of NINE-2.

The run uses the frozen NINE-1 v2 profile, all nine cases and the separate
invalid-07 instantiation control. Its acceptance criteria are the existing
C3-N/C4-N comparison and byte equality to the C2-N Turtle. The two expected
rejections are counted as passes when they return the frozen rule IDs and
emit no guarded Turtle. The supplementary control has a separate result.
Raw observations and differences are preserved, including failed checks.
The NINE-1 Windows claim stays at its original scope.

The check binds the tested archive, installed binary, full source commit,
tool pins, input digests and commands. The required tools are pySHACL
0.40.2, RDFLib 7.6.0, Owlready2 0.51 with Java 25.0.1, the pinned Pellet
bridge with Java 17.0.6 and Apache Jena 6.2.0 with Java 21.0.7. gUFO and
gufoshapes use the same unchanged `f412254` revision. Max's decision remains
the sign-off.

## Results

The native Linux run matched the frozen C3-N and C4-N observations, including
all classified differences and tool versions. All nine Turtle files matched
C2-N by SHA-256. pySHACL and Jena agreed in every case. Pellet consistency,
unsatisfiable classes, frozen entailments and query rows matched the
recorded comparison. The supplementary instantiation control returned
`OG-UFO-INSTANTIATION-GENSET` and `OG-UFO-PARTITION-DISJOINT`.

| Case | Pass | Fail | Guarded projection | Frozen differences observed |
| --- | ---: | ---: | --- | ---: |
| 01-endurant-types | 1 | 0 | Accepted | 11 |
| 02-objects-and-parts | 1 | 0 | Accepted | 6 |
| 03-qualities | 1 | 0 | Accepted | 0 |
| 04-relators | 1 | 0 | Accepted | 0 |
| 05-events | 1 | 0 | Accepted | 0 |
| 06-situations | 1 | 0 | Accepted | 0 |
| 07-higher-order-types | 1 | 0 | Accepted | 0 |
| invalid-01-endurant-types | 1 | 0 | Rejected as expected | 6 |
| invalid-07-higher-order-types | 1 | 0 | Rejected as expected | 3 |
| Total | 9 | 0 | 7 accepts and 2 expected rejections | 26 |

[The installed receipt](linux-receipt.json) binds the native archive and the
79 checked manifest entries to source `1d80bbd330af2627a46bee363e508460dd3e47fc`.
[The full comparison](expectation-comparison.json) contains the typed
differences and the supplementary control. [Run outputs](run/summary.json)
also retain the unfiltered projection reports, Turtle and raw Jena
receipts. The Jena input combines generated Turtle with the ontology and uses
the unmodified gufoshapes from [gUFO at f412254](https://github.com/nemo-ufes/gufo/tree/f412254)
(CC BY 4.0).

## Reproduce

At source `1d80bbd33`, use the archived Linux binary from
[#3889](https://github.com/governance-foundation/ontograph/issues/3889).
Extract the archive outside the checkout into `$install`. Set up an outside
`$providers` directory with the following paths.

| Path | Contents |
| --- | --- |
| `gufo/` | gUFO Git objects at `f4122544133544eb4c6c467ba316302ab20b754a` |
| `java17/`, `java21/`, `java25/` | JDKs 17.0.6, 21.0.7 and 25.0.1 respectively |
| `apache-jena-6.2.0/` | Extracted ZIP with SHA-256 `d2a6dadc586282f5be7d15010793a336eb8fac4db68eb49209ca5a5656e620b0` |
| `full-owl/` | Pinned bridge and provider JARs prepared from Owlready2 0.46 |
| `venv/` | Python 3.12.16 environment with `pyshacl==0.40.2 rdflib==7.6.0 owlready2==0.51` |

The existing bridge preparer compiles all 55 class files to the expected
bytes on Linux. It sorts paths using platform-specific ordering, so its
initial JAR on this host had SHA-256
`d5ff382ca8746e78aa4e83c5b2041150c9c7ee8fb5a830d3a2a3ee423f4fc9bf` and
was rejected by the pin check. The repack command verifies the exact class
inventory, every class size and digest, and writes entries in the pinned
order. It reproduces the original JAR SHA-256
`457aa0a1c367fdda32570ea08111401bba3ffd3caefc50823d2fb6767311d8d3`.
The source, class bytes and provider pins stay fixed. Preserve any other
preparation failure as a failure.

```bash
source=1d80bbd330af2627a46bee363e508460dd3e47fc
"$providers/venv/bin/python" scripts/run_nine2_linux.py repack-bridge \
  --source "$source" --tools "$providers/full-owl"
"$providers/venv/bin/python" scripts/run_nine2_linux.py replay \
  --source "$source" --providers "$providers" --install "$install" \
  --archive "$archive" --work "$work" \
  --archive-sha256 sha256:488fefcaff054d6028f0a0a3bc3ad769f077d396fe86ed3ef3b4d86dbfbdaf2a
```

Use a fresh `$work` path outside the checkout. The wrapper verifies the
archive, installation and input pins and invokes the unmodified C3-N/C4-N
checker from an external kit. The evidence directory contains the result.
The kit reads two engine files locally for the existing static isolation
check. Those source bytes and the installed archive remain outside the
evidence directory.
