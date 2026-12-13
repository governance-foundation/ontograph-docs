#!/usr/bin/env python3
"""Exercise the NINE-2 transport with a digest-bound installed OntoGraph package."""

import argparse
import hashlib
import json
import os
from datetime import datetime
from pathlib import Path
import platform
import subprocess
import sys
import tarfile
import tempfile
import zipfile
from zoneinfo import ZoneInfo

import owlready2
import pyshacl
import rdflib
from rdflib.compare import graph_diff, to_isomorphic
from rdflib.namespace import OWL, RDFS

import check_nine1_c3c4 as nine1
import run_gufo_examples_ontouml as validators

ROOT = Path(__file__).resolve().parents[1]
CONTRACT = ROOT / "specs/ontouml/nine-2-profile.md"
CONTRACT_DIGEST = "sha256:441948b6b432b59953ba10ea9691aa94bd3b59c22cc91c96464593d1228550d4"
PROFILE = ROOT / "specs/ontouml/nine-1-profile.v2.json"
PROFILE_DIGEST = "sha256:840ee11638edc1328d8930bced3477c1f840129b7ca930d1fddd2bc10e94a37b"
C2 = ROOT / "docs/acceptance/nine-1/c2-n/evidence.v1.json"


def sha(data):
    return "sha256:" + hashlib.sha256(data).hexdigest()


def write(path, value):
    path.write_bytes((json.dumps(value, indent=2, sort_keys=True, ensure_ascii=False) + "\n").encode("utf-8"))


def checked(data, expected, label):
    actual = sha(data)
    if actual != expected:
        raise ValueError(f"{label}: digest {actual} differs from {expected}")
    return data


def read_binding(binding):
    path = ROOT / binding["path"]
    return checked(path.read_bytes(), binding["sha256"], binding["path"])


def package(binary, archive):
    manifest = (binary.parent / "release-manifest.json").read_bytes()
    document = json.loads(manifest)
    if binary.name != document["binaryName"]:
        raise ValueError("binary is not the manifest's installed executable")
    if zipfile.is_zipfile(archive):
        with zipfile.ZipFile(archive) as packaged:
            original = {name: packaged.read(name) for name in ("release-manifest.json", binary.name)}
    else:
        with tarfile.open(archive) as packaged:
            original = {}
            for entry in packaged.getmembers():
                name = entry.name.removeprefix("./")
                if name in {"release-manifest.json", binary.name} and entry.isfile():
                    with packaged.extractfile(entry) as stream:
                        original[name] = stream.read()
    executable = binary.read_bytes()
    if original != {"release-manifest.json": manifest, binary.name: executable}:
        raise ValueError("archive, installed manifest, or binary bytes differ")
    entry = next(file for file in document["files"] if file["path"] == binary.name)
    checked(executable, "sha256:" + entry["sha256"].removeprefix("sha256:"), binary.name)
    if len(executable) != entry["bytes"]:
        raise ValueError("binary size differs from package manifest")
    return dict(sourceCommit=document["gitCommit"], binarySha256=sha(executable),
                archiveSha256=sha(archive.read_bytes()), manifestSha256=sha(manifest),
                targetTriple=document["targetTriple"])


def invoke(binary, case_dir, label, command, request, observations):
    directory = case_dir / label
    directory.mkdir()
    target = directory / "request.json"
    write(target, request)
    env = {k: v for k, v in os.environ.items() if k.upper() in ("SYSTEMROOT", "WINDIR", "PATH", "TEMP", "TMP")}
    env.update(ONTOGRAPH_INPUT_BASE=str(directory), ONTOGRAPH_PROJECT_ROOT=str(directory))
    invocation = [str(binary), "--json", "--diagnostic-format", "json", command, target.name]
    row = dict(label=label, command=[binary.name, *invocation[1:]], workingDirectory=f"{case_dir.name}/{label}",
               requestSha256=sha(target.read_bytes()))
    observations.append(row)
    try:
        result = subprocess.run(invocation, cwd=directory, env=env, capture_output=True, timeout=120)
    except subprocess.TimeoutExpired as exc:
        result = None
        stdout, stderr = exc.stdout or b"", exc.stderr or b""
        row.update(status="timed-out", timeoutSeconds=120)
    else:
        stdout, stderr = result.stdout, result.stderr
        row.update(status="executed", exitCode=result.returncode)
    (directory / "stdout.json").write_bytes(stdout)
    (directory / "stderr.txt").write_bytes(stderr)
    row.update(stdoutSha256=sha(stdout), stderrSha256=sha(stderr))
    if result is None or result.returncode != 0:
        return None
    try:
        return json.loads(stdout)
    except (ValueError, UnicodeError):
        row["status"] = "invalid-json"
        return None


