#!/usr/bin/env python3
"""Check a frozen structural FAMILY profile against installed cartridge projection."""

import argparse
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import tarfile
import zipfile
from zoneinfo import ZoneInfo

import rdflib
from rdflib.namespace import OWL, RDF, RDFS, XSD

REQUIRED_CHECKS = ("CT-MODELS", "CT-UFO", "CT-GUFO")
PREFIXES = dict(rdf=RDF, rdfs=RDFS, owl=OWL, xsd=XSD,
                gufo=rdflib.Namespace("http://purl.org/nemo/gufo#"))


def sha(raw):
    return "sha256:" + hashlib.sha256(raw).hexdigest()


def file_digest(path):
    with path.open("rb") as stream:
        return "sha256:" + hashlib.file_digest(stream, "sha256").hexdigest()


def git(repo, *args):
    return subprocess.check_output(["git", "-C", str(repo), *args])


def check_digest(data, expected, label):
    observed = sha(data)
    if observed != expected:
        raise ValueError(f"{label}: observed {observed}, expected {expected}")
    return observed


def write(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2, sort_keys=True) + "\n",
                    encoding="utf-8", newline="\n")


def installed_package(binary, archive):
    manifest = (binary.parent / "release-manifest.json").read_bytes()
    package = json.loads(manifest)
    if package["binaryName"] != binary.name:
        raise ValueError("binary name differs from the package manifest")
    with binary.open("rb") as stream:
        executable = stream.read()
    declared = next(item for item in package["files"] if item["path"] == binary.name)
    digest = check_digest(executable, "sha256:" + declared["sha256"].removeprefix("sha256:"), binary.name)
    if len(executable) != declared["bytes"]:
        raise ValueError("installed executable length differs from the package manifest")
    if zipfile.is_zipfile(archive):
        with zipfile.ZipFile(archive) as extracted:
            original_manifest = extracted.read("release-manifest.json")
            original_binary = extracted.read(binary.name)
    else:
        with tarfile.open(archive) as extracted:
            with extracted.extractfile("./release-manifest.json") as member:
                original_manifest = member.read()
            with extracted.extractfile("./" + binary.name) as member:
                original_binary = member.read()
    if original_manifest != manifest or original_binary != executable:
        raise ValueError("installed executable or manifest bytes differ from the archive")
    return dict(sourceCommit=package["gitCommit"], binarySha256=digest,
                archiveSha256=file_digest(archive), manifestSha256=sha(manifest),
                targetTriple=package["targetTriple"])


def prepare_source_tree(args, profile, inputs):
    source = profile["sourceCommit"]
    catalog = profile["catalog"]
    control_paths = [item["path"] for item in profile.get("controls", [])]
    if args.input_tree is None:
        package_paths = git(args.repo, "ls-tree", "-rz", "--name-only", source, "--", "cartridges").decode().split("\0")
        paths = sorted({path for path in [*package_paths, *control_paths] if path})
        for path in paths:
            file = inputs / path
            file.parent.mkdir(parents=True, exist_ok=True)
            file.write_bytes(git(args.repo, "show", f"{source}:{path}"))
    else:
        source_tree = args.input_tree
        files = list(source_tree.rglob("*"))
        if any(path.is_symlink() or (hasattr(path, "is_junction") and path.is_junction()) for path in files):
            raise ValueError("portable input tree contains a link")
        shutil.copytree(source_tree, inputs)
        paths = sorted(path.relative_to(source_tree).as_posix() for path in files if path.is_file())
    expectations = {catalog["path"]: catalog["sha256"]}
    for case in profile["cases"]:
        expectations.update(case["inputDigests"])
    expectations.update({item["path"]: item["sha256"] for item in profile.get("controls", [])})
    for path, expected in expectations.items():
        check_digest((inputs / path).read_bytes(), expected, path)
    return {path: file_digest(inputs / path) for path in paths}


def invoke(binary, inputs, out, label, *args, json_output=True):
    options = ["--json"] if json_output else []
    args = [*options, "--diagnostic-format", "json", *args]
    env = {key: val for key, val in os.environ.items()
           if key.upper() in {"SYSTEMROOT", "WINDIR", "PATH", "TMP", "TEMP"}}
    env.update(ONTOGRAPH_INPUT_BASE=str(inputs), ONTOGRAPH_PROJECT_ROOT=str(inputs))
    process = subprocess.run([str(binary), *args], cwd=inputs, env=env,
                             capture_output=True, timeout=120)
    (out / f"{label}.stdout").write_bytes(process.stdout)
    (out / f"{label}.stderr").write_bytes(process.stderr)
    result = None
    if json_output:
        try:
            result = json.loads(process.stdout)
        except ValueError:
            pass
    observation = dict(command=[binary.name, *args], exitCode=process.returncode,
                       stdoutSha256=sha(process.stdout), stderrSha256=sha(process.stderr))
    return observation, result


