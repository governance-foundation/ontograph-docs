"""Replay the frozen three-viewpoint case through one installed workspace."""
import argparse
from datetime import datetime
import json
import os
from pathlib import Path
import subprocess
from zoneinfo import ZoneInfo

from check_m2_cartridge_lifecycle import file_digest, git, write_json
from check_m2_cross_cartridge_query import require, serve
from check_m3_installed_promise import verify_pin


CASE_COMMIT = "a4d01ef7503ecba2b809bb7e03e3241f8c3a7123"
CASE = "docs/research-demonstration/case"
ORGANISATION = "fixtures/research-demonstration/organisation"
ARTIFACTS = {
    "dossier": f"{CASE}/case-dossier.json",
    "model": f"{ORGANISATION}/model.json",
    "instances": f"{ORGANISATION}/instances.json",
    "viewpoint-conceptual": f"{CASE}/viewpoint-conceptual.json",
    "viewpoint-organisational": f"{CASE}/viewpoint-organisational.json",
    "viewpoint-owl-gufo": f"{CASE}/viewpoint-owl-gufo.json",
}
WORKSPACE = "perspectives"
API = "/workspaces/perspective-query"
RECORDS = ["class:researcher", "membership:one", "membership:two"]
EXPECTED = {
    "conceptual": ["class:researcher"],
    "organisational": ["membership:one", "membership:two"],
    "owl-gufo": RECORDS,
}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("repo", "archive", "output"):
        parser.add_argument("--" + name, type=Path, required=True)
    parser.add_argument("--pin-commit", required=True)
    args = parser.parse_args()
    output = args.output.resolve()
    require(not any((parent / ".git").exists() for parent in output.parents),
            "Use an output root outside the source checkout")
    output.mkdir(parents=True, exist_ok=False)
    binary, binding, _, lock_digest = verify_pin(args.repo, args.archive.resolve(), output, args.pin_commit)
    runtime = output / "runtime"
    operations = output / "operations"
    runtime.mkdir()
    operations.mkdir()
    env = {key: value for key, value in os.environ.items() if not key.startswith("ONTOGRAPH_")}
    env.update(ONTOGRAPH_PROJECT_ROOT=str(runtime), ONTOGRAPH_INPUT_BASE=str(runtime))

    def cli(name, *command):
        result = subprocess.run([binary, "--json", *command], cwd=runtime, env=env,
                                capture_output=True, timeout=75, check=False)
        (operations / f"{name}.cli.stdout").write_bytes(result.stdout)
        (operations / f"{name}.cli.stderr").write_bytes(result.stderr)
        return result

    input_dir = runtime / "inputs"
    input_dir.mkdir()
    artifacts = []
    pins = {}
    for name, path in ARTIFACTS.items():
        content = git(args.repo, "show", f"{CASE_COMMIT}:{path}")
        (input_dir / f"{name}.json").write_bytes(content)
        sha = file_digest(input_dir / f"{name}.json")
        artifacts.append({"artifactId": name, "artifactKind": "ResearchCaseArtifact",
                          "mediaType": "application/json", "sourcePath": path,
                          "inlineText": content.decode(), "expectedSha256Digest": sha,
                          "blocked": True, "blockReason": "Scope reads retain exact source bytes for interpretation."})
        pins[name] = {"receiptRef": f"source-import-receipt:ga-10-custody-{name}", "sha256": sha}
    bundle = {"bundleId": "ga-10-custody", "label": "Research appointments",
              "sourceKind": "ResearchCaseBundle", "packageRef": "package:research-appointments",
              "importedBy": "actor:case-reader", "importedAt": "2026-12-15T00:00:00+11:00",
              "sourceRepository": "https://github.com/governance-foundation/ontograph",
              "sourceRevision": CASE_COMMIT, "artifacts": artifacts}
    write_json(runtime / "bundle.json", bundle)
    require(cli("init", "init", WORKSPACE).returncode == 0, "Workspace init failed")
    imported = cli("custody", "import-source-bundle", WORKSPACE, "bundle.json")
    require(imported.returncode == 0, "Research case custody failed")
    require(set(json.loads(imported.stdout)["candidateReceiptRefs"])
            == {pin["receiptRef"] for pin in pins.values()}, "Source custody lost a receipt")
    state = runtime / WORKSPACE / "data/canonical.json"
    before = file_digest(state)
    question = {
        "schemaVersion": "ontograph.workspace-perspective-query.v1", "workspace": WORKSPACE,
        **{name: pins[name] for name in ("dossier", "model", "instances")},
        "recordRefs": RECORDS, "at": "2024-02-29T10:30:00Z",
    }
    reports = {}
    with serve(binary, runtime, env) as connection:
        def probe(name, request):
            path = runtime / f"{name}.request.json"
            write_json(path, request)
            body = path.read_bytes()
            (operations / path.name).write_bytes(body)
            result = cli(name, "workspace-perspective-query", path.name)
            connection.request("POST", API, body, {"Content-Type": "application/json"})
            response = connection.getresponse()
            raw = response.read()
            (operations / f"{name}.http.json").write_bytes(raw)
            return result, response.status, raw

        for kind, expected in EXPECTED.items():
            request = {**question, "viewpointRef": f"viewpoint:{kind}", "viewpoint": pins[f"viewpoint-{kind}"]}
            result, status, raw = probe(kind, request)
            require(result.returncode == 0 and status == 200, f"{kind} did not complete")
            report = json.loads(result.stdout)
            require(report == json.loads(raw), f"{kind} CLI and API differ")
            require([item["recordRef"] for item in report["answers"]] == expected
                    and all(item["status"] == "observed" for item in report["answers"])
                    and {item["recordRef"] for item in report["unknown"]} == set(RECORDS) - set(expected),
                    f"{kind} did not preserve answer and unknown scope")
            require(report["recordRefs"] == RECORDS and not report["canonicalStateMutated"],
                    f"{kind} changed the question or canonical state")
            for item in report["answers"]:
                lineage = item["lineage"]
                owner = "instances" if item["recordRef"].startswith("membership:") else "model"
                require(lineage["sourceSha256"] == pins[owner]["sha256"] and lineage["pointer"]
                        and lineage["artifactRef"] == f"artifact:{owner}"
                        and lineage["receiptRef"] == pins[owner]["receiptRef"], f"{kind} lost source lineage")
            if kind == "owl-gufo":
                require(all("proposed" in item["interpretationState"] for item in report["answers"]),
                        "Expected projection was presented as adopted")
            reports[kind] = report
        valid = {**question, "viewpointRef": "viewpoint:conceptual", "viewpoint": pins["viewpoint-conceptual"]}
        bad_digest = {**valid, "viewpoint": {**valid["viewpoint"], "sha256": "sha256:" + "0" * 64}}
        controls = {}
        for name, request, reason in (
            ("unknown-perspective", {**valid, "viewpointRef": "viewpoint:missing"}, "shared case dossier"),
            ("substituted-viewpoint", bad_digest, "receipt digest differs"),
        ):
            result, status, raw = probe(name, request)
            require(result.returncode == 66 and status == 422
                    and json.loads(raw)["error"]["code"] == "ONTOGRAPH_VALIDATION"
                    and reason.encode() in raw and reason.encode() in result.stdout + result.stderr,
                    f"{name} was not refused as a validation error")
            controls[name] = {"cliExit": result.returncode, "apiStatus": status, "reason": reason}
    require(file_digest(state) == before, "Perspective queries changed the shared workspace graph")
    write_json(output / "receipt.json", {
        "schemaVersion": "ontograph.m3.workspace-perspective-receipt.v1",
        "recordedAt": datetime.now(ZoneInfo("Australia/Melbourne")).isoformat(timespec="seconds"),
        "binary": binding, "pinCommit": args.pin_commit, "pinSha256": lock_digest,
        "caseCommit": CASE_COMMIT, "inputs": {ARTIFACTS[name]: pin["sha256"] for name, pin in pins.items()},
        "workspaceGraphSha256": before, "reportsIdenticalAcrossSurfaces": True, "scopes": reports,
        "controls": controls, "outputs": {path.name: file_digest(path) for path in operations.iterdir()},
    })


if __name__ == "__main__":
    main()
