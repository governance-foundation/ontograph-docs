#!/usr/bin/env python3
"""Replay the Linux sealed-template and canon lifecycle from an installed archive."""
import argparse
from datetime import datetime
from graphlib import TopologicalSorter
import io
import json
from pathlib import Path
import platform
from zoneinfo import ZoneInfo

from check_m2_cartridge_lifecycle import (
    BOUNDARY, CANON, CANON_BUILD, CANON_DIGEST, CANON_VERSION, Proof, TEMPLATES,
    file_digest, git, has_pin, install_archive, pin, unpack, write_json,
)


CATALOG = "cartridges/catalog.json"
REGISTRY = "registry.json"
STATE = "workspace/metadata/cartridge-registry.json"
CANONICAL = "workspace/data/canonical.json"
BAD_DIGEST = "sha256:" + "0" * 64
PREVIOUS_RECEIPT_COMMIT = "a5d0543811193f4dd02fed7c0cae828d90d823de"
PREVIOUS_RECEIPT = "docs/acceptance/m2/lifecycle/receipt.json"


def state_digests(output, *paths):
    return [(path, file_digest(output / path) if (output / path).exists() else None)
            for path in paths]


def has_diagnostic(document, expected):
    return any(entry["code"] == expected
               for entry in document.get("report", {}).get("diagnostics", []))


def lifecycle(proof, slug, expected, install):
    scope = ["--workspace", "workspace", "--work-mode", f"m2-{slug}"]
    canonical_before = state_digests(proof.output, CANONICAL)
    _, did_install = proof.run(
        slug, "install", *install,
        evaluate=lambda code, doc: code == 0 and doc["report"]["status"] == "installed"
        and has_pin(doc["report"]["registryRecord"], expected) and doc["report"]["boundary"] == BOUNDARY,
    )
    if not did_install:
        return
    proof.run(
        slug, "inactive-after-install", "cartridge", "status", *scope,
        evaluate=lambda code, doc: code == 0 and doc["report"]["activeCount"] == 0,
    )
    stem = f'{expected["cartridgeId"]}@{expected["version"]}'
    activation = ["cartridge", "activate"]
    options = [*scope, "--registry", REGISTRY, "--reason", "GA-7 exact Linux lifecycle proof"]
    _, activated = proof.run(
        slug, "activate-exact-pin", *activation, f'{stem}#{expected["contentDigest"]}', *options,
        evaluate=lambda code, doc: code == 0 and doc["report"]["status"] == "activated"
        and has_pin(doc["report"]["activationRecord"], expected)
        and doc["report"]["activationRecord"]["workMode"] == f"m2-{slug}"
        and doc["report"]["activationRecord"]["boundary"] == BOUNDARY,
    )
    if not activated:
        return
    proof.run(
        slug, "reopen-exact-pin", "cartridge", "status", *scope,
        evaluate=lambda code, doc: code == 0 and doc["report"]["activeCount"] == 1
        and has_pin(doc["report"]["activeActivations"][0], expected)
        and doc["report"]["activeActivations"][0]["workMode"] == f"m2-{slug}"
        and state_digests(proof.output, CANONICAL) == canonical_before,
    )
    before = state_digests(proof.output, REGISTRY, STATE, CANONICAL)
    proof.run(
        slug, "refuse-substituted-activation-pin", *activation, f"{stem}#{BAD_DIGEST}", *options,
        evaluate=lambda _, doc: has_diagnostic(doc, "CARTRIDGE_ACTIVATION_BLOCKED")
        and state_digests(proof.output, REGISTRY, STATE, CANONICAL) == before,
    )
    proof.run(
        slug, "idempotent-reinstall", *install,
        evaluate=lambda code, doc: code == 0 and doc["report"]["status"] == "idempotent"
        and state_digests(proof.output, REGISTRY, STATE, CANONICAL) == before,
    )


