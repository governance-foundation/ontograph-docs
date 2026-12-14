#!/usr/bin/env python3
"""Check the installed Linux product promise and canonical refusal boundaries."""

import argparse
from datetime import datetime
import io
import json
import os
from pathlib import Path
import re
import shutil
import sys
import subprocess
from urllib.parse import quote
from zoneinfo import ZoneInfo

from check_m2_active_cartridge_query import snapshot
from check_m2_cartridge_lifecycle import CANON_BUILD, digest, file_digest, git, install_archive, unpack, write_json
from check_m2_cross_cartridge_query import require, serve


PIN_PATH = "fixtures/ga-1-linux/pins-optimized.json"
PARITY = "fixtures/acceptance/installed-canon-cli-api-parity-suite-v1.json"
VALIDATION = "fixtures/acceptance/ontouml-installed-active-canon-review-v1.json"
PROJECTION = "fixtures/acceptance/ontouml-gufo-batch-039-installed-projection-v1.json"
PROJECTION_SOURCE = "rust/ontograph-core/src/ontouml_gufo_projection.rs"
GUFO_COMMIT = "f4122544133544eb4c6c467ba316302ab20b754a"
GUFO_DIGEST = "sha256:0eb67c085a9ebf3bd559b1f19ca32cc9be1f4fd2d7f604eb7dfd92843f8dcc66"
WORKSPACE = "cli-work"
API_WORKSPACE = "api-work"
PACKAGE_PREFIX = Path("ontouml-canon-first-run")
REGISTRY = "canon-registry.json"
WORKSPACE_FIXTURE = "fixtures/installed-binary-acceptance/workspace/headless-brain-workspace-canonical.json"
SOURCE_ARTIFACT = "artifact:ga-5:source-model"
MODEL_PATHS = (
    "fixtures/ontouml-canon-model-validation",
    "fixtures/ontouml-canon-validation",
    "fixtures/ontouml-gufo-projection",
    "fixtures/installed-binary-acceptance/workspace",
)
ITEMS = {
    1: "Install and verify the packaged product",
    2: "Create or reopen a durable workspace",
    3: "Validate, install, activate, version and inspect official OntoUML canon",
    4: "Inspect canon concepts, authority, scope, constraints, patterns and limits",
    5: "Import an OntoUML model as a source-local artifact",
    6: "Validate a model using adopted canon rules",
    7: "Query and explain results with lineage",
    8: "See gaps, unsupported or ambiguous constructs and caveats",
    9: "Receive non-assertive suggestions or review questions",
    10: "Transform or export supported artifacts with explicit loss and limits",
    11: "Use equivalent versioned CLI and loopback API operations",
    12: "Reproduce a bounded result with the exact product, canon and coverage versions",
}


def load_json(path):
    return json.loads(path.read_bytes())


def pointer(document, path):
    for token in path.split("/")[1:]:
        token = token.replace("~1", "/").replace("~0", "~")
        document = document[int(token)] if isinstance(document, list) else document[token]
    return document


def canonical_file(runtime, workspace):
    return runtime / workspace / "data/canonical.json"


def current_state(runtime, workspace):
    graph = canonical_file(runtime, workspace)
    return file_digest(graph) if graph.is_file() else None


def diagnostic(value):
    if isinstance(value, dict):
        return value.get("error", value)
    return value


class Proof:
    def __init__(self, binary, binary_receipt, runtime, connection, records, env):
        self.binary = binary
        self.binary_receipt = binary_receipt
        self.runtime = runtime
        self.connection = connection
        self.records = records
        self.env = env
        self.operations = []
        self.items = {}
        self.controls = {}
        self.parity = {}

    def cli(self, name, *args, expected=0, structured=True):
        args = tuple(os.fspath(arg) for arg in args)
        process = subprocess.run([str(self.binary), *args], cwd=self.runtime,
                                 env=self.env, capture_output=True, timeout=80, check=False)
        stdout = f"{name}.cli.stdout"
        stderr = f"{name}.cli.stderr"
        (self.records / stdout).write_bytes(process.stdout)
        (self.records / stderr).write_bytes(process.stderr)
        self.operations.append({"name": name, "surface": "CLI", "args": args,
                                "exitCode": process.returncode, "stdout": stdout, "stderr": stderr})
        require(process.returncode == expected, f"{name}: CLI exit {process.returncode} expected {expected}")
        if not structured:
            return (process.stdout or process.stderr).decode()
        return json.loads(process.stdout if process.stdout.strip() else process.stderr)

    def api(self, name, method, path, payload=None, expected=200):
        body = None
        request = None
        if payload is not None:
            request = f"{name}.api.request.json"
            write_json(self.records / request, payload)
            body = (self.records / request).read_bytes()
        self.connection.request(method, path, body=body, headers={"Content-Type": "application/json"})
        response = self.connection.getresponse()
        raw = response.read()
        out = f"{name}.api.response.json"
        (self.records / out).write_bytes(raw)
        self.operations.append({"name": name, "surface": "loopback API", "method": method,
                                "path": path, "status": response.status, "request": request, "output": out})
        require(response.status == expected, f"{name}: HTTP {response.status} expected {expected}")
        return json.loads(raw)

    def compare(self, name, cli, api):
        match = cli == api
        self.parity[name] = {"identical": match,
                             "cliDigest": digest(json.dumps(cli, sort_keys=True).encode()),
                             "apiDigest": digest(json.dumps(api, sort_keys=True).encode())}
        require(match, f"{name}: semantic CLI/API payloads differ")

    def record(self, item, check):
        try:
            result = check()
            self.items[item] = {"name": ITEMS[item], "status": "pass", **result}
        except (RuntimeError, ValueError, KeyError, IndexError, TypeError, OSError) as error:
            self.items[item] = {"name": ITEMS[item], "status": "fail", "reason": str(error)}

    def control(self, name, check):
        try:
            self.controls[name] = {"status": "pass", **check()}
        except (RuntimeError, ValueError, KeyError, IndexError, TypeError, OSError) as error:
            self.controls[name] = {"status": "fail", "reason": str(error)}

    def workspace(self, name):
        return self.runtime / name

    def fixture(self, entry):
        file = self.runtime / entry["path"]
        require(file_digest(file) == entry["sha256"], f"digest mismatch for {entry['path']}")
        return file


