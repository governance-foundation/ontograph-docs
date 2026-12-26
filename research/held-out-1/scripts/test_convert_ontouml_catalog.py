#!/usr/bin/env python3
"""Tests for scripts/convert_ontouml_catalog.py.

Two modes:

  dev       Round-trip the nine oracle models through an independently built
            nested catalog-form rendering and assert the converted result
            matches the oracle on every field the nested form carries, plus
            schema validation.

  catalog   Convert every model in the catalog snapshot, validate against the
            exchange schema, and cross-check against each model's ontology.ttl.

Run with the plain system python3 (rdflib, jsonschema and PyYAML required).
"""

import argparse
import json
import os
import re
import sys
import tempfile
from pathlib import Path

import jsonschema
import yaml

import rdflib
from rdflib.namespace import RDF

sys.path.insert(0, str(Path(__file__).resolve().parent))

import convert_ontouml_catalog as conv

ROOT = Path(__file__).resolve().parents[1]
SCHEMA_PATH = ROOT / "schemas" / "external" / "ontouml" / "ontouml-schema-v1.0.2.yaml"
ORACLE_DIR = ROOT / "fixtures" / "gufo-examples-ontouml"
DEFAULT_CATALOG = ROOT / ".tmp" / "catalog"

ORACLE_MODELS = [
    "01-endurant-types",
    "02-objects-and-parts",
    "03-qualities",
    "04-relators",
    "05-events",
    "06-situations",
    "07-higher-order-types",
    "invalid-01-endurant-types",
    "invalid-07-higher-order-types",
]

ONTOUML = rdflib.Namespace("https://w3id.org/ontouml#")

DOCUMENTED_DEFAULTS = {
    "modified": None,
    "alternativeNames": [],
    "editorialNotes": [],
    "creators": [],
    "contributors": [],
}


def load_schema():
    with open(SCHEMA_PATH) as handle:
        return yaml.safe_load(handle)


def schema_errors(model, schema):
    validator = jsonschema.Draft202012Validator(schema)
    return list(validator.iter_errors(model))


def camel_case(value):
    parts = [p for p in re.split(r"[^A-Za-z0-9]+", value) if p]
    if not parts:
        return value
    out = parts[0][0].lower() + parts[0][1:]
    for part in parts[1:]:
        out += part[0].upper() + part[1:]
    return out


def normalize_cardinality(value):
    if value is None:
        return None
    if value == "*":
        return "0..*"
    if value.isdigit():
        return "%s..%s" % (value, value)
    return value


# --- dev mode: independent nested rendering of an oracle model ----------------

def _nested_name(exchange_value):
    if exchange_value is None:
        return None
    return exchange_value.get("en")


def _ref_type(element_map, element_id):
    kind = element_map[element_id]["type"]
    return "Relation" if kind in ("BinaryRelation", "NaryRelation") else kind


def _nested_property_assignments(element):
    return element.get("customProperties") or None


