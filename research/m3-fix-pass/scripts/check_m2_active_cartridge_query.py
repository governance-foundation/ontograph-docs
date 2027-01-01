#!/usr/bin/env python3
"""Compare installed Linux CLI and API queries over durable activations."""

import argparse
from copy import deepcopy
from datetime import datetime
from graphlib import TopologicalSorter
import json
import os
from pathlib import Path
import shutil
import subprocess
from zoneinfo import ZoneInfo

from check_m2_cartridge_lifecycle import file_digest, git, install_archive, unpack, write_json
from check_m2_cross_cartridge_query import require, serve


API_ROUTE = "/cartridges/active-query"
M2_CONTROLS = "fixtures/cartridge-template"
WORKSPACE = "proof-workspace"
REQUEST_SCHEMA = "ontograph.cartridge.active-query-request.v1"
CHALLENGE = "m3-challenged-alignment"
CHALLENGE_ALIGNMENT = "alignment:m3:structural-unit-organisational-unit"
CHALLENGE_EVIDENCE = ["evidence:m3:contested-structural-unit"]
ORGANISATION = "core-agents:class:organisation"
BUSINESS = "business-organisation"
CORE = "core-agents"
RESPONSES = (
    (f"{BUSINESS}:class:missionary-unit", f"{BUSINESS}:generalization:missionary-unit--organisational-unit"),
    (f"{BUSINESS}:class:structural-unit", f"{BUSINESS}:generalization:structural-unit--organisational-unit"),
    (f"{BUSINESS}:class:unlisted-unit", None),
)


def run_cli(binary, runtime, env, output, name, *args):
    result = subprocess.run(
        [str(binary), "--json", *args], cwd=runtime, env=env,
        capture_output=True, check=False, timeout=75,
    )
    (output / f"{name}.json").write_bytes(result.stdout)
    if result.stderr:
        (output / f"{name}.stderr.txt").write_bytes(result.stderr)
    require(result.returncode == 0, f"{name} exited {result.returncode}")
    return json.loads(result.stdout)


def setup(binary, runtime, env, output, tree, workspace=WORKSPACE, registry="registry.json"):
    catalog = tree / "catalog.json"
    entries = json.loads(catalog.read_bytes())["entries"]
    by_id = {entry["cartridgeId"]: entry for entry in entries}
    order = TopologicalSorter({
        name: sorted(dep["cartridgeId"] for dep in entry["dependencies"])
        for name, entry in by_id.items()
    })
    run_cli(binary, runtime, env, output, "init", "init", workspace)

    pins = []
    expected_sources = {}
    for name in order.static_order():
        entry = by_id[name]
        folder = tree / entry["location"]
        template = json.loads((folder / "cartridge.json").read_bytes())
        short = template["cartridgeId"].split(":")[-1]
        installed = run_cli(
            binary, runtime, env, output, f"install-{short}", "cartridge", "install",
            str(folder.relative_to(runtime)), "--catalog", str(catalog.relative_to(runtime)),
            "--registry", registry, "--trust-local",
        )
        require(installed["report"]["status"] == "installed", f"{short} install failed")
        pin = {key: template[key] for key in ("cartridgeId", "version", "contentDigest")}
        got = installed["report"]["registryRecord"]
        require(all(got[key] == value for key, value in pin.items()), f"{short} installed pin drift")
        exact = f"{name}@{pin['version']}#{pin['contentDigest']}"
        pin["workMode"] = short
        pin["viewpoint"] = None
        activated = run_cli(
            binary, runtime, env, output, f"activate-{short}", "cartridge", "activate",
            exact, "--workspace", workspace, "--registry", registry, "--work-mode",
            short, "--reason", f"M2 exact-pin proof {short}",
        )
        require(activated["report"]["status"] == "activated", f"{short} activation failed")
        got = activated["report"]["activationRecord"]
        require(all(got[key] == value for key, value in pin.items()), f"{short} active pin drift")
        pins.append(pin)
        for path in template["models"]:
            expected_sources[(name, path)] = file_digest(folder / path)
    return pins, expected_sources


