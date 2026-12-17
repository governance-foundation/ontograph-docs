#!/usr/bin/env python3
"""Convert a nested OntoUML catalog Project (ontology.json) to the exchange 1.0.2 form.

The nested catalog form nests Packages, Classes, Relations, Generalizations,
GeneralizationSets, Properties and Literals inside a Project's ``model``
Package tree. This script flattens that tree into the flat ``elements`` array
of the OntoUML exchange schema (https://w3id.org/ontouml/schema/v1.0.2) and
writes a conversion report that records every piece of source information the
exchange form cannot carry directly.
"""

import argparse
import datetime
import hashlib
import json
import re
import sys
from collections import Counter
from pathlib import Path

import yaml

SCHEMA_VERSION = "ontograph.held-out-1.catalog-conversion-report.v1"

_POINT_IN_TIME_RE = re.compile(
    r"^(?:"
    r"[0-9]{4}"
    r"|[0-9]{4}-(?:1[0-2]|0[1-9]|[0-9])"
    r"|[0-9]{4}-(?:0[1-9]|1[0-2])-(?:0[1-9]|[12][0-9]|3[01])"
    r"|[0-9]{4}-(?:0[1-9]|1[0-2])-(?:0[1-9]|[12][0-9]|3[01])[Tt]"
    r"(?:[0-9]{2}):[0-9]{2}(?::[0-9]{2})?(?:\.[0-9]+)?"
    r"(?:[Zz]|[+-][0-9]{2}:[0-9]{2})?"
    r")$"
)

PROJECT_KEYS = {"id", "name", "description", "type", "model", "diagrams"}
PACKAGE_KEYS = {"id", "name", "description", "type", "propertyAssignments", "contents"}
CLASS_KEYS = {
    "id", "name", "description", "type", "propertyAssignments", "stereotype",
    "isAbstract", "isDerived", "properties", "isExtensional", "isPowertype",
    "order", "literals", "restrictedTo",
}
RELATION_KEYS = {
    "id", "name", "description", "type", "propertyAssignments", "stereotype",
    "isAbstract", "isDerived", "properties",
}
PROPERTY_KEYS = {
    "id", "name", "description", "type", "propertyAssignments", "stereotype",
    "isDerived", "isReadOnly", "isOrdered", "cardinality", "propertyType",
    "subsettedProperties", "redefinedProperties", "aggregationKind",
}
GENERALIZATION_KEYS = {
    "id", "name", "description", "type", "propertyAssignments", "general", "specific",
}
GSET_KEYS = {
    "id", "name", "description", "type", "propertyAssignments", "isDisjoint",
    "isComplete", "categorizer", "generalizations",
}
LITERAL_KEYS = {"id", "name", "description", "type", "propertyAssignments"}


class ConversionError(Exception):
    """Raised when a nested element cannot be converted losslessly (fail closed)."""


def _is_reference(node):
    return isinstance(node, dict) and set(node.keys()) == {"id", "type"}


def _check_keys(node, allowed, element_id):
    for key in node:
        if key not in allowed:
            raise ConversionError(
                "unknown key %r on element %r of type %r" % (key, element_id, node.get("type"))
            )


def _format_point_in_time(value):
    """Return ``value`` as a point-in-time string, or ``None`` if it cannot be."""
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        text = "%04d" % value
    elif isinstance(value, datetime.datetime):
        text = value.isoformat()
    elif isinstance(value, datetime.date):
        text = value.isoformat()
    elif isinstance(value, str):
        text = value.strip()
    else:
        return None
    return text if _POINT_IN_TIME_RE.match(text) else None


