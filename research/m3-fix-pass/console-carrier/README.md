# Retained Console source carrier measurement

The exact `custody/source.tar` from the M4 entry blocker is 2,221,762,560
bytes, 74,278,912 bytes over the 2,147,483,648-byte limit. The
[measurement](measurement.json) binds the archive hash to the original source
commit, Console executable digest and tracked-source manifest.
[Recorded blocker](https://github.com/governance-foundation/ontograph/pull/3766) · [Measurement #3958](https://github.com/governance-foundation/ontograph/issues/3958)

| Component | Bytes |
| --- | ---: |
| `docs/acceptance` payload | 822,715,933 |
| `docs/evidence` payload | 646,511,298 |
| `specs` payload | 528,625,422 |
| `apps/ontograph-viz` payload | 73,199,550 |
| All other payload | 108,780,168 |
| Member headers and padding | 41,923,533 |
| Tar trailer and final padding | 6,656 |
| Total | 2,221,762,560 |

The three largest prefixes contain 1,997,852,653 payload bytes. All 52,538
regular paths matched the original tracked-source manifest. Path components
named `dist` and `node_modules` accounted for zero bytes. Tracked paths
containing `target` and `.tmp` accounted for 2,431,831 and 9,265,613 bytes
respectively. The largest tracked historical executable contributes
95,189,504 bytes.

The [measurement script](../scripts/measure_console_source_custody.py) checks
the retained tar and manifest hashes and counts archive members without
extracting them. It takes the original UI7 custody directory and emits JSON.
