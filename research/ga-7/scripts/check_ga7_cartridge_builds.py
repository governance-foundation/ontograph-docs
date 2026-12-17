#!/usr/bin/env python3
"""Replay the reproducible installed Linux GA-7 package builds."""

import argparse
from datetime import datetime
from graphlib import TopologicalSorter
from io import BytesIO
import json
from pathlib import Path
import platform
import shutil
import tarfile
from zoneinfo import ZoneInfo

from check_ga_template_lifecycle import has_diagnostic, lifecycle, state_digests
from check_m2_cartridge_lifecycle import (
    CANON, CANON_BUILD, CANON_DIGEST, CANON_VERSION, Proof, TEMPLATES,
    file_digest, git, has_pin, pin, unpack, write_json,
)
from check_m3_installed_promise import verify_pin


CATALOG = Path("cartridges/catalog.json")
CANON_PACKAGE = "ontouml-canon.json"
CANON_PIN = pin(CANON, CANON_VERSION, CANON_DIGEST)
BOUND_STATE = ("registry.json", "workspace/metadata/cartridge-registry.json", "workspace/data/canonical.json")


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def inventory(root):
    return {path.relative_to(root).as_posix(): file_digest(path)
            for path in sorted(root.rglob("*")) if path.is_file()}


def template_pin(entry):
    return pin(entry["cartridgeId"], entry["version"], entry["contentDigest"])


def template_order(catalog):
    by_id = {row["cartridgeId"]: row for row in json.loads(catalog.read_bytes())["entries"]}
    require(len(by_id) == len(TEMPLATES) and {row["location"] for row in by_id.values()} == TEMPLATES,
            "Unexpected GA catalogue denominator")
    edges = {key: [dep["cartridgeId"] for dep in row["dependencies"]] for key, row in by_id.items()}
    order = TopologicalSorter(edges).static_order()
    return [by_id[key] for key in order]


def archive_template(folder, output):
    with tarfile.open(output, mode="w", format=tarfile.USTAR_FORMAT) as tar:
        for relative in inventory(folder):
            raw = (folder / relative).read_bytes()
            entry = tarfile.TarInfo(f"{folder.name}/{relative}")
            entry.mode = 0o644
            entry.mtime = 0
            entry.size = len(raw)
            tar.addfile(entry, BytesIO(raw))


def checked_template(document, expected):
    return (document.get("status") == "pass"
            and document.get("cartridgeRef") == f'{expected["cartridgeId"]}@{expected["version"]}'
            and len(document.get("checks", ())) == 10
            and all(check["status"] == "pass" for check in document["checks"]))


def build(proof, inputs, recipe, entries, cases):
    root = proof.output
    unpack(BytesIO(inputs), root)
    recipe_path = root / CANON_BUILD
    recipe_path.parent.mkdir(parents=True)
    shutil.copyfile(recipe, recipe_path)
    transport = root / "packages"
    transport.mkdir()
    shutil.copyfile(root / CATALOG, transport / "catalog.json")
    for entry in entries:
        slug = entry["location"]
        template = CATALOG.parent / slug
        for path in (root / template / "gufo").glob("*.ttl"):
            path.unlink()
        expected = template_pin(entry)
        _, passed = proof.run(
            slug, "native-regenerate", "cartridge", "seal", str(template), "--catalog", str(CATALOG),
            evaluate=lambda code, doc: code == 0 and checked_template(doc, expected)
            and has_pin(json.loads((root / template / "cartridge.json").read_bytes()), expected),
        )
        if passed:
            archive_template(root / template, transport / f"{slug}.tar")
        cases[slug] = {"pin": expected, "tree": inventory(root / template), "nativeBuild": passed}

    built, passed = proof.run(
        "ontouml-canon", "native-regenerate", "ontouml-canon-cartridge-build", CANON_BUILD,
        evaluate=lambda code, doc: code == 0 and doc.get("ok") is True
        and has_pin(doc["cartridge"]["manifest"], CANON_PIN),
    )
    if passed:
        write_json(transport / CANON_PACKAGE, built["cartridge"])
    cases["ontouml-canon"] = {"pin": CANON_PIN, "nativeBuild": passed}