def resolve_created(cli_created, metadata_path, input_path):
    """Resolve the ``created`` point-in-time value.

    Precedence: ``--created`` wins; otherwise the model metadata ``issued``
    field; otherwise fail closed. Returns ``(value, source)`` where ``source``
    is ``"cli"`` or ``"catalog-metadata-issued:<basename>"``.
    """
    if cli_created is not None:
        value = _format_point_in_time(cli_created)
        if value is None:
            raise ConversionError(
                "--created value %r is not a valid point-in-time "
                "(year, year-month, date, or date-time)" % cli_created
            )
        return value, "cli"

    meta_path = Path(metadata_path) if metadata_path else None
    if meta_path is None:
        candidate = Path(input_path).with_name("metadata.yaml")
        if candidate.is_file():
            meta_path = candidate
    if meta_path is None:
        raise ConversionError(
            "no --created value given and no metadata.yaml found next to %r; "
            "cannot determine created" % input_path
        )
    try:
        data = yaml.safe_load(meta_path.read_text(encoding="utf-8"))
    except (OSError, yaml.YAMLError) as exc:
        raise ConversionError("cannot read metadata file %r: %s" % (str(meta_path), exc))
    if not isinstance(data, dict) or data.get("issued") is None:
        raise ConversionError(
            "metadata file %r has no 'issued' value and no --created was given" % str(meta_path)
        )
    value = _format_point_in_time(data["issued"])
    if value is None:
        raise ConversionError(
            "metadata file %r 'issued' value %r is not a valid point-in-time"
            % (str(meta_path), data["issued"])
        )
    return value, "catalog-metadata-issued:%s" % meta_path.name


