#!/usr/bin/env python3
"""Verify bytes and declarations for the eight frozen GA-7 source dispositions."""

import argparse
import csv
from datetime import datetime
import hashlib
import io
import json
from pathlib import Path
import subprocess
from zipfile import ZipFile
from zoneinfo import ZoneInfo


def git(repo, *arguments):
    return subprocess.check_output(["git", "-C", str(repo), *arguments])


def sha(data):
    return hashlib.sha256(data).hexdigest()


def check(condition, error):
    if not condition:
        raise ValueError(error)


def payload_digest(entries):
    return "sha256:" + sha(b"".join(
        path.encode() + b"\0" + data + b"\0" for path, data in sorted(entries)
    ))


def package_pin(manifest):
    return {key: manifest[key] for key in ("cartridgeId", "version", "contentDigest")}


def check_templates(archive_path, observation, repo):
    source_commit = observation["sourcePins"]["productBaseline"]
    git_files = git(repo, "ls-tree", "-r", "--name-only", source_commit, "cartridges/").decode().splitlines()
    source_files = {path: git(repo, "show", f"{source_commit}:{path}") for path in git_files}
    package_observations = observation["gaTemplateManifests"]
    catalogue = json.loads(source_files["cartridges/catalog.json"])["entries"]
    pins = {item["cartridgeId"]: package_pin(item) for item in catalogue}
    check(len(pins) == len(catalogue) == len(package_observations) == 7, "Expected seven GA templates")
    with ZipFile(archive_path) as archive:
        check(sorted(archive.namelist()) == sorted(source_files), "Published archive member inventory differs")
        for name, local in source_files.items():
            check(archive.read(name) == local, f"Published archive byte mismatch: {name}")

    upstream = {artifact["sha256"] for row in observation["catalogSourceObservations"]
                for artifact in row["artifacts"]}
    check(not (upstream & {sha(data) for data in source_files.values()}),
          "Published template content matches an exact upstream distribution")

    checked = []
    for observed in package_observations:
        manifest_path = observed["manifestPath"]
        package_dir = manifest_path.rpartition("/")[0]
        notice = source_files[package_dir + "/README.md"]
        manifest = json.loads(source_files[manifest_path])
        digest_input = {**manifest, "contentDigest": ""}
        entries = [(path.removeprefix(package_dir + "/"), data)
                   for path, data in source_files.items()
                   if path.startswith(package_dir + "/") and path != manifest_path]
        entries.append(("cartridge.json", (json.dumps(digest_input, ensure_ascii=False, indent=2) + "\n").encode()))
        pin = package_pin(manifest)
        check(pin == package_pin(observed) == pins[manifest["cartridgeId"]],
              f"Manifest, source observation and index pin mismatch: {manifest_path}")
        check(pin["contentDigest"] == payload_digest(entries), f"Template payload digest mismatch: {manifest_path}")
        check(sha(source_files[manifest_path]) == observed["manifestSha256"], f"Manifest byte mismatch: {manifest_path}")
        check(manifest["license"] == observed["license"] == "CC-BY-4.0" and b"CC-BY-4.0" in notice,
              f"Manifest/notice license declaration mismatch: {manifest_path}")
        check(manifest["sourceRefs"] == observed["sourceRefs"], f"Manifest source references mismatch: {manifest_path}")
        checked.append({
            **pin,
            "manifestPath": manifest_path,
            "manifestSha256": observed["manifestSha256"],
            "noticeSha256": sha(notice),
            "declaredLicense": manifest["license"],
            "catalogueSourceRefs": [ref for ref in manifest["sourceRefs"] if ref.startswith("catalog:")],
        })
    return checked, len(source_files)


def check_catalogue(observation, checked_templates, research):
    pin = observation["sourcePins"]
    prefix = "docs/source-collections/local-ontouml-reference-intake-2026-09-29/sources/ontouml-models/"
    expected_prefix = "catalog:OntoUML/ontouml-models@" + pin["catalog"][:8] + "/"
    referenced = {ref for template in checked_templates for ref in template["catalogueSourceRefs"]}
    recorded = {expected_prefix + row["sourcePath"] for row in observation["catalogSourceObservations"]}
    check(referenced == recorded and len(recorded) == 7, "GA source citation inventory differs")
    checked = []
    for row in observation["catalogSourceObservations"]:
        for artifact in row["artifacts"]:
            data = git(research, "show", f"{pin['research']}:{prefix}{artifact['path']}")
            check(sha(data) == artifact["sha256"] and len(data) == artifact["bytes"],
                  f"Research/catalogue distribution mismatch: {artifact['path']}")
        declared = sorted({declaration for entry in row["licenseObservations"]
                           for declaration in entry["declarations"]})
        check(declared == ["https://creativecommons.org/licenses/by/4.0/"],
              f"Unexpected licence declaration for {row['sourcePath']}")
        checked.append({"sourcePath": row["sourcePath"], "exactResearchDistributions": len(row["artifacts"]),
                        "observedDeclarations": declared, "originalRightsReview": row["rightsReview"]})
    return checked