def turtle_graph(turtle):
    return rdflib.Graph().parse(data=turtle, format="turtle")


def comparison(left, right):
    left_iso, right_iso = to_isomorphic(left), to_isomorphic(right)
    equivalent = left_iso == right_iso
    row = dict(equivalent=equivalent, projectedTriples=len(left), readmittedTriples=len(right))
    if not equivalent:
        _, removed, added = graph_diff(left_iso, right_iso)
        as_rows = lambda graph: sorted([term.n3() for term in triple] for triple in graph)
        row.update(missing=as_rows(removed), added=as_rows(added))
    return row


def source_losses(model, instances, projected):
    """Inventory occurrences of the frozen source-side boundaries."""
    losses = []
    mappings = {row["sourceRef"]: row["iri"] for row in projected["iriMappings"]}

    def add(loss_id, record, pointer, terms=()):
        losses.append(dict(lossId=loss_id, sourceRef=record, fieldPointer=pointer, targetTerms=sorted(set(terms))))

    for key in ("id", "created", "name", "description", "type", "publisher", "landingPages", "sources", "languages"):
        if model.get(key):
            add("N2-DOCUMENT-METADATA", model["id"], f"/model/{key}")
    for key in ("schemaVersion", "statement", "modelRef"):
        if instances.get(key):
            add("N2-DOCUMENT-METADATA", instances["modelRef"], f"/instances/{key}")

    ids = {row["id"]: row for row in model["elements"]}
    indices = {row["id"]: index for index, row in enumerate(model["elements"])}
    rel_end_ids = {part for row in model["elements"] if row["type"] == "BinaryRelation"
                   for part in row["properties"]}
    for index, row in enumerate(model["elements"]):
        identifier = row["id"]
        base = f"/model/elements/{index}"
        terms = [mappings[identifier]] if identifier in mappings else []
        if row["type"] == "Generalization":
            terms = [mappings[ref] for ref in (row["specific"], row["general"]) if ref in mappings]
        if row["type"] != "GeneralizationSet":
            add("N2-SOURCE-IDENTITY", identifier, base + "/id", terms)
        if row.get("created"):
            add("N2-DOCUMENT-METADATA", identifier, base + "/created")
        if row.get("restrictedTo"):
            add("N2-NATURE-ENCODING", identifier, base + "/restrictedTo", terms)
        if "isExtensional" in row.get("customProperties", {}):
            add("N2-NATURE-ENCODING", identifier, base + "/customProperties/isExtensional", terms)
        if row["type"] == "GeneralizationSet":
            add("N2-GENSET-RECORD", identifier, base + "/id")
            if row.get("isDisjoint"):
                add("N2-GENSET-RECORD", identifier, base + "/generalizations")
            if row.get("isComplete") is False:
                add("N2-GENSET-RECORD", identifier, base + "/isComplete")
        elif row["type"] == "BinaryRelation":
            add("N2-SOURCE-IDENTITY", identifier, base + "/properties", terms)
            ends = [ids[part] for part in row["properties"]]
            if any(end.get("aggregationKind") == "COMPOSITE" for end in ends):
                end_terms = [mappings[end["propertyType"]] for end in ends if end["propertyType"] in mappings]
                for end in ends:
                    end_index = indices[end["id"]]
                    add("N2-PARTHOOD-MARKER", end["id"], f"/model/elements/{end_index}/aggregationKind", terms + end_terms)
        elif identifier in rel_end_ids and row.get("isReadOnly"):
            add("N2-READONLY-END", identifier, base + "/isReadOnly")
        if row.get("stereotype") == "datatype" and row.get("name", {}).get("en") in {"double", "nonNegativeInteger"}:
            term = "http://www.w3.org/2001/XMLSchema#" + row["name"]["en"]
            add("N2-DATATYPE-DECLARATION", identifier, base + "/id", [term])
        if identifier == "property:participant-of:source" and row.get("cardinality") == "1":
            add("N2-PARTICIPATION-BOUND-ORIGIN", identifier, base + "/cardinality",
                ["http://purl.org/nemo/gufo#participatedIn", "http://purl.org/nemo/gufo#Participation"])
    for index, row in enumerate(instances["individuals"]):
        identifier = row["id"]
        terms = [mappings[identifier]] if identifier in mappings else []
        add("N2-SOURCE-IDENTITY", identifier, f"/instances/individuals/{index}/id", terms)
    return losses


