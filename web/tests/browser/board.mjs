import assert from "node:assert/strict";
import { execFileSync, spawn } from "node:child_process";
import { mkdtempSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { chromium, webkit } from "playwright-core";

// Isolated demo accounts. Never point this test at a shared QA server.
const python =
  process.env.PYTHON ||
  (process.platform === "win32"
    ? ".venv/Scripts/python.exe"
    : ".venv/bin/python");
const proc = spawn(python, ["-m", "uvicorn", "server:app", "--port", "0"], {
  windowsHide: true,
  env: {
    ...process.env,
    PPA_DEMO: "1",
    PPA_ADMIN_OPS: "1",
    PPA_CLOUD: "",
    PPA_TARGET: "",
    PPA_DEMO_POSTGRES: "",
    PPA_LOCAL_POSTGRES: "",
    PPA_DATA: mkdtempSync(join(tmpdir(), "board-test-")),
  },
});
const errors = [];
let browser, active;
try {
  const url = await new Promise((res, rej) => {
    proc.stderr.on("data", (bytes) => {
      const found = String(bytes).match(/http:\/\/127\.0\.0\.1:\d+/);
      if (found) res(found[0]);
      else if (String(bytes).includes("Error")) console.error(String(bytes));
    });
    proc.on("exit", () => rej(Error("Server exited")));
  });
  const safari = process.env.ENGINE === "webkit";
  browser = safari
    ? await webkit.launch()
    : await chromium.launch({
        channel: process.platform === "win32" ? "msedge" : undefined,
      });
  async function page(id, width = 1300) {
    const p = await browser.newPage({
      baseURL: url,
      viewport: { width, height: 850 },
    });
    p.setDefaultTimeout(5500);
    p.on("pageerror", (e) => errors.push(e.message));
    await p.route("**/*", (route) => {
      const r = route.request(),
        u = new URL(r.url());
      if (u.origin !== url) return route.abort();
      const build = process.env.BOARD_BUILD;
      if (build) {
        if (r.resourceType() === "document")
          return route.fulfill({ path: join(build, "index.html") });
        if (u.pathname.startsWith("/assets/"))
          return route.fulfill({ path: join(build, u.pathname) });
      }
      return route.continue();
    });
    if (id)
      assert.equal(
        (
          await p.request.post("/api/auth", {
            headers: { "x-ppadeon": "web" },
            data: { mode: "demo", id },
          })
        ).status(),
        200,
      );
    return p;
  }
  const snap = async (p, name) => {
    await p.evaluate(() => document.fonts.ready);
    await p
      .locator(".offerPortfolio img")
      .evaluateAll((images) =>
        Promise.all(images.map((image) => image.decode())),
      );
    const { excess, offenders } = await p.evaluate(async () => {
      // A viewport change can leave buttons transitioning from desktop sizes.
      await Promise.allSettled(
        document
          .getAnimations()
          .filter((a) => a instanceof CSSTransition && a.playState === "running")
          .map((a) => a.finished),
      );
      const excess = document.documentElement.scrollWidth - innerWidth;
      const offenders = [];
      if (excess > 1) {
        for (const el of document.querySelectorAll("body *")) {
          const right = Math.round(el.getBoundingClientRect().right);
          if (right > innerWidth + 1)
            offenders.push(
              `${el.parentElement.className} > ${el.tagName}.${el.className} (${right})`,
            );
          if (offenders.length === 10) break;
        }
      }
      return { excess, offenders };
    });
    assert(excess <= 1, `${name} width overflow ${excess}: ${offenders.join(", ")}`);
    if (process.env.BOARD_SHOTS)
      await p.screenshot({
        path: join(process.env.BOARD_SHOTS, "board-" + name + ".png"),
      });
  };
  const click = (p, name) =>
    p.getByRole("button", { name, exact: true }).first().click();
  const date = (n) =>
    new Date(Date.now() + n * 86400000).toISOString().slice(0, 10);
  const newcomer = (active = await page(null, 390));
  await newcomer.goto("/requests");
  await newcomer.locator(".postChoice").click();
  await click(newcomer, "회원가입");
  await newcomer.locator("input[name=name]").fill("신규 브랜드");
  await newcomer.locator("input[name=email]").fill("new-client@example.test");
  for (const key of ["password", "passwordAgain"])
    await newcomer
      .locator("input[name=" + key + "]")
      .fill("local-fixture-demo1");
  await newcomer.locator("input[name=agree]").check();
  await click(newcomer, "가입하고 시작하기");
  await newcomer.locator(".memberTypes button").first().click();
  await click(newcomer, "회원 정보 저장");
  const title = newcomer.locator(".wizard [name=title]");
  await title.fill("저장한 의뢰");
  await newcomer.locator(".draftNote").waitFor();
  newcomer.once("dialog", (d) => d.accept());
  await newcomer.keyboard.press("Escape");
  await newcomer.locator(".wizard").waitFor({ state: "detached" });
  await newcomer.reload();
  await newcomer.locator(".postChoice").click();
  assert.equal(await title.inputValue(), "저장한 의뢰");
  await snap(newcomer, "restored");
  await newcomer.close();
  const brand = (active = await page(9));
  await brand.goto("/requests");
  await brand.locator(".boardEmpty").waitFor();
  for (const width of [320, 390, 768, 1024, 1366]) {
    await brand.setViewportSize({ width, height: 850 });
    await snap(brand, "start" + width);
  }
  await brand.locator(".postChoice").click();
  const field = (key, value) =>
    brand.locator(".wizard [name=" + key + "]").fill(value);
  await field("title", "캔버스백 신제품 촬영");
  await field("product0", "가방");
  await click(brand, "다음");
  await field("deadline", date(4));
  await field("sample", date(6));
  await field("due", date(12));
  await field("budget", "650000");
  await field("criteria", "화이트 배경 · 자연광");
  await click(brand, "다음");
  await click(brand, "공개프로젝트 등록하기");
  await brand.locator(".briefSummary").waitFor();
  const guest = (active = await page(null, 390));
  await guest.goto("/board");
  await click(guest, "공개프로젝트 보기");
  await guest.locator(".briefSummary").waitFor();
  assert.equal(
    await guest.locator(".briefSummary details, .offerForm").count(),
    0,
  );
  const person = (active = await page(null, 1320));
  await person.goto("/");
  await person.locator("nav").getByText("프리랜서", { exact: true }).click();
  await person.locator(".talentHero").waitFor();
  await person
    .locator(".talentArt img")
    .evaluateAll((images) =>
      Promise.all(images.map((image) => image.decode())),
    );
  for (const width of [1320, 920, 320, 390]) {
    await person.setViewportSize({ width, height: 840 });
    await snap(person, "talent" + width);
  }
  await click(person, "프리랜서 등록하기");
  await person.locator(".talentForm [name=activityName]").fill("라이트필름");
  await person
    .locator(".talentForm [name=group]")
    .selectOption({ label: "제품 촬영" });
  await person
    .locator(".talentForm [name=duty]")
    .selectOption({ label: "제품 사진가" });
  await click(person, "다음 단계");
  await snap(person, "guestTerms");
  await person.locator(".talentGuest").getByText("회원가입").click();
  const fill = (name, value) =>
    person.locator('[name="' + name + '"]').fill(value);
  const select = (name, value) =>
    person.locator('[name="' + name + '"]').selectOption({ label: value });
  await fill("name", "테스트 회원");
  await fill("email", "new-creator@example.test");
  for (const key of ["password", "passwordAgain"])
    await fill(key, "local-fixture-demo1");
  await person.locator("input[name=agree]").check();
  await click(person, "가입하고 시작하기");
  await person.locator(".memberTypes").waitFor();
  await snap(person, "member");
  await click(person, "프리랜서 정보 입력");
  await click(person, "이전 단계");
  assert.equal(
    await person.locator("[name=activityName]").inputValue(),
    "라이트필름",
  );
  await select("group", "제품 촬영");
  await select("duty", "제품 사진가");
  await person.setViewportSize({ width: 1280, height: 940 });
  await snap(person, "basics");
  await click(person, "다음 단계");
  await select("workplace", "스튜디오 촬영");
  await select("schedule", "프로젝트 단위");
  await click(person, "오늘로 지정");
  await fill("price", "15000");
  await snap(person, "terms");
  await click(person, "이전 단계");
  assert.equal(await person.locator("[name=duty]").inputValue(), "제품 사진가");
  await click(person, "다음 단계");
  await person.setViewportSize({ width: 375, height: 820 });
  await click(person, "다음 단계");
  await select("experience", "3~5년");
  await fill("city", "서울 성동구");
  await fill("bio", "의류와 잡화 제품 촬영을 진행합니다.");
  await select("category", "잡화(ACC) WOMEN");
  await select("specialty", "연출컷");
  await click(person, "다음 단계");
  const buffer = execFileSync(python, [
    "-c",
    "from PIL import Image;import sys;im=Image.open('public/photos/samples/A04_05_campaign.webp');im.thumbnail((750,750));im.save(sys.stdout.buffer,'JPEG')",
  ]);
  await person
    .locator(".talentDrop input")
    .setInputFiles({ name: "handbag.jpg", mimeType: "image/jpeg", buffer });
  await snap(person, "work");
  await click(person, "심사 요청하기");
  await person.waitForURL("**/studio");
  const state = async (p) => (await p.request.get("/api/state")).json();
  const me = (await state(person)).user;
  assert.equal(me.memberType, "freelancer");
  assert(!(await state(brand)).studios.some((s) => s.id === me.id));
  const admin = await page(10);
  const profile = (await state(admin)).users.find((s) => s.id === me.id);
  assert.equal(profile.review, "pending");
  const review = await admin.request.post("/api/admin/review", {
    headers: { "x-ppadeon": "web" },
    data: { id: me.id, version: profile.version, decision: "approved" },
  });
  assert.equal(review.status(), 200);
  await brand.goto("/creators");
  await brand.locator(".creatorCards").getByText("라이트필름").waitFor();
  await brand.goto("/board#1");
  await brand.locator(".briefSummary").waitFor();
  const studios = [];
  for (const id of [1, 2]) {
    const studio = (active = id === 1 ? person : await page(id, 390));
    studios.push(studio);
    await studio.goto("/board");
    await studio.locator(".briefList article").waitFor();
    await snap(studio, "list");
    await click(studio, "공개프로젝트 보기");
    await studio
      .locator(".offerForm [name=budget]")
      .fill(id === 1 ? "610000" : "620000");
    await studio.locator(".offerForm [name=scope]").fill("색상 보정 포함");
    await snap(studio, "apply");
    await click(studio, "☆ 관심 프로젝트 저장");
    await studio.reload();
    await studio.getByText("★ 관심 해제").waitFor();
    assert.equal(
      await studio.locator(".offerForm [name=scope]").inputValue(),
      "색상 보정 포함",
    );
    await click(studio, "지원서 제출");
    await studio.locator(".myOffer").waitFor();
    await snap(studio, "applied");
    assert(studio.url().includes("/applications"));
  }
  active = brand;
  await brand.bringToFront();
  await brand.locator(".offerGrid article").nth(1).waitFor({ timeout: 16000 });
  await brand
    .locator(".offerGrid")
    .getByText(/프리랜서 · 제품 사진가/)
    .waitFor();
  await snap(brand, "compare");
  await brand.setViewportSize({ width: 375, height: 810 });
  await snap(brand, "mobile");
  await click(brand, "이 제안 선택");
  await brand.locator("dialog[open]").waitFor();
  await snap(brand, "confirm");
  await click(brand, "선정하고 프로젝트 시작");
  await brand
    .getByText(/공개프로젝트 선정/)
    .first()
    .waitFor();
  for (const [n, p] of studios.entries()) {
    active = p;
    await p.reload();
    await p.locator(".myOffer").waitFor();
    await p
      .getByText(n ? "미선정" : "선정 완료", { exact: true })
      .first()
      .waitFor();
    assert.equal(
      await p.getByRole("button", { name: "프로젝트 열기" }).count(),
      n ? 0 : 1,
    );
  }
  active = person;
  await click(person, "프로젝트 열기");
  assert.equal(await person.locator("[name=mainCost]").inputValue(), "610000");
  assert.equal(
    await person.locator("[name=terms]").inputValue(),
    "색상 보정 포함",
  );
  active = brand;
  await brand.goto("/brand");
  await brand.locator(".planner summary").click();
  await brand.getByLabel("프로젝트 검색").fill("없는 의뢰");
  assert.equal(await brand.locator(".projectEntry").count(), 0);
  await brand.getByLabel("프로젝트 검색").fill("캔버스백");
  assert.equal(await brand.locator(".projectEntry").count(), 1);
  const calendar = brand.locator(".workCalendar");
  await calendar.waitFor();
  await brand.getByRole("button", { name: "다음 달", exact: true }).click();
  await brand.getByRole("button", { name: "이전 달", exact: true }).click();
  for (const width of [320, 390, 820, 1366]) {
    await brand.setViewportSize({ width, height: 850 });
    await snap(brand, "planner" + width);
  }
  await brand.goto("/explore");
  const add = brand.locator("article button.compareToggle");
  for (const i of [0, 1, 2]) await add.nth(i).click();
  assert.ok(await add.nth(3).isDisabled());
  await brand.reload();
  await brand.locator(".compareStrip").waitFor();
  assert.equal(await brand.locator(".compareStrip img").count(), 3);
  await brand.locator(".searchOptions summary").click();
  for (const width of [320, 390, 820, 1366]) {
    await brand.setViewportSize({ width, height: 850 });
    await snap(brand, "compare" + width);
  }
  await brand.getByLabel("최고 단가").fill("1");
  assert.equal(await brand.locator(".card").count(), 0);
  await click(brand, "모든 필터 초기화");
  await click(brand, "비교 해제");
  assert.ok(await add.nth(3).isEnabled());
  assert.deepEqual(errors, []);
  console.log(
    "Membership, freelancer registration, review, brand selection and studio bid passed",
    browser.browserType().name(),
  );
} catch (e) {
  if (active)
    console.error(
      active.url(),
      (
        await active
          .locator("body")
          .innerText({ timeout: 1000 })
          .catch(() => "")
      ).slice(-500),
      errors,
    );
  throw e;
} finally {
  await browser?.close();
  proc.kill();
}
