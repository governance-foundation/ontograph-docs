# Read-only viewpoint explorer

This explorer shows OntoGraph's own appointments case across conceptual,
organisational and OWL/gUFO views. The case is modelling under revision; see the
[appointments case](../appointments/). The explorer shows the gUFO typing
recorded for the first version of the case and has not been regenerated for the
revised model.

It is a standalone, dependency-free browser page that reads exact copies of the
source case. Source model and instance identity remain separate; selecting a
declared type explicitly changes identity instead of equating a type with its
instance. The 31 identity rows are inspected across the three views, and absent
same-identity rows remain explicit.

## Reader interactions and failure behaviour

- Tabs are keyboard-accessible (arrows, Home and End); every record selection is
  a native button. An accessible table exposes every substantive view record.
- Selection uses stable source IDs, survives view and filter changes, and is
  encoded in the URL for back/forward and deep links. Unknown IDs stay
  unresolved.
- A filter with no match keeps the selection and offers a clear action.
- The inspector shows source pointers and records, identity domain and
  lifecycle, expected generated IRIs, mappings, claim status and gaps.
- Loading verifies every listed asset's byte count and SHA-256 before display,
  then validates source pointers, unique IDs and references. A missing file, a
  digest mismatch or an incompatible reference fails closed with no partial view
  and a retry action. Secure-context Web Crypto is required (HTTPS or localhost).
- The browser issues static asset GETs only. It has no live mode, service
  endpoint, write command or semantic authority.

Generic generated SHACL counts total `gufo:mediates` values, while the source
declares independent class-specific minimum-one mediation constraints. That
validation gap stays visible.

## Assets

`data/manifest.json` is the explorer's asset index (schema
`ontograph.research.explorer-assets.v1`). Each copied file keeps its original
path, exact byte count and digest. Exact source bytes under `data/**` are marked
`-text` in the subtree's Git attributes so that checkout line-ending changes
cannot break the hashes. Data and authored SVG license grants remain
undeclared; the [original case notice](data/case/LICENSE.md) is kept. No
third-party artwork, framework or font is bundled.

The recorded overlay under `data/recorded/` carries the full results, the
valid-case composition report and the generated graph, each with byte hashes. It
supplies neither a canonical revision nor a live connection. If it is omitted,
fixture mode is explicit and no actual outcome is shown.

## Development checks

`check.cjs` is a development-only browser harness that needs Node, Playwright
and its Chromium browser, and a served copy of the pages. It exercises
desktop and mobile selection, tab keyboard controls, cross-view absence, source
and type tracing, filter recovery, browser history, unknown IDs, digest failure
and retry, and missing-manifest failure. These are author checks, not
accessibility certification.