def render_nested(oracle):
    element_map = {e["id"]: e for e in oracle["elements"]}

    def nested_property(prop_id):
        prop = element_map[prop_id]
        prop_type = prop.get("propertyType")
        return {
            "id": prop["id"],
            "name": _nested_name(prop.get("name")),
            "description": _nested_name(prop.get("description")),
            "type": "Property",
            "propertyAssignments": _nested_property_assignments(prop),
            "stereotype": prop.get("stereotype"),
            "isDerived": prop.get("isDerived"),
            "isReadOnly": prop.get("isReadOnly"),
            "isOrdered": prop.get("isOrdered"),
            "cardinality": prop.get("cardinality"),
            "propertyType": (
                {"id": prop_type, "type": _ref_type(element_map, prop_type)}
                if prop_type else None
            ),
            "subsettedProperties": [
                {"id": pid, "type": "Property"} for pid in prop.get("subsettedProperties", [])
            ],
            "redefinedProperties": [
                {"id": pid, "type": "Property"} for pid in prop.get("redefinedProperties", [])
            ],
            "aggregationKind": prop.get("aggregationKind"),
        }

    def nested_literal(literal_id):
        literal = element_map[literal_id]
        return {
            "id": literal["id"],
            "name": _nested_name(literal.get("name")),
            "description": _nested_name(literal.get("description")),
            "type": "Literal",
            "propertyAssignments": _nested_property_assignments(literal),
        }

    def nested_class(element):
        return {
            "id": element["id"],
            "name": _nested_name(element.get("name")),
            "description": _nested_name(element.get("description")),
            "type": "Class",
            "propertyAssignments": _nested_property_assignments(element),
            "stereotype": element.get("stereotype"),
            "isAbstract": element.get("isAbstract"),
            "isDerived": element.get("isDerived"),
            "properties": [nested_property(pid) for pid in element.get("properties", [])],
            "isExtensional": None,
            "isPowertype": element.get("isPowertype"),
            "order": element.get("order"),
            "literals": [nested_literal(lid) for lid in element.get("literals", [])],
            "restrictedTo": element.get("restrictedTo"),
        }

    def nested_relation(element):
        return {
            "id": element["id"],
            "name": _nested_name(element.get("name")),
            "description": _nested_name(element.get("description")),
            "type": "Relation",
            "propertyAssignments": _nested_property_assignments(element),
            "stereotype": element.get("stereotype"),
            "isAbstract": element.get("isAbstract"),
            "isDerived": element.get("isDerived"),
            "properties": [nested_property(pid) for pid in element.get("properties", [])],
        }

    def nested_generalization(element):
        return {
            "id": element["id"],
            "name": _nested_name(element.get("name")),
            "description": _nested_name(element.get("description")),
            "type": "Generalization",
            "propertyAssignments": _nested_property_assignments(element),
            "general": {"id": element["general"], "type": _ref_type(element_map, element["general"])},
            "specific": {"id": element["specific"], "type": _ref_type(element_map, element["specific"])},
        }

    def nested_generalization_set(element):
        return {
            "id": element["id"],
            "name": _nested_name(element.get("name")),
            "description": _nested_name(element.get("description")),
            "type": "GeneralizationSet",
            "propertyAssignments": _nested_property_assignments(element),
            "isDisjoint": element.get("isDisjoint"),
            "isComplete": element.get("isComplete"),
            "categorizer": (
                {"id": element["categorizer"], "type": _ref_type(element_map, element["categorizer"])}
                if element.get("categorizer") else None
            ),
            "generalizations": [
                {"id": gid, "type": "Generalization"} for gid in element.get("generalizations", [])
            ],
        }

    owned = set()
    for element in oracle["elements"]:
        if element["type"] == "Class":
            owned.update(element.get("properties", []))
            owned.update(element.get("literals", []))
        elif element["type"] in ("BinaryRelation", "NaryRelation"):
            owned.update(element.get("properties", []))

    contents = []
    for element in oracle["elements"]:
        if element["id"] in owned:
            continue
        kind = element["type"]
        if kind == "Class":
            contents.append(nested_class(element))
        elif kind in ("BinaryRelation", "NaryRelation"):
            contents.append(nested_relation(element))
        elif kind == "Generalization":
            contents.append(nested_generalization(element))
        elif kind == "GeneralizationSet":
            contents.append(nested_generalization_set(element))
        else:
            raise AssertionError("unexpected top-level element type %r" % kind)

    return {
        "id": oracle["id"],
        "name": _nested_name(oracle.get("name")),
        "description": _nested_name(oracle.get("description")),
        "type": "Project",
        "model": {
            "id": oracle["id"] + "_root",
            "name": _nested_name(oracle.get("name")),
            "description": None,
            "type": "Package",
            "propertyAssignments": None,
            "contents": contents,
        },
        "diagrams": [],
    }


# --- field comparison for dev mode ------------------------------------------

def element_field_errors(converted, oracle):
    errors = []

    def check(field):
        if converted.get(field) != oracle.get(field):
            errors.append((field, converted.get(field), oracle.get(field)))

    check("type")
    check("created")
    check("name")
    check("description")
    check("customProperties")
    kind = oracle["type"]
    if kind == "Class":
        for field in ("stereotype", "isDerived", "isAbstract", "properties",
                      "literals", "restrictedTo", "isPowertype", "order"):
            check(field)
    elif kind in ("BinaryRelation", "NaryRelation"):
        for field in ("stereotype", "isDerived", "isAbstract", "properties"):
            check(field)
    elif kind == "Property":
        for field in ("stereotype", "isDerived", "subsettedProperties",
                      "redefinedProperties", "aggregationKind", "cardinality",
                      "isOrdered", "isReadOnly", "propertyType"):
            check(field)
    elif kind == "Generalization":
        for field in ("general", "specific"):
            check(field)
    elif kind == "GeneralizationSet":
        for field in ("isDisjoint", "isComplete", "generalizations", "categorizer"):
            check(field)
    return errors


