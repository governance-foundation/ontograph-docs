#!/usr/bin/env python3
"""Check typed qualified lower-bound re-admission independently using RDFLib."""

import argparse
from dataclasses import dataclass
from datetime import datetime
import hashlib
import json
from pathlib import Path
import re
import subprocess
from zoneinfo import ZoneInfo

import rdflib
from rdflib import BNode, Graph, Literal, URIRef
from rdflib.compare import isomorphic
from rdflib.namespace import OWL, RDF, RDFS, XSD

MIN = OWL.minQualifiedCardinality
REFERENCES = (URIRef, BNode)
EXPECTED_COUNTS = {
    "01-endurant-types": 0,
    "02-objects-and-parts": 0,
    "03-qualities": 1,
    "04-relators": 1,
    "05-events": 0,
    "06-situations": 0,
    "07-higher-order-types": 0,
    "invalid-01-endurant-types": 0,
    "invalid-07-higher-order-types": 0,
}


def digest(data):
    return "sha256:" + hashlib.sha256(data).hexdigest()


@dataclass(frozen=True)
class LowerBound:
    node: URIRef | BNode
    property: URIRef | BNode
    qualifier: URIRef | BNode
    literal: Literal

    def triples(self):
        return (
            (self.node, RDF.type, OWL.Restriction),
            (self.node, OWL.onProperty, self.property),
            (self.node, OWL.onClass, self.qualifier),
            (self.node, MIN, self.literal),
        )


def parse(data):
    return Graph().parse(data=data, format="turtle")


def unique(graph, node, predicate):
    values = tuple(graph.objects(node, predicate))
    if len(values) != 1:
        raise ValueError(f"expected one {predicate} on a qualified lower-bound restriction")
    return values[0]


def admit(graph):
    records = []
    for node in set(graph.subjects(MIN)):
        value = unique(graph, node, MIN)
        property_ref = unique(graph, node, OWL.onProperty)
        qualifier = unique(graph, node, OWL.onClass)
        if ((node, RDF.type, OWL.Restriction) not in graph
                or not isinstance(property_ref, REFERENCES)
                or not isinstance(qualifier, REFERENCES)):
            raise ValueError("qualified lower bound requires a restriction, property and class")
        if any((node, predicate, None) in graph for predicate in (OWL.qualifiedCardinality, OWL.someValuesFrom)):
            raise ValueError("qualified lower bound conflicts with another restriction form")
        if not isinstance(value, Literal) or value.datatype != XSD.nonNegativeInteger or value.language:
            raise ValueError("qualified lower bound requires an xsd:nonNegativeInteger literal")
        lexical = str(value).strip(" \t\r\n")
        if not re.fullmatch(r"[+-]?[0-9]+", lexical) or lexical.startswith("-") and lexical[1:].strip("0"):
            raise ValueError("qualified lower bound has an invalid non-negative integer lexical form")
        records.append(LowerBound(node, property_ref, qualifier, value))
    return records


def view(records, superclasses):
    result = Graph()
    for bound in records:
        for triple in bound.triples():
            result.add(triple)
        for owner in superclasses(bound.node):
            result.add((owner, RDFS.subClassOf, bound.node))
    return result


def reference(text):
    return BNode(text[2:]) if text.startswith("_:") else URIRef(text)


def candidate_view(candidate):
    entities = candidate["entities"]
    records = []
    for identity, entity in entities.items():
        bound = entity.get("minQualifiedCardinality")
        if bound is None:
            continue
        if not entity["restriction"] or bound["language"] is not None:
            raise ValueError("invalid typed lower-bound candidate")
        records.append(LowerBound(
            reference(identity),
            reference(entity["restrictionProperty"]),
            reference(entity["restrictionClass"]),
            Literal(bound["lexical"], datatype=URIRef(bound["datatype"]), normalize=False),
        ))

    def parents(node):
        identity = "_:" + str(node) if isinstance(node, BNode) else str(node)
        return (reference(owner) for owner, item in entities.items() if identity in item["superclasses"])

    return view(records, parents)


def compare(source, rust):
    graph = parse(source)
    records = admit(graph)
    reconstructed = Graph()
    for triple in graph:
        if triple[1] != MIN:
            reconstructed.add(triple)
    for bound in records:
        for triple in bound.triples():
            reconstructed.add(triple)
    expected_view = view(records, lambda node: graph.subjects(RDFS.subClassOf, node))
    candidate_equal = isomorphic(expected_view, candidate_view(rust["candidate"]))
    replay_equal = isomorphic(reconstructed, parse(rust["graph"]))
    return {
        "count": len(records),
        "lexicalValues": sorted(str(bound.literal) for bound in records),
        "candidateMatches": candidate_equal,
        "emittedGraphMatches": replay_equal,
        "passed": candidate_equal and replay_equal,
    }


