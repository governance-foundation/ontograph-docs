# M2 Linux cartridge evidence

The Linux runs recorded passing standards checks for all seven sealed
catalogue packages and a separate `ontouml-canon` projection witness. The
published template manifests and their lifecycle wrappers failed installation.
The official canon package installed and activated at its recorded pin.
GA-7 qualification remains open. [M2 programme #2148](https://github.com/governance-foundation/ontograph/issues/2148) ·
[Distribution #2155](https://github.com/governance-foundation/ontograph/issues/2155)

| Cartridge | Lifecycle pass / fail / blocked | Standards pass / fail |
| --- | ---: | ---: |
| `ontouml-canon` | 6 / 0 / 0 | 4 / 0, Batch 039 witness only |
| `business-organisation` | 1 / 2 / 5 | 4 / 0 |
| `core-agents` | 1 / 2 / 4 | 4 / 0 |
| `core-location` | 1 / 2 / 5 | 4 / 0 |
| `core-qualities-measurement` | 1 / 2 / 5 | 4 / 0 |
| `core-resources-objects` | 1 / 2 / 5 | 4 / 0 |
| `core-roles-relators` | 1 / 2 / 5 | 4 / 0 |
| `core-time-events` | 1 / 2 / 4 | 4 / 0 |

The lifecycle run counted each native operation. Each standards row counted
one native template check or canon projection, pySHACL 0.40.2, Apache Jena
6.2.0 SHACL and pinned Pellet 2.3.1 consistency. Each gUFO closure used the
ontology and vendored gufoshapes at `f4122544133544eb4c6c467ba316302ab20b754a`.
The results cover OWL consistency and leave class-by-class satisfiability open.

## Evidence and reproduction

- **Source reconciliation.** The catalogue run reconciled 197 frozen model
  rows, 209 current directories and 5,308 artifacts in the frozen rows.
  The source observation does not confer rights approval. [Receipt](sources/receipt.json) ·
  [Reconciliation script](scripts/reconcile_cartridge_sources.py)
- **Installed lifecycle.** The seven direct template installs returned
  `ONTOGRAPH_MALFORMED_FIXTURE`. Their deterministic wrappers were also
  refused, including `CARTRIDGE_CAPABILITIES_INCOMPLETE`. The native canon
  `0.36.0` package installed, stayed inactive until explicitly activated,
  reopened, and rejected tampering. [Receipt](lifecycle/receipt.json) ·
  [Native operations](lifecycle/portable-operations.json) ·
  [Replay receipt](lifecycle/replay-receipt.json) ·
  [Replay operations](lifecycle/portable-replay-operations.json) ·
  [Lifecycle check](scripts/check_m2_cartridge_lifecycle.py)
- **Standards.** Seven sealed closures and the one installed canon witness
  yielded 32 pass, 0 fail and 0 unexecuted across the recorded checks. The
  setup rejection retained below preceded Jena execution and was corrected
  before the complete runs. [Portable receipt](standards/portable-receipt.json) ·
  [Premises, requests and SHACL results](standards/observations.zip) ·
  [Initial setup rejection](standards/setup-rejection.json) ·
  [Standards check](scripts/check_m2_cartridge_standards.py)
- **Cross-cartridge query.** Business Organisation `MissionaryUnit` and
  `StructuralUnit` reach Core Agents `Organisation` via `OrganisationalUnit`.
  Both answers carry the exact source and projection lineage. `UnlistedUnit`
  returned `unknown`. The installed CLI and loopback API returned identical
  SPARQL evidence from the sealed projection witness. Active-cartridge
  traversal, persisted identity and full CP4 controls remain open. [Receipt](connections/receipt.json) ·
  [CLI](connections/cli.json) · [API](connections/api.json) ·
  [Query](connections/query.rq) · [Witness](connections/projection-witness.ttl) ·
  [Check script](scripts/check_m2_cross_cartridge_query.py)
- **FAMILY.** The two prepared populations projected dated events, temporary
  situations, distinct identifiers for two same-label people, identifier reuse and
  qualified collective membership. The invalid timestamp and invalid
  collective membership were refused as expected. Open gaps include
  unit-bearing values, cross-load identity, modal parthood, subcollection,
  subquantity, situation relations and chronology. [Receipt](family/receipt.json) ·
  [Frozen case inputs](fixtures/m2-family-witnesses/expectations.json) · [Check script](scripts/check_m2_family_witnesses.py)

The [exact sealed template data archive](sealed-template-cartridges.zip)
contains the catalogue and all seven template packages from product source
`cefaeb9f95352be9430aa9153cb6c872b5206d34`. Their manifests declare
CC BY 4.0 and their README files retain sources and attribution. These are
immutable template examples for inspection and native validation. Their
lifecycle installation failed in the recorded candidate.

The test scripts run against the cited product checkout and an independently
extracted, previously built native Linux archive. The publication links
the source and executable digests and includes data, observations and check
scripts. Replay setup and exact arguments are in the respective [lifecycle](https://github.com/governance-foundation/ontograph/blob/a5d054381/docs/acceptance/m2/lifecycle/README.md),
[standards](https://github.com/governance-foundation/ontograph/blob/c754126e6/docs/acceptance/m2/standards/README.md),
[connections](https://github.com/governance-foundation/ontograph/blob/bfbf82381/docs/acceptance/m2/connections/README.md)
and [FAMILY](https://github.com/governance-foundation/ontograph/blob/38e3434b214ca0855e8c9a4ac3a0b51b5f5d6511/docs/acceptance/m2/family/README.md) evidence records.
The portable lifecycle operations replace the two run-directory prefixes with
`$RUN`. The lifecycle receipts retain the original operation digests.

The release activation default is explicit activation or recorded policy
against an exact version and content digest. Connected upgrade, deactivation
and removal are Post-GA, as are domain auto-detection, shadow-connection
generation, the fog view, free-text extraction and live connectors. The
[connection-state contract](https://github.com/governance-foundation/ontograph/blob/cefaeb9f9/specs/cartridges/connection-states.md)
is recorded as **default taken, pending owner confirmation**.

Verify every file against [SHA256SUMS](SHA256SUMS) from this directory with [the publication checker](scripts/check_m2_publication.py).
