const assert = require("node:assert/strict");
const fs = require("node:fs");
const path = require("node:path");
const crypto = require("node:crypto");
const {chromium} = require("playwright");

const staticURL = process.env.EKP_STATIC_URL || "http://127.0.0.1:8780";
const liveURL = process.env.EKP_COMPANY_URL || "http://127.0.0.1:8765";
const screenshotDir = process.env.EKP_SCREENSHOTS;
const axePath = require.resolve("axe-core/axe.min.js");

async function heading(page, text) {
  await page.getByRole("heading", {level: 1, name: text, exact: true}).waitFor();
  await page.locator("main:not([aria-busy])").waitFor();
}

async function accessible(page, label) {
  await page.evaluate(fs.readFileSync(axePath, "utf8"));
  const issues = await page.evaluate(() => window.axe.run({
    runOnly: ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"],
  }).then(result => result.violations.map(item => ({
    id: item.id, nodes: item.nodes.map(node => node.target),
  }))));
  assert.deepEqual(issues, [], label + ": " + JSON.stringify(issues));
}

async function screenshot(page, name) {
  if (screenshotDir) await page.screenshot({path: path.join(screenshotDir, name)});
}

async function checkStatic(browser) {
  const site = new URL(staticURL);
  const requests = [];
  const errors = [];
  const page = await browser.newPage({viewport: {width: 1440, height: 1000}, acceptDownloads: true});
  page.on("request", request => requests.push(new URL(request.url())));
  page.on("pageerror", error => errors.push(error.message));
  await page.goto(staticURL);
  await heading(page, "Overview");
  await page.getByText("Static demo", {exact: true}).waitFor();
  await accessible(page, "overview");
  await screenshot(page, "01-overview.png");

  await page.getByRole("button", {name: "Search", exact: true}).click();
  await heading(page, "Knowledge Search");
  await page.getByText("Search engine · Browser-side fixture matching").waitFor();
  await screenshot(page, "02-knowledge-search.png");
  const linked = page.locator("article").filter({has: page.getByRole("button", {name: "WO-001", exact: true})});
  await linked.getByRole("button", {name: "Cavitation inspection · field report", exact: true}).click();
  const evidence = page.getByRole("dialog");
  await evidence.getByRole("heading", {level: 2, name: "Cavitation inspection · field report"}).waitFor();
  await evidence.getByText("archive · att-001", {exact: true}).waitFor();
  await evidence.getByText("mailbox · copy-001", {exact: true}).waitFor();
  await accessible(page, "document details");
  await screenshot(page, "03-document-provenance.png");
  const digest = await evidence.locator("code").textContent();
  const downloadPromise = page.waitForEvent("download");
  await evidence.getByRole("button", {name: "Download original"}).click();
  const download = await downloadPromise;
  const data = fs.readFileSync(await download.path());
  assert.equal(data.subarray(0, 5).toString(), "%PDF-");
  assert.equal(crypto.createHash("sha256").update(data).digest("hex"), digest);
  await evidence.getByRole("button", {name: "WO-001", exact: true}).click();
  await evidence.getByRole("heading", {name: "Technician assignments"}).waitFor();
  await evidence.getByRole("heading", {name: "Dispatch communications"}).waitFor();
  await evidence.getByRole("button", {name: "Close details"}).click();

  for (const [section, filter, option] of [
    ["Customers", null, null], ["Sites & Assets", "Site", "st-001"],
    ["Work Orders", "Status", "closed"], ["Documents", "Format", "csv"],
  ]) {
    await page.getByRole("navigation").getByRole("link", {name: section, exact: true}).click();
    await heading(page, section);
    if (filter) {
      await page.getByLabel(filter, {exact: true}).selectOption(option);
      await page.getByRole("button", {name: "Apply filters"}).click();
      await page.waitForURL("**/*" + option);
      await page.locator("main:not([aria-busy])").waitFor();
    }
  }
  await page.getByRole("navigation").getByRole("link", {name: "Review Queue", exact: true}).click();
  await heading(page, "Review Queue");
  await page.getByText("missing-001", {exact: false}).waitFor();
  await page.getByText("Unreadable document", {exact: true}).waitFor();
  await page.getByText("Conflicting asset reference", {exact: true}).waitFor();
  await screenshot(page, "04-review-queue.png");

  await page.getByRole("navigation").getByRole("link", {name: "Ingestion Pipeline", exact: true}).click();
  await heading(page, "Ingestion Pipeline");
  await page.getByRole("button", {name: "Replay & upstream update"}).click();
  await page.getByText(/154 unchanged/).first().waitFor();
  await screenshot(page, "05-ingestion-replay.png");
  await page.getByRole("link", {name: "Inspect retry events"}).click();
  await heading(page, "Audit & Provenance");
  assert.equal(await page.locator("tbody tr").count(), 2);
  await page.getByRole("navigation").getByRole("link", {name: "Review Queue", exact: true}).click();
  await heading(page, "Review Queue");
  assert.equal(await page.getByText("missing-001").count(), 0);
  assert.equal(await page.getByText("invalid-001").count(), 1);
  assert.ok(requests.every(url => url.origin === site.origin && !url.pathname.startsWith("/v1/")));
  assert.deepEqual(errors, []);

  for (const width of [320, 390, 768, 1024]) {
    const mobile = await browser.newPage({viewport: {width, height: 840}, isMobile: width < 768, hasTouch: width < 768});
    await mobile.goto(staticURL);
    await heading(mobile, "Overview");
    assert.equal(await mobile.evaluate(() => document.documentElement.scrollWidth), width, "layout at width " + width);
    if (width === 390) {
      await screenshot(mobile, "06-mobile-overview.png");
      await mobile.getByRole("button", {name: "Menu"}).click();
      assert.equal(await mobile.getByRole("button", {name: "Menu"}).getAttribute("aria-expanded"), "true");
      await mobile.getByRole("navigation").getByRole("link", {name: "Review Queue"}).click();
      await heading(mobile, "Review Queue");
      assert.equal(await mobile.evaluate(() => document.documentElement.scrollWidth), width);
      assert.equal(await mobile.getByRole("button", {name: "Menu"}).getAttribute("aria-expanded"), "false");
      await accessible(mobile, "mobile queue");
      await screenshot(mobile, "07-mobile-review.png");
    }
    await mobile.close();
  }
  await page.close();
  console.log("Static browser: navigation, search links, PDF hash, scenarios, axe checks and 320–1440px widths passed.");
}

