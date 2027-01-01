#!/usr/bin/env python3
"""Check exact GA-7 rights evidence and deny new distribution without a disposition."""

import argparse
from datetime import datetime
import importlib.util
import json
from pathlib import Path
import re
import subprocess
import sys
from zoneinfo import ZoneInfo


ROOT = Path(__file__).resolve().parents[1]
M2 = ROOT / "docs/acceptance/m2/sources"
LOCK = "e799b8d0429a8fdb24c7d8a152832fa944961366"
LOCK_PATH = "fixtures/ga-1-linux/pins-optimized.json"
SIGNER = "13B3DAA251ACC4515D2FD2814AB36884B8575217"
GUFO = "f4122544133544eb4c6c467ba316302ab20b754a"
SCHEMA = "7a0fe7ef7d4caea8d62f2782fb3681261a75f452"
ARTICLE = "arxiv:2603.20948v1"
ARTICLE_EVIDENCE = "https://arxiv.org/abs/2603.20948v1"
DEFAULT = "default taken, pending owner confirmation"
HISTORICAL_APPROVAL = (
    "https://github.com/governance-foundation/ontograph/issues/1962"
    "#issuecomment-5435480002"
)

spec = importlib.util.spec_from_file_location("m2_source_check", M2 / "check-ga-source-dispositions.py")
m2 = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m2)


