#!/usr/bin/env python3
"""Run governed M3 source-to-promotion against the unchanged Linux oracle."""
import argparse
import base64
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import subprocess
from urllib.parse import quote
from zoneinfo import ZoneInfo

from check_ga_1_input_freeze import git_blob, require, sha256
from check_m2_cartridge_lifecycle import CANON_BUILD, install_archive
from check_m2_cross_cartridge_query import serve
from check_m3_ga_1_journey import (
    INSTANCES, MODEL, SCHEMA, json_file, retained_frozen_paths, run_api, run_cli,
)

FIXTURE = "67717d8113065eae231ac532a039a89005a2e121"
ORIGINAL = "fixtures/ga-1-linux/pins.json"
SCHEMA_VERSION = "ontograph.canonical.thin-slice.v0.1"
REGISTER = "sources/register-note.md"
CHALLENGE = "sources/challenge.md"
ANSWER = "sources/confirmed-answer.md"
MODE = "temporal-source-clarification"
BOOTSTRAP_GAP = "gap:declared-temporal-local-authority"


def bare(data):
    return sha256(data).removeprefix("sha256:")


def promotion_state(workspace):
    retained = workspace / "artifacts/candidate-promotions"
    return {"canonicalSha256": sha256((workspace / "data/canonical.json").read_bytes()),
            "retainedFiles": {path.relative_to(retained).as_posix(): sha256(path.read_bytes())
                              for path in sorted(retained.rglob("*")) if path.is_file()}}


def grants(journey, captured_at, validation_schema):
    """Declare scoped local test actors and policy through installed operations."""
    actors, package = journey["actors"], journey["packageRef"]
    operator = actors["operator"]
    suffix = package.partition(":")[2]
    base = f"version:{suffix}:genesis"
    validation_rule = f"rule:{suffix}:required-check"
    kinds = ["Proposal", "Assertion", "Evidence", "Actor", "Source", "Artifact",
             "Rule", "PolicyBinding", "ChangeSet", "Review", "Decision", "ValidationResult",
             "Promotion", "Version", "DerivationEvent", "ProvenanceGap", "SemanticGap"]

    def obj(ref, kind, lifecycle, **fields):
        return {"id": ref, "objectType": kind, "schemaVersion": SCHEMA_VERSION,
                "createdBy": operator, "createdAt": captured_at, "scopeRefs": [package],
                "provenanceRefs": [{"carrierType": "ProvenanceGap", "ref": BOOTSTRAP_GAP}],
                "lifecycle": lifecycle, **fields}

    yield "provenanceGaps", {"id": BOOTSTRAP_GAP, "objectType": "ProvenanceGap",
        "schemaVersion": SCHEMA_VERSION, "gapKind": "self-declared-local-policy",
        "reason": "Explicit synthetic workspace roles do not establish organizational authority.",
        "declaredAt": captured_at, "declaredBy": operator}
    yield "packages", obj(package, "Package", {"identity": "active"}, label="Temporal source-to-promotion scope")
    for role in ("operator", "reviewer", "decider", "promoter"):
        yield "actors", obj(actors[role], "Actor", {"identity": "active"},
                            actorKind="Person", displayName=f"Declared local {role}")
    yield "versions", obj(base, "Version", {"identity": "active"},
                          packageRef=package, versionLabel="genesis", includedObjectRefs=[package, base])
    for role, operation in (("operator", "propose"), ("reviewer", "review"),
                            ("decider", "decide"), ("promoter", "promote")):
        rule = f"rule:{suffix}:{operation}"
        yield "rules", obj(rule, "Rule", {"rule": "binding"}, ruleKind="permission",
                           label=f"Local {operation} permission", description="Explicit synthetic workspace policy",
                           normativeForce="permission", governedObjectTypes=kinds, groundingRefs=[BOOTSTRAP_GAP],
                           candidateGovernance={"operations": [operation]})
        yield "policyBindings", obj(f"binding:{suffix}:{operation}", "PolicyBinding", {"policyBinding": "active"},
                                    boundObjectRef=rule, targetScopeRefs=[package], subjectScopeRefs=[actors[role]],
                                    enforcementMode="blocking", authorityBasisRefs=[operator],
                                    groundingRefs=[BOOTSTRAP_GAP])
    yield "rules", obj(validation_rule, "Rule", {"rule": "binding"}, ruleKind="validation-requirement",
                       label="Exact candidate validation", description="Require live replay of validated candidate",
                       normativeForce="requirement", governedObjectTypes=kinds, groundingRefs=[BOOTSTRAP_GAP],
                       candidateValidationCheck={"contractVersion": "ontograph.candidate-change-set-validation.v1",
                                                 "canonicalSchemaDigest": validation_schema})
    yield "policyBindings", obj(f"binding:{suffix}:required-check", "PolicyBinding", {"policyBinding": "active"},
                                boundObjectRef=validation_rule, targetScopeRefs=[package],
                                subjectScopeRefs=[actors["promoter"]], enforcementMode="blocking",
                                authorityBasisRefs=[operator], groundingRefs=[BOOTSTRAP_GAP])