def crosswalk_ok(projected, model, instances, graph):
    mappings = projected["iriMappings"]
    refs = [item["sourceRef"] for item in mappings]
    iris = [item["iri"] for item in mappings]
    known = {("model", element["id"]) for element in model["elements"]}
    known.update(("instances", row["id"]) for row in instances["individuals"])
    terms = {str(term) for triple in graph for term in triple if isinstance(term, rdflib.URIRef)}
    return (len(set(refs)) == len(refs) == len(set(iris)) and projected["iriPolicy"] == "name"
            and projected["baseIri"] == model["namespace"]
            and all((item["source"], item["sourceRef"]) in known
                    and item["mappingRule"] == "iri-policy:name" and item["iri"] in terms
                    for item in mappings))


def standards(args, workspace, case, expected, tools, rules, outside, guarded_verdict, projection, data, lane):
    ref = case["caseRef"]
    directory = workspace / ".tmp" / ref / lane
    directory.mkdir(parents=True)
    upstream = tools["upstream"][ref]
    base = projection["baseIri"]
    up_base = str(dict(upstream.namespaces())[""])
    ours = turtle_graph(data)
    mapped = validators.map_graph(ours, base, up_base, validators.ontology_iri(ours), validators.ontology_iri(upstream))
    mapped_ttl = mapped.serialize(format="turtle", encoding="utf-8")
    gufo_ttl, shapes_ttl, oracle = tools["gufo"], tools["shapes"], tools["oracles"][expected["oracleCaseRef"]]
    diff = validators.classify(ref, not case["expectedValid"], upstream, mapped, tools["reviewed"])
    diff = validators.refine(diff, upstream, mapped, args, gufo_ttl, mapped_ttl, directory / "refine")
    (directory / "mapped.ttl").write_bytes(mapped_ttl)
    write(directory / "classified-differences.json", diff)
    py = validators.shacl(data, gufo_ttl, shapes_ttl)
    jena = validators.shacl_jena(args, directory, ref, data, gufo_ttl, shapes_ttl)
    owl_dir = directory / "owl"
    owl_dir.mkdir()
    owl = validators.owl_check(mapped_ttl, gufo_ttl, owl_dir, args.owlready_java)
    our_terms = validators.example_terms(mapped, up_base)
    up_terms = validators.example_terms(upstream, up_base)
    applicable = [claim for claim in oracle["entailments"] if validators.in_scope(
        [claim["subject"], claim["object"]], up_base, our_terms, up_terms)]
    query_rows = {
        query["name"]: sorted(
            tuple(term.n3() if term is not None else "" for term in row)
            for row in mapped.query(query["text"])
        )
        for query in oracle["queries"]
    }
    result = dict(status=guarded_verdict, iriMapping=dict(ontograph=base, upstream=up_base),
                  gufoshapes=py, gufoshapesJena=jena, gufoshapesEnginesAgree=validators.jena_agrees(jena, py),
                  owl=owl, oracleEntailments=validators.entailments_cli(args, mapped_ttl, gufo_ttl, owl_dir, applicable),
                  oracleEntailmentsOutOfScope=[claim for claim in oracle["entailments"] if claim not in applicable],
                  oracleQueries=validators.queries(mapped_ttl, oracle, up_base, our_terms, up_terms, diff),
                  queryRows=query_rows)
    context = dict(ours=mapped, up=upstream, our_terms=nine1.graph_terms(mapped),
                   up_terms=nine1.graph_terms(upstream), gufo_ttl=gufo_ttl,
                   owlready_java=args.owlready_java, expected=expected)
    observed, differences = nine1.compare_case(ref, expected, result, diff, rules, outside, context)
    write(directory / "observed.json", result)
    write(directory / "expectation-comparison.json", dict(observed=observed, differences=differences))
    return dict(passed=all(difference["explainedBy"] for difference in differences), observed=observed,
                differences=differences, inputSha256=sha(data), queryRowsSha256=sha(
                    json.dumps(query_rows, sort_keys=True).encode("utf-8")))