def serialized(data):
    return json.dumps(data, indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def check_lock(binary):
    signature = subprocess.run(
        ["git", "-C", str(ROOT), "verify-commit", "--raw", LOCK],
        check=True, capture_output=True, text=True,
    ).stderr
    m2.check(f"[GNUPG:] VALIDSIG {SIGNER} " in signature, "Unexpected Linux release lock signer")
    native = json.loads(m2.git(ROOT, "show", f"{LOCK}:{LOCK_PATH}"))["linuxArchive"]
    m2.check("sha256:" + m2.sha(binary.read_bytes()) == native["binarySha256"],
             "Installed binary differs from the signed Linux release lock")
    return {"lockCommit": LOCK, **native}


def anchored_source(identity, repo, commit, path, license_id, anchor_path, marker, upstream_url):
    anchor = m2.git(repo, "show", f"{commit}:{anchor_path}")
    m2.check(marker in anchor, f"Unexpected licence evidence for {identity}")
    body = m2.git(repo, "show", f"{commit}:{path}")
    return {
        "sourceRef": identity,
        "revision": commit,
        "path": path,
        "sha256": m2.sha(body),
        "licence": license_id,
        "licenceEvidence": {"path": anchor_path, "sha256": m2.sha(anchor), "url": upstream_url},
        "distribution": "verification-input-reference-only",
    }


def package_and_source_rows(observation, args, source_commit):
    historical = json.loads((M2 / "ga-source-disposition-receipt.json").read_bytes())
    templates, matched_files = m2.check_templates(args.template_archive, observation, ROOT)
    m2.check(matched_files == historical["publishedTemplateFilesMatched"],
             "Tracked template file count differs")
    m2.check(m2.sha(args.template_archive.read_bytes()) == historical["publishedTemplateArchiveSha256"],
             "Template archive digest differs from released bytes")
    current = m2.git(ROOT, "ls-tree", source_commit, "cartridges").split()[2]
    frozen = m2.git(ROOT, "ls-tree", historical["sourcePins"]["productBaseline"], "cartridges").split()[2]
    m2.check(current == frozen, "Current GA cartridge tree differs from the audited package source")

    catalog_rows = m2.check_catalogue(observation, templates, args.research)
    catalogue_pin = observation["sourcePins"]["catalog"]
    catalog_root = f"catalog:OntoUML/ontouml-models@{catalogue_pin[:8]}/"
    docs_prefix = f"https://github.com/OntoUML/ontouml-models/tree/{catalogue_pin}/"
    catalog_by_path = {row["sourcePath"]: row for row in observation["catalogSourceObservations"]}
    sources = {}
    for row in catalog_rows:
        path = row["sourcePath"]
        key = catalog_root + path
        recorded = catalog_by_path[path]
        for artifact in recorded["artifacts"]:
            data = m2.git(args.catalogue, "show", f"{catalogue_pin}:{artifact['path']}")
            m2.check(m2.sha(data) == artifact["sha256"] and len(data) == artifact["bytes"],
                     f"Catalogue byte mismatch: {artifact['path']}")
        sources[key] = {
            "sourceRef": key, "revision": catalogue_pin, "licence": "CC-BY-4.0",
            "licenceEvidence": recorded["licenseObservations"],
            "licenceEvidenceUrl": docs_prefix + path,
            "verifiedDistributions": row["exactResearchDistributions"],
            "distribution": "reference-only",
        }
    catalogue_license = anchored_source(
        "catalogue-structure", args.catalogue, catalogue_pin, "LICENSE", "CC-BY-SA-4.0",
        "LICENSE", b"Attribution-ShareAlike 4.0", docs_prefix + "LICENSE",
    )
    catalogue_license["scope"] = "catalogue structure only"
    sources["catalogue-structure"] = catalogue_license
    sources[ARTICLE] = {
        "sourceRef": ARTICLE, "licence": "CC-BY-4.0", "licenceEvidenceUrl": ARTICLE_EVIDENCE,
        "licenceUrl": "https://creativecommons.org/licenses/by/4.0/", "distribution": "reference-only",
    }
    sources["gUFO"] = anchored_source(
        "gUFO", args.gufo, GUFO, "gufo.ttl", "CC-BY-4.0",
        "LICENSE", b"Attribution 4.0 International",
        f"https://github.com/nemo-ufes/gufo/blob/{GUFO}/LICENSE",
    )
    shapes_path = "examples/common/gufoshapes.ttl"
    sources["gufoshapes"] = anchored_source(
        "gufoshapes", args.gufo, GUFO, shapes_path, "CC-BY-4.0",
        shapes_path, b"License: CC BY 4.0",
        f"https://github.com/nemo-ufes/gufo/blob/{GUFO}/{shapes_path}",
    )

    packages = []
    package_sources = {row["manifestPath"]: row["sourceRefs"] for row in observation["gaTemplateManifests"]}
    for package in templates:
        path = package["manifestPath"]
        package_ref = f"product:{path.rpartition('/')[0]}/README.md"
        sources[package_ref] = {
            "sourceRef": package_ref, "revision": historical["sourcePins"]["productBaseline"],
            "licence": package["declaredLicense"], "licenceEvidence": path,
            "noticeSha256": package["noticeSha256"], "distribution": "ga-package-owner-disposition-pending",
        }
        references = []
        for ref in package_sources[path]:
            key = package_ref if ref == "readme:README.md" else ref
            references.append(key)
            if key not in sources:
                source = {
                    "sourceRef": key, "licence": None, "distribution": "reference-only",
                    "reason": "No exact source-licence declaration was verified in the retained source record",
                }
                if ref.startswith("research:ontograph-research/"):
                    research_path = ref.removeprefix("research:ontograph-research/").split("#", 1)[0]
                    revision = observation["sourcePins"]["research"]
                    source.update(revision=revision, sha256=m2.sha(m2.git(args.research, "show", f"{revision}:{research_path}")))
                sources[key] = source
        packages.append({
            **package,
            "packageSources": references,
            "licence": package["declaredLicense"],
            "gaDistribution": "blocked-owner-decision-absent",
            "gaOwnerDecision": None,
        })

    canon = m2.check_canon(ROOT, args.research, source_commit, args.canon_package)
    canon_envelope = json.loads(args.canon_package.read_bytes())["manifest"]
    m2.check(not canon_envelope.get("license") and not canon_envelope.get("licence"),
             "Canon licence changed; record a new documentary disposition")
    schema_path = "src/ontouml-schema.yaml"
    sources["AUTH-SRC-190"] = anchored_source(
        "AUTH-SRC-190", args.schema, SCHEMA, schema_path, "Apache-2.0",
        "LICENSE", b"Version 2.0, January 2004",
        f"https://github.com/OntoUML/ontouml-schema/blob/{SCHEMA}/LICENSE",
    )
    m2.check(sources["AUTH-SRC-190"]["sha256"] ==
             "f24705c3a39e5bd4576b8fd0f0b9447ce9f54320444d7b59973add2b8caaec0e",
             "OntoUML exchange schema differs from the authority pin")
    sources["AUTH-SRC-004"] = {**sources[ARTICLE], "sourceRef": "AUTH-SRC-004"}
    sources["AUTH-SRC-080"] = {
        "sourceRef": "AUTH-SRC-080", "licence": None, "distribution": "reference-only",
        "reason": "The retained authority entry does not establish publisher licence terms",
    }
    for identity in canon["sourceIdentityRecords"]:
        sources[identity["authority_source_id"]].update(identity)
    packages.append({
        **canon,
        "packageSources": canon["sourceDigests"]["sourceAuthorityRefs"],
        "licence": None,
        "gaDistribution": "blocked-standalone-licence-unknown",
        "gaOwnerDecision": None,
        "historicalDistributionDecision": HISTORICAL_APPROVAL,
        "historicalDistributionScope": "0.4.0 Developer Preview official canon",
    })
    return packages, sources, matched_files, sum(row["exactResearchDistributions"] for row in catalog_rows)


def refusal(package):
    if not package["licence"]:
        return "licence unknown"
    if not package["gaOwnerDecision"]:
        return "recorded owner decision for this exact distribution absent"
    if package["gaDistribution"] != "approved":
        return "distribution scope excludes this package"
    return None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for flag in ("template-archive", "canon-package", "binary", "research", "catalogue", "gufo", "schema"):
        parser.add_argument("--" + flag, type=Path, required=True)
    parser.add_argument("--require-ga-release", action="store_true", help="Exit nonzero if any exact GA package is blocked")
    parser.add_argument("--require-source-body", metavar="SOURCE_REF",
                        help="Exit nonzero unless this exact source body is authorised for GA redistribution")
    args = parser.parse_args()

    native = check_lock(args.binary)
    source_commit = m2.git(ROOT, "rev-parse", "HEAD").decode().strip()
    m2.check(Path(__file__).read_bytes() == m2.git(ROOT, "show", f"{source_commit}:scripts/{Path(__file__).name}"),
             "Rights checker differs from its committed source")
    m2.check((M2 / "check-ga-source-dispositions.py").read_bytes() == m2.git(
        ROOT, "show", f"{source_commit}:docs/acceptance/m2/sources/check-ga-source-dispositions.py"),
        "M2 verification helper differs from its committed source")
    m2.check(re.fullmatch(r"[0-9a-f]{40}", source_commit), "Expected an exact source commit")
    observation_bytes = (M2 / "receipt.json").read_bytes()
    observation = json.loads(observation_bytes)
    m2.check(observation_bytes == m2.git(ROOT, "show", f"{source_commit}:docs/acceptance/m2/sources/receipt.json"),
             "Retained M2 source observation differs from its committed source")
    packages, sources, files, distributions = package_and_source_rows(observation, args, source_commit)
    denials = {row["cartridgeId"]: refusal(row) for row in packages}
    source_denial = None
    if args.require_source_body is not None:
        source = sources.get(args.require_source_body)
        if not source or not source["licence"]:
            source_denial = "licence unknown"
        elif source["distribution"] != "ga-source-body-approved":
            source_denial = "scope is reference-only"

    print(serialized({
        "contract": "ontograph.ga-7.source-rights.v1",
        "auditedAt": datetime.now(ZoneInfo("Australia/Melbourne")).isoformat(timespec="seconds"),
        "sourceCommit": source_commit,
        "native": native,
        "checkScriptSha256": m2.sha(Path(__file__).read_bytes()),
        "sourceObservationSha256": m2.sha(observation_bytes),
        "verifiedTemplateFiles": files,
        "verifiedCatalogDistributions": distributions,
        "catalogueSnapshot": {
            "sourcePins": observation["sourcePins"],
            "frozenInventory": observation["frozenInventory"],
            "catalogChanges": observation["catalogChanges"],
            "currentModelCount": observation["currentModelCount"],
        },
        "default": DEFAULT,
        "fallback": "reference-only; leave exact package bodies in existing custody",
        "packages": sorted(packages, key=lambda row: row["cartridgeId"]),
        "sources": [sources[key] for key in sorted(sources)],
        "gaReleaseRefusals": denials,
        "requestedSourceBody": args.require_source_body,
        "requestedSourceBodyRefusal": source_denial,
    }), end="")
    if (args.require_ga_release and any(denials.values())) or source_denial:
        return 3
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (ValueError, KeyError, OSError, subprocess.CalledProcessError) as error:
        print(error, file=sys.stderr)
        raise SystemExit(2) from error
