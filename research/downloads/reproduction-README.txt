# Semantic viewpoints research package

This archive holds the inputs, independently specified expectations, mappings
and recorded results for three demonstrations. Product code and data remain
UNLICENSED; preparing this archive creates no general reuse grant. See
LICENSE-NOTICES.md.

The recorded run used Windows, Python 3.14.6 and RDFLib 7.6.0. The OntoGraph
binary used was built from source `1c3e2f7d4f1957cf6061b7f03386e3adaf9758e5`;
its SHA-256 is
`688c5fc66d6b61963877fe5bd29324938f3cb03216eec58e0994137e0ee34a9d`. The Java 17
OWL runtime, the OWL provider, and Java 21.0.7 with Apache Jena 6.2.0 match
prerequisites/tool-identities.json. Provider distributions are not included.

The package contains a standalone verifier (`package_verify.py`) that checks
the archive digest, member allowlist and per-file hashes, and a journey script
that records the three demonstrations below. Those scripts are part of the
archive record; the research pages do not ask a reader to run them.

The three recorded demonstrations are:

1. General non-gUFO OWL import, export, reimport and reexport. Four commands
   completed with exit code 0. 22 source triples = 18 preserved + four omitted
   restriction triples; the exported subset is RDF-isomorphic to its oracle,
   the full source differs, and the export and reexport graphs and bytes agree.
   No OWL reasoning or canonical lift occurs in this lane.
2. Organisational OntoUML-grounded composition and a separate gUFO projection.
   One complete pass covers all five cases, checking typed queries, recorded
   source and mapping outcomes, OWL checks, finite-graph SHACL, reload, and
   input/canonical nonmutation. Per-relation mediation minimums remain a
   disclosed validation gap.
3. All nine pinned gUFO source-admission cases: `passedCases=9`,
   `selectedCases=9`, 808 source assertions; seven valid and two expected-
   invalid examples. OWL consistency, 35 positive/forbidden entailment claims,
   exact upstream SHACL signatures, 19 typed queries with reload,
   source-assisted reimport, and expected pin and candidate-drift rejections
   are checked separately. Expected nonzero drift rejections are successful
   tests of fail-closed behaviour.

The recorded journey result is `journey-results.json`, with lane-specific
receipts. RDF structure, OWL consistency and entailment, SHACL diagnostics and
typed answers each have distinct scope; none of them proves conceptual
correctness. There is no release, deployment or endorsement claim.

The archive manifest and index deliberately omit their own recursive hashes.
Every other file is listed with its SHA-256 and byte count. ZIP member names
are portable relative POSIX paths; duplicate, case-colliding, absolute,
traversing, symlink, missing, extra and changed-byte entries are rejected.
