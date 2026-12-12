// shot.cjs PAGE_HTML OUTDIR name|href|cam|wait [...]: screenshot a camera window (the page swapped in, frames from 8981)
const { chromium } = require("playwright-core"); const fs = require("fs");
const [pageF, outD, ...items] = process.argv.slice(2); const PAGE = fs.readFileSync(pageF);
(async () => {
  const br = await chromium.launch({ channel: "chrome", args: ["--disable-features=BlockInsecurePrivateNetworkRequests,PrivateNetworkAccessSendPreflights,PrivateNetworkAccessRespectPreflightResults,LocalNetworkAccessChecks"] });
  for (const it of items) {
    const [name, href, cam, wait, phone] = it.split("|");
    const ctx = await br.newContext(phone ? { ...require("playwright-core").devices["iPhone 13"] } : { viewport: { width: 1600, height: 1000 }, deviceScaleFactor: 1 });
    const page = await ctx.newPage();
    await page.route(u => new URL(u).pathname === "/", r => r.request().resourceType() === "document" ? r.fulfill({ status: 200, contentType: "text/html; charset=utf-8", body: PAGE }) : r.continue());
    await page.addInitScript(() => { localStorage.setItem("cassini-welcome", "1"); localStorage.setItem("cassini-os-tour-v1", JSON.stringify({ tour: 1 })); });
    await page.goto(href);
    await page.waitForFunction(() => document.getElementById("loading") && document.getElementById("loading").hidden, null, { timeout: 240000, polling: 250 });
    await page.waitForTimeout(+(wait || 8000));
    const card = page.locator(`[data-cam="${cam}"]`).filter({ has: page.locator("img.shot") }).first();
    const win = card.locator("xpath=ancestor-or-self::*[contains(concat(' ',normalize-space(@class),' '),' win ')][1]");
    const el = (await win.count()) ? win : card;
    await el.screenshot({ path: `${outD}/${name}.png` });
    const info = await card.evaluate(c => ({ src: c.querySelector("img.shot").dataset.src || c.querySelector("img.shot").src, tag: (c.querySelector(".kindtag") || {}).textContent }));
    console.log(name, JSON.stringify(info));
    await ctx.close();
  }
  await br.close();
})();