def run_cases(proof):
    expected = pin(CANON, CANON_VERSION, CANON_DIGEST)
    pins = {"ontouml-canon": expected}
    built, canon_built = proof.run(
        "ontouml-canon", "build-official-canon", "ontouml-canon-cartridge-build", CANON_BUILD,
        evaluate=lambda code, doc: code == 0 and doc.get("ok") is True
        and has_pin(doc["cartridge"]["manifest"], expected),
    )
    if canon_built:
        write_json(proof.output / "canon.json", built["cartridge"])
        lifecycle(proof, "ontouml-canon", expected,
                  ["cartridge", "install", "canon.json", "--registry", REGISTRY])

    entries = json.loads((proof.output / CATALOG).read_bytes())["entries"]
    if len(entries) != len(TEMPLATES) or {row["location"] for row in entries} != TEMPLATES:
        raise ValueError("Unexpected GA template set")
    by_id = {row["cartridgeId"]: row for row in entries}
    order = TopologicalSorter({
        key: [dependency["cartridgeId"] for dependency in row["dependencies"]]
        for key, row in by_id.items()
    })
    controls_registry = "negative-template-registry.json"
    initial = state_digests(proof.output, controls_registry, STATE)
    standalone = next(row for row in entries if not row["dependencies"])
    dependent = next(row for row in entries if row["dependencies"])
    common = ["--catalog", CATALOG, "--registry", controls_registry]
    for name, row, flags, expected_code in (
        ("untrusted", standalone, [], "CARTRIDGE_UNTRUSTED"),
        ("missing-dependency", dependent, ["--trust-local"], "CARTRIDGE_MISSING_DEPENDENCY"),
    ):
        proof.run(
            "shared", f"refuse-{name}", "cartridge", "install", f'cartridges/{row["location"]}',
            *common, *flags,
            evaluate=lambda _, doc: has_diagnostic(doc, expected_code)
            and state_digests(proof.output, controls_registry, STATE) == initial,
        )

    for key in order.static_order():
        entry = by_id[key]
        slug = entry["location"]
        expected = pin(key, entry["version"], entry["contentDigest"])
        pins[slug] = expected
        template = f"cartridges/{slug}"
        proof.run(
            slug, "check-sealed-template", "cartridge", "check", template, "--catalog", CATALOG,
            evaluate=lambda code, doc: code == 0 and doc.get("status") == "pass"
            and len(doc.get("checks", [])) == 10
            and all(row["status"] == "pass" for row in doc["checks"]),
        )
        lifecycle(proof, slug, expected, [
            "cartridge", "install", f"{template}/cartridge.json",
            "--catalog", CATALOG, "--registry", REGISTRY, "--trust-local",
        ])
    return pins


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument("--archive", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    repo = args.repo.resolve()
    output = args.output.resolve()
    if platform.system() != "Linux" or any((ancestor / ".git").exists() for ancestor in output.parents):
        raise ValueError("Use a new Linux proof directory outside every checkout")
    output.mkdir(parents=True, exist_ok=False)
    started = datetime.now(ZoneInfo("Australia/Melbourne"))
    binary, runtime = install_archive(repo, args.archive, output)
    source = runtime["sourceCommit"]
    unpack(io.BytesIO(git(repo, "archive", source, "cartridges")), output)
    previous = json.loads(git(repo, "show", f"{PREVIOUS_RECEIPT_COMMIT}:{PREVIOUS_RECEIPT}"))
    proof = Proof(binary, output)
    _, initialized = proof.run("shared", "initialize", "init", "workspace",
                               evaluate=lambda code, doc: code == 0 and doc.get("status") == "initialized")
    if not initialized:
        raise RuntimeError("Installed workspace initialization failed")
    pins = run_cases(proof)
    cases = {}
    for slug, exact in pins.items():
        operations = [row for row in proof.operations if row["cartridge"] == slug]
        cases[slug] = {
            "exactPin": exact,
            "before": {key: previous["cases"][slug][key] for key in ("pass", "fail", "blocked")},
            "after": {
                "pass": sum(row["expectation"] == "pass" for row in operations),
                "fail": sum(row["expectation"] == "fail" for row in operations),
                "blocked": 7 - len(operations),
            },
        }
    write_json(output / "operations.json", proof.operations)
    write_json(output / "receipt.json", {
        "schemaVersion": "ontograph.m2.ga-template-lifecycle.v1",
        "observedAt": started.isoformat(timespec="seconds"),
        "timeZone": started.tzname(),
        "binary": runtime,
        "previousReceiptCommit": PREVIOUS_RECEIPT_COMMIT,
        "catalogSha256": file_digest(output / CATALOG),
        "scriptSha256": file_digest(Path(__file__)),
        "operationsSha256": file_digest(output / "operations.json"),
        "cases": cases,
        "sharedControlsPass": all(row["expectation"] == "pass" for row in proof.operations
                                  if row["cartridge"] == "shared"),
    })
    failed = any(row["expectation"] != "pass" for row in proof.operations)
    return 1 if failed or any(row["after"]["blocked"] for row in cases.values()) else 0


if __name__ == "__main__":
    raise SystemExit(main())
