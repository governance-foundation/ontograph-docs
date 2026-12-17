# HELD-OUT-1 freeze (#3813)

Freeze built deterministically by `scripts/build_held_out_1_freeze.py`.
Schema version `ontograph.held-out-1.freeze.v2`.

## Contents

- `manifest.v1.json`: catalog, profile, script and pin bindings plus per-case
  source, metadata, model, report, instance, expectation and oracle digests.
  `freezeDigest` is the SHA-256 of the canonical manifest minus that field.
- `cases/<model>/model.json`: the catalog `ontology.json` converted to the
  OntoUML exchange 1.0.2 form by `scripts/convert_ontouml_catalog.py` `convert()`,
  created from `metadata.yaml` `issued` (packages not emitted).
- `cases/<model>/conversion-report.json`: conversion report incl. unrepresented
  fields (`isExtensional`).
- `cases/<model>/instances.json`: `ontograph.gufo.ontouml-examples.instances.v1` with empty `individuals`
  (the catalog has no instance level).
- `cases/<model>/expectations.v1.json`: outsideProfile, ufoRuleErrors, oracleGraph,
  validators, queries and linkage.
- `cases/<model>/oracle.ttl`: profile-reduced oracle graph (sorted N-Triples).

## Defaults taken (pending owner confirmation)

- No instance level: `individuals` is empty.
- Oracle namespace: `https://w3id.org/ontouml-models/model/{slug}#` (the catalog published
  namespace), because the converter emits `namespace: null`.
- Linkage is never `connected` (no governed connection decision exists for
  catalog models).
- Validator results are only frozen when provider paths are supplied
  (pySHACL, Pellet); otherwise recorded as `not-computed`.

- Untyped attributes: the profile lists the allowed attribute type stereotypes (datatype, enumeration) and treats any value not listed as outside, so an attribute with no type gets a typed refusal (OG-PROFILE-OUTSIDE at /elements/{i}/propertyType), not a warning and not a silent default. This adds to the owner selection counts: bank-account2013 +2, oliveira2026mortgage +1, internship +2, soares2024fair +24 (default taken, pending owner confirmation).
- Where the oracle stops (bank-account2013, internship, oliveira2026mortgage, soares2024fair: untyped attribute or structured datatype) the oracle and models are not patched. Fallback: the typed refusals must match the profile scan exactly; the engine graph is checked with the pinned SHACL and Pellet and recorded as observed; the oracle comparison is a gap, never a pass (default taken, pending owner confirmation).
- The five UFO rules the predictor does not cover stay "not predicted": the runner records what it observes for them and they count as neither pass nor fail (default taken, pending owner confirmation).
- Linkage expectations are fixed-rule "proposed" or "absent", never "connected". An observed "not-produced" is a gap and leaves HELD-OUT-1 unmet (default taken, pending owner confirmation).
- The owner freeze line `HELD-OUT-1 freeze <freezeDigest>` on #3813 is pending; it is not posted on the owner's behalf.

## Immutability

Nothing under this directory is edited after the signed merge. A changed result
needs a new issue and a re-run; the first failure stays in the evidence.
