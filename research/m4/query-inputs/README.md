# Installed M3 evidence query inputs

Open **Evidence** in the Console and select the retained workspace from the matching installed M3 replay. Paste one exact query descriptor into **Evidence query** and select **Load evidence**. The native service must have the workspace and source receipts from that replay. The Console resolves the selected local scope and sends only the fixed read-only endpoint request.

| Query | Workspace selector and behavior |
| --- | --- |
| [Governed journey](journey.json) | `api-workspace` from the governed journey replay. Shows the source-grounded questions and their exact review and promotion lineage. |
| [Challenged alignment](challenged-traversal.json) | `challenged-alignment-workspace` from active controls. The challenge remains withheld with or without proposed-result opt-in. |
| [Proposed traversal](proposed-traversal.json) | `declared-link-workspace` from active controls. Opt-in exposes the proposed path with an unconfirmed label. |
| [Perspective selector](perspectives.json) | `perspectives` from the perspective replay. Choose Conceptual, Organisational or OWL/gUFO, then load. OWL/gUFO needs proposed-result opt-in. |
| [Inferred markup validation](inferred.json) | Any selected workspace on the pinned local service. The marking validator checks the supplied M3 records, while the view preserves origin, reason, gap and lineage. |

These descriptors came from the fresh frozen-M3 regression run during M4. The [request bindings](bindings.json) retain the native binary and archive pins, original request hashes and workspace selectors. The inferred validation descriptor contains the actual producer records captured by M3. A live success establishes that the selected installed validator accepted those records and their markings. The view leaves canonical state unchanged; the Changes workflow remains the route for explicit governed Promotion.

A graph view can remain unavailable when a cartridge-only scope has no canonical graph. Its live Evidence reads remain available from the selected scope. An out-of-scope result stays unknown.

[Query data checksums](SHA256SUMS)
