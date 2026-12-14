#!/usr/bin/env python3
"""Replay inferred-output marking on both pinned installed Linux transports."""

import argparse
from copy import deepcopy
from datetime import datetime
from hashlib import sha256
import io
import json
import os
from pathlib import Path
import shutil
import subprocess
from urllib.parse import quote
from zoneinfo import ZoneInfo

from check_m2_cartridge_lifecycle import file_digest, git, unpack, write_json
from check_m2_cross_cartridge_query import require, serve
from check_m3_installed_promise import Proof, verify_pin


REFINEMENT = "apps/ontograph-refinement"
ASSOCIATION_INPUT = "fixtures/associations/inputs/maintenance-happy.json"
MODEL_AWARE_INPUT = "fixtures/model-aware-question-generation/model-aware-question-generation-valid.json"
BRAIN_WORKSPACE = "fixtures/installed-binary-acceptance/workspace/headless-brain-workspace-canonical.json"
BRAIN_CARTRIDGE = "fixtures/installed-binary-acceptance/cartridges/headless-brain-v1.json"
GUIDANCE_INPUT = "fixtures/ontouml-canon-validation/antipattern-diagnostics-positive.json"
ACTIVE_REVIEW_INPUT = "fixtures/ontouml-canon-model-validation/active-canon-invalid.json"
REQUEST_SCHEMA = "ontograph.inferred-output-validation-request.v1"
FIELDS = ("origin", "reason", "gap")


def load(path):
    return json.loads(path.read_bytes())


def row(ref, kind, output):
    return {"ref": ref, "kind": kind, "output": output}


def active_query_records(directory, binding):
    receipt = load(directory / "receipt.json")
    require(receipt["binary"] == binding and receipt["workspaceUnchanged"],
            "active-query custody and workspace boundary")
    operations = directory / "operations"
    if not operations.is_dir():
        operations = directory
    records = []
    input_digests = {}
    for name in ("active", "declared-opt-in"):
        outputs = []
        for surface in ("cli", "api"):
            filename = f"{name}.{surface}.json"
            path = operations / filename
            if not path.is_file() and name == "active":
                continue
            observed = file_digest(path)
            require(observed == receipt["operationsSha256"][filename], f"mixed receipt for {filename}")
            input_digests[filename] = observed
            outputs.append(load(path))
        if name == "active" and not outputs:
            continue
        require(len(outputs) == 2 and outputs[0] == outputs[1], f"{name}: transport mismatch")
        for index, answer in enumerate(outputs[0]["answers"]):
            lineage = answer["lineage"]
            if answer["status"] == "unknown":
                require(not lineage and "origin" not in answer, "unknown answer invented a lineage")
            elif answer["status"] == "unconfirmed" or len(lineage) > 1:
                require(all(edge.get("origin") != "inferred" for edge in lineage),
                        "an authored declaration was mislabelled as an inferred answer")
                records.append(row(f"{name}:{index}", "specialization-answer", answer))
    require(any(record["output"]["status"] == "unconfirmed" for record in records),
            "did not observe the proposed path")
    require(any(len(record["output"]["lineage"]) > 1 for record in records),
            "did not observe a transitive specialization")
    return records, {"receipt": file_digest(directory / "receipt.json"), **input_digests}


def composition_records(proof):
    catalog_path = proof.runtime / "cartridges/catalog.json"
    target = next(row for row in load(catalog_path)["entries"] if row["location"] == "business-organisation")
    composition = {"schemaVersion": "ontograph.cartridge.composition.v1", "compositionId": "ga11",
                   "cartridges": [{"cartridgeId": target["cartridgeId"],
                                   "versionReq": f"={target['version']}",
                                   "exactContentDigest": target["contentDigest"]}], "connections": []}
    write_json(proof.runtime / "composition.json", composition)
    write_json(proof.records / "composition.request.json", composition)
    report = proof.cli("composition", "--json", "cartridge", "compose", "composition.json",
                       "--catalog", "cartridges/catalog.json")
    require(report["status"] == "loaded", "composition did not load")
    members = report["graph"]["members"]
    require([member["cartridgeId"] for member in members if not member["autoLoaded"]]
            == [target["cartridgeId"]], "composition rewrote explicitly requested members")
    auto_loaded = [member for member in members if member["autoLoaded"]]
    require(len(auto_loaded) >= 1, "composition did not produce automatic selections")
    return [row(member["cartridgeId"], "dependency-selection", member) for member in auto_loaded]


