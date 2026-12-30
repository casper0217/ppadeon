// Run from web after building build24. All records live in an isolated demo database.
import { chromium } from "playwright-core";
import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import { mkdtempSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { tmpdir } from "node:os";

const seed = String.raw`
import json, uvicorn, server
from backend import core
from datetime import datetime, timezone, timedelta
today=datetime.now(timezone(timedelta(hours=9))).date()
with core.transaction() as db:
    for i in range(201,223):
        db.execute("INSERT INTO users(id,email,name,role,is_qa) VALUES(?,?,?,?,?)",
            (i,f'test{i}@example.test',f'테스트 회원 {i}','brand',int(i!=221)))
    db.execute("INSERT INTO users(id,email,name,role,is_qa,profile,review_status) VALUES(223,'studio@example.test','=SUM(1+2)','studio',1,?, 'pending')",
        (json.dumps({'cover':'/photos/samples/A03_01_main.webp'}),))
    db.execute("INSERT INTO users(id,email,name,role,is_qa) VALUES(224,'studio2@example.test','라이트 스튜디오','studio',1)")
    for n in range(12):
        due=str(today+timedelta(days=n-1))
        status=['본 촬영','완료','샘플 검토','견적 검토','납품 검수'][n%5]
        doc=json.dumps(dict(title="비공개 제목",status=status,quotes=[dict(due=due)],due=due))
        db.execute("INSERT INTO jobs(id,brand,studio,doc) VALUES(?,?,?,?)",(100+n,201+n,224 if n else 223,doc))
    db.execute("INSERT INTO logs(msg) VALUES('관리자 테스트 기록')")
    db.execute("INSERT INTO inquiries(company,email,message) VALUES('제품사진','buyer@example.test','도입 상담')")
uvicorn.run(server.app,host="127.0.0.1",port=0)
`;
const env = Object.fromEntries(
  Object.entries(process.env).filter(
    ([k]) => !k.startsWith("PPA_") && k !== "K_SERVICE",
  ),
);
const server = spawn(
  process.env.PYTHON ||
    (process.platform === "win32"
      ? ".venv/Scripts/python.exe"
      : ".venv/bin/python"),
  ["-B", "-c", seed],
  {
    windowsHide: true,
    env: {
      ...env,
      PYTHONUTF8: "1",
      PPA_DEMO: "1",
      PPA_DATA: mkdtempSync(join(tmpdir(), "ppa-admin-")),
    },
  },
);
let browser;
try {
  const baseURL = await new Promise((resolve, reject) => {
    const timeout = setTimeout(
      () => reject(Error("Demo startup timed out")),
      20000,
    );
    server.stderr.on("data", (data) => {
      const url = String(data).match(/http:\/\/127\.0\.0\.1:\d+/);
      if (url) {
        clearTimeout(timeout);
        resolve(url[0]);
      }
    });
    server.on("exit", () => {
      clearTimeout(timeout);
      reject(Error("Demo exited"));
    });
  });
  browser = await chromium.launch({ channel: "msedge", headless: true });
  const p = await browser.newPage({
    baseURL,
    viewport: { width: 1440, height: 1000 },
  });
  const errors = [];
  p.on("pageerror", (e) => errors.push(e.message));
  p.setDefaultTimeout(5500);
  await p.route("**/*", (r) =>
    r
      .request()
      .url()
      .startsWith(baseURL + "/")
      ? r.continue()
      : r.abort(),
  );
  const login = await p.request.post("/api/auth", {
    headers: { "x-ppadeon": "web" },
    data: { mode: "demo", id: 10 },
  });
  assert.equal(login.status(), 200);
  await p.goto("/admin");
  const btn = (name) => p.getByRole("button", { name, exact: true });
  await btn("QA").click();
  const rows = p.locator(".adEntry");
  assert.equal(await rows.count(), 7);
  await btn("다음 페이지").click();
  assert.equal(await rows.count(), 5);
  await p.locator(".adCards button").last().click();
  assert.equal(await rows.count(), 3);
  assert.equal(await p.locator(".adUrgent").count(), 3);
  assert.equal(await p.getByText("비공개 제목").count(), 0);
  await p.getByRole("searchbox", { name: "프로젝트 검색" }).fill("#100");
  assert.equal(await rows.count(), 1);
  const downloaded = p.waitForEvent("download");
  await btn("CSV 저장").click();
  const csv = readFileSync(await (await downloaded).path(), "utf8");
  assert.equal(csv.split("\r\n").length, 2);
  assert.ok(
    csv.includes("'=SUM(1+2)") &&
      !csv.includes("비공개 제목") &&
      !csv.includes("@example.test"),
  );
  await rows.first().locator("button").first().click();
  await p.getByText("검색 결과 1명", { exact: true }).waitFor();
  assert.equal(
    await p.getByRole("searchbox", { name: "회원 검색" }).inputValue(),
    "#201",
  );
  await btn("필터 초기화").click();
  await btn("다음 페이지").click();
  assert.equal(await p.locator(".adRoot .line").count(), 10);
  await btn("운영 현황").click();
  await btn("실회원").click();
  assert.equal(await rows.count(), 0);
  await btn("QA").click();
  await p.locator(".adCards button").nth(1).click();
  await p.locator(".ops article").first().waitFor();
  await btn("변경 이력").click();
  await p.getByRole("searchbox", { name: "변경 이력 검색" }).fill("기록");
  assert.equal(await p.locator(".adLog").count(), 1);
  await btn("운영 현황").click();
  await p.getByRole("searchbox", { name: "도입문의 검색" }).fill("상담");
  assert.equal(await p.locator(".adBottom details").count(), 1);
  for (const width of [1440, 1024, 768, 390]) {
    await p.setViewportSize({ width, height: 960 });
    await p.evaluate(() => {
      document.activeElement?.blur();
      window.scrollTo(0, 0);
    });
    await p.waitForTimeout(140);
    const inset = await p
      .locator(".adInputs input")
      .evaluate((el) => parseFloat(getComputedStyle(el).paddingLeft));
    assert.ok(inset >= 32, "search input must leave room for the icon");
    const w = await p.evaluate(() => document.documentElement.scrollWidth);
    assert.equal(w, width, "page overflow at " + width);
    if (process.env.ADMIN_PREVIEW && [1440, 390].includes(width))
      await p.screenshot({
        path: join(process.env.ADMIN_PREVIEW, "admin-" + width + ".png"),
      });
  }
  assert.deepEqual(errors, []);
  console.log(
    "Admin UX passed: scope, pagination, due dates, CSV, search, review, audit, 4 widths",
  );
} finally {
  await browser?.close();
  server.kill();
}
