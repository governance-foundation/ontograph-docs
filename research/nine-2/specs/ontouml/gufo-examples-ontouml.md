# gUFO usage examples from OntoUML: profile `ontograph.gufo.ontouml-examples.v1`

Status: candidate, Milestone 1 (examples 01, 02, 07 and invalid 01/07) and
Milestone 2 (03 qualities, 04 relators, 05 events, 06 situations). Not
reviewed by NEMO. Not a claim of OntoUML-validator parity or of comprehensive
conformance.

## Purpose

Answer the request "valid and invalid OntoUML test cases with the expected gUFO
output" with a real transformation: OntoGraph reads an OntoUML model it was
given, applies its own UFO rules, and writes gUFO. The published upstream Turtle
(nemo-ufes/gufo `examples/*/ontology.ttl` at `f412254`) is used only afterwards,
as a comparison target. It is never an input to the projector.

## Inputs (GEX-IN)

- `GEX-IN-001` The model is an OntoUML schema 1.0.2 `Project`. It must pass the
  existing `ontouml-exchange-normalize` admission (exchange valid, normalized,
  zero reference-integrity findings) before anything else runs.
- `GEX-IN-002` Instance data is an OntoGraph-specific JSON file
  (`ontograph.gufo.ontouml-examples.instances.v1`) bound to the Project id.
  OntoUML has no instance level; this file is not OntoUML and every report says so.
- `GEX-IN-003` The suite fixtures in `fixtures/gufo-examples-ontouml/` are
  authored from the prose and pitfall sections of the upstream example pages,
  recorded per case in `cases.v1.json`. A lint fails if any input contains a gUFO
  IRI, a gUFO CURIE or Turtle syntax.

## Rules (GEX-RULE)

- `GEX-RULE-001` UFO rules are evaluated by `ontouml_ufo_rules` and reported as
  findings with rule id, severity, source element, JSON pointer, related
  elements and UFO justification. Implemented rules: `OG-UFO-SORTAL-IDENTITY`,
  `OG-UFO-KIND-SUPERTYPE`, `OG-UFO-RIGID-UNDER-ANTIRIGID`,
  `OG-UFO-NONSORTAL-UNDER-SORTAL`, `OG-UFO-NATURE-COMPATIBLE`,
  `OG-UFO-GENERALIZATION-CYCLE`, `OG-UFO-CATEGORIZER-TYPE`,
  `OG-UFO-PARTITION-DISJOINT`, `OG-UFO-STEREOTYPE-NATURE` (a stereotype that
  fixes a nature admits only it in `restrictedTo`: «kind» functional-complex,
  «collective» collective, «quantity» quantity, «relator» relator, «quality»
  quality, «mode» intrinsic-mode or extrinsic-mode, «event» event,
  «situation» situation, «type» type; base sortals and non-sortals are not
  checked by it), `OG-UFO-INSTANTIATION-GENSET` (Carvalho, Almeida &
  Guizzardi, CAiSE 2016, §4, Table 3: for an «instantiation» relation from a
  base type to a higher-order type and a generalization set of that base type
  categorized by that higher-order type, a target-end upper bound of 1 with an
  overlapping set, or a lower bound of 0 with a complete set, is invalid; the
  finding is on the generalization set. Only the four multiplicities Table 3
  classifies are checked (`1`, `0..1`, `1..*`, `0..*`/`*`); an unstated
  cardinality states nothing, and a categorizer without an «instantiation»
  relation is left to `OG-UFO-PARTITION-DISJOINT`).
- `GEX-RULE-002` The rules are profile-independent: the `ontouml-ufo-rules`
  command evaluates them over any admitted Project, and
  `ontouml-composition-project` evaluates them under every source-composition
  profile (v1-v7) right after admission, before any profile-specific check. An
  `error` finding stops composition with category `validation`, message
  `composition source violates UFO rules (<rule ids>)` and the findings in the
  diagnostic `details` (`--diagnostic-format json`): `ruleSet`, and per finding
  `ruleId`, `severity`, `sourceRef`, `sourcePointer`, `relatedRefs`, `message`,
  `justification`. The pointer locates the subject or a related element.
  Warnings do not change composition reports (their digests are bound).
  One profile exception: source-composition v4 maps «kind» restricted to
  exactly `collective` or `quantity` as its own encoding of those natures, so
  `OG-UFO-STEREOTYPE-NATURE` does not block that encoding under v4.
