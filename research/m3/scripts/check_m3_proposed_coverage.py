#!/usr/bin/env python3
"""Replay the M3 perspective and inferred-origin checks on a pinned Linux install."""

import argparse
from datetime import datetime
import json
import os
import re
from pathlib import Path
import subprocess
import sys
from zoneinfo import ZoneInfo

from check_ga_1_input_freeze import git_blob, require, sha256
from check_m2_cross_cartridge_query import file_digest, serve, write_json


ROOT = Path(__file__).resolve().parents[1]
LOCK = Path("fixtures/ga-1-linux/pins-optimized.json")
PRODUCT_SOURCE = "67717d8113065eae231ac532a039a89005a2e121"
CASE_SOURCE = "a4d01ef7503ecba2b809bb7e03e3241f8c3a7123"
EXPLORER = "docs/research-demonstration/case/"
ORGANISATION = "fixtures/research-demonstration/organisation/"
CASE_INPUTS = {
    EXPLORER + "viewpoint-conceptual.json": "6b2801a7df4e6cd24041c93d21de157b5a61516124d8517bf1971d9a3d5ee453",
    EXPLORER + "viewpoint-organisational.json": "6a89359a79a523e1b8915fb419dab019e6084afdd2d971ea0d7a145041ba1af3",
    EXPLORER + "viewpoint-owl-gufo.json": "379db60bfc731e7ab7703b04d79dbe41d5d4f3425e6063f5c4949aa294eb8394",
    ORGANISATION + "model.json": "b4d83f97ffb5f13d42cde732b99279293198c99dd290bf42c2c856350eb5c9bf",
    ORGANISATION + "instances.json": "ae360805cfaee1ea90565f2a8f4a7b7d411f4963369697ab9c6b2b7253e2196e",
    ORGANISATION + "expectations.json": "23accd8d2df4eaf9b7ecc62624763df644a87f3b2e6fce13ef59e9cea73348e7",
}
EMBEDDED_GUFO = "fixtures/gufo-interoperability/full-reasoner/sources/gufo-v1.0.0.ttl"
GA_GUFO = "fixtures/gufo-interoperability/owl-reasoner/external-corpus/sources/gufo-f412254.ttl"
GA_GUFO_COMMIT = "f4122544133544eb4c6c467ba316302ab20b754a"



def locked_sources(commit, pins):
    sources = {}
    bindings = {}
    for path, expected in pins.items():
        source = git_blob(ROOT, commit, path)
        require(sha256(source), "sha256:" + expected, path)
        sources[path] = source.decode("utf-8")
        bindings[path] = {"sourceCommit": commit, "sha256": sha256(source)}
    return sources, bindings


def diagnostic_fields(body):
    """Extract portable diagnostic fields from the two public transport envelopes."""
    try:
        record = json.loads(body)
    except json.JSONDecodeError:
        text = body.decode("utf-8", errors="replace")
        match = re.fullmatch(r"error\[([^]]+)\] category=(\S+) exit_code=\d+\n(.+)\n?", text, re.DOTALL)
        if match is None:
            return {"transportDiagnosticFormat": "unparsed"}
        return dict(zip(("code", "category", "message"), (field.strip() for field in match.groups())))
    if isinstance(record.get("diagnostic"), dict):
        record = record["diagnostic"]
    elif isinstance(record.get("error"), dict):
        record = record["error"]
    return {field: record[field] for field in ("code", "category", "message") if field in record}


def probe(binary, runtime, environment, connection, name, request):
    request_path = runtime / f"{name}.request.json"
    write_json(request_path, request)
    supplied = request_path.read_bytes()
    cli = subprocess.run([binary, "--json", "ontouml-qualified-time", request_path.name],
                         cwd=runtime, env=environment, capture_output=True, timeout=75)
    connection.request("POST", "/ontouml/qualified-time/evaluate", supplied,
                       {"Content-Type": "application/json"})
    response = connection.getresponse()
    http_body = response.read()
    (runtime / f"{name}.cli.stdout").write_bytes(cli.stdout)
    (runtime / f"{name}.cli.stderr").write_bytes(cli.stderr)
    (runtime / f"{name}.http.json").write_bytes(http_body)
    info = {"requestDigest": sha256(supplied),
            "cli": {"exit": cli.returncode, "stdoutDigest": sha256(cli.stdout), "stderrDigest": sha256(cli.stderr)},
            "api": {"status": response.status, "bodyDigest": sha256(http_body)}}
    if cli.returncode == 0 and response.status == 200:
        report = json.loads(cli.stdout)
        info["parsedReportsEqual"] = report == json.loads(http_body)["report"]
        return info, report
    if cli.returncode != 0:
        info["cli"]["diagnostic"] = diagnostic_fields(cli.stderr or cli.stdout)
    if response.status != 200:
        info["api"]["diagnostic"] = diagnostic_fields(http_body)
    return info, None



