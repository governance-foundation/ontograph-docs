#!/usr/bin/env python3
"""Capture the GA-1 frozen journey on the installed Linux surfaces (#3946)."""

import argparse
import base64
from datetime import datetime, timedelta
import json
import os
from pathlib import Path
import subprocess
from urllib.parse import quote
from zoneinfo import ZoneInfo

from check_ga_1_input_freeze import git_blob, sha256
from check_m2_cartridge_lifecycle import CANON_BUILD, has_pin, install_archive
from check_m2_cross_cartridge_query import serve
from run_folder_admission_proof import external_key, jcs

MODEL = "fixtures/giancarlo-demonstration/model.json"
INSTANCES = "fixtures/giancarlo-demonstration/instances.json"
SCHEMA = "schemas/external/ontouml/ontouml-schema-v1.0.2.yaml"
GUFO_COMMIT = "f4122544133544eb4c6c467ba316302ab20b754a"
EMBEDDED_GUFO = "fixtures/gufo-interoperability/full-reasoner/sources/gufo-v1.0.0.ttl"
FOLDER_MEDIA = "application/vnd.ontograph.folder-admission+json;version=1"


def json_file(path, value):
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def portable(value, runtime):
    payload = json.dumps(value)
    payload = payload.replace(quote(runtime.as_posix() + "/", safe=""), "")
    return json.loads(payload.replace(runtime.as_posix() + "/", "").replace(runtime.as_posix(), "."))


def run_cli(binary, runtime, environment, *args):
    result = subprocess.run(
        [str(binary), "--json", *args], cwd=runtime, env=environment,
        capture_output=True, text=True, check=False, timeout=120,
    )
    try:
        body = json.loads(result.stdout)
    except ValueError:
        body = result.stdout
    return portable({
        "args": args, "exit": result.returncode, "body": body, "stderr": result.stderr
    }, runtime)


def run_api(connection, runtime, method, route, body=None, media="application/json"):
    content = None if body is None else json.dumps(body, separators=(",", ":"))
    connection.request(method, route, content, {"Content-Type": media, "Accept": media})
    response = connection.getresponse()
    payload = response.read().decode("utf-8")
    try:
        payload = json.loads(payload)
    except ValueError:
        pass
    return portable({"method": method, "route": route, "http": response.status,
                     "body": payload}, runtime)