CONTROL_PREFIX = b"""@prefix ex: <https://example.invalid/lower-bound#> .
@prefix owl: <http://www.w3.org/2002/07/owl#> .
@prefix xsd: <http://www.w3.org/2001/XMLSchema#> .
ex:p a owl:ObjectProperty . ex:Q a owl:Class .
_:r a owl:Restriction ; owl:onProperty ex:p ;
"""
CONTROLS = (
    ("lexical", b'owl:onClass ex:Q ; owl:minQualifiedCardinality " +001 "^^xsd:nonNegativeInteger .', True),
    ("signed-zero", b'owl:onClass ex:Q ; owl:minQualifiedCardinality "-0"^^xsd:nonNegativeInteger .', True),
    ("negative", b'owl:onClass ex:Q ; owl:minQualifiedCardinality "-1"^^xsd:nonNegativeInteger .', False),
    ("wrong-type", b'owl:onClass ex:Q ; owl:minQualifiedCardinality "1"^^xsd:integer .', False),
    ("missing-class", b'owl:minQualifiedCardinality "1"^^xsd:nonNegativeInteger .', False),
    ("conflicting", b'owl:onClass ex:Q ; owl:minQualifiedCardinality "1"^^xsd:nonNegativeInteger, "2"^^xsd:nonNegativeInteger .', False),
    ("mixed-exact", b'owl:onClass ex:Q ; owl:minQualifiedCardinality "1"^^xsd:nonNegativeInteger ; owl:qualifiedCardinality "1"^^xsd:nonNegativeInteger .', False),
)


def check_control(binary, root, label, suffix, expected):
    directory = root / label
    directory.mkdir(parents=True)
    source = CONTROL_PREFIX + suffix
    try:
        admit(parse(source))
    except ValueError as error:
        python = {"accepted": False, "diagnostic": str(error)}
    else:
        python = {"accepted": True}
    request = {"source": source.decode("utf-8"), "expectedDigest": digest(source)}
    (directory / "request.json").write_text(json.dumps(request), encoding="utf-8")
    result = subprocess.run(
        [str(binary), "--json", "--diagnostic-format", "json", "gufo-source-admit", "request.json"],
        cwd=directory, env={"PATH": "/usr/bin:/bin", "ONTOGRAPH_INPUT_BASE": str(directory),
                            "ONTOGRAPH_PROJECT_ROOT": str(directory)},
        capture_output=True, timeout=120,
    )
    rust = {"accepted": result.returncode == 0, "exitCode": result.returncode,
            "stdoutSha256": digest(result.stdout), "stderrSha256": digest(result.stderr)}
    (directory / "stdout.json").write_bytes(result.stdout)
    (directory / "stderr.txt").write_bytes(result.stderr)
    agreement = compare(source, json.loads(result.stdout)) if rust["accepted"] else None
    result_passed = python["accepted"] == rust["accepted"] == expected and (
        agreement is None or agreement["passed"]
    )
    return {"case": label, "expectedAccepted": expected, "python": python, "rust": rust,
            "comparison": agreement, "passed": result_passed}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--roundtrip", type=Path, required=True)
    parser.add_argument("--binary", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    rdflib.NORMALIZE_LITERALS = False
    binary = args.binary.resolve(strict=True)
    report_bytes = (args.roundtrip / "report.json").read_bytes()
    report = json.loads(report_bytes)
    binary_digest = digest(binary.read_bytes())
    if binary_digest != report["executable"]["binarySha256"]:
        raise ValueError("executable does not match the round-trip receipt")
    cases = report["cases"]
    if sorted(case["caseRef"] for case in cases) != sorted(EXPECTED_COUNTS):
        raise ValueError("round-trip receipt must contain all nine frozen cases exactly once")
    rows = []
    for case in cases:
        name = case["caseRef"]
        directory = args.roundtrip / name
        try:
            source = (directory / "projected.ttl").read_bytes()
            rust_bytes = (directory / "admit/stdout.json").read_bytes()
            expected_source = case["projection"]["turtleSha256"]
            expected_stdout = next(op["stdoutSha256"] for op in case["operations"] if op["label"] == "admit")
            if digest(source) != expected_source or digest(rust_bytes) != expected_stdout:
                raise ValueError("captured observations differ from the round-trip receipt")
            row = compare(source, json.loads(rust_bytes))
            expected_count = EXPECTED_COUNTS[name]
            row["expectedCount"] = expected_count
            row["passed"] &= row["count"] == expected_count
        except (KeyError, StopIteration, TypeError, ValueError, OSError, rdflib.exceptions.ParserError) as error:
            row = {"passed": False, "diagnostic": f"{type(error).__name__}: {error}"}
        rows.append({"case": name, **row})
    args.output.mkdir(parents=True)
    controls = [check_control(binary, args.output, *control) for control in CONTROLS]
    passed = all(row["passed"] for row in rows + controls)
    result = {"purpose": "independent qualified lower-bound parity",
              "observedAtAedt": datetime.now(ZoneInfo("Australia/Melbourne")).isoformat(),
              "sourceCommit": report["executable"]["sourceCommit"], "binarySha256": binary_digest,
              "roundtripReportSha256": digest(report_bytes), "oracleSha256": digest(Path(__file__).read_bytes()),
              "rdflibVersion": rdflib.__version__, "cases": rows, "controls": controls, "passed": passed}
    (args.output / "oracle-report.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(f"{sum(row['passed'] for row in rows)}/{len(rows)} corpus cases, "
          f"{sum(row['passed'] for row in controls)}/{len(controls)} controls")
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
