# FAMILY-2 Qualities and measurement

This is the frozen structural profile for [#3914][issue] under GA-6.
The §9.4 cartridge mapping is **default taken, pending owner confirmation**.
The [machine-readable profile](family-2-qualities.v1.json) pins every model
in the GA cartridge catalog, the two selected package payloads, expected
source records, positive and absence RDF checks, and typed limits before
execution.

## Model-based scope

| Cartridge | Frozen expectations |
| --- | --- |
| `core-qualities-measurement` | Capacity and Salary are distinct quality kinds. Capacity inheres in Capability and Salary inheres in Employment, with one mandatory bearer each. Capability is an intrinsic mode under the Disposition category and inheres in Agent. All three bearing directions, qualifier classes, minimum one restrictions and functional properties remain visible in RDF. |
| `core-location` | Spatial Location is a quality category. Object Location and Person Location are distinct quality kinds with the modelled Physical Object and Person bearers respectively. The sealed RDF retains the four-kind disjointness group over those locations, Capacity and Salary. The four modelled spatial comparative relations remain directed where applicable, retain their endpoint types and are derived from the Spatial Location quality, distinct from material relationships. |

Inspect the exact pinned models and generated gUFO in the cartridge closure.
The installed `cartridge check` must pass and regenerate the sealed artifacts.
Independently confirm the frozen source and RDF patterns. Verify that the
check leaves the input bytes unchanged.

The GA model inventory has quality-typed classes only in these two
cartridges. Business Organisation specializes Capability as Human
Capability. Core Resources and Objects specializes Disposition as Function.
Both are adjacent uses of the intrinsic mode pattern, with no quality-value
attribute on those dependency uses. The rest of the census includes the
agent, role/relator, and event models, whose other dependencies and
characterizations retain their adjacent family boundaries.

## Typed limits

- **F2-BEARER-IMMUTABILITY.** The bearer-end read-only flags are checked in
  the source. The emitted functional property and minimum one restriction
  encode a structural bound rather than an across-time bearer identity rule.
- **F2-QUALITY-STRUCTURE.** The pinned models declare the qualities, not
  value attributes or domain-specific units. Scalar values, reified values,
  currency, coordinates, spatial reference systems and value components
  remain domain extensions. The existing Passenger Capacity fixture is a
  distinct model extension, not evidence in these sealed GA packages.
- **F2-POPULATION-DYNAMICS.** There are no instance files for the selected
  cartridges. Population, value change, dated attribution and continuity
  require instance-level witnesses.
- **F2-COMPARATIVE-LAWS.** Type, endpoints and truthmaker are structural RDF
  assertions. Spatial symmetry, transitivity and exclusion constraints
  lack declarations in these model cases.
- **F2-SOURCE-RECORD-IDENTITY.** The separate source end and derivation IDs
  remain source records. The RDF direction, qualifier, explicit lower
  bound and truthmaker are observable in the sealed graph.
- **F2-ADMISSION-BOUNDARY.** [NINE-2][nine2] observed a failure admitting
  the qualified lower bound on Mass through massOf to Gemstone. This
  profile checks forward projection, with that re-admission failure
  retained under its own profile.

Evidence binds the cartridge snapshot, binary source, archive and executable
digests, gUFO and gufoshapes pin, profile and observed case outcomes. Max's
recorded decision governs sign-off.

[issue]: https://github.com/governance-foundation/ontograph/issues/3914
[nine2]: https://github.com/governance-foundation/ontograph/issues/3904