def workspace_setup(proof):
    proof.cli("workspace-cli-init", "--json", "init", WORKSPACE)
    opened = proof.api("workspace-api-init", "POST", "/workspace/open",
                       {"workspace": API_WORKSPACE, "initializeMissing": True})
    require(opened["workspace"]["initialized"], "API did not initialize its workspace")
    for name in (WORKSPACE, API_WORKSPACE):
        manifest = proof.workspace(name) / "ontograph-workspace.json"
        require(manifest.is_file(), f"{name}: no durable workspace manifest")
        health = proof.cli(f"{name}-health", "--json", "workspace-health", name)
        require(health["manifest"]["exists"], f"{name}: CLI could not reopen the workspace manifest")
        report = proof.api(f"{name}-reopen", "POST", "/workspace/open", {"workspace": name})
        require(report["workspace"]["alreadyOpen"] and not report["workspace"]["initialized"],
                f"{name}: API reopen reinitialized a workspace")
    return {"workspaces": [WORKSPACE, API_WORKSPACE]}


def identity(proof, manifest):
    cli = proof.cli("binary-version", "--version", structured=False)
    health = proof.api("health", "GET", "/health")
    require(health["status"] == "healthy" and cli.strip() == f"ontograph {health['version']}",
            "installed transport version strings disagree")
    return {"packageVersion": manifest["version"], "runtimeVersion": health["version"]}


def canonical_lifecycle(proof, pin):
    canon = pin["canon"]
    expected = {"cartridgeId": canon["cartridgeId"], "version": canon["version"],
                "contentDigest": canon["expectedContentDigest"]}
    recipe = CANON_BUILD.removeprefix("install/")
    cli_build = proof.cli("canon-build", "--json", "ontouml-canon-cartridge-build", recipe)
    api_build = proof.api("canon-build", "POST", "/canon/ontouml/cartridge/build",
                          load_json(proof.runtime / recipe))
    package = cli_build["cartridge"]
    proof.compare("official-canon-built-package", package, api_build["cartridge"])
    require(all(package["manifest"][key] == value for key, value in expected.items()),
            "official canon build pin mismatch")
    path = proof.runtime / "official-canon.json"
    write_json(path, package)
    cli_validate = proof.cli("canon-validate", "--json", "cartridge", "validate", path.name)["report"]
    api_validate = proof.api("canon-validate", "POST", "/cartridges/validate", package)["report"]
    proof.compare("official-canon-validate", cli_validate, api_validate)

    cli_install = proof.cli("canon-install", "--json", "cartridge", "install", path.name,
                            "--registry", REGISTRY)["report"]
    registry_path = proof.workspace(API_WORKSPACE) / "metadata/cartridge-registry.json"
    before_api_install = registry_path.exists()
    api_install = proof.api("canon-install", "POST", "/cartridges/install", package)["report"]
    require(cli_install["status"] == api_install["status"] == "installed",
            "standalone install was refused")
    require(all(cli_install["registryRecord"][key] == api_install["registryRecord"][key] == value
                for key, value in expected.items()), "standalone install reported different pins")
    require((proof.runtime / REGISTRY).is_file(), "standalone CLI installation did not store a registry")
    api_install_persisted = registry_path.exists() and not before_api_install
    shown = proof.cli("canon-show", "--json", "cartridge", "show",
                      f"{canon['cartridgeId']}@{canon['version']}", "--registry", REGISTRY)["report"]
    require(all(shown["registryRecord"][key] == value for key, value in expected.items()),
            "standalone CLI inspection could not reopen the installed pin")
    api_registry_fixture = {**package, "registry": {
        **package.get("registry", {}), "installed": [api_install["registryRecord"]],
    }}
    registry_fixture_path = proof.runtime / "canon-registry-inspection.json"
    write_json(registry_fixture_path, api_registry_fixture)
    shown = proof.api("canon-show", "GET", f"/cartridges/{quote(canon['cartridgeId'], safe='')}"
                     f"/{canon['version']}?fixture={registry_fixture_path.name}")["report"]
    require(all(shown["registryRecord"][key] == value for key, value in expected.items()),
            "API fixture registry inspection could not show the installed pin")
    before = {name: current_state(proof.runtime, name) for name in (WORKSPACE, API_WORKSPACE)}
    exact = f"{canon['cartridgeId']}@{canon['version']}#{canon['expectedContentDigest']}"
    cli_activation = proof.cli(
        "canon-activate", "--json", "cartridge", "activate", exact, "--workspace", WORKSPACE,
        "--registry", REGISTRY, "--reason", "Explicit installed GA acceptance",
    )["report"]
    api_activation = proof.api(
        "canon-activate", "POST",
        f"/workspaces/{API_WORKSPACE}/cartridge-activations?reason=GA-acceptance",
        package,
    )["report"]
    for name, activation in ((WORKSPACE, cli_activation), (API_WORKSPACE, api_activation)):
        require(activation["status"] == "activated", f"{name}: official activation refused")
        require(all(activation["activationRecord"][key] == value for key, value in expected.items()),
                f"{name}: activation selected the wrong pin")
        registry = proof.workspace(name) / "metadata/cartridge-registry.json"
        require(registry.is_file() and expected["contentDigest"] in registry.read_text(),
                f"{name}: reopened registry does not retain exact pin")
    require(before == {name: current_state(proof.runtime, name) for name in (WORKSPACE, API_WORKSPACE)},
            "cartridge activation altered canonical state")
    return {"canon": expected, "apiStandaloneInstallPersisted": api_install_persisted,
            **({} if api_install_persisted else {
                "status": "typed-gap", "code": "API_STANDALONE_INSTALL_IS_RECEIPT_ONLY",
                "reason": "Explicit API activation persists the canon pin; the standalone install returns a receipt.",
            })}