def convert(nested, created, keep_packages=False):
    if not isinstance(nested, dict):
        raise ConversionError("document root is not an object")
    project_id = nested.get("id")
    if not isinstance(project_id, str) or project_id == "":
        raise ConversionError("project id is missing or empty")
    _check_keys(nested, PROJECT_KEYS, project_id)
    if nested.get("type") != "Project":
        raise ConversionError("root type is %r, expected Project" % nested.get("type"))
    model = nested.get("model")
    if not isinstance(model, dict) or model.get("type") != "Package":
        raise ConversionError("project model is missing or not a Package")

    report = {
        "schemaVersion": SCHEMA_VERSION,
        "sourceBasename": None,
        "sourceSha256": None,
        "outputSha256": None,
        "inputElementCounts": {},
        "outputElementCounts": {},
        "emptyName": [],
        "customProperties": [],
        "orderNullReadAsFirstOrder": [],
        "isPowertypeNullReadAsFalse": [],
        "packages": [],
        "diagramsNotCarried": {"count": 0, "ids": []},
        "unrepresentedField": [],
    }
    elements = []
    seen = set()
    input_counts = Counter()
    output_counts = Counter()

    def lang(value, eid, field):
        if value is None:
            return None
        if not isinstance(value, str):
            raise ConversionError("non-string %s on element %r" % (field, eid))
        if value == "":
            report["emptyName"].append({"id": eid, "field": field})
            return None
        return {"en": value}

    def custom_props(node, eid):
        pa = node.get("propertyAssignments")
        if pa is None:
            return {}
        if not isinstance(pa, dict):
            raise ConversionError("propertyAssignments on %r is not an object" % eid)
        report["customProperties"].append({"id": eid, "customProperties": pa})
        return pa

    def ref_id(value, eid, field, nullable=False):
        if value is None:
            if nullable:
                return None
            raise ConversionError("missing %s reference on element %r" % (field, eid))
        if not isinstance(value, dict) or "id" not in value:
            raise ConversionError("invalid %s reference on element %r" % (field, eid))
        rid = value["id"]
        if not isinstance(rid, str) or rid == "":
            raise ConversionError("empty %s reference on element %r" % (field, eid))
        return rid

    def common(node, eid, name, desc, custom):
        return {
            "id": eid,
            "created": created,
            "modified": None,
            "name": name,
            "alternativeNames": [],
            "description": desc,
            "editorialNotes": [],
            "creators": [],
            "contributors": [],
            "customProperties": custom,
        }

    def emit_property(p):
        if _is_reference(p):
            return
        pid = p.get("id")
        if not isinstance(pid, str) or pid == "":
            raise ConversionError("property id is missing or empty")
        if pid in seen:
            raise ConversionError("duplicate element id %r (property emitted more than once)" % pid)
        _check_keys(p, PROPERTY_KEYS, pid)
        seen.add(pid)
        name = lang(p.get("name"), pid, "name")
        desc = lang(p.get("description"), pid, "description")
        cp = custom_props(p, pid)
        el = common(p, pid, name, desc, cp)
        el["type"] = "Property"
        el["stereotype"] = p.get("stereotype")
        el["isDerived"] = p.get("isDerived")
        el["subsettedProperties"] = [
            ref_id(r, pid, "subsettedProperties") for r in (p.get("subsettedProperties") or [])
        ]
        el["redefinedProperties"] = [
            ref_id(r, pid, "redefinedProperties") for r in (p.get("redefinedProperties") or [])
        ]
        el["aggregationKind"] = p.get("aggregationKind")
        el["cardinality"] = p.get("cardinality")
        el["isOrdered"] = p.get("isOrdered")
        el["isReadOnly"] = p.get("isReadOnly")
        el["propertyType"] = ref_id(p.get("propertyType"), pid, "propertyType", nullable=True)
        elements.append(el)
        output_counts["Property"] += 1
        input_counts["Property"] += 1

    def emit_literal(l):
        if _is_reference(l):
            return
        lid = l.get("id")
        if not isinstance(lid, str) or lid == "":
            raise ConversionError("literal id is missing or empty")
        if lid in seen:
            raise ConversionError("duplicate element id %r (literal emitted more than once)" % lid)
        _check_keys(l, LITERAL_KEYS, lid)
        seen.add(lid)
        name = lang(l.get("name"), lid, "name")
        desc = lang(l.get("description"), lid, "description")
        cp = custom_props(l, lid)
        el = common(l, lid, name, desc, cp)
        el["type"] = "Literal"
        elements.append(el)
        output_counts["Literal"] += 1
        input_counts["Literal"] += 1

    def emit_class(c):
        cid = c.get("id")
        if not isinstance(cid, str) or cid == "":
            raise ConversionError("class id is missing or empty")
        if cid in seen:
            raise ConversionError("duplicate element id %r (class emitted more than once)" % cid)
        _check_keys(c, CLASS_KEYS, cid)
        seen.add(cid)
        name = lang(c.get("name"), cid, "name")
        desc = lang(c.get("description"), cid, "description")
        cp = custom_props(c, cid)
        prop_nodes = c.get("properties")
        prop_ids = [] if prop_nodes is None else [p["id"] for p in prop_nodes]
        lit_nodes = c.get("literals")
        lit_ids = [] if lit_nodes is None else [l["id"] for l in lit_nodes]
        restricted = c.get("restrictedTo")
        if restricted is None:
            restricted = []
        is_pt = c.get("isPowertype")
        if is_pt is None:
            is_pt = False
            report["isPowertypeNullReadAsFalse"].append({"id": cid})
        order = c.get("order")
        if order is None:
            order = "1"
            report["orderNullReadAsFirstOrder"].append({"id": cid})
        else:
            order = str(order)
        is_ext = c.get("isExtensional")
        if is_ext is True:
            report["unrepresentedField"].append(
                {"id": cid, "field": "isExtensional", "value": True}
            )
        el = common(c, cid, name, desc, cp)
        el["type"] = "Class"
        el["stereotype"] = c.get("stereotype")
        el["isDerived"] = c.get("isDerived")
        el["isAbstract"] = c.get("isAbstract")
        el["properties"] = prop_ids
        el["literals"] = lit_ids
        el["restrictedTo"] = restricted
        el["isPowertype"] = is_pt
        el["order"] = order
        elements.append(el)
        output_counts["Class"] += 1
        input_counts["Class"] += 1
        if prop_nodes is not None:
            for p in prop_nodes:
                emit_property(p)
        if lit_nodes is not None:
            for l in lit_nodes:
                emit_literal(l)

    def emit_relation(r):
        rid = r.get("id")
        if not isinstance(rid, str) or rid == "":
            raise ConversionError("relation id is missing or empty")
        if rid in seen:
            raise ConversionError("duplicate element id %r (relation emitted more than once)" % rid)
        _check_keys(r, RELATION_KEYS, rid)
        seen.add(rid)
        name = lang(r.get("name"), rid, "name")
        desc = lang(r.get("description"), rid, "description")
        cp = custom_props(r, rid)
        prop_nodes = r.get("properties")
        prop_ids = [] if prop_nodes is None else [p["id"] for p in prop_nodes]
        if len(prop_ids) == 2:
            rel_type = "BinaryRelation"
        elif len(prop_ids) >= 3:
            rel_type = "NaryRelation"
        else:
            raise ConversionError(
                "relation %r has %d ends; cannot map to BinaryRelation or NaryRelation"
                % (rid, len(prop_ids))
            )
        el = common(r, rid, name, desc, cp)
        el["type"] = rel_type
        el["stereotype"] = r.get("stereotype")
        el["isDerived"] = r.get("isDerived")
        el["isAbstract"] = r.get("isAbstract")
        el["properties"] = prop_ids
        elements.append(el)
        output_counts[rel_type] += 1
        input_counts["Relation"] += 1
        if prop_nodes is not None:
            for p in prop_nodes:
                emit_property(p)

    def emit_generalization(g):
        gid = g.get("id")
        if not isinstance(gid, str) or gid == "":
            raise ConversionError("generalization id is missing or empty")
        if gid in seen:
            raise ConversionError("duplicate element id %r (generalization emitted more than once)" % gid)
        _check_keys(g, GENERALIZATION_KEYS, gid)
        seen.add(gid)
        name = lang(g.get("name"), gid, "name")
        desc = lang(g.get("description"), gid, "description")
        cp = custom_props(g, gid)
        el = common(g, gid, name, desc, cp)
        el["type"] = "Generalization"
        el["general"] = ref_id(g.get("general"), gid, "general")
        el["specific"] = ref_id(g.get("specific"), gid, "specific")
        elements.append(el)
        output_counts["Generalization"] += 1
        input_counts["Generalization"] += 1

    def emit_gset(gs):
        gsid = gs.get("id")
        if not isinstance(gsid, str) or gsid == "":
            raise ConversionError("generalization set id is missing or empty")
        if gsid in seen:
            raise ConversionError("duplicate element id %r (generalization set emitted more than once)" % gsid)
        _check_keys(gs, GSET_KEYS, gsid)
        seen.add(gsid)
        name = lang(gs.get("name"), gsid, "name")
        desc = lang(gs.get("description"), gsid, "description")
        cp = custom_props(gs, gsid)
        el = common(gs, gsid, name, desc, cp)
        el["type"] = "GeneralizationSet"
        el["isDisjoint"] = gs.get("isDisjoint")
        el["isComplete"] = gs.get("isComplete")
        el["generalizations"] = [
            ref_id(gg, gsid, "generalizations") for gg in (gs.get("generalizations") or [])
        ]
        el["categorizer"] = ref_id(gs.get("categorizer"), gsid, "categorizer", nullable=True)
        elements.append(el)
        output_counts["GeneralizationSet"] += 1
        input_counts["GeneralizationSet"] += 1

    def emit_package(pkg, pid):
        name = lang(pkg.get("name"), pid, "name")
        desc = lang(pkg.get("description"), pid, "description")
        cp = custom_props(pkg, pid)
        el = common(pkg, pid, name, desc, cp)
        el["type"] = "Package"
        el["contents"] = [child["id"] for child in (pkg.get("contents") or [])]
        elements.append(el)
        output_counts["Package"] += 1

    def walk_package(pkg, parent_id):
        pid = pkg.get("id")
        if not isinstance(pid, str) or pid == "":
            raise ConversionError("package id is missing or empty")
        if pid in seen:
            raise ConversionError("duplicate element id %r (package emitted more than once)" % pid)
        _check_keys(pkg, PACKAGE_KEYS, pid)
        seen.add(pid)
        input_counts["Package"] += 1
        contents = pkg.get("contents") or []
        members = []
        for child in contents:
            if not isinstance(child, dict) or "id" not in child or "type" not in child:
                raise ConversionError("invalid contents entry in package %r" % pid)
            members.append(child["id"])
        record = {
            "id": pid,
            "name": pkg.get("name"),
            "parentPackageId": parent_id,
            "memberElementIds": members,
        }
        pa = pkg.get("propertyAssignments")
        if pa is not None:
            record["propertyAssignments"] = pa
        report["packages"].append(record)
        if keep_packages:
            emit_package(pkg, pid)
        for child in contents:
            if _is_reference(child):
                continue
            ctype = child.get("type")
            if ctype == "Package":
                walk_package(child, pid)
            elif ctype == "Class":
                emit_class(child)
            elif ctype == "Relation":
                emit_relation(child)
            elif ctype == "Generalization":
                emit_generalization(child)
            elif ctype == "GeneralizationSet":
                emit_gset(child)
            elif ctype == "Property":
                emit_property(child)
            elif ctype == "Literal":
                emit_literal(child)
            else:
                raise ConversionError(
                    "unknown element type %r on id %r" % (ctype, child.get("id"))
                )

    walk_package(model, None)

    diagrams = nested.get("diagrams") or []
    report["diagramsNotCarried"] = {
        "count": len(diagrams),
        "ids": [d["id"] for d in diagrams if isinstance(d, dict) and "id" in d],
    }

    project = {
        "id": project_id,
        "created": created,
        "modified": None,
        "name": lang(nested.get("name"), project_id, "name"),
        "alternativeNames": [],
        "description": lang(nested.get("description"), project_id, "description"),
        "editorialNotes": [],
        "creators": [],
        "contributors": [],
        "type": "Project",
        "elements": elements,
        "root": model.get("id") if keep_packages else None,
        "publisher": None,
        "designedForTasks": [],
        "license": None,
        "accessRights": [],
        "themes": [],
        "contexts": [],
        "ontologyTypes": [],
        "representationStyle": None,
        "namespace": None,
        "landingPages": [],
        "sources": [],
        "bibliographicCitations": [],
        "keywords": [],
        "acronyms": [],
        "languages": [],
    }

    report["inputElementCounts"] = dict(sorted(input_counts.items()))
    report["outputElementCounts"] = dict(sorted(output_counts.items()))
    report["createdValue"] = created

    return project, report