def folder_request(path, content, journey, workspace, canonical_digest, capabilities,
                   prior=None, admitted_at=None):
    version = "ontograph.folder-admission.request.v1"
    source_root = "root:ga-1-frozen-appointment"
    root_key = external_key("source-root", {
        "contractVersion": version, "sourceRootKey": source_root
    })
    digest = sha256(content)
    descriptor = {
        "normalizedRelativeLocator": path, "mediaClass": "text/markdown",
        "byteLength": len(content), "contentSha256": digest,
        "captureMode": "captured-markdown", "fingerprintStatus": "server-verified",
    }
    snapshot_digest = sha256(jcs([descriptor]))
    snapshot_key = external_key("folder-snapshot", {
        "contractVersion": version, "sourceRootExternalKey": root_key,
        "snapshotDigest": snapshot_digest,
    })
    artifact_key = external_key("source-artifact", {
        "contractVersion": version, "sourceRootExternalKey": root_key,
        "normalizedRelativePath": path, "captureMode": descriptor["captureMode"],
        "byteLength": len(content), "contentSha256": digest,
    })
    descriptor["externalKey"] = artifact_key
    descriptor["markdownCapture"] = {
        "contentEncoding": "base64", "contentBase64": base64.b64encode(content).decode("ascii"),
        "adapterEnvelope": {
            "contractVersion": "reference.document-adapter-envelope.v0.1",
            "snapshotRef": snapshot_key, "proposedArtifactRef": artifact_key,
            "source": {"sha256": digest, "decodedByteLength": len(content), "encoding": "utf-8"},
            "derivationReceipt": {
                "receiptVersion": "reference.document-adapter-derivation-receipt.v0.1",
                "expectedSourceSha256": digest, "observedSourceSha256": digest,
                "observedDecodedByteLength": len(content), "sourceDigestMatched": True,
            },
            "reconstructionSpanIntegrity": {
                "checked": True, "sourceSha256": digest, "sourceByteLength": len(content),
                "exactByteMatch": True, "allSpansValid": True,
            },
            "span": {"sourceSha256": digest, "startByte": 0, "endByte": len(content),
                     "exactText": content.decode("utf-8")},
        },
    }
    idem = external_key("folder-admission", {
        "contractVersion": version, "workspaceRef": workspace,
        "snapshotExternalKey": snapshot_key, "expectedCanonicalDataSha256": canonical_digest,
    })
    markdown = next(source for source in capabilities["sourceClasses"]
                    if source.get("admissionRoute", {}).get("path") == "/imports/folder-admissions")
    return {
        "contractVersion": version, "admissionId": "folder-admission:ga-1-" + Path(path).stem,
        "idempotencyKey": idem, "workspaceRef": workspace,
        "expectedCanonicalDataSha256": canonical_digest,
        "actorRef": journey["actors"]["operator"], "admittedAt": admitted_at,
        "sourceRootKey": source_root, "sourceRootExternalKey": root_key,
        "snapshotExternalKey": snapshot_key, "snapshotDigest": snapshot_digest,
        "priorSnapshotRef": prior, "reimportRelation": "reimport-of-prior" if prior else "initial",
        "contentTransferMode": "inline-markdown.v1", "artifacts": [descriptor],
        "ignoredRefs": [], "blockedRefs": [], "failedRefs": [], "unsupportedRefs": [],
        "caveatedRefs": [], "omittedRefs": [], "agreedLimits": {key: value for key, value in markdown["limits"].items()
                         if key != "maxProcessingMilliseconds"},
        "capabilitySnapshotDigest": sha256(jcs(capabilities)),
        "atomic": True, "stopsBeforeCanonicalAcceptance": True, "createsReview": False,
        "createsDecision": False, "createsPromotion": False, "createsVersion": False,
        "changesCurrentState": False,
    }


def source_bundle(runtime, journey, started, bundle_id, artifacts):
    """Produce the native custody envelope using frozen metadata and source bytes."""
    rows = []
    for path, artifact_id, media, content in artifacts:
        rows.append({
            "artifactId": artifact_id, "artifactKind": "FrozenSourceArtifact",
            "sourcePath": path, "mediaType": media, "inlineText": content.decode("utf-8"),
            "expectedSha256Digest": sha256(content), "blocked": True,
            "blockReason": "Exact source custody only. No extraction or claim is supplied.",
        })
    request = {
        "bundleId": bundle_id, "label": "GA-1 frozen source custody", "sourceKind": "FrozenSourceBundle",
        "packageRef": journey["packageRef"], "importedBy": journey["actors"]["operator"],
        "importedAt": started, "artifacts": rows,
    }
    path = runtime / (bundle_id + ".json")
    json_file(path, request)
    return path.name


