// 스튜디오 상세 페이지의 '함께 보면 좋은 스튜디오' 카드와 카메라 초점 효과를 확인한다.
// SHOTS 폴더를 주면 화면을 저장한다.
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
const port = await new Promise((resolve) => {
  const s = createServer().listen(0, "127.0.0.1", () => {
    const { port } = s.address();
    s.close(() => resolve(port));
  });
});
const data = await mkdtemp(join(tmpdir(), "ppadeon-recommend-"));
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
  const { studios } = await (await fetch(baseURL + "/api/state")).json();
  const byName = Object.fromEntries(studios.map((s) => [s.name, s]));
  const bag = byName["레더 앤 라이트"];
  browser = await chromium.launch({ channel: "msedge" });
  const context = await browser.newContext({
    baseURL,
    viewport: { width: 1280, height: 900 },
  });
  const page = await context.newPage();
  const errors = [];
  page.on("pageerror", (e) => errors.push(e.message));
  const cards = page.locator(".recommendCard");
  const visit = async (id, p = page) => {
    await p.goto("about:blank");
    await p.goto("/studios#" + id);
    await p.locator(".recommend").scrollIntoViewIfNeeded();
    await p.locator(".focusPhoto img").first().waitFor();
  };
  const shoot = async (p, name) => {
    if (!process.env.SHOTS) return;
    await p.locator(".recommend").evaluate((el) => {
      const top = el.getBoundingClientRect().top + scrollY - 110;
      scrollTo({ top, behavior: "instant" });
    });
    await p.waitForTimeout(600);
    await p.screenshot({ path: join(process.env.SHOTS, name + ".png") });
  };

  // 46곳 모두: 자기 자신을 뺀 서로 다른 3곳과 그 스튜디오의 확인된 사진
  for (const studio of studios) {
    await visit(studio.id);
    const list = await cards.evaluateAll((els) =>
      els.map((el) => ({
        name: el.querySelector("b").textContent,
        meta: el.querySelector(".recommendMeta").textContent,
        src: new URL(el.querySelector("img").src).pathname,
      })),
    );
    assert.equal(list.length, 3, studio.name);
    assert.equal(new Set(list.map((c) => c.name)).size, 3);
    assert.equal(new Set(list.map((c) => c.src)).size, 3);
    const mine = byUrl[studio.cover].studio_id;
    for (const { name, meta, src } of list) {
      const s = byName[name];
      const photo = byUrl[src];
      assert.notEqual(name, studio.name);
      assert.ok([s.cover, ...s.gallery].includes(src));
      assert.ok(photo.is_available && photo.studio_id !== mine);
      assert.equal(photo.primary_label, "기획전컷");
      assert.equal(
        meta,
        `${s.city} ·  ${s.savedCount.toLocaleString("ko-KR")}`,
      );
      // 같은 대분류가 충분하므로 다른 분야는 추천하지 않는다.
      assert.equal(s.category.split(" ")[0], studio.category.split(" ")[0]);
    }
  }
  console.log("PASS 46 studios recommend 3 others with their own photos");

  // 배치와 글자
  await visit(bag.id);
  const box = (locator) => locator.boundingBox();
  const boxes = await Promise.all([0, 1, 2].map((i) => box(cards.nth(i))));
  const photos = await Promise.all(
    [0, 1, 2].map((i) => box(cards.nth(i).locator(".focusPhoto"))),
  );
  const names = await Promise.all(
    [0, 1, 2].map((i) => box(cards.nth(i).locator("b"))),
  );
  for (const i of [1, 2]) {
    near(boxes[i].y, boxes[0].y);
    near(boxes[i].width, boxes[0].width);
    near(boxes[i].x - boxes[i - 1].x - boxes[i - 1].width, 24);
    near(photos[i].height, photos[0].height);
    near(names[i].y, names[0].y);
  }
  near(photos[0].width / photos[0].height, 1.5, 0.01);
  const wrap = await box(page.locator(".studioPage"));
  near(boxes[0].x, wrap.x);
  near(boxes[2].x + boxes[2].width, wrap.x + wrap.width);
  const style = (locator, ...keys) =>
    locator.evaluate(
      (el, keys) => keys.map((k) => getComputedStyle(el)[k]),
      keys,
    );
  assert.deepEqual(
    await style(page.locator(".recommend h2"), "fontSize", "fontWeight"),
    ["24px", "700"],
  );
  assert.deepEqual(
    await style(cards.first().locator("b"), "fontSize", "fontWeight", "color"),
    ["19px", "700", "rgb(25, 31, 40)"],
  );
  assert.deepEqual(
    await style(
      cards.first().locator(".recommendMeta"),
      ...["fontSize", "fontWeight", "color"],
    ),
    ["15px", "400", "rgb(119, 119, 119)"],
  );
  // 저장 수는 글자 대신 북마크 아이콘으로 알리고, 화면 낭독기에는 이름을 남긴다.
  assert.equal(
    await cards.first().locator(".recommendMeta svg[aria-label=저장됨]").count(),
    1,
  );
  await page.mouse.move(5, 5);
  await shoot(page, "pc-basic");

  // 마우스를 올린 카드에서만 초점이 맞춰지고 배치는 움직이지 않는다.
  const effect = (i) =>
    cards.nth(i).evaluate((el) => {
      const get = (s) => getComputedStyle(el.querySelector(s));
      return {
        overlay: +get(".viewfinder").opacity,
        frame: +get(".focusFrame").opacity,
        info: +get(".cameraInfo").opacity,
        scale: new DOMMatrix(get(".focusFrame").transform).a,
        zoom: new DOMMatrix(get("img").transform).a,
      };
    });
  const off = { overlay: 0, frame: 0, info: 0, scale: 1.25, zoom: 1 };
  const on = { overlay: 1, frame: 1, info: 1, scale: 1, zoom: 1.04 };
  for (const i of [0, 1, 2]) {
    const before = [await box(cards.nth(i)), await box(cards.nth(i).locator("b"))];
    await cards.nth(i).locator(".focusPhoto").hover();
    await page.waitForTimeout(600);
    for (const j of [0, 1, 2])
      assert.deepEqual(await effect(j), i === j ? on : off);
    assert.deepEqual(
      [await box(cards.nth(i)), await box(cards.nth(i).locator("b"))],
      before,
    );
    const photo = await box(cards.nth(i).locator(".focusPhoto"));
    for (const part of [".focusFrame", ".focusCross"]) {
      const b = await box(cards.nth(i).locator(part));
      near(b.x + b.width / 2, photo.x + photo.width / 2);
      near(b.y + b.height / 2, photo.y + photo.height / 2);
      if (part === ".focusFrame") {
        assert.ok(b.width / photo.width >= 0.28 && b.width / photo.width <= 0.32);
        assert.ok(b.height / photo.height >= 0.42 && b.height / photo.height <= 0.5);
      }
    }
  }
  await cards.nth(1).locator(".focusPhoto").hover();
  await shoot(page, "pc-hover");
  await page.mouse.move(5, 5);
  await page.waitForTimeout(600);
  assert.deepEqual(await effect(1), off);
  // 이름 위에서는 효과가 켜지지 않고, 키보드로 고르면 켜진다.
  await cards.nth(0).locator("b").hover();
  await page.waitForTimeout(500);
  assert.deepEqual(await effect(0), off);
  await page.mouse.move(5, 5);
  await page.locator(".recommend h2").click();
  await page.keyboard.press("Tab");
  await page.waitForTimeout(600);
  assert.deepEqual(await effect(0), on);
  assert.notEqual(
    (await style(cards.nth(0).locator(".recommendLink"), "outlineStyle"))[0],
    "none",
  );
  console.log("PASS layout, text and focus effect");

  // 카드를 누르면 그 스튜디오로 이동한다.
  const target = await cards.nth(1).locator("b").textContent();
  await cards.nth(1).locator(".focusPhoto").click();
  await page.locator(".studioHead h1").filter({ hasText: target }).waitFor();
  assert.equal(new URL(page.url()).hash, "#" + byName[target].id);

  // 로그인하지 않으면 저장 대신 로그인 화면으로 간다.
  await visit(bag.id);
  await cards.first().locator(".studioBookmark").click();
  await page.waitForURL("**/login");

  // 브랜드 계정: 이동 없이 바로 저장되고 새로고침해도 남는다.
  const login = async (id) => {
    const done = await context.request.post("/api/auth", {
      data: { mode: "demo", id },
      headers: { "x-ppadeon": "web" },
    });
    assert.ok(done.ok());
    await visit(bag.id);
  };
  // 스튜디오 계정은 저장할 수 없으므로 북마크가 없다.
  await login(1);
  assert.equal(await page.locator(".studioBookmark").count(), 0);
  await login(9);
  const card = cards.first();
  const save = card.locator(".studioBookmark");
  const name = await card.locator("b").textContent();
  const count = async () =>
    Number(
      (await card.locator(".recommendMeta").textContent())
        .split("· ")[1]
        .replace(/,/g, ""),
    );
  if ((await save.getAttribute("aria-pressed")) === "true") {
    await save.click();
    await page.waitForLoadState("networkidle");
  }
  const start = await count();
  let sent = 0;
  await page.route("**/api/bookmark", async (route) => {
    sent++;
    await new Promise((done) => setTimeout(done, 500));
    await route.continue();
  });
  await save.click();
  // 응답을 기다리는 동안 이미 바뀌어 있고, 연달아 눌러도 한 번만 저장한다.
  assert.equal(await count(), start + 1);
  assert.equal(await save.getAttribute("aria-pressed"), "true");
  await Promise.all([
    page.waitForResponse("**/api/bookmark"),
    save.click(),
  ]);
  await page.waitForTimeout(200);
  assert.equal(sent, 1);
  assert.equal(await count(), start + 1);
  assert.equal(new URL(page.url()).hash, "#" + bag.id);
  await shoot(page, "pc-saved");
  await page.unroute("**/api/bookmark");
  await page.reload();
  await card.waitFor();
  assert.equal(await card.locator("b").textContent(), name);
  assert.equal(await save.getAttribute("aria-pressed"), "true");
  assert.equal(await count(), start + 1);
  // 저장하지 못하면 원래대로 돌아간다.
  await page.route("**/api/bookmark", (route) =>
    route.fulfill({ status: 500, json: { detail: "저장하지 못했습니다." } }),
  );
  await save.click();
  await page.getByText("저장하지 못했습니다.").waitFor();
  assert.equal(await save.getAttribute("aria-pressed"), "true");
  assert.equal(await count(), start + 1);
  await page.unroute("**/api/bookmark");
  await Promise.all([
    page.waitForResponse("**/api/bookmark"),
    save.click(),
  ]);
  assert.equal(await count(), start);
  assert.equal(await save.getAttribute("aria-pressed"), "false");
  console.log("PASS open, save, reload, undo and failed save");

  // 태블릿은 3열, 휴대폰은 옆으로 넘기기
  const fits = (p) =>
    p.evaluate(() => document.documentElement.scrollWidth <= innerWidth);
  await page.setViewportSize({ width: 820, height: 1100 });
  await visit(bag.id);
  const tablet = await Promise.all([0, 1, 2].map((i) => box(cards.nth(i))));
  near(tablet[2].y, tablet[0].y);
  near(tablet[1].x - tablet[0].x - tablet[0].width, 16);
  assert.ok(await fits(page));
  await shoot(page, "tablet");
  for (const width of [360, 390, 430]) {
    const phone = await browser.newContext({
      baseURL,
      viewport: { width, height: 844 },
      hasTouch: true,
      isMobile: true,
    });
    const p = await phone.newPage();
    p.on("pageerror", (e) => errors.push(e.message));
    await visit(bag.id, p);
    const first = await box(p.locator(".recommendCard").first());
    const gap = 16;
    const shown = 1 + (width - first.x - first.width - gap) / first.width;
    assert.ok(shown >= 1.2 && shown <= 1.4, `${width}px: ${shown}`);
    assert.ok(await fits(p));
    if (width === 390) await shoot(p, "mobile");
    const list = p.locator(".recommend ul");
    await list.evaluate((el) => el.scrollBy({ left: 200 }));
    await p.waitForTimeout(700);
    const second = await box(p.locator(".recommendCard").nth(1));
    near(second.x, first.x, 2);
    // 누르고 돌아와도 초점 화면이 남지 않는다.
    await p.locator(".focusPhoto").nth(1).tap();
    await p.locator(".studioHead h1").waitFor();
    await p.goBack();
    await p.locator(".focusPhoto").first().waitFor();
    await p.waitForTimeout(500);
    for (const o of await p
      .locator(".viewfinder")
      .evaluateAll((els) => els.map((el) => getComputedStyle(el).opacity)))
      assert.equal(o, "0");
    await phone.close();
  }
  assert.deepEqual(errors, []);
  console.log("PASS tablet, phone and touch");
} finally {
  await browser?.close();
  server.kill();
  await rm(data, { recursive: true, force: true }).catch(() => {});
}
