// 이용 가이드의 촬영 용어 9가지 사진, 배치, 확대 화면을 확인한다.
// SHOTS 폴더를 주면 화면을 저장한다.
import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import { mkdtemp, readFile, rm } from "node:fs/promises";
import { createServer } from "node:net";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { chromium } from "playwright-core";

const names = [
  ...["제품 단독컷", "바닥컷", "옷걸이컷"],
  ...["마네킹컷", "고스트컷", "모델컷"],
  ...["디테일컷", "연출컷", "기획전컷"],
];
const byUrl = Object.fromEntries(
  JSON.parse(
    await readFile(new URL("../../backend/images.json", import.meta.url)),
  ).map((r) => [r.image_url, r]),
);
const port = await new Promise((resolve) => {
  const s = createServer().listen(0, "127.0.0.1", () => {
    const { port } = s.address();
    s.close(() => resolve(port));
  });
});
const data = await mkdtemp(join(tmpdir(), "ppadeon-terms-"));
const server = spawn(
  process.env.PYTHON || "python",
  ["-m", "uvicorn", "server:app", "--port", String(port)],
  { env: { ...process.env, PPA_DEMO: "1", PPA_DATA: data }, stdio: "ignore" },
);
const baseURL = `http://127.0.0.1:${port}`;
const near = (a, b, by = 1) => assert.ok(Math.abs(a - b) <= by, `${a} != ${b}`);
let browser;
try {
  for (let i = 0; ; i++) {
    try {
      await fetch(baseURL + "/api/state");
      break;
    } catch (error) {
      if (i > 100) throw error;
      await new Promise((done) => setTimeout(done, 200));
    }
  }
  browser = await chromium.launch({ channel: "msedge" });
  const errors = [];
  for (const [name, width, height, columns, gap, title, text] of [
    ["pc", 1280, 900, 3, [24, 40], 21, 15],
    ["tablet", 820, 1100, 3, [24, 40], 21, 15],
    ["mobile", 390, 844, 2, [14, 16], 17, 14],
    ["small", 360, 740, 2, [14, 16], 17, 14],
  ]) {
    const page = await browser.newPage({
      baseURL,
      viewport: { width, height },
      deviceScaleFactor: columns === 2 ? 2 : 1,
    });
    page.on("pageerror", (e) => errors.push(e.message));
    page.on("response", (r) => r.status() > 399 && errors.push(r.url()));
    const shoot = async (target, file) => {
      if (process.env.SHOTS && name !== "small")
        await target.screenshot({
          path: join(process.env.SHOTS, `terms-${name}-${file}.png`),
        });
    };
    await page.goto("/guide");
    const cards = page.locator(".shootingType");
    await cards.first().waitFor();
    assert.deepEqual(await cards.locator("h3").allTextContents(), names);

    const seen = [];
    for (let i = 0; i < 9; i++) {
      const card = cards.nth(i);
      await card.scrollIntoViewIfNeeded();
      const img = card.locator("img");
      await img.evaluate((el) => el.decode());
      seen.push(
        await card.evaluate((el) => {
          const img = el.querySelector("img");
          const box = (s) => {
            const r = el.querySelector(s).getBoundingClientRect();
            return [r.x, r.y + scrollY, r.width, r.height];
          };
          const css = (s) => getComputedStyle(el.querySelector(s));
          return {
            src: new URL(img.src).pathname,
            alt: img.alt,
            size: [img.naturalWidth, img.naturalHeight],
            fit: css("img").objectFit,
            photo: box("button"),
            h3: box("h3"),
            p: box("p"),
            fonts: [css("h3").fontSize, css("p").fontSize],
            lines: box("p")[3] / parseFloat(css("p").lineHeight),
          };
        }),
      );
    }
    // 라벨 자료와 사진이 맞고 중복이 없다.
    const records = seen.map((s) => byUrl[s.src]);
    records.forEach((r, i) => {
      assert.equal(r.primary_label, names[i]);
      assert.ok(r.is_available && r.validation_passed);
      assert.deepEqual(r.secondary_labels, []);
      assert.ok(seen[i].alt);
    });
    assert.equal(new Set(records.map((r) => r.sha256)).size, 9);
    assert.equal(records[3].pair_id, records[4].pair_id);
    assert.ok(records[3].pair_id);
    // 같은 크기의 4:5 칸에 놓이고, 원본이 잘리지 않는다.
    seen.forEach((s, i) => {
      const [x, y, w, h] = s.photo;
      near(w / h, 0.8, 0.005);
      near(w, seen[0].photo[2]);
      near(s.h3[0], x);
      near(s.p[0], x);
      assert.deepEqual(s.fonts, [title + "px", text + "px"]);
      if (columns === 3) assert.ok(s.lines <= 2.05, names[i]);
      if (s.fit === "cover") near(s.size[0] / s.size[1], 0.8, 0.005);
      else assert.equal(names[i], "기획전컷");
      if (i % columns) {
        near(y, seen[i - 1].photo[1]);
        near(x - seen[i - 1].photo[0] - w, gap[0]);
      }
      if (i >= columns) assert.ok(y > seen[i - columns].p[1]);
    });
    assert.ok(
      await page.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth,
      ),
    );
    // 섹션 전체를 찍을 때 화면을 따라다니는 메뉴가 겹치지 않게 한다.
    await page
      .locator("header")
      .first()
      .evaluate((el) => (el.style.position = "static"));
    await shoot(page.locator(".shootingTypes"), "all");

    if (columns === 3) {
      const before = await cards.first().boundingBox();
      await cards.first().locator("button").hover();
      await page.waitForTimeout(400);
      const zoom = await cards
        .first()
        .locator("img")
        .evaluate((el) => new DOMMatrix(getComputedStyle(el).transform).a);
      near(zoom, 1.03, 0.001);
      near((await cards.first().boundingBox()).height, before.height, 0.1);
    }

    // 확대, 넘기기, 비교, 닫기
    const dialog = page.locator(".shootingViewer");
    const shown = dialog.locator("h3");
    const next = dialog.getByRole("button", { name: "다음 사진" });
    await cards.first().locator("button").click();
    await dialog.waitFor();
    const place = await next.boundingBox();
    for (let i = 0; i < 9; i++) {
      assert.equal(await shown.textContent(), names[i]);
      const img = dialog.locator("img");
      await img.evaluate((el) => el.decode());
      assert.equal(
        await img.evaluate((el) => new URL(el.src).pathname),
        seen[i].src,
      );
      assert.equal(
        await img.evaluate((el) => getComputedStyle(el).objectFit),
        "contain",
      );
      assert.ok(await dialog.getByText("AI로 만든 예시 사진").isVisible());
      assert.equal(
        await dialog.locator(".shootingPair").count(),
        i === 3 || i === 4 ? 1 : 0,
      );
      const now = await next.boundingBox();
      near(now.x, place.x);
      near(now.y, place.y);
      const box = await dialog.boundingBox();
      assert.ok(box.y >= 0 && box.y + box.height <= height + 1);
      await next.click();
    }
    assert.equal(await shown.textContent(), names[0]);
    await dialog.getByRole("button", { name: "이전 사진" }).click();
    assert.equal(await shown.textContent(), names[8]);
    await shoot(page, "campaign");
    await page.keyboard.press("ArrowRight");
    assert.equal(await shown.textContent(), names[0]);
    await page.keyboard.press("Escape");
    assert.equal(await dialog.isVisible(), false);
    await cards.nth(3).locator("button").click();
    await shoot(page, "mannequin");
    await dialog.getByRole("button", { name: "고스트컷" }).click();
    assert.equal(await shown.textContent(), "고스트컷");
    // 버튼 색이 바뀌는 시간을 기다린다.
    await page.waitForTimeout(300);
    await shoot(page, "ghost");
    await dialog.getByRole("button", { name: "마네킹컷" }).click();
    assert.equal(await shown.textContent(), "마네킹컷");
    await dialog.getByRole("button", { name: "닫기" }).click();
    assert.equal(await dialog.isVisible(), false);
    // 닫으면 누른 카드로 초점이 돌아온다.
    assert.ok(
      await cards
        .nth(3)
        .locator("button")
        .evaluate((el) => el === document.activeElement),
    );
    await page.close();
    console.log(`PASS ${name} 9 terms, layout and viewer`);
  }
  assert.deepEqual(errors, []);
} finally {
  await browser?.close();
  server.kill();
  await rm(data, { recursive: true, force: true }).catch(() => {});
}
