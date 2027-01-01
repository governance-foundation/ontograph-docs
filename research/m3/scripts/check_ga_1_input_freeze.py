#!/usr/bin/env python3
"""Check the frozen GA-1 bytes without running OntoGraph or the journey."""

import argparse
import hashlib
import json
import subprocess
import tarfile
from pathlib import Path


REQUIRED_INPUTS = {
    "journey.json",
    "expected-answers.json",
    "sources/register-note.md",
    "sources/challenge.md",
    "sources/confirmed-answer.md",
    "fixtures/giancarlo-demonstration/model.json",
    "fixtures/giancarlo-demonstration/instances.json",
    "schemas/external/ontouml/ontouml-schema-v1.0.2.yaml",
}
CANON_BUILD_PATH = (
    "ontouml-canon-first-run/fixtures/ontouml-canon-product-contracts/"
    "product-canon-cartridge-build-batch-039.json"
)


def sha256(data):
    return "sha256:" + hashlib.sha256(data).hexdigest()


def require(actual, expected, label):
    if actual != expected:
        raise ValueError(f"{label}: expected {expected}, got {actual}")


def git_blob(repo, commit, path):
    return subprocess.check_output(["git", "-C", repo, "show", f"{commit}:{path}"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--archive", type=Path, required=True)
    args = parser.parse_args()
    freeze = json.loads(args.manifest.read_bytes())
    require(freeze["schemaVersion"], "ontograph.ga-1.input-freeze.v1", "freeze schema")
    inputs = freeze["inputs"]
    require({item["path"] for item in inputs}, REQUIRED_INPUTS, "required input paths")
    require(len(inputs), len(REQUIRED_INPUTS), "unique input count")
    for item in inputs:
        if "commit" in item:
            source = git_blob(args.repo, item["commit"], item["path"])
        else:
            source = (args.manifest.parent / item["path"]).read_bytes()
        require(sha256(source), item["sha256"], item["path"])

    binary = freeze["linuxArchive"]
    with args.archive.open("rb") as archive:
        require("sha256:" + hashlib.file_digest(archive, "sha256").hexdigest(),
                binary["archiveSha256"], "archive")
        archive.seek(0)
        with tarfile.open(fileobj=archive) as members:
            by_name = {entry.name.removeprefix("./"): entry for entry in members.getmembers()}
            found = {}
            for key, name in (
                ("manifestSha256", "release-manifest.json"),
                ("binarySha256", "ontograph"),
                ("canonBuildInputSha256", CANON_BUILD_PATH),
            ):
                member = by_name[name]
                if not member.isfile():
                    raise ValueError(f"Archive member {name} must be a regular file")
                found[key] = members.extractfile(member).read()
                require(sha256(found[key]), binary[key], name)
            release = json.loads(found["manifestSha256"])
            require(release["gitCommit"], binary["sourceCommit"], "source")
            require(release["targetTriple"], binary["targetTriple"], "target")
            recipe = json.loads(found["canonBuildInputSha256"])["cartridge"]
            require(
                {key: recipe[key] for key in ("cartridgeId", "version", "expectedContentDigest")},
                freeze["canon"],
                "canon build recipe pin",
            )
    print(f"Verified {len(freeze['inputs'])} frozen inputs and the exact Linux archive and executable bytes")


if __name__ == "__main__":
    main()
