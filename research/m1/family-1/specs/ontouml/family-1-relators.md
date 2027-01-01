# FAMILY-1 Relators and mediation

This is the frozen structural profile for [#3913][issue] under GA-6.
The §9.4 cartridge mapping is **default taken, pending owner confirmation**.
The [machine-readable contract](family-1-relators.v1.json) pins the catalog,
both package payloads, exact model records, expected RDF graph patterns,
bounded controls, and typed limits before execution.

## Cartridge expectations

| Cartridge | Model facts | Projection expectations |
| --- | --- | --- |
| `core-roles-relators` | Social Relator is a category restricted to relators. Employment and Membership are relator kinds with two mediation declarations each. Employment and Membership ground distinct material relations. The Social Relator model declares creation and termination against the dependency's Event class, with bounds 1 and 0..1 respectively. | Relator category, kinds, generalizations, oriented mediation with source multiplicities, distinct material and derivation statements, and separate creation and termination subproperties. |
| `business-organisation` | Structural Assignment, Missionary Assignment, Site Occupancy and Office Registration are relator kinds, each with two mediation declarations and a derived material relation. Contract is a relator category with one generic Contracting Party mediation declaration. | Four distinct kinds and a category specializing Social Relator, explicit mediation directions and bounds, and four material and derivation pairs. A Contract-specific creation declaration is absent from this model. |

Confirm these records in the two OntoUML model files and confirm the semantic
patterns in the sealed primary Turtle. The installed `cartridge check` must
recompute and pass `CT-MODELS`, `CT-UFO` and `CT-GUFO` on each package from its
pinned catalog. Retain the complete report, closure versions and digests,
raw command results and the independent graph comparisons. The accepted
form of a named mandatory singular end combines a qualified lower-bound
restriction and a functional property. Inspect the opposite-end bound
against the inverse property. A missing projection, changed type, collapsed
relation, reversed edge, changed bound, unexpected fact or failed native
check fails the affected case. Compare the input bytes before and after
execution.

Source prose can explain a modelling commitment or suggest a use. It supplies
no additional RDF facts. Neither package supplies an instance model. The
connection manifests contain zero declarations, and the link ontologies'
imports are package metadata. The contract lists the typed source-record,
completeness, founding, population, sidecar and formal-authority boundaries.
The round-trip admission test and its declared failures are tracked in
[NINE-2][nine2]. The FAMILY-1 claim concerns structural forward projection.

## GeneralizationSet control

The core model declares a disjoint Employer set with completeness unset.
Business Organisation declares disjoint sets for Organisational Unit,
Structural Unit and Human Capability with completeness explicitly false.
Compare these source states, exact member references and projected
disjointness. Neither state establishes an exhaustive partition.

[Research #880][formal] lists five rows whose adopted authority is SB-117.
The frozen research matrix has an empty `formal_expression_ref` on all five.
The [SB-117 source ledger][ledger] records the natural-language phase partition
and mediation constraints. [Batch 029][batch] provides separately governed
positive, negative and ambiguous supplied-evidence controls for set identity,
disjointness, completeness and partition membership. Run those three
fixtures independently of the cartridge outcomes. The missing formal
source expressions or explicit source-backed absence decisions and the
phase-partition lifecycle proposition remain open under #880. The Batch 029
reports carry no formal-language or lifecycle authority.

Evidence identifies the profile, cartridge source commit, executable source
commit, archive and binary digests, gUFO and gufoshapes at the existing pin,
and the actual results. This profile adds evidence only to its named structural
scope. Max's recorded owner decision governs sign-off.

[issue]: https://github.com/governance-foundation/ontograph/issues/3913
[nine2]: https://github.com/governance-foundation/ontograph/issues/3812
[formal]: https://github.com/governance-foundation/ontograph-research/issues/880
[ledger]: https://github.com/governance-foundation/ontograph-research/blob/38ba6ba7274cade7975ed8ae7a454a0afc617843/docs/ontouml-ledger/meaning-units-sb-117-ontouml-spec-snapshot.md#sb-117-phase-role-relator-constraints
[batch]: https://github.com/governance-foundation/ontograph-research/blob/38ba6ba7274cade7975ed8ae7a454a0afc617843/docs/handoffs/ontouml-canon-batch-029-family10-generalization-set-split.md
