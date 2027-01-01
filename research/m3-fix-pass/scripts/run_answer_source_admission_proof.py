#!/usr/bin/env python3
"""Exercise answer-source admission through an installed OntoGraph loopback process."""

from __future__ import annotations

import argparse
import copy
import hashlib
import json
import os
import platform
import shutil
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUTPUT = ROOT / ".tmp" / "answer-source-admission-proof" / "evidence" / "answer-source-admission-proof.json"
CANONICAL_FIXTURE = ROOT / "fixtures" / "canonical" / "assertion-evidence-thin-slice.json"
REQUEST_FIXTURE = ROOT / "fixtures" / "answer-source-admission" / "valid-route-request.json"
NON_SOURCE_COLLECTIONS = (
    "actors",
    "packages",
    "versions",
    "assertions",
    "evidence",
    "validationResults",
    "semanticGaps",
    "derivationEvents",
    "changeSets",
    "proposals",
    "reviews",
    "decisions",
    "promotions",
    "provenanceGaps",
)


def sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def tree_digest(root: Path) -> str:
    digest = hashlib.sha256()
    if not root.exists():
        return digest.hexdigest()
    for path in sorted(item for item in root.rglob("*") if item.is_file()):
        digest.update(path.relative_to(root).as_posix().encode("utf-8"))
        digest.update(b"\0")
        digest.update(path.read_bytes())
        digest.update(b"\0")
    return digest.hexdigest()


def request_json(endpoint: str, method: str, path: str, body: Any | None = None) -> dict[str, Any]:
    data = None if body is None else json.dumps(body, separators=(",", ":")).encode("utf-8")
    request = urllib.request.Request(
        endpoint + path,
        data=data,
        method=method,
        headers={"content-type": "application/json"} if data is not None else {},
    )
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            payload = response.read()
            status = response.status
    except urllib.error.HTTPError as error:
        payload = error.read()
        status = error.code
    return {"statusCode": status, "body": json.loads(payload.decode("utf-8"))}


def free_loopback_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
        listener.bind(("127.0.0.1", 0))
        return int(listener.getsockname()[1])


def init_workspace(binary: Path, runtime_root: Path, name: str) -> tuple[Path, dict[str, Any]]:
    workspace = runtime_root / name
    result = subprocess.run(
        [str(binary), "--json", "init", str(workspace), str(CANONICAL_FIXTURE)],
        cwd=runtime_root,
        text=True,
        capture_output=True,
        check=False,
    )
    if result.returncode != 0:
        raise RuntimeError(f"installed workspace init failed ({result.returncode}): {result.stderr}")
    return workspace, {
        "exitCode": result.returncode,
        "stdoutSha256": sha256_bytes(result.stdout.encode("utf-8")),
        "stderr": result.stderr,
    }


def admission_request(workspace_name: str, canonical_path: Path) -> dict[str, Any]:
    request = read_json(REQUEST_FIXTURE)
    request["workspace"] = workspace_name
    request["admission"]["expectedCanonicalDataSha256"] = sha256_bytes(canonical_path.read_bytes())
    return request


def collection_snapshot(document: dict[str, Any]) -> dict[str, Any]:
    return {name: document.get(name, []) for name in NON_SOURCE_COLLECTIONS}