def run_case(args, out, standards_root, tools, case, expected, c2_digest):
    binary = args.binary
    ref = case["caseRef"]
    directory = out / ref
    directory.mkdir()
    operations, failures = [], []
    record = dict(caseRef=ref, expectedValid=case["expectedValid"], operations=operations, failures=failures,
                  projectedValidation="not-run", readmittedValidation="not-run", readmission="not-run",
                  candidateReplayMatches="not-run", rdfComparison="not-run")
    model = read_binding(case["model"])
    instances = read_binding(case["instances"])
    record["inputs"] = {key: case[key] for key in ("model", "instances")}
    options = dict(profileRef="ontograph.gufo.ontouml-examples.v1", iriPolicy="name",
                   enforceRules=True, constructProfile="NINE-1")
    request = dict(modelSource=model.decode("utf-8"), instanceSource=instances.decode("utf-8"), options=options)
    guarded = invoke(binary, directory, "guarded", "ontouml-gufo-project", request, operations)
    if guarded is None:
        failures.append("N2-PROJECTION-COMMAND")
    else:
        actual = sorted({finding["ruleId"] for finding in guarded["findings"] if finding["severity"] == "error"})
        rules = expected["ufoRules"]
        guard_status = "projected" if expected["expectedValid"] else "rejected"
        record["guard"] = dict(status=guarded["status"], expectedStatus=guard_status, ruleIds=actual,
                               expectedRuleIds=sorted(rules["expected"]), hasTurtle=guarded["turtle"] is not None)
        if guarded["status"] != guard_status or actual != sorted(rules["expected"]):
            failures.append("N2-SOURCE-VERDICT")
        if (guarded["turtle"] is not None) != case["expectedValid"]:
            failures.append("N2-GUARD-GRAPH")
        if any(finding["severity"] in ("outside-profile", "unsupported") for finding in guarded["findings"]):
            failures.append("N2-OUTSIDE-PROFILE")
    projected = guarded
    if not case["expectedValid"]:
        options["enforceRules"] = False
        projected = invoke(binary, directory, "diagnostic", "ontouml-gufo-project", request, operations)
    if not projected or not isinstance(projected.get("turtle"), str):
        failures.append("N2-PROJECTION-NO-TURTLE")
        return record

    turtle = projected["turtle"].encode("utf-8")
    digest = sha(turtle)
    (directory / "projected.ttl").write_bytes(turtle)
    record["projection"] = dict(turtleSha256=digest, frozenC2TurtleSha256=c2_digest,
                                frozenC2BytesMatch=digest == c2_digest, triples=projected["tripleCount"])
    if not case["expectedValid"]:
        diagnostic_rules = {finding["ruleId"] for finding in projected["findings"] if finding["severity"] == "error"}
        if projected["status"] != "projected-with-findings" or diagnostic_rules != set(expected["ufoRules"]["expected"]):
            failures.append("N2-DIAGNOSTIC-PROJECTION-VERDICT")
    if digest != c2_digest or digest != projected["graphDigest"]:
        failures.append("N2-PROJECTED-DIGEST")
    if projected["modelDigest"] != sha(model) or projected["instanceDigest"] != sha(instances):
        failures.append("N2-SOURCE-BINDING")
    if any(finding["severity"] in ("outside-profile", "unsupported") for finding in projected["findings"]):
        failures.append("N2-OUTSIDE-PROFILE-DIAGNOSTIC")
    source_model, source_instances = json.loads(model), json.loads(instances)
    original = turtle_graph(turtle)
    record["declaredLossOccurrences"] = source_losses(source_model, source_instances, projected)
    record["crosswalkValid"] = crosswalk_ok(projected, source_model, source_instances, original)
    if not record["crosswalkValid"]:
        failures.append("N2-CROSSWALK")
    admitted = invoke(binary, directory, "admit", "gufo-source-admit",
                      dict(source=projected["turtle"], expectedDigest=digest), operations)
    if admitted is None:
        failure = "N2-READMISSION-REFUSED-OR-UNAVAILABLE"
        error = (directory / "admit/stderr.txt").read_bytes()
        if error:
            try:
                diagnostic = json.loads(error)
            except ValueError:
                diagnostic = {"raw": error.decode("utf-8", "replace")}
            record["admissionDiagnostic"] = diagnostic
            if diagnostic.get("category") == "unsupported" and "owl#minQualifiedCardinality" in diagnostic.get("message", ""):
                failure = "N2-UNSUPPORTED-QUALIFIED-LOWER-BOUND"
                record["blockedAssertions"] = [
                    dict(classIris=sorted(str(iri) for iri in original.subjects(RDFS.subClassOf, restriction)),
                         propertyIris=sorted(str(iri) for iri in original.objects(restriction, OWL.onProperty)),
                         qualifierIris=sorted(str(iri) for iri in original.objects(restriction, OWL.onClass)),
                         predicate=str(OWL.minQualifiedCardinality), value=literal.n3())
                    for restriction, literal in original.subject_objects(OWL.minQualifiedCardinality)
                ]
        record["readmission"] = "failed"
        failures.append(failure)
    else:
        readmitted_ops(admitted, binary, directory, operations, failures, record, original, projected, turtle)
    verify_standards(args, standards_root, tools, case, expected, guarded, projected, turtle, admitted, record)
    record["passed"] = not failures
    return record


