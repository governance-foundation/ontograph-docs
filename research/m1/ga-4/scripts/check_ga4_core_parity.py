#!/usr/bin/env python3
"""Compare independent Rust core and Python observations against frozen fixtures."""

from __future__ import annotations

import argparse
from datetime import datetime, timedelta, timezone
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys

from run_reference_query_suite import ROOT, _graph_for_case, execute_reference_case, load_reference_cases
from ontograph.runtime.validation import validation_errors_for_path


REFUSAL_REASONS = {
    "missing-evidence.json": "evidence",
    "missing-provenance.json": "provenance",
    "promotion-without-decision.json": "decision",
    "lossy-adapter-hydration.json": "blocking",
}


def sha(path: Path) -> str:
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def canonical(value: object) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"))


def run(binary: Path) -> tuple[dict, dict, dict, dict]:
    args = [str(binary), "--ignored", "--exact", "ga4_reference_observations", "--nocapture"]
    completed = subprocess.run(args, cwd=ROOT, capture_output=True, text=True, timeout=180)
    queries, validations, graphs = {}, {}, {}
    indexes = {"query": queries, "validation": validations, "graph": graphs}
    for line in completed.stdout.splitlines():
        _, separator, observation = line.partition("GA4 ")
        if separator:
            entry = json.loads(observation)
            key = next(key for key in indexes if key in entry)
            index = indexes[key]
            identity = entry.pop(key)
            if identity in index:
                raise ValueError(f"duplicate Rust observation for {identity}")
            index[identity] = entry
    raw = dict(command=args, status=completed.returncode, stdout=completed.stdout, stderr=completed.stderr)
    return queries, validations, graphs, raw


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--rust-test", type=Path, required=True)
    parser.add_argument("--rust-source-commit", help="source of a retained test executable; defaults to HEAD")
    parser.add_argument("--out", type=Path, required=True)
    opts = parser.parse_args()
    binary = opts.rust_test.resolve(strict=True)
    source = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    dirty = subprocess.check_output(["git", "status", "--porcelain", "--untracked-files=no"], cwd=ROOT)
    if dirty:
        raise ValueError("tracked source must match the recorded commit")

    rust_source = opts.rust_source_commit or source
    if not re.fullmatch(r"[0-9a-f]{40}", rust_source):
        raise ValueError("Rust source commit must be a complete commit hash")
    subprocess.run(
        ["git", "diff", "--quiet", rust_source, source, "--", "rust", "Cargo.toml", "Cargo.lock", "fixtures"],
        cwd=ROOT,
        check=True,
    )
    binary_digest = sha(binary)
    rust_queries, rust_validations, rust_graphs, run_receipt = run(binary)
    if sha(binary) != binary_digest:
        raise ValueError("Rust executable changed during the run")
    query_results = []
    input_paths = set()
    for path, case in load_reference_cases(ROOT, ROOT / "fixtures" / "queries"):
        rust = rust_queries.pop(path.name, {"rust": {"status": "missing"}})["rust"]
        expected = case["expected"]
        if case["queryKind"] == "source-artifact-lineage":
            python = {"engine": "python-canonical-runtime"}
            try:
                graph = _graph_for_case(case, ROOT)
                actual = graph.source_artifact_lineage(case["request"]["artifactRef"])
                python.update(status="pass" if canonical(actual) == canonical(expected) else "fail", actual=actual)
            except (ValueError, KeyError, OSError) as error:
                python.update(status="error", diagnostic=f"{type(error).__name__}: {error}")
        else:
            python = execute_reference_case(path, case, ROOT)
        comparable = rust["status"] == "observed" and python.get("actual") is not None
        rust_matches = rust["status"] == "observed" and canonical(rust["value"]) == canonical(expected)
        python_matches = comparable and canonical(python["actual"]) == canonical(expected)
        equal = comparable and canonical(rust["value"]) == canonical(python["actual"])
        status = "pass" if equal and rust_matches and python_matches else "fail"
        if not comparable and "unavailable" in (rust["status"], python["status"]):
            status = "unpaired"
        query_results.append(dict(case=path.name, status=status, expected=expected, rust=rust, python=python))
        model = ROOT / (case.get("inputFixture") or case["inputExtension"])
        input_paths.update((path, model))
        if "inputExtension" in case:
            extension = json.loads(model.read_bytes())
            input_paths.add(ROOT / extension["baseFixture"])

    validation_results = []
    for path, rust in sorted(rust_validations.items()):
        canonical_fixture = ROOT / path
        input_paths.add(canonical_fixture)
        expected = path.startswith("fixtures/canonical/")
        errors = validation_errors_for_path(canonical_fixture, ROOT)
        python = {"accepted": not errors, "diagnostics": errors}
        reason = REFUSAL_REASONS.get(canonical_fixture.name)
        matches_reason = reason is None or (
            reason in (rust["diagnostic"] or "").lower()
            and any(reason in error.lower() for error in errors)
        )
        agrees = rust["accepted"] == python["accepted"] == expected and matches_reason
        validation_results.append({
            "case": path,
            "status": "pass" if agrees else "fail",
            "expectedAccepted": expected,
            "expectedDiagnosticTerm": reason,
            "rust": rust,
            "python": python,
        })

    graph_results = []
    for case, rust in sorted(rust_graphs.items()):
        ref = rust["input"]
        model = ROOT / ref
        input_paths.add(model)
        governed = case == "governed-loss"
        if governed:
            input_paths.add(ROOT / json.loads(model.read_bytes())["baseFixture"])
        kind = "inputExtension" if governed else "inputFixture"
        graph = _graph_for_case({kind: ref}, ROOT)
        python_graph = graph.to_document()
        graph_results.append({
            "case": case,
            "status": "pass" if canonical(rust["canonical"]) == canonical(python_graph) else "fail",
            "rust": rust["canonical"],
            "python": python_graph,
        })
        if governed:
            reference = "adapter-loss:nonblocking-selector-normalized"
            python = graph.adapter_loss_reports_for(reference)
            graph_results.append({
                "case": reference,
                "status": "pass" if canonical(rust["lossQuery"]) == canonical(python) else "fail",
                "rust": rust["lossQuery"],
                "python": python,
            })

    cases = query_results + validation_results + graph_results
    totals = {key: sum(case["status"] == key for case in cases) for key in ("pass", "fail", "unpaired")}
    all_pass = (
        run_receipt["status"] == 0 and len(validation_results) == 7 and len(graph_results) == 4
        and not rust_queries and totals["fail"] == 0 and totals["unpaired"] == 0
    )
    result = {
        "capturedAtAedt": datetime.now(timezone(timedelta(hours=11), "AEDT")).isoformat(),
        "sourceCommit": source,
        "rustSourceCommit": rust_source,
        "rustExecutableSha256": binary_digest,
        "python": {"version": sys.version, "executableSha256": sha(Path(sys.executable))},
        "inputs": {path.relative_to(ROOT).as_posix(): sha(path) for path in sorted(input_paths)},
        "totals": totals,
        "allPass": all_pass,
        "rustExecution": run_receipt,
        "unexpectedRustCases": rust_queries,
        "queries": query_results,
        "validations": validation_results,
        "graphAndLossComparisons": graph_results,
    }
    with opts.out.open("x", encoding="utf-8", newline="\n") as output:
        json.dump(result, output, indent=2, sort_keys=True)
        output.write("\n")
    print(json.dumps(totals))
    return 0 if all_pass else 1


if __name__ == "__main__":
    raise SystemExit(main())
