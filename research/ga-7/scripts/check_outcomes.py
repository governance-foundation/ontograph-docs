"""Verify publication bindings and retain the qualified and blocked outcomes."""

from hashlib import sha256
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def read(name):
    return json.loads((ROOT / name).read_bytes())


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def main():
    inventory = read("custody.json")
    for name, row in inventory.items():
        actual = "sha256:" + sha256((ROOT / name).read_bytes()).hexdigest()
        require(actual == row["portableSha256"], f"Portable evidence differs for {name}")
    result = read("results.json")
    lock = read("regression/native-lock.json")["linuxArchive"]
    readiness = read("distribution/readiness.json")
    for name, relative in {
        "sources": "sources/receipt.json", "builds": "builds/receipt.json", "lifecycle": "regression/m2-lifecycle.json",
        "mappings": "mappings/receipt.json", "pilots": "pilots/receipt.json", "lenses": "lenses/receipt.json",
    }.items():
        require(readiness["inputSha256"][name] == inventory[relative]["nativeSha256"], f"Readiness input binding differs for {name}")
    require(all(lock[key] == value for key, value in result["native"].items()), "Regression lock differs")
    require(readiness["native"] == result["native"], "Readiness lock differs")
    require(len(result["m3"]["exitStatuses"]) == 7 and all(code == 0 for code in result["m3"]["exitStatuses"].values())
            and result["m3"]["matches"] == {"cli": 6, "api": 6}, "M3 regression does not match the retained result")
    require(all(row == {"pass": 7, "fail": 0, "blocked": 0} for row in result["m2"]["lifecycle"].values())
            and len(result["m2"]["activeComparisons"]) == 15 and result["m2"]["workspaceUnchanged"], "M2 regression differs")
    require(result["m4"]["acceptance"] == "verified" and result["m4"]["liveJourney"]["status"] == "verified"
            and "sha256:" + result["m4"]["liveJourney"]["binarySha256"] == lock["binarySha256"], "M4 package acceptance differs")
    packages = list(readiness["packages"].values())
    require(len(packages) == 8 and all(row["candidateReproducible"] and row["pilot"] == "pass"
            and not row["reimportApply"] and row["releaseDisposition"] == "withheld" and not row["servedPackageVerified"]
            for row in packages), "Candidate readiness differs")
    require(sum(row["specializationPass"] for row in packages) == 26
            and sum(row["standalonePopulationProjection"] == "fail" for row in packages) == 5,
            "Projection or specialization denominator differs")
    require(result["qualification"]["fullPilotGate"]["status"] == "blocked", "Full pilot status changed")
    print("Linux runtime, readiness inputs, accepted regressions and retained gates agree")


if __name__ == "__main__":
    main()