def readmitted_ops(admitted, binary, directory, operations, failures, record, original, projected, turtle):
    digest = sha(turtle)
    candidate = admitted["candidate"]
    emitted = admitted["graph"].encode("utf-8")
    (directory / "readmitted.ttl").write_bytes(emitted)
    record["readmission"] = dict(candidateDigest=admitted["candidateDigest"],
                                 sourceDigest=candidate["sourceDigest"], graphSha256=sha(emitted),
                                 sourceAssertions=candidate["sourceAssertionCount"],
                                 semanticLimits=admitted["semanticLimits"])
    if (candidate["sourceDigest"] != digest or candidate["sourceBytes"] != len(turtle)
            or sha(emitted) != admitted["graphDigest"]
            or admitted["canonicalStateMutated"] or admitted["sourceMutated"]):
        failures.append("N2-ADMISSION-BINDING")
    emitted_graph = turtle_graph(emitted)
    record["rdfComparison"] = comparison(original, emitted_graph)
    if not record["rdfComparison"]["equivalent"]:
        failures.append("N2-RDF-DIVERGENCE")
    if len(original) != projected["tripleCount"] or len(original) != candidate["sourceAssertionCount"]:
        failures.append("N2-ASSERTION-COUNT")
    replay = invoke(binary, directory, "replay", "gufo-source-admit",
                    dict(candidate=candidate, expectedCandidateDigest=admitted["candidateDigest"]), operations)
    record["candidateReplayMatches"] = replay == admitted
    if replay != admitted:
        failures.append("N2-CANDIDATE-REPLAY")


