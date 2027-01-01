#!/usr/bin/env python3
"""Collect and compare native GA-3 memory/file byte evidence."""

import argparse
from datetime import datetime, timedelta, timezone
import hashlib
import json
import os
from pathlib import Path
import platform
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
SPEC = "specs/adapters/ga-3-determinism.md"
TEST = "ga3_memory_file_bytes"
PROOF_INPUTS = (
    "Cargo.lock",
    SPEC,
    f"rust/ontograph-core/tests/{TEST}.rs",
    Path(__file__).resolve().relative_to(ROOT).as_posix(),
)
FROZEN_FIXTURES = {
    "fixtures/canonical/assertion-evidence-thin-slice.json":
        "ebe489c0b5dbdcc490aca7bf76516d3e988e4eaa49ab172500532f003ef6902d",
    "fixtures/canonical/contradiction-supersession-thin-slice.json":
        "96e6e5f4031a8239aaa916979e07c622281b7e3cb6d0ff4e814a6ad868a24d9c",
    "fixtures/canonical/derivation-loss-extension.json":
        "b8d8aa4960d0b10f4a881cfda39a434f4da7c3e24e9aa83bbf4680051651502d",
}
CASES = {"thin-slice": "thin_slice", "supersession": "supersession", "governed-loss": "governed_loss"}
GRAPH_OUTPUTS = (
    "input-canonical.json",
    "memory-canonical.json",
    "file-first.json",
    "file-reopened.json",
    "file-second.json",
)
LOSS_OUTPUTS = ("memory-loss-query.json", "file-loss-query.json")
ARTIFACTS = tuple(f"{case}/{name}" for case in CASES for name in GRAPH_OUTPUTS) + tuple(
    f"governed-loss/{name}" for name in LOSS_OUTPUTS
)
RUNS = ("run-1", "run-2")
VERSION = "ontograph.ga-3.memory-file-byte-proof.v1"


def digest(data):
    return hashlib.sha256(data).hexdigest()


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT)


def write_json(path, payload):
    path.write_bytes((json.dumps(payload, indent=2, sort_keys=True) + "\n").encode())


def test_outcomes(stdout):
    lines = set(stdout.decode(errors="replace").splitlines())
    return {
        case: ("passed" if f"test {test} ... ok" in lines else
               "failed" if f"test {test} ... FAILED" in lines else "unobserved")
        for case, test in CASES.items()
    }


def case_status(first_run, second_run):
    first = first_run.get("artifacts", {})
    second = second_run.get("artifacts", {})
    cases = {}
    for case in CASES:
        canonical = {f"{case}/{name}" for name in GRAPH_OUTPUTS}
        loss = {f"{case}/{name}" for name in LOSS_OUTPUTS} if case == "governed-loss" else set()
        files = canonical | loss
        missing = sorted(files - (first.keys() & second.keys()))
        differences = sorted(name for name in files if name in first and name in second
                             and first[name] != second[name])
        graph_equal = canonical <= first.keys() and len({first[name] for name in canonical}) == 1
        loss_equal = loss <= first.keys() and len({first[name] for name in loss}) == 1 if loss else None
        observed = [run.get("testOutcomes", {}).get(case, "unobserved")
                    for run in (first_run, second_run)]
        cases[case] = {
            "passed": observed == ["passed", "passed"] and not (missing or differences)
                      and graph_equal and loss_equal is not False,
            "testOutcomes": observed,
            "missingArtifacts": missing,
            "repeatDifferences": differences,
            "graphBytesEqual": graph_equal,
            "lossQueryBytesEqual": loss_equal,
        }
    return cases


def artifact_digests(run_dir):
    return {name: digest((run_dir / name).read_bytes()) for name in ARTIFACTS
            if (run_dir / name).is_file()}


def build_test(cargo_command, output, env):
    build = subprocess.run(cargo_command, cwd=ROOT, env=env, capture_output=True)
    (output / "cargo-stderr.log").write_bytes(build.stderr)
    messages = [json.loads(line) for line in build.stdout.splitlines()]
    executables = [
        Path(message["executable"]) for message in messages
        if message.get("reason") == "compiler-artifact"
        and message.get("target", {}).get("name") == TEST and message.get("executable")
    ]
    if build.returncode or len(executables) != 1:
        summaries = [message["message"]["rendered"] for message in messages
                     if message.get("reason") == "compiler-message"]
        (output / "cargo-diagnostics.log").write_text("".join(filter(None, summaries)),
                                                       encoding="utf-8", newline="\n")
        return build.returncode or 1, None
    return build.returncode, executables[0].resolve()