def canon_cases(proof, suite, operations):
    matched = []
    for case in suite["cases"]:
        name = case["caseRef"]
        if case["operation"] not in operations:
            continue
        cli = proof.cli(name, *case["cli"]["arguments"], expected=case["cli"]["expectedExitCode"])
        api = proof.api(name, case["api"]["method"], case["api"]["path"],
                        expected=case["api"]["expectedStatusCode"])
        proof.compare(name, cli, api)
        for expectation in case["expectedJsonPointers"]:
            path = expectation["pointer"]
            require(pointer(cli, path) == expectation["value"], f"{name}: {path} changed")
        if "ambiguousAlternativeContract" in case:
            for ref in case["ambiguousAlternativeContract"]["alternativeReviewRefs"]:
                require(ref in json.dumps(cli), f"{name}: missing {ref}")
        matched.append(name)
    return {"matchingCases": matched}


def explain_canon(proof, frozen):
    canon_id = "CAN-SB189-008"
    version = frozen["canon"]["version"]
    cli = proof.cli("canon-explain", "--json", "canon", "explain", canon_id, "--version", version)
    api = proof.api("canon-explain", "GET", f"/canon/records/{canon_id}/explanation?version={version}")
    proof.compare("canon-explain", cli, api)
    require(cli["found"] and cli["versionMatched"] and cli["explanation"]["id"] == canon_id,
            "canon explanation did not resolve the exact record and version")
    slices = cli["explanation"]["slices"]
    for field in ("definition", "constraints", "examples", "limitations", "sourceAuthorityRefs",
                  "sourceVersionRefs", "publicationDigest", "productContractDigest"):
        require(any(row[field] for row in slices), f"canon explanation lacks {field}")
    require(not cli["boundary"]["createsPromotion"], "canon explanation authorized promotion")
    return {"canonId": canon_id, "catalogueDigest": cli["boundary"]["catalogueDigest"],
            "publicationPins": sorted({(row["publicationVersion"], row["publicationDigest"]) for row in slices})}


def model_import(proof, contract, inputs):
    relative = contract["fixtures"]["importModel"]["path"]
    observed = {}
    for name in (WORKSPACE, API_WORKSPACE):
        before = current_state(proof.runtime, name)
        if name == WORKSPACE:
            report = proof.cli("source-local-import", "--json", "ontouml-import", name, relative,
                               "--serialization-profile", contract["sourceSchema"]["profileRef"],
                               "--source-artifact", SOURCE_ARTIFACT)
        else:
            report = proof.api("source-local-import", "POST", "/imports/ontouml",
                               {"workspace": name, "modelPath": relative,
                                "serializationProfileRef": contract["sourceSchema"]["profileRef"],
                                "sourceArtifactRef": SOURCE_ARTIFACT})
        report = report.get("import", report)
        require(current_state(proof.runtime, name) == before, f"{name}: model import changed canonical state")
        require(report["sourceArtifactRef"] == SOURCE_ARTIFACT, f"{name}: source provenance missing")
        require(report["boundary"]["importedCandidatesAreStaged"], f"{name}: import did not stage candidates")
        observed[name] = {key: report[key] for key in (
            "importRef", "sourceModelIdentity", "sourceArtifactRef", "sourceLocalElements", "boundary",
        )}
    proof.compare("source-local-import-materialization", observed[WORKSPACE], observed[API_WORKSPACE])
    inputs["importRef"] = observed[WORKSPACE]["importRef"]
    return {"importRef": inputs["importRef"], "canonicalUnchanged": True}


