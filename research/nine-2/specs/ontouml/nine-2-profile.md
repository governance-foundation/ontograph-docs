# NINE-2 semantic equivalence and loss contract

This contract freezes the comparison before execution for [NINE-2.1][spec],
under [NINE-2][epic] and GA-6. It records expected outcomes. Case results and
Max's owner decision belong with the later evidence. The NINE-1 claim and
its expectations retain their published wording and scope.

[spec]: https://github.com/governance-foundation/ontograph/issues/3903
[epic]: https://github.com/governance-foundation/ontograph/issues/3812

## Frozen inputs

| Artifact | SHA-256 |
| --- | --- |
| [NINE-1 profile v2](nine-1-profile.v2.json), including the nine model and instance digests, the case register and the construct scope | `840ee11638edc1328d8930bced3477c1f840129b7ca930d1fddd2bc10e94a37b` |
| [NINE-1 expectations v1](nine-1-expectations.v1.json), including the rule, SHACL, consistency, entailment, query and difference expectations | `8149fc8ada9bc161cfb554b5b89b6cdc4d0126b02cf6099de5b64d17cfe7d42b` |
| `gufo.ttl` at `f4122544133544eb4c6c467ba316302ab20b754a` | `0eb67c085a9ebf3bd559b1f19ca32cc9be1f4fd2d7f604eb7dfd92843f8dcc66` |
| `examples/common/gufoshapes.ttl` at the same revision | `84b56419cca76dd6b91ff368061706915f73ff75726b0f2a20a48a9d7b100033` |

Use the profile's pySHACL 0.40.2, Apache Jena 6.2.0 with Java 21 and Pellet via
owlready2 0.51 with Java 25. Verify the transitive input digests in the pinned
registers before running. Preserve the case registry's IDs, input bytes and
namespace policy.

## Operation and comparison

The single claimed composite direction is **pinned OntoUML model and instance
file → generated gUFO Turtle → typed source-local re-admission**. Its endpoint
is the typed source candidate in [the Turtle admission contract][admission].
Re-emitting Turtle from that candidate makes the retained meaning observable.
OntoUML JSON reconstruction, arbitrary gUFO input inversion, canonical
promotion and full-language conformance are outside this profile.

1. Generate with `ontouml-gufo-project` and `constructProfile: "NINE-1"`
   using the model and instance digests. Apply the source projection mappings
   in [GEX-MAP][mapping] and preserve the full source rule report. Verify the
   projected Turtle against the independently frozen NINE-1 expectations,
   including required and forbidden entailments, observed query rows and
   classified differences. Compare using the emitted source-element crosswalk,
   checking it against the frozen identifiers and namespace policy. A mapping
   collision, missing required observation or unexplained difference fails.
2. Give `gufo-source-admit` the exact Turtle text produced for that case and the
   SHA-256 of its UTF-8 bytes as `expectedDigest`. The re-admission request
   contains Turtle and its digest. The original OntoUML and instance inputs,
   upstream Turtle, and previously retained candidates are unavailable as
   substitute evidence for re-admission. Require source binding to the
   projection digest in the admitted candidate, typed coverage of the graph,
   and zero unaccounted terms or assertions. Replaying the returned candidate
   with its `expectedCandidateDigest` must produce the same report and graph.
3. Parse the exact generated and re-emitted graphs independently with literal
   normalization disabled. Require RDF graph isomorphism. Named IRIs, named
   class and population facets, predicates, datatype and language tags, literal
   lexical values, list ordering and reference structure are invariant. Blank
   node identifiers may be bijectively renamed. Turtle prefixes, whitespace and
   statement order are serialization choices. Preserve absence of an asserted
   fact as absence of that assertion. An entailment alone cannot replace a
   required explicit assertion, and distinct names cannot imply inequality.
4. Require the same frozen entailments, forbidden entailments, query results and
   applicable SHACL and reasoner outcomes on the re-emitted graph as on the
   projected graph under the same ontology and tools. Treat source validation,
   SHACL, OWL consistency, typed admission and candidate replay as separate
   observations. A passing graph comparison alone proves only the RDF leg.
   A case is equivalent only when it also satisfies the frozen expectations from
   the OntoUML leg and its only omitted meaning is declared in the loss register.
   A timeout, unsupported construct, malformed report, digest drift, unlisted
   loss or changed verdict fails the case. Report diagnostics even where a
   failing stage prevents further observations.

The retained meaning includes the distinctions used in the frozen case
expectations for sortals and specialization, part and whole, quality and its
value, relator and mediation, event and participation, qualified situation and
temporal facts, and categorization and partition. A classifier with both class
and population facets keeps both. Source evidence and re-admitted candidate
remain addressable and distinct. Equivalence under this contract compares
those observations and all explicit projected RDF under the rules above.
It permits only the source-level distinctions listed below to remain
unrecoverable from the target.

[admission]: gufo-nine-examples/README.md
[mapping]: gufo-examples-ontouml.md

## Frozen case outcomes

