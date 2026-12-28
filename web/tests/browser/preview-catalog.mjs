// Read-only smoke test. Block any attempted writes, including accidental live orders.
import { chromium } from "playwright-core";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
const baseURL = process.env.PPA_PREVIEW_URL || "https://seasac-86bb2.web.app";
const browser = await chromium.launch({ channel: "msedge", headless: true });
try {
  const page = await browser.newPage({ baseURL });
  const errors = [], writes = [];
  page.on("pageerror", e => errors.push(e.name));
  await page.route("**/*", route => {
    const request = route.request();
    if (!["GET", "HEAD"].includes(request.method())) {
      writes.push(new URL(request.url()).pathname);
      return route.abort();
    }
    return route.continue();
  });
  page.setDefaultTimeout(16000);
  const state = await (await page.request.get("/api/state")).json();
  assert.equal(state.demo, false);
  assert.equal(state.user, null);
  const expected = JSON.parse(readFileSync("../data/studios/studios.json")).studios.length +
    JSON.parse(readFileSync("../data/studios/preview.json")).length;
  assert.equal(state.examples?.length, expected);
  assert.ok(state.examples.every(s => s.id < 0 && s.isFictional === true));
  assert.ok(state.studios.every(s => s.id > 0 && !s.isFictional));
  console.log("Isolated preview profiles:", expected);
  for (const width of [1366, 390]) {
    await page.setViewportSize({ width, height: 830 });
    await page.goto("/explore");
    if (state.studios.length) await page.getByText("체험관 보기", { exact: true }).click();
    await page.getByText("스튜디오 체험관", { exact: true }).waitFor();
    const cards = page.locator(".card").filter({has: page.locator(".sampleBadge")});
    assert.equal(await cards.count(), expected);
    assert.equal(await page.locator(".bookmark").count(), 0);
    await page.getByPlaceholder("스튜디오명, 지역, 컷 상품, 해시태그 검색").fill("결빛 37");
    await cards.filter({hasText:"결빛 37"}).click();
    const quote = page.locator(".trialQuote");
    await quote.waitFor();
    const confirm = quote.getByRole("button", { name: "모의 의뢰 확인" });
    assert.ok(await confirm.isDisabled());
    await quote.locator("select").selectOption("0");
    await quote.locator("input[type=number]").fill("10");
    await quote.locator("input[type=date]").fill("2030-05-01");
    assert.match(await quote.locator("output").innerText(), /220,000/);
    assert.match(await quote.innerText(), /2030-05-05/);
    await confirm.click();
    await quote.locator('p[role="status"]').waitFor();
    await quote.locator("input[type=number]").fill("1");
    assert.ok(await confirm.isDisabled());
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth > innerWidth), false);
    console.log(width, "PASS search, quote, delivery date and minimum quantity");
  }
  assert.deepEqual(writes, []);
  assert.deepEqual(errors, []);
  console.log("PASS no writes or browser errors");
} finally {
  await browser.close();
}