def assert_documented_defaults(project):
    problems = []
    for field, default in DOCUMENTED_DEFAULTS.items():
        if project.get(field) != default:
            problems.append("project.%s = %r, expected %r" % (field, project.get(field), default))
    for index, element in enumerate(project["elements"]):
        for field, default in DOCUMENTED_DEFAULTS.items():
            if element.get(field) != default:
                problems.append(
                    "elements[%d].%s = %r, expected %r"
                    % (index, field, element.get(field), default)
                )
    return problems


def run_dev(schema):
    failures = []
    for model_name in ORACLE_MODELS:
        oracle_path = ORACLE_DIR / model_name / "model.json"
        oracle = json.loads(oracle_path.read_text(encoding="utf-8"))
        nested = render_nested(oracle)
        converted, _report = conv.convert(nested, created=oracle["created"])
        converted_by_id = {e["id"]: e for e in converted["elements"]}
        oracle_by_id = {e["id"]: e for e in oracle["elements"]}

        case_errors = []
        if set(converted_by_id) != set(oracle_by_id):
            case_errors.append(
                "element id set mismatch: missing=%s extra=%s"
                % (sorted(set(oracle_by_id) - set(converted_by_id)),
                   sorted(set(converted_by_id) - set(oracle_by_id)))
            )
        for element_id, oracle_element in oracle_by_id.items():
            converted_element = converted_by_id.get(element_id)
            if converted_element is None:
                continue
            for error in element_field_errors(converted_element, oracle_element):
                case_errors.append("%s.%s: %r != %r" % (element_id, error[0], error[1], error[2]))

        for field in ("id", "created", "name", "description", "type", "root"):
            if converted.get(field) != oracle.get(field):
                case_errors.append(
                    "project.%s: %r != %r" % (field, converted.get(field), oracle.get(field))
                )

        case_errors.extend(assert_documented_defaults(converted))

        schema_problems = schema_errors(converted, schema)
        if schema_problems:
            case_errors.append(
                "schema violations: %s"
                % "; ".join("%s: %s" % (e.json_path, e.message) for e in schema_problems[:5])
            )

        if case_errors:
            failures.append((model_name, case_errors))
            print("DEV %-32s FAIL (%d error(s))" % (model_name, len(case_errors)))
            for error in case_errors:
                print("     - %s" % error)
        else:
            print("DEV %-32s PASS (%d elements)" % (model_name, len(oracle["elements"])))

    if failures:
        print("DEV FAIL %d/%d" % (len(ORACLE_MODELS) - len(failures), len(ORACLE_MODELS)))
        return 1
    print("DEV PASS %d/%d" % (len(ORACLE_MODELS), len(ORACLE_MODELS)))
    return 0


# --- catalog mode ------------------------------------------------------------

def parse_ttl(ttl_path):
    graph = rdflib.Graph()
    graph.parse(str(ttl_path), format="turtle")
    namespace = None
    for prefix, uri in graph.namespaces():
        if prefix == "":
            namespace = str(uri)

    def local(uri):
        text = str(uri)
        if namespace and text.startswith(namespace):
            return text[len(namespace):]
        return text.rsplit("#", 1)[-1]

    def boolean(literal):
        if literal is None:
            return None
        return literal.toPython()

    classes = {}
    relations = {}
    properties = {}
    generalizations = {}
    flags = {}
    for subject in graph.subjects(RDF.type, ONTOUML.Class):
        element_id = local(subject)
        stereotype = graph.value(subject, ONTOUML.stereotype)
        classes[element_id] = local(stereotype) if stereotype else None
        flags[element_id] = (
            boolean(graph.value(subject, ONTOUML.isAbstract)),
            boolean(graph.value(subject, ONTOUML.isDerived)),
        )
    for subject in graph.subjects(RDF.type, ONTOUML.Relation):
        element_id = local(subject)
        stereotype = graph.value(subject, ONTOUML.stereotype)
        relations[element_id] = local(stereotype) if stereotype else None
        flags[element_id] = (
            boolean(graph.value(subject, ONTOUML.isAbstract)),
            boolean(graph.value(subject, ONTOUML.isDerived)),
        )
    for subject in graph.subjects(RDF.type, ONTOUML.Property):
        element_id = local(subject)
        cardinality_node = graph.value(subject, ONTOUML.cardinality)
        value = None
        if cardinality_node is not None:
            raw = graph.value(cardinality_node, ONTOUML.cardinalityValue)
            value = str(raw) if raw is not None else None
        properties[element_id] = value
    for subject in graph.subjects(RDF.type, ONTOUML.Generalization):
        element_id = local(subject)
        general = graph.value(subject, ONTOUML.general)
        specific = graph.value(subject, ONTOUML.specific)
        generalizations[element_id] = (
            local(general) if general else None,
            local(specific) if specific else None,
        )
    return classes, relations, properties, generalizations, flags


