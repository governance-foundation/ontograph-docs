#!/usr/bin/env python3
"""Independently reopen a verified Linux Console preview on a pinned native service."""
from argparse import ArgumentParser
from contextlib import contextmanager
from datetime import datetime
import hashlib
import http.client
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import signal
import socket
import stat
import subprocess
import sys
import time
import uuid
import zipfile
from zoneinfo import ZoneInfo

MAX_FILE = 2 * 1024**3
MAX_TOTAL = 3 * 1024**3
MAX_HTTP = 4 * 1024**2
LOCK_PATH = "fixtures/ga-1-linux/pins-optimized.json"
FIXTURE_PATH = "fixtures/console/inputs/initial.canonical.json"
SCRIPTS = "scripts/console-package"


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def git(checkout, *args):
    return subprocess.check_output(["git", "-C", str(checkout), *args])


def lock_native(args):
    require(re.fullmatch(r"[0-9a-f]{40}", args.native_lock_commit), "Use the full exact native lock commit")
    git(args.checkout, "merge-base", "--is-ancestor", args.native_lock_commit, "origin/develop")
    signed = subprocess.run(["git", "-C", str(args.checkout), "verify-commit", "--raw", args.native_lock_commit],
                            check=True, capture_output=True, text=True, timeout=30)
    trusted = (os.environ.get("ONTOGRAPH_CONSOLE_CUSTODY_SIGNER")
               or git(args.checkout, "config", "--get", "user.signingkey").decode().strip()).upper()
    valid = [row.split()[2:] for row in signed.stderr.splitlines() if row.startswith("[GNUPG:] VALIDSIG ")]
    require(re.fullmatch(r"[A-F0-9]{40}", trusted) and len(valid) == 1 and trusted in {valid[0][0], valid[0][-1]},
            "The native lock commit does not have the configured custody signature")
    lock_bytes = git(args.checkout, "show", f"{args.native_lock_commit}:{LOCK_PATH}")
    lock = json.loads(lock_bytes)
    native = lock.get("linuxArchive", {})
    observed = sha(args.native)
    require(lock.get("schemaVersion") == "ontograph.ga-1.input-freeze.v1" and native.get("targetTriple") == "x86_64-linux"
            and native.get("binarySha256") == f"sha256:{observed}"
            and re.fullmatch(r"[0-9a-f]{40}", native.get("sourceCommit", "")), "Native executable differs from the signed Linux lock")
    return {"sourceCommit": native["sourceCommit"], "binarySha256": observed, "lockCommit": args.native_lock_commit,
            "lockSha256": hashlib.sha256(lock_bytes).hexdigest()}


def extract(package, bundle):
    bundle.mkdir()
    seen, total = set(), 0
    with zipfile.ZipFile(package) as archive:
        require(0 < len(archive.infolist()) <= 10000, "Console package file count is outside the replay bound")
        for item in archive.infolist():
            name = item.filename
            path = PurePosixPath(name)
            must_be_file = stat.S_IFMT(item.external_attr >> 16) in {0, stat.S_IFREG}
            require(must_be_file and name == path.as_posix() and not path.is_absolute()
                    and not any(part in {"", ".", ".."} for part in name.split("/"))
                    and "\\" not in name and ":" not in name and name not in seen, "Unsafe or duplicate ZIP entry")
            total += item.file_size
            require(item.file_size <= MAX_FILE and total <= MAX_TOTAL, "Console package expansion limit exceeded")
            target = bundle / name
            target.parent.mkdir(parents=True, exist_ok=True)
            with archive.open(item) as source, target.open("xb") as output:
                shutil.copyfileobj(source, output, length=1024**2)
            seen.add(name)


def command(argv, cwd, output, label, env=None):
    result = subprocess.run(argv, cwd=cwd, env=env, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                            check=False, timeout=600)
    (output / f"{label}.stdout").write_bytes(result.stdout)
    (output / f"{label}.stderr").write_bytes(result.stderr)
    (output / f"{label}.json").write_text(json.dumps({"argv": [str(part) for part in argv], "exit": result.returncode}) + "\n")
    require(result.returncode == 0, f"{label} failed, see {label}.stderr")
    return result.stdout


def listen_port(exclude=None):
    with socket.socket() as doc:
        doc.bind(("127.0.0.1", 0))
        port = doc.getsockname()[1]
        return listen_port(exclude) if port == exclude else port


def connects(port):
    with socket.socket() as remote:
        remote.settimeout(0.15)
        return remote.connect_ex(("127.0.0.1", port)) == 0


def still_running(group):
    for info in Path("/proc").glob("[0-9]*/stat"):
        try:
            fields = info.read_text().rsplit(")", 1)[1].split()
            if int(fields[2]) == group and fields[0] not in {"Z", "X"}:
                return True
        except (FileNotFoundError, ProcessLookupError, PermissionError):
            continue
    return False