def direct_validation(proof, contract, keys):
    outcomes = {}
    for key in keys:
        fixture = contract["fixtures"][key]
        name = f"validation-direct-{key}"
        cli = proof.cli(name, "--json", "model", "validate", fixture["path"], "--mode", "local-report")
        api = proof.api(name, "POST", "/models/ontouml/validate",
                        {"package": load_json(proof.fixture(fixture)), "mode": "local-report"})
        proof.compare(name, cli, api)
        report = cli["report"]
        require(report["status"] == fixture["expectedStatus"], f"{name}: status changed")
        require(len(report["results"]) == fixture["expectedResultCount"], f"{name}: count changed")
        outcomes[key] = {"status": report["status"], "resultCount": len(report["results"])}
    return outcomes


def persisted_validation(proof, contract, inputs):
    require("importRef" in inputs, "source import prerequisite unmet")
    import_ref = inputs["importRef"]
    plan = proof.cli("model-plan", "--json", "model", "plan", "--workspace", WORKSPACE,
                     "--import-ref", import_ref)
    api_plan = proof.api("model-plan", "POST", "/models/ontouml/plan",
                         {"workspace": WORKSPACE, "importRef": import_ref})
    proof.compare("model-plan", plan, api_plan)
    plan_ref = plan["report"]["planRef"]
    cli = proof.cli("model-plan-validation", "--json", "model", "validate", "--workspace", WORKSPACE,
                    "--plan-ref", plan_ref, "--mode", "local-report")
    api = proof.api("model-plan-validation", "POST", "/models/ontouml/validate",
                    {"workspace": WORKSPACE, "planRef": plan_ref, "mode": "local-report"})
    proof.compare("model-plan-validation", cli, api)
    executed = sum(entry["executed"] for entry in cli["entries"])
    require(executed == contract["persistedJourney"]["expectedExecutedCount"],
            "unexpected executed assessment-plan count")
    require(len(cli["entries"]) - executed == contract["persistedJourney"]["expectedUnexecutedCount"],
            "unexpected unexecuted assessment-plan count")
    unexecuted_refs = [ref for entry in cli["entries"] if not entry["executed"]
                       for ref in entry["resultRefs"]]
    require(bool(unexecuted_refs), "assessment produced no traceable unexecuted results")
    inputs["resultRef"] = cli["resultRecord"]["resultRef"]
    inputs["unexecutedResultRef"] = unexecuted_refs[0]
    return {"executed": executed, "unexecuted": len(cli["entries"]) - executed}


def result_view(proof, inputs, view):
    require("resultRef" in inputs, "persisted assessment prerequisite unmet")
    result = inputs["resultRef"]
    name = f"model-result-{view}"
    before = current_state(proof.runtime, WORKSPACE)
    cli = proof.cli(name, "--json", "model", view, "--workspace", WORKSPACE, "--result-ref", result)
    api = proof.api(name, "POST", f"/models/ontouml/{view}", {"workspace": WORKSPACE, "resultRef": result})
    proof.compare(name, cli, api)
    require(cli["status"] == "current" and cli["resultRecord"]["resultRef"] == result, f"{name}: state changed")
    require(before == current_state(proof.runtime, WORKSPACE), f"{name}: altered canonical state")
    return cli


def lineage(proof, inputs, frozen):
    require("importRef" in inputs, "source import prerequisite unmet")
    reference = inputs["importRef"]
    cli = proof.cli("source-inventory", "--json", "model", "inventory", "--workspace", WORKSPACE,
                    "--import-ref", reference, "--source-type", "Class", "--source-id", "class:employee")
    api = proof.api("source-inventory", "POST", "/models/ontouml/inventory",
                    {"workspace": WORKSPACE, "importRef": reference,
                     "sourceType": "Class", "sourceId": "class:employee"})
    proof.compare("source-inventory", cli, api)
    require(any(family["records"] for family in cli["families"]), "model element is absent from inventory")
    queried = result_view(proof, inputs, "validate")
    explained = result_view(proof, inputs, "explain")
    text = json.dumps(explained)
    require(inputs["importRef"] in text and "sha256:" in text, "model explanation lacks source lineage")
    require(queried["resultRecord"] == explained["resultRecord"], "explanation changed the assessed result")
    return {"resultRef": inputs["resultRef"], **explain_canon(proof, frozen)}