def output_maps(project):
    classes = {}
    relations = {}
    properties = {}
    generalizations = {}
    flags = {}
    for element in project["elements"]:
        kind = element["type"]
        if kind == "Class":
            classes[element["id"]] = element.get("stereotype")
            flags[element["id"]] = (element.get("isAbstract"), element.get("isDerived"))
        elif kind in ("BinaryRelation", "NaryRelation"):
            relations[element["id"]] = element.get("stereotype")
            flags[element["id"]] = (element.get("isAbstract"), element.get("isDerived"))
        elif kind == "Property":
            properties[element["id"]] = element.get("cardinality")
        elif kind == "Generalization":
            generalizations[element["id"]] = (element.get("general"), element.get("specific"))
    return classes, relations, properties, generalizations, flags


def cross_check(output, ttl):
    out_classes, out_relations, out_props, out_gens, out_flags = output
    ttl_classes, ttl_relations, ttl_props, ttl_gens, ttl_flags = ttl
    mismatches = []

    for element_id, stereotype in out_classes.items():
        ttl_stereotype = ttl_classes.get(element_id)
        if ttl_stereotype is None and stereotype is None:
            continue
        if stereotype is None and ttl_stereotype is not None:
            mismatches.append(("class-stereotype", element_id, stereotype, ttl_stereotype))
        elif ttl_stereotype is None:
            mismatches.append(("class-missing-in-ttl", element_id))
        elif camel_case(stereotype) != ttl_stereotype:
            mismatches.append(("class-stereotype", element_id, stereotype, ttl_stereotype))
    for element_id in ttl_classes:
        if element_id not in out_classes:
            mismatches.append(("class-missing-in-output", element_id))

    for element_id, stereotype in out_relations.items():
        ttl_stereotype = ttl_relations.get(element_id)
        if ttl_stereotype is None and stereotype is None:
            continue
        if stereotype is None and ttl_stereotype is not None:
            mismatches.append(("relation-stereotype", element_id, stereotype, ttl_stereotype))
        elif ttl_stereotype is None:
            mismatches.append(("relation-missing-in-ttl", element_id))
        elif camel_case(stereotype) != ttl_stereotype:
            mismatches.append(("relation-stereotype", element_id, stereotype, ttl_stereotype))
    for element_id in ttl_relations:
        if element_id not in out_relations:
            mismatches.append(("relation-missing-in-output", element_id))

    for element_id, cardinality in out_props.items():
        if cardinality is None:
            continue
        expected = normalize_cardinality(cardinality)
        ttl_value = ttl_props.get(element_id)
        if ttl_value is None:
            mismatches.append(("property-cardinality-missing-in-ttl", element_id, expected))
        elif ttl_value != expected:
            mismatches.append(("property-cardinality", element_id, expected, ttl_value))
    for element_id in ttl_props:
        if element_id not in out_props:
            mismatches.append(("property-missing-in-output", element_id))

    for element_id, (general, specific) in out_gens.items():
        ttl_pair = ttl_gens.get(element_id)
        if ttl_pair is None:
            mismatches.append(("generalization-missing-in-ttl", element_id))
        elif ttl_pair != (general, specific):
            mismatches.append(("generalization", element_id, (general, specific), ttl_pair))
    for element_id in ttl_gens:
        if element_id not in out_gens:
            mismatches.append(("generalization-missing-in-output", element_id))

    for element_id, (is_abstract, is_derived) in out_flags.items():
        ttl_flags_value = ttl_flags.get(element_id)
        if ttl_flags_value is None:
            continue
        ttl_abstract, ttl_derived = ttl_flags_value
        if is_abstract is not None and ttl_abstract is not None and is_abstract != ttl_abstract:
            mismatches.append(("isAbstract", element_id, is_abstract, ttl_abstract))
        if is_derived is not None and ttl_derived is not None and is_derived != ttl_derived:
            mismatches.append(("isDerived", element_id, is_derived, ttl_derived))

    return mismatches


