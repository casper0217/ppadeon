// 스튜디오가 입점할 때 적은 해시태그로 추천하는지 확인한다.
// SHOTS 폴더를 주면 화면을 저장한다.
import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import { mkdtemp, readFile, rm } from "node:fs/promises";
import { createServer } from "node:net";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { chromium } from "playwright-core";

const groups = JSON.parse(
  await readFile(new URL("../../backend/tag-groups.json", import.meta.url)),
);
const port = await new Promise((resolve) => {
  const s = createServer().listen(0, "127.0.0.1", () => {
    const { port } = s.address();
    s.close(() => resolve(port));
  });
});
const data = await mkdtemp(join(tmpdir(), "ppadeon-tags-"));
const server = spawn(
  process.env.PYTHON || "python",
  ["-m", "uvicorn", "server:app", "--port", String(port)],
  { env: { ...process.env, PPA_DEMO: "1", PPA_DATA: data }, stdio: "ignore" },
);
const baseURL = `http://127.0.0.1:${port}`;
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
  const rawTags = (s) => (s.services || []).flatMap((r) => r.tags || []);
  /** 그 묶음의 말이 든 해시태그를 실제로 적은 스튜디오 */
  const has = (s, group) =>
    rawTags(s).some((t) =>
      groups.find((g) => g.name === group).words.some((w) => t.includes(w)),
    );
  const matching = (group) =>
    studios.filter((s) => has(s, group)).map((s) => s.name).sort();

  browser = await chromium.launch({ channel: "msedge" });
  const errors = [];
  const context = await browser.newContext({
    baseURL,
    viewport: { width: 1440, height: 900 },
  });
  const page = await context.newPage();
  page.on("pageerror", (e) => errors.push(e.message));
  const shoot = async (p, name, locator) => {
    if (!process.env.SHOTS) return;
    await (locator || p).screenshot({
      path: join(process.env.SHOTS, `tags-${name}.png`),
    });
  };
  const parts = (p) => {
    const section = p
      .locator("section")
      .filter({ has: p.getByRole("heading", { name: "추천 스튜디오" }) })
      .last();
    return {
      section,
      cards: section.locator("article"),
      chip: (name) =>
        section.getByRole("button", { name: "#" + name, exact: true }),
      note: section.locator(".hashtagNote"),
    };
  };
  const names = (cards) =>
    cards.locator("h3").evaluateAll((els) =>
      els.map((el) => el.firstChild.textContent.trim()),
    );
  const home = async (p = page) => {
    await p.goto("/");
    await parts(p).cards.first().waitFor();
    return parts(p);
  };

  // 아무것도 고르지 않고 본 곳도 없으면 원래 순서 그대로다.
  let ui = await home();
  const original = await names(ui.cards);
  assert.equal(original.length, 4);
  assert.equal(await ui.note.count(), 0);
  assert.equal(await ui.section.locator(".cardTags").count(), 0);
  await ui.section.scrollIntoViewIfNeeded();
  await shoot(page, "pc-none", ui.section);

  // 하나를 고르면 그 해시태그를 적은 곳만 나온다.
  await ui.chip("소재질감").click();
  const texture = matching("소재질감");
  assert.ok(texture.length > 0 && texture.length < 5);
  assert.match(await ui.note.textContent(), new RegExp(`${texture.length}곳`));
  assert.deepEqual((await names(ui.cards)).sort(), texture);
  assert.match(
    await ui.cards.first().locator(".cardTags").textContent(),
    /#(소재질감|광택표현)/,
  );
  await shoot(page, "pc-one", ui.section);
  await ui.chip("소재질감").click();
  assert.deepEqual(await names(ui.cards), original);

  // 둘을 고르면 둘 다 맞는 곳이 먼저 나온다.
  await ui.chip("룩북").click();
  await ui.chip("빠른납품").click();
  const both = studios.filter((s) => has(s, "룩북") && has(s, "빠른납품"));
  assert.ok(both.length);
  const top = await names(ui.cards);
  assert.deepEqual(
    top.slice(0, both.length).sort(),
    both.map((s) => s.name).sort().slice(0, 4),
  );
  // 카드에 보이는 해시태그는 그 스튜디오가 실제로 적은 것이다.
  for (let i = 0; i < 4; i++) {
    const shown = (await ui.cards.nth(i).locator(".cardTags").textContent())
      .split(" ")
      .map((t) => t.slice(1));
    const own = rawTags(byName[top[i]]).flatMap((t) => t.split("/"));
    for (const tag of shown) assert.ok(own.includes(tag), tag);
  }

  // 스튜디오 찾기에서도 고른 해시태그가 이어지고 다른 조건과 함께 쓸 수 있다.
  await ui.section.getByRole("button", { name: "전체보기" }).click();
  await page.waitForURL("**/explore");
  const list = page.locator(".studioSearch");
  const chip = (name) =>
    list.getByRole("button", { name: "#" + name, exact: true });
  const hint = async () =>
    Number(
      (await list.locator(".hint").first().textContent()).match(/(\d+)곳/)[1],
    );
  assert.equal(await chip("룩북").getAttribute("aria-pressed"), "true");
  assert.equal(await chip("심플").getAttribute("aria-pressed"), "false");
  assert.equal(
    await hint(),
    studios.filter((s) => has(s, "룩북") || has(s, "빠른납품")).length,
  );
  await chip("룩북").scrollIntoViewIfNeeded();
  await shoot(page, "pc-explore");
  await list.getByLabel("스튜디오 정렬").selectOption("가격 낮은순");
  const prices = (await names(list.locator("article"))).map(
    (n) => byName[n].price ?? Infinity,
  );
  assert.deepEqual(prices, [...prices].sort((a, b) => a - b));
  await list.getByRole("button", { name: "모든 필터 초기화" }).click();
  assert.equal(await chip("룩북").getAttribute("aria-pressed"), "false");
  assert.equal(await hint(), studios.length);

  // 본 스튜디오가 있으면 해시태그가 비슷한 곳을 먼저 보여 주고, 본 곳은 다시 앞세우지 않는다.
  const seen = byName[texture[0]];
  await page.goto("/explore");
  await list.locator("article").first().waitFor();
  await list.getByPlaceholder(/검색|스튜디오/).first().fill(seen.name);
  await list.locator("article .card").first().click();
  await page.locator(".studioHead h1").waitFor();
  ui = await home();
  assert.match(await ui.note.textContent(), /비슷한 곳/);
  const similar = await names(ui.cards);
  assert.ok(!similar.includes(seen.name));
  assert.deepEqual(
    similar.slice(0, texture.length - 1).sort(),
    texture.filter((n) => n !== seen.name),
  );
  await shoot(page, "pc-similar", ui.section);

  // 스튜디오 계정에는 고르는 줄이 없고 순서도 그대로다.
  const login = async (ctx, id) =>
    assert.ok(
      (
        await ctx.request.post("/api/auth", {
          data: { mode: "demo", id },
          headers: { "x-ppadeon": "web" },
        })
      ).ok(),
    );
  await login(context, 1);
  ui = await home();
  assert.equal(await page.locator(".hashtags").count(), 0);
  assert.equal(await ui.note.count(), 0);

  // 브랜드 계정: 저장한 곳과 비슷한 곳을 추천하고, 저장하는 동안 카드가 움직이지 않는다.
  await login(context, 9);
  ui = await home();
  const before = await names(ui.cards);
  const saving = page.waitForResponse("**/api/bookmark");
  await ui.cards.first().locator(".bookmark").click();
  assert.ok((await saving).ok());
  await page.waitForTimeout(300);
  assert.deepEqual(await names(ui.cards), before);
  ui = await home();
  await ui.note.waitFor();
  assert.ok(!(await names(ui.cards)).includes(before[0]));
  console.log("PASS hashtags on home and search");

  // 휴대폰: 한 줄로 넘겨 고르고 화면이 옆으로 밀리지 않는다.
  for (const width of [360, 390]) {
    const device = await browser.newContext({
      baseURL,
      viewport: { width, height: 844 },
      isMobile: true,
      hasTouch: true,
    });
    const p = await device.newPage();
    p.on("pageerror", (e) => errors.push(e.message));
    const phone = await home(p);
    await phone.chip("심플").tap();
    await phone.note.waitFor();
    const size = await phone.section.locator(".hashtags").evaluate((el) => ({
      rows: new Set([...el.children].map((c) => c.offsetTop)).size,
      height: Math.min(...[...el.children].map((c) => c.offsetHeight)),
      over: document.documentElement.scrollWidth - innerWidth,
    }));
    assert.deepEqual([size.rows, size.over], [1, 0]);
    assert.ok(size.height >= 40);
    await phone.section.scrollIntoViewIfNeeded();
    await shoot(p, "m" + width, phone.section);
    await p.goto("/explore");
    await p.locator(".studioSearch .hashtags").scrollIntoViewIfNeeded();
    const left = (selector) =>
      p.locator(selector).first().evaluate((el) => el.getBoundingClientRect().x);
    assert.ok(
      Math.abs(
        (await left(".studioSearch .hashtags button")) -
          (await left(".studioSearch .cutTabs button")),
      ) <= 2,
    );
    await shoot(p, `m${width}-explore`);
    assert.equal(
      await p.evaluate(
        () => document.documentElement.scrollWidth - innerWidth,
      ),
      0,
    );
    await device.close();
  }
  assert.deepEqual(errors, []);
  console.log("PASS hashtags on phones");
} finally {
  await browser?.close();
  server.kill();
  await rm(data, { recursive: true, force: true }).catch(() => {});
}
