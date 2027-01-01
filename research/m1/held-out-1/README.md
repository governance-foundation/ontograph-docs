# HELD-OUT-1 harness readiness

The [owner freeze contract](specs/ontouml/held-out-1-harness.md)
and [runner](scripts/run_held_out_1.py) are prepared under
[#3912](https://github.com/governance-foundation/ontograph/issues/3912).
[#3813](https://github.com/governance-foundation/ontograph/issues/3813)
awaits Max's unseen-model selection and recorded freeze before execution
and any profile claim.

## Harness checks

Use the pinned environment documented in the
[installed Linux reproduction](../../nine-2/docs/acceptance/nine-2/linux/README.md), or equivalent
native tools at the same pins. The runner verifies the prepared dependencies.
The synthetic controls need Python and the pinned RDFLib only.

```bash
python -B scripts/run_held_out_1_controls.py
```

The controls validate the manifest gate and reject absent or invalid owner
references, spoofed identity or digest, incomplete inputs, known cases,
duplicate payloads, bad digests, path escapes, malformed JSON, non-local
SPARQL dataset or service clauses, and non-SELECT queries. They use temporary
synthetic metadata and isolate preflight from the installed product and reasoners.

## Owner-gated execution

Only proceed once Max has supplied the private input directory and recorded
the digest in a #3813 comment. Pass the exact comment URL as `$owner_record`.
Use a fresh output directory outside the checkout and keep it private with
the owner inputs. The evidence contains frozen projection request payloads.

```bash
python -B scripts/run_held_out_1.py \
  --freeze "$freeze" --owner-record "$owner_record" \
  --binary "$installed/ontograph" --archive "$archive" \
  --source-commit "$source_commit" --binary-sha256 "$binary_sha256" \
  --archive-sha256 "$archive_sha256" \
  --gufo "$providers/gufo" --java "$providers/java17/bin/java" \
  --tools "$providers/full-owl" --owlready-java "$providers/java25/bin/java" \
  --jena-home "$providers/apache-jena-6.2.0" --jena-java "$providers/java21/bin/java" \
  --output "$outside_checkout_output"
```

The runner exits 2 for a refused precondition, 1 for an observed failed case
and 0 when all frozen expectations matched. `report.json` binds the case
inputs, freeze comment, executable, tools and observations. Verify that
report against the recorded freeze before considering the HELD-OUT-1 claim.