def verify_transport(proof, transport, entries, cases):
    root = proof.output
    (root / CATALOG.parent).mkdir()
    shutil.copyfile(transport / "catalog.json", root / CATALOG)
    for entry in entries:
        slug = entry["location"]
        if not cases[slug]["reproducible"]:
            continue
        with (transport / f"{slug}.tar").open("rb") as source:
            unpack(source, root / CATALOG.parent)
        require(inventory(root / CATALOG.parent / slug) == cases[slug]["tree"], f"{slug} archive members differ")
    _, initialized = proof.run(
        "shared", "initialize", "init", "workspace",
        evaluate=lambda code, doc: code == 0 and doc.get("status") == "initialized",
    )
    if not initialized:
        return
    for entry in entries:
        slug = entry["location"]
        if not cases[slug]["reproducible"]:
            continue
        expected = template_pin(entry)
        folder = CATALOG.parent / slug
        proof.run(
            slug, "validate-transport", "cartridge", "check", str(folder), "--catalog", str(CATALOG),
            evaluate=lambda code, doc: code == 0 and checked_template(doc, expected),
        )
        lifecycle(proof, slug, expected, ["cartridge", "install", str(folder / "cartridge.json"),
                                         "--catalog", str(CATALOG), "--registry", "registry.json", "--trust-local"])

    if cases["ontouml-canon"]["reproducible"]:
        shutil.copyfile(transport / CANON_PACKAGE, root / CANON_PACKAGE)
        lifecycle(proof, "ontouml-canon", CANON_PIN, ["cartridge", "install", CANON_PACKAGE,
                                                    "--registry", "registry.json"])
        tampered = json.loads((root / CANON_PACKAGE).read_bytes())
        tampered["normalizedPayload"][0]["content"] += "\nGA-7 tamper control\n"
        write_json(root / "canon-tampered.json", tampered)
        expected = state_digests(root, *BOUND_STATE)
        proof.run(
            "ontouml-canon", "refuse-tampered-transport", "cartridge", "install", "canon-tampered.json",
            "--registry", "registry.json",
            evaluate=lambda _, doc: doc.get("report", {}).get("ok") is False
            and has_diagnostic(doc, "CARTRIDGE_DIGEST_MISMATCH")
            and state_digests(root, *BOUND_STATE) == expected,
        )
    verify_template_refusals(proof, entries, cases)


