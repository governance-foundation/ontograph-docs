#!/usr/bin/env python3
"""Replay frozen GA-7 pilot populations on the signed Linux package."""
import argparse
from datetime import datetime
from pathlib import Path
import io
import json
import os
import platform
import subprocess
from zoneinfo import ZoneInfo

from check_m2_active_cartridge_query import setup
from check_m2_cartridge_lifecycle import (
    CANON, CANON_BUILD, CANON_DIGEST, CANON_VERSION,
    file_digest, git, install_archive, pin, unpack, write_json,
)

EXPECTATIONS = "docs/acceptance/ga-7/pilots/expectations.json"
LOCK = "fixtures/ga-1-linux/pins-optimized.json"
WORKSPACE = "pilot-workspace"
UNKNOWN_CLASS = "pilot:class:not-in-model"
INSTANCE_SCHEMA = "ontograph.gufo.ontouml-examples.instances.v1"


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def invoke(binary, runtime, results, label, *args, expected=0, timeout=40):
    result = subprocess.run(
        [str(binary), "--json", "--diagnostic-format=json", *args], cwd=runtime,
        env={key: value for key, value in os.environ.items() if not key.startswith("ONTOGRAPH_")},
        capture_output=True, timeout=timeout, check=False,
    )
    (results / f"{label}.output.json").write_bytes(result.stdout)
    if result.stderr:
        (results / f"{label}.error.json").write_bytes(result.stderr)
    expected_codes = expected if isinstance(expected, tuple) else (expected,)
    require(result.returncode in expected_codes, f"{label} exited {result.returncode}, expected {expected}")
    return json.loads(result.stderr if result.returncode else result.stdout)


def prepare(args, runtime, outputs):
    lock_commit = git(args.repo, "rev-parse", args.lock_commit + "^{commit}").decode().strip()
    require(lock_commit == args.lock_commit, "Supply the full signed lock commit")
    git(args.repo, "verify-commit", lock_commit)
    locked = json.loads(git(args.repo, "show", f"{lock_commit}:{LOCK}"))["linuxArchive"]
    require(file_digest(args.archive) == locked["archiveSha256"], "Archive differs from signed frozen lock")
    binary, installed = install_archive(args.repo, args.archive, runtime)
    require(all(locked[key] == value for key, value in installed.items()),
            "Installed release identity differs from signed lock")
    require(file_digest(runtime / CANON_BUILD) == locked["canonBuildInputSha256"],
            "Canon recipe differs from signed lock")
    invoke(binary, runtime, outputs, "pilot-init", "init", WORKSPACE)
    built = invoke(binary, runtime, outputs, "canon-build", "ontouml-canon-cartridge-build", CANON_BUILD)
    expected = pin(CANON, CANON_VERSION, CANON_DIGEST)
    require(all(built["cartridge"]["manifest"][key] == value for key, value in expected.items()),
            "Canon cartridge differs from its published activation pin")
    write_json(runtime / "canon.json", built["cartridge"])
    installed_canon = invoke(binary, runtime, outputs, "canon-install", "cartridge", "install",
                             "canon.json", "--registry", "registry.json")
    require(installed_canon["report"]["status"] == "installed", "Canon install did not pass")
    active = invoke(binary, runtime, outputs, "canon-activate", "cartridge", "activate",
                    f"{CANON}@{CANON_VERSION}#{CANON_DIGEST}", "--workspace", WORKSPACE,
                    "--registry", "registry.json", "--reason", "GA-7 pilot exact canon pin")
    require(active["report"]["status"] == "activated", "Canon activation did not pass")
    return binary, installed, expected


def feed(path, model, record, label, classification):
    write_json(path, {
        "schemaVersion": INSTANCE_SCHEMA, "modelRef": model,
        "individuals": [{"id": record, "name": label, "classRefs": [classification]}],
    })


