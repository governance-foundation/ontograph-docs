"""Produce and verify the signed Console build input inventory."""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import subprocess
import tarfile

MAX_FILE = 2 * 1024**3
MAX_TOTAL = 3 * 1024**3
MAX_INVENTORY = 32 * 1024**2
MAX_ENTRIES = 100000
ROOT = Path(__file__).resolve().parents[2]
CONTRACT = "ontograph.console-source-references.v1"
LIBRARIES = ("console-contracts", "console-tokens", "console-components", "console-client",
             "console-shell", "console-graph", "console-operations")
PREFIXES = (
    *(f"packages/{name}" for name in LIBRARIES),
    "apps/ontograph-console", "apps/ontograph-console-storybook", "fixtures/console",
    "schemas/ontograph/console", "schemas/ontograph/product-inputs/candidate-change-set-validation.v1.schema.json",
    "scripts/console-acceptance", "scripts/console-live-acceptance", "scripts/console-package",
    "scripts/console-fixtures", "scripts/console-check",
)
CARRIER_ARTIFACTS = {
    "sourceArchivePath": "sourceArchiveSha256", "buildLogPath": "buildLogSha256",
    "trackedSourceManifestPath": "trackedSourceManifestSha256", "appDistManifestPath": "appDistManifestSha256",
    "referenceManifestPath": "referenceManifestSha256", "referenceSignaturePath": "referenceSignatureSha256",
    "sourceCommitObjectPath": "sourceCommitObjectSha256", "nativeLockPath": "nativeLockSha256",
    "nativeManifestPath": "nativeManifestSha256",
}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def oid(text):
    return isinstance(text, str) and bool(re.fullmatch(r"[0-9a-f]{40}", text))


def hex_digest(text):
    return isinstance(text, str) and bool(re.fullmatch(r"[0-9a-f]{64}", text))


def valid_path(name):
    return (isinstance(name, str) and name and not name.startswith("/") and not any(c in name for c in "\\:\x00")
            and all(part not in {"", ".", ".."} for part in name.split("/")))


def carrier_member(name):
    return any(name == prefix or name.startswith(prefix + "/") for prefix in PREFIXES) and not (
        name.endswith(".md") or any(part in {".tmp", "target", "node_modules", "dist"} for part in name.split("/"))
    )


def git(checkout, *args):
    return subprocess.check_output(["git", "-C", str(checkout), *args])


def signer(checkout=ROOT):
    value = os.environ.get("ONTOGRAPH_CONSOLE_CUSTODY_SIGNER") or git(checkout, "config", "--get", "user.signingkey").decode().strip()
    value = value.upper()
    require(re.fullmatch(r"[0-9A-F]{40}", value), "Console custody requires a trusted OpenPGP fingerprint")
    return value


def verify_signature(manifest, signature, fingerprint):
    result = subprocess.run(["gpg", "--no-options", "--batch", "--no-auto-key-retrieve", "--status-fd=1",
                             "--verify", str(signature), str(manifest)], capture_output=True, text=True, timeout=30)
    records = [line.split()[2:] for line in result.stdout.splitlines() if line.startswith("[GNUPG:] VALIDSIG ")]
    require(result.returncode == 0 and len(records) == 1 and fingerprint in {records[0][0], records[0][-1]},
            "Console source reference signature is invalid or from a different signer")


def git_tree(entries):
    tree = {}
    for path, mode, blob in entries:
        parent = tree
        parts = PurePosixPath(path).parts
        for part in parts[:-1]:
            parent = parent.setdefault(part, {})
            require(isinstance(parent, dict), "Git archive file/directory collision")
        require(parts[-1] not in parent, "Duplicate Git archive member")
        parent[parts[-1]] = (mode, blob)

    def encode(node):
        data = bytearray()
        for name in sorted(node, key=lambda key: key.encode("utf-8") + (b"/" if isinstance(node[key], dict) else b"")):
            value = node[name]
            mode, blob = ("40000", encode(value)) if isinstance(value, dict) else value
            data.extend(mode.encode() + b" " + name.encode("utf-8") + b"\0" + bytes.fromhex(blob))
        return hashlib.sha1(b"tree " + str(len(data)).encode() + b"\0" + data).hexdigest()

    return encode(tree)


def records_from_commit(checkout, source):
    inventory = git(checkout, "ls-tree", "-rz", "--full-tree", source).split(b"\0")
    require(inventory[-1] == b"" and 1 < len(inventory) <= MAX_ENTRIES + 1, "Missing/oversized source inventory")
    checksums = {}
    result = []
    with subprocess.Popen(["git", "-C", str(checkout), "cat-file", "--batch"],
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE) as process:
        try:
            for entry in inventory[:-1]:
                metadata, path = entry.decode().split("\t", 1)
                mode, kind, blob = metadata.split(" ")
                require(valid_path(path) and mode in {"100644", "100755"} and kind == "blob" and oid(blob),
                        "Source inventory contains a nonportable path or non-regular file")
                if blob not in checksums:
                    process.stdin.write(blob.encode() + b"\n")
                    process.stdin.flush()
                    actual, actual_kind, size = process.stdout.readline().decode().split()
                    require((actual, actual_kind) == (blob, kind), "Git did not supply the requested source blob")
                    remaining = int(size)
                    checksum = hashlib.sha256()
                    while remaining:
                        chunk = process.stdout.read(min(remaining, 1024**2))
                        require(chunk, "Truncated Git source blob")
                        checksum.update(chunk)
                        remaining -= len(chunk)
                    require(process.stdout.read(1) == b"\n", "Unexpected Git blob stream terminator")
                    checksums[blob] = checksum.hexdigest()
                result.append([path, mode, blob, checksums[blob]])
        finally:
            process.stdin.close()
            if process.poll() is None:
                process.terminate()
    return result