def association_records(runtime, evidence, node, node_modules):
    app = runtime / REFINEMENT
    lock = load(app / "package-lock.json")["packages"]
    packages = ("tsx", "esbuild", "@esbuild/linux-x64", "ajv")
    for package in packages:
        metadata = node_modules / package / "package.json"
        require(load(metadata)["version"] == lock[f"node_modules/{package}"]["version"],
                f"local projector dependency differs from the lock: {package}")
    (app / "node_modules").symlink_to(node_modules, target_is_directory=True)
    result = subprocess.run([node, node_modules / "tsx/dist/cli.mjs", "src/cli.ts",
                             "project-associations", "--input", ASSOCIATION_INPUT],
                            cwd=app, capture_output=True, timeout=60)
    (evidence / "association-projection.stdout.json").write_bytes(result.stdout)
    (evidence / "association-projection.stderr").write_bytes(result.stderr)
    require(result.returncode == 0, "association candidate producer failed")
    report = json.loads(result.stdout)
    require(report["status"] == "complete" and report["candidates"], "association projection did not complete")
    return [row(candidate["candidateRef"], "association-candidate", candidate)
            for candidate in report["candidates"]], {
                "node": file_digest(node), "tsx": file_digest(node_modules / "tsx/dist/cli.mjs"),
                "esbuild": file_digest(node_modules / "@esbuild/linux-x64/bin/esbuild"),
                "fixture": file_digest(app / ASSOCIATION_INPUT), "npmLock": file_digest(app / "package-lock.json"),
            }


def temporal_records(path, binding):
    journey = load(path)
    require(journey["candidate"] == binding, "temporal question came from a different candidate")
    observed = []
    for surface in ("cli", "api"):
        operation = journey["runs"][surface]["operations"]["discover"]
        require(operation["body"]["status"] == "conflicted", f"{surface}: no typed temporal question")
        [question] = operation["body"]["generatedQuestions"]
        observed.append(question)
    portable = [{key: question[key] for key in (*FIELDS, "kind", "targetRef", "predicate", "prompt")}
                for question in observed]
    require(portable[0] == portable[1], "temporal question content and marking diverged")
    return [row(f"{surface}:{question['questionRef']}", "temporal-question", question)
            for surface, question in zip(("cli", "api"), observed, strict=True)]


def model_aware_records(proof):
    cli = proof.cli("model-aware", "--json", "model-aware-question-generate", MODEL_AWARE_INPUT)
    api = proof.api("model-aware", "POST", "/model-aware-questions/generate",
                    load(proof.runtime / MODEL_AWARE_INPUT))
    require(cli["status"] == api["status"] == "pass" and cli["questions"], "no live model-aware questions")
    proof.compare("model-aware-questions", cli["questions"], api["questions"])
    return [row(q["questionRef"], "model-aware-question", q) for q in cli["questions"]]


def brain_question_records(proof):
    scope = str(proof.runtime / "brain-workspace")
    seeded = load(proof.runtime / BRAIN_WORKSPACE)
    coverage_gap = deepcopy(seeded["modelAwareQuestionFixtures"][0]["coverageGaps"][0])
    coverage_gap["gapRef"] = "gap:ga11-coverage-question"
    seeded["coverageGaps"] = [coverage_gap, {"id": "gap:<missing>"}]
    seed_path = proof.records / "brain-coverage-input.json"
    write_json(seed_path, seeded)
    proof.cli("brain-init", "--json", "init", scope, str(seed_path))
    canonical = Path(scope) / "data/canonical.json"
    before = file_digest(canonical)
    manifest = load(proof.runtime / BRAIN_CARTRIDGE)["manifest"]
    name = f"{manifest['cartridgeId']}@{manifest['version']}"
    install = proof.cli("brain-install", "--json", "cartridge", "install", BRAIN_CARTRIDGE,
                        "--registry", "brain-registry.json", "--trust-local")
    require(install["report"]["registryRecord"]["contentDigest"] == manifest["contentDigest"],
            "Brain install did not retain the exact content digest")
    active = proof.cli("brain-activate", "--json", "cartridge", "activate", f"{name}#{manifest['contentDigest']}", "--workspace", scope,
                       "--registry", "brain-registry.json", "--reason", "Verify generated question provenance")
    require(active["report"]["activationRecord"]["contentDigest"] == manifest["contentDigest"],
            "Brain activation did not retain the exact content digest")
    cli = proof.cli("brain-questions", "--json", "brain", "run", "--workspace", scope)
    api = proof.api("brain-questions", "POST", f"/workspaces/{quote(scope, safe='')}/brain-runs")
    cli_questions = cli["generatedQuestions"]
    api_questions = api["report"]["generatedQuestions"]
    proof.compare("brain-questions", cli_questions, api_questions)
    require(file_digest(canonical) == before, "Brain question discovery mutated canonical data")
    emitted_kinds = {"live-question-generation", "coverage-gap-question-generation"}
    generated = [q for q in cli_questions if q.get("derivationKind") in emitted_kinds]
    require({q["derivationKind"] for q in generated} == emitted_kinds
            and all(q["activeCartridgeRef"] == f"{name}#{manifest['contentDigest']}" for q in generated),
            "No live Brain questions with exact cartridge lineage")
    require(all(q["gapRef"] != "gap:<missing>" for q in cli_questions),
            "Brain emitted a question for missing gap identity")
    proof.compare("brain-question-omissions", cli["omissions"], api["report"]["omissions"])
    require(any("lacks a retained gap" in reason for reason in cli["omissions"]),
            "Brain did not retain the missing gap omission")
    records = [row(f"brain:{q['questionRef']}", "model-aware-question", q) for q in generated]
    return records, file_digest(seed_path)


