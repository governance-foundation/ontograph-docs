#!/usr/bin/env python3
"""Run Linux headless preview against signed native pins and copied M3 workspaces."""
from __future__ import annotations

import argparse
from contextlib import ExitStack, contextmanager
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import tarfile
import time
from urllib.error import URLError
from urllib.request import urlopen
from zoneinfo import ZoneInfo

ROOT = Path(__file__).resolve().parents[2]
LOCK = "fixtures/ga-1-linux/pins-optimized.json"
APP = Path("apps/ontograph-console")


def digest(path):
    with path.open("rb") as stream:
        return "sha256:" + hashlib.file_digest(stream, "sha256").hexdigest()


def require(value, reason):
    if not value:
        raise ValueError(reason)


def read(path):
    return json.loads(path.read_bytes())


def write(path, value):
    path.write_text(json.dumps(value, sort_keys=True, indent=2) + "\n", encoding="utf-8")


def git(*args):
    return subprocess.check_output(["git", "-C", ROOT, *args])


def install(archive, lock_commit, destination):
    revision = git("rev-parse", lock_commit + "^{commit}").decode().strip()
    require(lock_commit == revision, "Provide the full signed native pin merge")
    git("verify-commit", revision)
    require(subprocess.run(["git", "-C", ROOT, "merge-base", "--is-ancestor", revision, "origin/develop"],
                           check=False).returncode == 0, "Native pin is outside fetched origin/develop")
    lock = json.loads(git("show", f"{revision}:{LOCK}"))["linuxArchive"]
    require(lock["targetTriple"] == "x86_64-linux" and sys.platform == "linux", "Linux native pin required")
    require(archive.name == lock["filename"] and digest(archive) == lock["archiveSha256"], "Native archive pin differs")
    destination.mkdir()
    with tarfile.open(archive) as tar:
        tar.extractall(destination, filter="data")
    binary = destination / "ontograph"
    manifest = destination / "release-manifest.json"
    require(digest(binary) == lock["binarySha256"] and digest(manifest) == lock["manifestSha256"],
            "Installed native bytes differ")
    require(read(manifest)["gitCommit"] == lock["sourceCommit"], "Native source pin differs")
    return binary, lock


def stage(m3, state):
    operations = m3 / "controls/active-controls/operations"
    perspectives = m3 / "perspectives/operations"
    inferred = m3 / "inferred/evidence"
    journey = read(m3 / "journey.json")
    require(journey["outcome"] == "pass" and len(journey["runs"]["api"]["answers"]) == 6,
            "A passing M3 journey receipt is required")
    for source in (
        m3 / "journey-runtime/api-workspace",
        m3 / "controls/active-controls/runtime/challenged-alignment-workspace",
        m3 / "controls/active-controls/runtime/declared-link-workspace",
        m3 / "perspectives/runtime/perspectives",
    ):
        require(not any(path.is_symlink() for path in source.rglob("*")), "Workspace copy must be self-contained")
        shutil.copytree(source, state / source.name)
    return {
        "journey": {"workspace": "api-workspace", "request": read(m3 / "journey-runtime/api-api-reopened.json"),
                    "baseline": journey["runs"]["api"]["path"]["governed"],
                    "questions": [answer["question"] for answer in journey["runs"]["api"]["answers"]]},
        "challenged": {"workspace": "challenged-alignment-workspace", "request": read(operations / "challenged.request.json"),
                       "baseline": read(operations / "challenged.api.json")},
        "bridge": {"workspace": "declared-link-workspace", "request": read(operations / "bridge.request.json"),
                    "baseline": read(operations / "bridge.api.json"), "optIn": read(operations / "bridge-opt-in.api.json")},
        "perspectives": {"workspace": "perspectives",
                         "requests": {key: read(perspectives / f"{key}.request.json")
                                      for key in ("conceptual", "organisational", "owl-gufo")},
                         "baselines": {key: read(perspectives / f"{key}.http.json")
                                       for key in ("conceptual", "organisational", "owl-gufo")}},
        "inferred": {"request": read(inferred / "validate-positive.api.request.json"),
                     "baseline": read(inferred / "validate-positive.api.response.json")},
    }


def port():
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return listener.getsockname()[1]


@contextmanager
def serve(command, cwd, env, log, ready, url):
    with log.open("wb") as stream:
        process = subprocess.Popen(command, cwd=cwd, env=env, stdout=stream, stderr=subprocess.STDOUT)
        try:
            deadline = time.monotonic() + 15
            while not ready(log):
                require(process.poll() is None and time.monotonic() < deadline, f"Listener did not start, see {log.name}")
                time.sleep(0.1)
            deadline = time.monotonic() + 15
            while True:
                require(process.poll() is None and time.monotonic() < deadline, f"Listener health failed, see {log.name}")
                try:
                    with urlopen(url, timeout=1) as response:
                        require(response.status == 200, f"Health is HTTP {response.status}")
                    break
                except URLError:
                    time.sleep(0.1)
            yield process.pid
        finally:
            if process.poll() is None:
                process.terminate()
                try:
                    process.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(timeout=5)


def canonical_state(root):
    result = {}
    for workspace in sorted(path for path in root.iterdir() if path.is_dir()):
        canonical = workspace / "data/canonical.json"
        result[canonical.relative_to(root).as_posix()] = digest(canonical) if canonical.is_file() else None
    return result


def native_ready(log, endpoint):
    for line in log.read_bytes().splitlines():
        try:
            line = json.loads(line)
        except (ValueError, UnicodeError):
            continue
        if isinstance(line, dict) and line.get("service") == "ontograph-server" and line.get("endpoint") == endpoint:
            return True
    return False


