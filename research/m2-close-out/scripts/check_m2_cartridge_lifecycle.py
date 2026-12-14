#!/usr/bin/env python3
"""Capture installed Linux GA cartridge lifecycle observations for #2152."""

import argparse
import copy
from datetime import datetime
from graphlib import TopologicalSorter
import hashlib
import io
import json
import os
from pathlib import Path
import platform
import subprocess
import tarfile
from zoneinfo import ZoneInfo


CANON = "cartridge:governance-foundation:ontouml-canon"
CANON_VERSION = "0.36.0"
CANON_DIGEST = "sha256:70bf44c201c79a5dcf071f93ea797a88c8677a836a282ebe32d7d5b2b7cc4bb9"
CANON_BUILD = (
    "install/ontouml-canon-first-run/fixtures/ontouml-canon-product-contracts/"
    "product-canon-cartridge-build-batch-039.json"
)
TEMPLATES = {
    "business-organisation", "core-agents", "core-location",
    "core-qualities-measurement", "core-resources-objects",
    "core-roles-relators", "core-time-events",
}
BOUNDARY = {
    "canonicalMutationAttempted": False,
    "createsEvidence": False,
    "createsApproval": False,
    "createsPromotion": False,
}


def digest(data):
    return "sha256:" + hashlib.sha256(data).hexdigest()


def file_digest(path):
    return digest(path.read_bytes())


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def git(repo, *args):
    return subprocess.check_output(["git", "-C", repo, *args])


def unpack(archive, target):
    with tarfile.open(fileobj=archive) as source:
        source.extractall(target, filter="data")


def install_archive(repo, archive, output):
    install = output / "install"
    archive_hash = file_digest(archive)
    with archive.open("rb") as source:
        unpack(source, install)
    manifest = json.loads((install / "release-manifest.json").read_bytes())
    binary = install / "ontograph"
    checksums = dict(line.split(maxsplit=1)[::-1] for line in
                     (install / "checksums.txt").read_text(encoding="utf-8").splitlines())
    binary_hash = file_digest(binary)
    if checksums["ontograph"] != binary_hash:
        raise ValueError("Installed binary checksum mismatch")
    commit = git(repo, "rev-parse", manifest["gitCommit"] + "^{commit}").decode().strip()
    if manifest["gitCommit"] != commit or manifest["targetTriple"] != "x86_64-linux":
        raise ValueError("Expected an exact Linux x86-64 package source")
    return binary, {
        "sourceCommit": commit,
        "archiveSha256": archive_hash,
        "binarySha256": binary_hash,
        "manifestSha256": file_digest(install / "release-manifest.json"),
        "targetTriple": manifest["targetTriple"],
    }


def pin(cartridge_id, version, content_digest):
    return {"cartridgeId": cartridge_id, "version": version, "contentDigest": content_digest}


def has_pin(record, expected):
    return all(record.get(key) == value for key, value in expected.items())


def payload_digest(payload):
    payload_bytes = b"".join(
        (item["path"] + "\0" + item["content"] + "\0").encode("utf-8") for item in payload
    )
    return digest(payload_bytes)


def wrapped_package(entry, folder, source_commit, sealed_at, deps, known_wrappers):
    template = json.loads((folder / "cartridge.json").read_bytes())
    if not has_pin(template, pin(entry["cartridgeId"], entry["version"], entry["contentDigest"])):
        raise ValueError("Template pin differs from catalog")
    payload = [
        {"path": path.relative_to(folder).as_posix(), "content": path.read_bytes().decode("utf-8")}
        for path in sorted(folder.rglob("*")) if path.is_file()
    ]
    return {
        "manifest": {
            **pin(entry["cartridgeId"], entry["version"], payload_digest(payload)),
            "publisher": template["publisher"],
            "createdAt": sealed_at,
            "sourceRefs": [
                f"git:governance-foundation/ontograph@{source_commit}:cartridges/{folder.name}/cartridge.json",
                *template["sourceRefs"],
            ],
            "ontographCompatibility": template["ontographCompatibility"],
            "dependencies": [
                {
                    "cartridgeId": dep_id,
                    "versionReq": "=" + deps[dep_id]["version"],
                    "exactContentDigest": known_wrappers[dep_id]["contentDigest"],
                    "required": True,
                }
                for dep_id in deps
            ],
            "capabilities": {},
            "trust": {
                "decisionRef": "trust:m2-local-proof-required",
                "policyRef": "policy:m2-local-proof-required",
                "trusted": False,
            },
        },
        "normalizedPayload": payload,
        "boundary": BOUNDARY,
    }