- `GEX-RULE-003` With `enforceRules: true`, any `error` finding gives status
  `rejected` and no gUFO. With `enforceRules: false` (negative tests only) the
  findings are still reported and the gUFO is written so external validators
  can be run on it.
- `GEX-RULE-004` A construct with no mapping yields an `OG-GUFO-UNSUPPORTED`
  finding. It is never dropped silently: a report with any finding that does
  not block has status `projected-with-findings`; status `projected` means
  zero findings.

## Mapping (GEX-MAP)

- `GEX-MAP-001` IRIs: policy `name` uses `<base><local name>`, where the local
  name is the element name with characters outside `[A-Za-z0-9_-]` removed.
  Policy `id` uses percent-encoded ids. The base defaults to the Project
  `namespace`. Every projected element's id → IRI mapping is reported.
  Collisions and missing names are error findings.
- `GEX-MAP-002` Classes: `kind, subkind, role, phase, category, mixin, roleMixin,
  phaseMixin` map to `owl:Class` plus the gUFO metaclass of the same name. A class
  with no class supertype also gets the gUFO nature from `restrictedTo`:
  - `functional-complex` → `FunctionalComplex`
  - `quantity` → `Quantity`
  - `collective` with tagged value `isExtensional` false/true/absent →
    `VariableCollection`/`FixedCollection`/`Collection`
  - several object natures → `Object`

  `type` → `owl:Class`, `rdf:type gufo:Type`, `rdfs:subClassOf gufo:Type`.
  `enumeration` → `owl:equivalentClass [owl:oneOf (literals)]`, and each
  literal is `rdf:type` its enumeration. With `emitLabels` (default true) every
  minted IRI, literals and individuals included, gets `rdfs:label "<name>"@en`.
- `GEX-MAP-003` Kinds with the same nature are pairwise disjoint (UFO: an
  individual instantiates exactly one kind). Disjoint generalization sets are
  projected the same way:
  - two members: the later member `owl:disjointWith` the earlier one, in source order;
  - three or more: `owl:AllDisjointClasses`.
- `GEX-MAP-004` A categorizer types every specific class. With a disjoint and
  complete set it projects to `gufo:partitions`, otherwise `gufo:categorizes`.
  Completeness without a categorizer is reported as unsupported.
- `GEX-MAP-005` Relations:
  - `componentOf`, `memberOf`, `subCollectionOf`, `subQuantityOf` and
    `historicalDependence` map to the gUFO properties of the same meaning.
  - Parthood runs part → whole. The whole end is the end with aggregationKind
    COMPOSITE or SHARED.
  - A named relation becomes an `owl:ObjectProperty` sub-property with domain and
    range. A named parthood sub-property is also irreflexive and asymmetric.
  - An unnamed stereotyped relation uses the gUFO property directly and adds no
    domain, range or characteristics; only the dependence relations get
    class-level multiplicities (GEX-MAP-012).
  - Multiplicities: an object end with an upper bound of 1 makes the property
    functional. A lower bound above 0 gives a minimum qualified cardinality.
    Subject-end bounds give inverse qualified cardinality restrictions on the
    object class.
- `GEX-MAP-006` Instance data:
  - Individuals are typed only by the classes listed for them.
  - Links follow the relation's projected direction, and their endpoints must
    instantiate the end classes.
  - Attribute values may have a class subject only when that class is
    categorized by the attribute's owner type.
  - Anti-rigid classifications are snapshot `rdf:type` assertions with no
    temporal qualification.