def verify_standards(args, workspace, tools, case, expected, guarded, projected, turtle, admitted, record):
    # Match the frozen NINE-1 tool pipeline for standards checks. RDF transport
    # is compared separately with exact lexical forms before these checks.
    rdflib.NORMALIZE_LITERALS = True
    failures = record["failures"]
    try:
        rules = nine1.rule_report(args.binary, case["model"]["path"])
        outside = sum(item["ruleId"] == "OG-PROFILE-OUTSIDE" for item in projected["findings"])
        for key, data in (("projectedValidation", turtle), ("readmittedValidation", admitted["graph"].encode() if admitted else None)):
            if data is None:
                continue
            record[key] = standards(args, workspace, case, expected, tools, rules, outside,
                                    guarded["status"] if guarded else "missing-guard", projected, data, key)
            if not record[key]["passed"]:
                failures.append("N2-STANDARDS-EXPECTATION")
        if admitted is not None:
            before, after = record["projectedValidation"], record["readmittedValidation"]
            keys = ("observed", "differences", "queryRowsSha256")
            record["standardsObservationsMatch"] = all(before[key] == after[key] for key in keys)
            if not record["standardsObservationsMatch"]:
                failures.append("N2-STANDARDS-DIVERGENCE")
    except (KeyError, OSError, TypeError, RuntimeError, ValueError, subprocess.SubprocessError) as exc:
        record["standardsError"] = f"{type(exc).__name__}: {exc}"
        failures.append("N2-STANDARDS-EXECUTION-ERROR")
    finally:
        rdflib.NORMALIZE_LITERALS = False


