#!/usr/bin/env python3
"""Check a source-bound cross-cartridge projection on an installed Linux archive."""

import argparse
from contextlib import contextmanager
from datetime import datetime
import hashlib
import http.client
import json
import os
from pathlib import Path
import socket
import subprocess
import tarfile
import tempfile
import time
from zoneinfo import ZoneInfo


EVIDENCE = Path("docs/acceptance/m2/connections")
TOOL_DIRECTORY = Path("fixtures/gufo-interoperability/shacl-sparql")
TOOL_PIN = TOOL_DIRECTORY / "apache-jena-6.2.0.tool-pin.json"
BUSINESS = "business-organisation"
CORE = "core-agents"
ORG_BASE = "https://ontograph.dev/cartridges/"
UNIT = f"{ORG_BASE}{CORE}#OrganisationalUnit"
ORG = f"{ORG_BASE}{CORE}#Organisation"
SUBCLASS = "http://www.w3.org/2000/01/rdf-schema#subClassOf"
STATEMENTS = (
    (BUSINESS, "missionary-unit--organisational-unit", "MissionaryUnit", UNIT),
    (BUSINESS, "structural-unit--organisational-unit", "StructuralUnit", UNIT),
    (CORE, "organisational-unit--organisation", "OrganisationalUnit", ORG),
)


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def digest(data):
    return "sha256:" + hashlib.sha256(data).hexdigest()


def file_digest(path):
    with path.open("rb") as stream:
        return "sha256:" + hashlib.file_digest(stream, "sha256").hexdigest()