- `GEX-MAP-007` Moments and dependence:
  - Ultimate sortals of every nature (`kind`, `collective`, `quantity`,
    `quality`, `mode`, `relator`) are `gufo:Kind`; `restrictedTo` `quality`,
    `intrinsic-mode`, `extrinsic-mode`, `relator` give the gUFO nature
    `Quality`, `IntrinsicMode`, `ExtrinsicMode`, `Relator`. Identity providers of
    the same nature are pairwise disjoint (GEX-MAP-003).
  - `characterization`, `mediation` and `externalDependence` map to
    `gufo:inheresIn`, `gufo:mediates` and `gufo:externallyDependsOn`. The subject
    is the one end typed by a moment class (`restrictedTo` within quality,
    intrinsic-mode, extrinsic-mode, relator), whatever the end order. A
    `characterization` whose ends are both moments relates a feature to a
    bearer that is itself a moment (a quality of a mode or a relator): the
    subject is the one end typed by a quality or intrinsic mode, and between a
    quality and an intrinsic mode, the quality. Otherwise
    `OG-GUFO-DEPENDENT-END` (error).
- `GEX-MAP-008` Quality values:
  - A `datatype` class with no attributes named after an XSD datatype is that
    XSD datatype (no class, no IRI).
  - Attributes owned by a quality: XSD-typed → `owl:DatatypeProperty`
    sub-property of `gufo:hasQualityValue`; enumeration- or structured-datatype
    typed → `owl:ObjectProperty` sub-property of `gufo:hasReifiedQualityValue`.
    Those enumerations and datatypes are quality-value types:
    `rdfs:subClassOf gufo:QualityValue`.
  - XSD-typed attributes of a quality-value type are sub-properties of
    `gufo:hasValueComponent`. A structured datatype that is not a quality-value
    type is unsupported.
- `GEX-MAP-009` Instance file additions: an individual with `anonymous: true`
  is a blank node (no IRI, mapping or label); an attribute value has exactly one
  of `valueRef` (enumeration literal or individual of the attribute type) or
  `valueLiteral` (lexical form, typed by the attribute's XSD datatype; an
  invalid lexical form is `OG-GUFO-LITERAL-VALUE`).
- `GEX-MAP-010` Aspect parthood: an unstereotyped relation with one whole end
  (aggregationKind COMPOSITE or SHARED) whose two ends are both typed by moment
  classes maps to `gufo:isAspectProperPartOf`, part → whole (e.g. the rights and
  duties of a relator). Unnamed, it is used directly.
- `GEX-MAP-011` Relationship types: a `material` relation is also typed
  `gufo:MaterialRelationshipType`, a `comparative` one
  `gufo:ComparativeRelationshipType`. A `derivation` relation (properties[0]
  typed by the derived relation, properties[1] by its truthmaker) gives
  `<derived> gufo:isDerivedFrom <truthmaker>`; it is valid only from a
  `material` relation to a `relator` class or from a `comparative` relation to a
  `quality` class, otherwise `OG-GUFO-DERIVATION` (error). A derivation gets no
  IRI.
- `GEX-MAP-012` Unnamed `characterization`, `mediation` and
  `externalDependence` relations state their multiplicities as class-local
  qualified cardinality restrictions on the gUFO property (exact when lower =
  upper, else minimum and/or maximum; subject-end bounds via `owl:inverseOf`),
  never as global characteristics such as functionality. Unnamed parthood and
  historical dependence get none: their gUFO properties are transitive, hence
  not simple, and OWL 2 DL forbids cardinality restrictions on them.
- `GEX-MAP-013` Temporal values (instance file `temporalValues`): `property` is
  one of `hasBeginPointInXSDDate`, `hasEndPointInXSDDate` (xsd:date) or
  `hasBeginPointInXSDDateTimeStamp`, `hasEndPointInXSDDateTimeStamp`
  (xsd:dateTimeStamp, timezone required); the subject must be an individual of
  the file. An unknown property or invalid lexical form is
  `OG-GUFO-TEMPORAL-VALUE` (error).