@contextmanager
def listening(argv, cwd, output, label, port, marker, records, env=None):
    require(not connects(port), f"Refusing a previously occupied loopback port for {label}")
    log = output / f"{label}.log"
    with log.open("wb") as sink:
        proc = subprocess.Popen(argv, cwd=cwd, env=env, stdout=sink, stderr=subprocess.STDOUT, start_new_session=True)
        record = {"port": port, "processGroup": proc.pid, "listenMarker": marker.decode()}
        records[label] = record
        try:
            expires = time.monotonic() + 20
            while time.monotonic() < expires:
                require(proc.poll() is None, f"Owned {label} exited before its readiness handshake")
                if marker in log.read_bytes() and connects(port):
                    record["ready"] = True
                    break
                time.sleep(0.1)
            else:
                raise RuntimeError(f"Owned {label} did not acknowledge readiness")
            yield
        finally:
            if still_running(proc.pid):
                try:
                    os.killpg(proc.pid, signal.SIGTERM)
                except ProcessLookupError:
                    pass
            expires = time.monotonic() + 8
            while time.monotonic() < expires and still_running(proc.pid):
                time.sleep(0.1)
            if still_running(proc.pid):
                os.killpg(proc.pid, signal.SIGKILL)
            record["exit"] = proc.wait(timeout=8)
            expires = time.monotonic() + 5
            while time.monotonic() < expires and (connects(port) or still_running(proc.pid)):
                time.sleep(0.1)
            record["stopped"] = not still_running(proc.pid) and not connects(port)
            require(record["stopped"], f"Owned {label} did not release its port and process group")


def request(port, route, output, label, body=None, origin=None):
    headers = {"Content-Type": "application/json"} if body is not None else {}
    if origin is not None:
        headers.update(Origin=origin, **{"Sec-Fetch-Site": "same-origin"})
    connection = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
    try:
        connection.request("GET" if body is None else "POST", route, body=body, headers=headers)
        response = connection.getresponse()
        raw = response.read(MAX_HTTP + 1)
        require(len(raw) <= MAX_HTTP, "Console response exceeds the proof bound")
        (output / f"{label}.response").write_bytes(raw)
        if body is not None:
            (output / f"{label}.request.json").write_bytes(body)
        require(response.status == 200, f"{label} returned HTTP {response.status}")
        return raw
    finally:
        connection.close()


