#!/usr/bin/env python3
"""Run the frozen S05 acceptance contract through a native extracted archive."""

import argparse
import base64
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import secrets
import socket
import stat
import subprocess
import tarfile
import time
import urllib.error
import urllib.request
import zipfile

from run_answer_source_admission_proof import CANONICAL_FIXTURE, REQUEST_FIXTURE

ROOT = Path(__file__).resolve().parents[1]
SHARED = ROOT / "tools/shared-execution"
FIXTURE = SHARED / "ontouml"
PINS = SHARED / "windows-s05/pins.json"
LINUX_DESCRIPTOR = FIXTURE / "toolchain.json"
S05_LINUX_DIRECTORY = "toolchains/s05-linux-x86_64"
S05_RUNTIME_LIBRARIES = ("libgcc_s.so.1", "libstdc++.so.6")
WINDOWS_DESCRIPTOR = SHARED / "windows-s05/product.json"
SCHEMA = ROOT / "schemas/external/ontouml/ontouml-schema-v1.0.2.yaml"
CONTRACT = "ontograph.installed-regeneration.v1"
GENERATED = "src/generated/preview-request.ts"
SERVER = "src/server.ts"
TERMINAL_OBSERVATION_SECONDS = 60
TERMINAL_POLL_SECONDS = 0.2
LIVE_POLL_SECONDS = 0.025


def require(condition, message):
    if not condition:
        raise AssertionError(message)


def digest(value):
    return "sha256:" + hashlib.sha256(value).hexdigest()


def file_digest(path, algorithm="sha256"):
    with path.open("rb") as stream:
        return algorithm + ":" + hashlib.file_digest(stream, algorithm).hexdigest()


def compact(value, *, sort_keys=True):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), sort_keys=sort_keys).encode()


def read_json(path):
    return json.loads(path.read_bytes())


def write_json(path, value):
    path.write_bytes(compact(value) + b"\n")


def run_checked(arguments, cwd=ROOT, env=None):
    return subprocess.run(arguments, cwd=cwd, env=env, check=True, capture_output=True, timeout=30).stdout


def git(*args):
    return run_checked(["git", *args]).decode().strip()