- `GEX-MAP-014` Events:
  - An `event` class (`restrictedTo` `event`) is an `owl:Class` with no gUFO
    metaclass; without a superclass it is `rdfs:subClassOf gufo:Event`. An event
    class at the part end of a `participational` relation is a participation
    type: `rdfs:subClassOf gufo:Participation`.
  - `participational`, and an unstereotyped part-whole relation between two
    event classes, map to `gufo:isEventProperPartOf` (part → whole).
  - `participation`, `manifestation`, `creation` and `termination` map to
    `gufo:participatedIn`, `gufo:manifestedIn`, `gufo:wasCreatedIn` and
    `gufo:wasTerminatedIn`; the subject is the one end not typed by an event
    class, otherwise `OG-GUFO-EVENT-END` (error).
  - `historicalDependence` between events maps to `gufo:historicallyDependsOn`
    (GEX-MAP-005), subject = properties[0].
- `GEX-MAP-015` Situations:
  - A `situation` class (`restrictedTo` `situation`) is an `owl:Class` with no
    gUFO metaclass; without a superclass it is `rdfs:subClassOf
    gufo:Situation`. `bringsAbout` (event → situation) maps to
    `gufo:broughtAbout` and `triggers` (situation → event) to
    `gufo:contributedToTrigger`, whatever the end order; otherwise
    `OG-GUFO-EVENT-END` (error).
  - gUFO's five temporary situation kinds have no OntoUML class counterpart.
    They are instance-file individuals with empty `classRefs` and a `situation`
    record of one `kind`, using only that kind's fields:
    - `qualityValueAttribution` (`bearerRef`, `qualityTypeRef`, and
      `valueLiteral` + `valueDatatypeRef` or `valueRef`):
      `gufo:QualityValueAttributionSituation`, `gufo:concernsQualityType`,
      `gufo:concernsQualityValue` (typed literal) or
      `gufo:concernsReifiedQualityValue`, bearer
      `gufo:standsInQualifiedAttribution`. The quality class must characterize
      a class the bearer instantiates.
    - `temporaryInstantiation` (`instanceRef`, `typeRef`):
      `gufo:concernsNonRigidType`, instance
      `gufo:standsInQualifiedInstantiation`. The type must be anti-rigid or a
      mixin, and the instance must instantiate the type's kinds.
    - `temporaryParthood` (`partRef`, `wholeRef`, `relationRef`):
      `gufo:concernsTemporaryWhole`, part `gufo:standsInQualifiedParthood`. The
      relation must be a part-whole relation whose part and whole classes the
      individuals instantiate.
    - `temporaryConstitution` (`constituentRef`, `constitutedRef`):
      `gufo:concernsConstitutedEndurant`, constituent
      `gufo:standsInQualifiedConstitution`. Both must be objects.
    - `temporaryRelationship` (`relationRef`, `sourceRef`, `targetRef`):
      `gufo:concernsRelationshipType` (the relation's property), source
      `standsAs<End>` (or `gufo:standsInQualifiedRelationship`), situation
      `concerns<End>` (or `gufo:concernsRelatedEndurant`) target. The relation
      must be a named `material` or `comparative` relation.
    - Any kind: `broughtAboutByRef` (an event individual,
      `gufo:broughtAbout`) and `contributedToTriggerRefs` (event individuals,
      `gufo:contributedToTrigger`).
  - Any violation is `OG-GUFO-SITUATION` (error). Begin and end points use
    `temporalValues` (GEX-MAP-013).
- `GEX-MAP-016` A named end of a named `material` or `comparative` relation
  gives a role-specific qualified relationship property: the subject end
  `standsAs<EndName>` (`rdfs:subPropertyOf gufo:standsInQualifiedRelationship`,
  domain the end class), the object end `concerns<EndName>`
  (`rdfs:subPropertyOf gufo:concernsRelatedEndurant`, range the end class).
  This naming is an OntoGraph convention following the gUFO usage examples.

## Evidence (GEX-EV)

`scripts/run_gufo_examples_ontouml.py` runs each case through the installed CLI
and then:
- diffs the output against upstream after IRI mapping, putting every
  non-matching triple in a reason from a fixed list;
- runs gufoshapes (pyshacl, as the upstream test suite does) and Pellet
  (owlready2, as upstream does) on OntoGraph's own output;
- with `--jena-home`/`--jena-java`, also runs gufoshapes through OntoGraph's
  pinned Apache Jena 6.2.0 route (`gufo-shacl-sparql`, see
  `pinned-shacl-sparql.md`) on the same data (gufo.ttl + output, one Turtle
  file under the run directory) and shapes (gufoshapes.ttl at the gUFO pin);
  the run fails unless Jena executes, persists and reloads, and its verdict
  and result rows (focus node, constraint component, path, value, message)
  equal pyshacl's as multisets. The one normalisation: SPARQL-constraint
  messages substitute IRIs as `<iri>` in Jena and `iri` in pyshacl;
- reruns the applicable frozen oracles;
- runs a rename-mutation check;
- after the reason rules, re-examines unclassified rows: blank-node
  structures isomorphic on both sides are `STRUCTURALLY-EQUAL`; an upstream
  structure or fact that OntoGraph's output plus gufo.ttl entails (Pellet, via
  OntoGraph's pinned bridge) is `ENTAILED-BY-ONTOGRAPH`;
- records that the projector never read the upstream Turtle.

`scripts/oracle_gufo_examples_ontouml.py` is an independent Python
implementation of GEX-MAP that recomputes the expected graph from the model and
instance JSON only and checks the CLI output against it (non-disjointness
triples isomorphic; disjoint class pairs equal; disjointness form per group).

## OntoGraph extensions (GEX-EXT)

Extensions are OntoGraph-specific additions to the example models. They are
not upstream examples, not acceptance cases, and are never compared with
upstream Turtle; the acceptance cases above stay aligned to upstream.

- `GEX-EXT-000` Extensions live in `fixtures/gufo-examples-ontouml-extensions`
  (manifest `extensions.v1.json`, written by
  `scripts/author_gufo_examples_ontouml.py`, `upstreamAligned: false`) and are
  checked by `scripts/run_gufo_examples_extensions.py`: rules enforced with no
  finding, deterministic output, the statements the extension must produce,
  every triple of the extended acceptance case kept except the ones it
  restates, gufoshapes plus the extension shapes through pyshacl and the Jena
  route (both must agree), Pellet consistency, Pellet inconsistency probes, and
  entailment claims through the pinned Pellet bridge.
- `GEX-EXT-001` Temporal order (Allen's *before*). gUFO (pin `f412254` and
  master `fa89632`) has no temporal-order property: there is no `gufo:before`;
  the gUFO overview points to OWL-Time for Allen relations between reified
  instants, while the examples use `gufo:hasBeginPointInXSDDate` and siblings.
  OntoUML 2 has no temporal-order stereotype either. A named binary relation
  with no stereotype, both ends typed by event classes, and
  `customProperties.ontographTemporalRelation = "before"` projects to an
  `owl:ObjectProperty` with its domain and range (as any named relation) and
  `rdfs:subPropertyOf ogx:before`, where `ogx:` is
  `https://ontograph.dev/ns/gufo-ext#`. `ogx:before` is declared in the output
  as an `owl:ObjectProperty`, `owl:AsymmetricProperty` and
  `owl:IrreflexiveProperty` with domain and range `gufo:Event`: *x before y*
  means x ends before y begins. It is a strict order but is not declared
  transitive, because OWL 2 DL does not allow a transitive (non-simple)
  property to be asymmetric or irreflexive. Any other value, a stereotype, a
  missing name, or a non-event end is the error `OG-GUFO-TEMPORAL-RELATION`.
- `GEX-EXT-002` `fixtures/gufo-examples-ontouml-extensions/ontograph-temporal-shapes.ttl`
  (SHACL-SPARQL) reports an event that is before another event while its
  begin or end date (`gufo:hasBeginPointInXSDDate`,
  `gufo:hasEndPointInXSDDate`) is after the other's begin date. At date
  granularity equal dates are not a violation. OWL cannot compare the dates,
  so this is the only check of the dates; Pellet checks the order itself
  (asymmetry, irreflexivity).
- `GEX-EXT-003` `05-events-ordering-ext` extends `05-events`: `occursBefore`
  (SemiFinal to Final, `ogx:before`), with both semi-finals before the final;
  the historical dependence of the final on the semi-finals is named
  `dependsOnSemiFinal` with the semi-final end `2`, so it projects as a
  sub-property of `gufo:historicallyDependsOn` with domain, range and
  `owl:minQualifiedCardinality 2` (the projector states no maximum above one,
  GEX-MAP-005); the acceptance case states `gufo:historicallyDependsOn`
  directly, and those two instance triples are the only ones the extension
  restates. The semi-final dates (14 and 15 July 2026) are illustrative; the
  upstream page dates only the final. `invalid-05-events-ordering-ext` dates
  semi-final 2 on 21 July, after the final it occurs before: the extension
  shape reports exactly that pair, gufoshapes conforms, and Pellet finds the
  graph consistent (the dates are invisible to OWL).

Latest run (`ext-run-a`): both extension cases pass all twelve checks; 113
triples each (`05-events` has 86: the extension restates 2 and is 27 triples
larger net); the invalid case
has exactly one extension violation (SemiFinal2 / Final2026) in pyshacl and
Jena; Pellet: consistent, both probes inconsistent, entailment claims 3/3.

## Reference cross-check with Tonto (GEX-REF)

- `GEX-REF-001` The reference tool is NEMO's Tonto (`tonto-language` 0.9.4,
  npm, installed under `.tmp/`; never vendored). The Visual Paradigm plugin
  was not used: it needs the VP desktop application and a manual export, and
  Tonto ships an independent gUFO exporter and UFO checker as a CLI.