def _serialize(value):
    return json.dumps(value, indent=2, ensure_ascii=False) + "\n"


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Convert a nested OntoUML catalog ontology.json to exchange 1.0.2 form."
    )
    parser.add_argument("input", help="path to the nested catalog ontology.json")
    parser.add_argument("--output", required=True, help="path to write the exchange model.json")
    parser.add_argument("--report", required=True, help="path to write the conversion report")
    parser.add_argument("--keep-packages", action="store_true",
                        help="emit Package elements and set Project.root to the model package")
    parser.add_argument("--allow-unrepresented", action="store_true",
                        help="exit 0 even when fields cannot be represented in the exchange form")
    parser.add_argument("--created", help="point-in-time value for the project and every element "
                        "(year, year-month, date, or date-time)")
    parser.add_argument("--metadata", help="path to the model's metadata.yaml; its 'issued' field "
                        "supplies the created value when --created is not given")
    args = parser.parse_args(argv)

    src_path = Path(args.input)
    try:
        src_bytes = src_path.read_bytes()
    except OSError as exc:
        print("%s: %s" % (args.input, exc), file=sys.stderr)
        return 2
    try:
        nested = json.loads(src_bytes.decode("utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        print("%s: %s" % (args.input, exc), file=sys.stderr)
        return 2

    try:
        created, created_source = resolve_created(args.created, args.metadata, args.input)
    except ConversionError as exc:
        print("%s: %s" % (args.input, exc), file=sys.stderr)
        return 2

    try:
        project, report = convert(nested, created, keep_packages=args.keep_packages)
    except ConversionError as exc:
        print("%s: %s" % (args.input, exc), file=sys.stderr)
        return 2

    output_bytes = _serialize(project).encode("utf-8")
    report["sourceBasename"] = src_path.name
    report["createdSource"] = created_source
    report["sourceSha256"] = "sha256:" + hashlib.sha256(src_bytes).hexdigest()
    report["outputSha256"] = "sha256:" + hashlib.sha256(output_bytes).hexdigest()

    Path(args.output).write_bytes(output_bytes)
    Path(args.report).write_text(_serialize(report), encoding="utf-8")

    if report["unrepresentedField"] and not args.allow_unrepresented:
        fields = sorted({e["field"] for e in report["unrepresentedField"]})
        print(
            "%s: converted with %d unrepresented field value(s) (%s); re-run with "
            "--allow-unrepresented to accept"
            % (args.input, len(report["unrepresentedField"]), ", ".join(fields)),
            file=sys.stderr,
        )
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
