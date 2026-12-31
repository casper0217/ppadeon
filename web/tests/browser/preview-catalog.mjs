// Read-only smoke test. Block any attempted writes, including accidental live orders.
import { chromium } from "playwright-core";
import assert from "node:assert/strict";
const baseURL = process.env.PPA_PREVIEW_URL || "http://127.0.0.1:8715";
const expected = process.env.PPA_EXPECT_STUDIOS;
const browser = await chromium.launch({ channel: "msedge", headless: true });
try {
  const page = await browser.newPage({ baseURL });
  const errors = [],
    writes = [];
  page.on("pageerror", (e) => errors.push(e.name));
  await page.route("**/*", (route) => {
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
  assert.ok(!("examples" in state));
  assert.ok(state.studios.every((s) => s.id > 0 && !s.isFictional));
  if (expected) assert.equal(state.studios.length, Number(expected));
  const codes = state.studios.map((s) => s.portfolioCode).filter(Boolean);
  assert.equal(new Set(codes).size, codes.length);

  async function noExamples() {
    assert.equal(
      await page.locator(".photoExamples, .groupLooks img").count(),
      0,
    );
    assert.equal(
      await page
        .getByText(/체험관 보기|스튜디오 체험관|분야별 촬영 예시/)
        .count(),
      0,
    );
  }
  async function checkGuide() {
    await page.goto("/guide");
    await page.locator(".gstage").waitFor();
    const images = page.locator(".gphoto img, .shootingType img");
    const seen = new Set();
    for (const role of await page.locator(".groles button").all()) {
      await role.click();
      const steps = await page.locator(".gnav button").all();
      assert.equal(steps.length, 5);
      for (const step of steps) {
        await step.click();
        const paths = await images.evaluateAll((list) =>
          Promise.all(
            list.map(async (image) => {
              // 화면 밖 사진은 나중에 불러오므로 확인 전에 바로 불러오게 한다.
              image.loading = "eager";
              await image.decode();
              return new URL(image.src).pathname;
            }),
          ),
        );
        // 단계 사진 1장과 촬영 용어 사진 9장
        assert.equal(paths.length, 10);
        for (const path of paths) {
          assert.match(
            path,
            /^\/photos\/samples\/[AKMOPW]\d{2}_(0[1-5]_\w+|[A-Z]{2}_001)\.webp$/,
          );
          seen.add(path);
        }
        assert.ok(
          await page.evaluate(
            () => document.documentElement.scrollWidth <= innerWidth,
          ),
        );
      }
    }
    assert.equal(seen.size, 14);
  }
  for (const width of [1366, 390]) {
    await page.setViewportSize({ width, height: 900 });
    await page.goto("/");
    await page.locator(".shortcuts").waitFor();
    await noExamples();
    await checkGuide();
    await page.goto("/explore");
    const search = page.locator(".search input");
    await search.waitFor();
    await noExamples();
    const cards = page.locator(".card");
    assert.equal(await cards.count(), state.studios.length);
    assert.equal(
      await page.evaluate(
        () => document.documentElement.scrollWidth > innerWidth,
      ),
      false,
    );
    await search.fill("no-such-studio-913205");
    await page.locator(".empty").waitFor();
    await noExamples();
    if (codes.length) {
      const code = codes.includes("A01") ? "A01" : codes[0];
      const studio = state.studios.find((s) => s.portfolioCode === code);
      await search.fill(code);
      assert.equal(await cards.count(), 1);
      await cards.first().click();
      await page.locator(".studioHead h1").waitFor();
      assert.equal(
        await page.locator(".studioHead h1").innerText(),
        studio.name,
      );
    }
    console.log(
      width,
      "PASS member studios",
      state.studios.length,
      "portfolio codes",
      codes.length,
    );
  }
  assert.deepEqual(writes, []);
  assert.deepEqual(errors, []);
  console.log("PASS no writes or browser errors");
} finally {
  await browser.close();
}