def retained_frozen_paths(runtime, workspace, body, expected_sources):
    """Verify the installed custody outputs before using their reported Artifact refs."""
    paths = body.get("retainedArtifactPaths", {}) if isinstance(body, dict) else {}
    records = {}
    for ref, relative in paths.items():
        document = runtime / workspace / relative
        if document.is_file() and document.is_relative_to(runtime / workspace):
            digest = sha256(document.read_bytes())
            source_path = expected_sources.get(digest)
            if source_path is not None:
                records[source_path] = {"artifactRef": ref, "sha256": digest, "retainedPath": relative}
    return records


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--archive", type=Path, required=True)
    parser.add_argument("--runtime", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--pin-commit", required=True)
    parser.add_argument("--bootstrap-source-bundle", action="store_true",
                        help="Exercise the source-only native bootstrap fallback with frozen bytes.")
    args = parser.parse_args()
    repo, manifest, archive, runtime = (
        path.resolve() for path in (args.repo, args.manifest, args.archive, args.runtime)
    )
    lock = json.loads(manifest.read_bytes())
    original = json.loads(git_blob(repo, "67717d81", "fixtures/ga-1-linux/pins.json"))
    if lock["inputs"] != original["inputs"] or lock["canon"] != original["canon"]:
        raise ValueError("optimized lock changed the frozen source inputs or canon recipe")
    if manifest.name != "pins-optimized.json":
        raise ValueError("the optimized Linux pre-execution lock is required")
    pinned = git_blob(repo, args.pin_commit, "fixtures/ga-1-linux/pins-optimized.json")
    if pinned != manifest.read_bytes():
        raise ValueError("manifest bytes differ from the committed optimized lock")
    subprocess.run(["git", "-C", repo, "merge-base", "--is-ancestor", args.pin_commit,
                    "origin/develop"], check=True)
    subprocess.run(
        ["python3", str(Path(__file__).with_name("check_ga_1_input_freeze.py")),
         "--repo", str(repo), "--manifest", str(manifest), "--archive", str(archive)],
        check=True,
    )
    sources = {
        record["path"]: (git_blob(repo, record["commit"], record["path"]) if "commit" in record
                         else (manifest.parent / record["path"]).read_bytes())
        for record in lock["inputs"]
    }
    journey = json.loads(sources["journey.json"])
    oracle = json.loads(sources["expected-answers.json"])["expected"]
    scope = journey["scope"]
    relators = json.loads(sources[INSTANCES])["relators"]
    participants = {scope["personRef"], scope["organisationRef"]}
    selected = [
        (index, relator) for index, relator in enumerate(relators)
        if participants <= {ref for binding in relator["mediations"]
                            for ref in binding["participantRefs"]}
    ]
    if len(selected) != 2:
        raise ValueError("frozen source does not have the expected two matching relator records")
    started = datetime.now(ZoneInfo("Australia/Melbourne")).isoformat(timespec="seconds")
    utc_started = datetime.fromisoformat(started).astimezone(ZoneInfo("UTC")).strftime("%Y-%m-%dT%H:%M:%SZ")
    if os.uname().sysname != "Linux" or any((part / ".git").exists() for part in runtime.parents):
        raise ValueError("installed evidence must run on Linux outside any source checkout")
    runtime.mkdir(parents=True, exist_ok=False)
    binary, installed = install_archive(repo, archive, runtime)
    if installed["binarySha256"] != lock["linuxArchive"]["binarySha256"]:
        raise ValueError("installed executable differs from the checked archive")
    environment = dict(os.environ, XDG_CONFIG_HOME=str(runtime / "config"),
                       XDG_DATA_HOME=str(runtime / "data"), XDG_CACHE_HOME=str(runtime / "cache"))
    environment["ONTOGRAPH_PROJECT_ROOT"] = str(runtime)

    def cli(*command):
        return run_cli(binary, runtime, environment, *command)
    model = "frozen-model.json"
    (runtime / model).write_bytes(sources[MODEL])
    results = {
        "issue": 3946, "parentIssue": 3898, "recordedAt": started, "timeZone": "AEDT",
        "binaryPin": installed, "sourceBundleFallback": args.bootstrap_source_bundle,
        "fixtureCommit": "67717d8113065eae231ac532a039a89005a2e121",
        "lockSha256": sha256(manifest.read_bytes()), "pinCommit": args.pin_commit,
        "checkerSha256": sha256(Path(__file__).read_bytes()), "inputs": lock["inputs"],
        "canonRecipePin": lock["canon"], "runs": {}, "qualifiedTime": {},
        "sourceComposition": {
            "status": "typed-gap", "code": "embedded-vocabulary-pin-incompatible",
            "requiredStandardCommit": GUFO_COMMIT,
            "embeddedVocabularySha256": sha256(git_blob(repo, installed["sourceCommit"], EMBEDDED_GUFO)),
            "blocked": ["ontouml-composition-project", "POST /ontouml/composition/project",
                        "ontouml-import --composition", "POST /imports/ontouml with composition"],
        },
    }
    with serve(binary, runtime, environment) as connection:
        def api(method, route, body=None, media="application/json"):
            return run_api(connection, runtime, method, route, body, media)
        usage = cli("--help")
        help_text = (usage["body"] if isinstance(usage["body"], str)
                     else json.dumps(usage["body"])) + usage["stderr"]
        cli_run = {"open": cli("init", "cli-workspace"),
                   "help": {"exit": usage["exit"], "digest": sha256(help_text.encode()),
                            "relevantLines": [line for line in help_text.splitlines()
                                              if any(term in line.lower() for term in
                                                     ("answer", "folder", "execution", "ontouml"))]}}
        api_run = {"open": api("POST", "/workspace/open", {
            "workspace": "api-workspace", "initializeMissing": True,
        }), "capabilities": api("GET", "/imports/capabilities"),
            "queryCapabilities": api("GET", "/query/capabilities"),
            "previewCapabilities": api("GET", "/candidate-change-sets/capabilities"),
            "promotionCapabilities": api("GET", "/candidate-promotions/capabilities"),
            "jobs": api("GET", "/jobs?workspace=api-workspace"),
            "events": api("GET", "/events?workspace=api-workspace")}
        build = cli("ontouml-canon-cartridge-build", CANON_BUILD)
        recipe = json.loads((runtime / CANON_BUILD).read_bytes())
        api_build = api("POST", "/canon/ontouml/cartridge/build", recipe)
        build_body = build["body"] if isinstance(build["body"], dict) else {}
        cartridge = build_body.get("cartridge", {})
        built_manifest = cartridge.get("manifest", {})
        expected_pin = dict(cartridgeId=lock["canon"]["cartridgeId"],
                            version=lock["canon"]["version"],
                            contentDigest=lock["canon"]["expectedContentDigest"])
        built_pinned = build["exit"] == 0 and build_body.get("ok") and has_pin(
            built_manifest, expected_pin)
        api_build_matches = api_build["http"] == 200 and api_build["body"] == build_body
        results["canonRecipe"] = {"buildExit": build["exit"], "pinned": bool(built_pinned),
                                  "apiBuildHttp": api_build["http"], "buildParity": api_build_matches,
                                  "diagnostic": build_body.get("diagnostic")}
        if built_pinned:
            package = runtime / "canon-cartridge.json"
            json_file(package, cartridge)
            results["canonRecipe"]["packageSha256"] = sha256(package.read_bytes())
            cli_run["canonInstall"] = cli("cartridge", "install", package.name,
                                           "--registry", "registry.json")
            cli_run["canonActivate"] = cli("cartridge", "activate",
                expected_pin["cartridgeId"] + "@" + expected_pin["version"],
                "--workspace", "cli-workspace", "--work-mode", "ga-1", "--registry",
                "registry.json", "--reason", "M3 frozen GA-1 qualification")
            if api_build_matches:
                api_run["canonManifestInstallReport"] = api("POST", "/cartridges/install", cartridge)
                api_run["canonActivate"] = api(
                    "POST", "/workspaces/api-workspace/cartridge-activations?workMode=ga-1"
                    "&reason=M3-frozen-GA-1-qualification", cartridge,
                )
        results["runs"] = {"cli": cli_run, "api": api_run}
        cli_run["folderAdmission"] = {}
        api_run["folderAdmission"] = {}
        prior = None

        def admit_folder(path):
            nonlocal prior
            if api_run["capabilities"]["http"] != 200:
                return
            status = api("GET", "/workspace/status?workspace=api-workspace")
            canonical = runtime / "api-workspace/data/canonical.json"
            had_graph = canonical.is_file()
            expected = sha256(canonical.read_bytes()).removeprefix("sha256:") if had_graph else "0" * 64
            request = folder_request(path, sources[path], journey, "api-workspace", expected,
                                     api_run["capabilities"]["body"], prior, utc_started)
            req_name = Path(path).stem + "-admission.json"
            json_file(runtime / req_name, request)
            loopback = api("POST", "/imports/folder-admissions", request, FOLDER_MEDIA)
            api_run["folderAdmission"][path] = {"workspace": status, "receipt": loopback,
                                                    "liveGraphDigestAvailable": had_graph}
            cli_run["folderAdmission"][path] = cli("folder-admission", req_name)
            if args.bootstrap_source_bundle:
                artifact_id = "ga-1-" + Path(path).stem
                bundle_name = source_bundle(runtime, journey, utc_started, artifact_id,
                                           [(path, artifact_id, "text/markdown", sources[path])])
                custody = cli("import-source-bundle", "cli-workspace", bundle_name)
                expected = {sha256(sources[path]): path}
                retained = retained_frozen_paths(runtime, "cli-workspace", custody["body"], expected)
                note_report = {"report": custody, "verifiedRetainedArtifacts": retained}
                if path in retained:
                    note_report["lineage"] = cli("source-artifact-lineage",
                                                "cli-workspace/data/canonical.json",
                                                retained[path]["artifactRef"])
                cli_run.setdefault("markdownSourceCustody", {})[path] = note_report
            if loopback["http"] == 200:
                receipts = loopback["body"]
                mappings = receipts.get("sourceMappings", [])
                prior = mappings[0]["sourceRef"] if mappings else None
                api_run["folderAdmission"][path]["readback"] = [
                    api(entry["method"], entry["path"])
                    for entry in receipts.get("readback", {}).get("selectors", [])
                ]

        model_artifacts = {}
        if args.bootstrap_source_bundle:
            bundle = source_bundle(runtime, journey, utc_started, "ga-1-model-and-instances", [
                (MODEL, "ga-1-model", "application/json", sources[MODEL]),
                (INSTANCES, "ga-1-instances", "application/json", sources[INSTANCES]),
            ])
            cli_run["sourceBundleBootstrap"] = cli("import-source-bundle", "cli-workspace", bundle)
            api_run["sourceBundleBootstrap"] = api("POST", "/imports/source-bundle", {
                "workspace": "api-workspace", "bundlePath": bundle,
            })
            for name, row in (("cli", cli_run), ("api", api_run)):
                body = row["sourceBundleBootstrap"]["body"]
                if name == "api" and isinstance(body, dict):
                    body = body.get("import", {})
                expected = {sha256(sources[path]): path for path in (MODEL, INSTANCES)}
                row["frozenBootstrapArtifacts"] = retained_frozen_paths(
                    runtime, name + "-workspace", body, expected)
                model_artifacts[name] = row["frozenBootstrapArtifacts"].get(MODEL, {}).get("artifactRef")

        admit_folder("sources/register-note.md")
        for moment in ("earlier", "later"):
            qualified_time = []
            for index, relator in selected:
                time_request = {**relator["interval"], "at": scope[moment]}
                time_file = f"qualified-time-{moment}-{index}.json"
                (runtime / time_file).write_text(
                    json.dumps(time_request, separators=(",", ":")), encoding="utf-8"
                )
                cli_time = cli("ontouml-qualified-time", time_file)
                api_time = api("POST", "/ontouml/qualified-time/evaluate", time_request)
                normalized_end = datetime.fromisoformat(relator["interval"]["end"]).astimezone(
                    ZoneInfo("UTC")).isoformat().replace("+00:00", "Z")
                exact_parity = (cli_time["exit"] == 0 and api_time["http"] == 200
                                and cli_time["body"] == api_time["body"].get("report"))
                engine_end = None
                if exact_parity:
                    seconds = int(cli_time["body"]["values"][1]["timelineSeconds"])
                    epoch_offset = timedelta(days=366)
                    origin = datetime(1, 1, 1, tzinfo=ZoneInfo("UTC"))
                    engine_end = (origin + timedelta(seconds=seconds) - epoch_offset
                                  ).isoformat().replace("+00:00", "Z")
                qualified_time.append({
                    "sourceRef": relator["id"], "sourceDigest": sha256(sources[INSTANCES]),
                    "sourcePointer": f"/relators/{index}", "sourcePath": INSTANCES,
                    "effectiveEndUtcDerivedFromSource": normalized_end,
                    "effectiveEndUtcFromEngineTimeline": engine_end,
                    "cli": cli_time, "api": api_time,
                    "exactParity": exact_parity, "engineTimeMatchesLexical": engine_end == normalized_end,
                })
            active_refs = sorted(row["sourceRef"] for row in qualified_time
                                 if row["exactParity"] and row["cli"]["body"]["membership"] == "inside")
            expected = [scope["targetAppointmentRef"]]
            if moment == "earlier":
                expected.append("appointment:one")
            results["qualifiedTime"][moment] = {
                "comparisons": qualified_time, "activeAppointmentRefs": active_refs,
                "outcome": "pass" if (all(row["exactParity"] and row["engineTimeMatchesLexical"] for row in qualified_time)
                                     and active_refs == sorted(expected)) else "fail",
            }
        admit_folder("sources/challenge.md")
        cli_import_args = ["ontouml-import", "cli-workspace", model,
                           "--serialization-profile", "ontouml-schema@1.0.2"]
        api_import_input = {"workspace": "api-workspace", "modelPath": model,
                            "serializationProfileRef": "ontouml-schema@1.0.2"}
        if model_artifacts.get("cli"):
            cli_import_args += ["--source-artifact", model_artifacts["cli"]]
        if model_artifacts.get("api"):
            api_import_input["sourceArtifactRef"] = model_artifacts["api"]
        cli_run["import"] = cli(*cli_import_args)
        api_run["import"] = api("POST", "/imports/ontouml", api_import_input)
        cli_import = cli_run["import"]["body"]
        api_import = api_run["import"]["body"]
        if isinstance(cli_import, dict) and isinstance(api_import, dict):
            source_id = cli_import.get("sourceModelIdentity", {})
            results["modelImportComparison"] = {
                "equal": cli_import == api_import.get("import"),
                "submittedSourceBytesSha256": sha256((runtime / model).read_bytes()),
                "engineSemanticSourceDigest": source_id.get("contentDigest"),
                "exactSchemaBytesBound": source_id.get("serializationSchemaDigest")
                                         == sha256(sources[SCHEMA]),
            }
        for name, record in (("cli", cli_run), ("api", api_run)):
            imported = record["import"]["body"]
            if isinstance(imported, dict) and name == "api":
                imported = imported.get("import", {})
            if isinstance(imported, dict) and "importRef" in imported and imported["ok"]:
                if name == "cli":
                    record["importReadback"] = cli("model", "inventory", "--workspace",
                                                  "cli-workspace", "--import-ref", imported["importRef"])
                else:
                    record["importReadback"] = api("POST", "/models/ontouml/inventory", {
                        "workspace": "api-workspace", "importRef": imported["importRef"]
                    })
        cli_run["questionDiscovery"] = cli("brain", "run", "--workspace", "cli-workspace",
                                           "--work-mode", "ga-1")
        api_run["questionDiscovery"] = api("POST", "/workspaces/api-workspace/brain-runs?workMode=ga-1")
        discovery = api_run["questionDiscovery"]["body"]
        if (built_pinned and api_build_matches and isinstance(discovery, dict)
                and any(item["category"] == "brain-missing-active-cartridge"
                        for item in discovery.get("report", {}).get("failures", []))):
            scope_ref = quote(str(runtime / "api-workspace"), safe="")
            api_run["canonAbsoluteActivation"] = api(
                "POST", f"/workspaces/{scope_ref}/cartridge-activations?workMode=ga-1"
                "&reason=M3-frozen-GA-1-qualification", cartridge,
            )
            api_run["questionDiscoveryAfterAbsoluteActivation"] = api(
                "POST", f"/workspaces/{scope_ref}/brain-runs?workMode=ga-1"
            )
        for name, row in (("cli", cli_run), ("api", api_run)):
            canonical = runtime / (name + "-workspace") / "data/canonical.json"
            if canonical.is_file():
                document = json.loads(canonical.read_bytes())
                row["canonicalCountsBeforeReopen"] = {
                    key: len(document.get(key, [])) for key in
                    ("assertions", "evidence", "versions", "changeSets", "proposals", "reviews",
                     "decisions", "promotions")
                }
        cli_run["targetReadback"] = cli("query-id", "cli-workspace/data/canonical.json",
                                        scope["targetAppointmentRef"])
        api_run["targetReadback"] = api("GET", "/objects/" + quote(scope["targetAppointmentRef"], safe=":") +
                                        "?workspace=api-workspace")
        cli_run["reopen"] = cli("status", "cli-workspace")
        api_run["statusBeforeRestart"] = api("GET", "/workspace/status?workspace=api-workspace")
    with serve(binary, runtime, environment) as restarted:
        api_run["reopen"] = run_api(restarted, runtime, "GET", "/workspace/status?workspace=api-workspace")
        imported = api_run["import"]["body"]
        if isinstance(imported, dict) and imported.get("import", {}).get("ok"):
            api_run["importAfterRestart"] = run_api(
                restarted, runtime, "POST", "/models/ontouml/inventory",
                {"workspace": "api-workspace", "importRef": imported["import"]["importRef"]},
            )
            api_run["importSurvivesRestart"] = (
                api_run["importAfterRestart"]["http"] == 200
                and api_run["importAfterRestart"]["body"] == api_run["importReadback"]["body"]
            )
    gaps = (
        "missing-accepted-assertion-and-clarification-evidence",
        "missing-governed-challenge-and-clarification-lineage",
        "missing-validated-appointment-changeset",
        "missing-proposal-bound-validation-results",
        "missing-linkable-review-and-decision",
        "missing-durable-promotion-and-current-version",
    )
    results["blockedStages"] = {
        "answerAdmission": {
            "code": "missing-typed-source-clarification-question-and-active-context",
            "frozenSource": "sources/confirmed-answer.md",
            "sourceSha256": sha256(sources["sources/confirmed-answer.md"]),
        },
        "governedWrite": {"code": "missing-recalculated-and-validated-appointment-candidate"},
        "promotedReopen": {"code": "no-promotion-produced-by-this-run"},
    }
    results["answers"] = [
        {"question": item["question"], "oracle": item,
         "cli": {"actual": None, "status": "unknown", "gap": gap},
         "api": {"actual": None, "status": "unknown", "gap": gap},
         "oracleMatch": False}
        for item, gap in zip(oracle, gaps, strict=True)
    ]
    results["sharedExecution"] = {
        "outcome": "typed-gap",
        "code": "installed-shared-execution-interface-absent",
        "detail": "The separately scoped composed proof uses a research fixture driver and local SQLite. "
                  "Native job and event readback has a different contract from the composed submission, retry and retained-output lineage.",
        "scopedNativeParity": {
            key: result["outcome"] for key, result in results["qualifiedTime"].items()
        },
    }
    results["outcome"] = "fail"
    json_file(args.output, results)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