def author_decision_bridge(binary, runtime, env, output, tree, name, dependency, declarations):
    """Seal a new control cartridge without modifying the existing model fixtures."""
    catalog = str((tree / "catalog.json").relative_to(runtime))
    location = str(tree.relative_to(runtime))
    run_cli(binary, runtime, env, output, "bridge-new", "cartridge", "new", name,
            "--output", location, "--publisher", "governance-foundation",
            "--title", "M2 decision control", "--license", "CC0-1.0",
            "--catalog", catalog, "--bridge")
    folder = tree / name
    manifest = json.loads((folder / "cartridge.json").read_bytes())
    manifest["dependencies"] = [{
        "cartridgeId": f"cartridge:governance-foundation:{dependency}",
        "versionReq": "=0.1.0", "exactContentDigest": None,
    }]
    write_json(folder / "cartridge.json", manifest)
    connections = []
    for label, specific, general, state in declarations:
        connections.append({
            "id": f"{name}:connection:{label}", "kind": "specialization",
            "from": specific, "to": general,
            "rationale": "Exercise GA traversal with recorded declarations from a higher layer.",
            "decision": {"state": state, "decidedBy": "operator:m2-control",
                         "decidedAt": "2026-12-14", "note": "Local control fixture decision."},
        })
    for row in connections:
        if row["decision"]["state"] == "challenged":
            row["decision"].update(alignmentRef=CHALLENGE_ALIGNMENT, evidenceRefs=CHALLENGE_EVIDENCE)
    links = folder / "connections" / "connections.json"
    write_json(links, {"schemaVersion": "ontograph.cartridge.connections.v1",
                       "connections": connections})
    target = str(folder.relative_to(runtime))
    sealed = run_cli(binary, runtime, env, output, "bridge-seal", "cartridge", "seal",
                     target, "--catalog", catalog)
    require(sealed["status"] == "pass", "control bridge was not sealed")
    for label, _, _, state in declarations:
        if state == "accepted":
            observation = next(link for link in sealed["connections"] if link["id"].endswith(label))
            require(observation["acceptedByDecision"] and observation["findings"],
                    "control did not create the legacy accepted override")
    published = run_cli(binary, runtime, env, output, "bridge-publish", "cartridge", "publish",
                        target, "--catalog", catalog)
    require(published["status"] == "pass", "control bridge was not published in the isolated catalogue")


def assert_lineage(report, request, expected_sources):
    require(report["status"] == "completed", "active query blocked")
    require(report["cartridges"] == request["cartridges"], "exact active scope pins drifted")
    answers = report["answers"]
    require(len(answers) == len(RESPONSES), "query response count changed")
    pin_by_id = {row["cartridgeId"]: row for row in request["cartridges"]}
    for answer, (source, statement) in zip(answers, RESPONSES):
        require(answer["question"] == {"from": source, "to": ORGANISATION}, "question changed")
        if statement is None:
            require(answer["status"] == "unknown" and not answer["lineage"], "unknown was inferred")
            continue
        require(answer["status"] == "answered", f"{source} was not answered")
        expected = [statement, f"{CORE}:generalization:organisational-unit--organisation"]
        require([edge["declarationId"] for edge in answer["lineage"]] == expected, "lineage path changed")
        for edge in answer["lineage"]:
            pin = pin_by_id[edge["cartridgeId"]]
            source_key = (edge["cartridgeId"], edge["sourcePath"])
            require(edge["version"] == pin["version"] and edge["contentDigest"] == pin["contentDigest"]
                    and edge["sourceDigest"] == expected_sources[source_key] and edge["sourceRefs"]
                    and edge["validationBasis"] == "validated-installed-model"
                    and edge["kind"] == "specialization" and edge["state"] == "usable"
                    and edge["layer"] == "source", "declaration provenance or status changed")
        require(answer["lineage"][0]["from"] == source
                and answer["lineage"][0]["to"] == answer["lineage"][1]["from"]
                and answer["lineage"][1]["to"] == ORGANISATION, "lineage endpoints changed")


def query(binary, runtime, env, operations, connection, request, mode, http_status):
    path = runtime / f"{mode}.request.json"
    write_json(path, request)
    (operations / path.name).write_bytes(path.read_bytes())
    cli = run_cli(binary, runtime, env, operations, f"{mode}.cli", "cartridge", "query-active", path.name)
    connection.request("POST", API_ROUTE, body=path.read_bytes(), headers={"Content-Type": "application/json"})
    response = connection.getresponse()
    raw_api = response.read()
    (operations / f"{mode}.api.json").write_bytes(raw_api)
    require(response.status == http_status, f"{mode}: HTTP {response.status}, expected {http_status}")
    require(json.loads(raw_api) == cli, f"{mode}: CLI/API report mismatch")
    return cli