def write_json(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n")


def pin(manifest):
    return {
        "cartridgeId": manifest["cartridgeId"],
        "versionReq": "=" + manifest["version"],
        "exactContentDigest": manifest["contentDigest"],
    }


def stage_sources(source_root, runtime, archive_commit):
    files = subprocess.check_output(
        ["git", "-C", str(source_root), "archive", archive_commit, "cartridges", str(TOOL_DIRECTORY)]
    )
    with tempfile.TemporaryFile() as archive_data:
        archive_data.write(files)
        archive_data.seek(0)
        with tarfile.open(fileobj=archive_data) as archive:
            archive.extractall(runtime, filter="data")


def package_manifest(runtime, name):
    return json.loads((runtime / "cartridges" / name / "cartridge.json").read_bytes())


def compose(binary, runtime, output, name, members, environment):
    document = {
        "schemaVersion": "ontograph.cartridge.composition.v1",
        "compositionId": "m2-cross-cartridge",
        "cartridges": members,
        "connections": [],
    }
    composition = f"{name}.composition.json"
    write_json(runtime / composition, document)
    write_json(output / composition, document)
    result = subprocess.run(
        [str(binary), "--json", "cartridge", "compose", composition, "--catalog", "cartridges/catalog.json"],
        cwd=runtime, env=environment, capture_output=True, check=True, timeout=30,
    )
    (output / f"{name}.compose.json").write_bytes(result.stdout)
    return json.loads(result.stdout)


def lineage(runtime, composition_graph):
    turtle = ["@prefix proof: <urn:ontograph:m2:lineage:> .", ""]
    bindings = {}
    for owner, statement, specific_name, general in STATEMENTS:
        path = Path("cartridges") / owner
        source = path / f"models/{owner}.json"
        projection = path / f"gufo/{owner}.ttl"
        manifest = package_manifest(runtime, owner)
        specific = manifest["baseIri"] + specific_name
        statement_id = f"{owner}:generalization:{statement}"
        model = json.loads((runtime / source).read_bytes())
        declaration = next(item for item in model["elements"] if item["id"] == statement_id)
        require(declaration["type"] == "Generalization", f"{statement_id} lost its type")
        require([declaration["specific"], declaration["general"]] in composition_graph["generalizations"],
                f"{statement_id} absent from actual installed composition")
        endpoints = (
            ("business-organisation:class:" if owner == BUSINESS else "core-agents:class:")
            + statement.split("--")[0],
            "core-agents:class:" + statement.split("--")[1],
        )
        require((declaration["specific"], declaration["general"]) == endpoints,
                f"{statement_id} changed endpoints")
        triple = f"<{specific}> <{SUBCLASS}> <{general}> ."
        require(triple in (runtime / projection).read_text().splitlines(),
                f"{statement_id} missing from the attested projection")
        fields = {
            "statement": statement_id,
            "cartridge": manifest["cartridgeId"],
            "version": manifest["version"],
            "pin": manifest["contentDigest"],
            "source": source.as_posix(),
            "sourceDigest": file_digest(runtime / source),
            "projection": projection.as_posix(),
            "projectionDigest": file_digest(runtime / projection),
        }
        bindings[specific] = fields
        turtle.extend([triple, f"<urn:ontograph:m2:witness:{statement}>",
                       f"    proof:specific <{specific}> ;", f"    proof:general <{general}> ;"])
        literals = [f"    proof:{key} {json.dumps(value)}" for key, value in fields.items()]
        turtle.extend([" ;\n".join(literals) + " .", ""])
    return "\n".join(turtle), bindings


@contextmanager
def serve(binary, runtime, environment):
    with socket.socket() as candidate:
        candidate.bind(("127.0.0.1", 0))
        port = candidate.getsockname()[1]
    process = subprocess.Popen(
        [str(binary), "serve", "--bind", "127.0.0.1", "--port", str(port),
         "--workspace-root", str(runtime), "--output", "json"],
        cwd=runtime, env=environment, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=75)
    try:
        deadline = time.monotonic() + 15
        while True:
            require(process.poll() is None and time.monotonic() < deadline,
                    "Installed loopback server did not become ready")
            try:
                connection.request("GET", "/health")
                response = connection.getresponse()
                response.read()
                require(response.status == 200, f"Loopback health returned {response.status}")
                break
            except ConnectionError:
                connection.close()
                time.sleep(0.1)
        yield connection
    finally:
        connection.close()
        if process.poll() is None:
            process.terminate()
            process.wait(timeout=10)


def inputs_digest(runtime):
    paths = sorted(path for path in runtime.rglob("*") if path.is_file()
                   and path.relative_to(runtime).parts[0] != ".tmp")
    return digest(json.dumps({str(path.relative_to(runtime)): file_digest(path) for path in paths},
                             sort_keys=True).encode())


def verify_rows(rows, lineage_by_input):
    plain = [{key: term["value"] for key, term in row.items()} for row in rows]
    expected = []
    for name in ("MissionaryUnit", "StructuralUnit", "UnlistedUnit"):
        specific = f"{ORG_BASE}{BUSINESS}#{name}"
        row = {"input": specific, "status": "unknown"}
        if name != "UnlistedUnit":
            row.update(status="answered", answer=ORG, via=UNIT)
            for role, fields in (("business", lineage_by_input[specific]), ("core", lineage_by_input[UNIT])):
                row.update({role + field[0].upper() + field[1:]: value for field, value in fields.items()})
        expected.append(row)
    require(plain == expected, f"Answer or lineage diverged: {plain!r}")
    return plain


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ("archive", "binary", "jena-home", "java", "output"):
        parser.add_argument(f"--{option}", type=Path, required=True)
    arguments = parser.parse_args()
    src = Path(__file__).resolve().parents[1]
    binary = arguments.binary.resolve()
    output = arguments.output.resolve()
    output.mkdir(parents=True, exist_ok=True)
    with tarfile.open(arguments.archive) as archive:
        with archive.extractfile("./release-manifest.json") as stream:
            manifest = json.load(stream)
        with archive.extractfile("./ontograph") as stream:
            archive_binary_digest = "sha256:" + hashlib.file_digest(stream, "sha256").hexdigest()
    binary_digest = file_digest(binary)
    expected_binary = next(item for item in manifest["files"] if item["path"] == "ontograph")
    require(binary_digest == expected_binary["sha256"] == archive_binary_digest,
            "Installed executable, archive member and release manifest differ")
    require(manifest["targetTriple"].endswith("-linux"), "Expected a Linux archive")
    environment = {**os.environ, "ONTOGRAPH_SHACL_SPARQL_JAVA": str(arguments.java.resolve()),
                   "ONTOGRAPH_SHACL_SPARQL_JENA_HOME": str(arguments.jena_home.resolve())}
    (src / ".tmp").mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="cp4-query-", dir=src / ".tmp") as working:
        runtime = Path(working)
        environment["ONTOGRAPH_PROJECT_ROOT"] = str(runtime)
        stage_sources(src, runtime, manifest["gitCommit"])
        members = [pin(package_manifest(runtime, owner)) for owner in (BUSINESS, CORE)]
        composition = compose(binary, runtime, output, "pinned", members, environment)
        require(composition["status"] == "loaded", f"Pinned composition was {composition['status']}")
        graph = composition["graph"]
        graph_members = {item["cartridgeId"]: item for item in graph["members"]}
        for member in members:
            observed = graph_members[member["cartridgeId"]]
            require(observed["version"] == member["versionReq"][1:]
                    and observed["contentDigest"] == member["exactContentDigest"]
                    and observed["autoLoaded"] is False, "Unexpected explicit composition member pin")
        incompatible = [{**members[0]}, {**members[1], "exactContentDigest": "sha256:" + "0" * 64}]
        refused = compose(binary, runtime, output, "incompatible", incompatible, environment)
        require(refused["status"] == "blocked" and not refused.get("graph")
                and any(item["code"] == "VERSION_CONFLICT" and item["subject"] == members[1]["cartridgeId"]
                        for item in refused["diagnostics"]),
                "Wrong Core Agents pin did not block composition with VERSION_CONFLICT")
        turtle, lineage_by_input = lineage(runtime, graph)
        (runtime / "projection-witness.ttl").write_text(turtle)
        (output / "projection-witness.ttl").write_text(turtle)
        (runtime / "query.rq").write_bytes((src / EVIDENCE / "query.rq").read_bytes())
        request = {
            "schemaVersion": "ontograph.shacl-sparql.execution-request.v1",
            "requestRef": "request:m2-cross-cartridge-projection",
            "operation": "sparql-select",
            "data": {"artifactRef": "artifact:m2-cross-cartridge-projection", "path": "projection-witness.ttl",
                     "digest": file_digest(runtime / "projection-witness.ttl")},
            "definition": {"artifactRef": "query:m2-cross-cartridge-projection", "path": "query.rq",
                           "digest": file_digest(runtime / "query.rq")},
            "toolPinPath": TOOL_PIN.as_posix(),
            "storePath": ".tmp/evidence-store",
            "limits": {"timeoutMs": 30000, "memoryLimitMib": 512, "maxStdoutBytes": 1048576,
                       "maxStderrBytes": 262144, "networkPolicy": "offline-required"},
        }
        write_json(runtime / "request.json", request)
        write_json(output / "request.json", request)
        before = inputs_digest(runtime)
        cli_process = subprocess.run(
            [str(binary), "--json", "gufo-shacl-sparql", "request.json"],
            cwd=runtime, env=environment, capture_output=True, timeout=75,
        )
        (output / "cli.json").write_bytes(cli_process.stdout)
        (output / "cli.stderr.txt").write_bytes(cli_process.stderr)
        with serve(binary, runtime, environment) as server:
            server.request("POST", "/gufo/shacl-sparql", body=json.dumps(request),
                           headers={"Content-Type": "application/json"})
            response = server.getresponse()
            http_status = response.status
            api_bytes = response.read()
        (output / "api.json").write_bytes(api_bytes)
        after = inputs_digest(runtime)
        require(cli_process.returncode == 0 and http_status == 200,
                f"Execution failed: CLI {cli_process.returncode}, HTTP {http_status}; inspect captured outputs")
        cli = json.loads(cli_process.stdout)
        api = json.loads(api_bytes)
        require(api["ok"] and api["executed"] and cli["overallStatus"] == "success",
                "Installed SPARQL request failed")
        require(cli["receipt"]["actualStandardsExecution"], "SPARQL was not executed")
        require(cli["rawEvidence"] == api["execution"]["rawEvidence"], "Raw Jena results differ across surfaces")
        require(cli["result"] == api["execution"]["result"], "Normalized results differ across surfaces")
        for execution in (cli, api["execution"]):
            require(execution["persistence"]["reloadVerified"] and execution["persistence"]["roundTripEqual"],
                    "Persisted query evidence failed exact reload verification")
        require(before == after, "Input bytes changed while querying")
        observations = verify_rows(cli["result"]["rows"], lineage_by_input)
        write_json(output / "receipt.json", {
            "schemaVersion": "ontograph.m2.cross-cartridge-projection.v1",
            "sourceCommit": manifest["gitCommit"],
            "runStartAedt": datetime.fromtimestamp(started, ZoneInfo("Australia/Melbourne")).isoformat(),
            "archiveSha256": file_digest(arguments.archive),
            "binarySha256": binary_digest,
            "archivedBinarySha256": archive_binary_digest,
            "checkScriptSha256": file_digest(Path(__file__)),
            "javaSha256": file_digest(arguments.java),
            "jenaToolPinSha256": file_digest(runtime / TOOL_PIN),
            "cliExit": cli_process.returncode,
            "apiStatus": http_status,
            "rawAndNormalizedIdenticalAcrossSurfaces": True,
            "inputSha256Before": before,
            "inputSha256After": after,
            "incompatiblePinStatus": refused["status"],
            "answers": observations,
        })
        if not cli_process.stderr:
            (output / "cli.stderr.txt").unlink()
    print("Cross-cartridge projection: 2 answered, 1 unknown; CLI/API agree, wrong pin blocked")


if __name__ == "__main__":
    started = time.time()
    main()
