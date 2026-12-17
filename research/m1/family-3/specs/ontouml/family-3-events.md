# FAMILY-3 Events and situations

This is the frozen structural profile for [#3915][issue] under GA-6.
The §9.4 cartridge mapping is **default taken, pending owner confirmation**.
The [machine-readable profile](family-3-events.v1.json) pins all seven GA
models, the five event-bearing packages, source records, positive and absent
RDF facts, and typed boundaries before execution.

## Frozen structural expectations

| Cartridge | Event classifier and relationship scope |
| --- | --- |
| `core-time-events` | Event specializes the gUFO Event class. Atomic and Complex Event specialize Event and are disjoint. Participation also specializes the gUFO Participation class. Structural and participational parthood remain directed; a Complex Event has the source's minimum of two Event parts through the inverse of `isEventPartOf`. Historical dependence remains a separate relation. |
| `core-roles-relators` | Agent Participation specializes the dependency's Participation class. Agent participation links remain distinct from creation and termination of a Social Relator and preserve their typed endpoints and source bounds. |
| `core-qualities-measurement` | Disposition and Social Relator manifest in the dependency's Event type through two distinct manifestation relationships. |
| `core-resources-objects` | Artefact creation and Resource participation remain distinct relations targeting the dependency's Event type, with their modelled mandatory bounds. |
| `business-organisation` | Training specializes the dependency's Event type. Human Capability's creation can point to Training, with the source's optional singular bound. |

The installed cartridge check must pass model validation, UFO rules and
sealed gUFO regeneration. Independently compare the frozen source records,
exact direction and qualifier classes, explicit numeric bounds,
classification, and the recorded RDF absences. Verify unchanged input
bytes. Core Agents and Core Location are census inputs; their models contain
no declared event class or event-specific relationship in this profile.

## Typed boundaries

- **F3-SITUATION-CORPUS.** The seven sealed GA model files contain no
  Situation classifier, situation population, or `bringsAbout` or `triggers`
  declarations. Situation conformance remains blocked on a cartridge model
  and frozen witnesses. NINE-1's pinned case 06 is a distinct instance-only
  profile.
- **F3-TEMPORAL-FACTS.** The four gUFO begin and end properties for XSD dates
  and timestamps are guidance in the core-time-events README. The tested
  package data has no event population or begin/end facts. No chronology or
  interval reasoning is inferred from a type or relationship declaration.
- **F3-EVENT-ABSTRACTNESS.** Event abstractness is an explicit OntoUML flag.
  The Atomic and Complex Event set has disjointness true and completeness
  unset. Completeness in prose supplies no covering axiom.
- **F3-SOURCE-END-FLAGS.** Read-only flags and original relation ends remain
  in the model. The directed object property and typed cardinality preserve
  the bounded RDF representation.
- **F3-HISTORICAL-DEPENDENCE.** Historical dependence is a declared relation
  between events. Situation chains and temporal-order witnesses require
  separately expressed source data.
- **F3-TEMPORAL-DECOMPOSITION.** The model supplies structural and
  participational event parthood. Dedicated temporal decomposition,
  distinct process classification and Allen relations remain outside the
  frozen GA cartridge pattern.

The evidence binds tool pins, cartridge and executable source commits,
binary and archive digests, native results and exact case inputs. Max's
recorded owner decision governs sign-off.

[issue]: https://github.com/governance-foundation/ontograph/issues/3915