def check_declared_links(binary, runtime, env, operations, connection, pins):
    request = {
        "schemaVersion": REQUEST_SCHEMA, "workspace": "declared-link-workspace",
        "cartridges": [pin for pin in pins if pin["workMode"] != "m2-decision-bridge"], "questions": [
            {"from": "example-staffing:class:employee", "to": "example-agents:class:person"},
            {"from": "example-staffing:class:contractor", "to": "example-agents:class:worker"},
        ],
    }
    normal = query(binary, runtime, env, operations, connection, request, "declared", 200)
    require([answer["status"] for answer in normal["answers"]] == ["answered", "unknown"],
            "proposed link leaked to ordinary traversal")
    changed = {**request, "includeProposed": True}
    opted_in = query(binary, runtime, env, operations, connection, changed, "declared-opt-in", 200)
    confirmed, proposed = opted_in["answers"]
    require(confirmed == normal["answers"][0] and proposed["status"] == "unconfirmed",
            "explicit proposed request reclassified a validation result")
    require(len(proposed["lineage"]) == 1
            and proposed["lineage"][0]["declarationId"] == "example-staffing:connection:contractor-worker"
            and proposed["lineage"][0]["state"] == "proposed"
            and proposed["lineage"][0]["findings"]
            and proposed["lineage"][0]["sourcePath"] == "connections/connections.json",
            "unconfirmed path lost declaration lineage or validation findings")
    changed = {**request, "cartridges": pins}
    decision = query(binary, runtime, env, operations, connection, changed, "bridge", 200)
    require(all(answer["status"] == "unknown" for answer in decision["answers"]),
            "rejected or unsafe accepted link entered ordinary traversal")
    changed["includeProposed"] = True
    opted_in = query(binary, runtime, env, operations, connection, changed, "bridge-opt-in", 200)
    rejected, challenged = opted_in["answers"]
    require(rejected["status"] == "unknown" and not rejected["lineage"],
            "rejected bridge exposed the lower-priority source declaration")
    require(challenged["status"] == "unconfirmed" and len(challenged["lineage"]) == 1,
            "legacy acceptance override was not kept unconfirmed")
    edge = challenged["lineage"][0]
    require(edge["state"] == "proposed" and edge["layer"] == "bridge"
            and edge["declarationId"] == "m2-decision-bridge:connection:contractor-worker"
            and edge["decision"]["state"] == "accepted" and edge["findings"],
            "the effective bridge lost its decision and validation findings")


def check_model_override(binary, runtime, env, operations, connection, pins):
    request = {
        "schemaVersion": REQUEST_SCHEMA, "workspace": "model-override-workspace",
        "cartridges": [pin for pin in pins if pin["workMode"] != "m2-model-override"],
        "questions": [{"from": f"{BUSINESS}:class:structural-unit", "to": ORGANISATION}],
    }
    before = query(binary, runtime, env, operations, connection, request, "d16-source", 200)
    require(before["answers"][0]["status"] == "answered", "D16 reference was not available")
    request["cartridges"] = pins
    request["includeProposed"] = True
    after = query(binary, runtime, env, operations, connection, request, "d16-bridge", 200)
    require(after["answers"][0]["status"] == "unknown" and not after["answers"][0]["lineage"],
            "rejected bridge exposed the lower-priority D16 declaration")


