import assert from "node:assert/strict";
import { createHash } from "node:crypto";
import { readFile, writeFile } from "node:fs/promises";
import { chromium, expect } from "@playwright/test";
import { checkPreviewAccessibility } from "./m4-preview-a11y.mjs";

const [appUrl, casePath, outputPath] = process.argv.slice(2);
assert(appUrl && casePath && outputPath, "Expected Console URL, case input and evidence output");
const app = new URL(appUrl);
assert.equal(app.origin, `http://127.0.0.1:${app.port}`);
const scenarioBytes = await readFile(casePath);
const cases = JSON.parse(scenarioBytes);
const sha = bytes => createHash("sha256").update(bytes).digest("hex");
const names = { journey: "Governed journey", traversal: "Alignment traversal",
  perspective: "Scoped perspectives", inferred: "Inferred markings" };
const allow = new Map([
  ["/console/context", "POST"], ["/console/capabilities", "GET"],
  ["/console/snapshot", "POST"], ["/console/inspect", "POST"],
  ["/console/imports/capabilities", "GET"],
  ...Object.keys(names).map(name => [`/console/evidence/${name}`, "POST"]),
]);
const evidence = { evidenceClass: "installed-readback", outcome: "fail", scenarioSha256: sha(scenarioBytes),
  browser: null, checks: [], requests: [], observations: [], pageErrors: [] };
const browser = await chromium.launch({ headless: true });
evidence.browser = { engine: "chromium", version: browser.version(), headless: true };
const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
page.on("pageerror", error => evidence.pageErrors.push(error.message));
page.on("request", request => {
  const url = new URL(request.url());
  if (url.pathname.startsWith("/console/") || !["GET", "HEAD"].includes(request.method())) {
    evidence.requests.push({ path: url.pathname, method: request.method(), sameOrigin: url.origin === app.origin });
  }
});

async function connect(workspace) {
  const url = new URL(app);
  url.searchParams.set("workspace", workspace);
  url.hash = "/evidence";
  await page.goto(url.href);
  const region = page.getByRole("region", { name: "M3 evidence", exact: true });
  await expect(region).toBeVisible();
  await expect(region.getByRole("checkbox", { name: "Include proposed results" })).not.toBeChecked();
  return region;
}

async function read(region, endpoint, descriptor, state = {}) {
  const checkbox = region.getByRole("checkbox", { name: "Include proposed results" });
  if (state.proposed) await checkbox.check();
  else await checkbox.uncheck();
  if (state.viewpoint) await region.getByLabel("Viewpoint").selectOption(state.viewpoint);
  await region.getByLabel("Evidence query").fill(JSON.stringify(descriptor));
  const waiting = page.waitForResponse(response =>
    new URL(response.url()).pathname === `/console/evidence/${endpoint}` && response.request().method() === "POST");
  await region.getByRole("button", { name: "Load evidence", exact: true }).click();
  const response = await waiting;
  assert.equal(response.status(), state.expectedStatus ?? 200, `${endpoint} returned the wrong status`);
  const bytes = await response.body();
  evidence.observations.push({ endpoint, ...state, status: response.status(), bodySha256: sha(bytes),
    requestSha256: sha(response.request().postDataBuffer()) });
  const result = region.getByRole("region", { name: names[endpoint], exact: true });
  await expect(result).toBeVisible();
  return { result, body: JSON.parse(bytes) };
}

async function contains(section, text) {
  await expect(section.getByText(text).filter({ visible: true }).first()).toBeVisible();
}

function comparison(actual, baseline, keys) {
  for (const key of keys) assert.deepEqual(actual[key], baseline[key], `Live result differs from M3 for ${key}`);
}