def check_canon(repo, research, commit, package_path):
    lifecycle = json.loads(git(repo, "show", f"{commit}:docs/acceptance/m2/lifecycle/receipt.json"))
    baseline = lifecycle["cases"]["ontouml-canon"]
    runtime = lifecycle["binary"]
    build_path = "fixtures/ontouml-canon-product-contracts/product-canon-cartridge-build-batch-039.json"
    build_bytes = git(repo, "show", f"{runtime['sourceCommit']}:{build_path}")
    check("sha256:" + sha(build_bytes) == baseline["officialBuildInputSha256"], "Canon build input digest mismatch")
    build = json.loads(build_bytes)
    package_bytes = package_path.read_bytes()
    check("sha256:" + sha(package_bytes) == baseline["fixtureSha256"], "Canon package byte digest mismatch")
    package = json.loads(package_bytes)
    pin = package_pin(package["manifest"])
    expected_pin = {key: build["cartridge"][key] for key in ("cartridgeId", "version")}
    expected_pin["contentDigest"] = build["cartridge"]["expectedContentDigest"]
    entries = [(entry["path"], entry["content"].encode()) for entry in package["normalizedPayload"]]
    check(pin == expected_pin == baseline["officialPin"], "Canon build, package or lifecycle pin mismatch")
    check(pin["contentDigest"] == payload_digest(entries), "Canon payload digest mismatch")
    source_digests = json.loads(dict(entries)["sources/digests.json"])
    source_refs = build["productContract"]["manifest"]["sourceAuthorityRefs"]
    check(source_refs == source_digests["sourceAuthorityRefs"], "Canon source authority ref mismatch")
    check(set(source_refs) <= set(package["manifest"]["sourceRefs"]), "Canon package omits authority source refs")
    journal = [ref.split(":")[-1] for ref in package["manifest"]["sourceRefs"] if ref.startswith("research-return-merge:")]
    check(len(journal) == 1, "Expected one canon research return commit")
    authority = git(research, "show", f"{journal[0]}:docs/authority/ontouml-ufo-source-register.csv")
    check("sha256:" + sha(authority) == source_digests["authorityRegisterDigest"],
          "Historical authority register digest mismatch")
    rows = [row for row in csv.DictReader(io.StringIO(authority.decode())) if row["authority_source_id"] in source_refs]
    check(len(rows) == len(source_refs), "Canon authority row missing from historical register")
    return {
        **pin,
        "lifecycleBuildEvidence": runtime,
        "buildInputSha256": baseline["officialBuildInputSha256"],
        "cartridgeFixtureSha256": baseline["fixtureSha256"],
        "packagePayloadPaths": sorted(path for path, _ in entries),
        "researchReturnCommit": journal[0],
        "sourceDigests": source_digests,
        "sourceIdentityRecords": [
            {key: row[key] for key in ("authority_source_id", "source_body_id", "edition_or_version", "authority_state")}
            for row in rows
        ],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archive", type=Path, required=True)
    parser.add_argument("--canon-package", type=Path, required=True)
    parser.add_argument("--research", type=Path, required=True)
    args = parser.parse_args()
    repo = Path(__file__).resolve().parents[4]
    current = git(repo, "rev-parse", "HEAD").decode().strip()
    baseline = Path(__file__).with_name("receipt.json").read_bytes()
    observation = json.loads(baseline)
    templates, file_count = check_templates(args.archive, observation, repo)
    catalogue = check_catalogue(observation, templates, args.research)
    observed_at = datetime.now(ZoneInfo("Australia/Melbourne"))
    result = {
        "observedAt": observed_at.isoformat(timespec="seconds"),
        "timeZone": observed_at.tzname(),
        "auditBaseline": current,
        "scriptSha256": sha(Path(__file__).read_bytes()),
        "sourceReceiptSha256": sha(baseline),
        "sourcePins": observation["sourcePins"],
        "publishedTemplateArchiveSha256": sha(args.archive.read_bytes()),
        "publishedTemplateFilesMatched": file_count,
        "templatePackages": templates,
        "catalogueReferences": catalogue,
        "canon": check_canon(repo, args.research, current, args.canon_package),
    }
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