def check_case(binary, inputs, out, catalog, case):
    label = case["id"]
    cartridge = str(Path(case["modelPath"]).parents[1].as_posix())
    cli, native = invoke(binary, inputs, out, label, "cartridge", "check", cartridge,
                         "--catalog", catalog["path"])
    native = native or {}
    native_statuses = {row["check"]: row["status"] for row in native.get("checks", [])}
    native_passed = (cli["exitCode"] == 0 and native.get("status") == case["expectedCheckStatus"]
                     and all(native_statuses.get(code) == "pass" for code in REQUIRED_CHECKS))
    model = json.loads((inputs / case["modelPath"]).read_bytes())
    elements = {element["id"]: element for element in model["elements"]}
    model_failures = []
    for expected in case["modelRecords"]:
        actual = elements.get(expected["id"], {})
        differences = {key: {"expected": value, "actual": actual.get(key), "present": key in actual}
                       for key, value in expected.items() if key not in actual or actual[key] != value}
        if differences:
            model_failures.append(dict(sourceRef=expected["id"], differences=differences))
    graph = rdflib.Graph().parse(inputs / case["graphPath"], format="turtle")
    checks = []
    for check in case["graphChecks"]:
        result = graph.query("ASK WHERE { " + check["pattern"] + " }", initNs=PREFIXES)
        observed = result.askAnswer
        checks.append(dict(id=check["id"], expected=check["expected"], observed=observed,
                           passed=observed == check["expected"]))
    passed = native_passed and not model_failures and all(result["passed"] for result in checks)
    return dict(id=label, passed=passed, nativeCommand=cli, nativePassed=native_passed,
                nativeStatus=native.get("status"), nativeChecks=native_statuses,
                closure=native.get("closure"), sourceModelSha256=file_digest(inputs / case["modelPath"]),
                graphSha256=file_digest(inputs / case["graphPath"]), graphTriples=len(graph),
                modelRecordsChecked=len(case["modelRecords"]), modelFailures=model_failures, graphChecks=checks)


def check_control(binary, inputs, out, case):
    label = "genset-" + case["id"]
    command = ("ontouml-generalization-set-evidence-report", case["path"])
    as_json, report = invoke(binary, inputs, out, label + "-json", *command)
    as_text, _ = invoke(binary, inputs, out, label + "-text", *command, json_output=False)
    report = report or {}
    outcomes = {item["matrixRowRef"]: item["result"] for item in report.get("ruleResults", [])}
    passed = (as_json["exitCode"] == 0 and report.get("status") == case["expectedStatus"]
              and as_text["exitCode"] == case["expectedTextExit"]
              and len(outcomes) == 4)
    return dict(id=label, passed=passed, fixtureSha256=case["sha256"], status=report.get("status"),
                outcomes=outcomes, jsonCommand=as_json, textCommand=as_text)


def observed_case(check, *args):
    try:
        return check(*args)
    except (OSError, ValueError, TypeError, KeyError, subprocess.SubprocessError) as error:
        return dict(id=args[-1]["id"], passed=False, errorType=type(error).__name__, diagnostic=str(error))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("profile", "binary", "archive", "gufo", "output"):
        parser.add_argument("--" + name, required=True, type=lambda value: Path(value).resolve())
    parser.add_argument("--repo", type=lambda value: Path(value).resolve(),
                        default=Path(__file__).resolve().parents[1])
    parser.add_argument("--input-tree", type=lambda value: Path(value).resolve(),
                        help="read the bound inputs from an extracted observation bundle")
    args = parser.parse_args()
    profile_bytes = args.profile.read_bytes()
    profile = json.loads(profile_bytes)
    if profile["schemaVersion"] != "ontograph.family-profile.v1":
        raise ValueError("unsupported family profile schema")
    gufo = profile["gufo"]
    actual_pins = {path: check_digest(git(args.gufo, "show", f'{gufo["commit"]}:{path}'), expected, path)
                   for path, expected in gufo["files"].items()}
    executable = installed_package(args.binary, args.archive)
    observed_at = datetime.now(ZoneInfo("Australia/Melbourne")).isoformat()
    out = args.output
    out.mkdir(parents=True)
    inputs = out / "input-tree"
    raw = out / "raw"
    raw.mkdir()
    original = prepare_source_tree(args, profile, inputs)
    cases = [observed_case(check_case, args.binary, inputs, raw, profile["catalog"], case)
             for case in profile["cases"]]
    controls = [observed_case(check_control, args.binary, inputs, raw, case)
                for case in profile.get("controls", [])]
    after = {path.relative_to(inputs).as_posix(): file_digest(path) for path in inputs.rglob("*") if path.is_file()}
    unchanged = original == after
    passed = unchanged and all(case["passed"] for case in [*cases, *controls])
    result = dict(profile=profile["profile"], profileSha256=sha(profile_bytes), default=profile["default"],
                  observedAt=observed_at, issue=profile["issue"], cartridgeSourceCommit=profile["sourceCommit"],
                  binary=executable, gufoCommit=gufo["commit"], gufoDigests=actual_pins,
                  python=platform.python_version(), rdflib=rdflib.__version__, operatingSystem=platform.system(),
                  architecture=platform.machine(), unchangedInputs=unchanged,
                  inputSource="source-commit" if args.input_tree is None else "portable-pinned-tree",
                  inputTreeDigests=original, cases=cases, controls=controls,
                  formalControl=profile.get("formalControl"), declaredLimits=profile["declaredLimits"],
                  scriptSha256=file_digest(Path(__file__)), passed=passed)
    write(out / "report.json", result)
    print(json.dumps(dict(profile=profile["profile"], casesPassed=sum(case["passed"] for case in cases),
                          casesFailed=sum(not case["passed"] for case in cases),
                          controlsPassed=sum(control["passed"] for control in controls),
                          inputsUnchanged=unchanged, passed=passed), sort_keys=True))
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