def qualified_time(journey, sources, cli, api, runtime):
    result = {}
    scope = journey["scope"]
    people = {scope["personRef"], scope["organisationRef"]}
    relators = json.loads(sources[INSTANCES])["relators"]
    for moment in ("earlier", "later"):
        rows = []
        for index, relator in enumerate(relators):
            if not people <= {item for row in relator["mediations"] for item in row["participantRefs"]}:
                continue
            path = f"time-{moment}-{index}.json"
            request = {**relator["interval"], "at": scope[moment]}
            (runtime / path).write_bytes(json.dumps(request, separators=(",", ":")).encode())
            left = cli("ontouml-qualified-time", path)
            right = api("POST", "/ontouml/qualified-time/evaluate", request)
            rows.append({"sourceRef": relator["id"], "sourcePath": INSTANCES, "sourcePointer": f"/relators/{index}",
                         "sourceDigest": sha256(sources[INSTANCES]), "cli": left, "api": right,
                         "match": left["exit"] == 0 and right["http"] == 200 and left["body"] == right["body"]["report"]})
        result[moment] = rows
    return result


class Surface:
    def __init__(self, name, runtime, cli, api):
        self.name, self.runtime, self.cli, self.api = name, runtime, cli, api
        self.workspace = f"{name}-workspace"
        self.operations = {}

    def invoke(self, name, cli_args, route, api_body, *, accepted=True):
        result = (self.cli(*cli_args) if self.name == "cli" else self.api("POST", route, api_body))
        self.operations[name] = result
        good = (result["exit"] == 0 if self.name == "cli" else 200 <= result["http"] < 300)
        if good != accepted:
            raise ValueError(f"{self.name} {name}: observed unexpected result status")
        return result["body"]

    def temporal(self, name, request, *, accepted=True):
        path = f"{self.name}-{name}.json"
        json_file(self.runtime / path, request)
        return self.invoke(name, ("temporal-evidence", self.workspace, path), "/evidence-to-answer/temporal",
                           {"workspace": self.workspace, "request": request}, accepted=accepted)

    def govern(self, name, action, request, *, accepted=True):
        path = f"{self.name}-{name}.json"
        json_file(self.runtime / path, request)
        api_route, wrapped = {
            "proposal": ("/candidate-proposals", "proposal"),
            "review-subject": ("/candidate-reviews/subject", None),
            "review": ("/candidate-reviews", None),
            "decision": ("/candidate-decisions", None),
            "promote": ("/candidate-promotions", "promotion"),
        }[action]
        content = {wrapped: request} if wrapped else request
        return self.invoke(name, ("candidate-governance", action, self.workspace, path), api_route,
                           {"workspace": self.workspace, **content}, accepted=accepted)

    def load_source(self, name, bundle, expected_bytes, actor_ref, binding_ref):
        canonical = self.runtime / self.workspace / "data/canonical.json"
        receipt = self.temporal(bundle["bundleId"],{
            "operation":"admit-sources","bundle":bundle,
            "expectedCanonicalDataSha256":bare(canonical.read_bytes()),
            "actorRef":actor_ref,"authorityBindingRef":binding_ref,
            "idempotencyKey":f"source-{bundle['bundleId']}",
        })
        report = receipt["payload"]["report"]
        retained = retained_frozen_paths(self.runtime, self.workspace, report, {sha256(expected_bytes): name})
        require(set(retained), {name}, f"{self.name} exact source custody")
        require(len(report["candidateReceiptRefs"]), 1, "unique source receipt")
        return {"sourceRef": report["sourceRef"], "receiptRef": report["candidateReceiptRefs"][0],
                **retained[name]}


