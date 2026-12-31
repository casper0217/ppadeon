// 메인페이지의 '신규 입점 스튜디오' 섹션과 신규 입점 목록을 확인한다.
// SHOTS 폴더를 주면 화면을 저장한다.
import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import { mkdtemp, readFile, rm } from "node:fs/promises";
import { createServer } from "node:net";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { chromium } from "playwright-core";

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
const data = await mkdtemp(join(tmpdir(), "ppadeon-new-"));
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
  const fresh = studios
    .filter((s) => s.isNewStudio)
    .sort((a, b) => a.newStudioOrder - b.newStudioOrder);
  assert.equal(fresh.length, 10);
  browser = await chromium.launch({ channel: "msedge" });
  const errors = [];
  const watch = (page) => {
    page.on("pageerror", (e) => errors.push(e.message));
    page.on("response", (r) => {
      if (r.status() > 399 && !r.url().endsWith("/api/bookmark"))
        errors.push(r.url());
    });
    return page;
  };
  const parts = (page) => {
    const section = page.locator(".newStudios");
    return {
      section,
      cards: section.locator(".newStudioCard"),
      prev: section.getByRole("button", { name: "이전 신규 스튜디오" }),
      next: section.getByRole("button", { name: "다음 신규 스튜디오" }),
      more: section.getByRole("button", { name: "더보기" }),
    };
  };
  const home = async (page) => {
    await page.goto("/");
    const { section } = parts(page);
    await section.waitFor();
    await section.evaluate((el) =>
      scrollTo(0, el.getBoundingClientRect().top + scrollY - 130),
    );
    await page.waitForTimeout(300);
  };
  /** 화면에 온전히 보이는 카드의 순서 */
  const visible = (page) =>
    page.locator(".newStudios > ul").evaluate((ul) => {
      const box = ul.getBoundingClientRect();
      return [...ul.children].flatMap((li, i) => {
        const r = li.getBoundingClientRect();
        return r.left >= box.left - 1 && r.right <= box.right + 1 ? [i] : [];
      });
    });
  const shoot = async (page, name) => {
    if (!process.env.SHOTS) return;
    await page.waitForTimeout(500);
    await page.screenshot({ path: join(process.env.SHOTS, name + ".png") });
  };
  const box = (locator) => locator.boundingBox();

  const context = await browser.newContext({
    baseURL,
    viewport: { width: 1280, height: 900 },
  });
  const page = watch(await context.newPage());
  const { section, cards, prev, next, more } = parts(page);
  await home(page);

  // 1. 예전 섹션이 사라지고 같은 자리에 들어갔다.
  assert.equal(
    await page.getByText(/^(촬영 포트폴리오|SELECTED WORKS)$/).count(),
    0,
  );
  assert.equal(
    await page
      .locator(".edition > section")
      .last()
      .evaluate((el) => el.className),
    "newStudios",
  );

  // 2~7. 스튜디오, 사진, 상품 수, 소개글이 서버 자료와 같다.
  assert.equal(await cards.count(), 10);
  const seen = new Set();
  for (const [i, s] of fresh.entries()) {
    const card = await cards.nth(i).evaluate((el) => ({
      name: el.querySelector("strong").textContent,
      count: el.querySelector(".productCount").textContent.trim(),
      bio: el.querySelector(".newStudioBio").textContent,
      photos: [...el.querySelectorAll("img")].map(
        (img) => new URL(img.src).pathname,
      ),
      marks: el.querySelectorAll(".studioBookmark").length,
    }));
    assert.equal(card.name, s.name);
    assert.equal(card.bio, s.bio);
    assert.equal(card.marks, 1);
    const products = new Set(s.services.map((r) => r.specialty));
    assert.equal(products.size, s.services.length);
    assert.equal(card.count, "상품 " + products.size);
    const [a, b] = card.photos.map((src) => byUrl[src]);
    assert.equal(card.photos.length, 2);
    assert.equal(a.studio_id, b.studio_id);
    assert.notEqual(a.primary_label, b.primary_label);
    for (const [src, photo] of [
      [card.photos[0], a],
      [card.photos[1], b],
    ]) {
      assert.ok([s.cover, ...s.gallery].includes(src));
      assert.ok(photo.validation_passed && photo.is_available);
      assert.ok(!seen.has(photo.sha256));
      seen.add(photo.sha256);
    }
  }
  const shown = await page.locator(".edition .grid .card h3").allTextContents();
  assert.equal(shown.length, 4);
  for (const name of shown)
    assert.ok(!fresh.some((s) => s.name === name.trim()), name);

  // 배치
  const [first, second] = [await box(cards.nth(0)), await box(cards.nth(1))];
  const outer = await box(page.locator(".edition .grid"));
  near(first.x, outer.x);
  near(second.x + second.width, outer.x + outer.width);
  near(first.width, second.width);
  near(first.height, second.height);
  near(second.x - first.x - first.width, 30);
  const photos = await Promise.all(
    [0, 1, 2, 3].map((i) => box(section.locator(".focusPhoto").nth(i))),
  );
  for (const p of photos) {
    near(p.width / p.height, 0.8, 0.005);
    near(p.y, photos[0].y);
    near(p.width, photos[0].width);
  }
  near(photos[1].x - photos[0].x - photos[0].width, 7);
  const name = await box(cards.first().locator("strong"));
  const badge = await box(cards.first().locator(".productCount"));
  near(badge.x - name.x - name.width, 12);
  near(badge.y + badge.height / 2, name.y + name.height / 2);
  const styles = (locator, ...keys) =>
    locator.evaluate(
      (el, keys) => keys.map((k) => getComputedStyle(el)[k]),
      keys,
    );
  const same = async (mine, theirs, ...keys) =>
    assert.deepEqual(
      await styles(section.locator(mine).first(), ...keys),
      await styles(page.locator(theirs).first(), ...keys),
    );
  await same("h2", ".edition h2", "fontSize", "color", "fontWeight");
  await same("strong", ".edition .card h3", "color", "fontWeight");
  await same(".newStudioBio", ".edition .card > p", "color");
  await same(
    ".productCount",
    ".edition article .productCount",
    ...["backgroundColor", "color", "borderRadius", "fontSize"],
  );
  await same(".productCount b", ".edition article .productCount b", "color");
  await same(".round", ".edition .round", "borderColor", "borderRadius");
  assert.equal((await box(next)).width, 44);
  await page.mouse.move(5, 5);
  await shoot(page, "new-pc-basic");

  // 8. 마우스를 올린 사진 한 장에만 초점 효과가 나타난다.
  const effects = () =>
    section.locator(".focusPhoto").evaluateAll((els) =>
      els.slice(0, 4).map((el) => {
        const css = (s) => getComputedStyle(el.querySelector(s));
        return [
          +css(".viewfinder").opacity,
          +css(".focusFrame").opacity,
          +css(".cameraInfo").opacity,
          new DOMMatrix(css(".focusFrame").transform).a,
          new DOMMatrix(css("img").transform).a,
        ].join();
      }),
    );
  const off = "0,0,0,1.25,1";
  const on = "1,1,1,1,1.04";
  assert.deepEqual(await effects(), [off, off, off, off]);
  for (let i = 0; i < 4; i++) {
    const photo = section.locator(".focusPhoto").nth(i);
    const before = await box(section);
    await photo.hover();
    await page.waitForTimeout(600);
    assert.deepEqual(
      await effects(),
      [0, 1, 2, 3].map((j) => (i === j ? on : off)),
    );
    assert.deepEqual(await box(section), before);
    const outer = await box(photo);
    for (const part of [".focusFrame", ".focusCross"]) {
      const b = await box(photo.locator(part));
      near(b.x + b.width / 2, outer.x + outer.width / 2);
      near(b.y + b.height / 2, outer.y + outer.height / 2);
    }
    const info = await box(photo.locator(".cameraInfo"));
    near(outer.y + outer.height - info.y - info.height, 24);
    if (i === 2) await shoot(page, "new-pc-hover");
  }
  await cards.first().locator(".studioBookmark").hover();
  await page.waitForTimeout(600);
  assert.deepEqual(await effects(), [off, on, off, off]);
  console.log("PASS ten studios, layout and focus effect");

  // 9. 화살표는 두 곳씩 넘기고 양 끝에서 멈춘다. 높이는 변하지 않는다.
  await page.mouse.move(5, 5);
  const height = (await box(section)).height;
  assert.ok(await prev.isDisabled());
  for (let i = 1; i < 5; i++) {
    const began = Date.now();
    await next.click();
    await page.waitForFunction(
      (left) => {
        const ul = document.querySelector(".newStudios > ul");
        const step = ul.children[1].offsetLeft - ul.children[0].offsetLeft;
        return (
          Math.abs(ul.scrollLeft - left * step) < 1 &&
          !ul.style.scrollSnapType
        );
      },
      i * 2,
      { polling: "raf" },
    );
    const took = Date.now() - began;
    assert.ok(took >= 340 && took < 900, took + "ms");
    assert.deepEqual(await visible(page), [i * 2, i * 2 + 1]);
    near((await box(section)).height, height, 0.1);
    assert.equal(await prev.isDisabled(), false);
    for (const img of await cards.nth(i * 2).locator("img").all())
      assert.ok(await img.evaluate((el) => el.complete && el.naturalWidth));
    if (i === 1) await shoot(page, "new-pc-page2");
  }
  assert.ok(await next.isDisabled());
  // 빠르게 여러 번 눌러도 누른 만큼 넘어간다.
  await prev.click();
  await prev.click();
  await page.waitForTimeout(600);
  assert.deepEqual(await visible(page), [4, 5]);
  console.log("PASS arrows move two studios at a time");

  // 12. 사진, 이름, 상품 수, 소개글 어디를 눌러도 그 스튜디오로 간다.
  for (const part of [
    ...[".focusPhoto >> nth=0", ".focusPhoto >> nth=1"],
    ...["strong", ".productCount", ".newStudioBio"],
  ]) {
    await home(page);
    await cards.nth(1).locator(part).click();
    await page.locator(".studioHead h1").waitFor();
    assert.equal(new URL(page.url()).hash, "#" + fresh[1].id);
    assert.ok(
      (await page.locator(".studioHead h1").textContent()).includes(
        fresh[1].name,
      ),
    );
  }

  // 10. 더보기는 신규 입점 10곳만 보여 주고 새로고침해도 유지된다.
  await home(page);
  await more.click();
  const listed = page.locator(".studioSearch .grid article h3");
  const names = async () =>
    (await listed.allTextContents()).map((text) => text.trim());
  const wanted = fresh.map((s) => s.name);
  await listed.first().waitFor();
  assert.equal(new URL(page.url()).search, "?filter=new");
  assert.deepEqual(await names(), wanted);
  await page.reload();
  await listed.first().waitFor();
  assert.deepEqual(await names(), wanted);
  assert.equal(
    await page.locator(".studioSearch h2").textContent(),
    "신규 입점 스튜디오",
  );
  await shoot(page, "new-pc-list");
  await listed.nth(3).click();
  await page.locator(".studioHead h1").waitFor();
  await page.goBack();
  await listed.first().waitFor();
  assert.deepEqual(await names(), wanted);
  await page.getByRole("button", { name: "모든 필터 초기화" }).click();
  assert.equal(new URL(page.url()).search, "");
  assert.ok((await names()).length > 10);
  console.log("PASS open studios and the list of new studios");

  // 11. 북마크
  await home(page);
  await cards.first().locator(".studioBookmark").click();
  await page.waitForURL("**/login");
  const login = async (id) => {
    const done = await context.request.post("/api/auth", {
      data: { mode: "demo", id },
      headers: { "x-ppadeon": "web" },
    });
    assert.ok(done.ok());
    await page.goto("about:blank");
  };
  await login(1);
  await home(page);
  assert.equal(await section.locator(".studioBookmark").count(), 0);
  await login(9);
  // 브랜드는 첫 화면이 작업 화면이라 로고를 눌러 메인페이지로 간다.
  const brandHome = async () => {
    await page.goto("/explore");
    await page.locator("header .logo, header a, header button").first().click();
    await section.waitFor();
    await section.scrollIntoViewIfNeeded();
  };
  await brandHome();
  const save = cards.nth(0).locator(".studioBookmark");
  const pressed = () => save.getAttribute("aria-pressed");
  assert.equal(await pressed(), "false");
  const press = () =>
    Promise.all([page.waitForResponse("**/api/bookmark"), save.click()]);
  await press();
  assert.equal(await pressed(), "true");
  assert.ok(await section.isVisible());
  await brandHome();
  assert.equal(await pressed(), "true");
  await page.goto("/saved");
  await page.getByRole("heading", { name: fresh[0].name }).waitFor();
  await brandHome();
  await page.route("**/api/bookmark", (route) =>
    route.fulfill({ status: 500, json: { detail: "저장하지 못했습니다." } }),
  );
  await press();
  await page.getByText("저장하지 못했습니다.").waitFor();
  assert.equal(await pressed(), "true");
  await page.unroute("**/api/bookmark");
  await press();
  assert.equal(await pressed(), "false");
  console.log("PASS save, undo and failed save");

  // 13. 태블릿과 휴대폰
  for (const [label, width, height, size, touch] of [
    ["tablet", 820, 1100, 2, true],
    ["narrow", 700, 1000, 1, true],
    ["mobile", 390, 844, 1, true],
    ["small", 360, 740, 1, true],
  ]) {
    const device = await browser.newContext({
      baseURL,
      viewport: { width, height },
      hasTouch: touch,
      isMobile: touch,
      deviceScaleFactor: width < 500 ? 2 : 1,
    });
    const p = watch(await device.newPage());
    const phone = parts(p);
    await home(p);
    assert.equal((await visible(p)).length, size, label);
    assert.ok(
      await p.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth,
      ),
    );
    assert.ok(await phone.more.isVisible());
    if (label === "tablet" || label === "mobile") await shoot(p, "new-" + label);
    if (width < 500) {
      const [a, b] = [0, 1].map((i) =>
        phone.cards.first().locator(".focusPhoto").nth(i),
      );
      const [x, y] = [await box(a), await box(b)];
      near(y.x - x.x - x.width, 6);
      near(x.y, y.y);
      const font = (s) =>
        phone.cards
          .first()
          .locator(s)
          .evaluate((el) => getComputedStyle(el).fontSize);
      assert.equal(await font("strong"), "18px");
      assert.equal(await font(".newStudioBio"), "14px");
      // 손가락으로 밀면 한 곳씩 넘어간다.
      const cdp = await device.newCDPSession(p);
      const touch = (type, at) =>
        cdp.send("Input.dispatchTouchEvent", {
          type,
          touchPoints: at === undefined ? [] : [{ x: at, y: x.y + 60 }],
        });
      await touch("touchStart", width * 0.8);
      for (let at = 0.78; at > 0.2; at -= 0.03) {
        await touch("touchMove", width * at);
        await p.waitForTimeout(12);
      }
      await touch("touchEnd");
      await p.waitForTimeout(700);
      assert.deepEqual(await visible(p), [1]);
      assert.equal(await phone.prev.isDisabled(), false);
    }
    await phone.next.tap();
    await p.waitForTimeout(600);
    const at = (await visible(p))[0];
    assert.equal(at, width < 500 ? 2 : size);
    await phone.cards.nth(at).locator(".focusPhoto").first().tap();
    await p.locator(".studioHead h1").waitFor();
    assert.equal(new URL(p.url()).hash, "#" + fresh[at].id);
    await p.goBack();
    await phone.section.waitFor();
    await p.waitForTimeout(500);
    for (const o of await phone.section
      .locator(".viewfinder")
      .evaluateAll((els) => els.map((el) => getComputedStyle(el).opacity)))
      assert.equal(o, "0");
    await device.close();
  }
  assert.deepEqual(errors, []);
  console.log("PASS tablet, phone and swipe");
} finally {
  await browser?.close();
  server.kill();
  await rm(data, { recursive: true, force: true }).catch(() => {});
}