def unsupported_owl(proof):
    workspace = "owl-import-work"
    proof.cli("owl-workspace-init", "--json", "init", workspace, WORKSPACE_FIXTURE)
    before = current_state(proof.runtime, workspace)
    require(before is not None, "OWL import control has no canonical graph baseline")
    unsupported_ref = "https://example.test/ga-5/unsupported-literal"
    declaration = f'  <owl:DatatypeProperty rdf:about="{unsupported_ref}"/>'
    xml = """<?xml version="1.0"?>
<rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#"
         xmlns:rdfs="http://www.w3.org/2000/01/rdf-schema#"
         xmlns:owl="http://www.w3.org/2002/07/owl#">
  <owl:Ontology rdf:about="https://example.test/ga-5/NAME"/>
  <owl:Class rdf:about="https://example.test/ga-5/Control"><rdfs:label>Control</rdfs:label></owl:Class>
EXTRA
</rdf:RDF>
"""
    for name, extra in (("supported", ""), ("unsupported", declaration)):
        operation = f"owl-{name}"
        source = proof.runtime / f"{operation}.owl"
        source.write_text(xml.replace("NAME", name).replace("EXTRA", extra), encoding="utf-8")
        (proof.records / source.name).write_bytes(source.read_bytes())
        bridge = proof.runtime / f"{operation}.bridge.json"
        cli = proof.cli(operation, "owl-import", source.name, bridge.name, structured=False)
        (proof.records / bridge.name).write_bytes(bridge.read_bytes())
        report = proof.api(operation, "POST", "/imports/owl", {
            "workspace": workspace, "sourcePath": source.name, "sourceArtifactRef": f"artifact:ga-5:{operation}",
            "options": {"mode": "staged"},
        })["import"]
        warnings = [warning for warning in report["warnings"]
                    if warning["code"] == "unsupported-owl-construct-not-retained"]
        require(bool(warnings) == bool(extra) and all(warning["blocksPromotion"] for warning in warnings),
                f"{operation}: unsupported warning or promotion block mismatch")
        require(report["stagedCandidates"] and report["boundary"]["importDoesNotPromoteCanonicalAssertions"],
                f"{operation}: staged source/promotion boundary missing")
        require(report["boundary"]["unsupportedOwlConstructsRetainedInImportRecord"] is False,
                f"{operation}: import falsely claims retention")
        require(current_state(proof.runtime, workspace) == before, f"{operation}: OWL import altered canonical state")
        import_record = proof.workspace(workspace) / report["importRecordPath"]
        source.rename(proof.runtime / f"{operation}.retired")
        require(not source.exists(), f"{operation}: source path still available")
        persisted = load_json(import_record)
        require(persisted["report"] == report, f"{operation}: readback changed after moving the source")
        (proof.records / f"{operation}.import-record.json").write_bytes(import_record.read_bytes())
        if extra:
            require(unsupported_ref not in import_record.read_text() and unsupported_ref not in bridge.read_text(),
                    "unsupported OWL construct escaped into one of the outputs")
            require(any(loss["lossKind"] == "unsupported-owl-construct" and not loss["accepted"]
                        for loss in report["lossReports"]), "OWL API loss was omitted or marked accepted")
            require("unsupported-owl-construct-not-retained" not in cli + bridge.read_text(),
                    "CLI now emits an explicit warning, revise the parity assessment")
    return {
        "status": "typed-gap", "code": "CLI_OWL_BRIDGE_OMISSION_UNREPORTED",
        "reason": "The OWL import API reports unsupported content as unretained. The CLI bridge omits it silently.",
        "owlApiCases": 2, "owlCanonicalUnchanged": True, "owlApiPersistedReadback": True,
    }


def gap_view(proof, contract, inputs):
    report = result_view(proof, inputs, "gaps")
    saved = json.dumps(report["review"])
    require("unsupported" in saved and "review-needed" in saved, "gap view lacks unsupported or review-needed state")
    direct = direct_validation(proof, contract, ("ambiguous",))
    return {"direct": direct, "resultRef": inputs["resultRef"], **unsupported_owl(proof)}


def suggest(proof, suite, inputs):
    before = current_state(proof.runtime, WORKSPACE)
    matches = canon_cases(proof, suite, {"guidance"})
    report = result_view(proof, inputs, "suggest")
    actions = report["review"]["candidateActions"]
    require(all(not action["selected"] and not action["mutationAuthorized"] for action in actions),
            "suggestions were selected or authorized")
    require(before == current_state(proof.runtime, WORKSPACE), "suggestions altered canonical state")
    return {**matches, "candidates": len(actions)}


def projection(proof, contract, repo):
    source = git(repo, "show", f"{proof.binary_receipt['sourceCommit']}:{PROJECTION_SOURCE}")
    embedded = re.search(rb'GUFO_DIGEST: &str =\s*"(sha256:[0-9a-f]{64})"', source)
    require(embedded is not None, "could not verify the native projection vocabulary binding")
    observed = embedded.group(1).decode()
    if observed != GUFO_DIGEST:
        return {
            "status": "typed-gap", "code": "PROJECTION_GUFO_PIN_MISMATCH",
            "requiredUpstreamCommit": GUFO_COMMIT, "requiredOntologySha256": GUFO_DIGEST,
            "embeddedOntologySha256": observed, "projectionSourceSha256": digest(source),
            "reason": "The native projection is bound to another ontology digest. Execution was withheld.",
        }
    output_digest = None
    for key in ("positive", "ambiguousPhaseMixinBasis", "categorySortalityMismatch"):
        path = proof.fixture(contract["fixtures"][key])
        target = f"{key}.ttl"
        cli = proof.cli(key, "--json", "ontouml-gufo-projection", path.relative_to(proof.runtime),
                        "--output", target, "--base-iri", contract["baseIri"], "--profile", contract["profileRef"])
        status = 422 if key == "categorySortalityMismatch" else 200
        api = proof.api(key, "POST", "/projections/ontouml/gufo",
                        {"sourceDocument": path.read_text(), "baseIri": contract["baseIri"],
                         "profileRef": contract["profileRef"]}, expected=status)
        proof.compare(f"projection-{key}", cli, api)
        target_path = proof.runtime / target
        if key == "positive":
            require(cli["status"] == "projected-without-loss", "qualified projection did not succeed")
            output_digest = file_digest(target_path)
            require(output_digest == contract["positiveOutputDigest"] == cli["manifest"]["outputDigest"],
                    "projection output digest changed")
            shutil.copyfile(target_path, proof.records / target)
        else:
            expected = "review-needed" if key == "ambiguousPhaseMixinBasis" else "blocked"
            require(cli["status"] == expected and cli["output"] is None and not target_path.exists(),
                    "unsupported projection emitted an artifact")
            require(bool(cli["manifest"]["lossReports"]), "withheld projection has no typed loss")
    return {"turtleSha256": output_digest, "withheldCases": 2}


