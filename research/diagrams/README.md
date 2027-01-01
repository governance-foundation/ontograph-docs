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
SHA-256 of the model it was laid out for).
Generalization sets are drawn as a junction where their generalizations meet, labelled
with the set's name and constraint (`disjoint` or `overlapping`, `complete` or
`incomplete`, each only when the model states it). Attributes and enumeration literals
are listed in a compartment below the class name; dashed lines join a class to the type
of its attributes and a generalization set to its categorizer.

On the research page, `../classdiag.js` draws each diagram interactively (zoom,
pan, move classes, details per class) from the published `model.json` and this
`.layout.json`, after checking that the model's SHA-256 matches. gUFO typing in
its details panel is read from the projected Turtle in
`../ontouml-to-gufo-check/outputs/`. The SVG stays as the no-JavaScript and print
version. Each SVG carries a `<title>` and a
`<desc>` listing its classes, generalisations and relations, which the page
also uses as the image's alt text. No Mermaid
runtime is required to view the page.