def check_challenged(binary, runtime, env, operations, connection, pins, source_digest):
    active_pin = next(pin for pin in pins if pin["workMode"] == CHALLENGE)
    request = {
        "schemaVersion": REQUEST_SCHEMA, "workspace": "challenged-alignment-workspace",
        "cartridges": [pin for pin in pins if pin != active_pin],
        "questions": [{"from": f"{BUSINESS}:class:structural-unit", "to": ORGANISATION}],
    }
    baseline = query(binary, runtime, env, operations, connection, request, "challenged-baseline", 200)
    require(baseline["answers"][0]["status"] == "answered", "challenge baseline lacks the source edge")
    request["cartridges"] = pins
    for include, name in ((False, "challenged"), (True, "challenged-opt-in")):
        actual = query(binary, runtime, env, operations, connection,
                       {**request, "includeProposed": include}, name, 200)
        answer, = actual["answers"]
        withheld, = actual["withheldConnections"]
        require(answer["status"] == "unknown" and not answer["lineage"],
                "challenged alignment entered traversal")
        require(withheld["state"] == "challenged"
                and withheld["validationBasis"] == "challenged-alignment-withheld"
                and withheld["decision"]["state"] == "challenged"
                and withheld["decision"]["alignmentRef"] == CHALLENGE_ALIGNMENT
                and withheld["decision"]["evidenceRefs"] == CHALLENGE_EVIDENCE
                and withheld["sourceDigest"] == source_digest
                and all(withheld[key] == active_pin[key] for key in
                        ("cartridgeId", "version", "contentDigest")), "challenge lineage or pins changed")
    changed = deepcopy(request)
    next(pin for pin in changed["cartridges"] if pin["workMode"] == CHALLENGE)["contentDigest"] = "sha256:" + "0" * 64
    blocked = query(binary, runtime, env, operations, connection, changed, "challenged-substituted-pin", 422)
    require(blocked["diagnostics"][0]["code"] == "ACTIVE_CARTRIDGE_PIN_MISMATCH"
            and not blocked["answers"], "substituted challenge pin was accepted")
    return ["challenged-baseline", "challenged", "challenged-opt-in", "challenged-substituted-pin"]


