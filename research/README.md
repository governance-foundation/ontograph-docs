# OntoGraph Research

This folder is published at
https://governance-foundation.github.io/ontograph-docs/research/ and is authored
directly in this repository. Product documentation elsewhere on the site is
generated from the ontograph repository's `website/` folder, and the
`research/` subtree is reserved from that generator.

## What the page shows (updated 3 December 2026)

`index.html` leads with a plain description of OntoGraph as an engine for
OntoUML (load models, feed data, query). The claim on this page is limited to
the nine [gUFO usage examples](https://nemo-ufes.github.io/gufo/examples/)
under the [NINE-1](nine-1/) profile: the recorded run projects OntoUML to gUFO
that passes the published checks. Nothing wider is claimed. The gUFO authors
have not reviewed or endorsed this work.

The overview then takes three things in order: how each of the nine examples
played out, what we found (including a short Tonto cross-check note and the
three modelling questions decided by Max Barrass's owner decision), and how we
executed it (architecture, a walkthrough of example 01 from Tonto into a query
on the projected graph, and the dual-verdict format on example 05). The
recorded evidence stays beneath: UFO-rule findings, gufoshapes in pySHACL and
Apache Jena 6.2.0, Pellet consistency, classified differences from the
upstream Turtle (a comparison target only), the portable re-check, and open
questions.

Moved off the overview onto their own pages (old anchors redirect):

- `turtle-check/` — October 2026 Turtle admit-and-regenerate result (808/808),
  not the headline. Old `#turtle-round-trip` redirects here.
- `shared-workspace/` — recorded shared-workspace demo. Old `#existing-demos`
  redirects here.
- `appointments/` — OntoGraph's own appointments case (v2). Old `#own-case`
  redirects here.
- `tonto/` — full Tonto 0.9.4 cross-check notes. Old `#tonto` redirects here.
- `extension/` — example 05 ordering extension. Old `#extension` redirects
  here.

Class diagrams of the nine authored OntoUML models (static SVG, plus Mermaid
source, with a text description in each SVG) are generated from
`ontouml-to-gufo-check/models/` by a generator kept in the private product
repository.

- `ontouml-to-gufo-check/` holds the projection evidence (models, instance
  files, outputs, diffs, findings, oracles, the retained run record, pinned
  gUFO and gufoshapes, `expected.json`, `check.py`), and
  `downloads/ontouml-to-gufo-check.zip` is the same bundle as a ZIP. Run
  `python -m pip install -r requirements.txt && python check.py` inside it.
  `independent-review.json` states honestly that there is no independent
  human ontologist review yet.
- `nine-1/` is the NINE-1 claim page (`index.html`, published at
  `/research/nine-1/`) together with its profile, the expected results frozen
  before the run, the C2-N, C3-N/C4-N and C6-N gate evidence and the check
  scripts, copied from the private ontograph repository. No engine source is
  published. See `nine-1/README.md`. The research overview links to the claim
  in the lead; the old `#nine-1-claim` anchor redirects here.
- `gufo-examples-check/` holds the earlier Turtle round-trip check (upstream
  inputs, regenerated outputs, pinned gUFO and gufoshapes, `expected.json`,
  `check.py`), and `downloads/gufo-examples-check.zip` is that bundle as a ZIP.
- `explorer/` is the read-only viewpoint explorer for the appointment case. See
  `explorer/README.md`.
- `downloads/` also holds the October 2026 technical note, the reproduction
  archive (which needs the non-public OntoGraph runtime) and the recorded
  receipts for that earlier work.
- `evidence-index.json` lists every published artifact with its byte count and
  SHA-256 hash.

## Status and provenance

- The OntoUML-to-gUFO bundle in `ontouml-to-gufo-check/` was regenerated
  from the installed NINE-1 run (ontograph #3810), completed at 3 December
  2026, 02:01:08 Australia/Sydney: a release binary installed outside the
  source checkout. Its outputs are byte-identical to the earlier recorded run
  of 27 November 2026, 07:05:47 Australia/Sydney.
- The recorded Turtle round-trip run is from 9 October 2026 and lives in
  `../evidence/gufo-nine-examples-2026-10-09/`.
- Every review record here is either an automated agent review or a
  self-review. No human ontologist has reviewed this material yet. The
  October `downloads/organisation-independent-review.json` does not cover the
  OntoUML projection.
- The technical note PDF predates the current page. It still carries a "Review
  candidate" header and can only be regenerated from the ontograph repository.
- Receipts under `downloads/reviews/` are historical and are not rewritten.
  `downloads/reviews/explorer/asset-checks.json` predates the 24 November 2026
  edits to `explorer/`.

## Brand assets

`brand/` holds the OntoGraph marks from the November 2026 media pack (small
mark for the 32 px header, favicons, apple-touch icon, primary marks, and the
1200x630 Open Graph card). `fonts/` self-hosts Latin subsets of Gelasio
(headings, wordmark) and Inter (body) under the SIL Open Font License; see
`fonts/OFL-*.txt`. The class diagrams in `diagrams/` are generated and keep
their own system fonts.

## Preview

The pages are static and have no build step. To preview them, serve the
repository root:

```text
python -m http.server 8769
```

Then open http://127.0.0.1:8769/research/.
