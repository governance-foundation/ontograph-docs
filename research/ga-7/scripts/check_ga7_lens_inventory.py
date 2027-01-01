"""Probe every declared cross-cartridge model specialization on installed Linux."""

import argparse
from collections import defaultdict
from datetime import datetime
import io
import json
import os
from pathlib import Path
import re
from zoneinfo import ZoneInfo

from check_m2_active_cartridge_query import REQUEST_SCHEMA, WORKSPACE, query, setup, snapshot
from check_m2_cartridge_lifecycle import file_digest, git, install_archive, unpack, write_json
from check_m2_cross_cartridge_query import require, serve


def read(path):
    return json.loads(path.read_bytes())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ("repo", "archive", "output"):
        parser.add_argument("--" + option, required=True, type=Path)
    parser.add_argument("--lock-commit", required=True)
    args = parser.parse_args()
    output = args.output.resolve()
    require(not any((parent / ".git").exists() for parent in output.parents), "Use an output outside all checkouts")
    require(re.fullmatch("[0-9a-f]{40}", args.lock_commit), "Use the exact signed lock")
    git(args.repo, "verify-commit", args.lock_commit)
    lock = json.loads(git(args.repo, "show", f"{args.lock_commit}:fixtures/ga-1-linux/pins-optimized.json"))["linuxArchive"]
    require(file_digest(args.archive) == lock["archiveSha256"], "Substituted Linux archive")
    output.mkdir(parents=True)
    binary, native = install_archive(args.repo, args.archive, output)
    require(all(lock[key] == value for key, value in native.items()), "Installed bytes differ from signed Linux lock")
    runtime = output / "runtime"
    tree = runtime / "cartridges"
    unpack(io.BytesIO(git(args.repo, "archive", lock["sourceCommit"], "cartridges")), runtime)
    env = {key: value for key, value in os.environ.items() if not key.startswith("ONTOGRAPH_")}
    env.update(ONTOGRAPH_PROJECT_ROOT=str(runtime), ONTOGRAPH_INPUT_BASE=str(runtime))
    operations = output / "operations"
    operations.mkdir()
    pins, source_digests = setup(binary, runtime, env, operations, tree)
    catalogue = read(tree / "catalog.json")["entries"]
    known = {entry["location"] for entry in catalogue}
    by_owner = defaultdict(list)
    for entry in catalogue:
        name = entry["location"]
        package = read(tree / name / "cartridge.json")
        for path in package["models"]:
            for element in read(tree / name / path)["elements"]:
                if element["type"] != "Generalization":
                    continue
                source, target = element["specific"], element["general"]
                owners = {item.split(":", 1)[0] for item in (source, target)}
                if len(owners) == 2 and owners <= known:
                    by_owner[name].append({"question": {"from": source, "to": target}, "declarationId": element["id"],
                                           "cartridgeId": entry["cartridgeId"], "sourcePath": path,
                                           "sourceDigest": source_digests[(entry["cartridgeId"], path)]})
    require(bool(by_owner), "No cross-cartridge specialization in the exact source")
    before = snapshot(runtime / WORKSPACE)
    registry = file_digest(runtime / "registry.json")
    summary = {}
    with serve(binary, runtime, env) as connection:
        for entry in catalogue:
            name = entry["location"]
            cases = by_owner[name]
            if not cases:
                summary[name] = []
                continue
            request = {"schemaVersion": REQUEST_SCHEMA, "workspace": WORKSPACE, "cartridges": pins,
                       "questions": [case["question"] for case in cases], "maxHops": 1}
            actual = query(binary, runtime, env, operations, connection, request, name, 200)
            require(actual["cartridges"] == pins and len(actual["answers"]) == len(cases), f"Scope or answers differ for {name}")
            for expected, answer in zip(cases, actual["answers"]):
                edges = answer["lineage"]
                require(expected["question"] == answer["question"], f"Question order mismatch for {name}")
                matched = answer["status"] == "answered" and len(edges) == 1 and all(
                    edges[0][key] == expected[key] for key in ("declarationId", "sourcePath", "sourceDigest", "cartridgeId"))
                expected["outcome"] = "pass" if matched else "fail"
                expected["observedAnswer"] = answer
            summary[name] = cases
    unchanged = before == snapshot(runtime / WORKSPACE) and registry == file_digest(runtime / "registry.json")
    write_json(output / "receipt.json", {"contract": "ontograph.ga7.lens-inventory.v1", "native": native,
               "lockCommit": args.lock_commit, "scriptSha256": file_digest(Path(__file__)),
               "recordedAt": datetime.now(ZoneInfo("Australia/Melbourne")).isoformat(timespec="seconds"),
               "operations": snapshot(operations), "workspaceUnchanged": unchanged, "cases": summary})
    return int(not unchanged or any(row["outcome"] != "pass" for rows in summary.values() for row in rows))


if __name__ == "__main__":
    raise SystemExit(main())