def run_path(surface, journey, sources, captured_at, packages, validation_schema):
    scope, package, actors = journey["scope"], journey["packageRef"], journey["actors"]
    suffix = package.partition(":")[2]
    base_ref = f"version:{suffix}:genesis"
    target = scope["targetAppointmentRef"]
    predicate = scope["targetClaim"]["predicate"]
    surface.invoke("open", ("init", surface.workspace), "/workspace/open",
                   {"workspace": surface.workspace, "initializeMissing": True})
    controls = {}
    for collection, record in grants(journey, captured_at, validation_schema):
        controls.setdefault(collection, []).append(record)
    require(surface.temporal("bootstrap", {"operation":"bootstrap","controls":controls})["status"],
            "ready", "declared fresh workspace controls")
    operator = actors["operator"]
    documents = {}
    for index, name in enumerate((REGISTER, MODEL, INSTANCES, CHALLENGE)):
        media = "application/json" if name.endswith(".json") else "text/markdown"
        ref = f"temporal-{index}"
        bundle = {"bundleId":ref,"label":name,"sourceKind":"FrozenTemporalSource",
                  "packageRef":package,"importedBy":operator,"importedAt":captured_at,
                  "artifacts":[{"artifactId":ref,"artifactKind":"FrozenSourceArtifact",
                  "mediaType":media,"inlineText":sources[name].decode(),"expectedSha256Digest":sha256(sources[name])}]}
        documents[name] = surface.load_source(name,bundle,sources[name],operator,f"binding:{suffix}:propose")

    manifest, profile = packages
    scope_path = str(surface.runtime / surface.workspace)
    require((surface.runtime / surface.workspace / "ontograph-workspace.json").exists(), True, "opened workspace manifest")
    registry = "temporal-cli-registry.json"
    if surface.name == "cli":
        installed = surface.cli("cartridge", "install", "temporal-canon.json", "--registry", registry)
        surface.operations["install-canon"] = installed
        require(installed["exit"], 0, "CLI exact canon install")
    exact = f"{manifest['cartridgeId']}@{manifest['version']}#{manifest['contentDigest']}"
    activation = surface.invoke("activation",
        ("cartridge", "activate", exact, "--workspace", scope_path, "--work-mode", MODE,
         "--registry", registry, "--reason", "Frozen M3 temporal comparison"),
        f"/workspaces/{quote(scope_path,safe='')}/cartridge-activations?workMode={MODE}&reason=M3-temporal",
        json.loads((surface.runtime / "temporal-canon.json").read_bytes()))
    require(activation["report"]["status"], "activated", "exact scoped canon activation")
    model_path = "temporal-frozen-model.json"
    (surface.runtime / model_path).write_bytes(sources[MODEL])
    imported = surface.invoke("model-import",
        ("ontouml-import", surface.workspace, model_path, "--serialization-profile", "ontouml-schema@1.0.2",
         "--source-artifact", documents[MODEL]["artifactRef"]),
        "/imports/ontouml", {"workspace":surface.workspace,"modelPath":model_path,
                              "serializationProfileRef":"ontouml-schema@1.0.2",
                              "sourceArtifactRef":documents[MODEL]["artifactRef"]})
    import_report = imported["import"] if surface.name == "api" else imported
    require(import_report["sourceModelIdentity"]["serializationSchemaDigest"],
            sha256(sources[SCHEMA]), "frozen schema digest")

    relators = json.loads(sources[INSTANCES])["relators"]
    index, = (index for index, relator in enumerate(relators) if relator["id"] == target)
    challenge = sources[CHALLENGE].decode().splitlines()
    challenge_line, = [i for i, line in enumerate(challenge, 1) if target in line]
    clarification = sources[ANSWER].decode().splitlines()
    answer_line, = [i for i, line in enumerate(clarification, 1) if target in line]
    alternate = re.search(r"was the end of (.+?), not the end", clarification[answer_line - 1]).group(1)
    context = {"packageRef": package,"subjectRef": target, "predicate": predicate,
               "participantRefs": [scope["personRef"], scope["organisationRef"]],
               "intervalReceiptRef": documents[INSTANCES]["receiptRef"], "intervalPointer": f"/relators/{index}",
               "challengeReceiptRef": documents[CHALLENGE]["receiptRef"], "challengeLine": challenge_line,
               "cartridge": {"refId": manifest["cartridgeId"], "digest": manifest["contentDigest"]},
               "cartridgeVersion": manifest["version"], "profile": profile, "workMode": MODE}
    selector = {"operation": "answers", "packageRef": package, "subjectRef": target,
                "predicate": predicate, "actorRef": actors["promoter"]}
    require(surface.temporal("pre-promotion-answers", selector)["status"], "unknown", "source-local unknown")
    discovery = surface.temporal("discover", {"operation":"discover","scope":context})
    question, = discovery["generatedQuestions"]
    require(discovery["status"], "conflicted", "derived contradiction")
    question_expected = next(stage["question"] for stage in journey["stages"] if "question" in stage)
    require({key: question[key] for key in question_expected}, question_expected, "typed clarification")
    substituted = {**context, "cartridge": {**context["cartridge"], "digest": "sha256:" + "0" * 64}}
    surface.temporal("wrong-pin", {"operation":"discover","scope":substituted}, accepted=False)
    surface.temporal("wrong-predicate", {"operation":"discover","scope":{**context,"predicate":"unrelated"}}, accepted=False)

    shown = [documents[name]["artifactRef"] for name in (INSTANCES, CHALLENGE)]
    answer = {"contractVersion":"ontograph.answer-source-admission.v1","sourceRef":f"source:{suffix}:clarification",
              "artifactRef":f"artifact:{suffix}:clarification","sourceLabel":ANSWER,
              "mediaType":"text/plain;charset=utf-8","encoding":"base64",
              "answerBase64":base64.b64encode(sources[ANSWER]).decode(),
              "declaredByteLength":len(sources[ANSWER]),"declaredSha256":bare(sources[ANSWER]),
              "actorRef":operator,"capturedAt":captured_at,"questionRef":question["questionRef"],
              "sessionRef":package,"shownContextRefs":shown,"privacyClassification":"public",
              "sourceLineageRefs":[{"carrierType":"Artifact","refId":ref} for ref in shown],
              "profileRef":discovery["answerProfileRef"],"profileDigest":profile["digest"],
              "cartridgeRef":manifest["cartridgeId"],"cartridgeDigest":manifest["contentDigest"],
              "idempotencyKey":f"temporal-{suffix}-clarification",
              "expectedCanonicalDataSha256":discovery["baseCanonicalDataSha256"],"confirmed":True}
    admit = {"operation":"admit","scope":context,"answer":answer}
    surface.temporal("wrong-question", {**admit,"answer":{**answer,"questionRef":"question:unknown"}}, accepted=False)
    surface.temporal("stale-answer-base", {**admit,"answer":{**answer,"expectedCanonicalDataSha256":"0"*64}}, accepted=False)
    admission = surface.temporal("admit", admit)
    require(admission["status"], "admitted", "clarification custody")
    require(admission["sha256"], bare(sources[ANSWER]), "admitted clarification bytes")
    retried = surface.temporal("admission-retry", admit)
    require(retried["status"], "no-op", "exact clarification retry")
    require(retried["receiptRef"], admission["receiptRef"], "stable clarification receipt")
    receipt_id = admission["receiptRef"].removeprefix("answer-source-receipt:")
    preview_req = {"operation":"preview","scope":context,"answerReceiptId":receipt_id,
                   "answerLine":answer_line,"otherEvent":alternate,"baseVersionRef":base_ref,
                   "actorRef":operator,"authorityBindingRef":f"binding:{suffix}:propose","createdAt":captured_at}
    canonical = surface.runtime / surface.workspace / "data/canonical.json"
    before = bare(canonical.read_bytes())
    surface.temporal("wrong-base", {**preview_req,"baseVersionRef":"version:missing"}, accepted=False)
    preview = surface.temporal("preview", preview_req)
    require(preview["status"], "valid", "calculus temporal candidate")
    proposal = preview["proposal"]
    require(proposal["candidate"]["expectedCanonicalDataSha256"], before, "exact pre-promotion graph")
    proposed = surface.govern("proposal","proposal",proposal)["record"]
    subject = {"proposalRef":proposed["proposalRef"],"proposalDigest":proposed["recordDigest"],
               "actorRef":actors["reviewer"],"authorityBindingRef":f"binding:{suffix}:review"}
    reviewed_subject = surface.govern("review-subject","review-subject",subject)
    assessment = "Review the exact timeline and retain both the original challenge and registrar clarification."
    review = surface.govern("review","review",{
        **subject,"expectedSubjectDigest":reviewed_subject["subjectDigest"],"outcome":"approve",
        "createdAt":captured_at,"rationale":"Explicit synthetic review under declared local policy",
        "assessment":{"mediaType":"text/plain","text":assessment,"sha256":sha256(assessment.encode())},
    })["record"]
    decision = surface.govern("decision","decision",{
        "reviewRef":review["recordRef"],"reviewDigest":review["recordDigest"],
        "expectedSubjectDigest":reviewed_subject["subjectDigest"],"actorRef":actors["decider"],
        "authorityBindingRef":f"binding:{suffix}:decide","outcome":"approve","createdAt":captured_at,
        "rationale":"Explicit synthetic decision on the reviewed assertion and evidence.",
    })["record"]
    require(bare(canonical.read_bytes()), before, "preview, review and decision leave canonical bytes unchanged")
    require(surface.temporal("pre-promotion-approved",selector)["status"],"unknown","approval leaves current unknown")
    promotion = {"decisionRef":decision["recordRef"],"decisionDigest":decision["recordDigest"],
        "expectedSubjectDigest":reviewed_subject["subjectDigest"],"actorRef":actors["promoter"],
        "authorityBindingRef":f"binding:{suffix}:promote","validationRuleRef":f"rule:{suffix}:required-check",
        "versionLabel":"reviewed-temporal-end","requestedAt":captured_at,"rationale":"Apply explicitly approved exact temporal candidate."}
    surface.govern("wrong-authority","promote",{**promotion,"actorRef":operator},accepted=False)
    require(bare(canonical.read_bytes()), before, "unauthorized promotion leaves canonical bytes unchanged")
    state_before = promotion_state(canonical.parent.parent)
    missing_rule = f"rule:{suffix}:missing-validation"
    surface.govern("missing-validation","promote",{**promotion,"validationRuleRef":missing_rule},accepted=False)
    refused = surface.operations["missing-validation"]
    current = surface.temporal("after-missing-validation",selector)
    state_after = promotion_state(canonical.parent.parent)
    refused["control"] = {"validationRuleRef":missing_rule,"before":state_before,"after":state_after,
                          "answerStatus":current["status"]}
    diagnostic = "CPM-CHECK-BLOCKED: validation Rule missing"
    if surface.name == "cli":
        require(refused["exit"],66,"missing validation CLI exit")
        require(refused["stderr"].splitlines(),
                ["error[ONTOGRAPH_VALIDATION] category=validation exit_code=66", diagnostic],
                "missing validation CLI diagnostic")
    else:
        require(refused["http"],409,"missing validation API status")
        require(refused["body"]["code"],"ONTOGRAPH_VALIDATION","missing validation API diagnostic code")
        require(refused["body"]["error"],diagnostic,"missing validation API diagnostic")
    require(state_after,state_before,"missing validation leaves canonical and retained promotion bytes unchanged")
    require(current["status"],"unknown","missing validation leaves current answer unknown")
    applied = surface.govern("promote","promote",promotion)
    require(applied["status"],"applied","separate explicit promotion")
    governed = surface.temporal("answers-after",selector)
    require(governed["status"],"known","promoted answer readback")
    return {"selector":selector,"preview":preview,"documents":documents,"baseRef":base_ref,
            "applied":applied,"governed":governed,"decision":decision,"review":review}