def read_answers(call, workspace, import_ref, package_ref, case, sources, label):
    model = import_ref.removeprefix("ontouml-import:")
    head = f"ontouml:{model}:"
    class_ref = head + case["classRef"]
    class_query = call(f"{label}-classification", "query-filter", workspace,
                       "assertions", "objectRef", class_ref)
    classified = sorted(row["subjectRef"].removeprefix(head) for row in class_query["records"]
                        if row["predicate"] == "rdf:type")
    require(classified == case["expectedClassifications"], "Frozen classification answer differs")
    answers = []
    for source in sources:
        key = source["record"]
        subject = head + key
        query = call(f"{label}-{source['feed']}", "query-filter", workspace,
                     "assertions", "subjectRef", subject)
        rows = {(row["predicate"], row.get("objectRef", row.get("value"))): row
                for row in query["records"]}
        require(set(rows) == {("rdf:type", class_ref), ("ontouml:name", case["displayLabel"])},
                "Identity or display label differs from the frozen answers")
        assertion = rows["rdf:type", class_ref]
        require(assertion["scopeRefs"] == [package_ref] and assertion["epistemicState"] == "extracted",
                "Classification escaped the source scope or gained authority")
        evidence_ref, = assertion["evidenceRefs"]
        evidence = call(f"{label}-evidence-{source['feed']}", "query-id", workspace, evidence_ref)["node"]["record"]
        require(evidence["sourceSpanRefs"] == [{
            "artifactId": source["artifact"], "selector": key,
            "selectorType": "ontograph-instance-record-id",
        }], "Exact instance source evidence was lost")
        artifact = call(f"{label}-artifact-{source['feed']}", "query-id",
                        workspace, source["artifact"])["node"]["record"]
        require(artifact["contentDigest"] == source["sha256"], "Instance source digest drift")
        answers.append({"subject": subject, "class": class_ref, "assertion": assertion["id"],
                        "evidence": evidence_ref, "source": source})
    absent = call(f"{label}-missing", "query-filter", workspace, "assertions", "subjectRef",
                  head + case["expectedMissing"])
    require(absent["count"] == 0, "The absent input unexpectedly produced assertions")
    return {"documented": answers, "missing": {"record": case["expectedMissing"], "status": "unknown"}}