def asset_inventory(root):
    return {path.relative_to(root).as_posix(): digest(path) for path in sorted(root.rglob("*")) if path.is_file()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for arg in ("archive", "m3", "output"):
        parser.add_argument(f"--{arg}", required=True, type=Path)
    parser.add_argument("--native-pin-merge", required=True)
    args = parser.parse_args()
    require(not git("status", "--porcelain", "--untracked-files=normal"), "Use exact clean Console source")
    out = args.output.resolve()
    require(out != ROOT / ".tmp" and out.is_relative_to(ROOT / ".tmp"), "Output must stay under checkout .tmp")
    out.mkdir(parents=True)
    write(out / "result.json", {"outcome": "fail", "sourceCommit": git("rev-parse", "HEAD").decode().strip()})
    receipt = read(out / "result.json")
    now = lambda: datetime.now(ZoneInfo("Australia/Melbourne")).isoformat(timespec="seconds")
    receipt.update(contract="ontograph.console.m4.readback-browser.v1", observedAt=now(), nativePinMerge=args.native_pin_merge)
    try:
        binary, lock = install(args.archive.resolve(strict=True), args.native_pin_merge, out / "install")
        receipt["native"] = lock
        include = ("journey.json", "controls/active-controls/receipt.json", "perspectives/receipt.json", "inferred/receipt.json")
        m3 = args.m3.resolve(strict=True)
        receipt["m3InputReceipts"] = {path: digest(m3 / path) for path in include}
        for name in include:
            report = read(m3 / name)
            baseline = report.get("candidate", report.get("binary"))
            require(baseline and baseline["binarySha256"] == lock["binarySha256"]
                    and baseline["sourceCommit"] == lock["sourceCommit"], f"M3 native pin differs in {name}")
        state = out / "workspaces"
        state.mkdir()
        cases = out / "browser-input.json"
        write(cases, stage(m3, state))
        receipt["browserInputSha256"] = digest(cases)
        before = canonical_state(state)
        assets = asset_inventory(ROOT / APP / "dist")
        require("index.html" in assets, "Build Console assets from this checkout before replay")
        receipt.update(canonicalBefore=before, assets=assets,
                       scripts={path: digest(ROOT / path) for path in [
                           "scripts/console-acceptance/m4_preview.py", f"{APP}/tests/m4-preview-browser.mjs",
                           f"{APP}/tests/m4-preview-a11y.mjs"]})
        native_port, ui_port = port(), port()
        require(native_port != ui_port, "Native and Console selected the same port. Retry in a fresh output directory.")
        service, console = f"http://127.0.0.1:{native_port}", f"http://127.0.0.1:{ui_port}"
        env = {key: value for key, value in os.environ.items() if not key.startswith("ONTOGRAPH_")}
        native_env = {**env, "ONTOGRAPH_PROJECT_ROOT": str(state), "ONTOGRAPH_INPUT_BASE": str(state)}
        nonce = os.urandom(16).hex()
        ui_env = {**env, "ONTOGRAPH_CONSOLE_ORIGIN": console, "ONTOGRAPH_CONSOLE_SERVICE_ORIGIN": service,
                  "ONTOGRAPH_CONSOLE_LAUNCH_NONCE": nonce}
        native_cmd = [str(binary), "serve", "--bind", "127.0.0.1", "--port", str(native_port),
                      "--workspace-root", str(state), "--output", "json"]
        with ExitStack() as stack:
            native_pid = stack.enter_context(serve(native_cmd, state, native_env, out / "native.log",
                                                  lambda path: native_ready(path, service), service + "/health"))
            ui_pid = stack.enter_context(serve(["node", "node_modules/vite/bin/vite.js", "preview"], ROOT / APP, ui_env,
                                              out / "console.log", lambda path: nonce.encode() in path.read_bytes(), console))
            receipt["ownedListeners"] = {"native": {"pid": native_pid, "port": native_port},
                                         "console": {"pid": ui_pid, "port": ui_port}}
            with urlopen(console + "/", timeout=5) as response:
                require("sha256:" + hashlib.sha256(response.read()).hexdigest() == assets["index.html"],
                        "Served Console entry point differs")
            for name, expected in assets.items():
                if not name.startswith("assets/"):
                    continue
                with urlopen(console + "/" + name, timeout=5) as response:
                    require("sha256:" + hashlib.sha256(response.read()).hexdigest() == expected,
                            f"Served Console asset differs: {name}")
            result = out / "browser.json"
            with (out / "browser.log").open("wb") as log:
                run = subprocess.run(["node", "tests/m4-preview-browser.mjs", console, cases, result],
                                     cwd=ROOT / APP, env=env, stdout=log, stderr=subprocess.STDOUT, timeout=240)
            receipt["browserExit"] = run.returncode
            if result.exists():
                receipt["browserResultSha256"] = digest(result)
                receipt["browser"] = read(result)
        receipt["canonicalAfter"] = canonical_state(state)
        require(before == receipt["canonicalAfter"], "Console browsing changed canonical bytes")
        require(run.returncode == 0 and receipt["browser"]["outcome"] == "pass", "Browser checks failed; see browser.log")
        receipt["outcome"] = "pass"
    except Exception as error:
        receipt["failure"] = str(error)
        raise
    finally:
        receipt["finishedAt"] = now()
        write(out / "result.json", receipt)


if __name__ == "__main__":
    main()