def checked_tools(args, profile, expected, workspace):
    if (pyshacl.__version__ != profile["tools"]["shacl"]["version"]
            or str(owlready2.VERSION) != profile["tools"]["owlReasoner"]["version"]
            or rdflib.__version__ != "7.6.0"):
        raise ValueError("installed Python tool versions differ from the frozen profile")
    java_versions = {key: nine1.tool_version(getattr(args, key)) for key in ("java", "jena_java", "owlready_java")}
    for key, version in {"java": "17.0.6", "jena_java": "21.0.7", "owlready_java": "25.0.1"}.items():
        if f'"{version}"' not in java_versions[key]:
            raise ValueError(f"{key}: {java_versions[key]} differs from recorded Java {version}")
    pins = profile["pins"]["gufo"]
    gufo_ttl, shapes_ttl = [
        checked(validators.git_show(args.gufo, pins["commit"], pins[key]["path"]),
                pins[key]["sha256"], pins[key]["path"]) for key in ("ontology", "gufoshapes")
    ]
    reviewed = json.loads(read_binding(expected["inputs"]["classifiedDifferences"]))["entries"]
    manifest = json.loads(read_binding(expected["inputs"]["cases"]))["cases"]
    oracles = json.loads(read_binding(expected["inputs"]["oracles"]))["cases"]
    upstream = {}
    upstream_digests = {}
    for case in manifest:
        ref = case["caseRef"]
        turtle = validators.git_show(args.gufo, pins["commit"], case["upstream"]["comparisonOnly"])
        upstream[ref] = turtle_graph(turtle)
        upstream_digests[ref] = sha(turtle)

    jena_binding = profile["tools"]["shaclSecondEngine"]["pin"]
    jena_bytes = read_binding(jena_binding)
    jena_pin = json.loads(jena_bytes)
    normalizer = {
        key: jena_pin["normalizationQuery"][key] for key in ("path", "sha256")
    }
    normalizer["sha256"] = "sha256:" + normalizer["sha256"]
    for binding in (jena_binding, normalizer):
        target = workspace / binding["path"]
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(read_binding(binding))
    validators.ROOT = workspace
    bridge = ROOT / "fixtures/gufo-interoperability/full-reasoner/tool-pin.v1.json"
    bridge_pin = json.loads(bridge.read_bytes())
    checked((args.tools / bridge_pin["bridge"]["file"]).read_bytes(),
            "sha256:" + bridge_pin["bridge"]["sha256"], "prepared full-OWL bridge")
    for item in bridge_pin["jars"]:
        checked((args.tools / "pellet" / item["file"]).read_bytes(), "sha256:" + item["sha256"], item["file"])
    inventory = dict(pyshacl=pyshacl.__version__, owlready2=str(owlready2.VERSION),
                     rdflib=rdflib.__version__, java=java_versions, gufoCommit=pins["commit"],
                     gufoSha256=sha(gufo_ttl), gufoshapesSha256=sha(shapes_ttl),
                     upstreamComparisonDigests=upstream_digests, jenaPinSha256=sha(jena_bytes),
                     fullOwlPinSha256=sha(bridge.read_bytes()),
                     javaBinarySha256={key: sha(getattr(args, key).read_bytes()) for key in java_versions})
    return dict(gufo=gufo_ttl, shapes=shapes_ttl, reviewed=reviewed, upstream=upstream,
                oracles={case["caseRef"]: case for case in oracles}, inventory=inventory)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("binary", "archive", "output"):
        parser.add_argument("--" + name, required=True, type=lambda value: Path(value).resolve())
    for name in ("gufo", "java", "tools", "owlready-java", "jena-home", "jena-java"):
        parser.add_argument("--" + name, required=True, type=lambda value: Path(value).resolve())
    args = parser.parse_args()
    out = args.output
    checked(CONTRACT.read_bytes(), CONTRACT_DIGEST, "NINE-2 contract")
    profile = json.loads(checked(PROFILE.read_bytes(), PROFILE_DIGEST, "NINE-1 profile"))
    expected = json.loads(read_binding(profile["expectations"]["file"]))
    for binding in expected["inputs"].values():
        read_binding(binding)
    for binding in (profile["casesFile"], profile["sourceSchema"]["file"], profile["sourceSchema"]["manifest"],
                    profile["constructs"]["constructList"], profile["classifiedDifferences"]["file"],
                    profile["previousVersion"], profile["expectations"]["oracles"]):
        read_binding(binding)
    c2 = {case["caseRef"]: case["run1Sha256"] for case in json.loads(C2.read_bytes())["cases"]}
    expected_cases = {case["caseRef"]: case for case in expected["cases"]}
    report = dict(profileSha256=CONTRACT_DIGEST, nine1ProfileSha256=PROFILE_DIGEST,
                  expectationsSha256=profile["expectations"]["file"]["sha256"], c2ReceiptSha256=sha(C2.read_bytes()),
                  observedAt=datetime.now(ZoneInfo("Australia/Melbourne")).isoformat(),
                  executable=package(args.binary, args.archive), runtime=dict(platform=platform.system(),
                  architecture=platform.machine(), python=platform.python_version(), rdflib=rdflib.__version__),
                  runnerSha256=sha(Path(__file__).read_bytes()), cases=[])
    out.mkdir(parents=True)
    standards_root = out / "standards"
    standards_root.mkdir()
    local_temp = standards_root / ".tmp" / "scratch"
    local_temp.mkdir(parents=True)
    tempfile.tempdir = str(local_temp)
    tools = checked_tools(args, profile, expected, standards_root)
    report["standardsTools"] = tools["inventory"]
    rdflib.NORMALIZE_LITERALS = False
    for case in profile["cases"]:
        ref = case["caseRef"]
        try:
            observed = run_case(args, out, standards_root, tools, case, expected_cases[ref], c2[ref])
        except (KeyError, TypeError, ValueError, rdflib.exceptions.ParserError) as exc:
            observed = dict(caseRef=ref, failures=["N2-OBSERVATION-ERROR"], detail=f"{type(exc).__name__}: {exc}")
        report["cases"].append(observed)
        print(ref, ", ".join(observed["failures"]) or "passed", flush=True)
        write(out / "report.json", report)
    report["summary"] = dict(passed=sum(case.get("passed", False) for case in report["cases"]),
                             failed=sum(not case.get("passed", False) for case in report["cases"]))
    write(out / "report.json", report)
    return int(report["summary"]["failed"] != 0)


if __name__ == "__main__":
    sys.exit(main())
