# Diagrams of the nine gUFO usage examples

These class diagrams are generated from the authored OntoUML JSON published in
`../ontouml-to-gufo-check/models/`. They are a reading aid, not an upstream
figure and not a claim that OntoGraph currently emits diagrams as a product
command.

The generator lives in the private OntoGraph product repository; only its
outputs are published here.

Each case writes a static SVG (inlined on the research page via `<img>`), a
Mermaid `classDiagram` source (`.mmd`), and the layout the SVG was drawn from
(`.layout.json`: box positions, edge routes and label boxes from ELK, plus the
SHA-256 of the model it was laid out for). Each SVG carries a `<title>` and a
`<desc>` listing its classes, generalisations and relations, which the page
also uses as the image's alt text. No Mermaid
runtime is required to view the page.