try {
  const accessibilityUrl = new URL(app);
  accessibilityUrl.searchParams.set("workspace", cases.journey.workspace);
  evidence.accessibility = await checkPreviewAccessibility(page, accessibilityUrl);
  await page.setViewportSize({ width: 1440, height: 900 });

  const known = await read(await connect(cases.journey.workspace), "journey", { journey: cases.journey.request });
  comparison(known.body, cases.journey.baseline,
    ["assertion", "whyBelieved", "whatChallenges", "current", "requiredChecks", "cartridge", "changeSets",
      "decisions", "reviews", "promotions", "retainedPromotionReceipt"]);
  for (const question of cases.journey.questions) await contains(known.result, question);
  await contains(known.result, /relators\/1/);
  const refs = known.body.retainedPromotionReceipt.canonicalRefs;
  for (const actor of ["actor:ga-1-reviewer", "actor:ga-1-decider", "actor:ga-1-promoter"]) {
    await contains(known.result, actor);
  }
  await known.result.getByText("Journey pins and source lineage", { exact: true }).click();
  await contains(known.result, known.body.cartridge.digest);
  for (const ref of [refs.changeSet, refs.validation, refs.decision, refs.promotion, refs.version]) {
    await contains(known.result, ref);
  }
  evidence.checks.push("GA-1 six reopened questions and exact records and lineage");

  const unknown = await read(await connect(cases.journey.workspace), "journey",
    { journey: { ...cases.journey.request, subjectRef: "appointment:unavailable-m4" } });
  assert.equal(unknown.body.status, "unknown");
  await contains(unknown.result, /unknown/i);
  await expect(unknown.result).not.toContainText(refs.promotion);
  evidence.checks.push("GA-1 unknown remains unknown");

  for (const proposed of [false, true]) {
    const challenge = await read(await connect(cases.challenged.workspace), "traversal",
      { traversal: cases.challenged.request }, { proposed });
    comparison(challenge.body, cases.challenged.baseline, ["answers", "withheldConnections"]);
    await contains(challenge.result, /unknown/i);
    await contains(challenge.result, /challenged/i);
    await contains(challenge.result, /withheld/i);
    const withheld = challenge.result.getByRole("listitem").filter({ hasText: "Withheld · Challenged" });
    await withheld.getByText("Lineage", { exact: true }).click();
    await contains(withheld, cases.challenged.baseline.withheldConnections[0].decision.alignmentRef);
  }
  evidence.checks.push("GA-2 exact challenge withheld with and without opt-in");

  const bridge = await connect(cases.bridge.workspace);
  for (const proposed of [false, true]) {
    const result = await read(bridge, "traversal", { traversal: cases.bridge.request }, { proposed });
    comparison(result.body, proposed ? cases.bridge.optIn : cases.bridge.baseline, ["answers"]);
    if (proposed) await contains(result.result, /unconfirmed/i);
    else await expect(result.result).not.toContainText(/unconfirmed/i);
  }
  evidence.checks.push("GA-2 proposed answer requires opt-in and remains unconfirmed");

  const scope = await connect(cases.perspectives.workspace);
  for (const viewpoint of ["conceptual", "organisational", "owl-gufo"]) {
    const scoped = await read(scope, "perspective", { perspectives: cases.perspectives.requests },
      { viewpoint, proposed: true });
    comparison(scoped.body, cases.perspectives.baselines[viewpoint], ["answers", "unknown"]);
    for (const answer of scoped.body.answers) await contains(scoped.result, answer.recordRef);
    for (const unknown of scoped.body.unknown) await contains(scoped.result, unknown.recordRef);
    if (viewpoint === "owl-gufo") await contains(scoped.result, /unconfirmed/i);
    else await contains(scoped.result, /unknown/i);
  }
  const beforeOptOut = evidence.requests.filter(item => item.path === "/console/evidence/perspective").length;
  await scope.getByRole("checkbox", { name: "Include proposed results" }).uncheck();
  await scope.getByRole("button", { name: "Load evidence", exact: true }).click();
  await expect(scope.getByRole("status")).toHaveText("Enable proposed results to view the unconfirmed projection.");
  await expect(scope.getByRole("region", { name: names.perspective })).toBeHidden();
  assert.equal(evidence.requests.filter(item => item.path === "/console/evidence/perspective").length, beforeOptOut);
  evidence.checks.push("GA-10 three scoped views match M3 and proposed projections stay behind opt-in");

  const inferred = await read(await connect(cases.journey.workspace), "inferred", { inferred: cases.inferred.request });
  comparison(inferred.body, cases.inferred.baseline, ["valid", "checked", "canonicalStateMutated"]);
  assert.equal(inferred.body.valid, true);
  await contains(inferred.result, "Inferred");
  for (const field of ["reason", "gap"]) await contains(inferred.result, cases.inferred.request.records[0].output[field]);
  const incomplete = structuredClone(cases.inferred.request);
  delete incomplete.records[0].output.origin;
  const blocked = await read(await connect(cases.journey.workspace), "inferred", { inferred: incomplete },
    { expectedStatus: 422 });
  assert.equal(blocked.body.valid, false);
  await expect(blocked.result.getByRole("alert")).toContainText("Evidence unavailable");
  await expect(blocked.result.getByText("Installed validator checked the supplied records.")).toBeHidden();
  evidence.checks.push("GA-11 markings validated and unavailable when the installed validator rejects input");

  assert.deepEqual(evidence.pageErrors, []);
  assert(evidence.requests.every(({ path, method, sameOrigin }) => sameOrigin && allow.get(path) === method),
    "Browser issued a request outside the permitted readback surface");
  evidence.checks.push("no browser canonical write request");
  evidence.outcome = "pass";
} catch (error) {
  evidence.failure = error.message;
  throw error;
} finally {
  await browser.close();
  await writeFile(outputPath, `${JSON.stringify(evidence, null, 2)}\n`);
}