async function checkLive(browser) {
  const coast = process.env.EKP_TOKEN_COAST;
  if (!coast) throw new Error("Set EKP_TOKEN_COAST for the browser integration check");
  const page = await browser.newPage({viewport: {width: 1440, height: 1000}});
  const failures = [];
  page.on("pageerror", error => failures.push(error.message));
  await page.goto(liveURL);
  await page.getByLabel("Laboratory token").fill("invalid-fixture");
  await page.getByRole("button", {name: "Connect"}).click();
  await page.getByRole("alert").getByText("The laboratory API rejected this token.").waitFor();
  await page.getByLabel("Laboratory token").fill(coast);
  await page.getByRole("button", {name: "Connect"}).click();
  await page.getByText("Signed in to the coast branch.").waitFor();
  await page.getByRole("button", {name: "Search", exact: true}).click();
  await heading(page, "Knowledge Search");
  await page.getByText("Search engine · PostgreSQL full-text search").waitFor();
  await accessible(page, "live search");
  await screenshot(page, "08-live-search.png");
  await page.getByRole("navigation").getByRole("link", {name: "Audit & Provenance"}).click();
  await page.getByText("Sign in with a laboratory auditor token to open this section.").waitFor();
  await page.getByRole("button", {name: "Disconnect"}).click();
  await page.getByRole("heading", {name: "Connect to the laboratory"}).waitFor();
  assert.deepEqual(failures, []);
  await page.close();
  console.log("Live browser: sign-in rejection, branch access, PostgreSQL evidence, audit authorization and disconnect passed.");
}

(async () => {
  if (screenshotDir) fs.mkdirSync(screenshotDir, {recursive: true});
  const browser = await chromium.launch({executablePath: process.env.EKP_BROWSER_BIN || undefined});
  try {
    await checkStatic(browser);
    await checkLive(browser);
  } finally {
    await browser.close();
  }
})().catch(error => { console.error(error); process.exitCode = 1; });