- `GEX-REF-002` `scripts/ontouml_to_tonto.py` writes the same `model.json`
  OntoGraph reads as a one-file Tonto ontology. The adaptation is syntactic;
  its documented choices are the Tonto names of stereotypes, `mode` split by
  `restrictedTo`, `derivation` as `derivedFrom`, diamond for a non-NONE
  aggregation end, `isReadOnly` as `const`, an unspecified cardinality as
  `[0..*]` except the two bounds UFO fixes (characterization bearer `[1]`;
  mediated or externally depended-on end `[1..*]`), and a categorizer also
  written the way Tonto reads cross-level links (as its official
  higher-order-types fixture does): every specific of a categorized set
  `(instanceOf <categorizer>)`, and for a disjoint, complete categorized set
  `@instantiation relation <general> [0..*] -- [1] <categorizer>`. That
  restates the OntoUML categorizer (the specifics are its instances; disjoint
  and complete is MLT *partitions*) and is skipped when the model already has
  the «instantiation» relation.
- `GEX-REF-003` `scripts/tonto_reference_gufo_examples.py` runs `tonto check`
  on every case and, where Tonto reports no error, `tonto gufo
  --direct-specializations`; it compares the term level (classes and
  properties, not individuals) with OntoGraph's output from a harness run:
  gUFO metatypes, named `rdfs:subClassOf`, and disjoint pairs
  (informational). It reads no upstream Turtle and does not change the harness
  verdict.