def reproducibility(proof, suite, frozen):
    result = None
    case = next(row for row in suite["cases"] if row["operation"] == "coverage")
    for run in ("repeat-first", "repeat-second"):
        cli = proof.cli(run, *case["cli"]["arguments"])
        api = proof.api(run, "GET", case["api"]["path"])
        proof.compare(run, cli, api)
        if result is not None:
            proof.compare("replayed-coverage", result, cli)
        result = cli
    require(result["filters"]["version"] == frozen["canon"]["version"], "coverage version pin changed")
    source = explain_canon(proof, frozen)
    return {"product": proof.binary_receipt, "coverageDigest": proof.parity["replayed-coverage"]["cliDigest"],
            "canon": frozen["canon"], **source}


def refused_import_transition(proof, name, subcommand, body, expected_message,
                              *, workspace="controls-work", validation_error=False):
    source = proof.runtime / f"{name}.json"
    write_json(source, body)
    before = snapshot(proof.workspace(workspace))
    cli = proof.cli(name, "--diagnostic-format=json", "model", subcommand, source.name,
                    "--workspace", workspace, expected=66 if validation_error else 67)
    endpoint = {"propose": "/models/ontouml/proposals", "promote": "/models/ontouml/promotions"}[subcommand]
    api = proof.api(name, "POST", endpoint, {"workspace": workspace, "request": body},
                    expected=422 if validation_error else 404)
    for surface, result in (("CLI", cli), ("API", api)):
        require(expected_message in json.dumps(diagnostic(result)), f"{name}: wrong {surface} refusal")
    after = snapshot(proof.workspace(workspace))
    require(before == after, f"{name}: refused request changed durable state")
    return {"surfaces": ["CLI", "loopback API"], "workspaceUnchanged": True, "state": before}


def missing_promotion_target(proof):
    actor = "actor:ga-2:steward"
    base = "version:ga-2:v1"
    package = "package:ga-2"
    authority = "authority:ga-2:local"
    return refused_import_transition(proof, "missing-promotion-target", "promote", {
        "schemaVersion": "ontograph.ontouml-canon.import-proposal-transition-request.v1",
        "proposalRef": "ontouml-import-proposal:ga-2-absent",
        "expectedBaseVersionRef": base,
        "newVersionRef": "version:ga-2:v2",
        "baseVersionEvidenceRefs": ["evidence:ga-2:base"],
        "review": {"reviewerRef": "actor:ga-2:review", "outcome": "approve",
                   "rationale": "Control for an absent promotion target.", "evidenceRefs": ["evidence:ga-2:review"]},
        "decision": {"decidedBy": actor, "outcome": "approve",
                     "rationale": "Control for an absent target.", "authorityRef": authority},
        "authority": {"authorityRef": authority, "actorRef": actor, "packageRefs": [package],
                      "versionRefs": [base], "evidenceRefs": ["evidence:ga-2:authority"],
                      "active": True, "sufficient": True, "conflictCleared": True},
    }, "persisted OntoUML import proposal does not exist")


def unvalidated_proposal(proof, inputs):
    require("resultRef" in inputs and "unexecutedResultRef" in inputs,
            "the real unexecuted assessment result is unavailable")
    return refused_import_transition(proof, "proposal-without-validation", "propose", {
        "schemaVersion": "ontograph.ontouml-canon.import-review-proposal-request.v1",
        "resultRef": inputs["resultRef"],
        "targetPackageRef": "package:ga-2",
        "baseVersionRef": "version:ga-2:v1",
        "actorRef": "actor:ga-2:steward",
        "contextRef": "context:ga-2:negative",
        "rationale": "Attempt to enter the promotion chain using an unexecuted assessment.",
        "acceptedLossRefs": [],
        "selections": [{
            "validationResultRef": inputs["unexecutedResultRef"],
            "targetPackageRef": "package:ga-2",
            "changeKind": "add", "proposedObjectRef": "canonical:ga-2:negative",
            "addressedSemanticGapRefs": [], "proposedPayload": {"name": "negative control"},
        }],
    }, "is not an executed satisfied finding", workspace=WORKSPACE, validation_error=True)