def inventory(path):
    entries = {}
    for entry in sorted(path.rglob("*")):
        metadata = entry.lstat()
        require(not entry.is_symlink() and not (
            getattr(metadata, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
        ), f"Unexpected linked inventory entry {entry}")
        require(entry.is_dir() or entry.is_file(), f"Unsupported inventory entry {entry}")
        entries[entry.relative_to(path).as_posix()] = (
            "directory" if entry.is_dir() else file_digest(entry)
        )
    return entries


def restrict_windows_directory(path):
    sid = run_checked(["whoami.exe", "/user", "/fo", "csv", "/nh"]).decode(errors="replace")
    match = re.search(r"S-1-5-[0-9-]+", sid)
    require(match, "Could not resolve current Windows owner")
    run_checked([
        "icacls.exe", str(path), "/inheritance:r", "/grant:r",
        f"*{match[0]}:(OI)(CI)(F)", "*S-1-5-18:(OI)(CI)(F)",
    ])


def private_directory(path):
    if os.name == "nt":
        # CPython mode 0700 adds an explicit OWNER RIGHTS trustee on Windows.
        # Provision only the deployment user's and SYSTEM's grants here.
        path.mkdir()
        restrict_windows_directory(path)
    else:
        path.mkdir(mode=0o700)


def windows_owner_rights(path):
    return json.loads(run_checked([
        "pwsh.exe", "-NoProfile", "-NonInteractive", "-Command",
        "$ErrorActionPreference = 'Stop'; "
        "$acl = Get-Acl -LiteralPath $env:ONTOGRAPH_PROOF_ACL_PATH; "
        "$rules = $acl.GetAccessRules($true, $true, [Security.Principal.SecurityIdentifier]); "
        "$matches = @($rules | Where-Object { $_.IdentityReference.Value -eq 'S-1-3-4' }); "
        "ConvertTo-Json -Compress -InputObject ($matches.Count -ne 0)",
    ], env={**os.environ, "ONTOGRAPH_PROOF_ACL_PATH": str(path)}))


def compare_windows_host_acl(product, host, observed):
    legacy = product.root / "legacy-mode-0700-host"
    legacy.mkdir(mode=0o700)
    restrict_windows_directory(legacy)
    (legacy / "host.json").write_bytes((host / "host.json").read_bytes())
    legacy_product = InstalledProduct(product.binary, product.root, legacy)
    for name, transport, directory in (
        ("legacyPython0700", legacy_product, legacy), ("nativeDirectory", product, host),
    ):
        state = observed[name] = {
            "ownerRightsTrustee": windows_owner_rights(directory),
            "lockBefore": (directory / "host.lock").exists(),
        }
        try:
            state["capabilities"] = transport.cli_operation("capabilities")
        finally:
            state["lockAfter"] = (directory / "host.lock").exists()
    corrected = observed["nativeDirectory"]
    require(not corrected["ownerRightsTrustee"] and corrected["lockAfter"]
            and corrected["capabilities"]["state"] == "configured",
            "Windows host provisioning did not pass the installed private-root verifier")
    legacy_result = observed["legacyPython0700"]
    if legacy_result["ownerRightsTrustee"]:
        require(not legacy_result["lockAfter"] and legacy_result["capabilities"]["state"] == "unavailable",
                "The installed verifier accepted a legacy Windows host with an extra trustee")


def archive_identity(summary_path, exact_sha):
    system = platform.system()
    require(system in {"Linux", "Windows"} and platform.machine().lower() in {"amd64", "x86_64"},
            "Acceptance requires native Linux or Windows x64")
    windows = system == "Windows"
    target = "x86_64-windows" if windows else "x86_64-linux"
    extension = ".zip" if windows else ".tar.gz"
    binary_name = "ontograph.exe" if windows else "ontograph"
    summary = read_json(summary_path)
    package = summary["package"]
    archive = Path(summary["archive"]["path"]).resolve(strict=True)
    binary = Path(summary["smoke"]["extractedBinary"]).resolve(strict=True)
    require(package["gitCommit"] == exact_sha and package["targetTriple"] == target,
            "Archive is not for the exact candidate and native target")
    require(summary["archive"]["name"] == archive.name and archive.name.endswith(extension),
            "Archive format does not match the native target")
    require(file_digest(archive) == summary["archive"]["sha256"], "Product archive digest mismatch")
    require(package["binaryName"] == binary_name and binary.name == binary_name
            and binary.parent.name == "extract", "Expected the product archive's extracted executable")
    if windows:
        with zipfile.ZipFile(archive) as contents:
            packaged = contents.read(binary_name)
    else:
        with tarfile.open(archive, "r:gz") as contents:
            member = contents.getmember("./" + binary_name)
            require(member.isfile(), "Archive executable is not an ordinary file")
            with contents.extractfile(member) as stream:
                packaged = stream.read()
    executable_digest = file_digest(binary)
    require(executable_digest == digest(packaged), "Extracted executable differs from archive")
    if windows:
        pe_offset = int.from_bytes(packaged[60:64], "little")
        require(packaged.startswith(b"MZ") and packaged[pe_offset:pe_offset + 6] == b"PE\x00\x00\x64\x86",
                "Product archive does not contain a Windows x64 executable")
    else:
        require(packaged[:6] == b"\x7fELF\x02\x01" and packaged[18:20] == b"\x3e\x00",
                "Product archive does not contain a Linux x64 executable")
    checksums = (binary.parent / "checksums.txt").read_text(encoding="utf-8-sig").splitlines()
    require(f"{executable_digest}  {binary_name}" in checksums, "Package checksums do not identify the executable")
    manifest = read_json(binary.parent / "release-manifest.json")
    require(manifest["gitCommit"] == exact_sha and manifest["targetTriple"] == target,
            "Extracted release manifest differs from the qualified commit and target")
    return binary, {
        "commit": exact_sha,
        "target": target,
        "archive": archive.name,
        "archiveDigest": file_digest(archive),
        "binaryDigest": executable_digest,
        "os": platform.platform(),
        "machine": platform.machine(),
        "runnerImage": os.environ.get("ImageOS"),
        "runnerImageVersion": os.environ.get("ImageVersion"),
        "run": os.environ.get("GITHUB_RUN_ID"),
        "runAttempt": os.environ.get("GITHUB_RUN_ATTEMPT"),
    }


class InstalledProduct:
    def __init__(self, binary, root, host, workspace_root=None):
        self.binary = binary
        self.root = root
        self.workspace_root = workspace_root or root
        self.env = {key: value for key, value in os.environ.items() if not key.startswith("ONTOGRAPH_")}
        self.env["ONTOGRAPH_REGENERATION_HOST"] = str(host)
        self.opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
        self.process = None

    def __enter__(self):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as reservation:
            reservation.bind(("127.0.0.1", 0))
            port = reservation.getsockname()[1]
        self.endpoint = f"http://127.0.0.1:{port}"
        with (self.root / "server.stdout").open("wb") as out, (self.root / "server.stderr").open("wb") as err:
            self.process = subprocess.Popen([
                str(self.binary), "serve", "--bind", "127.0.0.1", "--port", str(port),
                "--workspace-root", str(self.workspace_root), "--output", "json",
            ], cwd=self.root, env=self.env, stdout=out, stderr=err)
        try:
            until = time.monotonic() + 20
            while time.monotonic() < until:
                require(self.process.poll() is None, "Installed loopback process exited during startup")
                try:
                    status, _ = self.http("GET", "/health", timeout=1)
                    if status == 200:
                        return self
                except OSError:
                    pass
                time.sleep(0.05)
            raise RuntimeError("Installed loopback server never became healthy")
        except BaseException:
            self.__exit__()
            raise

    def __exit__(self, *_):
        if self.process is not None and self.process.poll() is None:
            self.process.kill()
            self.process.wait(timeout=10)

    def http(self, method, path, body=None, token=None, timeout=20):
        headers = {"Content-Type": "application/json"} if body is not None else {}
        if token is not None:
            headers["Authorization"] = f"Bearer {token}"
        request = urllib.request.Request(
            self.endpoint + path, data=None if body is None else compact(body),
            headers=headers, method=method,
        )
        try:
            with self.opener.open(request, timeout=timeout) as response:
                return response.status, json.load(response)
        except urllib.error.HTTPError as response:
            with response:
                return response.code, json.load(response)

    def start_cli(self, arguments, token=None):
        env = dict(self.env)
        if token is not None:
            env["ONTOGRAPH_REGENERATION_TOKEN"] = token
        return subprocess.Popen(
            [str(self.binary), "--json", *arguments], cwd=self.root, env=env,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        )

    @staticmethod
    def finish_cli(process):
        try:
            stdout, stderr = process.communicate(timeout=TERMINAL_OBSERVATION_SECONDS)
        except subprocess.TimeoutExpired:
            process.kill()
            process.communicate()
            raise
        return process.returncode, stdout, stderr

    def cli(self, *arguments, token=None):
        return self.finish_cli(self.start_cli(arguments, token))

    def api_operation(self, verb, operation_id=None, token=None, **extras):
        if verb == "capabilities":
            return self.http("GET", "/regeneration/capabilities", token=token)
        return self.http(
            "POST", "/regeneration/" + verb, {"operationId": operation_id, **extras}, token,
        )

    def cli_operation(self, verb, *parameters, token=None):
        exit_code, stdout, stderr = self.cli("regeneration", verb, *parameters, token=token)
        try:
            payload = json.loads(stdout)
        except ValueError as error:
            raise AssertionError(f"CLI {verb} produced no JSON (exit {exit_code}): {stderr[:400]!r}") from error
        require(payload.get("ok") == (exit_code == 0), f"CLI {verb} status differs from its JSON")
        return payload


def provision_inputs(product, workspace, source_inputs, predecessor_context=None):
    request_template = read_json(REQUEST_FIXTURE)["admission"]
    if predecessor_context is not None:
        request_template.update(predecessor_context)
    admissions = {}
    canonical = workspace / "data/canonical.json"
    for name, content in source_inputs.items():
        artifact = "artifact:s05-" + name
        expected = digest(content)
        request = {
            **request_template,
            "artifactRef": artifact,
            "sourceRef": "source:s05-" + name,
            "sourceLabel": "Installed S05 " + name,
            "idempotencyKey": "answer:installed-s05:" + name,
            "answerBase64": base64.b64encode(content).decode("ascii"),
            "declaredByteLength": len(content),
            "declaredSha256": expected.removeprefix("sha256:"),
            "expectedCanonicalDataSha256": file_digest(canonical).removeprefix("sha256:"),
        }
        status, report = product.http("POST", "/imports/answer-sources", {
            "workspace": workspace.name, "admission": request,
        })
        require(status in {200, 201} and report.get("status") in {"admitted", "committed"},
                f"Installed source admission failed for {name}: {status} {report.get('status')}")
        receipt = report["receiptRef"]
        receipt_id = receipt.removeprefix("answer-source-receipt:")
        require(re.fullmatch("[0-9a-f]{32}", receipt_id), "Unexpected admission receipt ID")
        retained = workspace / "artifacts/answer-source-admissions"
        require(file_digest(retained / f"{receipt_id}.utf8") == expected,
                f"Admitted content differs from source for {name}")
        admissions[name] = {
            "receiptId": receipt_id,
            "pin": {
                "artifactRef": artifact,
                "admissionRef": receipt,
                "content": expected,
                "admission": file_digest(retained / f"{receipt_id}.receipt.json"),
            },
        }
    return admissions


def proof_sources(descriptor, authored_checkout=None):
    supported = {name: (FIXTURE / "models" / (name + ".json")).read_bytes()
                 for name in ("base", "required", "unsupported")}
    app = read_json(FIXTURE / "application-base.json")
    paths = {
        path: (FIXTURE / "app" / path).read_bytes().decode("utf-8") for path in app["files"]
    }
    require({path: digest(content.encode()) for path, content in paths.items()} == app["files"],
            "Frozen application fixture differs from its authored inventory")
    if authored_checkout is not None:
        require(authored_checkout.resolve(strict=True).is_relative_to(ROOT / ".tmp")
                and run_checked(["git", "rev-parse", "HEAD"], authored_checkout).decode().strip() == app["commit"],
                "Authored application checkout is not the exact pinned commit under .tmp")
    for path, expected in app["files"].items():
        relative = (FIXTURE / "app" / path).relative_to(ROOT).as_posix()
        blob = run_checked(["git", "show", f'{app["commit"]}:{relative}'], authored_checkout or ROOT)
        require(digest(blob) == expected, f"{path} differs from the authored application commit")
    drifted = dict(paths)
    drifted[GENERATED] = paths[GENERATED].replace(
        'typeof request["reference"] !== "string"', 'typeof request["reference"] === "boolean"',
    )
    return {
        **supported,
        "base-selected": supported["base"],
        "exchange-schema": SCHEMA.read_bytes(),
        "mapping": (FIXTURE / "mapping.json").read_bytes(),
        "template": (FIXTURE / "template.json").read_bytes(),
        "application-base": (FIXTURE / "application-base.json").read_bytes(),
        "toolchain": descriptor.read_bytes(),
        "clean": compact(paths) + b"\n",
        "drift": compact(drifted) + b"\n",
    }


def provision_tools(node, typescript, root, descriptor):
    windows = os.name == "nt"
    pins = read_json(PINS if windows else descriptor)
    require(file_digest(node) == "sha256:" + pins["node"]["sha256"], "Pinned Node digest mismatch")
    require(file_digest(typescript, "sha512") == "sha512:" + pins["typescript"]["sha512"],
            "Pinned TypeScript archive digest mismatch")
    owned_node = root / ("node.exe" if windows else "node")
    owned_typescript = root / "typescript.tgz"
    owned_node.write_bytes(node.read_bytes())
    owned_typescript.write_bytes(typescript.read_bytes())
    owned_node.chmod(0o700)
    require(file_digest(owned_node) == file_digest(node), "Staged Node digest mismatch")
    require(file_digest(owned_typescript, "sha512") == file_digest(typescript, "sha512"),
            "Staged TypeScript archive digest mismatch")
    return owned_node, owned_typescript


def verify_packaged_linux_tools(binary, archive, descriptor):
    install = binary.parent
    manifest = read_json(install / "release-manifest.json")
    inventory = {item["path"]: item for item in manifest["files"]}
    pins = read_json(descriptor)
    bindings = [
        ("node", "sha256", pins["node"]["sha256"]),
        ("typescript.tgz", "sha512", pins["typescript"]["sha512"]),
        *((name, "sha256", pins["host"]["files"][f"/usr/lib/x86_64-linux-gnu/{name}"])
          for name in S05_RUNTIME_LIBRARIES),
    ]
    assets = {}
    with tarfile.open(archive, "r:gz") as members:
        for name, algorithm, pinned in bindings:
            relative = f"{S05_LINUX_DIRECTORY}/{name}"
            path = install / relative
            file = inventory[relative]
            observed = file_digest(path, algorithm)
            require(observed == f"{algorithm}:{pinned}", f"Installed {name} differs from descriptor")
            member = members.getmember("./" + relative)
            require(member.isfile() and member.size == file["bytes"] == path.stat().st_size,
                    f"Installed {name} differs from archive layout")
            with members.extractfile(member) as stream:
                archive_digest = "sha256:" + hashlib.file_digest(stream, "sha256").hexdigest()
            require(archive_digest == file["sha256"] == file_digest(path),
                    f"Installed {name} differs from archive bytes")
            assets[name] = observed
    return assets


def configure_host(host, workspace, scratch, node, typescript, admissions, owner, foreign,
                   predecessor=None, actor=None):
    profiles = {}
    for profile, selected, snapshot in [
        ("base", "base-selected", "clean"),
        ("required", "required", "clean"),
        ("unsupported", "unsupported", "clean"),
        ("drift", "required", "drift"),
    ]:
        keys = [
            "base", selected, "exchange-schema", "mapping", "template",
            "application-base", "toolchain", snapshot,
        ]
        profiles[profile] = {"inputs": [admissions[key] for key in keys]}
        if predecessor is not None:
            profiles[profile]["predecessor"] = predecessor
    config = {
        "contractVersion": CONTRACT,
        "workspaceRoot": str(workspace),
        "workspaceId": "installed-s05-proof",
        "policyRevision": "policy-s05-v1",
        "assets": {"scratchRoot": str(scratch)},
        "profiles": profiles,
        "grants": [
            {
                "credentialDigest": digest(owner.encode()), "principal": "fixture-owner",
                "read": list(profiles), "execute": list(profiles),
            },
            {
                "credentialDigest": digest(foreign.encode()), "principal": "fixture-foreign",
                "read": ["base"], "execute": ["base"],
            },
        ],
    }
    if predecessor is not None:
        config["grants"][0]["governanceActorRef"] = actor
    if node is not None:
        config["assets"].update(node=str(node), typescriptArchive=str(typescript))
    write_json(host / "host.json", config)
    return profiles


def worker_identity(supervisor_digest=None):
    engine = ROOT / "rust/ontograph-engine/src"
    files = [
        engine / "installed_regeneration.rs",
        engine / "ontouml_execution.rs",
        engine / "ontouml_execution/portable.rs",
        ROOT / "rust/ontograph-core/src/regeneration_custody.rs",
        ROOT / "rust/ontograph-core/src/regeneration_custody/host.rs",
        ROOT / "rust/ontograph-core/src/candidate_promotion_store.rs",
    ]
    if os.name == "nt":
        windows = SHARED / "windows-s05"
        files += [
            engine / "ontouml_execution/windows.rs",
            engine / "ontouml_execution/windows/native.rs",
            engine.parent / "build.rs",
            windows / "launch.cpp",
            windows / "compiler.cjs",
            windows / "http.cjs",
        ]
        require(supervisor_digest is not None, "Missing compiled Windows supervisor identity")
    else:
        files += [engine / "ontouml_execution/linux.rs",
                  ROOT / "rust/ontograph-core/src/s05_toolchain.rs"]
    members = [CONTRACT, *(file_digest(path) for path in files)]
    if supervisor_digest is not None:
        members.append(supervisor_digest)
    return digest(compact(members))


def ownership_markers(host, workspace):
    lock = workspace / "metadata/workspace.write.lock"
    return {
        "hostConfig": (host / "host.json").is_file(),
        "hostLock": (host / "host.lock").is_file(),
        "workerLock": (host / "worker.lock").is_file(),
        "workspaceLock": lock.is_dir(),
        "workspaceLockOwner": (lock / "owner.json").is_file(),
        "workspaceRecovery": (workspace / "metadata/transactions/canonical-write-recovery.json").is_file(),
    }


def observe_capabilities(product, token, observation):
    status, api_body = product.api_operation("capabilities", token=token)
    observation["api"] = {"status": status, "body": api_body}
    observation["cli"] = product.cli_operation("capabilities", token=token)
    return status, api_body


def check_discovery(product, token, profiles, app, descriptor, config_path, workspace, observations):
    host = config_path.parent
    observations["beforeDiscovery"] = ownership_markers(host, workspace)
    observations["anonymous"] = {}
    anonymous_status, anonymous = observe_capabilities(product, None, observations["anonymous"])
    observations["afterAnonymous"] = ownership_markers(host, workspace)
    observations["authenticated"] = {}
    try:
        http_status, body = observe_capabilities(product, token, observations["authenticated"])
    finally:
        observations["afterAuthenticated"] = ownership_markers(host, workspace)
    require(anonymous_status == 200 and anonymous == observations["anonymous"]["cli"]
            and not anonymous["profiles"], "Anonymous capability response or source scope differs")
    require(http_status == 200, f"Installed authenticated capability HTTP {http_status}: {body.get('code')}")
    require(body == observations["authenticated"]["cli"], "Installed capabilities differ between CLI and API")
    require(body["available"] and body["state"] == "configured", "Host capability is unavailable")
    require(set(body["operations"]) == {"capabilities", "submit", "status", "receipt", "artifact",
                                        "cancel", "recover"}, "Incorrect installed operation inventory")
    require(set(body["profiles"]) == set(profiles), "Authorized discovery omitted a configured profile")
    native_platform = "windows-x86_64" if os.name == "nt" else "linux-x86_64"
    require(body["platform"] == native_platform, "Capabilities identify the wrong native platform")
    generator = file_digest(ROOT / "rust/ontograph-engine/src/ontouml_regeneration.rs")
    toolchain = file_digest(descriptor)
    # The Windows worker also joins its compiled, embedded supervisor.
    # Independently check that complete hash once native execution reports it.
    worker = worker_identity() if os.name != "nt" else body["profiles"]["base"]["pins"]["worker"]
    require(re.fullmatch(r"sha256:[0-9a-f]{64}", worker), "Discovery omitted a stable worker digest")
    environment = digest(compact([CONTRACT, native_platform, worker, toolchain]))
    for name, discovered in body["profiles"].items():
        request = discovered["pins"]
        expected_inputs = [record["pin"] for record in profiles[name]["inputs"]]
        require(request["orderedInputs"] == expected_inputs, f"{name} exact admitted input pins differ")
        require(request.get("predecessor") == profiles[name].get("predecessor"),
                f"{name} exact governed predecessor differs")
        require(request["scope"] == name and request["ownedGeneratedPaths"] == [GENERATED],
                f"{name} scope or owned generated paths differ")
        require(request["current"]["applicationCommit"] == app["commit"]
                and request["current"]["policyRevision"] == "policy-s05-v1"
                and request["current"]["policy"] == file_digest(config_path)
                and request["current"]["generatedPathInventory"]
                == digest(compact([[GENERATED, app["files"][GENERATED]]]))
                and request["lockfile"] == app["files"]["package-lock.json"]
                and request["toolchain"] == toolchain
                and request["capability"] == digest(CONTRACT.encode())
                and request["environment"] == environment,
                f"{name} current or toolchain pins differ")
        for field, index in [("modelRevision", 1), ("exchangeSchema", 2), ("mapping", 3), ("template", 4)]:
            require(request[field] == expected_inputs[index]["content"], f"{name} {field} pin differs")
        require(request["generator"] == generator
                and request["worker"] == worker,
                f"{name} executor source pins differ")
        expected_binding = digest(compact([CONTRACT, request]))
        require(discovered["requestDigest"] == expected_binding, f"{name} request binding differs")
    return body


def response_result(response, operation):
    require(response.get("contractVersion") == CONTRACT and response.get("ok"),
            f"{operation} rejected: {response}")
    return response["result"]


def api_result(status, body, operation):
    require(status in {200, 202}, f"{operation} failed with HTTP {status}: {body}")
    return response_result(body, operation)


def retain_wait_failure(product, token, operation, observation):
    host = Path(product.env["ONTOGRAPH_REGENERATION_HOST"])
    observation["markersAtDeadline"] = ownership_markers(host, product.root / "workspace")
    observation["scratchEntriesAtDeadline"] = sorted(
        entry.name for entry in (product.root / "scratch").iterdir()
    )
    observation["serverLogTails"] = {}
    for filename in ("server.stdout", "server.stderr"):
        path = product.root / filename
        with path.open("rb") as stream:
            stream.seek(max(0, path.stat().st_size - 4096))
            observation["serverLogTails"][filename] = stream.read(4096).decode("utf-8", errors="replace")
    for verb in ("status", "receipt"):
        for transport in ("api", "cli"):
            key = f"{verb}AtDeadline_{transport}"
            try:
                if transport == "api":
                    status, body = product.api_operation(verb, operation, token)
                    observation[key] = {"http": status, "body": body}
                else:
                    observation[key] = product.cli_operation(verb, operation, token=token)
            except (OSError, ValueError, AssertionError, subprocess.TimeoutExpired) as error:
                observation[key] = {"readError": str(error)[:400]}


def wait_status(product, token, operation, state, *, seconds=TERMINAL_OBSERVATION_SECONDS,
                live_process=None, interval=None, observation=None):
    if interval is None:
        interval = TERMINAL_POLL_SECONDS if state == "terminal" else LIVE_POLL_SECONDS
    started = time.monotonic()
    deadline = started + seconds
    if observation is not None:
        observation.update(intervalMs=int(interval * 1000), transitions=[])
    while time.monotonic() < deadline:
        http_status, body = product.api_operation("status", operation, token)
        if observation is not None:
            elapsed_ms = int((time.monotonic() - started) * 1000)
            observation["elapsedMs"] = elapsed_ms
            observation["lastStatus"] = {"http": http_status, "body": body}
            current = body["result"]["status"]["state"] if body.get("ok") else body.get("code")
            transitions = observation["transitions"]
            if len(transitions) < 16 and (not transitions or transitions[-1]["state"] != current):
                transitions.append({"state": current, "elapsedMs": elapsed_ms})
        if http_status == 200:
            reply = response_result(body, "status")
            current = reply["status"]
            if current["state"] == state:
                return reply
            require(current["state"] != "terminal", f"Operation became terminal before {state}: {current}")
        else:
            require(body.get("code") in {"denied", "unavailable", "busy"},
                    f"Unexpected status response: {http_status} {body}")
        if live_process is not None:
            require(live_process.poll() is None, f"Owned CLI process ended before observing {state}")
        time.sleep(interval)
    if observation is not None:
        retain_wait_failure(product, token, operation, observation)
    raise AssertionError(f"Operation did not reach {state} within {seconds} seconds")


def checked_terminal(product, owner, operation, submitted, pins, disposition):
    status = wait_status(product, owner, operation, "terminal")
    api_status, api_receipt = product.api_operation("receipt", operation, owner)
    receipt = api_result(api_status, api_receipt, "receipt")
    cli_receipt = product.cli_operation("receipt", operation, token=owner)
    cli_status = product.cli_operation("status", operation, token=owner)
    require(api_receipt == cli_receipt and status == response_result(cli_status, "status"),
            "Terminal status or complete receipt differs between transports")
    terminal = receipt["terminal"]
    require(receipt["pinsCurrent"] and receipt["pins"] == pins, "Receipt does not retain the exact request pins")
    require(submitted["schema"] == 1 and re.fullmatch(r"sha256:[0-9a-f]{64}", submitted["fingerprint"]),
            "Submission does not retain its versioned custody fingerprint")
    require(submitted.get("predecessor") == pins.get("predecessor"),
            "Submission omitted the exact governed predecessor")
    require(receipt["submission"] == submitted and terminal["submission"] == submitted,
            "Receipt does not retain the original submission")
    require(status["status"]["value"] == terminal and terminal["disposition"] == disposition,
            f"Wrong terminal disposition, expected {disposition}: {receipt['diagnostics']}")
    return {"status": cli_status, "receipt": cli_receipt}


def submit_replay(product, token, operation, name, request_digest, *, api_first, report, interval=None):
    if api_first:
        response = product.api_operation("submit", operation, token, profile=name, requestDigest=request_digest)
        report["initialSubmit"] = {"http": response[0], "body": response[1]}
        initial = api_result(*response, "submit")
        report["submission"] = initial["submission"]
        observation = report["terminalObservation"] = {}
        wait_status(product, token, operation, "terminal", interval=interval, observation=observation)
        replay = response_result(product.cli_operation("submit", operation, name, request_digest, token=token),
                                 "submit replay")
    else:
        initial = response_result(product.cli_operation("submit", operation, name, request_digest, token=token),
                                  "submit")
        response = product.api_operation("submit", operation, token, profile=name, requestDigest=request_digest)
        replay = api_result(*response, "submit replay")
    require(initial == replay and initial["submission"]["operation"] == operation,
            "Exact replay failed to return the original submission across both installed transports")
    return initial["submission"]


def model_link(link, model, pin):
    require(link["revision"] == model["id"] and link["artifact"] == pin,
            f"Model link pins do not match admitted revision {model['id']}")
    match = re.fullmatch(r"/elements/([0-9]+)", link["locator"])
    require(match and model["elements"][int(match[1])]["id"] == link["element"],
            f"Model link does not resolve to {link['element']}")


def generation_oracle(name, generation, app, windows, oracle, pins):
    expected_source = ("sha256:" + windows["requiredSourceSha256"]) if name == "required" else app["files"][GENERATED]
    source = generation["generated_source"]
    require(generation["generated_digest"] == digest(source.encode()) == expected_source,
            f"{name} generated source differs from the frozen bytes")
    require(generation["property_count"] == oracle["models"][f"model-{name}"]["properties"],
            f"{name} generated property count differs from the oracle")
    require({path: digest(text.encode()) for path, text in generation["application_files"].items()}
            == {**app["files"], GENERATED: expected_source}, "Candidate changed handwritten application bytes")
    roles = ["base_model", "selected_model", "exchange_schema", "mapping", "template", "application_base",
             "application_snapshot"]
    expected = {name: {"artifact": admitted["artifactRef"], "content_digest": admitted["content"]}
                for name, admitted in zip(roles, [*pins["orderedInputs"][:6], pins["orderedInputs"][7]])}
    require(generation["inputs"] == expected, "Candidate input pins differ from admitted refs and bytes")
    model = read_json(FIXTURE / f"models/{name}.json")
    base = read_json(FIXTURE / "models/base.json")
    mapping = read_json(FIXTURE / "mapping.json")
    template = read_json(FIXTURE / "template.json")
    lineage = generation["generated_lineage"]
    require(lineage["path"] == GENERATED and lineage["digest"] == expected_source,
            "Generated lineage path or digest differs")
    require(lineage["mapping"] == {"revision": mapping["revision"], "artifact": expected["mapping"]}
            and lineage["template"] == {"revision": template["revision"], "artifact": expected["template"]},
            "Generated lineage does not pin the exact mapping and template revisions")
    rows = lineage["rows"]
    require(len({row["symbol"] for row in rows}) == len(rows) == 5 + int(name == "required"),
            "Generated lineage coverage differs from the oracle")
    lines = source.splitlines()
    for row in rows:
        model_link(row["source"], model, expected["selected_model"])
        first, last = row["lines"]
        symbol = row["symbol"].rsplit(".", 1)[-1]
        require(1 <= first <= last <= len(lines) and symbol in "\n".join(lines[first - 1:last]),
                f"Generated lineage does not point to symbol {symbol}")
        if "mapped_property" in row:
            prop = row["mapped_property"]
            for role, element in [("source", "property"), ("owner", "owner"), ("value_type", "value_type")]:
                model_link(prop[role], model, expected["selected_model"])
                require(prop[role]["element"] == oracle["required_change"][element], f"Wrong mapped {element}")
            index = re.fullmatch(r"/entries/([0-9]+)", row["mapping"]["locator"])
            require(index and mapping["entries"][int(index[1])]["id"] == row["mapping"]["entry"]
                    and row["mapping"] == prop["mapping"], "Field mapping lineage does not resolve")
        else:
            require(row["source"]["element"] == oracle["required_change"]["owner"]
                    and row["mapping"] == {"entry": mapping["revision"], "locator": ""},
                    "Declaration or request-type lineage does not bind the owning Class and mapping")
    handwritten = generation["handwritten_lineage"]
    require(handwritten["commit"] == app["commit"]
            and handwritten["files"] == {path: value for path, value in app["files"].items()
                                         if path != GENERATED}, "Handwritten lineage differs from the authored app")
    server_lines = generation["application_files"][SERVER].splitlines()
    handwritten_symbols = {"createPreviewServer", "respondWithError"}
    require({row["symbol"] for row in handwritten["symbols"]} == handwritten_symbols,
            "Handwritten symbol inventory differs")
    for row in handwritten["symbols"]:
        first, last = row["lines"]
        require(row["path"] == SERVER and row["digest"] == app["files"][SERVER]
                and 1 <= first <= last <= len(server_lines) and row["symbol"] in server_lines[first - 1],
                "Handwritten symbol lineage does not resolve to authored bytes")
    semantic = generation["semantic_diff"]
    text = generation["text_diff"]
    if name == "base":
        require(not semantic and not text, "Unchanged model generated semantic or textual changes")
    else:
        change, = semantic
        require(change["change"] == "multiplicity_narrowed"
                and change["request_compatibility"] == "missing_reference_rejected",
                "Required-reference compatibility is incorrect")
        expected_change = oracle["required_change"]
        for side, revision, expected_pin in [
            ("before", base, expected["base_model"]), ("after", model, expected["selected_model"]),
        ]:
            require(change[side]["multiplicity"] == expected_change[side], "Wrong semantic multiplicity")
            for role, element in [("source", "property"), ("owner", "owner"), ("value_type", "value_type")]:
                model_link(change[side][role], revision, expected_pin)
                require(change[side][role]["element"] == expected_change[element],
                        "Semantic change references the wrong model element")
        diff = text.splitlines()
        require(diff[:2] == [f"--- base/{GENERATED}", f"+++ candidate/{GENERATED}"]
                and [line[1:] for line in diff[2:] if line.startswith("-")] == [expected_change["removed"]]
                and [line[1:] for line in diff[2:] if line.startswith("+")] == expected_change["added"],
                "Textual diff differs from the required-reference oracle")


def candidate_bytes(value):
    payload = bytes(value["bytes"])
    require(digest(payload) == value["digest"], "Candidate manifest references mismatched bytes")
    return payload


def artifact_oracle(product, token, operation, receipt, name, app, frozen, oracle):
    artifact_digest = receipt["terminal"]["artifactDigest"]
    http_status, body = product.api_operation("artifact", operation, token, artifactDigest=artifact_digest)
    result = api_result(http_status, body, "artifact")
    require(body == product.cli_operation("artifact", operation, artifact_digest, token=token),
            "Full artifact response differs between CLI and API")
    artifact = result["artifact"]
    manifest_bytes = result["manifestJson"].encode("utf-8")
    require(result["operationId"] == operation and result["pinsCurrent"]
            and result["artifactDigest"] == digest(manifest_bytes) == artifact_digest
            and json.loads(manifest_bytes) == artifact,
            "Readback does not verify the exact artifact manifest")
    generation, execution = (result["evidence"][key] for key in ("generation", "execution"))
    require(artifact.get("predecessor") == receipt["pins"].get("predecessor"),
            "Manifest omitted the exact governed predecessor")
    require(json.loads(candidate_bytes(artifact["executionEvidence"])) == result["evidence"],
            "Manifest execution evidence differs from decoded evidence")
    file, = artifact["files"]
    require(file["path"] == GENERATED
            and candidate_bytes(file["content"]) == generation["generated_source"].encode(),
            "Manifest generated file differs from retained source")
    require(json.loads(candidate_bytes(artifact["semanticDiff"])) == generation["semantic_diff"]
            and candidate_bytes(artifact["textualDiff"]).decode() == generation["text_diff"],
            "Manifest diffs differ from decoded evidence")
    require({artifact[check] for check in ("generation", "build", "test")} == {"passed"},
            "Manifest does not report each required stage as passed")
    generation_oracle(name, generation, app, frozen, oracle, receipt["pins"])
    rows = generation["generated_lineage"]["rows"]
    require(len(artifact["trace"]) == len(rows), "Manifest trace omits symbol lineage")
    for manifest_row, row in zip(artifact["trace"], rows):
        require(manifest_row == {
            "sourceRef": row["source"]["artifact"]["artifact"],
            "sourceDigest": row["source"]["artifact"]["content_digest"],
            "sourceElement": row["source"]["element"],
            "locator": row["source"]["locator"],
            "mappingEntry": row["mapping"]["entry"],
            "mappingDigest": receipt["pins"]["mapping"],
            "templateDigest": receipt["pins"]["template"],
            "filePath": GENERATED,
            "fileDigest": generation["generated_digest"],
            "symbol": row["symbol"],
            "firstLine": row["lines"][0],
            "lastLine": row["lines"][1],
        }, "Manifest trace and generated lineage disagree")
    require(execution["generation_inputs"] == generation["inputs"]
            and execution["generated_digest"] == generation["generated_digest"]
            and execution["application_files"] == {
                path: digest(text.encode()) for path, text in generation["application_files"].items()
            }, "Native execution provenance does not bind exact candidate bytes")
    compiled = {}
    for output in execution["build_artifacts"]:
        path = output["path"]
        require(path not in compiled, "Native execution repeated a compiled file")
        require(digest(output["contents"].encode()) == output["digest"], "Compiled file digest mismatch")
        compiled[path] = output["contents"]
    expected_outputs = {path: "sha256:" + value for path, value in frozen["linuxOutputs"][name].items()}
    require({path: digest(text.encode()) for path, text in compiled.items()} == expected_outputs,
            "Native compiled files differ from frozen exact-byte digests")
    require(execution["artifact_digest"] == digest(compact(compiled) + b"\n")
            == "sha256:" + frozen["linuxBuildArtifacts"][name], "Combined build artifact digest differs")
    present, wrong_type, null = oracle["common_http"]
    require(execution["http"] == [present, {"input": "{}", **oracle["models"][f"model-{name}"]["missing"]},
                                  wrong_type, null], "Native HTTP observations differ from the frozen oracle")
    provenance = execution["provenance"]
    toolchain = read_json(WINDOWS_DESCRIPTOR if os.name == "nt" else LINUX_DESCRIPTOR)
    pins = receipt["pins"]["orderedInputs"]
    require(provenance["descriptor"] == {"artifact": pins[6]["artifactRef"], "content_digest": pins[6]["content"]}
            and provenance["platform"] == platform.system()
            and provenance["architecture"].lower() in {"x86_64", "amd64", "x64"}
            and bool(provenance["kernel_release"])
            and provenance["node_version"] == toolchain["node"]["version"]
            and provenance["node_digest"] == "sha256:" + toolchain["node"]["sha256"]
            and provenance["typescript_version"] == toolchain["typescript"]["version"]
            and provenance["typescript_digest"] == "sha512:" + toolchain["typescript"]["sha512"]
            and bool(provenance["host_files"]), "Native engine execution toolchain provenance differs")
    if os.name == "nt":
        host = provenance["host_files"]
        require(set(host) == {"compiler.cjs", "http.cjs", "ontograph-s05-supervisor.exe"}
                and host["compiler.cjs"] == "sha256:" + toolchain["compiler_sha256"]
                and host["http.cjs"] == "sha256:" + toolchain["http_sha256"]
                and re.fullmatch(r"sha256:[0-9a-f]{64}", host["ontograph-s05-supervisor.exe"]),
                "Windows contained supervisor or script identities differ")
        require(receipt["pins"]["worker"] == worker_identity(host["ontograph-s05-supervisor.exe"]),
                "Windows worker identity does not bind the compiled supervisor and exact runner sources")
    else:
        host = {path: "sha256:" + value for path, value in toolchain["host"]["files"].items()}
        native_extra = "/usr/lib/x86_64-linux-gnu/libsmartcols.so.1"
        host[native_extra] = file_digest(Path(native_extra))
        require(provenance["host_files"] == host, "Linux sandbox or runtime byte identity differs")
    # Preserve full, target-specific evidence. This projection is suitable for
    # exact independent comparison across native platforms and fresh attempts.
    semantic = {
        "generation": generation,
        "buildArtifacts": compiled,
        "buildArtifactDigest": execution["artifact_digest"],
        "http": execution["http"],
    }
    return body, semantic


def expect_error(product, verb, operation, token, code, *, artifact_digest=None):
    arguments = (operation, artifact_digest) if artifact_digest is not None else (operation,)
    body = {"artifactDigest": artifact_digest} if artifact_digest is not None else {}
    http, api = product.api_operation(verb, operation, token, **body)
    cli = product.cli_operation(verb, *arguments, token=token)
    require(http in {400, 401, 403, 404, 409, 422} and cli == api and api == {
        "contractVersion": CONTRACT, "ok": False, "code": code,
    }, f"{verb} should return identical {code} for both transports: HTTP {http} {api}, CLI {cli}")
    return {"http": http, "body": api}


def check_failure(name, receipt, oracle, app, source_inputs):
    diagnostics = receipt["diagnostics"]
    require(len(diagnostics) == 1 and receipt["terminal"]["artifactDigest"] is None,
            "Rejected operation exposed a candidate artifact or lacked its diagnostic")
    diagnostic = diagnostics[0]
    expected = oracle[name]
    require(diagnostic["code"] == expected["code"], f"Wrong {name} diagnostic code")
    if name == "unsupported":
        model = read_json(FIXTURE / "models/unsupported.json")
        pin = receipt["pins"]["orderedInputs"][1]
        model_link(diagnostic["source"], model, {"artifact": pin["artifactRef"], "content_digest": pin["content"]})
        require(diagnostic["source"]["element"] == expected["property"]
                and diagnostic["mapping"]["entry"] == expected["mapping"]
                and diagnostic["multiplicity"] == expected["multiplicity"]
                and receipt["terminal"]["attempts"][-1]["disposition"] == "unsupportedMapping",
                "Unsupported cardinality lost its exact Property, mapping or attempt disposition")
    else:
        drifted = json.loads(source_inputs["drift"])[GENERATED]
        pin = receipt["pins"]["orderedInputs"][7]
        require(diagnostic["path"] == expected["path"] and diagnostic["symbol"] == expected["symbol"]
                and diagnostic["application_commit"] == app["commit"]
                and diagnostic["expected_digest"] == app["files"][GENERATED]
                and diagnostic["observed_digest"] == digest(drifted.encode())
                and diagnostic["conflicting_input"] == {
                    "artifact": pin["artifactRef"], "content_digest": pin["content"],
                } and receipt["terminal"]["attempts"][-1]["disposition"] == "generatedCodeDrift",
                "Generated drift lost exact conflicting file, admission or attempt disposition")


def await_native_stage(product, process, scratch):
    # Observe entry into the actual native worker before sending competing
    # requests. The public status must still confirm the exact live claim.
    deadline = time.monotonic() + 12
    while time.monotonic() < deadline:
        if process.poll() is not None:
            code, stdout, stderr = product.finish_cli(process)
            raise AssertionError(
                f"Owned CLI exited before native work (exit {code}): {stdout[:400]!r} {stderr[:200]!r}"
            )
        if next(scratch.iterdir(), None) is not None:
            return
        time.sleep(0.01)
    raise AssertionError("Owned CLI submission did not create a native execution stage")


def live_boundary(product, owner, pins, scratch, *, cancel, report):
    operation = secrets.token_hex(16)
    name = "cancel" if cancel else "interrupt"
    bogus = "sha256:" + "0" * 64
    before = inventory(scratch)
    process = product.start_cli(("regeneration", "submit", operation, "required", pins["requestDigest"]), owner)
    try:
        await_native_stage(product, process, scratch)
        report["nativeStageObserved"] = True
        claimed = wait_status(product, owner, operation, "claimed", seconds=12, live_process=process)
        report["claimed"] = claimed
        require(claimed["status"]["value"]["generation"] == 1, "First live attempt has wrong generation")
        if cancel:
            cancel_api = api_result(*product.api_operation("cancel", operation, owner), "cancel")
            report["cancellation"] = cancel_api
            require(cancel_api["status"]["state"] == "terminal"
                    and cancel_api["status"]["value"]["disposition"] == "cancelled",
                    "Cancellation failed to fence the active attempt")
            code, _, _ = product.finish_cli(process)
            require(code == 0, "Cancelled worker did not preserve its accepted CLI submission")
        else:
            # Interrupt the exact process used for submission. The worker's
            # durable claim must be visible and the live process still owned.
            require(process.poll() is None, "Owned CLI process ended before interruption")
            process.kill()
            process.communicate(timeout=10)
            require(process.returncode != 0, "Owned CLI process did not stop abruptly")
            report["interruptedExit"] = process.returncode
        status_code, body = product.api_operation("receipt", operation, owner)
        receipt = api_result(status_code, body, "receipt after " + name)
        submitted = receipt["submission"]
        report["receiptBeforeRecovery"] = body
        report["artifactBeforeRecovery"] = expect_error(
            product, "artifact", operation, owner, "invalid_state", artifact_digest=bogus,
        )
        if cancel:
            require(receipt["terminal"]["attempts"][-1]["disposition"] == "cancelled",
                    "Cancellation lost live attempt disposition")
            report.update(checked_terminal(product, owner, operation, submitted, pins["pins"], "cancelled"))
            require(response_result(product.cli_operation("cancel", operation, token=owner), "cancel replay")
                    == cancel_api, "Cancel replay differed between transports")
            require(inventory(scratch) == before, "Cancelled execution left scratch bytes")
        else:
            require(receipt["terminal"] is None, "Interrupted process published a terminal receipt")
            after_kill = api_result(*product.api_operation("status", operation, owner), "status after process loss")
            require(after_kill["status"]["state"] == "claimed", "Process loss did not retain the fenced claim")
            lease = after_kill["status"]["value"]["leaseUntilMs"]
            remaining_ms = lease - int(time.time() * 1000)
            require(-1000 <= remaining_ms <= 31_000, "Retained claim lease is out of bounds")
            time.sleep(max(0, remaining_ms / 1000) + 0.05)
            # Reconciliation may commit a bounded retry wait before a fresh
            # explicit recovery can claim generation two.
            deadline = time.monotonic() + 10
            while True:
                http, recovered = product.api_operation("recover", operation, owner)
                report.setdefault("recovery", []).append({"http": http, "body": recovered})
                if recovered.get("ok"):
                    require(response_result(recovered, "recover")["status"]["value"]["generation"] == 2,
                            "Explicit recovery did not claim a fresh generation")
                    break
                require(time.monotonic() < deadline and recovered.get("code") in {"busy", "fenced"},
                        f"Explicit recovery failed: {recovered}")
                time.sleep(0.2)
            report.update(checked_terminal(product, owner, operation, submitted, pins["pins"], "succeeded"))
            report["terminalRecoverReplay"] = expect_error(
                product, "recover", operation, owner, "invalid_state",
            )
            attempts = report["receipt"]["result"]["terminal"]["attempts"]
            require([attempt["generation"] for attempt in attempts] == [1, 2]
                    and [attempt["disposition"] for attempt in attempts] == ["expired", "succeeded"],
                    "Recovery did not retain the interrupted expired attempt and successful replacement")
        return operation
    finally:
        if process.poll() is None:
            process.kill()
            process.communicate(timeout=10)


def verify_governed_predecessor(product, workspace, path, witnessed):
    request = path["selector"]
    request_file = product.root / "governed-predecessor-request.json"
    write_json(request_file, request)
    code, out, _ = product.cli("temporal-evidence", workspace, request_file)
    status, api = product.http("POST", "/evidence-to-answer/temporal", {
        "workspace": workspace.name, "request": request,
    })
    require(code == 0 and status == 200 and json.loads(out) == api == witnessed,
            "The installed surfaces did not reopen the exact governed predecessor")
    retained = witnessed["retainedPromotionReceipt"]
    command_key = retained["commandKey"]
    require(re.fullmatch(r"[0-9a-f]{64}", command_key), "Invalid governed command key")
    raw = workspace / "artifacts/candidate-promotions" / command_key / "receipt.json"
    require(read_json(raw) == retained, "Native readback differs from the retained promotion receipt")
    return {
        "commandKey": command_key,
        "receiptDigest": file_digest(raw),
        "packageRef": request["packageRef"],
        "promotionRef": witnessed["current"]["promotionRef"],
        "versionRef": witnessed["current"]["currentVersionRef"],
        "assertionRef": witnessed["assertion"]["id"],
    }


def check_predecessor_refusals(product, owner, config_path, recovered, binding, controls):
    def refuse_submit(request_digest, code, expected_status):
        operation = secrets.token_hex(16)
        status, api = product.api_operation(
            "submit", operation, owner, profile="required", requestDigest=request_digest,
        )
        cli = product.cli_operation("submit", operation, "required", request_digest, token=owner)
        require(status == expected_status and cli == api == {
            "contractVersion": CONTRACT, "ok": False, "code": code,
        }, f"Bound S05 submit expected HTTP {expected_status} and {code}: HTTP {status} {api}, CLI {cli}")
        absent = expect_error(product, "receipt", operation, owner, "denied")
        return {"response": api, "noNewReceipt": absent}

    controls["staleRequestDigest"] = refuse_submit("sha256:" + "0" * 64, "stale", 409)
    original = config_path.read_bytes()
    changed = json.loads(original)
    changed["profiles"]["required"]["predecessor"]["receiptDigest"] = "sha256:" + "0" * 64
    try:
        write_json(config_path, changed)
        controls["substitutedPredecessor"] = refuse_submit(binding, "denied", 404)
        controls["withheldPriorReceipt"] = expect_error(product, "receipt", recovered, owner, "denied")
    finally:
        config_path.write_bytes(original)


def s05_admission_context(path, witnessed, profile_ref):
    artifact = witnessed["artifacts"][0]
    source = next(row for row in witnessed["sources"] if row["id"] == artifact["sourceId"])
    return {
        "actorRef": path["selector"]["actorRef"],
        "questionRef": "question:s05-supporting-tool-inputs",
        "sessionRef": path["selector"]["packageRef"],
        "shownContextRefs": [artifact["id"]],
        "sourceLineageRefs": [{"carrierType": "Artifact", "refId": artifact["id"]},
                              {"carrierType": "Source", "refId": source["id"]}],
        "profileRef": profile_ref,
        "profileDigest": witnessed["profile"]["digest"],
        "cartridgeRef": witnessed["cartridge"]["refId"],
        "cartridgeDigest": witnessed["cartridge"]["digest"],
    }


def run(arguments):
    exact_sha = git("rev-parse", "HEAD")
    require(arguments.commit == exact_sha and not git("status", "--porcelain", "--untracked-files=all"),
            "Expected a clean checkout at the exact qualification commit")
    evidence = arguments.evidence.resolve()
    temporary = ROOT / ".tmp"
    require(evidence.is_relative_to(temporary) and evidence != temporary,
            "Proof evidence must use a fresh path within the checkout's .tmp")
    require(not evidence.exists(), "Proof evidence path already exists")
    evidence.parent.mkdir(parents=True, exist_ok=True)
    private_directory(evidence)
    report = {"schema": "ontograph.installed-ontouml-regeneration.acceptance.v1", "commit": exact_sha,
              "outcome": "failed", "cases": {}}
    credentials = []
    try:
        if arguments.diagnostic_binary is None:
            summary = arguments.archive_summary.resolve(strict=True)
            binary, report["archive"] = archive_identity(summary, exact_sha)
        else:
            binary = arguments.diagnostic_binary.resolve(strict=True)
            require(os.name == "nt" and platform.machine().lower() in {"amd64", "x86_64"}
                    and binary.name == "ontograph.exe" and binary.is_relative_to(temporary),
                    "Expected a checkout-owned native Windows x64 diagnostic executable")
            report["mode"] = ("native-windows-debug-acceptance" if arguments.debug_full
                              else "native-windows-debug-provisioning")
            report["debugBinaryDigest"] = file_digest(binary)
        frozen = read_json(PINS)
        oracle = read_json(FIXTURE / "oracle.json")
        app = read_json(FIXTURE / "application-base.json")
        descriptor = WINDOWS_DESCRIPTOR if os.name == "nt" else LINUX_DESCRIPTOR
        report["oracle"] = {"http": file_digest(FIXTURE / "oracle.json"), "bytes": file_digest(PINS)}
        report["descriptor"] = file_digest(descriptor)
        for relative, expected in frozen["inputs"].items():
            require(file_digest(SHARED / relative) == "sha256:" + expected,
                    f"Frozen qualification input differs: {relative}")
        root = evidence.parent / (evidence.name + "-private")
        private_directory(root)
        host, scratch, tools, workspace = [root / path for path in ("host", "scratch", "tools", "workspace")]
        governed_path = None
        if arguments.governed_workspace is not None:
            workspace = arguments.governed_workspace.resolve(strict=True)
            require(workspace.name in {"cli-workspace", "api-workspace"},
                    "Use a designated promoted workspace from the governed M3 run")
            prior = read_json(arguments.governed_receipt)
            require(prior["outcome"] == "pass" and prior["candidate"]["sourceCommit"] == exact_sha
                    and prior["candidate"]["binarySha256"] == report["archive"]["binaryDigest"]
                    and prior["candidate"]["archiveSha256"] == report["archive"]["archiveDigest"],
                    "The governed run and installed S05 do not bind the same passing candidate")
            governed_run = prior["runs"][workspace.name.removesuffix("-workspace")]
            governed_path = governed_run["path"]
            discovery_profile = governed_run["operations"]["discover"]["body"]["answerProfileRef"]
            require(isinstance(discovery_profile, str) and ":" in discovery_profile
                    and "/" not in discovery_profile and "\\" not in discovery_profile,
                    "The governed discovery did not return a namespaced admission profile")
            witnessed = governed_path["governed"]
            require(witnessed["status"] == "known", "The governed predecessor remains unknown")
            report["inputGovernedReceiptDigest"] = file_digest(arguments.governed_receipt)
        for directory in (host, scratch, tools):
            private_directory(directory)
        if arguments.packaged_tools:
            archive = Path(read_json(summary)["archive"]["path"])
            report["packagedTools"] = verify_packaged_linux_tools(binary, archive, descriptor)
            node, typescript = None, None
        else:
            node, typescript = provision_tools(arguments.node, arguments.typescript_archive, tools, descriptor)
        source_inputs = proof_sources(descriptor, arguments.authored_checkout)
        owner, foreign = secrets.token_hex(32), secrets.token_hex(32)
        credentials = [owner.encode(), foreign.encode()]
        with InstalledProduct(binary, root, host, workspace.parent) as product:
            predecessor = None
            admission_context = None
            if governed_path is None:
                code, stdout, stderr = product.cli("init", str(workspace), str(CANONICAL_FIXTURE))
                require(code == 0, f"Installed workspace init failed: {stdout[:200]!r} {stderr[:200]!r}")
            else:
                predecessor = verify_governed_predecessor(product, workspace, governed_path, witnessed)
                admission_context = s05_admission_context(governed_path, witnessed, discovery_profile)
            admissions = provision_inputs(product, workspace, source_inputs, admission_context)
            if predecessor is not None:
                require(verify_governed_predecessor(product, workspace, governed_path, witnessed) == predecessor,
                        "S05 source admissions changed the governed predecessor")
                report["predecessor"] = predecessor
            observations = report["capabilityObservations"] = {
                "beforeHostConfig": ownership_markers(host, workspace),
            }
            if arguments.diagnostic_binary is not None:
                observations["anonymousBeforeHostConfig"] = {}
                observe_capabilities(product, None, observations["anonymousBeforeHostConfig"])
            profiles = configure_host(host, workspace, scratch, node, typescript, admissions, owner, foreign,
                                      predecessor,
                                      admission_context["actorRef"] if admission_context is not None else None)
            if arguments.diagnostic_binary is not None:
                windows_acl = report["windowsAclComparison"] = {}
                compare_windows_host_acl(product, host, windows_acl)
            report["discovery"] = check_discovery(
                product, owner, profiles, app, descriptor, host / "host.json", workspace, observations,
            )
            if arguments.diagnostic_binary is not None and not arguments.debug_full:
                report["outcome"] = "passed"
                return
            discovered = report["discovery"]["profiles"]
            watches = {
                "workspace": workspace, "source": FIXTURE, "handwritten": FIXTURE / "app", "scratch": scratch,
            }
            if arguments.diagnostic_binary is None:
                watches["archiveExtraction"] = binary.parent
            before = {label: inventory(path) for label, path in watches.items()}
            authority = report["cases"]["authority"] = {}
            unknown = secrets.token_hex(16)
            authority["foreignMissingReceipt"] = expect_error(product, "receipt", unknown, foreign, "denied")
            semantic_results = {}
            for name in ("base", "required", "unsupported", "drift"):
                case = report["cases"][name] = {}
                pins = discovered[name]
                operation = secrets.token_hex(16)
                submitted = submit_replay(product, owner, operation, name, pins["requestDigest"],
                                          api_first=name in {"required", "drift"}, report=case)
                case["submission"] = submitted
                positive = name in {"base", "required"}
                case.update(checked_terminal(product, owner, operation, submitted, pins["pins"],
                                             "succeeded" if positive else "failed"))
                receipt = case["receipt"]["result"]
                require(receipt["terminal"]["attempts"][-1]["generation"] == 1,
                        f"{name} unexpectedly retried its initial submission")
                bogus = "sha256:" + "0" * 64
                if positive:
                    case["artifact"], semantic_results[name] = artifact_oracle(
                        product, owner, operation, receipt, name, app, frozen, oracle,
                    )
                    case["wrongDigest"] = expect_error(
                        product, "artifact", operation, owner, "artifact_mismatch", artifact_digest=bogus,
                    )
                    if name == "base":
                        exact = receipt["terminal"]["artifactDigest"]
                        authority["foreignExistingReceipt"] = expect_error(
                            product, "receipt", operation, foreign, "denied",
                        )
                        require(authority["foreignMissingReceipt"] == authority["foreignExistingReceipt"],
                                "A foreign caller can distinguish existing and missing receipt IDs")
                        authority["foreignArtifact"] = expect_error(
                            product, "artifact", operation, foreign, "denied", artifact_digest=exact,
                        )
                        authority["anonymousArtifact"] = expect_error(
                            product, "artifact", operation, None, "denied", artifact_digest=exact,
                        )
                        response = product.api_operation(
                            "submit", operation, owner, profile=name, requestDigest=bogus,
                        )
                        replay = product.cli_operation("submit", operation, name, bogus, token=owner)
                        require(response[0] == 409 and response[1] == replay and replay.get("code") == "conflict",
                                "Same-ID changed request did not conflict in both transports")
                        authority["changedReplay"] = replay
                else:
                    check_failure(name, receipt, oracle, app, source_inputs)
                    case["noArtifact"] = expect_error(
                        product, "artifact", operation, owner, "invalid_state", artifact_digest=bogus,
                    )
            cancelled = report["cases"]["cancel"] = {}
            live_boundary(product, owner, discovered["required"], scratch, cancel=True, report=cancelled)
            interrupted = report["cases"]["interrupt"] = {}
            operation = live_boundary(
                product, owner, discovered["required"], scratch, cancel=False, report=interrupted,
            )
            interrupted["artifact"], repeated = artifact_oracle(
                product, owner, operation, interrupted["receipt"]["result"],
                "required", app, frozen, oracle,
            )
            require(repeated == semantic_results["required"], "Recovered generation differs from uninterrupted work")
            if predecessor is not None:
                require(verify_governed_predecessor(product, workspace, governed_path, witnessed) == predecessor,
                        "Regeneration changed the exact governed predecessor")
                report["predecessorReopenedAfterRecovery"] = True
                controls = report["predecessorControls"] = {}
                check_predecessor_refusals(
                    product, owner, host / "host.json", operation,
                    discovered["required"]["requestDigest"], controls,
                )
                status, exact = product.api_operation("receipt", operation, owner)
                require(status == 200 and exact == interrupted["receipt"],
                        "Restored exact authority did not reopen the original linked receipt")


            if arguments.debug_full:
                control = report["fastPollControl"] = {}
                pins = discovered["required"]
                operation = secrets.token_hex(16)
                submitted = submit_replay(
                    product, owner, operation, "required", pins["requestDigest"],
                    api_first=True, report=control, interval=LIVE_POLL_SECONDS,
                )
                control.update(checked_terminal(product, owner, operation, submitted, pins["pins"], "succeeded"))
                control["artifact"], fast = artifact_oracle(
                    product, owner, operation, control["receipt"]["result"], "required", app, frozen, oracle,
                )
                require(fast == semantic_results["required"], "Fast status polling changed required semantic evidence")
            after = {label: inventory(path) for label, path in watches.items()}
            report["inventories"] = {
                label: {"before": digest(compact(tree)), "after": digest(compact(after[label])),
                        "preserved": tree == after[label], "entries": len(tree)}
                for label, tree in before.items()
            }
            require(all(report["inventories"][label]["preserved"] for label in watches if label != "scratch"),
                    "Installed regeneration changed the workspace, fixture or extracted archive")
            if arguments.diagnostic_binary is not None:
                observed_binary = file_digest(binary)
                report["inventories"]["debugExecutable"] = {
                    "before": report["debugBinaryDigest"], "after": observed_binary,
                    "preserved": observed_binary == report["debugBinaryDigest"],
                }
                require(report["inventories"]["debugExecutable"]["preserved"],
                        "Native supplemental proof changed its debug executable")
            # Recovery reconciles custody and uses new staging. The exact
            # abrupt owner-process exit can leave an isolated prior stage.
            if before["scratch"] != after["scratch"]:
                report["scratchDisposition"] = {
                    "state": "retained-private",
                    "owner": "acceptance host operator",
                    "roots": sorted({Path(entry).parts[0] for entry in after["scratch"]}),
                    "reason": "Abrupt process exit left staged files in the private proof root",
                }
            write_json(evidence / "semantic.json", semantic_results)
        require(not git("status", "--porcelain", "--untracked-files=all"), "Proof changed tracked product inputs")
        report["outcome"] = "passed"
    except Exception as error:
        report["failure"] = str(error)
        raise
    finally:
        encoded = compact(report) + b"\n"
        for credential in credentials:
            if credential in encoded:
                encoded = encoded.replace(credential, b"[REDACTED]")
        (evidence / "acceptance.json").write_bytes(encoded)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--archive-summary", type=Path)
    mode.add_argument("--diagnostic-binary", type=Path)
    parser.add_argument("--debug-full", action="store_true")
    parser.add_argument("--commit", required=True)
    parser.add_argument("--authored-checkout", type=Path)
    parser.add_argument("--node", type=Path)
    parser.add_argument("--typescript-archive", type=Path)
    parser.add_argument("--packaged-tools", action="store_true")
    parser.add_argument("--evidence", type=Path, required=True)
    parser.add_argument("--governed-receipt", type=Path)
    parser.add_argument("--governed-workspace", type=Path)
    arguments = parser.parse_args()
    if (arguments.governed_receipt is None) != (arguments.governed_workspace is None):
        parser.error("supply both --governed-receipt and --governed-workspace for the composed proof")
    if arguments.governed_receipt is not None and not arguments.packaged_tools:
        parser.error("the composed proof requires the exact packaged Linux tools")
    if arguments.debug_full and arguments.diagnostic_binary is None:
        parser.error("--debug-full requires --diagnostic-binary")
    if arguments.packaged_tools:
        if platform.system() != "Linux" or arguments.archive_summary is None:
            parser.error("--packaged-tools requires a Linux release archive")
        if arguments.node is not None or arguments.typescript_archive is not None:
            parser.error("--packaged-tools uses the installed Node and TypeScript files")
    elif arguments.node is None or arguments.typescript_archive is None:
        parser.error("supply --packaged-tools or both --node and --typescript-archive")
    run(arguments)


if __name__ == "__main__":
    main()