def snapshot(root):
    return {path.relative_to(root).as_posix(): file_digest(path)
            for path in root.rglob("*") if path.is_file()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", required=True, type=Path)
    parser.add_argument("--archive", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--verify-challenged", action="store_true")
    args = parser.parse_args()
    repo, output = args.repo.resolve(), args.output.resolve()
    require(not any((parent / ".git").exists() for parent in output.parents),
            "use an output directory outside the source checkout")
    output.mkdir(parents=True)
    runtime = output / "runtime"
    runtime.mkdir()
    operations = output / "operations"
    operations.mkdir()
    control_setup = output / "control-setup"
    control_setup.mkdir()
    binary, binary_receipt = install_archive(repo, args.archive, output)
    source_commit = binary_receipt["sourceCommit"]
    staged_archive = output / "cartridges.tar"
    staged_archive.write_bytes(git(repo, "archive", source_commit, "cartridges", M2_CONTROLS))
    with staged_archive.open("rb") as source:
        unpack(source, runtime / "inputs")
    env = {key: value for key, value in os.environ.items() if not key.startswith("ONTOGRAPH_")}
    env["ONTOGRAPH_PROJECT_ROOT"] = str(runtime)
    env["ONTOGRAPH_INPUT_BASE"] = str(runtime)
    started = datetime.now(ZoneInfo("Australia/Melbourne")).isoformat(timespec="seconds")
    pins, expected_sources = setup(binary, runtime, env, operations, runtime / "inputs" / "cartridges")
    control_tree = runtime / "inputs" / M2_CONTROLS
    author_decision_bridge(binary, runtime, env, control_setup, control_tree,
                           "m2-decision-bridge", "example-staffing", [
                               ("employee-person", "example-staffing:class:employee",
                                "example-agents:class:person", "rejected"),
                               ("contractor-worker", "example-staffing:class:contractor",
                                "example-agents:class:worker", "accepted"),
                           ])
    control_pins, _ = setup(binary, runtime, env, control_setup, control_tree,
                            workspace="declared-link-workspace", registry="control-registry.json")
    override_setup = output / "override-setup"
    override_setup.mkdir()
    override_tree = runtime / "inputs" / "override"
    shutil.copytree(runtime / "inputs" / "cartridges", override_tree)
    author_decision_bridge(binary, runtime, env, override_setup, override_tree,
                           "m2-model-override", BUSINESS, [
                               ("structural-unit", f"{BUSINESS}:class:structural-unit",
                                f"{CORE}:class:organisational-unit", "rejected"),
                           ])
    override_pins, _ = setup(binary, runtime, env, override_setup, override_tree,
                             workspace="model-override-workspace", registry="override-registry.json")
    challenge_pins = None
    if args.verify_challenged:
        challenge_tree = runtime / "inputs" / "challenged"
        shutil.copytree(runtime / "inputs" / "cartridges", challenge_tree)
        challenge_setup = output / "challenge-setup"
        challenge_setup.mkdir()
        author_decision_bridge(binary, runtime, env, challenge_setup, challenge_tree, CHALLENGE, BUSINESS, [
            ("structural-unit", f"{BUSINESS}:class:structural-unit",
             f"{CORE}:class:organisational-unit", "challenged"),
        ])
        links = challenge_tree / CHALLENGE / "connections/connections.json"
        challenge_digest = file_digest(links)
        challenge_pins, _ = setup(binary, runtime, env, challenge_setup, challenge_tree,
                                  workspace="challenged-alignment-workspace", registry="challenge-registry.json")
        (runtime / "challenge-registry.json").rename(output / "challenge-install-registry.json")
    # The server opens the reopened workspace below this root. Keep the original input
    # tree elsewhere so neither surface can use the package catalog as a fallback.
    (runtime / "inputs").rename(output / "retained-inputs")
    (runtime / "registry.json").rename(output / "install-registry.json")
    (runtime / "control-registry.json").rename(output / "control-install-registry.json")
    (runtime / "override-registry.json").rename(output / "override-install-registry.json")
    workspaces = [WORKSPACE, "declared-link-workspace", "model-override-workspace"]
    challenge_modes = []
    if challenge_pins is not None:
        workspaces.append("challenged-alignment-workspace")
    before = {name: snapshot(runtime / name) for name in workspaces}
    request = {
        "schemaVersion": REQUEST_SCHEMA, "workspace": WORKSPACE,
        "cartridges": pins, "questions": [{"from": source, "to": ORGANISATION}
                                        for source, _ in RESPONSES],
    }
    with serve(binary, runtime, env) as connection:
        report = query(binary, runtime, env, operations, connection, request, "active", 200)
        assert_lineage(report, request, expected_sources)
        controls = {
            "bad-pin": ("contentDigest", "sha256:" + "0" * 64, "ACTIVE_CARTRIDGE_PIN_MISMATCH"),
            "wrong-scope": ("workMode", "unselected-mode", "ACTIVE_CARTRIDGE_PIN_MISMATCH"),
        }
        for mode, (key, value, expected) in controls.items():
            changed = deepcopy(request)
            pin = next(item for item in changed["cartridges"] if item["workMode"] == CORE)
            pin[key] = value
            refused = query(binary, runtime, env, operations, connection, changed, mode, 422)
            require(refused["status"] == "blocked" and not refused["answers"]
                    and refused["diagnostics"][0]["code"] == expected, f"{mode} was not blocked")
        changed = deepcopy(request)
        changed["cartridges"].remove(next(item for item in changed["cartridges"] if item["workMode"] == CORE))
        missing = query(binary, runtime, env, operations, connection, changed, "missing-dependency", 422)
        require(missing["status"] == "blocked" and not missing["answers"]
                and missing["diagnostics"][0]["code"] == "ACTIVE_CARTRIDGE_DEPENDENCY_PIN_MISMATCH",
                "missing active dependency selection was not blocked")
        changed = {**request, "maxHops": 1}
        bounded = query(binary, runtime, env, operations, connection, changed, "bounded-hops", 200)
        require(all(item["status"] == "unknown" for item in bounded["answers"]), "hop limit was ignored")
        check_declared_links(binary, runtime, env, operations, connection, control_pins)
        check_model_override(binary, runtime, env, operations, connection, override_pins)
        if challenge_pins is not None:
            challenge_modes = check_challenged(
                binary, runtime, env, operations, connection, challenge_pins, challenge_digest,
            )
    after = {name: snapshot(runtime / name) for name in workspaces}
    require(before == after, "query mutated the reopened workspace")
    write_json(output / "receipt.json", {
        "observedAt": started, "binary": binary_receipt, "sourceCommit": source_commit,
        "checkScriptSha256": file_digest(Path(__file__)), "workspaceFiles": before,
        "cartridgeInputTarSha256": file_digest(staged_archive),
        "operationsSha256": snapshot(operations), "workspaceUnchanged": True,
        "matchingSurfaces": ["active", *controls, "missing-dependency", "bounded-hops",
                             "declared", "declared-opt-in", "bridge", "bridge-opt-in",
                             "d16-source", "d16-bridge", *challenge_modes],
        "answers": report["answers"],
    })
    print(json.dumps({"sourceCommit": source_commit, "answers": [a["status"] for a in report["answers"]]}))


if __name__ == "__main__":
    main()