def direct_unvalidated_api_control(proof):
    workspace = "unvalidated-api"
    proof.cli("unvalidated-api-init", "--json", "init", workspace, WORKSPACE_FIXTURE)
    initial = current_state(proof.runtime, workspace)
    require(initial is not None, "unvalidated control has no canonical baseline")
    proposal = "proposal:ga-2-unvalidated"
    body = {
        "workspace": workspace,
        "proposal": {
            "id": proposal, "targetPackageRef": "package:compliance-demo",
            "baseVersionRef": "version:compliance-demo-v1",
            "schemaChange": {"operation": "addProperty", "targetType": "Assertion",
                             "property": "gaControlCriticality", "valueType": "String"},
            "rationale": "Create an unvalidated schema change as an explicit negative control.",
            "scopeRefs": ["package:compliance-demo"], "evidenceRefs": ["evidence:extract-001"],
        },
        "governance": {"actorRef": "actor:max", "contextRefs": ["proposal:control-support-001"],
                       "createdAt": "2026-12-15T00:00:00+11:00"},
    }
    proof.api("unvalidated-schema-proposal", "POST", "/schema/proposals", body)
    before = snapshot(proof.workspace(workspace))
    route = f"/schema/proposals/{proposal}/promote?workspace={workspace}"
    refusal = proof.api("unvalidated-schema-promotion", "POST", route, {"actorRef": "actor:max"}, expected=400)
    require("no validation result" in json.dumps(diagnostic(refusal)), "promotion refused for the wrong reason")
    require(before == snapshot(proof.workspace(workspace)), "unvalidated promotion wrote workspace files")
    return {"surfaces": ["loopback API"], "workspaceUnchanged": True, "stateAfterProposal": before}


def active_controls(repo, archive, output, proof):
    require(file_digest(archive) == proof.binary_receipt["archiveSha256"],
            "active controls received an archive with a substituted digest")
    result = subprocess.run([sys.executable,
                             str(Path(__file__).with_name("check_m2_active_cartridge_query.py")),
                             "--repo", str(repo), "--archive", str(archive), "--output", str(output)],
                            capture_output=True, check=False, timeout=180)
    (proof.records / "active-control-runner.stdout").write_bytes(result.stdout)
    (proof.records / "active-control-runner.stderr").write_bytes(result.stderr)
    if result.returncode != 0:
        for name in ("substituted-pins", "missing-active-dependency", "rejected-link-traversal", "unsafe-accepted-link"):
            proof.controls[name] = {"status": "fail", "reason": "Installed active-control runner failed. See raw outputs."}
        return
    receipt = load_json(output / "receipt.json")
    require(receipt["binary"] == proof.binary_receipt and receipt["workspaceUnchanged"],
            "active controls have an inconsistent binary or workspace receipt")
    expected = {
        "substituted-pins": ("bad-pin",),
        "missing-active-dependency": ("missing-dependency",),
        "rejected-link-traversal": ("bridge", "bridge-opt-in", "d16-source", "d16-bridge"),
        "unsafe-accepted-link": ("declared", "declared-opt-in", "bridge", "bridge-opt-in"),
    }
    destination = proof.records / "active"
    destination.mkdir()
    for prefix in sorted({case for cases in expected.values() for case in cases}):
        for source in sorted((output / "operations").glob(f"{prefix}.*")):
            shutil.copy2(source, destination / source.name)
    shutil.copy2(output / "receipt.json", destination / "receipt.json")
    for name, cases in expected.items():
        require(set(cases).issubset(receipt["matchingSurfaces"]), f"{name}: receipt lacks its controls")
        proof.controls[name] = {"status": "pass", "cases": cases, "surfaces": ["CLI", "loopback API"],
                                "workspaceUnchanged": True}


def parity_coverage(proof):
    require(proof.parity and all(result["identical"] for result in proof.parity.values()),
            "observed versioned comparisons have divergent payloads")
    return {
        "status": "typed-gap", "code": "API_STANDALONE_LIFECYCLE_PARITY_PARTIAL",
        "reason": "The API does not persist standalone cartridge installation and inspection needs an explicit fixture registry.",
        "identicalComparisons": len(proof.parity),
    }