def load_inventory(path):
    require(path.stat().st_size <= MAX_INVENTORY, "Console source reference manifest exceeds its bound")

    def unique(items):
        result = dict(items)
        require(len(result) == len(items), "Duplicate source reference manifest field")
        return result

    return json.loads(path.read_bytes(), object_pairs_hook=unique)


def verify_carrier(archive, manifest, signature, commit_object, expected_source, expected_tree, fingerprint):
    require(archive.stat().st_size <= MAX_FILE, "Console source carrier exceeds the 2 GiB limit")
    require(manifest.stat().st_size <= MAX_INVENTORY and signature.stat().st_size <= 64 * 1024
            and commit_object.stat().st_size <= 1024**2, "Oversized source reference proof")
    verify_signature(manifest, signature, fingerprint)
    value = load_inventory(manifest)
    require(value.get("contract") == CONTRACT and oid(expected_source) and oid(expected_tree)
            and value.get("sourceCommit") == expected_source and value.get("sourceTree") == expected_tree
            and value.get("archiveSha256") == digest(archive), "Console source reference binding differs")
    raw_commit = commit_object.read_bytes()
    require(raw_commit.startswith(f"tree {expected_tree}\n".encode()) and hashlib.sha1(
        b"commit " + str(len(raw_commit)).encode() + b"\0" + raw_commit
    ).hexdigest() == expected_source, "Retained Git commit does not identify the referenced source tree")
    entries = value.get("files")
    require(isinstance(entries, list) and 0 < len(entries) <= MAX_ENTRIES, "Missing/oversized source inventory")
    all_paths, selected = set(), {}
    for row in entries:
        require(isinstance(row, list) and len(row) == 4, "Invalid source inventory row")
        name, mode, blob, sha256 = row
        require(valid_path(name) and name not in all_paths and mode in {"100644", "100755"}
                and oid(blob) and hex_digest(sha256), "Invalid or duplicate source inventory file")
        all_paths.add(name)
        if carrier_member(name):
            selected[name] = (mode, blob, sha256)
    require(git_tree(row[:3] for row in entries) == expected_tree and selected, "Source inventory does not reproduce the selected Git tree")
    directories = {parent.as_posix() for name in selected for parent in PurePosixPath(name).parents}
    archived, total = set(), 0
    with tarfile.open(archive, mode="r:") as tar:
        require(tar.pax_headers.get("comment") == expected_source, "Git archive commit mismatch")
        for index, member in enumerate(tar):
            name = member.name
            require(index < MAX_ENTRIES and valid_path(name), "Unsafe or oversized source carrier inventory")
            if member.isdir():
                require(name in directories, "Unlisted source carrier directory")
                continue
            require(member.isfile() and name in selected and name not in archived and member.size <= MAX_FILE,
                    "Unknown, duplicate, linked or oversized source carrier file")
            total += member.size
            require(total <= MAX_TOTAL, "Expanded source carrier size bound exceeded")
            mode, blob, sha256 = selected[name]
            git_blob = hashlib.sha1(b"blob " + str(member.size).encode() + b"\0")
            checksummed = hashlib.sha256()
            with tar.extractfile(member) as stream:
                while chunk := stream.read(1024**2):
                    git_blob.update(chunk)
                    checksummed.update(chunk)
            require(mode == ("100755" if member.mode & 0o111 else "100644") and blob == git_blob.hexdigest()
                    and sha256 == checksummed.hexdigest(), f"Source carrier bytes or mode differ: {name}")
            archived.add(name)
    require(archived == selected.keys(), "Source carrier does not include all required files")
    return value, {name: row[2] for name, row in selected.items()}


def write_carrier(checkout, source, tree, output, native):
    entries = records_from_commit(checkout, source)
    selected = [row[0] for row in entries if carrier_member(row[0])]
    require(selected, "Console source carrier is empty")
    archive = output / "source.tar"
    git(checkout, "archive", "--format=tar", f"--output={archive}", source, "--", *selected)
    require(archive.stat().st_size <= MAX_FILE, "Console source carrier exceeds the 2 GiB limit")
    reference, signature, raw_commit = (output / name for name in ("source-references.json", "source-references.sig", "source-commit.txt"))
    raw_commit.write_bytes(git(checkout, "cat-file", "commit", source))
    reference.write_text(json.dumps({"contract": CONTRACT, "sourceCommit": source, "sourceTree": tree,
                                    "archiveSha256": digest(archive), "native": native, "files": entries},
                                    ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    fingerprint = signer(checkout)
    subprocess.run(["gpg", "--batch", "--local-user", fingerprint, "--output", str(signature),
                    "--detach-sign", str(reference)], check=True, timeout=30)
    _, tracked = verify_carrier(archive, reference, signature, raw_commit, source, tree, fingerprint)
    return tracked