| Case | Expected outcome with source rule enforcement | Additional negative-lane checks |
| --- | --- | --- |
| `01-endurant-types` | Equivalent | |
| `02-objects-and-parts` | Equivalent with declared losses | |
| `03-qualities` | Equivalent with declared losses | |
| `04-relators` | Equivalent with declared losses | |
| `05-events` | Equivalent with declared losses | |
| `06-situations` | Equivalent with declared losses | |
| `07-higher-order-types` | Equivalent with declared losses | |
| `invalid-01-endurant-types` | Reject with exactly `OG-UFO-KIND-SUPERTYPE` and `OG-UFO-RIGID-UNDER-ANTIRIGID`. Emit no graph. | Preserve the frozen invalid-01 witnesses in diagnostic projection and re-admission. |
| `invalid-07-higher-order-types` | Reject with exactly `OG-UFO-PARTITION-DISJOINT`. Emit no graph. | Preserve the frozen invalid-07 witnesses in diagnostic projection and re-admission. |

Every row can have serialization and source-document losses. For both negative
rows use a separately labelled `enforceRules: false` run to generate diagnostic
Turtle and verify its re-admission and re-emission with the same contract. Their
frozen validator failures or inconsistencies must remain detectable. Success
means exact guarded refusal and preservation of the expected diagnostic
behavior. Loss of an invalidity witness always fails. Passing the two negative
rows counts as two expected-rejection passes and zero valid admissions.
The pinned `invalid-07-with-instantiation` control runs with the installed
NINE-1 expectations. It is outside the nine-case round-trip denominator.

## Typed loss register

These are expected representation boundaries, not observations from a run. A
row permits only the named source detail. The check must list actual occurrences
by case, source element or instance ID and field pointer with the loss ID and
the surviving target terms or absence. A report also lists unapproved losses
and separately typed failures. Never infer a loss from a command failure alone.
Round-trip evidence counts each source-level loss once, at the boundary where
it occurs. The RDF comparison has no loss allowances.

| Loss ID and type | Affected cases and source detail | Required retained observation |
| --- | --- | --- |
| `N2-DOCUMENT-METADATA`, source document metadata | All nine. Project identity, exchange schema metadata, authorship, editorial metadata and authoring layout, array placement and source-only labels or annotations with no GEX-MAP projection. | Original input bytes and digests still identify that information. Projected RDF annotations and RDF collection ordering remain invariant. |
| `N2-SOURCE-IDENTITY`, authoring structure | All nine where present. Source IDs, separate relation end or generalization record IDs, supplied direction expressed by end ordering versus an invariant semantic direction, and IDs of anonymous individuals or relations directly encoded using a gUFO property. | Named target IRIs, edge direction, explicit endpoint and typed assertions survive. Source IDs remain available from the source and crosswalk evidence. |
| `N2-NATURE-ENCODING`, source distinction | Cases using `restrictedTo`. The original restriction array or class stereotype spelling can be unrecoverable where GEX-MAP encodes it by gUFO nature, superclass or metaclass, including event classes in 05 and 06. The literal `isExtensional` custom property of `class:fleet` in 02 is encoded by the collection nature. | Preserve all encoded gUFO types, collection nature and hierarchies. |
| `N2-PARTHOOD-MARKER`, source constraint encoding | 02, 04, 05 and 06. Exact OntoUML `aggregationKind` field is unavailable when represented via the typed directional parthood predicate. The direct relations `relation:sub-collection-of` (02) and `relation:heart-of` (06) have unspecified bounds, which stay unspecified. | Retain direction, projected properties, endpoints and stated OWL restrictions. No allowance for missing stated cardinality. |
| `N2-READONLY-END`, omitted source constraint | 02, the three `property:is-{ethanol,distillate,benzene}-portion-of:source` ends. 05, `property:participant-of:source`. The OntoUML `isReadOnly: true` flag has no GEX-MAP OWL projection. | Preserve the relationship and constraints actually represented by the emitted RDF and the pinned ontology. |
| `N2-GENSET-RECORD`, authoring structure | 01, 05, 07, invalid-01 and invalid-07. Source set IDs, member order where encoded by unordered axioms, and unset versus false completeness where the mapping expresses no closure. | Asserted generalizations, disjointness, categorization and partitions survive. Invalid-07's incompatible extension remains detectable. |
| `N2-DATATYPE-DECLARATION`, source distinction | 03 and 06, built-in-XSD `datatype` declarations where projected directly as XSD IRIs. An OntoUML declaration ID is unavailable from that reference. | Preserve exact datatype IRI and literal lexical value. |
| `N2-PARTICIPATION-BOUND-ORIGIN`, constraint provenance | 05, the source-asserted `1` at `property:participant-of:source`. The projection uses direct `gufo:participatedIn` and the bound follows from the pinned ontology's qualified cardinality on `gufo:Participation`. | Preserve the participation type and the bound under the pinned ontology. Loss of that bound's meaning fails. |

Case 06's qualified situations are records in the instance file, as frozen in
NINE-1. This profile requires their typed facts and temporal terms to survive;
it gives no loss allowance for reconstructing a different situation or dropping
a participant, temporal value or explicit qualification. The NINE-1 classified
differences from upstream Turtle remain separately labelled as source modeling
differences. They do not excuse a round-trip loss.

## Evidence and publication

For each case retain the exact source commit, executable SHA-256, profile SHA-256,
input/tool digests, commands, raw outputs, separate stage verdicts, typed losses,
and comparison receipts. Bind generated Turtle, admitted candidate and re-emitted
graph independently by digest. For installed Linux retain the extracted archive
digest, executable digest and native OS/architecture. Run the frozen NINE-1
suite on that executable and report it separately from the round-trip counts.
Publication records each failure and any unexecuted operation, and carries
Max's recorded decision when made.
