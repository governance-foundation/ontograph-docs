# Installed Linux proposed coverage for M3

[#3948](https://github.com/governance-foundation/ontograph/issues/3948) checks the
installed CLI and loopback API against the separately frozen optimized Linux
archive. The receipt identifies the source commit, archive, executable,
inputs and raw response digests. All probes run in isolated scratch spaces.

## GA-10 perspectives

Default taken, pending owner confirmation. Use the existing three-viewpoint
research-appointments case and preserve its original case inputs and observation
time. The baseline asks which source role memberships cover 10:30 UTC on
29 February 2024. Its original expectation contains two explicit membership
records. The qualified-time command checks the original explicit intervals. Each
selector probe holds the interval and observation time constant and supplies one
published viewpoint identifier. Acceptance requires two different perspective
reads over shared workspace records and one receipt with answers and lineage.
The pure qualified-time response and the framework lens catalogue provide
bounded evidence of available read paths. The static explorer remains the fallback.

## GA-11 inferred marking

Default taken, pending owner confirmation. Use existing derived outputs and
check origin, reason and gap per generated record. The active-cartridge query
in the GA-2 replay provides a bounded observation of opt-in traversal through
an authored, proposed connection. It retains source and validation evidence.
The vocabulary embedded in the existing typed mereology projection differs
from the GA `f412254` pin, so that projection is outside this replay. Closing
GA-11 requires a native validator to reject an unmarked engine-added link.
Promotion stays behind the product's governance boundary. The bounded
fallback is the existing provisional result and its source and validation
lineage.

## S05 installed permit API regeneration

Use the existing qualification script and frozen permit fixture, its authored
source pins, the native Linux host descriptor, Node and TypeScript artifact
pins. The script checks base and required generation, compiled permit HTTP
behaviour, operative CLI/API reception and retrieval, and adverse and recovery
cases. The published S05 summaries retain the native receipt digests, HTTP results and
control outcomes. The [viewpoint operations](operations/) directory preserves
the original CLI and API responses.

## Replay

Use the exact archived Linux release, a matching extracted `ontograph`, the
optimized lock from `origin/develop`, and a fresh output under the current
checkout's `.tmp`. The checker rereads its intake hashes after the installed
operations.

```bash
python3 scripts/check_m3_proposed_coverage.py \
  --archive "$ARCHIVE" --binary "$EXTRACTED_ONTOGRAPH" \
  --pins "$OPTIMIZED_PIN_FILE" --active-evidence "$GA_2_ACTIVE_EVIDENCE" \
  --output .tmp/proposed-coverage
```

For S05 use a clean detached product checkout at the exact source commit in the
lock and the same archive's local inspection summary. Put the new output inside
that clean checkout's `.tmp` directory.

```bash
python3 scripts/check_m3_s05_linux.py \
  --source-checkout "$CANDIDATE_CHECKOUT" --pins "$OPTIMIZED_PIN_FILE" \
  --archive-summary "$ARCHIVE_SUMMARY" --node "$PINNED_NODE" \
  --typescript-archive "$PINNED_TYPESCRIPT_ARCHIVE" \
  --output "$CANDIDATE_CHECKOUT/.tmp/s05-linux"
```

## Observed results

### GA-10 · scoped viewpoints gap

The installed CLI and loopback API both found `membership:one` and
`membership:two` active at the frozen observation time. Each qualified-time
result matched across surfaces and retains its exact request digest and
source references. The two lens catalogues matched and listed seven built-in
framework lenses. The three research case viewpoints had no catalogue entry.
The three selector probes failed on each surface with the same unknown-field
message for `viewpointRef`. The CLI returned exit 65 and
`ONTOGRAPH_MALFORMED_FIXTURE`. The API returned HTTP 500 and
`ONTOGRAPH_API_ERROR`. The required scoped workspace query and shared-lineage
receipt therefore remain open as `PERSPECTIVE_SCOPED_QUERY_UNAVAILABLE`.
[Receipt](perspectives-and-inferred-origin.json) · [GA-10 #3900](https://github.com/governance-foundation/ontograph/issues/3900)

### GA-11 · inferred marking and validator gaps

The two active-query reports agreed. Explicit opt-in returned the authored
`contractor` to `worker` path as `unconfirmed`, retained the `proposed` state
and identified the source declaration, exact pin and validation finding. The
answer and its lineage lacked the required `origin`, `reason` and `gap` fields.
The observed path is an inspection of an authored proposed connection. The
unmarked engine-added link validator check remains open as
`INFERRED_LINK_VALIDATOR_UNAVAILABLE`.
[Receipt](perspectives-and-inferred-origin.json) · [GA-11 #3901](https://github.com/governance-foundation/ontograph/issues/3901)

The separate mereology route carries `MEREOLOGY_PROFILE_VOCABULARY_PIN_MISMATCH`.
Its compiled historical gUFO vocabulary has a different digest from the GA
`f412254` pin. M3 left that route unexecuted. The retained digest comparison
identifies the executable's selected source profile and the required GA
vocabulary bytes.
[Receipt](perspectives-and-inferred-origin.json)

### S05 · stock Linux host failure

The stock host reproduced `toolchain_mismatch` before native permit compilation.
Node and TypeScript matched. Seven of nine native host files matched. The stock
`libgcc_s.so.1` and `libstdc++.so.6` came from Ubuntu's
`16-20260322-1ubuntu1.1` update, whose bytes differ from those of the frozen
`16-20260322-1ubuntu1` descriptor.
[Stock host receipt](s05-stock-host.json)

### S05 · pinned Linux namespace pass

The native Linux replay passed at 00:27:09 AEDT using the same frozen executable
and toolchain descriptor. A private mount namespace exposed only the two exact
libraries from Ubuntu's original `16-20260322-1ubuntu1` packages. All nine file
pins matched there. The product and driver ran as the normal user. The stock
host files remained at the updated digests after the private process exited.
[Linux pass receipt](s05-pinned-namespace.json) · [S05 #3889](https://github.com/governance-foundation/ontograph/issues/3889)

The installed CLI and loopback API agreed on the status, terminal receipt and
artifact evidence checked by the original driver. The compiled base permit
accepted `{}` with HTTP 204. The required-reference permit rejected `{}` with
HTTP 400 and `reference_required`. Both accepted a string reference and rejected
non-string and null inputs. Unsupported mapping and generated drift withheld
artifacts. The driver observed cancellation and explicit recovery from an
expired worker attempt. Generation 2 produced exactly the same required
artifact as the uninterrupted operation.
[Linux pass receipt](s05-pinned-namespace.json)

To reproduce the local library recovery, obtain the exact original packages
with `apt-get download libgcc-s1=16-20260322-1ubuntu1 libstdc++6=16-20260322-1ubuntu1`,
check the package hashes below and extract them into scratch with `dpkg-deb -x`.
Inside a private mount namespace bind the extracted regular files over the
resolved library files and run the S05 command above with the original user ID.
The stock host remains on its installed packages. The S05 runner verifies file
contents against the original toolchain descriptor independently.

| Original amd64 package | Download SHA-256 |
| --- | --- |
| `libgcc-s1_16-20260322-1ubuntu1_amd64.deb` | `2fb4d81c14fdf34251639ae82f5181f9f98480ea16125d535571ac1be9db3065` |
| `libstdc++6_16-20260322-1ubuntu1_amd64.deb` | `a32b9ad585e39bdc7bd15d1eae6293461e6d466859a1dd2f7862d1e40f89b9d8` |