def case_run(binary, runtime, outputs, case, active):
    name = case["cartridge"]
    result_dir = outputs / name
    result_dir.mkdir()
    def call(label, *argv, expected=0):
        return invoke(binary, runtime, result_dir, label, *argv, expected=expected)

    model_path = (Path("fixtures/gufo-examples-ontouml/01-endurant-types/model.json")
                  if name == "ontouml-canon" else Path("cartridges") / name / "models" / f"{name}.json")
    model = json.loads((runtime / model_path).read_bytes())["id"]
    imported = call("import", "ontouml-import", WORKSPACE, str(model_path),
                    "--serialization-profile", "ontouml-schema@1.0.2")
    require(imported["ok"], "Official OntoUML source did not stage")
    integrity = imported["referenceIntegrity"]
    references = {"status": integrity["status"], "findingCount": integrity["findingCount"],
                  "findings": [{"code": row["code"], "owner": row["ownerElementId"],
                                "target": row["targetElementId"],
                                "blocksPromotion": row["blocksPromotion"]} for row in integrity["findings"]],
                  "stagedLosses": len(imported["lossReports"])}
    import_ref = imported["importRef"]
    sources = []
    for lane in ("firstFeed", "secondFeed"):
        record = case[lane]
        path = result_dir / f"{lane}.instances.json"
        feed(path, model, record, case["displayLabel"], case["classRef"])
        loaded = call(lane, "ontouml-load", WORKSPACE, import_ref, "--instances", str(path.relative_to(runtime)))
        observed, = loaded["feeds"]
        require(observed["individuals"] == 1 and observed["assertionsAdded"] == 2
                and observed["status"] == "loaded" and not loaded["notLoaded"]
                and not loaded["boundary"]["createsProposalReviewDecisionOrPromotion"],
                "Native population load was incomplete or crossed the admission boundary")
        sources.append({"feed": lane, "record": record, "artifact": observed["artifactRef"],
                        "sha256": file_digest(path)})
    package = loaded["packageRef"]
    first = read_answers(call, WORKSPACE, import_ref, package, case, sources, "first-read")
    graph = runtime / WORKSPACE / "data/canonical.json"
    before = file_digest(graph)
    replay = call("repeat-feed", "ontouml-load", WORKSPACE, import_ref, "--instances",
                  str((result_dir / "secondFeed.instances.json").relative_to(runtime)))
    require(replay["feeds"][0]["status"] == "unchanged" and file_digest(graph) == before,
            "Same exact feed retry changed the workspace")
    bad = result_dir / "invalid.instances.json"
    feed(bad, model, case["expectedMissing"], "Unrecognised", UNKNOWN_CLASS)
    refused = call("unknown-class-refused", "ontouml-load", WORKSPACE, import_ref, "--instances",
                   str(bad.relative_to(runtime)), expected=66)
    require(file_digest(graph) == before and UNKNOWN_CLASS in json.dumps(refused),
            "Unknown classification refusal changed canonical bytes or lost its diagnostic")
    validated = call("validate", "validate", WORKSPACE)
    require(validated["status"] == "pass", "Native workspace validation did not pass")
    reopen = read_answers(call, WORKSPACE, import_ref, package, case, sources, "reopen")
    require(reopen == first and file_digest(graph) == before, "Reopened reads differ from the exact observations")

    export = f"export-{name}"
    exported = call("export", "export-bundle", WORKSPACE, export, package)
    require(exported["status"] == "pass", "Installed source scope export failed")
    preview = call("reimport-preview", "reimport-bundle", export)
    content = json.loads((runtime / export / "content/canonical.json").read_bytes())
    by_id = {row["id"]: row for row in content["assertions"]}
    reread = [by_id[answer["assertion"]]["subjectRef"] for answer in first["documented"]]
    require(reread == [answer["subject"] for answer in first["documented"]]
            and preview["contentDigest"] == exported["contentDigest"]
            and not preview["acceptedCurrentState"], "Export comparison or preview boundary differs")
    projection_request = result_dir / "standalone-projection.request.json"
    write_json(projection_request, {"modelSource": (runtime / model_path).read_text(encoding="utf-8"),
               "instanceSource": (result_dir / "secondFeed.instances.json").read_text(encoding="utf-8"),
               "options": {"profileRef": "ontograph.gufo.ontouml-examples.v1",
                           "baseIri": f"https://example.invalid/ga-7/pilot/{name}#",
                           "iriPolicy": "id", "enforceRules": True}})
    projected = call("standalone-projection", "ontouml-gufo-project",
                     str(projection_request.relative_to(runtime)), expected=(0, 66))
    projection = ({"status": "pass", "ruleEnforcement": projected["ruleEnforcement"],
                   "findings": projected["findings"]}
                  if projected.get("status") == "projected" else
                  {"status": "fail", "reason": "Stand-alone population projection rejected the source",
                   "diagnostic": projected})
    projection["requestSha256"] = file_digest(projection_request)
    return {"cartridgePin": active, "model": model_path.as_posix(), "modelSha256": file_digest(runtime / model_path),
            "sourcePackage": package, "status": "pass", "questions": case["questions"], "answers": first,
            "workspaceValidation": validated["status"], "sourceReferenceIntegrity": references,
            "standalonePopulationProjection": projection, "unknownClassRefusal": refused,
            "sameFeedAndReopen": "pass", "exportContentSha256": file_digest(runtime / export / "content/canonical.json"),
            "reimportPreview": {key: preview[key] for key in ("status", "downgradeReasons", "applySupported",
                                                               "acceptedCurrentState", "driftReports")}}