def collect(output, target):
    if platform.system() not in {"Linux", "Windows"}:
        raise ValueError("native collector requires Linux or Windows")
    if git("status", "--porcelain", "--untracked-files=normal"):
        raise ValueError("run the proof from a clean committed checkout")
    commit = git("rev-parse", "HEAD").decode().strip()
    inputs = {path: digest(git("show", f"{commit}:{path}")) for path in PROOF_INPUTS}
    fixtures = {path: digest((ROOT / path).read_bytes()) for path in FROZEN_FIXTURES}
    if fixtures != FROZEN_FIXTURES:
        raise ValueError("frozen fixture digest mismatch")
    output.mkdir(parents=True, exist_ok=False)
    env = {**os.environ, "CARGO_PROFILE_DEV_DEBUG": "0", "CARGO_INCREMENTAL": "0"}
    cargo = ["cargo", "test", "-p", "ontograph-core", "-j", "1", "--locked", "--test", TEST,
             "--no-run", "--message-format=json", "--target-dir", str(target)]
    receipt = {
        "schemaVersion": VERSION,
        "capturedAtAedt": datetime.now(timezone(timedelta(hours=11), "AEDT")).isoformat(),
        "sourceCommit": commit,
        "platform": {"system": platform.system(), "machine": platform.machine()},
        "rustc": subprocess.check_output(["rustc", "-vV"], cwd=ROOT, text=True).strip(),
        "cargoVersion": subprocess.check_output(["cargo", "--version"], cwd=ROOT, text=True).strip(),
        "cargoCommand": cargo[:-1] + ["<target-dir>"],
        "cargoEnvironment": {key: env[key] for key in ("CARGO_PROFILE_DEV_DEBUG", "CARGO_INCREMENTAL")},
        "fixtureSha256": fixtures,
        "sourceInputSha256": inputs,
        "testCommand": ["<test-executable>", "--test-threads=1"],
        "runs": {},
    }
    build_code, binary = build_test(cargo, output, env)
    receipt["buildExitCode"] = build_code
    if binary is not None:
        receipt["testExecutableSha256"] = digest(binary.read_bytes())
        for name in RUNS:
            run_dir = output / name
            run_dir.mkdir()
            run = subprocess.run([str(binary), "--test-threads=1"], cwd=ROOT,
                                 env={**env, "ONTOGRAPH_GA3_OUTPUT": str(run_dir)}, capture_output=True)
            (run_dir / "test-stdout.log").write_bytes(run.stdout)
            (run_dir / "test-stderr.log").write_bytes(run.stderr)
            receipt["runs"][name] = {
                "exitCode": run.returncode,
                "artifacts": artifact_digests(run_dir),
                "testOutcomes": test_outcomes(run.stdout),
            }
        if digest(binary.read_bytes()) != receipt["testExecutableSha256"]:
            raise ValueError("test executable digest changed during collection")
    first, second = (receipt["runs"].get(name, {}) for name in RUNS)
    receipt["cases"] = case_status(first, second)
    receipt["passed"] = (
        first.get("exitCode") == second.get("exitCode") == 0
        and all(status["passed"] for status in receipt["cases"].values())
    )
    write_json(output / "receipt.json", receipt)
    print(f"{receipt['platform']['system']} repeat proof: {receipt['passed']}")
    return 0 if receipt["passed"] else 1


def verify(output):
    """Verify all artifacts from a passing native receipt without Rust."""
    receipt = json.loads((output / "receipt.json").read_bytes())
    if receipt["schemaVersion"] != VERSION or receipt["fixtureSha256"] != FROZEN_FIXTURES:
        raise ValueError("receipt schema or frozen fixture mismatch")
    observed = [artifact_digests(output / name) for name in RUNS]
    for name, artifacts in zip(RUNS, observed, strict=True):
        run = receipt["runs"][name]
        if run["artifacts"] != artifacts:
            raise ValueError(f"{name} retained artifact digests differ")
        if run["testOutcomes"] != test_outcomes((output / name / "test-stdout.log").read_bytes()):
            raise ValueError(f"{name} retained test outcomes differ")
    native_pass = receipt["buildExitCode"] == 0 and all(
        receipt["runs"][name]["exitCode"] == 0 for name in RUNS
    )
    cases = case_status(*(receipt["runs"][name] for name in RUNS))
    if not native_pass or not receipt["passed"] or receipt["cases"] != cases or not all(
        status["passed"] for status in cases.values()
    ):
        raise ValueError("native receipt contains a failed or incomplete case")
    return receipt, observed[0]


def compare(left, right):
    first, first_bytes = verify(left)
    second, second_bytes = verify(right)
    if {first["platform"]["system"], second["platform"]["system"]} != {"Linux", "Windows"}:
        raise ValueError("cross-platform comparison requires one Linux and one Windows receipt")
    for field in ("sourceCommit", "fixtureSha256", "sourceInputSha256"):
        if first[field] != second[field]:
            raise ValueError(f"candidate {field} differs across platforms")
    mismatches = [name for name in ARTIFACTS if first_bytes[name] != second_bytes[name]]
    print(json.dumps({"sourceCommit": first["sourceCommit"], "matched": len(ARTIFACTS) - len(mismatches),
                      "mismatches": mismatches}, indent=2))
    return int(bool(mismatches))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_subparsers(dest="mode", required=True)
    run = modes.add_parser("run")
    run.add_argument("output", type=Path)
    run.add_argument("--target-dir", type=Path, default=ROOT / ".tmp/ga3-target")
    check = modes.add_parser("verify")
    check.add_argument("output", type=Path)
    pair = modes.add_parser("compare")
    pair.add_argument("first", type=Path)
    pair.add_argument("second", type=Path)
    args = parser.parse_args()
    if args.mode == "run":
        return collect(args.output.resolve(), args.target_dir.resolve())
    if args.mode == "verify":
        receipt, files = verify(args.output)
        print(f"{receipt['platform']['system']}: verified {len(files)} artifacts in each run")
        return 0
    return compare(args.first, args.second)


if __name__ == "__main__":
    try:
        sys.exit(main())
    except (KeyError, ValueError, OSError, subprocess.CalledProcessError) as error:
        sys.exit(str(error))