def review_records(proof, active):
    if active:
        element = "class:employee"
        cli = proof.cli("active-review", "--json", "model", "suggest", ACTIVE_REVIEW_INPUT,
                        "--element", element)
        api = proof.api("active-review", "POST", "/models/ontouml/suggest",
                        {"package": load(proof.runtime / ACTIVE_REVIEW_INPUT), "elementRef": element})
        name, prefix = "active-review", "active-canon-review"
    else:
        cli = proof.cli("canon-guidance", "--json", "canon", "guidance", GUIDANCE_INPUT)
        api = proof.api("canon-guidance", "GET", f"/canon/guidance?fixture={GUIDANCE_INPUT}")
        name, prefix = "canon-guidance", "canon-guidance"
    proof.compare(name, cli, api)
    require(cli["reviewQuestions"] and cli["candidateActions"], f"{name}: no generated questions or actions")
    return [row(q["questionRef"], f"{prefix}-question", q) for q in cli["reviewQuestions"]] + [
        row(a["candidateActionRef"], f"{prefix}-action", a) for a in cli["candidateActions"]
    ]


def compare_validation(proof, label, records, accepted):
    request = {"schemaVersion": REQUEST_SCHEMA, "records": records}
    name = f"validate-{label}"
    target = proof.runtime / f"{name}.request.json"
    write_json(target, request)
    cli = proof.cli(name, "--json", "inferred-output", "validate", target.name, expected=0 if accepted else 66)
    api = proof.api(name, "POST", "/inferred-output/validate", request, expected=200 if accepted else 422)
    proof.compare(name, cli, api)
    require(cli["valid"] == accepted and cli["canonicalStateMutated"] is False
            and cli["checked"] == len(records), f"{name}: invalid validation report")
    return cli


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ("repo", "archive", "output", "active-evidence", "journey-evidence", "node", "refinement-deps"):
        parser.add_argument(f"--{option}", type=Path, required=True)
    parser.add_argument("--pin-commit", required=True)
    args = parser.parse_args()
    repo, archive, output = args.repo.resolve(), args.archive.resolve(), args.output.resolve()
    require(not any((parent / ".git").exists() for parent in output.parents),
            "use a standalone runtime outside the source checkout")
    output.mkdir(parents=True)
    binary, binding, _, pin_digest = verify_pin(repo, archive, output, args.pin_commit)
    runtime, evidence = output / "runtime", output / "evidence"
    runtime.mkdir()
    evidence.mkdir()
    input_archive = git(repo, "archive", binding["sourceCommit"], "cartridges", REFINEMENT,
                        MODEL_AWARE_INPUT, GUIDANCE_INPUT, ACTIVE_REVIEW_INPUT, BRAIN_WORKSPACE, BRAIN_CARTRIDGE)
    unpack(io.BytesIO(input_archive), runtime)
    environment = {key: value for key, value in os.environ.items() if not key.startswith("ONTOGRAPH_")}
    environment.update(ONTOGRAPH_PROJECT_ROOT=str(runtime), ONTOGRAPH_INPUT_BASE=str(runtime))
    report = {"issue": 3901, "binary": binding, "pinCommit": args.pin_commit, "pinLockDigest": pin_digest,
              "recordedAt": datetime.now(ZoneInfo("Australia/Melbourne")).isoformat(timespec="seconds"),
              "checkerSha256": file_digest(Path(__file__)), "checks": {},
              "inputBindings": {"sourceInputArchive": "sha256:" + sha256(input_archive).hexdigest()}}
    records = []
    with serve(binary, runtime, environment) as connection:
        proof = Proof(binary, binding, runtime, connection, evidence, environment)

        def verify(name, collect):
            try:
                result = collect()
                records.extend(result)
                report["checks"][name] = {"status": "pass", "records": len(result)}
            except (RuntimeError, ValueError, KeyError, TypeError, OSError) as error:
                report["checks"][name] = {"status": "fail", "message": str(error)}

        def collect_active():
            result, digests = active_query_records(args.active_evidence, binding)
            report["inputBindings"]["activeTraversal"] = digests
            return result

        def collect_associations():
            result, digests = association_records(runtime, evidence, args.node.resolve(strict=True),
                                                  args.refinement_deps.resolve(strict=True))
            report["inputBindings"]["associationProjector"] = digests
            return result

        def collect_temporal():
            report["inputBindings"]["governedJourney"] = file_digest(args.journey_evidence)
            return temporal_records(args.journey_evidence, binding)

        verify("activeTraversal", collect_active)
        verify("autoLoadedDependencies", lambda: composition_records(proof))
        verify("associationCandidates", collect_associations)
        verify("temporalQuestions", collect_temporal)
        verify("modelAwareQuestions", lambda: model_aware_records(proof))
        def collect_brain_questions():
            result, seed_digest = brain_question_records(proof)
            report["inputBindings"]["brainCoverageSeed"] = seed_digest
            return result

        verify("liveBrainQuestions", collect_brain_questions)
        verify("canonGuidance", lambda: review_records(proof, active=False))
        verify("activeCanonReview", lambda: review_records(proof, active=True))
        try:
            require(records, "zero producer records to validate")
            report["positive"] = compare_validation(proof, "positive", records, True)
            active = next(record for record in records if record["kind"] == "specialization-answer")
            failures = {}
            for field in FIELDS:
                missing = deepcopy(active)
                missing["output"].pop(field)
                refused = compare_validation(proof, f"without-{field}", [missing], False)
                require(refused["diagnostics"][0]["code"] == "INFERRED_OUTPUT_UNMARKED", "wrong omission refusal")
                failures[field] = refused
            false_origin = deepcopy(active)
            false_origin["output"]["origin"] = "source-stated"
            failures["falseSourceOrigin"] = compare_validation(proof, "false-source-origin", [false_origin], False)
            lost_lineage = deepcopy(active)
            lost_lineage["output"]["lineage"] = []
            flags = compare_validation(proof, "missing-lineage", [lost_lineage], False)
            require(flags["diagnostics"][0]["code"] == "INFERRED_OUTPUT_LINEAGE_MISSING", "wrong lineage refusal")
            failures["missingLineage"] = flags
            for record in records:
                kind = record["kind"]
                if kind in failures or not kind.startswith(("model-aware-", "canon-guidance-", "active-canon-review-")):
                    continue
                missing = deepcopy(record)
                missing["output"].pop("origin")
                refused = compare_validation(proof, f"without-origin-{kind}", [missing], False)
                require(refused["diagnostics"][0]["code"] == "INFERRED_OUTPUT_UNMARKED", "wrong omission refusal")
                failures[kind] = refused
            report["negative"] = failures
            report["checks"]["installedValidator"] = {"status": "pass", "refusalCount": len(failures)}
        except (RuntimeError, ValueError, KeyError, TypeError, OSError, StopIteration) as error:
            report["checks"]["installedValidator"] = {"status": "fail", "message": str(error)}
        report["operations"] = proof.operations
        report["comparisons"] = proof.parity
    report["outcome"] = "pass" if all(item["status"] == "pass" for item in report["checks"].values()) else "fail"
    write_json(output / "receipt.json", report)
    print(json.dumps({"outcome": report["outcome"], "checks": report["checks"]}))
    return int(report["outcome"] != "pass")


if __name__ == "__main__":
    raise SystemExit(main())