def run(binary_argument: Path, output: Path, expected_git_commit: str | None) -> int:
    proof_root = output.parents[1]
    if proof_root.exists():
        shutil.rmtree(proof_root)
    install_root = proof_root / "installed"
    runtime_root = proof_root / "runtime"
    evidence_root = output.parent
    install_root.mkdir(parents=True)
    runtime_root.mkdir(parents=True)
    evidence_root.mkdir(parents=True)

    installed_binary = install_root / binary_argument.name
    shutil.copy2(binary_argument, installed_binary)
    if os.name != "nt":
        installed_binary.chmod(0o755)

    workspace, init_primary = init_workspace(installed_binary, runtime_root, "workspace")
    repeat_workspace, init_repeat = init_workspace(installed_binary, runtime_root, "workspace-repeat")
    canonical_path = workspace / "data" / "canonical.json"
    repeat_canonical_path = repeat_workspace / "data" / "canonical.json"
    canonical_before = read_json(canonical_path)
    canonical_before_bytes = canonical_path.read_bytes()
    repeat_before_bytes = repeat_canonical_path.read_bytes()
    validation_before = tree_digest(workspace / "validation")
    versioning_before = tree_digest(workspace / "versioning")

    port = free_loopback_port()
    endpoint = f"http://127.0.0.1:{port}"
    stdout_path = evidence_root / "server.stdout.txt"
    stderr_path = evidence_root / "server.stderr.txt"
    stdout_file = stdout_path.open("wb")
    stderr_file = stderr_path.open("wb")
    process = subprocess.Popen(
        [
            str(installed_binary),
            "serve",
            "--bind",
            "127.0.0.1",
            "--port",
            str(port),
            "--workspace-root",
            str(runtime_root),
            "--output",
            "json",
        ],
        cwd=runtime_root,
        stdout=stdout_file,
        stderr=stderr_file,
    )

    responses: dict[str, Any] = {}
    stopped_cleanly = False
    try:
        deadline = time.monotonic() + 20
        while True:
            if process.poll() is not None:
                raise RuntimeError(f"installed loopback process exited early with {process.returncode}")
            try:
                responses["health"] = request_json(endpoint, "GET", "/health")
                if responses["health"]["statusCode"] == 200:
                    break
            except (OSError, ValueError):
                pass
            if time.monotonic() >= deadline:
                raise RuntimeError("installed loopback process did not become ready")
            time.sleep(0.1)

        primary_request = admission_request("workspace", canonical_path)
        responses["capabilities"] = request_json(endpoint, "GET", "/imports/capabilities")
        responses["admitted"] = request_json(
            endpoint, "POST", "/imports/answer-sources", primary_request
        )
        receipt_ref = responses["admitted"]["body"].get("receiptRef", "")
        receipt_id = receipt_ref.removeprefix("answer-source-receipt:")
        responses["readback"] = request_json(
            endpoint,
            "GET",
            f"/imports/answer-sources/{urllib.parse.quote(receipt_id)}?workspace=workspace",
        )
        responses["replay"] = request_json(
            endpoint, "POST", "/imports/answer-sources", primary_request
        )

        repeat_request = admission_request("workspace-repeat", repeat_canonical_path)
        responses["repeatFreshWorkspace"] = request_json(
            endpoint, "POST", "/imports/answer-sources", repeat_request
        )

        conflict = copy.deepcopy(primary_request)
        conflict_bytes = b"Use a different seal."
        conflict["admission"]["answerBase64"] = "VXNlIGEgZGlmZmVyZW50IHNlYWwu"
        conflict["admission"]["declaredByteLength"] = len(conflict_bytes)
        conflict["admission"]["declaredSha256"] = sha256_bytes(conflict_bytes)
        responses["conflict"] = request_json(
            endpoint, "POST", "/imports/answer-sources", conflict
        )

        stale = copy.deepcopy(primary_request)
        stale["admission"]["sourceRef"] = "source:operator-answer-stale"
        stale["admission"]["artifactRef"] = "artifact:operator-answer-stale"
        stale["admission"]["idempotencyKey"] = "answer:pump-seal:stale"
        stale["admission"]["expectedCanonicalDataSha256"] = "0" * 64
        responses["stale"] = request_json(endpoint, "POST", "/imports/answer-sources", stale)

        unconfirmed = copy.deepcopy(primary_request)
        unconfirmed["admission"]["confirmed"] = False
        responses["unconfirmed"] = request_json(
            endpoint, "POST", "/imports/answer-sources", unconfirmed
        )

        malformed = copy.deepcopy(primary_request)
        malformed["admission"]["answerBase64"] = "%%%="
        responses["malformedBase64"] = request_json(
            endpoint, "POST", "/imports/answer-sources", malformed
        )

        digest_mismatch = copy.deepcopy(primary_request)
        digest_mismatch["admission"]["declaredSha256"] = "0" * 64
        responses["digestMismatch"] = request_json(
            endpoint, "POST", "/imports/answer-sources", digest_mismatch
        )

        length_mismatch = copy.deepcopy(primary_request)
        length_mismatch["admission"]["declaredByteLength"] += 1
        responses["lengthMismatch"] = request_json(
            endpoint, "POST", "/imports/answer-sources", length_mismatch
        )

        over_limit = copy.deepcopy(primary_request)
        over_limit["admission"]["declaredByteLength"] = 65_537
        responses["limitExceeded"] = request_json(
            endpoint, "POST", "/imports/answer-sources", over_limit
        )

        smuggled = copy.deepcopy(primary_request)
        smuggled["admission"]["promotionRef"] = "promotion:smuggled"
        responses["governanceFieldSmuggled"] = request_json(
            endpoint, "POST", "/imports/answer-sources", smuggled
        )

        sentinel = runtime_root / "must-not-be-read.txt"
        sentinel.write_text("caller path sentinel", encoding="utf-8")
        path_smuggled = copy.deepcopy(primary_request)
        path_smuggled["admission"]["path"] = str(sentinel)
        responses["callerPathSmuggled"] = request_json(
            endpoint, "POST", "/imports/answer-sources", path_smuggled
        )
        sentinel_unchanged = sentinel.read_text(encoding="utf-8") == "caller path sentinel"

        workspace_traversal = copy.deepcopy(primary_request)
        workspace_traversal["workspace"] = "../outside-service-root"
        responses["workspaceTraversal"] = request_json(
            endpoint, "POST", "/imports/answer-sources", workspace_traversal
        )

        responses["missingReceipt"] = request_json(
            endpoint,
            "GET",
            "/imports/answer-sources/00000000000000000000000000000000?workspace=workspace",
        )

        canonical_after = read_json(canonical_path)
        canonical_after_bytes = canonical_path.read_bytes()
        repeat_after = read_json(repeat_canonical_path)
        content_ref = responses["admitted"]["body"].get("receipt", {}).get("contentRef", "")
        content_relative = content_ref.removeprefix("ontograph-workspace:")
        persisted_content = workspace / Path(*content_relative.split("/"))
        expected_answer = b"Replace the pump seal."

        git_commit = subprocess.check_output(
            ["git", "rev-parse", "HEAD"], cwd=ROOT, text=True
        ).strip()
        if expected_git_commit is not None and git_commit != expected_git_commit:
            raise RuntimeError(
                f"checked-out commit {git_commit} does not match required head {expected_git_commit}"
            )
        proof = {
            "schemaVersion": "ontograph.answer-source-admission.executed-proof.v1",
            "issueRef": "#2092",
            "gitCommit": git_commit,
            "platform": "windows" if os.name == "nt" else "linux",
            "platformDetail": platform.platform(),
            "installed": {
                "binaryName": installed_binary.name,
                "binarySha256": sha256_bytes(installed_binary.read_bytes()),
                "sourceBinaryCopied": True,
                "runtimeSeparatedFromSourceFiles": True,
                "primaryWorkspaceInit": init_primary,
                "repeatWorkspaceInit": init_repeat,
            },
            "responses": responses,
            "actualState": {
                "canonicalBeforeSha256": sha256_bytes(canonical_before_bytes),
                "canonicalAfterSha256": sha256_bytes(canonical_after_bytes),
                "nonSourceCollectionsUnchanged": collection_snapshot(canonical_before)
                == collection_snapshot(canonical_after),
                "sourceCountDelta": len(canonical_after.get("sources", []))
                - len(canonical_before.get("sources", [])),
                "artifactCountDelta": len(canonical_after.get("artifacts", []))
                - len(canonical_before.get("artifacts", [])),
                "validationTreeUnchanged": validation_before == tree_digest(workspace / "validation"),
                "versioningTreeUnchanged": versioning_before == tree_digest(workspace / "versioning"),
                "persistedAnswerBytesSha256": sha256_bytes(persisted_content.read_bytes()),
                "persistedAnswerBytesExact": persisted_content.read_bytes() == expected_answer,
                "callerPathSentinelUnchanged": sentinel_unchanged,
                "repeatWorkspaceCanonicalBaseEqual": sha256_bytes(repeat_before_bytes)
                == sha256_bytes(canonical_before_bytes),
                "repeatWorkspaceResultEqual": responses["repeatFreshWorkspace"]["body"]
                == responses["admitted"]["body"],
                "repeatWorkspaceNonSourceCollectionsUnchanged": collection_snapshot(canonical_before)
                == collection_snapshot(repeat_after),
            },
            "qualificationBoundary": {
                "hostedWindowsAndUbuntuRequired": True,
                "wslClaimed": False,
                "sourceOnly": True,
                "answerIsEvidence": False,
                "canonicalOrGovernancePromotionClaimed": False,
            },
        }
        write_json(output, proof)
        responses["stop"] = request_json(endpoint, "POST", "/control/stop", {})
        process.wait(timeout=20)
        stopped_cleanly = process.returncode == 0
        if not stopped_cleanly:
            raise RuntimeError(f"installed loopback process exited with {process.returncode}")
    finally:
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait(timeout=5)
        stdout_file.close()
        stderr_file.close()

    proof = read_json(output)
    proof["installed"]["serverStoppedCleanly"] = stopped_cleanly
    proof["installed"]["stdoutSha256"] = sha256_bytes(stdout_path.read_bytes())
    proof["installed"]["stderrSha256"] = sha256_bytes(stderr_path.read_bytes())
    proof["responses"]["stop"] = responses["stop"]
    write_json(output, proof)
    print(f"answer-source installed proof captured: {output}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--binary", required=True, type=Path)
    parser.add_argument("--output", type=Path, default=DEFAULT_OUTPUT)
    parser.add_argument("--expected-git-commit")
    args = parser.parse_args()
    binary = args.binary.resolve()
    if not binary.is_file():
        parser.error(f"binary does not exist: {binary}")
    return run(binary, args.output.resolve(), args.expected_git_commit)


if __name__ == "__main__":
    raise SystemExit(main())