def score(path, oracle, sources):
    governed, documents, preview = path["governed"], path["documents"], path["preview"]
    assertion = governed["assertion"]
    promotions = governed["promotions"]
    retained = governed["retainedPromotionReceipt"]
    candidates = [item for item in governed["changeSets"]
                  if any(mutation["objectRef"] == assertion["id"] and mutation["operation"] == "create"
                         for mutation in item["mutations"])]
    change = candidates[0] if len(candidates) == 1 else {}
    active = governed["current"]
    proposal = next((row for row in governed["proposals"] if row["id"] == active["sourceProposalRef"]), {})
    review = next((row for row in governed["reviews"] if row["proposalRef"] == proposal.get("id")), {})
    decision = next((row for row in governed["decisions"] if row["id"] == active["decisionRef"]), {})
    promotion = next((row for row in promotions if row["id"] == active["promotionRef"]), {})
    validations = [row for row in governed["requiredValidations"] if row["id"] in proposal.get("validationResultRefs", [])]
    checks_reopened = governed["requiredChecks"]
    retained_validation = governed["retainedValidation"]
    expected_support = oracle["expected"][0]["sources"]
    expected_challenge = oracle["expected"][1]["source"]
    artifacts = {artifact["id"]: artifact for artifact in governed["artifacts"]}
    source_rows = {source["id"]:source for source in governed["sources"]}

    def located(expected, evidence):
        source_path = expected["path"]
        artifact_ref = documents[source_path]["artifactRef"] if source_path in documents else (
            next((ref for ref, artifact in artifacts.items()
                  if source_rows[artifact["sourceId"]]["label"] == source_path), "")
        )
        artifact = artifacts.get(artifact_ref)
        if not artifact or artifact["contentDigest"] != sha256(sources[source_path]):
            return False
        selector = expected["pointer"] if "pointer" in expected else (
            sources[source_path].decode().splitlines()[expected["line"] - 1]
        )
        return any(row["assertionId"] == assertion["id"]
                   and {"artifactId": artifact_ref,
                        "selectorType": "json-pointer" if "pointer" in expected else "text-fragment",
                        "selector": selector} in row["sourceSpanRefs"] for row in evidence)

    checks = [
        assertion["subjectRef"] == oracle["target"]["appointmentRef"]
        and assertion["value"] == oracle["target"]["assertedEnd"]
        and all(located(expected,governed["whyBelieved"]) for expected in expected_support),
        located(expected_challenge,governed["whatChallenges"])
        and preview["challengedEnd"] == expected_challenge["claimedEnd"]
        and any(item["method"] == "temporal-clarification"
                and item["quality"]["mappingRationale"] == preview["alternateEvent"]
                for item in governed["whyBelieved"]),
        bool(change and change["id"] in proposal.get("changeSetRefs", [])
             and change["expectedBaseRef"] == path["baseRef"] and not preview["canonicalStateMutated"]),
        bool(validations and retained_validation["status"] == "valid"
             and {row["name"] for row in checks_reopened} == set(oracle["expected"][3]["requiredChecks"])
             and all(row["status"] == "pass" and row["retainedResultDigest"] == retained_validation["resultDigest"]
                     and row["validationResultRef"] in proposal.get("validationResultRefs", [])
                     and row["observations"] for row in checks_reopened)
             and all(row["outcome"] == "pass" and row["targetRef"] == change.get("id") for row in validations)),
        bool(review and decision and review["proposalRef"] == decision["targetRef"] == proposal["id"]
             and review["reviewerRef"] == oracle["expected"][4]["reviewerRef"]
             and decision["decidedBy"] == oracle["expected"][4]["decidedBy"]
             and decision["outcome"] == oracle["expected"][4]["outcome"]
             and retained["reviewRef"] == path["review"]["recordRef"]
             and retained["decisionRef"] == path["decision"]["recordRef"]
             and retained["canonicalRefs"]["review"] == review["id"]
             and retained["canonicalRefs"]["decision"] == decision["id"]
             and review["validationResultRefs"] == proposal["validationResultRefs"]),
        bool(len(promotions) == 1 and promotion.get("promotedBy") == oracle["expected"][5]["promotedBy"]
             and promotion.get("sourceProposalRef") == proposal.get("id")
             and promotion.get("promotedChangeSetRefs") == [change.get("id")]
             and promotion.get("decisionRef") == decision.get("id")
             and promotion.get("fromVersionRef") == path["baseRef"]
             and promotion.get("toVersionRef") == active["currentVersionRef"]
             and assertion["id"] in active["currentVersionState"]["includedObjectRefs"]),
    ]
    observations = [governed["whyBelieved"], governed["whatChallenges"], change,
                    {"requiredChecks":checks_reopened,"validationRecords":validations,"retainedValidation":retained_validation},
                    {"review":review,"decision":decision}, {"promotion":promotion,"current":active}]
    return [{"question":item["question"],"oracle":item,"match":matched,"actual":observed}
            for item, matched, observed in zip(oracle["expected"],checks,observations,strict=True)]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for option in ("repo", "manifest", "archive", "runtime", "output"):
        parser.add_argument(f"--{option}", type=Path, required=True)
    parser.add_argument("--pin-commit", required=True)
    parser.add_argument("--lock-path", required=True)
    args = parser.parse_args()
    repo, manifest, archive, runtime = [path.resolve() for path in (args.repo,args.manifest,args.archive,args.runtime)]
    lock_bytes = manifest.read_bytes()
    require(lock_bytes, git_blob(repo,args.pin_commit,args.lock_path), "committed executable lock bytes")
    subprocess.run(["git","-C",repo,"merge-base","--is-ancestor",args.pin_commit,"origin/develop"],check=True)
    lock, original = json.loads(lock_bytes), json.loads(git_blob(repo,FIXTURE,ORIGINAL))
    require(lock["inputs"], original["inputs"], "frozen input pins")
    require(lock["canon"], original["canon"], "frozen canon pin")
    sources = {}
    for item in original["inputs"]:
        name = item["path"]
        content = git_blob(repo,item.get("commit",FIXTURE),name if "commit" in item else f"fixtures/ga-1-linux/{name}")
        require(sha256(content),item["sha256"],name)
        sources[name] = content
    subprocess.run(["python3",Path(__file__).with_name("check_ga_1_input_freeze.py"),
                    "--repo",repo,"--manifest",manifest,"--archive",archive],check=True)
    if os.uname().sysname != "Linux" or any((parent / ".git").exists() for parent in runtime.parents):
        raise ValueError("use standalone Linux runtime outside repository")
    runtime.mkdir(parents=True,exist_ok=False)
    binary, installed = install_archive(repo,archive,runtime)
    for key in ("sourceCommit","archiveSha256","binarySha256","manifestSha256"):
        require(installed[key],lock["linuxArchive"][key],key)
    environment = {key:value for key,value in os.environ.items() if not key.startswith("ONTOGRAPH_")}
    environment.update(ONTOGRAPH_PROJECT_ROOT=str(runtime),XDG_CONFIG_HOME=str(runtime/"config"),
                       XDG_DATA_HOME=str(runtime/"data"),XDG_CACHE_HOME=str(runtime/"cache"))
    captured_at = datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00","Z")
    report = {"issue":3960,"acceptanceIssue":3898,"fixtureCommit":FIXTURE,"executablePinCommit":args.pin_commit,
              "inputs":lock["inputs"],"candidate":installed,"canon":lock["canon"],
              "recordedAt":datetime.fromisoformat(captured_at).astimezone(ZoneInfo("Australia/Melbourne")).isoformat(),
              "checkerSha256":sha256(Path(__file__).read_bytes()),"runs":{}}
    journey, oracle = json.loads(sources["journey.json"]), json.loads(sources["expected-answers.json"])
    schema_hash = sha256(git_blob(repo,installed["sourceCommit"],"schemas/ontograph/canonical-thin-slice.schema.json"))
    cli = lambda *command: run_cli(binary,runtime,environment,*command)
    with serve(binary,runtime,environment) as loopback:
        api = lambda method,route,document=None: run_api(loopback,runtime,method,route,document)
        build = cli("ontouml-canon-cartridge-build",CANON_BUILD)
        api_build = api("POST","/canon/ontouml/cartridge/build",json.loads((runtime/CANON_BUILD).read_bytes()))
        require(build["exit"],0,"installed CLI canon build")
        require(build["body"],api_build["body"],"installed canon build parity")
        canon_package = build["body"]["cartridge"]
        json_file(runtime/"temporal-canon.json",canon_package)
        manifest = canon_package["manifest"]
        for key, value in lock["canon"].items():
            require(manifest["contentDigest" if key == "expectedContentDigest" else key],value,key)
        entry, = (row for row in canon_package["normalizedPayload"] if row["path"] == "canon/manifest.json")
        profile = {"refId":entry["path"],"digest":sha256(entry["content"].encode())}
        report["qualifiedTime"] = qualified_time(journey,sources,cli,api,runtime)
        for name in ("cli","api"):
            surface = Surface(name,runtime,cli,api)
            entry = {"operations":surface.operations}
            report["runs"][name] = entry
            try:
                entry["path"] = run_path(surface,journey,sources,captured_at,(manifest,profile),schema_hash)
                entry["answers"] = score(entry["path"],oracle,sources)
            except (ValueError,KeyError,TypeError,OSError) as error:
                entry["failure"] = str(error)
                entry["answers"] = [{"question":item["question"],"oracle":item,"match":False,
                                     "actual":None,"status":"unknown"} for item in oracle["expected"]]
            json_file(args.output,report)
    with serve(binary,runtime,environment) as restarted:
        api = lambda method,route,document=None: run_api(restarted,runtime,method,route,document)
        for name, run in report["runs"].items():
            if "path" not in run:
                continue
            on_cli, on_api = (Surface(method,runtime,cli,api) for method in ("cli","api"))
            for surface in (on_cli,on_api):
                surface.workspace = f"{name}-workspace"
            selector = run["path"]["selector"]
            left = on_cli.temporal(f"{name}-reopened",selector)
            right = on_api.temporal(f"{name}-reopened",selector)
            run["reopened"] = {"cli":left,"api":right,"exactParity":left == right == run["path"]["governed"]}
    target = journey["scope"]["targetAppointmentRef"]
    qualified = report["qualifiedTime"]
    interval_comparisons = all(len(rows) == 2 and all(row["match"] for row in rows)
                               for rows in qualified.values())
    active = {moment: sorted(row["sourceRef"] for row in rows
                            if row["match"] and row["cli"]["body"]["membership"] == "inside")
              for moment, rows in qualified.items()}
    report["qualifiedMembership"] = active
    report["outcome"] = "pass" if (
        all(run.get("reopened",{}).get("exactParity") and all(row["match"] for row in run["answers"])
            for run in report["runs"].values())
        and interval_comparisons and len(active["earlier"]) == 2 and target in active["earlier"]
        and active["later"] == [target]
    ) else "fail"
    json_file(args.output,report)
    print(f"Governed M3 source-to-promotion outcome {report['outcome']}")
    return 0 if report["outcome"] == "pass" else 1


if __name__ == "__main__":
    raise SystemExit(main())