class Proof:
    def __init__(self, binary, output):
        self.binary = binary
        self.output = output
        self.operations = []
        self.env = {key: value for key, value in os.environ.items() if not key.startswith("ONTOGRAPH_")}
        self.env["PATH"] = "/usr/bin:/bin"

    def run(self, cartridge, operation, *argv, evaluate):
        command = [str(self.binary), "--json", "--diagnostic-format=json", *argv]
        process = subprocess.run(command, cwd=self.output, env=self.env, capture_output=True,
                                 text=True, timeout=90, check=False)
        document = {}
        for stream in (process.stdout, process.stderr):
            try:
                document = json.loads(stream)
                break
            except json.JSONDecodeError:
                continue
        passed = bool(evaluate(process.returncode, document)) if isinstance(document, dict) else False
        self.operations.append({
            "cartridge": cartridge, "operation": operation, "arguments": command[1:],
            "exitCode": process.returncode, "stdout": process.stdout, "stderr": process.stderr,
            "expectation": "pass" if passed else "fail",
        })
        return document, passed

    def install_activate(self, name, package, path, expected, *, original=False):
        absolute_registry = self.output / "registry.json"
        registry_before = file_digest(absolute_registry) if absolute_registry.exists() else None
        mode = "m2-" + name
        install = ["cartridge", "install", str(path), "--registry", "registry.json"]
        if not original:
            install.append("--trust-local")
        _, installed = self.run(
            name, "install", *install, evaluate=lambda code, doc: code == 0
            and doc.get("report", {}).get("status") == "installed"
            and has_pin(doc["report"].get("registryRecord", {}), expected)
            and doc["report"].get("boundary") == BOUNDARY,
        )
        if not installed:
            registry_after = file_digest(absolute_registry) if absolute_registry.exists() else None
            self.operations[-1]["registryUnchanged"] = registry_before == registry_after
            pending = ["install-does-not-activate", "explicit-activation", "reopened-exact-pin",
                       "tampered-payload"]
            if package["manifest"].get("dependencies"):
                pending.append("substituted-dependency")
            for operation in pending:
                self.operations.append({
                    "cartridge": name, "operation": operation, "expectation": "blocked",
                    "reason": "The predecessor lifecycle install failed.",
                })
            return
        scope = ["--workspace", "workspace", "--work-mode", mode]
        canonical_path = self.output / "workspace/data/canonical.json"
        before = file_digest(canonical_path) if canonical_path.exists() else None
        self.run(
            name, "install-does-not-activate", "cartridge", "status", *scope,
            evaluate=lambda code, doc: code == 0 and doc.get("report", {}).get("activeCount") == 0,
        )
        self.run(
            name, "explicit-activation", "cartridge", "activate",
            f'{expected["cartridgeId"]}@{expected["version"]}', *scope,
            "--registry", "registry.json", "--reason", "M2 exact cartridge lifecycle proof",
            evaluate=lambda code, doc: code == 0 and doc.get("report", {}).get("status") == "activated"
            and has_pin(doc["report"].get("activationRecord", {}), expected)
            and doc["report"]["activationRecord"].get("workMode") == mode
            and doc["report"]["activationRecord"].get("boundary") == BOUNDARY,
        )
        self.run(
            name, "reopened-exact-pin", "cartridge", "status", *scope,
            evaluate=lambda code, doc: code == 0 and doc.get("report", {}).get("activeCount") == 1
            and has_pin(doc["report"]["activeActivations"][0], expected)
            and doc["report"]["activeActivations"][0].get("workMode") == mode
            and (file_digest(canonical_path) if canonical_path.exists() else None) == before,
        )
        original_registry = file_digest(absolute_registry)

        def rejected(operation, broken, diagnostic):
            bad_path = self.output / f"packages/{name}-{operation}.json"
            write_json(bad_path, broken)
            self.run(
                name, operation, "cartridge", "install", str(bad_path.relative_to(self.output)),
                "--registry", "registry.json", "--trust-local",
                evaluate=lambda _, doc: doc.get("report", {}).get("ok") is False
                and diagnostic in {item["code"] for item in doc["report"].get("diagnostics", [])}
                and file_digest(absolute_registry) == original_registry,
            )

        tampered = copy.deepcopy(package)
        tampered["normalizedPayload"][0]["content"] += "\nM2 tamper control\n"
        rejected("tampered-payload", tampered, "CARTRIDGE_DIGEST_MISMATCH")
        if package["manifest"].get("dependencies"):
            substituted = copy.deepcopy(package)
            substituted["manifest"]["dependencies"][0]["exactContentDigest"] = "sha256:" + "0" * 64
            rejected("substituted-dependency", substituted, "CARTRIDGE_MISSING_DEPENDENCY")


