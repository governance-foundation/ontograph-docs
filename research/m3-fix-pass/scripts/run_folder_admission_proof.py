#!/usr/bin/env python3
"""Exercise ADR-011 through a staged installed OntoGraph loopback process."""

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
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUTPUT = ROOT / ".tmp" / "folder-admission-proof" / "evidence" / "folder-admission-proof.json"
CANONICAL_FIXTURE = ROOT / "fixtures" / "canonical" / "assertion-evidence-thin-slice.json"
REQUEST_FIXTURE = ROOT / "fixtures" / "folder-admission" / "valid-request.json"
REQUEST_MEDIA_TYPE = "application/vnd.ontograph.folder-admission+json;version=1"
NON_SOURCE_COLLECTIONS = (
    "actors", "packages", "versions", "assertions", "evidence", "validationResults",
    "semanticGaps", "derivationEvents", "changeSets", "proposals", "reviews",
    "decisions", "promotions", "provenanceGaps",
)


def sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def jcs(value: Any) -> bytes:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


def external_key(namespace: str, value: Any) -> str:
    return f"{namespace}:sha256:{sha256_bytes(jcs(value))}"


def read_json(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path: Path, value: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def tree_digest(root: Path) -> str:
    digest = hashlib.sha256()
    if root.exists():
        for path in sorted(item for item in root.rglob("*") if item.is_file()):
            digest.update(path.relative_to(root).as_posix().encode("utf-8"))
            digest.update(b"\0")
            digest.update(path.read_bytes())
            digest.update(b"\0")
    return digest.hexdigest()


def request_http(
    endpoint: str,
    method: str,
    path: str,
    body: Any | bytes | None = None,
    content_type: str | None = None,
) -> dict[str, Any]:
    if body is None:
        data = None
    elif isinstance(body, bytes):
        data = body
    else:
        data = json.dumps(body, separators=(",", ":")).encode("utf-8")
    headers = {"content-type": content_type} if data is not None and content_type else {}
    request = urllib.request.Request(endpoint + path, data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            payload = response.read()
            status = response.status
            response_content_type = response.headers.get("content-type")
    except urllib.error.HTTPError as error:
        payload = error.read()
        status = error.code
        response_content_type = error.headers.get("content-type")
    return {
        "statusCode": status,
        "contentType": response_content_type,
        "body": json.loads(payload.decode("utf-8")),
    }


def free_loopback_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as listener:
        listener.bind(("127.0.0.1", 0))
        return int(listener.getsockname()[1])


def request_oversized_header(port: int) -> dict[str, Any]:
    declared_length = 12_582_913
    request = (
        "POST /imports/folder-admissions HTTP/1.1\r\n"
        "Host: 127.0.0.1\r\n"
        f"Content-Type: {REQUEST_MEDIA_TYPE}\r\n"
        f"Content-Length: {declared_length}\r\n"
        "Connection: close\r\n\r\n"
    ).encode("ascii")
    with socket.create_connection(("127.0.0.1", port), timeout=20) as connection:
        connection.sendall(request)
        response = connection.makefile("rb")
        status_line = response.readline().decode("ascii").strip()
        status_code = int(status_line.split()[1])
        headers: dict[str, str] = {}
        while True:
            line = response.readline().decode("ascii")
            if line in {"\r\n", "\n", ""}:
                break
            name, value = line.split(":", 1)
            headers[name.lower()] = value.strip()
        payload = response.read(int(headers.get("content-length", "0")))
    return {
        "statusCode": status_code,
        "contentType": headers.get("content-type"),
        "declaredContentLength": declared_length,
        "body": json.loads(payload.decode("utf-8")),
    }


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


def bind_request(
    workspace_ref: str,
    canonical_path: Path,
    capabilities: dict[str, Any],
) -> dict[str, Any]:
    request = read_json(REQUEST_FIXTURE)
    request["workspaceRef"] = workspace_ref
    request["expectedCanonicalDataSha256"] = sha256_bytes(canonical_path.read_bytes())
    request["capabilitySnapshotDigest"] = f"sha256:{sha256_bytes(jcs(capabilities))}"
    request["idempotencyKey"] = external_key(
        "folder-admission",
        {
            "contractVersion": request["contractVersion"],
            "workspaceRef": workspace_ref,
            "snapshotExternalKey": request["snapshotExternalKey"],
            "expectedCanonicalDataSha256": request["expectedCanonicalDataSha256"],
        },
    )
    return request


def collection_snapshot(document: dict[str, Any]) -> dict[str, Any]:
    return {name: document.get(name, []) for name in NON_SOURCE_COLLECTIONS}


def post(endpoint: str, request: dict[str, Any]) -> dict[str, Any]:
    return request_http(endpoint, "POST", "/imports/folder-admissions", request, REQUEST_MEDIA_TYPE)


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
    stale_workspace, init_stale = init_workspace(installed_binary, runtime_root, "workspace-stale")
    canonical_path = workspace / "data" / "canonical.json"
    stale_canonical_path = stale_workspace / "data" / "canonical.json"
    canonical_before = read_json(canonical_path)
    canonical_before_bytes = canonical_path.read_bytes()
    stale_before_bytes = stale_canonical_path.read_bytes()
    validation_before = tree_digest(workspace / "validation")
    versioning_before = tree_digest(workspace / "versioning")

    sentinel = runtime_root / "must-not-be-read.txt"
    sentinel.write_text("caller path sentinel", encoding="utf-8")

    port = free_loopback_port()
    endpoint = f"http://127.0.0.1:{port}"
    stdout_path = evidence_root / "server.stdout.txt"
    stderr_path = evidence_root / "server.stderr.txt"
    stdout_file = stdout_path.open("wb")
    stderr_file = stderr_path.open("wb")
    process = subprocess.Popen(
        [
            str(installed_binary), "serve", "--bind", "127.0.0.1", "--port", str(port),
            "--workspace-root", str(runtime_root), "--output", "json",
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
                responses["health"] = request_http(endpoint, "GET", "/health")
                if responses["health"]["statusCode"] == 200:
                    break
            except (OSError, ValueError):
                pass
            if time.monotonic() >= deadline:
                raise RuntimeError("installed loopback process did not become ready")
            time.sleep(0.1)

        responses["capabilities"] = request_http(endpoint, "GET", "/imports/capabilities")
        capabilities = responses["capabilities"]["body"]
        primary_request = bind_request("workspace", canonical_path, capabilities)
        responses["admitted"] = post(endpoint, primary_request)
        selectors = responses["admitted"]["body"].get("readback", {}).get("selectors", [])
        responses["readback"] = [
            request_http(endpoint, selector["method"], selector["path"])
            for selector in selectors
        ]
        responses["replay"] = post(endpoint, primary_request)

        stale = bind_request("workspace-stale", stale_canonical_path, capabilities)
        stale["expectedCanonicalDataSha256"] = "0" * 64
        stale["idempotencyKey"] = external_key(
            "folder-admission",
            {
                "contractVersion": stale["contractVersion"],
                "workspaceRef": stale["workspaceRef"],
                "snapshotExternalKey": stale["snapshotExternalKey"],
                "expectedCanonicalDataSha256": stale["expectedCanonicalDataSha256"],
            },
        )
        responses["stale"] = post(endpoint, stale)

        malformed = copy.deepcopy(primary_request)
        malformed["artifacts"][1]["markdownCapture"]["contentBase64"] = "%%%="
        responses["malformedBase64"] = post(endpoint, malformed)

        wrong_version = copy.deepcopy(primary_request)
        wrong_version["contractVersion"] = "ontograph.folder-admission.request.v2"
        responses["wrongVersion"] = post(endpoint, wrong_version)

        digest_mismatch = copy.deepcopy(primary_request)
        digest_mismatch["artifacts"][1]["markdownCapture"]["contentBase64"] = "IyBYb3RlCg=="
        responses["digestMismatch"] = post(endpoint, digest_mismatch)

        unknown = copy.deepcopy(primary_request)
        unknown["promotionRef"] = "promotion:smuggled"
        responses["unknownField"] = post(endpoint, unknown)

        path_smuggled = copy.deepcopy(primary_request)
        path_smuggled["callerPath"] = str(sentinel)
        responses["callerPathSmuggled"] = post(endpoint, path_smuggled)

        responses["wrongMediaType"] = request_http(
            endpoint, "POST", "/imports/folder-admissions", primary_request, "application/json"
        )

        responses["overLimitBody"] = request_oversized_header(port)

        canonical_after = read_json(canonical_path)
        canonical_after_bytes = canonical_path.read_bytes()
        artifact_readbacks = [
            item["body"] for item in responses["readback"]
            if item["body"].get("object", {}).get("properties", {}).get("objectType") == "Artifact"
        ]
        captured = next(
            item for item in artifact_readbacks
            if item["object"].get("properties", {}).get("artifactKind") == "CapturedSourceText"
        )
        content_ref = captured["object"]["properties"]["uri"]
        content_relative = content_ref.removeprefix("ontograph-workspace:")
        persisted_content = workspace / Path(*content_relative.split("/"))
        expected_content = b"# Note\n"

        git_commit = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
        if expected_git_commit is not None and git_commit != expected_git_commit:
            raise RuntimeError(
                f"checked-out commit {git_commit} does not match required head {expected_git_commit}"
            )
        proof = {
            "schemaVersion": "ontograph.folder-admission.executed-proof.v1",
            "issueRef": "#2069-I5",
            "adrRef": "ADR-011",
            "gitCommit": git_commit,
            "platform": "windows" if os.name == "nt" else "linux",
            "platformDetail": platform.platform(),
            "installed": {
                "binaryName": installed_binary.name,
                "binarySha256": sha256_bytes(installed_binary.read_bytes()),
                "sourceBinaryCopied": True,
                "runtimeSeparatedFromSourceFiles": True,
                "primaryWorkspaceInit": init_primary,
                "staleWorkspaceInit": init_stale,
                "bindAddress": "127.0.0.1",
            },
            "responses": responses,
            "actualState": {
                "canonicalBeforeSha256": sha256_bytes(canonical_before_bytes),
                "canonicalAfterSha256": sha256_bytes(canonical_after_bytes),
                "staleWorkspaceCanonicalUnchanged": stale_canonical_path.read_bytes() == stale_before_bytes,
                "nonSourceCollectionsUnchanged": collection_snapshot(canonical_before) == collection_snapshot(canonical_after),
                "sourceCountDelta": len(canonical_after.get("sources", [])) - len(canonical_before.get("sources", [])),
                "artifactCountDelta": len(canonical_after.get("artifacts", [])) - len(canonical_before.get("artifacts", [])),
                "validationTreeUnchanged": validation_before == tree_digest(workspace / "validation"),
                "versioningTreeUnchanged": versioning_before == tree_digest(workspace / "versioning"),
                "persistedCapturedBytesExact": persisted_content.read_bytes() == expected_content,
                "persistedCapturedBytesSha256": sha256_bytes(persisted_content.read_bytes()),
                "callerPathSentinelUnchanged": sentinel.read_text(encoding="utf-8") == "caller path sentinel",
            },
            "qualificationBoundary": {
                "hostedWindowsAndUbuntuRequired": True,
                "wslClaimed": False,
                "sourceOnly": True,
                "importerApplicationClaimed": False,
                "sourceBundleUsed": False,
                "promotionClaimed": False,
            },
        }
        write_json(output, proof)
        responses["stop"] = request_http(endpoint, "POST", "/control/stop", {}, "application/json")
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
    print(f"folder-admission installed proof captured: {output}")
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
