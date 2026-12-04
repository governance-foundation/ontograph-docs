# OntoGraph Research

This folder is published at
https://governance-foundation.github.io/ontograph-docs/research/ and is authored
directly in this repository. Product documentation elsewhere on the site is
generated from the ontograph repository's `website/` folder, and the
`research/` subtree is reserved from that generator.

## The page

`index.html` shows the nine
[gUFO usage examples](https://nemo-ufes.github.io/gufo/examples/) modelled in
OntoUML and projected to gUFO. It states a limited claim (nine examples, one
direction, round trip planned and not claimed, not reviewed or endorsed by the
gUFO authors), then shows how each example played out, class diagrams of the
models, what we found, a short note on the path from a model to a query, the
per-example results table, Gap discovery (`#gap-discovery`) and questions. It
links to the pages below and to the evidence files.

Pages linked from the main page:

- `tonto/` is the Tonto cross-check, the architecture diagram and a worked path
  from a model to a query.
- `extension/` is the example 5 ordering extension.
- `turtle-check/` is the earlier Turtle admit-and-regenerate result (808 of 808),
  which is not the headline.
- `shared-workspace/` is a recorded run with three models in one workspace.
- `appointments/` is OntoGraph's own appointments case, with its questions.
- `details/` covers limits, modelling choices and how the numbers were produced.
- `models/` shows the class diagrams as a standalone page.

Old anchors are mapped by a small script on the main page, for example
`#differences` to `#gap-discovery`. `nine-1/index.html` is a redirect to the
claim on the main page.

## Evidence

- `ontouml-to-gufo-check/` holds the projection evidence: models, instance
  files, outputs, diffs, findings, oracles, the run record, pinned gUFO and
  gufoshapes, and the check script. `downloads/ontouml-to-gufo-check.zip` is the
  same bundle as a ZIP.
- `gufo-examples-check/` holds the earlier Turtle round-trip check, and
  `downloads/gufo-examples-check.zip` is that bundle as a ZIP.
- `nine-1/` holds the profile, expected results and evidence files the claim
  rests on. No engine source is published.
- `diagrams/` holds the class diagrams (static SVG, Mermaid source and layout),
  generated from `ontouml-to-gufo-check/models/` by a generator kept in the
  private product repository.
- `explorer/` is a read-only viewpoint explorer for the appointments case. See
  `explorer/README.md`.
- `downloads/` also holds files for earlier work.
- `evidence-index.json` lists every published artifact with its byte count and
  SHA-256 hash.

## Brand assets

`brand/` holds the OntoGraph marks (small mark for the header, favicons,
apple-touch icon, primary marks, and the 1200x630 Open Graph card). `fonts/`
self-hosts Latin subsets of Gelasio (headings, wordmark) and Inter (body) under
the SIL Open Font License; see `fonts/OFL-*.txt`. The class diagrams in
`diagrams/` are generated and keep their own system fonts.

## Preview

The pages are static and have no build step. Serve the repository root with any
static file server and open `/research/`.