def verify_restore(binary, runtime, out, cases):
    graph_path = Path("data/canonical.json")
    before = file_digest(runtime / WORKSPACE / graph_path)
    evidence = {"canonicalBeforeSha256": before, "status": "fail"}
    try:
        made = invoke(binary, runtime, out, "population-backup", "workspace", "backup",
                      WORKSPACE, "backup", timeout=120)
        checked = invoke(binary, runtime, out, "population-backup-check", "workspace", "backup",
                         "verify", "backup", timeout=120)
        restored = invoke(binary, runtime, out, "population-restore", "workspace", "restore",
                          "backup", "restored", timeout=120)
        after = file_digest(runtime / "restored" / graph_path)
        require(made["graphLoaded"] and checked["state"] == "healthy"
                and not restored["reportApprovesOrPromotes"] and after == before,
                "Restored population differs from the original canonical bytes")
        counts = {}
        for name, case in cases.items():
            if case["status"] != "pass":
                continue
            for answer in case["answers"]["documented"]:
                queried = invoke(binary, runtime, out, f"restore-{name}-{answer['source']['feed']}",
                                 "query-id", "restored", answer["assertion"])
                row = queried["node"]["record"]
                require(row["subjectRef"] == answer["subject"] and row["objectRef"] == answer["class"]
                        and row["evidenceRefs"] == [answer["evidence"]], "Restored identity or lineage differed")
            counts[name] = len(case["answers"]["documented"])
        evidence.update({"status": "pass", "canonicalRestoredSha256": after,
                         "readbackCounts": counts, "health": checked["state"]})
    except (ValueError, KeyError, subprocess.TimeoutExpired) as error:
        evidence["reason"] = str(error)
    return evidence


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("repo", "archive", "output"):
        parser.add_argument("--" + name, required=True, type=Path)
    parser.add_argument("--lock-commit", required=True)
    parser.add_argument("--expectations-commit", required=True)
    parser.add_argument("--require-full-pilot", action="store_true",
                        help="Return 3 when extracted evidence exists and the complete pilot gate remains open")
    args = parser.parse_args()
    runtime = args.output.resolve()
    require(platform.system() == "Linux" and not any((parent / ".git").exists() for parent in runtime.parents),
            "Replay must use a fresh Linux workspace outside the checkout")
    expectation_commit = git(args.repo, "rev-parse", args.expectations_commit + "^{commit}").decode().strip()
    require(expectation_commit == args.expectations_commit, "Supply exact pre-execution expectation commit")
    git(args.repo, "verify-commit", expectation_commit)
    expectation_bytes = git(args.repo, "show", f"{expectation_commit}:{EXPECTATIONS}")
    plan = json.loads(expectation_bytes)
    runtime.mkdir()
    out = runtime / "observations"
    out.mkdir()
    (out / "expectations.json").write_bytes(expectation_bytes)
    binary, installed, canon = prepare(args, runtime, out)
    unpack(io.BytesIO(git(args.repo, "archive", plan["sourceCommit"], "cartridges",
                          "fixtures/gufo-examples-ontouml/01-endurant-types/model.json")), runtime)
    templates = runtime / "template-activation"
    templates.mkdir()
    # Reuse the exact catalogue installer in a separate registry proof workspace,
    # then select that same installed closure in the shared population workspace.
    env = {key: value for key, value in os.environ.items() if not key.startswith("ONTOGRAPH_")}
    pins, _ = setup(binary, runtime, env, templates, runtime / "cartridges",
                    workspace="activation-proof", registry="registry.json")
    active = {}
    for selected in pins:
        short = selected["cartridgeId"].split(":")[-1]
        exact = f"{selected['cartridgeId']}@{selected['version']}#{selected['contentDigest']}"
        result = invoke(binary, runtime, out, f"activate-{short}", "cartridge", "activate", exact,
                        "--workspace", WORKSPACE, "--registry", "registry.json", "--work-mode", short,
                        "--reason", f"GA-7 population pilot {short}")
        require(result["report"]["status"] == "activated", "Pilot exact activation failed")
        active[short] = selected
    active["ontouml-canon"] = canon
    results = {}
    for case in plan["cases"]:
        name = case["cartridge"]
        try:
            results[name] = case_run(binary, runtime, out, case, active[name])
        except (ValueError, KeyError, subprocess.TimeoutExpired) as error:
            results[name] = {"cartridgePin": active[name], "status": "fail", "reason": str(error)}
    restoration = verify_restore(binary, runtime, out, results)
    write_json(out / "receipt.json", {"observedAt": datetime.now(ZoneInfo("Australia/Melbourne")).isoformat(),
               "sourceCommit": plan["sourceCommit"], "binary": installed, "nativeLockCommit": args.lock_commit,
               "expectationsCommit": expectation_commit, "expectationsSha256": file_digest(out / "expectations.json"),
               "checkScriptSha256": file_digest(Path(__file__)), "reviewStatus": plan["reviewStatus"],
               "restoration": restoration, "cases": results,
               "scope": "installed CLI extracted population, validation, export comparison and restore",
               "fullPilotGate": {"status": "blocked", "reasons": [
                   "Owner confirmation of the frozen representative population and mapping is outstanding.",
                   "Five source projects have unresolved external references in stand-alone projection.",
                   "The native export preview preserves the loader provenance gap and cannot apply.",
               ]}})
    if restoration["status"] != "pass" or any(case["status"] != "pass" for case in results.values()):
        return 1
    return 3 if args.require_full_pilot else 0


if __name__ == "__main__":
    raise SystemExit(main())
