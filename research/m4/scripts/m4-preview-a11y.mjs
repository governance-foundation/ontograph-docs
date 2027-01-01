import assert from "node:assert/strict";
import { chromium, expect } from "@playwright/test";
import { pathToFileURL } from "node:url";

async function keyboardActivate(control) {
  await control.focus();
  await expect(control).toBeFocused();
  await control.press("Enter");
}

export async function checkPreviewAccessibility(page, url, { fixture = false } = {}) {
  const graph = new URL(url);
  graph.hash = "/graph";
  await page.goto(graph.href);
  if (fixture) {
    const initial = page.getByRole("button", { name: "Initial fixture", exact: true });
    const examples = page.locator("summary", { hasText: "Recorded examples" });
    if (!(await initial.isVisible())) await keyboardActivate(examples);
    await keyboardActivate(initial);
    await page.getByTestId("orbit-stage").waitFor();
    if (await initial.isVisible()) await keyboardActivate(examples);
  }
  const header = page.getByRole("banner");
  const connected = header.getByRole("status", { name: "Connected", exact: true });
  await expect(connected).toBeVisible();
  assert([null, "polite"].includes(await connected.getAttribute("aria-live")),
    "The status role’s implicit polite live behavior must not be overridden");
  await expect(connected).toHaveText("Connected");
  const details = header.getByRole("button", { name: "Workspace details", exact: true });
  await keyboardActivate(details);
  const dialog = page.getByRole("dialog", { name: "Workspace details", exact: true });
  await expect(dialog).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(dialog).toBeHidden();
  await expect(details).toBeFocused();

  await keyboardActivate(page.getByRole("button", { name: "Table view", exact: true }));
  const select = page.getByRole("button", { name: /^Select .* base/ }).first();
  await select.waitFor();
  const selectionLabel = await select.getAttribute("aria-label");
  const match = /^Select (.+?) base\b/.exec(selectionLabel ?? "");
  assert(match, `Visible table control lacks a canonical ID: ${selectionLabel}`);
  await keyboardActivate(select);
  const inspector = page.getByRole("region", { name: "Object inspection", exact: true });
  await expect(inspector).toBeVisible();
  const canonical = inspector.getByRole("textbox", { name: "Selected canonical ID", exact: true });
  await expect(canonical).toHaveValue(match[1]);
  await canonical.focus();
  await expect(canonical).toBeFocused();
  assert.equal(await canonical.evaluate(input => input.readOnly), true);
  await expect(inspector.getByRole("list", { name: "Object variants" })).toBeVisible();

  const layouts = [];
  for (const viewport of [{ width: 1440, height: 900 }, { width: 390, height: 640 }]) {
    await page.setViewportSize(viewport);
    const toggle = page.getByRole("button", { name: /^(Inspect selection|Back to graph)$/ });
    if (viewport.width === 390) {
      if ((await toggle.getAttribute("aria-pressed")) !== "true") await keyboardActivate(toggle);
      await expect(inspector).toBeVisible();
      await expect(canonical).toHaveValue(match[1]);
      assert.equal(await toggle.getAttribute("aria-pressed"), "true");
    }
    const bounds = await header.boundingBox();
    const pageWidth = await page.evaluate(() => ({
      scroll: document.documentElement.scrollWidth,
      client: document.documentElement.clientWidth,
    }));
    assert(bounds && bounds.height <= 57 && bounds.height > 0, `Header is not compact at ${viewport.width}`);
    assert(pageWidth.scroll <= pageWidth.client + 1, `Page overflows at ${viewport.width}: ${JSON.stringify(pageWidth)}`);
    layouts.push({ ...viewport, headerHeight: bounds.height, selectedCanonicalId: match[1] });
  }
  return { checks: ["named header and live connection status", "keyboard dialog dismissal and focus restoration",
    "named inspector and exact readonly identity", "desktop and short-mobile header and inspector"], layouts };
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  const app = new URL(process.env.CONSOLE_APP_URL ?? "http://127.0.0.1:6418/");
  assert.equal(app.origin, `http://127.0.0.1:${app.port}`);
  app.search = "";
  const browser = await chromium.launch({ headless: true });
  try {
    const page = await browser.newPage({ viewport: { width: 1440, height: 900 } });
    console.log(JSON.stringify({ evidenceClass: "fixture", ...await checkPreviewAccessibility(page, app, { fixture: true }) }, null, 2));
  } finally {
    await browser.close();
  }
}
