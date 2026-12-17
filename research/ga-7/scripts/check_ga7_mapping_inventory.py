"""Bind the proposed GA mapping inventory to checked package and executable bytes."""

import argparse
from collections import defaultdict
from datetime import datetime
from graphlib import TopologicalSorter
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess
from zoneinfo import ZoneInfo


LOCK = "fixtures/ga-1-linux/pins-optimized.json"
GUFO = "f4122544133544eb4c6c467ba316302ab20b754a"
OWNERSHIP = "default taken, pending owner confirmation"
ANCHORS = {
    "business-organisation": ("structural-unit", "missionary-unit", "contracting-party", "structural-assignment", "site"),
    "core-agents": ("person", "living-person", "deceased-person", "formal-organisation", "organisational-unit", "organisation"),
    "core-location": ("place", "spatial-location", "object-location", "person-location"),
    "core-qualities-measurement": ("disposition", "capability", "capacity", "salary"),
    "core-resources-objects": ("physical-object", "amount-of-matter", "object-collection", "resource", "ownership", "owner", "owned-object"),
    "core-roles-relators": ("employment", "membership", "employee", "employer", "formal-organisation-member"),
    "core-time-events": ("event", "atomic-event", "complex-event", "participation"),
}
PIN = ("cartridgeId", "version", "contentDigest")
REFERENCE = re.compile(r"([a-z][a-z-]+):[a-z-]+:[a-z][a-z0-9:-]*")


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def digest(data):
    return "sha256:" + sha256(data).hexdigest()


def git(repo, *arguments):
    return subprocess.check_output(["git", "-C", repo, *arguments])


def values(value):
    if isinstance(value, dict):
        for child in value.values():
            yield from values(child)
    elif isinstance(value, list):
        for child in value:
            yield from values(child)
    elif isinstance(value, str):
        yield value


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("repo", "standards", "active", "output"):
        parser.add_argument("--" + name, required=True, type=Path)
    parser.add_argument("--lock-commit", required=True)
    args = parser.parse_args()
    require(re.fullmatch("[0-9a-f]{40}", args.lock_commit), "Use the exact lock commit")
    git(args.repo, "verify-commit", args.lock_commit)
    native = json.loads(git(args.repo, "show", f"{args.lock_commit}:{LOCK}"))["linuxArchive"]
    source = native["sourceCommit"]

    def original(path):
        return git(args.repo, "show", f"{source}:{path}")

    standards_bytes = args.standards.read_bytes()
    active_bytes = args.active.read_bytes()
    standards = json.loads(standards_bytes)
    active = json.loads(active_bytes)
    require(standards["runtime"] == {"sourceCommit": source, "executable": native["binarySha256"],
                                     "archive": native["archiveSha256"], "manifest": native["manifestSha256"]},
            "Standards runtime does not match the verified lock")
    for field in ("sourceCommit", "binarySha256", "archiveSha256", "manifestSha256"):
        require(active["binary"][field] == native[field], f"Active runtime differs on {field}")
    require(active["sourceCommit"] == source and active["workspaceUnchanged"], "Active evidence source or nonmutation differs")
    require(standards["sourceCommit"] == source and standards["gufo"]["commit"] == GUFO
            and standards["inputsUnchanged"], "Standards source or ontology pin differs")
    catalogue = json.loads(original("cartridges/catalog.json"))["entries"]
    entries = {entry["location"]: entry for entry in catalogue}
    require(len(catalogue) == len(entries) and set(entries) == set(ANCHORS), "GA package denominator differs")
    packages = {}
    all_elements = {}
    dependencies = {}
    for name, entry in entries.items():
        root = f"cartridges/{name}/"
        manifest = json.loads(original(root + "cartridge.json"))
        require(all(entry[key] == manifest[key] for key in PIN) and entry["dependencies"] == manifest["dependencies"],
                f"Catalogue pin or dependency differs for {name}")
        dependencies[name] = []
        for edge in manifest["dependencies"]:
            target = edge["cartridgeId"].rsplit(":", 1)[-1]
            require(entries[target]["cartridgeId"] == edge["cartridgeId"]
                    and entries[target]["contentDigest"] == edge["exactContentDigest"], f"Dependency pin differs for {name}")
            dependencies[name].append(target)
        elements = {}
        hashes = {}
        for path in manifest["models"]:
            model = original(root + path)
            hashes[path] = digest(model)
            for element in json.loads(model)["elements"]:
                require(element["id"] not in elements, f"Duplicate model element {element['id']} in {name}")
                elements[element["id"]] = element
        all_elements[name] = elements
        packages[name] = {"pin": {key: manifest[key] for key in PIN}, "modelDigests": hashes,
                          "dependencyPins": manifest["dependencies"], "ownerDecision": OWNERSHIP}
    closures = {}
    for name in TopologicalSorter(dependencies).static_order():
        closure = set(dependencies[name])
        for dep in dependencies[name]:
            closure.update(closures[dep])
        closures[name] = closure
        refs = defaultdict(set)
        for element_id, element in all_elements[name].items():
            for target in set(values(element)):
                reference = REFERENCE.fullmatch(target)
                if reference and reference[1] in entries and reference[1] != name:
                    require(reference[1] in closure and target in all_elements[reference[1]],
                            f"Unresolved foreign element {target} in {element_id}")
                    refs[reference[1]].add((element_id, target))
        packages[name]["foreignReferences"] = {target: sorted(refs[target]) for target in sorted(refs)}
        packages[name]["closure"] = sorted(closure)
        anchors = [all_elements[name][f"{name}:class:{anchor}"] for anchor in ANCHORS[name]]
        packages[name]["mappingAnchors"] = [{key: record[key] for key in ("id", "type", "stereotype")} for record in anchors]
    packages["ontouml-canon"] = {"ownerDecision": OWNERSHIP, "scope": "Batch 039 projection witness and existing rules envelope",
                                 "buildInputSha256": native["canonBuildInputSha256"]}
    for name, evidence in packages.items():
        case = standards["cases"][name if name in entries else "ontouml-canon-witness"]
        require((case["passCount"], case["failCount"], case["unexecutedCount"]) == (4, 0, 0)
                and set(case["checks"]) == {"native", "jena", "pellet", "pyshacl"}, f"Standards checks incomplete for {name}")
        evidence["standards"] = {"pass": case["passCount"], "premiseSha256": case["premiseDigest"]}
    for answer in active["answers"]:
        for edge in answer["lineage"]:
            name = edge["cartridgeId"].rsplit(":", 1)[-1]
            evidence = packages[name]
            require(all(evidence["pin"][key] == edge[key] for key in PIN)
                    and evidence["modelDigests"][edge["sourcePath"]] == edge["sourceDigest"]
                    and edge["declarationId"] in all_elements[name], "Runtime lineage does not bind the model declarations")
    result = {"schema": "ontograph.ga7.mapping-inventory.v1", "sourceCommit": source, "nativeLockCommit": args.lock_commit,
              "runtime": standards["runtime"], "recordedAt": datetime.now(ZoneInfo("Australia/Melbourne")).isoformat(timespec="seconds"),
              "standardsReceiptSha256": digest(standards_bytes), "activeReceiptSha256": digest(active_bytes),
              "scriptSha256": digest(Path(__file__).read_bytes()), "gufo": standards["gufo"], "packages": packages,
              "scope": "Verified pins, typed references and bounded standards and schema lineage. Owner mapping decisions remain pending."}
    with args.output.open("x", encoding="utf-8") as output:
        json.dump(result, output, indent=2, sort_keys=True)
        output.write("\n")


if __name__ == "__main__":
    main()
