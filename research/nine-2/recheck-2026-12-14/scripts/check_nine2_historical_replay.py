#!/usr/bin/env python3
"""Verify archived NINE-2 candidates replay byte-for-byte on the new binary."""

import argparse
from datetime import datetime
import hashlib
import json
from pathlib import Path
import subprocess
import tarfile
from zipfile import ZipFile
from zoneinfo import ZoneInfo


def sha(data):
    return "sha256:" + hashlib.sha256(data).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("snapshot", type=Path, help="Published baseline roundtrip directory")
    parser.add_argument("archive", type=Path, help="New Linux package archive")
    parser.add_argument("binary", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    baseline_bytes = (args.snapshot / "report.json").read_bytes()
    baseline = json.loads(baseline_bytes)
    binary = args.binary.resolve(strict=True)
    binary_bytes = binary.read_bytes()
    manifest_bytes = binary.with_name("release-manifest.json").read_bytes()
    manifest = json.loads(manifest_bytes)
    archive_bytes = args.archive.read_bytes()
    with tarfile.open(args.archive) as package:
        selected = {}
        for member in package.getmembers():
            name = member.name.removeprefix("./")
            if name in {binary.name, "release-manifest.json"} and member.isfile():
                selected[name] = package.extractfile(member).read()
    if selected != {binary.name: binary_bytes, "release-manifest.json": manifest_bytes}:
        raise ValueError("Installed binary and manifest differ from the archive")
    binary_hash = sha(binary_bytes)
    entry = next(row for row in manifest["files"] if row["path"] == binary.name)
    if (binary.name != manifest["binaryName"] or binary_hash.removeprefix("sha256:") != entry["sha256"].removeprefix("sha256:")
            or len(binary_bytes) != entry["bytes"]):
        raise ValueError("Installed binary differs from manifest")
    archive_path = args.snapshot / "raw-observations.zip"
    args.output.mkdir(parents=True)
    rows = []
    with ZipFile(archive_path) as archive:
        for case in baseline["cases"]:
            if not case["passed"]:
                continue
            name = case["caseRef"]
            request = archive.read(f"{name}/replay/request.json")
            stdout = archive.read(f"{name}/replay/stdout.json")
            operation = next(row for row in case["operations"] if row["label"] == "replay")
            if sha(request) != operation["requestSha256"] or sha(stdout) != operation["stdoutSha256"]:
                raise ValueError(f"Baseline observation disagrees with receipt for {name}")
            directory = (args.output / name).resolve()
            directory.mkdir()
            (directory / "request.json").write_bytes(request)
            result = subprocess.run(
                [str(binary), "--json", "--diagnostic-format", "json", "gufo-source-admit", "request.json"],
                cwd=directory,
                env={"PATH": "/usr/bin:/bin", "ONTOGRAPH_INPUT_BASE": str(directory),
                     "ONTOGRAPH_PROJECT_ROOT": str(directory)},
                capture_output=True, timeout=120,
            )
            (directory / "stdout.json").write_bytes(result.stdout)
            (directory / "stderr.txt").write_bytes(result.stderr)
            rows.append({
                "case": name,
                "exitCode": result.returncode,
                "candidateDigest": case["readmission"]["candidateDigest"],
                "requestSha256": sha(request),
                "archivedStdoutSha256": sha(stdout),
                "observedStdoutSha256": sha(result.stdout),
                "observedStderrSha256": sha(result.stderr),
                "passed": result.returncode == 0 and result.stdout == stdout,
            })
    result = {
        "observedAtAedt": datetime.now(ZoneInfo("Australia/Melbourne")).isoformat(),
        "sourceCommit": manifest["gitCommit"],
        "binarySha256": binary_hash,
        "nativeArchiveSha256": sha(archive_bytes),
        "nativeManifestSha256": sha(manifest_bytes),
        "targetTriple": manifest["targetTriple"],
        "baselineReportSha256": sha(baseline_bytes),
        "baselineArchiveSha256": sha(archive_path.read_bytes()),
        "scriptSha256": sha(Path(__file__).read_bytes()),
        "cases": rows,
    }
    result["passed"] = len(rows) == 7 and all(row["passed"] for row in rows)
    (args.output / "replay-report.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(f"{sum(row['passed'] for row in rows)}/{len(rows)} historical candidates replayed byte-for-byte")
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
