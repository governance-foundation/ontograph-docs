"""Check the public M3 summaries against their frozen oracle and evidence custody."""
from collections import Counter
import gzip
from hashlib import sha256
import json
from pathlib import Path
import tarfile


ROOT = Path(__file__).resolve().parents[1]


def read(name):
    return json.loads((ROOT / name).read_bytes())


def sha(data):
    return "sha256:" + sha256(data).hexdigest()


def require(actual, expected, label):
    if actual != expected:
        raise ValueError(f"{label}: expected {expected!r}, observed {actual!r}")


def main():
    pins = read("build/pins-optimized.json")
    original = read("build/pins-original.json")
    require(pins["inputs"], original["inputs"], "frozen input inventory")
    require(pins["canon"], original["canon"], "canon pin")
    require(len(pins["inputs"]), 8, "frozen input count")
    for item in pins["inputs"]:
        require(sha((ROOT / "fixture" / item["path"]).read_bytes()), item["sha256"], item["path"])
    oracle = read("fixture/expected-answers.json")["expected"]
    require(len(oracle), 6, "oracle length")
    for name in ("direct-run", "custody-fallback-run"):
        journey = json.loads(gzip.decompress((ROOT / f"journey/{name}.json.gz").read_bytes()))
        for row, expected in zip(journey["answers"], oracle, strict=True):
            require(row["oracle"], expected, f"{name} frozen oracle")
            require(row["cli"], row["api"], f"{name} answer parity")
            require((row["cli"]["status"], row["cli"]["actual"], row["oracleMatch"]),
                    ("unknown", None, False), f"{name} answer outcome")
        require(journey["outcome"], "fail", name)
    controls = read("controls/receipt.json")
    require(Counter(row["status"] for row in controls["negativeControls"].values()),
            {"pass": 7, "typed-gap": 1}, "GA-2 outcomes")
    require({key for key, row in controls["items"].items() if row["status"] == "typed-gap"},
            {"3", "8", "10", "11"}, "GA-5 gaps")
    require(Counter(row["status"] for row in controls["items"].values()),
            {"pass": 8, "typed-gap": 4}, "GA-5 outcomes")
    operations = ROOT / "controls/raw-operations.tar.gz"
    custody = read("controls/raw-operations-custody.json")
    require(sha(operations.read_bytes()), custody["publishedArchiveSha256"], "operation archive")
    with tarfile.open(operations) as archive:
        observed = {member.name: sha(archive.extractfile(member).read()) for member in archive if member.isfile()}
    require(observed, {key: row["publishedSha256"] for key, row in custody["files"].items()}, "operation members")
    standards = read("standards/receipt.json")
    require(standards["runtime"]["executable"], pins["linuxArchive"]["binarySha256"], "catalogue executable")
    require(len(standards["cases"]), 7, "sealed catalogue count")
    for name, case in standards["cases"].items():
        require((case["passCount"], case["failCount"], case["unexecutedCount"]), (4, 0, 0), name)
    require(read("proposed/s05-stock-host.json")["outcome"], "failed", "stock host")
    require(read("proposed/s05-pinned-namespace.json")["outcome"], "passed", "pinned namespace")
    print("Verified the public M3 oracle, outcome counts and archive custody.")


if __name__ == "__main__":
    main()
