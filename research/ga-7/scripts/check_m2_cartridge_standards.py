"""Run the M2 Linux catalogue and canon-witness standards checks."""
import argparse
from datetime import datetime
import hashlib
from importlib import metadata
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import tarfile
from zoneinfo import ZoneInfo

import pyshacl
from rdflib import Graph, OWL, RDF
from rdflib.compare import to_canonical_graph

ROOT = Path(__file__).resolve().parents[1]
GUFO_COMMIT = "f4122544133544eb4c6c467ba316302ab20b754a"
GUFO_PATHS = ("gufo.ttl", "examples/common/gufoshapes.ttl")
JENA_PIN = "fixtures/gufo-interoperability/shacl-sparql/apache-jena-6.2.0.tool-pin.json"
JENA_REQUEST = "fixtures/gufo-interoperability/shacl-sparql/requests/001-endurant-types-shacl.json"
OWL_PIN = "fixtures/gufo-interoperability/full-reasoner/tool-pin.v1.json"
OWL_FIXTURE = "ontouml-canon-first-run/fixtures/ontouml-gufo-projection/batch-039-positive.json"
OWL_EXPECTED = OWL_FIXTURE.removesuffix(".json") + ".ttl"


def sha(path):
    return "sha256:" + hashlib.sha256(path.read_bytes()).hexdigest()


def read(path):
    return json.loads(path.read_bytes())


def write(path, value):
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def validate_install(binary, archive):
    manifest = binary.with_name("release-manifest.json")
    package = read(manifest)
    files = {item["path"]: item for item in package["files"]}
    with tarfile.open(archive) as packaged:
        for name in (manifest.name, binary.name, OWL_FIXTURE, OWL_EXPECTED):
            path = binary.parent / name
            installed_sha = sha(path)
            member = next(member for member in packaged.getmembers()
                          if member.name.removeprefix("./") == name)
            with packaged.extractfile(member) as content:
                archive_sha = "sha256:" + hashlib.file_digest(content, "sha256").hexdigest()
            if archive_sha != installed_sha:
                raise ValueError(f"Installed file conflicts with archive: {name}")
            if name != manifest.name and (installed_sha != files[name]["sha256"]
                                          or path.stat().st_size != files[name]["bytes"]):
                raise ValueError(f"Installed file conflicts with manifest: {name}")
    if platform.system() != "Linux" or any((p / ".git").exists() for p in binary.parents):
        raise ValueError("Use the Linux archive extracted outside a checkout")
    return {"sourceCommit": package["gitCommit"], "archive": sha(archive),
            "manifest": sha(manifest), "executable": sha(binary)}


def frozen_inputs(root, relative_paths, source_commit):
    for relative in relative_paths:
        expected = subprocess.check_output(["git", "show", f"{source_commit}:{relative}"], cwd=root)
        if expected != (root / relative).read_bytes():
            raise ValueError(f"Input differs from {source_commit}: {relative}")


def closure(entry, catalog, visiting=()):
    key = (entry["cartridgeId"], entry["contentDigest"])
    if key in visiting:
        raise ValueError(f"Dependency cycle: {key[0]}")
    entries = {}
    for dependency in entry["dependencies"]:
        selected = catalog[dependency["cartridgeId"], dependency["exactContentDigest"]]
        entries.update(closure(selected, catalog, (*visiting, key)))
    if entry["cartridgeId"] in entries and entries[entry["cartridgeId"]] != entry:
        raise ValueError(f"Conflicting pins: {key[0]}")
    entries[entry["cartridgeId"]] = entry
    return entries


def build_premise(files, output):
    graph = Graph()
    for path in files:
        graph.parse(path, format="turtle")
    ontologies = set(graph.subjects(RDF.type, OWL.Ontology))
    supported = ontologies | {iri for ontology in ontologies for iri in graph.objects(ontology, OWL.versionIRI)}
    imports = set(graph.objects(None, OWL.imports))
    if imports - supported:
        raise ValueError(f"Unmapped imports: {sorted(imports - supported)}")
    graph.remove((None, OWL.imports, None))
    canonical = to_canonical_graph(graph)
    lines = sorted(line for line in canonical.serialize(format="nt").splitlines() if line)
    output.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return graph, sorted(imports)


def invoke(binary, cwd, env, arguments, record):
    process = subprocess.run([binary, "--json", *arguments], cwd=cwd, env=env,
                             capture_output=True, text=True, timeout=120)
    record["command"] = [binary.name, "--json", *map(str, arguments)]
    record.update(exitCode=process.returncode, stderr=process.stderr)
    try:
        result = json.loads(process.stdout)
    except ValueError:
        record["stdout"] = process.stdout
        return {}
    record["report"] = result
    return result


