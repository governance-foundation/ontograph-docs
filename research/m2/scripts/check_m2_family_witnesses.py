#!/usr/bin/env python3
"""Check prepared population witnesses through an installed Linux archive."""
import argparse
from datetime import datetime
import json
import os
from pathlib import Path
import subprocess
from zoneinfo import ZoneInfo

import rdflib
from rdflib import Graph, Literal, OWL, RDF, URIRef, XSD

from check_m2_cartridge_lifecycle import digest, file_digest, git, install_archive, write_json


FIXTURES = "fixtures/m2-family-witnesses"
PREFIXES = {"gufo": "http://purl.org/nemo/gufo#", "rdf": str(RDF), "owl": str(OWL)}


def project(binary, directory, model, instance, iri):
    directory.mkdir()
    request = {
        "modelSource": model.decode("utf-8"),
        "instanceSource": instance.decode("utf-8"),
        "options": {"profileRef": "ontograph.gufo.ontouml-examples.v1", "iriPolicy": "id",
                    "baseIri": iri, "enforceRules": True},
    }
    request_path = directory / "request.json"
    write_json(request_path, request)
    env = {key: value for key, value in os.environ.items() if not key.startswith("ONTOGRAPH_")}
    process = subprocess.run(
        [str(binary), "--json", "ontouml-gufo-project", "request.json"],
        cwd=directory, env=env, capture_output=True, timeout=60, check=False,
    )
    (directory / "output.json").write_bytes(process.stdout)
    (directory / "stderr.txt").write_bytes(process.stderr)
    report = json.loads(process.stdout) if process.stdout else {}
    return report, {
        "exitCode": process.returncode,
        "status": report.get("status"),
        "inputModelSha256": digest(model),
        "inputInstanceSha256": digest(instance),
        "requestSha256": file_digest(request_path),
        "stdoutSha256": digest(process.stdout),
        "graphSha256": digest(report["turtle"].encode("utf-8")) if report.get("turtle") else None,
        "findings": report.get("findings", []),
    }


def project_case(repo, fixtures_commit, model_commit, case, binary, output):
    slug = case["cartridge"]
    path = f"cartridges/{slug}"
    manifest = json.loads(git(repo, "show", f"{model_commit}:{path}/cartridge.json"))
    model_path = f"{path}/{manifest['models'][0]}"
    model = git(repo, "show", f"{model_commit}:{model_path}")
    fixture = git(repo, "show", f"{fixtures_commit}:{FIXTURES}/{case['fixture']}")
    report, observation = project(binary, output / slug, model, fixture, manifest["baseIri"])
    mappings = {row["sourceRef"]: URIRef(row["iri"]) for row in report.get("iriMappings", [])}
    graph = Graph()
    if report.get("turtle"):
        graph.parse(data=report["turtle"], format="turtle")
        (output / slug / "projection.ttl").write_text(report["turtle"], encoding="utf-8")

    def term(value):
        if isinstance(value, dict):
            return Literal(value["literal"], datatype=XSD[value["datatype"]], normalize=False)
        prefix, suffix = value.split(":", 1)
        if prefix in PREFIXES:
            return URIRef(PREFIXES[prefix] + suffix)
        return mappings.get(value)

    checks = []
    for expected, should_exist in ((case["present"], True), (case["absent"], False)):
        for pattern in expected:
            triple = tuple(term(value) for value in pattern)
            checks.append({"pattern": pattern, "expectedPresent": should_exist,
                           "pass": None not in triple and (triple in graph) == should_exist})
    for first, second in case["distinct"]:
        left, right = term(first), term(second)
        checks.append({"distinct": [first, second],
                       "pass": left is not None and right is not None and left != right})
    observation["checks"] = checks
    observation["pass"] = (observation["exitCode"] == 0 and bool(report.get("turtle"))
                           and report.get("ruleEnforcement") == "enforced"
                           and all(check["pass"] for check in checks))

    invalid = json.loads(fixture)
    parent = invalid
    *parents, field = case["adverse"]["path"]
    for key in parents:
        parent = parent[key]
    parent[field] = case["adverse"]["value"]
    rejected, adverse = project(binary, output / f"{slug}-invalid", model,
                                json.dumps(invalid).encode("utf-8"), manifest["baseIri"])
    adverse["pass"] = (rejected.get("status") == "rejected" and rejected.get("turtle") is None
                       and any(finding["ruleId"] == case["adverse"]["finding"]
                               for finding in rejected.get("findings", [])))
    return {"cartridgePin": {key: manifest[key] for key in ("cartridgeId", "version", "contentDigest")},
            "model": model_path, "fixture": case["fixture"], "projection": observation,
            "adverseControl": adverse, "pass": observation["pass"] and adverse["pass"]}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--repo", required=True, type=Path)
    parser.add_argument("--fixtures-commit", required=True)
    parser.add_argument("--archive", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    repo = args.repo.resolve()
    output = args.output.resolve()
    if any((parent / ".git").exists() for parent in output.parents):
        raise ValueError("Use a fresh output directory outside the source checkout")
    output.mkdir(parents=True, exist_ok=False)
    fixtures_commit = git(repo, "rev-parse", args.fixtures_commit + "^{commit}").decode().strip()
    expectations = git(repo, "show", f"{fixtures_commit}:{FIXTURES}/expectations.json")
    plan = json.loads(expectations)
    binary, binary_receipt = install_archive(repo, args.archive.resolve(), output)
    started = datetime.now(ZoneInfo("Australia/Melbourne")).isoformat(timespec="seconds")
    cases = [project_case(repo, fixtures_commit, plan["modelSourceCommit"], case, binary, output)
             for case in plan["cases"]]
    write_json(output / "receipt.json", {
        "observedAt": started, "fixtureCommit": fixtures_commit,
        "modelSourceCommit": plan["modelSourceCommit"], "expectationsSha256": digest(expectations),
        "checkScriptSha256": file_digest(Path(__file__)), "rdflib": rdflib.__version__,
        "binary": binary_receipt, "cases": cases,
    })
    return 0 if all(case["pass"] for case in cases) else 1


if __name__ == "__main__":
    raise SystemExit(main())