def lens_catalogue(binary, runtime, environment, connection, case_lenses):
    cli = subprocess.run([binary, "--json", "framework-lens-list"], cwd=runtime,
                         env=environment, capture_output=True, timeout=30)
    connection.request("GET", "/framework-lenses")
    response = connection.getresponse()
    api = response.read()
    (runtime / "framework-lenses.cli.stdout").write_bytes(cli.stdout)
    (runtime / "framework-lenses.cli.stderr").write_bytes(cli.stderr)
    (runtime / "framework-lenses.http.json").write_bytes(api)
    evidence = {"cliExit": cli.returncode, "apiStatus": response.status,
                "cliOutputDigest": sha256(cli.stdout), "apiBodyDigest": sha256(api)}
    if cli.returncode == 0 and response.status == 200:
        cli_document = json.loads(cli.stdout)
        api_document = json.loads(api)
        lens_ids = {lens["id"] for lens in cli_document["lenses"]}
        evidence.update({"parsedReportsEqual": cli_document == api_document,
                         "registeredIds": sorted(lens_ids), "caseIdsRegistered": sorted(lens_ids & case_lenses)})
    return evidence


def audit_proposed_link(directory, binary_binding):
    """Read the exact same installed active query evidence published by the GA-2 replay."""
    source_receipt = directory / "receipt.json"
    receipt = json.loads(source_receipt.read_bytes())
    keys = ("sourceCommit", "archiveSha256", "binarySha256", "manifestSha256", "targetTriple")
    require(receipt["binary"], {key: binary_binding[key] for key in keys}, "active query binary custody")
    require(receipt["sourceCommit"], binary_binding["sourceCommit"], "active query source")
    require(receipt["workspaceUnchanged"], True, "active query did not write workspace")
    outputs = {}
    output_digests = {}
    for surface in ("cli", "api", "request"):
        filename = f"declared-opt-in.{surface}.json"
        path = directory / filename
        require(file_digest(path), receipt["operationsSha256"][filename], filename)
        outputs[surface] = json.loads(path.read_bytes())
        output_digests[surface] = file_digest(path)
    require(outputs["cli"], outputs["api"], "active query surface parity")
    require(outputs["request"]["includeProposed"], True, "explicit inspection")
    answer = next(answer for answer in outputs["cli"]["answers"]
                  if answer["question"]["from"] == "example-staffing:class:contractor")
    require(answer["status"], "unconfirmed", "proposed traversal does not become a confirmed answer")
    [edge] = answer["lineage"]
    require(edge["state"], "proposed", "explicit proposed state")
    fields = ("origin", "reason", "gap")
    return {"activeReplayReceiptDigest": file_digest(source_receipt), "operationDigests": output_digests,
            "parsedReportsEqual": True, "proposedTraversal": answer,
            "missingAnswerFields": sorted(set(fields) - answer.keys()),
            "missingLineageFields": sorted(set(fields) - edge.keys()),
            "nativeUnmarkedLinkValidator": {"status": "typed-gap", "code": "INFERRED_LINK_VALIDATOR_UNAVAILABLE",
                "reason": "The active query inspects an authored proposed declaration and does not submit engine-added links for validation."}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ("archive", "binary", "pins", "active-evidence", "output"):
        parser.add_argument(f"--{option}", type=Path, required=True)
    args = parser.parse_args()
    archive, binary, pins, output = [path.resolve() for path in (args.archive, args.binary, args.pins, args.output)]
    require(output.is_relative_to(ROOT / ".tmp"), True, "use a private output under this checkout's .tmp")
    require(pins.read_bytes(), git_blob(ROOT, "origin/develop", LOCK), "merged optimized lock bytes")
    binary_binding = json.loads(pins.read_bytes())["linuxArchive"]
    require(binary_binding["sourceCommit"], PRODUCT_SOURCE, "optimized candidate source")
    require(binary_binding["targetTriple"], "x86_64-linux", "optimized candidate platform")
    require(archive.name, binary_binding["filename"], "optimized archive filename")
    subprocess.run([sys.executable, ROOT / "scripts/check_ga_1_input_freeze.py", "--repo", ROOT,
                    "--manifest", pins, "--archive", archive], check=True)
    bound_files = {"binarySha256": binary, "manifestSha256": binary.parent / "release-manifest.json",
                   "archiveSha256": archive}
    before = {key: file_digest(path) for key, path in bound_files.items()}
    require(before, {key: binary_binding[key] for key in before}, "installed byte custody")
    case, case_inputs = locked_sources(CASE_SOURCE, CASE_INPUTS)
    runtime = output / "operations"
    runtime.mkdir(parents=True, mode=0o700, exist_ok=False)
    environment = dict(os.environ, ONTOGRAPH_PROJECT_ROOT=str(runtime), ONTOGRAPH_INPUT_BASE=str(runtime))
    expectation = next(row for row in json.loads(case[ORGANISATION + "expectations.json"])["cases"]
                       if row["id"] == "valid")
    memberships = json.loads(case[ORGANISATION + "instances.json"])["roleMemberships"]
    receipt = {"recordedAt": datetime.now(ZoneInfo("Australia/Melbourne")).isoformat(timespec="seconds"),
               "platform": "Linux x86-64", "sourceCommit": PRODUCT_SOURCE,
               "pinLockDigest": file_digest(pins), "custodyBefore": before, "inputs": case_inputs}
    with serve(binary, runtime, environment) as connection:
        ga10 = receipt["GA-10"] = {"membershipProbes": {}, "perspectiveProbes": {}}
        active = []
        for index, row in enumerate(memberships, 1):
            check = row["interval"] | {"at": expectation["at"]}
            result, report = probe(binary, runtime, environment, connection, f"appointments-{index}", check)
            ga10["membershipProbes"][row["id"]] = result
            if report is not None:
                result.update({"sourceId": row["id"], "individualRef": row["individualRef"],
                               "roleRef": row["roleRef"], "relatorRef": row["relatorRef"], "interval": row["interval"],
                               "sourceDigest": report["sourceDigest"], "membership": report["membership"],
                               "canonicalStateMutated": report["canonicalStateMutated"]})
                if report["membership"] == "inside":
                    active.append(row["id"])
        ga10["boundedAnswer"] = {"at": expectation["at"], "activeMembershipIds": active,
                                 "expectedMembershipIds": expectation["activeRoleIds"],
                                 "matches": active == expectation["activeRoleIds"]}
        case_lenses = {json.loads(source)["id"] for path, source in case.items() if path.startswith(EXPLORER)}
        ga10["frameworkLensCatalogue"] = lens_catalogue(binary, runtime, environment, connection, case_lenses)
        first_observation = memberships[0]["interval"] | {"at": expectation["at"]}
        for lens in sorted(case_lenses):
            request = first_observation | {"viewpointRef": lens}
            ga10["perspectiveProbes"][lens], _ = probe(binary, runtime, environment, connection,
                                                      lens.split(":")[1], request)
    receipt["GA-11"] = audit_proposed_link(args.active_evidence.resolve(strict=True), binary_binding)
    receipt["GA-11"]["mereology"] = {"status": "typed-gap", "code": "MEREOLOGY_PROFILE_VOCABULARY_PIN_MISMATCH",
        "productEmbeddedVocabulary": {"path": EMBEDDED_GUFO, "sha256": sha256(git_blob(ROOT, PRODUCT_SOURCE, EMBEDDED_GUFO))},
        "requiredVocabulary": {"upstreamCommit": GA_GUFO_COMMIT, "sha256": sha256(git_blob(ROOT, PRODUCT_SOURCE, GA_GUFO))}}
    after = {key: file_digest(path) for key, path in bound_files.items()}
    receipt["custodyAfter"] = after
    write_json(output / "perspectives-and-inferred-origin.json", receipt)
    require(after, before, "installed package unchanged")


if __name__ == "__main__":
    main()
