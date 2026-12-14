"""Measure an existing Console source carrier without extracting any members."""
import argparse
from collections import Counter, defaultdict
import hashlib
import json
from pathlib import Path, PurePosixPath
import tarfile


def digest(path):
    with path.open("rb") as content:
        return hashlib.file_digest(content, "sha256").hexdigest()


def measure(custody, limit):
    portable = json.loads((custody / "portable-custody.json").read_bytes())
    source = custody / "source.tar"
    manifest = custody / "tracked-sources.json"
    archive_digest = digest(source)
    manifest_digest = digest(manifest)
    artifacts = portable["artifacts"]
    if archive_digest != artifacts["sourceArchivePath"]["sha256"]:
        raise ValueError("Source tar differs from the receipt")
    if manifest_digest != artifacts["trackedSourceManifestPath"]["sha256"]:
        raise ValueError("Tracked-source manifest differs from the receipt")
    tracked = json.loads(manifest.read_bytes())
    groups = defaultdict(Counter)
    files = {}
    with tarfile.open(source, "r:") as archive:
        for member in archive:
            path = PurePosixPath(member.name)
            top = path.parts[0] if path.parts else "."
            depth = 2 if top in {"apps", "assets", "docs", "fixtures", "rust"} else 1
            group = groups["/".join(path.parts[:depth]) or "."]
            group["members"] += 1
            group["payloadBytes"] += member.size
            group["headerAndPaddingBytes"] += member.offset_data - member.offset + (-member.size) % 512
            if member.isfile():
                if path.as_posix() in files:
                    raise ValueError(f"Duplicate regular member {member.name}")
                files[path.as_posix()] = member.size
    if files.keys() != tracked.keys():
        raise ValueError("Regular member paths differ from the tracked-source manifest")
    payload = sum(row["payloadBytes"] for row in groups.values())
    headers = sum(row["headerAndPaddingBytes"] for row in groups.values())
    size = source.stat().st_size
    return {
        "schemaVersion": "ontograph.console.source-carrier-measurement.v1",
        "scope": "Existing UI7 custody archive measurement only",
        "sourceCommit": portable["sourceSha"],
        "sourceTree": portable["sourceTree"],
        "associatedBinarySha256": portable["binarySha256"],
        "archiveSha256": archive_digest,
        "trackedManifestSha256": manifest_digest,
        "archiveBytes": size,
        "maxFileBytes": limit,
        "overLimitBytes": size - limit,
        "payloadBytes": payload,
        "memberHeadersAndPaddingBytes": headers,
        "trailerBytes": size - payload - headers,
        "memberCount": sum(row["members"] for row in groups.values()),
        "regularFileCount": len(files),
        "trackedManifestFileCount": len(tracked),
        "trackedBuildNamedPathPayloadBytes": {
            part: sum(size for name, size in files.items() if part in PurePosixPath(name).parts)
            for part in ("target", "dist", "node_modules", ".tmp")
        },
        "groups": dict(sorted(groups.items(), key=lambda item: -item[1]["payloadBytes"])),
        "largestRegularFiles": [
            {"path": name, "bytes": size}
            for name, size in sorted(files.items(), key=lambda item: (-item[1], item[0]))[:12]
        ],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("custody", type=Path)
    parser.add_argument("--limit", type=int, default=2_147_483_648)
    args = parser.parse_args()
    print(json.dumps(measure(args.custody, args.limit), indent=2))


if __name__ == "__main__":
    main()