def run_templates(proof, source_commit, sealed_at):
    catalog_path = proof.output / "cartridges/catalog.json"
    entries = json.loads(catalog_path.read_bytes())["entries"]
    if len(entries) != len(TEMPLATES) or {entry["location"] for entry in entries} != TEMPLATES:
        raise ValueError("Unexpected GA cartridge denominator")
    catalogue = {entry["cartridgeId"]: entry for entry in entries}
    wrappers = {}
    receipts = {}

    order = TopologicalSorter({
        entry["cartridgeId"]: [dep["cartridgeId"] for dep in entry["dependencies"]]
        for entry in entries
    })
    for key in order.static_order():
        entry = catalogue[key]
        cartridge_id, name = entry["cartridgeId"], entry["location"]
        template_pin = pin(cartridge_id, entry["version"], entry["contentDigest"])
        deps = {}
        for dependency in entry["dependencies"]:
            dep_id = dependency["cartridgeId"]
            dep_entry = catalogue[dep_id]
            if dep_entry["contentDigest"] != dependency["exactContentDigest"]:
                raise ValueError(f"Catalog digest differs from declared dependency: {dep_id}")
            deps[dep_id] = dep_entry
        relative = f"cartridges/{name}"
        _, checked = proof.run(
            name, "original-template-check", "cartridge", "check", relative, "--catalog",
            "cartridges/catalog.json",
            evaluate=lambda code, doc: code == 0 and doc.get("status") == "pass"
            and len(doc.get("checks", [])) == 10
            and all(item["status"] == "pass" for item in doc["checks"]),
        )
        _, direct = proof.run(
            name, "direct-template-install", "cartridge", "install", f"{relative}/cartridge.json",
            "--registry", f"direct-{name}.json", "--trust-local",
            evaluate=lambda code, doc: code == 0 and doc.get("report", {}).get("status") == "installed"
            and has_pin(doc["report"].get("registryRecord", {}), template_pin),
        )
        if not direct:
            proof.operations[-1]["registryUnchanged"] = not (proof.output / f"direct-{name}.json").exists()
        folder = proof.output / relative
        package = wrapped_package(entry, folder, source_commit, sealed_at, deps, wrappers)
        expected = pin(cartridge_id, entry["version"], package["manifest"]["contentDigest"])
        wrappers[cartridge_id] = expected
        path = Path(f"packages/{name}.json")
        write_json(proof.output / path, package)
        receipts[name] = {
            "publishedTemplatePin": template_pin,
            "lifecycleWrapperPin": expected,
            "wrapperFixtureSha256": file_digest(proof.output / path),
            "wrapperDependencyPins": package["manifest"]["dependencies"],
            "originalTemplateCheck": checked,
            "directTemplateInstall": direct,
        }
        proof.install_activate(name, package, path, expected)

    return receipts


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument("--source-commit", required=True)
    parser.add_argument("--archive", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    source_commit = git(args.repo, "rev-parse", args.source_commit + "^{commit}").decode().strip()
    output = args.output.resolve()
    if platform.system() != "Linux" or any((parent / ".git").exists() for parent in output.parents):
        raise ValueError("Run installed evidence on Linux outside a source checkout")
    output.mkdir(parents=True, exist_ok=False)
    started = datetime.now(ZoneInfo("Australia/Melbourne"))
    binary, binary_receipt = install_archive(args.repo, args.archive, output)
    unpack(io.BytesIO(git(args.repo, "archive", source_commit, "cartridges")), output)
    (output / "packages").mkdir()
    proof = Proof(binary, output)
    _, initialized = proof.run(
        "shared", "workspace-init", "init", "workspace",
        evaluate=lambda code, doc: code == 0 and doc.get("status") == "initialized",
    )
    if not initialized:
        raise RuntimeError("Installed workspace initialization failed")
    built, built_ok = proof.run(
        "ontouml-canon", "official-canon-build", "ontouml-canon-cartridge-build", CANON_BUILD,
        evaluate=lambda code, doc: code == 0 and doc.get("ok") is True
        and has_pin(doc["cartridge"]["manifest"], pin(CANON, CANON_VERSION, CANON_DIGEST)),
    )
    canon = {"officialBuildInputSha256": file_digest(output / CANON_BUILD)}
    if built_ok:
        expected = pin(CANON, CANON_VERSION, CANON_DIGEST)
        path = Path("packages/ontouml-canon.json")
        write_json(output / path, built["cartridge"])
        proof.install_activate("ontouml-canon", built["cartridge"], path, expected, original=True)
        canon.update({"officialPin": expected, "fixtureSha256": file_digest(output / path)})
    sealed_at = git(args.repo, "show", "-s", "--format=%aI", source_commit).decode().strip()
    cases = run_templates(proof, source_commit, sealed_at)
    cases["ontouml-canon"] = canon
    for name, case in cases.items():
        operations = [row for row in proof.operations if row["cartridge"] == name]
        case["pass"] = sum(row["expectation"] == "pass" for row in operations)
        case["fail"] = sum(row["expectation"] == "fail" for row in operations)
        case["blocked"] = sum(row["expectation"] == "blocked" for row in operations)
    write_json(output / "operations.json", proof.operations)
    write_json(output / "receipt.json", {
        "schemaVersion": "ontograph.m2.cartridge-lifecycle-evidence.v1",
        "cartridgeSourceCommit": source_commit,
        "catalogSha256": file_digest(output / "cartridges/catalog.json"),
        "scriptSha256": file_digest(Path(__file__)),
        "observedAt": started.isoformat(timespec="seconds"),
        "timeZone": started.tzname(),
        "binary": binary_receipt,
        "cases": cases,
        "operationsSha256": file_digest(output / "operations.json"),
        "externalStandardsValidationInThisRun": False,
        "scope": "installed Linux lifecycle and original template verification",
    })
    return 1 if any(case["fail"] for case in cases.values()) else 0


if __name__ == "__main__":
    raise SystemExit(main())