def exercise(args, bundle, proof):
    workspace = args.output / "workspace"
    fixture = args.output / "initial.canonical.json"
    fixture.write_bytes(git(args.checkout, "show", f"{proof['consoleSource']}:{FIXTURE_PATH}"))
    proof["seedSha256"] = sha(fixture)
    require(sha(args.native) == proof["native"]["binarySha256"], "Pinned native executable changed before workspace initialization")
    command([args.native, "--json", "init", workspace, fixture], args.checkout, args.output, "native-init")
    require(sha(args.native) == proof["native"]["binarySha256"], "Pinned native executable changed before identity initialization")
    identity = json.loads(command([args.native, "--json", "workspace", "identity", "initialize", workspace],
                                  args.checkout, args.output, "native-capture-identity"))
    require(identity.get("operationalMetadataOnly") is True and identity.get("approvalOrPromotion") is False,
            "Workspace capture identity was not operational metadata only")
    expected_html = sha(bundle / "consumer/apps/ontograph-console/dist/index.html")
    console_port = listen_port()
    console_origin = f"http://127.0.0.1:{console_port}"
    proof["passes"] = []
    for label in ("opened", "reopened"):
        require(sha(args.native) == proof["native"]["binarySha256"], "Pinned native executable changed before restart")
        native_port = listen_port(console_port)
        native_origin = f"http://127.0.0.1:{native_port}"
        server = [args.native, "serve", "--bind", "127.0.0.1", "--port", str(native_port), "--workspace-root", args.output]
        with listening(server, args.checkout, args.output, f"native-{label}", native_port,
                       f"OntoGraph local API listening at {native_origin}".encode(), proof["processes"]):
            before = json.loads(request(native_port, "/workspace/status?workspace=workspace", args.output, f"{label}-before"))
            nonce = uuid.uuid4().hex
            env = dict(os.environ, ONTOGRAPH_CONSOLE_ORIGIN=console_origin, ONTOGRAPH_CONSOLE_LAUNCH_NONCE=nonce)
            launcher = [sys.executable, "-B", bundle / "source" / SCRIPTS / "start.py", "--bundle", bundle,
                        "--service-origin", native_origin]
            with listening(launcher, args.checkout, args.output, f"console-{label}", console_port,
                           f"OntoGraph Console listening {nonce} {console_origin}".encode(), proof["processes"], env):
                index = request(console_port, "/", args.output, f"{label}-index")
                require(hashlib.sha256(index).hexdigest() == expected_html, "Served index differs from installed packed consumer index")
                body = {"contract": "ontograph.console-context.v1", "requestId": str(uuid.uuid4()), "generation": 1,
                        "scope": {"roots": [], "proposalRefs": [], "depth": 2, "nodeLimit": 100}}
                raw = request(console_port, "/console/context?workspace=workspace", args.output, f"{label}-console-context",
                              json.dumps(body).encode(), console_origin)
                actual = json.loads(raw)
                context = actual.get("descriptor", {}).get("context", {})
                require(actual.get("contract") == body["contract"] and actual.get("kind") == "resolved"
                        and context.get("requestId") == body["requestId"] and context.get("generation") == body["generation"],
                        "Installed Console did not return the matching native context")
            after = json.loads(request(native_port, "/workspace/status?workspace=workspace", args.output, f"{label}-after"))
            descriptor = actual["descriptor"]
            canonical = after.get("canonicalDataSha256")
            require(re.fullmatch(r"[0-9a-f]{64}", canonical or "") and before.get("canonicalDataSha256") == canonical
                    and descriptor["revision"]["canonicalDataSha256"].removeprefix("sha256:") == canonical,
                    "Console context or native readback changed canonical identity")
            proof["passes"].append({"label": label, "indexSha256": expected_html, "contextSha256": hashlib.sha256(raw).hexdigest(),
                                    "canonicalDataSha256": canonical, "descriptor": descriptor})
    first, last = proof["passes"]
    for key in ("workspaceId", "datasetKey"):
        require(first["descriptor"]["context"][key] == last["descriptor"]["context"][key],
                f"Reopen changed captured {key}")
    require(all(first["descriptor"][key] == last["descriptor"][key] for key in ("scope", "revision"))
            and first["canonicalDataSha256"] == last["canonicalDataSha256"],
            "Reopen did not preserve the native workspace capture and canonical readback")


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--package", type=Path, required=True)
    parser.add_argument("--package-sha256", required=True)
    parser.add_argument("--native", type=Path, required=True)
    parser.add_argument("--native-lock-commit", required=True)
    parser.add_argument("--checkout", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    for name in ("package", "native", "checkout", "output"):
        setattr(args, name, getattr(args, name).resolve())
    require(sys.platform == "linux" and args.output.is_relative_to(args.checkout / ".tmp") and args.output != args.checkout / ".tmp",
            "Use a new output under the exact Linux checkout's .tmp")
    require(re.fullmatch(r"[0-9a-f]{64}", args.package_sha256) and sha(args.package) == args.package_sha256,
            "Console review package digest mismatch")
    native = lock_native(args)
    args.output.mkdir(parents=True, exist_ok=False)
    proof = {"result": "failed", "recordedAt": datetime.now(ZoneInfo("Australia/Melbourne")).isoformat(),
             "native": native, "packageSha256": args.package_sha256, "checkScriptSha256": sha(Path(__file__)), "processes": {}}
    try:
        bundle = args.output / "bundle"
        extract(args.package, bundle)
        require(sha(args.package) == args.package_sha256, "Console archive changed during extraction")
        metadata = json.loads((bundle / "manifest.json").read_bytes())
        source = metadata.get("sourceSha")
        require(source == git(args.checkout, "rev-parse", "HEAD").decode().strip()
                and not git(args.checkout, "status", "--porcelain").strip(), "Use the clean exact package source checkout")
        proof["consoleSource"] = source
        proof["manifestSha256"] = sha(bundle / "manifest.json")
        trusted = args.checkout / SCRIPTS
        shipped = bundle / "source" / SCRIPTS
        verifiers = ("verify.py", "install.py", "start.py", "build.py", "evidence.py", "video.py", "source_custody.py")
        for name in verifiers:
            retained = git(args.checkout, "show", f"{source}:{SCRIPTS}/{name}")
            require(retained == (trusted / name).read_bytes() == (shipped / name).read_bytes(), f"Shipped script differs from committed {name}")
        checked = json.loads(command([sys.executable, "-B", trusted / "verify.py", bundle, "--require-live"],
                                     args.checkout, args.output, "package-verify"))
        require(checked.get("acceptance") == checked.get("liveJourney") == "verified"
                and metadata["liveJourney"]["binarySha256"] == native["binarySha256"]
                and metadata["liveJourney"]["runtimeSourceSha"] == native["sourceCommit"], "Verified package live receipt does not bind the selected native executable")
        proof["verification"] = checked
        command([sys.executable, "-B", shipped / "install.py", bundle], args.checkout, args.output, "package-install")
        exercise(args, bundle, proof)
        proof["result"] = "passed"
    except Exception as err:
        proof["failure"] = str(err)
        raise
    finally:
        (args.output / "reopen.json").write_text(json.dumps(proof, indent=2) + "\n")
    print(json.dumps({"result": proof["result"], "receipt": str(args.output / "reopen.json")}))


if __name__ == "__main__":
    main()
