"""Join independently collected GA-7 evidence and fail closed on a shipment request."""

import argparse
import hashlib
import json
import re
from pathlib import Path


NAMES = {"ontouml-canon", "business-organisation", "core-agents", "core-location", "core-qualities-measurement",
         "core-resources-objects", "core-roles-relators", "core-time-events"}
NATIVE_FIELDS = ("binarySha256", "sourceCommit", "archiveSha256", "manifestSha256")
PIN = ("cartridgeId", "version", "contentDigest")


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def sha(data):
    return "sha256:" + hashlib.sha256(data).hexdigest()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    labels = ("sources", "builds", "lifecycle", "mappings", "pilots", "lenses")
    for label in labels:
        parser.add_argument("--" + label, required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--shipment", metavar="PACKAGE", choices=sorted(NAMES))
    args = parser.parse_args()
    contents = {label: getattr(args, label).read_bytes() for label in labels}
    rights, builds, lifecycle, mappings, pilots, lenses = (json.loads(contents[label]) for label in labels)
    native = builds["binary"]
    for origin in (rights["native"], lifecycle["binary"], pilots["binary"], lenses["native"]):
        require(all(origin[key] == native[key] for key in NATIVE_FIELDS), "Evidence uses different Linux executable or archive")
    require(mappings["runtime"] == {"executable": native["binarySha256"], "sourceCommit": native["sourceCommit"],
                                    "archive": native["archiveSha256"], "manifest": native["manifestSha256"]},
            "Semantic evidence does not match the release binary")
    sources = {item["cartridgeId"].rsplit(":", 1)[-1]: item for item in rights["packages"]}
    require(len(rights["packages"]) == len(NAMES) and all(set(group) == NAMES for group in
            (sources, builds["cases"], lifecycle["cases"], mappings["packages"], pilots["cases"])), "Package denominator differs")
    require(set(lenses["cases"]) == NAMES - {"ontouml-canon"}, "Specialization denominator differs")
    packages = {}
    for name in sorted(NAMES):
        source = sources[name]
        build = builds["cases"][name]
        lifecycle_case = lifecycle["cases"][name]
        pilot = pilots["cases"][name]
        pin = lifecycle_case["exactPin"]
        require(all(all(record[key] == pin[key] for key in PIN)
                    for record in (source, build["pin"], pilot["cartridgePin"])), f"Per-cartridge pin does not match for {name}")
        transport = build["transportDigests"]
        lens_rows = lenses["cases"].get(name, [])
        blockers = []
        if not (source["licence"] and source["gaOwnerDecision"] and source["gaDistribution"] == "approved"):
            blockers.append("source-rights-not-approved")
        if mappings["packages"][name]["ownerDecision"] != "confirmed":
            blockers.append("owner-mapping-decision-pending")
        if not (build["reproducible"] is True and len(transport) == 2 and transport[0] == transport[1]
                and re.fullmatch(r"sha256:[0-9a-f]{64}", transport[0]) and build["installedPass"] is True):
            blockers.append("reproducible-installed-package-required")
        if lifecycle_case["after"] != {"pass": 7, "fail": 0, "blocked": 0}:
            blockers.append("installed-lifecycle-incomplete")
        projection = pilot["standalonePopulationProjection"]["status"]
        if projection != "pass":
            blockers.append("representative-projection-needs-dependency-aware-proof")
        if pilot["status"] != "pass" or pilots["restoration"]["status"] != "pass":
            blockers.append("representative-pilot-or-restoration-incomplete")
        if pilot["reimportPreview"]["applySupported"] is not True:
            blockers.append("representative-reimport-apply-unqualified")
        if any(row["outcome"] != "pass" for row in lens_rows) or lenses["workspaceUnchanged"] is not True:
            blockers.append("declared-specialization-qualification-incomplete")
        if lenses.get("sharedInstanceQualification") is not True:
            blockers.append("shared-instance-lens-qualification-open")
        packages[name] = {"pin": pin, "licence": source["licence"], "sourceDistribution": source["gaDistribution"],
                          "transportSha256": transport, "candidateReproducible": build["reproducible"],
                          "lifecycle": lifecycle_case["after"], "pilot": pilot["status"],
                          "standalonePopulationProjection": projection,
                          "reimportApply": pilot["reimportPreview"]["applySupported"],
                          "specializationPass": sum(row["outcome"] == "pass" for row in lens_rows),
                          "specializationCount": len(lens_rows), "blockers": blockers,
                          "releaseDisposition": "withheld" if blockers else "eligible-for-catalogue-admission",
                          "servedPackageVerified": False}
    with args.output.open("x", encoding="utf-8") as output:
        json.dump({"contract": "ontograph.ga7.readiness.v1", "native": native,
                   "inputSha256": {label: sha(payload) for label, payload in contents.items()},
                   "packages": packages}, output, indent=2, sort_keys=True)
        output.write("\n")
    if args.shipment and packages[args.shipment]["blockers"]:
        print("Shipment refused: " + ", ".join(packages[args.shipment]["blockers"]))
        return 3
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
