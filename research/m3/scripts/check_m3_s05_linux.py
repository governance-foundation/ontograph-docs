#!/usr/bin/env python3
"""Run the existing S05 acceptance and publish a digest-bound evidence summary."""

import argparse
from datetime import datetime
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from zoneinfo import ZoneInfo

from check_ga_1_input_freeze import git_blob, require
from check_m2_cross_cartridge_query import file_digest, write_json
from run_installed_ontouml_regeneration_acceptance import archive_identity


ROOT = Path(__file__).resolve().parents[1]
S05_CHECK = Path("scripts/run_installed_ontouml_regeneration_acceptance.py")
LOCK = Path("fixtures/ga-1-linux/pins-optimized.json")
HOST_DESCRIPTOR = Path("tools/shared-execution/ontouml/toolchain.json")


def semantic_rows(semantic):
    rows = {}
    for name, value in semantic.items():
        generation = value["generation"]
        rows[name] = {"http": value["http"], "buildArtifactDigest": value["buildArtifactDigest"],
                      "generatedDigest": generation["generated_digest"],
                      "generatedLineage": generation["generated_lineage"],
                      "handwrittenLineage": generation["handwritten_lineage"]}
    return rows


def control_outcomes(cases):
    outcomes = {}
    for name, case in cases.items():
        if name == "authority":
            outcomes[name] = sorted(case)
        elif "receipt" in case:
            terminal = case["receipt"].get("result", {}).get("terminal", {})
            outcomes[name] = {"disposition": terminal.get("disposition"), "artifactDigest": terminal.get("artifactDigest"),
                              "attempts": [{field: attempt[field] for field in ("generation", "disposition")}
                                           for attempt in terminal.get("attempts", [])]}
    return outcomes


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ("source-checkout", "pins", "archive-summary", "node", "typescript-archive", "output"):
        parser.add_argument(f"--{option}", type=Path, required=True)
    args = parser.parse_args()
    checkout = args.source_checkout.resolve(strict=True)
    pins = args.pins.resolve(strict=True)
    summary = args.archive_summary.resolve(strict=True)
    node = args.node.resolve(strict=True)
    typescript = args.typescript_archive.resolve(strict=True)
    output = args.output.resolve()
    require(output.is_relative_to(checkout / ".tmp"), True, "use a private output under source checkout's .tmp")
    require(pins.read_bytes(), git_blob(ROOT, "origin/develop", LOCK), "merged optimized lock bytes")
    binding = json.loads(pins.read_bytes())["linuxArchive"]
    package = json.loads(summary.read_bytes())
    archive = Path(package["archive"]["path"]).resolve(strict=True)
    require(archive.name, binding["filename"], "frozen archive filename")
    subprocess.run([sys.executable, ROOT / "scripts/check_ga_1_input_freeze.py", "--repo", ROOT,
                    "--archive", archive, "--manifest", pins], check=True)
    binary, native_identity = archive_identity(summary, binding["sourceCommit"])
    files = {"binarySha256": binary, "manifestSha256": binary.parent / "release-manifest.json", "archiveSha256": archive}
    before = {key: file_digest(path) for key, path in files.items()}
    require(before, {key: binding[key] for key in before}, "installed byte custody")
    require((checkout / S05_CHECK).read_bytes(), git_blob(ROOT, binding["sourceCommit"], S05_CHECK), "frozen check script")
    toolchain = json.loads(git_blob(ROOT, binding["sourceCommit"], HOST_DESCRIPTOR))
    host_files = {"expected": {path: "sha256:" + digest for path, digest in toolchain["host"]["files"].items()},
                  "observed": {path: file_digest(Path(path)) for path in toolchain["host"]["files"]}}
    output.mkdir(parents=True, mode=0o700, exist_ok=False)
    raw = output / "native-evidence"
    command = [sys.executable, checkout / S05_CHECK, "--archive-summary", summary, "--commit", binding["sourceCommit"],
               "--node", node, "--typescript-archive", typescript, "--evidence", raw]
    with (output / "native-driver.stdout").open("wb") as stdout, (output / "native-driver.stderr").open("wb") as stderr:
        status = subprocess.run(command, cwd=checkout, stdout=stdout, stderr=stderr, timeout=360).returncode
    after = {key: file_digest(path) for key, path in files.items()}
    receipt = {"recordedAt": datetime.now(ZoneInfo("Australia/Melbourne")).isoformat(timespec="seconds"),
               "platform": native_identity["target"], "sourceCommit": binding["sourceCommit"],
               "pinLockDigest": file_digest(pins), "custodyBefore": before, "custodyAfter": after,
               "driver": {"path": str(S05_CHECK), "sha256": file_digest(checkout / S05_CHECK), "exit": status},
               "tools": {"hostFiles": host_files, "node": file_digest(node),
                         "typescript": "sha512:" + hashlib.sha512(typescript.read_bytes()).hexdigest()}}
    acceptance = raw / "acceptance.json"
    if acceptance.is_file():
        report = json.loads(acceptance.read_bytes())
        receipt.update({"rawAcceptanceDigest": file_digest(acceptance), "outcome": report["outcome"],
                        "oracle": report.get("oracle"), "hostDescriptorDigest": report.get("descriptor"),
                        "available": report.get("discovery", {}).get("available"),
                        "controls": control_outcomes(report["cases"])})
        if "failure" in report:
            receipt["failureDiagnosticDigest"] = hashlib.sha256(report["failure"].encode()).hexdigest()
    semantic = raw / "semantic.json"
    if semantic.is_file():
        receipt["rawSemanticDigest"] = file_digest(semantic)
        receipt["semantic"] = semantic_rows(json.loads(semantic.read_bytes()))
    write_json(output / "s05-linux.json", receipt)
    require(after, before, "installed package unchanged")
    return status


if __name__ == "__main__":
    sys.exit(main())
