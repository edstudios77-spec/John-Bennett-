// End-to-end smoke test: every page loads, navigation works and the main
// controls respond. Requires Playwright with Chromium installed:
//   npm i -D playwright && npx playwright install chromium
// Then, with the backend on :8000 and the frontend on :5500:
//   node tests/e2e/smoke.cjs [baseUrl]
const { chromium } = require("playwright");
const assert = require("node:assert/strict");

const BASE = process.argv[2] || "http://localhost:5500/";
const PAGES = ["overview", "markets", "analysis", "trades", "history", "strategies", "builder",
  "backtesting", "risk", "performance", "account", "notifications", "settings"];

const results = [];
async function step(name, fn) {
  try { await fn(); results.push(["PASS", name]); }
  catch (err) { results.push(["FAIL", `${name}: ${err.message.split("\n")[0]}`]); }
}

(async () => {
  const browser = await chromium.launch();
  const ctx = await browser.newContext({ viewport: { width: 1366, height: 900 }, acceptDownloads: true });
  const page = await ctx.newPage();
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
  page.on("console", (m) => { if (m.type() === "error") errors.push(m.text()); });
  const go = async (hash) => { await page.goto(`${BASE}#/${hash}`); await page.waitForLoadState("domcontentloaded"); };
  const modalConfirm = async () => { await page.locator(".modal-footer .btn").last().click(); };

  await go("overview");
  await page.evaluate(() => localStorage.clear());

  await step("every page renders via sidebar navigation", async () => {
    for (const p of PAGES) {
      await page.click(`.nav-link[data-path="${p}"]`);
      await page.waitForFunction((path) => document.querySelector(`.nav-link[aria-current="page"]`)?.dataset.path === path, p);
      assert.ok(await page.locator("#view .page-header h1").first().isVisible(), `${p} has a header`);
      assert.equal(await page.locator(".state.error").count(), 0, `${p} shows no error state`);
    }
  });

  await step("unknown route redirects to overview", async () => {
    await go("does-not-exist");
    await page.waitForFunction(() => location.hash === "#/overview");
  });

  await step("backend status badge shows API online", async () => {
    await go("overview");
    await page.waitForSelector("#backend-badge.positive", { timeout: 8000 });
    assert.match(await page.textContent("#env-badge"), /DEVELOPMENT/);
  });

  await step("sample-data labelling is visible", async () => {
    assert.ok(await page.locator(".sample-banner").isVisible());
    assert.ok(await page.locator(".badge.sample").count() > 0);
  });

  await step("charts render (overview, markets, performance)", async () => {
    for (const p of ["overview", "markets", "performance"]) {
      await go(p);
      await page.waitForSelector(".chart canvas", { timeout: 5000 });
    }
  });

  await step("markets: timeframe, symbol and indicator panes respond", async () => {
    await go("markets");
    await page.click('.segmented button:has-text("H4")');
    await page.waitForFunction(() => location.hash.includes("tf=H4"));
    await page.click('.watch-row:has-text("XAUUSD")');
    await page.waitForFunction(() => location.hash.includes("symbol=XAUUSD"));
    assert.match(await page.textContent(".chart-legend"), /XAUUSD · H4/);
    await page.check('label:has-text("RSI pane") input');
    await page.waitForFunction(() => document.querySelector(".chart-main").classList.contains("with-panes"));
    assert.ok(await page.locator('.btn.buy').isDisabled(), "BUY is disabled");
  });

  await step("analysis: run analysis on another symbol", async () => {
    await go("analysis");
    await page.selectOption('select[aria-label="Symbol"]', "GBPUSD");
    await page.waitForSelector(".signal-direction");
    assert.match(await page.textContent(".card-footer"), /GBPUSD/);
  });

  await step("strategies: activate (with confirm), duplicate, delete", async () => {
    await go("strategies");
    const card = page.locator('.card:has(h2:text-is("Mean Reversion BB"))');
    await card.locator(".switch").click();
    await modalConfirm();
    await page.waitForSelector('.card:has(h2:text-is("Mean Reversion BB")) .badge.positive');
    await card.locator('button:has-text("Duplicate")').click();
    await page.waitForSelector('h2:text-is("Mean Reversion BB (copy)")');
    await page.locator('.card:has(h2:text-is("Mean Reversion BB (copy)")) button:has-text("Delete")').click();
    await modalConfirm();
    await page.waitForSelector('h2:text-is("Mean Reversion BB (copy)")', { state: "detached" });
  });

  await step("builder: validation blocks save, then valid strategy saves", async () => {
    await go("builder");
    await page.click('button[type="submit"]');
    assert.match(await page.textContent("#view"), /Name is required/);
    await page.fill("#s-name", "Test Strategy E2E");
    await page.click('button:has-text("+ BUY rule")');
    await page.fill("#i-ef", "60");
    await page.click('button[type="submit"]');
    assert.match(await page.textContent("#view"), /Slow EMA must be longer/);
    await page.fill("#i-ef", "10");
    await page.click('button[type="submit"]');
    await page.waitForFunction(() => location.hash === "#/strategies");
    await page.waitForSelector('h2:text-is("Test Strategy E2E")');
  });

  await step("builder: edit existing strategy", async () => {
    await page.locator('.card:has(h2:text-is("Test Strategy E2E")) button:has-text("Edit")').click();
    await page.waitForFunction(() => location.hash.startsWith("#/builder?id="));
    assert.equal(await page.inputValue("#s-name"), "Test Strategy E2E");
  });

  await step("backtesting: run produces a report", async () => {
    await go("backtesting");
    await page.click('button:has-text("Run backtest")');
    await page.waitForSelector('.badge:has-text("BACKTEST · SAMPLE DATA")', { timeout: 10000 });
    await page.waitForSelector(".chart canvas");
  });

  await step("backtesting: invalid range is rejected", async () => {
    await page.fill("#bt-from", "2026-12-01");
    await page.fill("#bt-to", "2026-11-01");
    await page.click('button:has-text("Run backtest")');
    assert.match(await page.textContent(".error-text[role=alert]"), /valid date range/);
  });

  await step("history: filter, paginate and export CSV", async () => {
    await go("history");
    await page.selectOption('select[aria-label="Symbols"]', "EURUSD");
    const rows = await page.locator("tbody tr").count();
    assert.ok(rows > 0);
    const symbols = await page.locator("tbody tr td:nth-child(2)").allTextContents();
    assert.ok(symbols.every((s) => s === "EURUSD"));
    await page.click('button:has-text("Reset")');
    await page.click('button:has-text("Next →")');
    assert.match(await page.textContent(".pagination"), /2 \//);
    const [download] = await Promise.all([page.waitForEvent("download"), page.click('button:has-text("Export CSV")')]);
    assert.match(download.suggestedFilename(), /SAMPLE.*\.csv$/);
  });

  await step("trades: tabs switch, execution buttons disabled", async () => {
    await go("trades");
    await page.click('.tab:has-text("Pending orders")');
    await page.waitForSelector('td:has-text("BUY LIMIT")');
    assert.ok(await page.locator('button:has-text("Close all positions")').isDisabled());
  });

  await step("risk: emergency stop engage and release", async () => {
    await go("risk");
    await page.click('button:has-text("ENGAGE EMERGENCY STOP")');
    await modalConfirm();
    await page.waitForSelector("#estop-badge:not([hidden])");
    await page.click('button:has-text("Release emergency stop")');
    await modalConfirm(); // without acknowledgement: must stay engaged
    assert.ok(await page.locator("#estop-badge").isVisible(), "still engaged without acknowledgement");
    await page.click('button:has-text("Release emergency stop")');
    await page.check(".modal input[type=checkbox]");
    await modalConfirm();
    await page.waitForSelector("#estop-badge[hidden]", { state: "attached" });
  });

  await step("risk: invalid profile rejected, calculator responds", async () => {
    await page.fill("#rp-riskPerTradePercent", "50");
    await page.click('button:has-text("Save profile")');
    assert.match(await page.textContent("#view"), /Must be between 0.01 and 10/);
    await page.fill("#calc-stopPips", "40");
    await page.waitForFunction(() => /lots/.test(document.querySelector(".calc-result")?.textContent));
    await page.fill("#calc-stopPips", "0");
    assert.match(await page.textContent("#view"), /Stop-loss distance must be greater than zero/);
  });

  await step("account: validation and password never kept", async () => {
    await go("account");
    await page.click("form button[type=submit]");
    assert.match(await page.textContent("#view"), /Login is the numeric MT5 account number/);
    await page.fill("#mt5-login", "12345678");
    await page.fill("#mt5-server", "Broker-Demo");
    await page.fill("#mt5-password", "secret-pass");
    await page.click("form button[type=submit]");
    assert.equal(await page.inputValue("#mt5-password"), "");
    assert.match(await page.textContent("#view"), /nothing was sent/);
    const stored = await page.evaluate(() => JSON.stringify(localStorage));
    assert.ok(!stored.includes("secret-pass"), "password not in localStorage");
  });

  await step("notifications: mark all read clears sidebar count", async () => {
    await go("notifications");
    assert.ok(await page.locator(".nav-count").count() === 1);
    await page.click('button:has-text("Mark all read")');
    await page.waitForSelector(".nav-count", { state: "detached" });
  });

  await step("settings: health check and preference persist", async () => {
    await go("settings");
    await page.click("#refresh-btn");
    await page.waitForSelector('#status-text:has-text("Backend connected")');
    await page.selectOption("#set-symbol", "GBPUSD");
    await go("markets");
    await page.waitForFunction(() => document.querySelector(".chart-legend")?.textContent.includes("GBPUSD"));
  });

  await step("no console or page errors", async () => {
    assert.deepEqual(errors, []);
  });

  // Mobile
  const m = await browser.newContext({ viewport: { width: 390, height: 844 } });
  const mp = await m.newPage();
  await step("mobile: menu opens, navigates and closes; no horizontal overflow", async () => {
    await mp.goto(`${BASE}#/overview`);
    assert.ok(await mp.locator("#menu-toggle").isVisible());
    await mp.click("#menu-toggle");
    await mp.waitForFunction(() => document.getElementById("app").dataset.navOpen === "true");
    await mp.click('.nav-link[data-path="history"]');
    await mp.waitForFunction(() => location.hash === "#/history" && document.getElementById("app").dataset.navOpen === "false");
    for (const p of PAGES) {
      await mp.goto(`${BASE}#/${p}`);
      await mp.waitForTimeout(250);
      const overflow = await mp.evaluate(() => document.documentElement.scrollWidth > innerWidth + 1);
      assert.ok(!overflow, `${p} overflows horizontally`);
    }
  });

  await browser.close();
  for (const [s, n] of results) console.log(`${s}  ${n}`);
  const failed = results.filter(([s]) => s === "FAIL").length;
  console.log(`\n${results.length - failed}/${results.length} passed`);
  process.exit(failed ? 1 : 0);
})();