def run_catalog(schema, catalog):
    catalog = Path(catalog)
    models_dir = catalog / "models"
    if not models_dir.is_dir():
        print("CATALOG directory not found: %s" % models_dir)
        return 2

    model_names = sorted(
        name for name in os.listdir(models_dir)
        if (models_dir / name / "ontology.json").is_file()
    )

    converted_count = 0
    schema_valid_count = 0
    ttl_consistent_count = 0
    failed_closed = []

    for name in model_names:
        model_dir = models_dir / name
        ontology_path = model_dir / "ontology.json"
        ttl_path = model_dir / "ontology.ttl"
        raw = ontology_path.read_bytes()
        try:
            nested = json.loads(raw.decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            failed_closed.append((name, "json parse: %s" % exc))
            print("CATALOG %-40s FAIL-CLOSED (%s)" % (name, exc))
            continue

        try:
            created, _created_source = conv.resolve_created(
                None, str(model_dir / "metadata.yaml"), str(ontology_path)
            )
            project, _report = conv.convert(nested, created)
        except conv.ConversionError as exc:
            failed_closed.append((name, str(exc)))
            print("CATALOG %-40s FAIL-CLOSED (%s)" % (name, exc))
            continue

        converted_count += 1

        schema_problems = schema_errors(project, schema)
        schema_ok = not schema_problems
        if schema_ok:
            schema_valid_count += 1

        mismatches = []
        if ttl_path.is_file():
            try:
                ttl = parse_ttl(ttl_path)
                mismatches = cross_check(output_maps(project), ttl)
            except Exception as exc:  # noqa: BLE001
                mismatches = [("ttl-parse-error", str(exc))]
        else:
            mismatches = [("ttl-missing", None)]

        ttl_ok = not mismatches
        if ttl_ok:
            ttl_consistent_count += 1

        status = []
        status.append("converted")
        status.append("schema %s" % ("ok" if schema_ok else "FAIL"))
        status.append("ttl %s" % ("ok" if ttl_ok else "%d mismatch(es)" % len(mismatches)))
        print("CATALOG %-40s %s" % (name, " / ".join(status)))
        if mismatches:
            for mismatch in mismatches[:3]:
                print("     - %r" % (mismatch,))

    if failed_closed:
        print("CATALOG models that failed closed:")
        for name, reason in failed_closed:
            print("  %-40s %s" % (name, reason))

    print(
        "CATALOG %d converted, %d schema-valid, %d ttl-consistent (of %d models)"
        % (converted_count, schema_valid_count, ttl_consistent_count, len(model_names))
    )
    return 0


def run_unit_checks():
    failures = []

    def expect_conversion_error(label, nested, created="2024"):
        try:
            conv.convert(nested, created=created)
            failures.append("%s: expected ConversionError, got success" % label)
        except conv.ConversionError:
            pass

    duplicate = {
        "id": "p1",
        "type": "Project",
        "name": "dup",
        "model": {
            "id": "root",
            "type": "Package",
            "contents": [
                {"id": "c1", "type": "Class", "stereotype": "kind",
                 "properties": [], "literals": []},
                {"id": "c1", "type": "Class", "stereotype": "kind",
                 "properties": [], "literals": []},
            ],
        },
    }
    expect_conversion_error("duplicate full element", duplicate)

    ref_then_full = {
        "id": "p2",
        "type": "Project",
        "model": {
            "id": "root2",
            "type": "Package",
            "contents": [
                {"id": "r1", "type": "Relation"},
                {"id": "r1", "type": "Relation", "properties": [
                    {"id": "e1", "type": "Property", "propertyType":
                     {"id": "c1", "type": "Class"}},
                    {"id": "e2", "type": "Property", "propertyType":
                     {"id": "c2", "type": "Class"}},
                ]},
            ],
        },
    }
    try:
        project, _report = conv.convert(ref_then_full, created="2024")
        ids = [e["id"] for e in project["elements"]]
        if ids.count("r1") != 1:
            failures.append("reference stub + full element: expected one 'r1' element")
    except conv.ConversionError as exc:
        failures.append("reference stub + full element raised: %s" % exc)

    with tempfile.TemporaryDirectory() as tmp:
        no_issued = Path(tmp) / "metadata.yaml"
        no_issued.write_text("title: x\n", encoding="utf-8")
        try:
            conv.resolve_created(None, str(no_issued), str(Path(tmp) / "ontology.json"))
            failures.append("missing issued with no --created: expected ConversionError")
        except conv.ConversionError:
            pass

    if failures:
        for failure in failures:
            print("UNIT FAIL: %s" % failure)
        print("UNIT FAIL %d" % len(failures))
        return 1
    print("UNIT PASS")
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("dev")
    cat = sub.add_parser("catalog")
    cat.add_argument("--catalog", default=str(DEFAULT_CATALOG))
    args = parser.parse_args(argv)

    schema = load_schema()
    unit_rc = run_unit_checks()
    if args.command == "dev":
        return run_dev(schema) or unit_rc
    if args.command == "catalog":
        return run_catalog(schema, args.catalog) or unit_rc
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
