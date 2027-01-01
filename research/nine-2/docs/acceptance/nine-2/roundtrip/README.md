# NINE-2 round-trip result

The frozen [NINE-2 comparison](../../../../specs/ontouml/nine-2-profile.md)
was exercised on the nine pinned OntoUML models and their instance files.
The result is **7 passes and 2 failures**. Five valid cases completed typed
source-local re-admission. Both invalid inputs produced the exact guarded rule
findings, withheld the guarded Turtle, and preserved the invalidity witnesses
through their separate diagnostic round trips.

| Case | Pass | Fail | Projected RDF assertions | Outcome |
| --- | ---: | ---: | ---: | --- |
| 01 Endurant types | 1 | 0 | 62 | Admitted and replayed |
| 02 Objects and parts | 1 | 0 | 147 | Admitted and replayed |
| 03 Qualities | 0 | 1 | 140 | Admission refused the minimum qualified cardinality on `Mass` through `massOf` to `Gemstone` |
| 04 Relators | 0 | 1 | 116 | Admission refused the minimum qualified cardinality on `Marriage` through `gufo:mediates` to `Person` |
| 05 Events | 1 | 0 | 86 | Admitted and replayed |
| 06 Situations | 1 | 0 | 136 | Admitted and replayed |
| 07 Higher-order types | 1 | 0 | 64 | Admitted and replayed |
| Invalid 01 | 1 | 0 | 61 | Expected guarded rejection; diagnostic graph admitted and replayed |
| Invalid 07 | 1 | 0 | 73 | Expected guarded rejection; diagnostic graph admitted and replayed |

The re-emitted graphs on the seven completed cases are RDF-isomorphic to
their generated Turtle with literal normalization disabled. Candidate replay
returned an identical report for each of those cases. Both graph lanes
reproduced the frozen SHACL verdicts and result comparisons, Pellet consistency
and unsatisfiability observations, applicable positive and forbidden
entailments, and query results. The pinned NINE-1 explanations remained
applicable. The two failed cases passed the forward expectations and have no
readmitted graph, candidate replay, or readmitted standards results.
The supplementary instantiation control belongs to the separate
[installed Linux NINE-1 run](https://github.com/governance-foundation/ontograph/issues/3905).

## Typed losses and failures

The report inventories declared source representation boundaries by case,
source record and field pointer, with target terms where available. The
projection boundary preserves source digests, direction and projected RDF
while leaving source-document metadata, authoring IDs and structure, and the
frozen source-only fields in the original documents. No allowance applies to
an assertion in generated Turtle.

Both failures are `N2-UNSUPPORTED-QUALIFIED-LOWER-BOUND`. The raw installed
diagnostic returns exit 69 and `GUFO-ADMISSION-RESIDUE` for
`owl:minQualifiedCardinality` on each OWL restriction. Each assertion has the
value `"1"^^xsd:nonNegativeInteger`. The typed source-admission parser at the
binary's source commit has a dedicated branch for `owl:qualifiedCardinality`
and routes the minimum predicate through generic value-property validation,
which requires a declared data property. The emitted OWL predicate denotes a
restriction bound. The root correction would represent and re-emit the bound
as a typed restriction and verify both cases without changing the frozen
inputs or expected meaning.

## Evidence and reproduction

- Source commit `1d80bbd330af2627a46bee363e508460dd3e47fc`.
- Installed Linux x86-64 executable SHA-256
  `6e738f2f7fab38f290d7cbaf131f4a7833e72d54cda1c152fa28adde14ef95c3`.
- Archive SHA-256 `488fefcaff054d6028f0a0a3bc3ad769f077d396fe86ed3ef3b4d86dbfbdaf2a`.
- [Run report](report.json) includes case, source, tool, graph and command digests.
  [Raw observation bundle](raw-observations.zip) retains CLI requests, output
  and diagnostics, projected and re-emitted Turtle, and the standards
  observations. [Checksums](SHA256SUMS) bind both artifacts.
- The <code>queryRows</code> values in the bundle are the observed RDF term
  rows for each frozen query. The report binds each set of rows by SHA-256.

From the product checkout, with the pinned tools and installed archive
extracted outside the checkout, run the check using a fresh output directory
under `.tmp`.

```sh
python -B scripts/run_nine2_roundtrip.py \
  --binary "$INSTALL/ontograph" --archive "$LINUX_ARCHIVE" \
  --output "$EXTERNAL_TMP/nine-2" --gufo "$GUFO_REPO" \
  --java "$JAVA17" --tools "$FULL_OWL_TOOLS" --owlready-java "$JAVA25" \
  --jena-home "$JENA_HOME" --jena-java "$JAVA21"
```

The check exits 1 for this candidate and continues through all nine cases.
NINE-2 publication is tracked separately in
[#3906](https://github.com/governance-foundation/ontograph/issues/3906).
Max's recorded decision governs sign-off.
