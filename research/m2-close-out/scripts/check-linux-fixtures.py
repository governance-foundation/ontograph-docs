#!/usr/bin/env python3
"""Replay the pinned product's six existing supplied-evidence fixtures."""
import argparse
from datetime import datetime
import hashlib
import json
from pathlib import Path
import subprocess
from zoneinfo import ZoneInfo


CASES = (
    ("generalization-set", "ontouml-generalization-set-evidence-report", {
        "MATRIX-ITEM-038": "ONTOUML-GENERALIZATION-SET-PARTITION-EVIDENCE",
        "MATRIX-ITEM-051": "ONTOUML-DISJOINT-GENERALIZATION-SET-EVIDENCE",
        "MATRIX-ITEM-052": "ONTOUML-COMPLETE-GENERALIZATION-SET-EVIDENCE",
        "MATRIX-ITEM-053": "ONTOUML-PARTITION-MEMBERSHIP-EVIDENCE",
    }, 4),
    ("phase-partition-lifecycle", "ontouml-phase-partition-lifecycle-report", {
        "MATRIX-ITEM-101": "ONTOUML-PHASE-PARTITION-LIFECYCLE",
    }, 5),
)
EXPECTATIONS = {"positive": "satisfied", "negative": "violated", "ambiguous": "review-needed"}


def digest(data):
    return "sha256:" + hashlib.sha256(data).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--product", required=True, type=Path)
    parser.add_argument("--install", required=True, type=Path)
    parser.add_argument("--work-dir", required=True, type=Path)
    args = parser.parse_args()
    install = args.install.resolve()
    work = args.work_dir.resolve()
    work.mkdir(parents=True, exist_ok=False)
    if any((path / ".git").exists() for path in (*install.parents, *work.parents)):
        raise ValueError("Use an extracted install and proof directory outside checkouts")
    manifest = (install / "release-manifest.json").read_bytes()
    manifest_data = json.loads(manifest)
    commit = manifest_data["gitCommit"]
    binary = install / "ontograph"
    binary_hash = digest(binary.read_bytes())
    checksums = dict(line.split(maxsplit=1)[::-1] for line in
                     (install / "checksums.txt").read_text(encoding="utf-8").splitlines())
    if manifest_data["targetTriple"] != "x86_64-linux" or checksums["ontograph"] != binary_hash:
        raise ValueError("Expected verified Linux x86-64 install")
    started = datetime.now(ZoneInfo("Australia/Melbourne"))
    observations = []
    for prefix, command, diagnostics, count in CASES:
        for polarity, outcome in EXPECTATIONS.items():
            fixture = f"fixtures/ontouml-canon-validation/{prefix}-{polarity}.json"
            fixture_bytes = subprocess.check_output(
                ["git", "-C", args.product.resolve(), "show", f"{commit}:{fixture}"],
            )
            local_input = work / Path(fixture).name
            local_input.write_bytes(fixture_bytes)
            result = subprocess.run([binary, "--json", command, local_input.name], cwd=work,
                                    capture_output=True, check=False, timeout=60)
            document = json.loads(result.stdout)
            rules = document["ruleResults"]
            returned = {rule["matrixRowRef"]: rule.get("matrixDiagnosticCode", rule["diagnosticCode"])
                        for rule in rules}
            matches = (
                result.returncode == 0 and not result.stderr
                and returned == diagnostics and len(rules) == count
                and document["gateFailed"] == (polarity == "negative")
                and {rule["result"] for rule in rules} == {outcome}
            )
            observations.append({
                "command": ["ontograph", "--json", command, local_input.name],
                "fixture": fixture,
                "fixtureSha256": digest(fixture_bytes),
                "stdoutSha256": digest(result.stdout),
                "stdout": result.stdout.decode("utf-8"),
                "stderr": result.stderr.decode("utf-8"),
                "exitCode": result.returncode,
                "expectedResult": outcome,
                "matches": matches,
            })
    print(json.dumps({
        "observedAt": started.isoformat(timespec="seconds"),
        "timeZone": started.tzname(),
        "productSourceCommit": commit,
        "targetTriple": manifest_data["targetTriple"],
        "releaseManifestSha256": digest(manifest),
        "binarySha256": binary_hash,
        "scriptSha256": digest(Path(__file__).read_bytes()),
        "observations": observations,
    }, indent=2))
    return 0 if all(case["matches"] for case in observations) else 1


if __name__ == "__main__":
    raise SystemExit(main())