def verify_template_refusals(proof, entries, cases):
    root = proof.output
    standalone = next(row["location"] for row in entries if not row["dependencies"])
    used_dep = next(row["location"] for row in entries if row["dependencies"])
    controls = [
        (standalone, "untrusted", [], "CARTRIDGE_UNTRUSTED"),
        (used_dep, "missing-dependency", ["--trust-local"], "CARTRIDGE_MISSING_DEPENDENCY"),
    ]
    for slug, name, flags, diagnostic in controls:
        if not cases[slug]["reproducible"]:
            continue
        folder = CATALOG.parent / slug
        registry = f"{name}-registry.json"
        paths = (registry, *BOUND_STATE)
        before = state_digests(root, *paths)
        proof.run(
            "shared", f"refuse-{name}", "cartridge", "install", str(folder / "cartridge.json"),
            "--catalog", str(CATALOG), "--registry", registry, *flags,
            evaluate=lambda _, doc: doc.get("report", {}).get("ok") is False and has_diagnostic(doc, diagnostic)
            and state_digests(root, *paths) == before,
        )

    if cases[standalone]["reproducible"]:
        source = root / CATALOG.parent / standalone
        tampered = root / "adverse" / standalone
        shutil.copytree(source, tampered)
        with (tampered / "README.md").open("ab") as stream:
            stream.write(b"\nGA-7 tamper control\n")
        path = tampered.relative_to(root) / "cartridge.json"
        before = state_digests(root, *BOUND_STATE)
        proof.run(
            standalone, "refuse-tampered-transport", "cartridge", "install", str(path),
            "--catalog", str(CATALOG), "--registry", "registry.json", "--trust-local",
            evaluate=lambda code, doc: code != 0
            and "DIGEST_MISMATCH" in json.dumps(doc)
            and state_digests(root, *BOUND_STATE) == before,
        )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument("--archive", type=Path, required=True)
    parser.add_argument("--pin-commit", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    output = args.output.resolve()
    require(platform.system() == "Linux" and not any((item / ".git").exists() for item in output.parents),
            "Use a fresh Linux output outside Git checkouts")
    git(args.repo, "verify-commit", args.pin_commit)
    output.mkdir(parents=True, exist_ok=False)
    binary, runtime, frozen, lock_hash = verify_pin(args.repo, args.archive, output, args.pin_commit)
    require(frozen["canon"]["expectedContentDigest"] == CANON_DIGEST, "Frozen canon digest differs")
    source = runtime["sourceCommit"]
    inputs = git(args.repo, "archive", source, "cartridges")
    tracked = output / "tracked"
    unpack(BytesIO(inputs), tracked)
    entries = template_order(tracked / CATALOG)
    build_roots = [output / f"build-{name}" for name in ("a", "b")]
    builds, operations = [], {}
    for root in build_roots:
        root.mkdir()
        cases = {}
        proof = Proof(binary, root)
        build(proof, inputs, output / CANON_BUILD, entries, cases)
        builds.append(cases)
        operations[root.name] = proof.operations

    cases = {}
    packages_a, packages_b = [root / "packages" for root in build_roots]
    for slug, first in builds[0].items():
        second = builds[1][slug]
        package = CANON_PACKAGE if slug == "ontouml-canon" else f"{slug}.tar"
        case = {"pin": first["pin"], "transport": package,
                "buildResults": [first["nativeBuild"], second["nativeBuild"]]}
        if "tree" in first:
            case["tree"] = first["tree"]
            case["matchesTrackedSource"] = first["tree"] == second["tree"] == inventory(tracked / CATALOG.parent / slug)
        paths = [lane / package for lane in (packages_a, packages_b)]
        digests = [file_digest(path) if path.is_file() else None for path in paths]
        case["transportDigests"] = digests
        case["reproducible"] = (all(case["buildResults"]) and bool(digests[0]) and digests[0] == digests[1]
                                and case.get("matchesTrackedSource", True))
        cases[slug] = case

    installed = output / "installed"
    installed.mkdir()
    proof = Proof(binary, installed)
    verify_transport(proof, packages_a, entries, cases)
    operations["installed"] = proof.operations
    lifecycle_operations = {"install", "inactive-after-install", "activate-exact-pin",
                            "reopen-exact-pin", "refuse-substituted-activation-pin", "idempotent-reinstall"}
    expected_controls = {"refuse-untrusted", "refuse-missing-dependency"}
    for slug, case in cases.items():
        observed = [op for op in proof.operations if op["cartridge"] == slug]
        required = lifecycle_operations | {
            "refuse-tampered-transport" if slug == "ontouml-canon" else "validate-transport",
        }
        case["installedPass"] = (required <= {op["operation"] for op in observed}
                                 and all(op["expectation"] == "pass" for op in observed))
    catalog_hashes = [file_digest(path) for path in
                      (tracked / CATALOG, packages_a / "catalog.json", packages_b / "catalog.json")]
    expected_controls.add("refuse-tampered-transport")
    passed = (len(set(catalog_hashes)) == 1
              and all(case["reproducible"] and case["installedPass"] for case in cases.values())
              and expected_controls <= {op["operation"] for op in proof.operations}
              and all(op["expectation"] == "pass" for op in proof.operations))

    write_json(output / "operations.json", operations)
    now = datetime.now(ZoneInfo("Australia/Melbourne"))
    helpers = ("check_ga7_cartridge_builds.py", "check_ga_template_lifecycle.py",
               "check_m2_cartridge_lifecycle.py", "check_m3_installed_promise.py")
    receipt = {
        "schemaVersion": "ontograph.ga-7.cartridge-build-replay.v1", "issue": 2150,
        "observedAt": now.isoformat(timespec="seconds"), "timeZone": now.tzname(),
        "sourceCommit": source, "binary": runtime, "optimizedLockCommit": args.pin_commit,
        "optimizedLockSha256": lock_hash, "canonRecipeSha256": file_digest(output / CANON_BUILD),
        "catalogDigests": catalog_hashes, "trackedDataFiles": len(inventory(tracked / CATALOG.parent)),
        "checkScriptDigests": {name: file_digest(Path(__file__).with_name(name)) for name in helpers},
        "operationsSha256": file_digest(output / "operations.json"), "cases": cases,
        "result": "pass" if passed else "fail",
        "qualification": "local reproducible production data and installed lifecycle only",
        "ownerMappingReview": "default taken, pending owner confirmation",
    }
    write_json(output / "receipt.json", receipt)
    print(f"GA-7 builds {receipt['result']}: {output / 'receipt.json'}")
    return int(not passed)


if __name__ == "__main__":
    raise SystemExit(main())