def standards(binary, run, directory, env, graph, shapes, premise):
    def binding(path):
        return {"artifactRef": f"artifact:m2:{directory.name}:{path.name}",
                "path": path.relative_to(run).as_posix(), "digest": sha(path)}

    name = directory.name
    results = {}
    conforms, report, rendered = pyshacl.validate(
        graph, shacl_graph=Graph().parse(shapes, format="turtle"),
        inference="none", advanced=True)
    report_path = directory / "pyshacl-report.nt"
    report_graph = to_canonical_graph(report)
    report_path.write_text("\n".join(sorted(report_graph.serialize(format="nt").splitlines())) + "\n",
                           encoding="utf-8")
    results["pyshacl"] = {"passed": conforms, "reportDigest": sha(report_path), "reportText": rendered}

    jena_request = read(ROOT / JENA_REQUEST)
    jena_request.update(requestRef=f"request:m2:{name}:jena", data=binding(premise),
                        definition=binding(shapes), storePath=f".tmp/{name}/jena-store")
    jena_path = directory / "jena-request.json"
    write(jena_path, jena_request)
    jena = {}
    result = invoke(binary, run, env, ["gufo-shacl-sparql", jena_path.relative_to(run)], jena)
    jena["passed"] = (jena["exitCode"] == 0
                      and result.get("receipt", {}).get("actualStandardsExecution") is True
                      and (result.get("result") or {}).get("conforms") is True
                      and result.get("persistence", {}).get("reloadVerified") is True
                      and result.get("persistence", {}).get("roundTripEqual") is True)
    results["jena"] = jena

    pellet_path = directory / "pellet-request.json"
    write(pellet_path, {
        "schemaVersion": "ontograph.full-owl-request.v1", "requestRef": f"request:m2:{name}:pellet",
        "operation": "consistency", "premise": binding(premise), "conclusion": None,
        "classIri": None, "imports": [], "limits": {
            "timeoutMs": 30000, "memoryLimitMib": 512, "maxStdoutBytes": 1048576,
            "maxStderrBytes": 262144, "networkPolicy": "offline-mapped-imports"},
    })
    pellet = {}
    result = invoke(binary, run, env, ["gufo-full-owl-reason", pellet_path.relative_to(run)], pellet)
    outcome = result.get("result") or {}
    pellet["passed"] = (pellet["exitCode"] == 0 and result.get("executionHealth") == "completed"
                        and outcome.get("status") == "executed" and outcome.get("consistent") is True)
    results["pellet"] = pellet
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source-commit", required=True)
    for option in ("binary", "archive", "gufo-repo", "jena-home", "jena-java", "owl-tools", "owl-java", "output"):
        parser.add_argument("--" + option, required=True, type=lambda value: Path(value).resolve())
    args = parser.parse_args()
    if pyshacl.__version__ != "0.40.2":
        raise ValueError("pySHACL 0.40.2 is required")
    runtime = validate_install(args.binary, args.archive)
    run = args.output
    run.mkdir(parents=True)
    paths = ("cartridges", JENA_PIN, OWL_PIN,
             "fixtures/gufo-interoperability/shacl-sparql/queries/shacl-report-normalize.rq")
    for relative in paths:
        source = ROOT / relative
        if source.is_dir():
            shutil.copytree(source, run / relative)
        else:
            (run / relative).parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(source, run / relative)
    artifact_paths = [p.relative_to(run).as_posix() for p in run.rglob("*") if p.is_file()]
    frozen_inputs(ROOT, [*artifact_paths, JENA_REQUEST], args.source_commit)

    vendor = run / "upstream"
    vendor.mkdir()
    for path in GUFO_PATHS:
        payload = subprocess.check_output(["git", "show", f"{GUFO_COMMIT}:{path}"], cwd=args.gufo_repo)
        (vendor / Path(path).name).write_bytes(payload)
    ontology, shapes = (vendor / Path(path).name for path in GUFO_PATHS)
    env = {key: value for key, value in os.environ.items() if not key.startswith("ONTOGRAPH_")}
    env.update({"ONTOGRAPH_PROJECT_ROOT": str(run), "ONTOGRAPH_INPUT_BASE": str(run),
           "ONTOGRAPH_SHACL_SPARQL_JENA_HOME": str(args.jena_home),
           "ONTOGRAPH_SHACL_SPARQL_JAVA": str(args.jena_java), "ONTOGRAPH_FULL_OWL_TOOLS": str(args.owl_tools),
           "ONTOGRAPH_FULL_OWL_JAVA": str(args.owl_java)})
    catalog_path = run / "cartridges/catalog.json"
    entries = read(catalog_path)["entries"]
    catalog = {(row["cartridgeId"], row["contentDigest"]): row for row in entries}
    report = {
        "schemaVersion": "ontograph.m2.cartridge-standards-evidence.v1", "issue": 2151,
        "sourceCommit": args.source_commit, "runtime": runtime, "architecture": platform.machine(),
        "observedAt": datetime.now(ZoneInfo("Australia/Melbourne")).isoformat(),
        "catalog": sha(catalog_path), "checker": sha(Path(__file__)), "gufo": {
            "commit": GUFO_COMMIT, "assets": {p: sha(vendor / Path(p).name) for p in GUFO_PATHS},
        }, "tools": {
            "python": platform.python_version(), "pyshacl": pyshacl.__version__,
            "pyshaclRecord": next(sha(Path(metadata.distribution("pyshacl").locate_file(p)))
                                  for p in metadata.files("pyshacl") if p.name == "RECORD"),
            "rdflib": metadata.version("rdflib"), "jenaPin": sha(run / JENA_PIN),
            "jenaJava": sha(args.jena_java), "pelletPin": sha(run / OWL_PIN), "owlJava": sha(args.owl_java),
        }, "cases": {},
    }
    input_digests = {path: sha(run / path) for path in artifact_paths}
    observe = {entry["location"]: entry for entry in entries}
    observe["ontouml-canon-witness"] = None
    for name, entry in observe.items():
        directory = run / name
        directory.mkdir()
        native = {}
        if entry is None:
            source = args.binary.parent / OWL_FIXTURE
            shutil.copyfile(source, directory / "source.json")
            expected = args.binary.parent / OWL_EXPECTED
            projected = directory / "projected.ttl"
            result = invoke(args.binary, run, env, [
                "ontouml-gufo-projection", (directory / "source.json").relative_to(run),
                "--profile", "ontograph.gufo.functional-complex-nonsortals-projection.v1",
                "--output", projected.relative_to(run),
                "--base-iri", "https://w3id.org/ontograph/examples/batch-039/",
            ], native)
            native["passed"] = (native["exitCode"] == 0 and projected.exists()
                                and result.get("manifest", {}).get("status") == "projected-without-loss"
                                and result.get("manifest", {}).get("outputDigest") == sha(projected) == sha(expected))
            files = [projected] if projected.exists() else []
            pins = {"witness": sha(source), "expectedTurtle": sha(expected),
                    "scope": "bounded-batch-039-projection"}
        else:
            cartridge = run / "cartridges" / name
            result = invoke(args.binary, run, env, ["cartridge", "check", cartridge.relative_to(run),
                                                   "--catalog", catalog_path.relative_to(run)], native)
            native["passed"] = native["exitCode"] == 0 and result.get("status") == "pass"
            closed = closure(entry, catalog)
            files = [p for item in closed.values() for p in
                     sorted((run / "cartridges" / item["location"] / "gufo").glob("*.ttl"))]
            pins = {ref: {"version": item["version"], "contentDigest": item["contentDigest"]}
                    for ref, item in closed.items()}
        checks = {"native": native}
        case = {"pins": pins, "checks": checks, "inputs": {p.relative_to(run).as_posix(): sha(p) for p in files}}
        if files:
            premise = directory / "premise.nt"
            graph, imports = build_premise([ontology, *files], premise)
            case.update(premiseDigest=sha(premise), resolvedImports=imports, triples=len(graph))
            checks.update(standards(args.binary, run, directory, env, graph, shapes, premise))
        case.update(passCount=sum(check["passed"] for check in checks.values()),
                    failCount=sum(not check["passed"] for check in checks.values()),
                    unexecutedCount=4 - len(checks))
        report["cases"][name] = case
        write(run / "receipt.json", report)
        print(f"{name}: {case['passCount']} pass, {case['failCount']} fail, "
              f"{case['unexecutedCount']} unexecuted", flush=True)

    report["inputsUnchanged"] = all(sha(run / path) == digest for path, digest in input_digests.items())
    write(run / "receipt.json", report)
    return 1 if not report["inputsUnchanged"] or any(
        case["failCount"] or case["unexecutedCount"] for case in report["cases"].values()) else 0


if __name__ == "__main__":
    raise SystemExit(main())