- `GEX-REF-004` Results are evidence, not acceptance criteria: a Tonto rejection
  or a term-level difference is reported with its reason, never patched over
  in the adapter or in the fixtures.
- `GEX-REF-005` A Tonto error that was reviewed and is kept is recorded in
  `fixtures/gufo-examples-ontouml/tonto-reviewed-differences.v1.json` (case,
  codes, subject classes, decision, who decided, when, rationale). The report
  lists it under `reviewedErrors` with that decision and every other error
  under `openErrors`; `tontoAccepts` stays Tonto's own verdict, and a case with
  any error still has no class-level comparison (Tonto exports nothing).
- `GEX-REF-006` Policy (Max Barrass, 2026-11-25): the OntoUML models follow
  published OntoUML/UFO constraints only, never Tonto's or OntoGraph's own
  interpretation. A model changes only where published OntoUML/UFO requires
  it; every Tonto divergence is recorded in the reviewed-differences file
  with the Tonto source (`packages/language/src`, file:line at Tonto
  `0465291`, v0.9.4) and the published basis, and is not adopted.

Latest run (Tonto 0.9.4, OntoGraph run `al-run-a`, Tonto run `al-tonto-a`; first run `m2-run-06e`):

| Case | Tonto check | Metatypes (matched / OG-only / Tonto-only) | Specializations | Disjoint pairs |
| --- | --- | --- | --- | --- |
| 01 | accepts | 11 / 0 / 0 | 11 / 0 / 0 | 1 / 2 / 0 |
| 02 | rejects: `sub-collection-multiplicity` (reviewed: Tonto interpretation; earlier runs also `relation-end-nature-mismatch` x5 and `quantity-part-not-essential` x3, fixed) | not exported | | |
| 03 | accepts | 6 / 0 / 2 | 8 / 0 / 0 | 6 / 0 / 9 |
| 04 | accepts | 10 / 1 / 1 | 10 / 0 / 0 | 8 / 0 / 20 |
| 05 | rejects: `stereotype-cannot-specialize` x2, `genset-stereotype-cannot-specialize` x2 (reviewed: Tonto interpretation; `participational-portion-multiple-participants` fixed) | not exported | | |
| 06 | accepts | 8 / 1 / 3 | 10 / 0 / 0 | 4 / 0 / 24 |
| 07 | accepts (no `partition-instances-not-disjoint` warning) | 4 / 1 / 1 | 5 / 0 / 1 | 3 / 0 / 1 |
| invalid 01 | rejects: `stereotype-cannot-specialize` (Manager kind under Employee role) | not exported | | |
| invalid 07 | rejects: `genset-contradicts-instantiation` (reviewed: expected rejection, Tonto's reason), and warns `partition-instances-not-disjoint` (Lion / Tiger) | not exported | | |

Reasons for every difference:
- Relationship-type IRIs: Tonto names a relation `Source.name`
  (`Employee.employedBy`, `Patient.heavierThan`), OntoGraph `name` (GEX-MAP-001);
  same metatype (04, 06: the one OG-only and one Tonto-only row each).
- Tonto types datatypes and enumerations `gufo:AbstractIndividualType` (03, 07)
  and an enumeration `rdfs:subClassOf gufo:QualityValue` (07); OntoGraph and
  upstream do not.
- Tonto types event classes `gufo:EventType` (06); OntoGraph and upstream
  state only `rdfs:subClassOf gufo:Event`.
- OntoGraph types a «type» class `gufo:Type` (07, as upstream); Tonto 0.9.4
  states only `rdfs:subClassOf gufo:Type` for it (which OntoGraph also states).
- Disjointness: OntoGraph states phase and phase-mixin partitions disjoint (01,
  as upstream); Tonto omits disjointness between anti-rigid types ("can hold at
  different times") and adds `owl:AllDisjointClasses` over all ultimate sortals
  of a model and over higher-order/first-order pairs (03, 04, 06, 07).
- 02: the first run found that the fixture gave the collective and the
  quantities the stereotype `kind` with `restrictedTo` `collective`/`quantity`;
  OntoUML 2 and Tonto reserve `kind` for functional complexes. Fixed: Fleet is
  «collective», the quantities «quantity» (OntoGraph's output is
  byte-identical, since projection follows `restrictedTo`), and the new rule
  `OG-UFO-STEREOTYPE-NATURE` rejects the old form. The second run found the
  three sub-quantity part ends not read-only; quantities are extensional, so
  every sub-quantity is an essential part, and the ends are now
  `isReadOnly: true` (OntoGraph's output is unchanged: GEX-MAP has no OWL
  counterpart for a read-only end). Open: Tonto requires the sub-collection
  part end to be exactly one (`sub-collection-multiplicity`), but the
  relation is Fleet-to-Fleet, and with `[1]` there Tonto reports
  `parthood-descends-forever` instead (every fleet would contain a fleet, so
  no finite model, since parthood is irreflexive). Tonto's two rules cannot
  both hold on a sub-collection relation from a kind to itself, so the part
  end stays unspecified. Reviewed (Max Barrass, 2026-11-25): keep the
  optional Fleet-to-Fleet sub-collection. `sub-collection-multiplicity`
  (`validation/parthood-meta-checks.ts:156`, citing Guizzardi 2005 section 8.3)
  and `parthood-descends-forever` (`validation/ufo-checks.ts:193`) are jointly
  unsatisfiable for a same-type sub-collection, and upstream example 02 has
  `ElectricSubfleet` as an individual (`:ElectricSubfleet a :Fleet ;
  gufo:isSubCollectionOf :CityWheelsFleet`), so the relation is Fleet to Fleet
  in the published example. Even an exact bound would not change OntoGraph's output:
  parthood is not a simple property in OWL 2 DL and gets no cardinality
  restriction (GEX-MAP-005).
- 05 (reviewed, kept): Tonto treats `event` as an ultimate sortal that only
  base sortals may specialize, so it rejects `SemiFinal`/`Final` «event»
  specializing `Match` «event» (`stereotype-cannot-specialize`,
  `genset-stereotype-cannot-specialize`). Decision (Max Barrass, 2026-11-25):
  keep the model; «subkind» is an endurant sortal stereotype in OntoUML/UFO,
  upstream gUFO example 05 models them as event types under Match, and the
  rejection is a Tonto interpretation (`validation/stereotype-model.ts:215`,
  `validation/classifier-checks.ts:209`, `validation/genset-checks.ts:147`; a
  deliberate Tonto choice that diverges from the OntoUML VP plugin's stereotype
  table). Fixed, because published UFO requires it:
  `participational-portion-multiple-participants`
  (`validation/relation-nature-checks.ts:297`). A participation depends on a
  single object (UFO-B; `gufo.ttl` gives `gufo:Participation` an
  `owl:qualifiedCardinality 1` on inverse `gufo:participatedIn` onClass
  `gufo:Object`; the 05 page says "exactly one participating object"), so the
  Player end of the participation in `MatchParticipation` is now `1` and
  read-only, as in Tonto's own events fixture. OntoGraph's 05 output is
  unchanged (86 triples, isomorphic): the relation is unnamed and projects
  as `gufo:participatedIn`, whose cardinality gUFO itself states.
- 07 and invalid 07: Tonto reads a partition only from `@instantiation [1]`
  plus `instanceOf` (`validation/mlt-checks.ts:440`,
  `utils/mlt-graph.ts:46-162`), not from a generalization-set categorizer, so
  earlier runs missed the invalid-07 pitfall. The adapter now restates the
  categorizer in that form (GEX-REF-002; models unchanged). Tonto then warns
  `partition-instances-not-disjoint` on invalid 07 (Lion and Tiger) and not on
  07, and rejects invalid 07 with `genset-contradicts-instantiation`
  (`validation/mlt-checks.ts:338-351`): it reads the non-disjoint set
  `TigerAddedLater` as overlapping, and an overlapping set contradicts the
  `[1]` of the partition. Re-checked on 2026-11-27, this is the published
  reading: in UML 2.5.1, `isDisjoint = false` is the `{overlapping}`
  constraint (Table 9.1; §9.9.8.4: "their intersection is not empty"), and
  Carvalho, Almeida & Guizzardi (CAiSE 2016, §4, Table 3) deem an overlapping
  set combined with an instantiation upper bound of one "inconsistent, and
  thus, deemed syntactically invalid". The rejection and its reason are both
  correct. The earlier note that `isDisjoint: false` only leaves disjointness
  unasserted is withdrawn. 07's term-level
  comparison is unchanged. OntoGraph's `OG-UFO-PARTITION-DISJOINT` rejects
  invalid 07 and gufoshapes reports the violation. OntoGraph's own
  `OG-UFO-INSTANTIATION-GENSET` now checks the Table 3 combinations wherever a
  model states an «instantiation» relation. The nine OntoUML models state none
  (the `@instantiation` exists only in the Tonto adapter's restatement), so the
  rule is silent on all nine and invalid 07 stays rejected by
  `OG-UFO-PARTITION-DISJOINT`. With the «instantiation» `[1]` stated
  (`fixtures/ontouml-ufo-rules/table3-instantiation/invalid-07-with-instantiation`),
  OntoGraph rejects the `{Tiger}` set on the same Table 3 ground as Tonto.
