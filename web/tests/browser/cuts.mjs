// 스튜디오 46곳의 상품과 사진이 통합 목록(images.json)과 같은지 PC와 모바일에서 확인한다.
import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import { mkdtemp, readFile, rm } from "node:fs/promises";
import { createServer } from "node:net";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { chromium } from "playwright-core";

const images = JSON.parse(
  await readFile(new URL("../../backend/images.json", import.meta.url)),
);
const byUrl = Object.fromEntries(images.map((r) => [r.image_url, r]));
const open = images.filter((r) => r.is_available);
const CUTS = JSON.parse(
  await readFile(new URL("../../backend/cut-types.json", import.meta.url)),
).map((c) => c.name);

const port = await new Promise((resolve) => {
  const s = createServer().listen(0, "127.0.0.1", () => {
    const { port } = s.address();
    s.close(() => resolve(port));
  });
});
const data = await mkdtemp(join(tmpdir(), "ppadeon-cuts-"));
const server = spawn(
  process.env.PYTHON || "python",
  ["-m", "uvicorn", "server:app", "--port", String(port)],
  { env: { ...process.env, PPA_DEMO: "1", PPA_DATA: data }, stdio: "ignore" },
);
const url = `http://127.0.0.1:${port}`;
let browser;
try {
  for (let i = 0; ; i++) {
    try {
      await fetch(url + "/api/state");
      break;
    } catch (error) {
      if (i > 100) throw error;
      await new Promise((done) => setTimeout(done, 200));
    }
  }
  const { studios } = await (await fetch(url + "/api/state")).json();
  assert.equal(studios.length, 46);
  browser = await chromium.launch({ channel: "msedge" });
  const seen = {};
  for (const [device, viewport] of [
    ["PC", { width: 1366, height: 900 }],
    ["모바일", { width: 390, height: 844 }],
  ]) {
    const page = await browser.newPage({ viewport, baseURL: url });
    const bad = [];
    page.on("pageerror", (e) => bad.push(e.message));
    page.on("response", (r) => {
      if (r.status() >= 400) bad.push(r.status() + " " + r.url());
    });
    const sources = (selector) =>
      page.locator(selector).evaluateAll((list) =>
        Promise.all(
          list.map(async (img) => {
            img.loading = "eager";
            await img.decode();
            return new URL(img.src).pathname;
          }),
        ),
      );
    const expand = async () => {
      const more = page.locator(".moreResults");
      while (await more.isVisible()) await more.click();
    };
    const shown = (seen[device] = {});

    // 목록: 컷 종류를 고르면 대표 컷이 같은 사진만 나온다.
    await page.goto("/explore");
    await page.locator(".cutTabs button").first().waitFor();
    assert.deepEqual(
      (await page.locator(".cutTabs button").allTextContents()).map((t) =>
        t.replace(/\s*\d+$/, ""),
      ),
      CUTS,
    );
    for (const cut of CUTS) {
      const button = page.locator(".cutTabs button").filter({ hasText: cut });
      await button.click();
      const expected = open.filter((r) => r.primary_label === cut);
      await expand();
      const got = await sources(".cutGrid:not(.relatedGrid) .card img");
      assert.deepEqual(got.sort(), expected.map((r) => r.image_url).sort());
      await button.click();
    }
    await page.locator(".search input").fill("옷걸이 컷");
    await expand();
    assert.equal(
      await page.locator(".cutGrid:not(.relatedGrid) .card").count(),
      open.filter((r) => r.cut_type === "hanger").length,
    );
    await page.locator(".search input").fill("");
    // 카드에는 미분류 사진이 나오지 않는다.
    for (const src of await sources(".card img"))
      assert.ok(byUrl[src].is_available, src);

    for (const studio of studios) {
      const code = byUrl[studio.cover].studio_id;
      const own = open.filter((r) => r.studio_id === code);
      await page.goto("about:blank");
      await page.goto("/studios#" + studio.id);
      await page.locator(".studioHead h1").waitFor();
      const products = await page
        .locator(".products li")
        .evaluateAll((list) =>
          list.map((li) => [
            li.querySelector("b").textContent,
            new URL(li.querySelector("img").src).pathname,
          ]),
        );
      assert.equal(products.length, studio.services.length, studio.name);
      // 한 사진이 서로 다른 상품에 쓰이지 않는다.
      assert.equal(new Set(products.map((p) => p[1])).size, products.length);
      for (const [name, src] of products) {
        const { studio_id, primary_label } = byUrl[src];
        assert.deepEqual([studio_id, primary_label], [code, name]);
      }
      await sources(".products img");
      for (let i = 0; i < products.length; i++) {
        await page.goto("about:blank");
        await page.goto(`/product#${studio.id}-${i + 1}`);
        await page.locator(".gallery img").first().waitFor();
        const photos = await sources(".gallery img, .cutList img");
        for (const src of photos) {
          const { studio_id, primary_label } = byUrl[src];
          assert.deepEqual([studio_id, primary_label], [code, products[i][0]]);
        }
      }
      await page.goto("about:blank");
      await page.goto("/studios#" + studio.id);
      await page.getByRole("tab", { name: "컷 예시" }).click();
      const photos = await sources(".cutList img");
      assert.deepEqual([...photos].sort(), own.map((r) => r.image_url).sort());
      assert.ok(
        await page.evaluate(
          () => document.documentElement.scrollWidth <= innerWidth + 1,
        ),
      );
      shown[code] = { products, photos };
    }
    assert.deepEqual(bad, []);
    console.log(
      "PASS",
      device,
      Object.values(shown).flatMap((s) => s.products).length,
      "products",
      Object.values(shown).flatMap((s) => s.photos).length,
      "photos",
    );
    await page.close();
  }
  assert.deepEqual(seen["PC"], seen["모바일"]);
  assert.deepEqual(
    seen["PC"].M05.products.map((p) => p[0]),
    ["옷걸이컷", "고스트컷"],
  );
  console.log("PASS same photos on PC and mobile, no 404 or browser error");
} finally {
  await browser?.close();
  server.kill();
  await rm(data, { recursive: true, force: true }).catch(() => {});
}