def verify_pin(repo, archive, output, pin_commit):
    require(len(pin_commit) == 40 and pin_commit == git(repo, "rev-parse", f"{pin_commit}^{{commit}}").decode().strip(),
            "use the exact optimized pin commit object ID")
    git(repo, "merge-base", "--is-ancestor", pin_commit, "origin/develop")
    pin_bytes = git(repo, "show", f"{pin_commit}:{PIN_PATH}")
    frozen = json.loads(pin_bytes)
    require(frozen["schemaVersion"] == "ontograph.ga-1.input-freeze.v1", "unexpected lock schema")
    archive_lock = frozen["linuxArchive"]
    require(archive.name == archive_lock["filename"] and file_digest(archive) == archive_lock["archiveSha256"],
            "archive differs from committed optimized pin")
    binary, observed = install_archive(repo, archive, output)
    require(all(archive_lock[key] == value for key, value in observed.items()), "extracted product lock mismatch")
    require(file_digest(output / CANON_BUILD) == archive_lock["canonBuildInputSha256"],
            "contained canon recipe differs from committed optimized pin")
    return binary, observed, frozen, digest(pin_bytes)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", type=Path, required=True)
    parser.add_argument("--archive", type=Path, required=True)
    parser.add_argument("--pin-commit", required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    output, repo, archive = args.output.resolve(), args.repo.resolve(), args.archive.resolve()
    require(not any((parent / ".git").exists() for parent in output.parents),
            "use an output directory outside the source checkout")
    output.mkdir(parents=True)
    binary, observed, frozen, pin_digest = verify_pin(repo, archive, output, args.pin_commit)
    observed_at = datetime.now(ZoneInfo("Australia/Melbourne")).isoformat(timespec="seconds")
    runtime = output / "runtime"
    records = output / "evidence"
    runtime.mkdir()
    records.mkdir()
    baseline = git(repo, "archive", observed["sourceCommit"], PARITY, VALIDATION, PROJECTION, *MODEL_PATHS)
    unpack(io.BytesIO(baseline), runtime)
    suite, validation, transformation = (load_json(runtime / name) for name in (PARITY, VALIDATION, PROJECTION))
    fixture_names = set()
    for entry in [*suite["packagedInputs"], *validation["fixtures"].values(), *transformation["fixtures"].values()]:
        name = entry["path"]
        contained = output / "install" / PACKAGE_PREFIX / name
        if contained.is_file():
            require(file_digest(contained) == entry["sha256"], f"packaged fixture digest mismatch for {name}")
            shutil.copy2(contained, runtime / name)
        require(file_digest(runtime / name) == entry["sha256"], f"source fixture digest mismatch for {name}")
        fixture_names.add(name)
    recipe = Path(CANON_BUILD).relative_to("install")
    (runtime / recipe).parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(output / CANON_BUILD, runtime / recipe)
    manifest = load_json(output / "install/release-manifest.json")
    env = {key: value for key, value in os.environ.items() if not key.startswith("ONTOGRAPH_")}
    env.update({"PATH": "/usr/bin:/bin", "ONTOGRAPH_PROJECT_ROOT": str(runtime),
                "ONTOGRAPH_INPUT_BASE": str(runtime)})
    inputs = {}
    with serve(binary, runtime, env) as connection:
        proof = Proof(binary, observed, runtime, connection, records, env)
        proof.record(1, lambda: identity(proof, manifest))
        proof.record(2, lambda: workspace_setup(proof))
        proof.record(3, lambda: canonical_lifecycle(proof, frozen))
        proof.record(4, lambda: canon_cases(proof, suite, {"list", "show", "search", "coverage"}))
        proof.record(5, lambda: model_import(proof, validation, inputs))
        def validate_model():
            rules = direct_validation(proof, validation, ("valid", "semanticNegative"))
            assessed = persisted_validation(proof, validation, inputs)
            return {"direct": rules, "persisted": assessed}
        proof.record(6, validate_model)
        proof.record(7, lambda: lineage(proof, inputs, frozen))
        proof.record(8, lambda: gap_view(proof, validation, inputs))
        proof.record(9, lambda: suggest(proof, suite, inputs))
        proof.record(10, lambda: projection(proof, transformation, repo))
        proof.record(12, lambda: reproducibility(proof, suite, frozen))
        proof.record(11, lambda: parity_coverage(proof))
        proof.cli("controls-init", "--json", "init", "controls-work", WORKSPACE_FIXTURE)
        proof.control("proposal-without-validation", lambda: unvalidated_proposal(proof, inputs))
        proof.control("missing-promotion-target", lambda: missing_promotion_target(proof))
        proof.control("explicit-schema-promotion-without-validation", lambda: direct_unvalidated_api_control(proof))
    active_controls(repo, archive, output / "active-controls", proof)
    proof.controls["challenged-link-traversal"] = {
        "status": "typed-gap", "code": "ACTIVE_CARTRIDGE_CHALLENGED_ALIGNMENT_UNREPRESENTABLE",
        "reason": "Connection declaration decisions accept accepted and rejected. The active query has no selector "
                  "for governed challenged alignment evidence. The unsafe acceptance is a separate control.",
    }
    write_json(records / "receipt.json", {
        "schemaVersion": "ontograph.acceptance.ga-5-installed-promise.v1",
        "observedAt": observed_at, "issue": 3947, "binary": observed,
        "optimizedLockCommit": args.pin_commit, "optimizedLockSha256": pin_digest,
        "inputArchiveSha256": digest(baseline),
        "fixtureDigests": {name: file_digest(runtime / name) for name in sorted(fixture_names)},
        "scriptSha256": file_digest(Path(__file__)),
        "items": proof.items, "negativeControls": proof.controls,
        "semanticComparisons": proof.parity, "operations": proof.operations, "files": snapshot(records),
    })
    print(json.dumps({"items": {key: item["status"] for key, item in sorted(proof.items.items())},
                      "controls": {key: item["status"] for key, item in proof.controls.items()}}))


if __name__ == "__main__":
    main()
