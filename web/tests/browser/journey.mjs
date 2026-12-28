import { execFileSync } from "node:child_process";
import { chromium } from "playwright-core";
import { spawn } from "node:child_process";
import { mkdtempSync, readFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import assert from "node:assert/strict";
const python =
  process.env.PYTHON ||
  (process.platform === "win32"
    ? ".venv/Scripts/python.exe"
    : ".venv/bin/python");
function portfolioPhoto(id) {
  const buffer = execFileSync(python, [
    "-c",
    "from PIL import Image;import sys;im=Image.open('public/photos/'+sys.argv[1]+'.webp');im.thumbnail((750,750));im.save(sys.stdout.buffer,'JPEG')",
    String(id),
  ]);
  return { name: "studio" + id + ".jpg", mimeType: "image/jpeg", buffer };
}
const first = portfolioPhoto(1),
  second = portfolioPhoto(2);
const proc = spawn(
  process.env.PYTHON ||
    (process.platform === "win32"
      ? ".venv/Scripts/python.exe"
      : ".venv/bin/python"),
  ["-m", "uvicorn", "server:app", "--port", "0"],
  {
    windowsHide: true,
    env: {
      ...process.env,
      PPA_KAKAO_CLIENT_ID: "",
      PPA_DEMO: "1",
      PPA_DATA: mkdtempSync(join(tmpdir(), "ppadeon-")),
    },
  },
);
let browser;
try {
  const url = await new Promise((res, rej) => {
    proc.stderr.on("data", (bytes) => {
      const url = String(bytes).match(/http:\/\/127\.0\.0\.1:\d+/);
      if (url) res(url[0]);
      else if (String(bytes).includes("Error")) console.error(String(bytes));
    });
    proc.on("exit", () => rej(Error("서버 시작 실패")));
  });
  browser = await chromium.launch({ channel: "msedge", headless: true });
  const p = await browser.newPage();
  const adminSession = await browser.newContext({
    baseURL: url,
    extraHTTPHeaders: { "x-ppadeon": "web" },
  });
  assert.equal(
    (
      await adminSession.request.post("/api/auth", {
        data: { mode: "demo", id: 10 },
      })
    ).status(),
    200,
  );
  const toggleBrand = async (active) => {
    const result = await adminSession.request.post("/api/toggle", {
      data: { id: 9, active, reason: "검수 버튼 상태 검증" },
    });
    assert.equal(result.status(), 200);
    await p.reload();
  };
  p.setDefaultTimeout(4000);
  p.on("pageerror", console.error);
  p.on("response", async (r) => {
    if (r.status() >= 400) console.log(r.url(), r.status());
  });
  const click = (label) =>
    p.getByRole("button", { name: label, exact: true }).first().click();
  const fill = (key, value) =>
    p
      .locator('[name="' + key + '"]')
      .first()
      .fill(value);
  const wait = async () => {
    await p.locator(".busy").waitFor({ state: "hidden" });
    assert.equal(
      await p.locator(".toast").count(),
      0,
      (await p.locator(".toast").allTextContents()) + "",
    );
  };
  const switchTo = async (role) => {
    await wait();
    await p.locator(".account").click();
    await p
      .locator(".modal")
      .getByRole("button", { name: role, exact: true })
      .click();
    await wait();

    await p.locator(".project").first().waitFor();
    assert.equal(
      await p.locator("nav").getByText("촬영 의뢰", { exact: true }).count(),
      role === "브랜드" ? 1 : 0,
    );
    if (process.env.PREVIEW)
      await p.screenshot({
        path: "data/" + (role === "브랜드" ? "brand" : "studio") + ".png",
      });
    await p.locator(".project").first().click();
  };
  const upload = async (i) =>
    p
      .locator("input[type=file]")
      .nth(i)
      .setInputFiles(i === 0 ? first : second);
  await p.goto(url);
  await click("회원가입/로그인");
  await p.locator("button.kakao").click();
  await p.getByRole("status").waitFor();
  await click("브랜드");
  await p.waitForURL("**/brand");

  await p.goto(url);
  await p.waitForURL("**/brand");
  await p.goto(url + "/studio");
  await p
    .getByText("이 페이지에 접근할 수 없습니다.", { exact: false })
    .waitFor();
  await p.locator(".logo").click();
  await p.waitForURL("**/brand");
  await click("스튜디오");
  await click("스튜디오 온도 북마크");
  await wait();
  await p.reload();
  await click("북마크");
  await p.locator(".card").first().waitFor();
  assert.equal(await p.locator(".card").count(), 1);
  await p.locator(".logo").click();
  await click("새 촬영 의뢰");
  await p.locator("[name=studio]").selectOption("1");
  for (const [k, v] of Object.entries({
    title: "세럼 촬영",
    product0: "세럼 A",
  }))
    await fill(k, v);
  if (process.env.PREVIEW) await p.screenshot({ path: "data/request.png" });
  await click("다음");
  for (const [k, v] of Object.entries({
    criteria: "흰색",
    budget: "협의",
    sample: "2030-03-04",
    shoot: "2030-03-06",
    due: "2030-03-07",
  }))
    await fill(k, v);
  await click("다음");
  await click("견적 요청 보내기");
  await switchTo("스튜디오");
  for (const [k, v] of Object.entries({
    valid: "2030-03-01",
    arrival: "2030-03-02",
    reply: "2030-03-05",
    mainCost: "100000",
    terms: "세금 포함",
  }))
    await fill(k, v);
  await p.getByText("100,000원", { exact: true }).waitFor();
  await click("견적서 보내기");
  await switchTo("브랜드");
  await click("일정·견적 확정");
  await click("제품 전달 완료");
  await switchTo("스튜디오");
  await click("제품 상태 확인 · 수령 완료");
  await upload(0);
  await click("샘플 제출");
  await switchTo("브랜드");
  await toggleBrand(1);
  await p.getByText("구독 복구 후 샘플을 검수할 수 있습니다.").waitFor();
  assert.equal(
    await p
      .getByRole("button", { name: "샘플 승인", exact: true })
      .isDisabled(),
    true,
  );
  assert.equal(
    await p
      .getByRole("button", { name: "샘플 수정 요청", exact: true })
      .isDisabled(),
    true,
  );
  await toggleBrand(0);
  await click("샘플 승인");
  await switchTo("스튜디오");
  const orderButton = p.getByRole("button", { name: "작업지시 JSON 받기" });
  const downloadOrder = async () => {
    const [file] = await Promise.all([
      p.waitForEvent("download"),
      orderButton.click(),
    ]);
    assert.match(file.suggestedFilename(), /^work-order-\d+-r\d+\.json$/);
    await wait();
    return JSON.parse(readFileSync(await file.path(), "utf8"));
  };
  assert.equal(await orderButton.count(), 0);
  await click("본 촬영 시작");
  const originalOrder = await downloadOrder();
  assert.equal(originalOrder.stage, "main");
  assert.deepEqual(
    originalOrder.products.flatMap((p) => p.cuts.map((c) => c.needsSubmission)),
    [true, true],
  );
  await upload(0);
  await upload(1);
  const firstCut = p.locator('input[type="file"][name="0"]');
  const firstCutError = p.locator("#delivery-error-1-0");
  const checkInvalidPhoto = async (file, message) => {
    await firstCut.setInputFiles(file);
    await click("결과물 제출");
    await firstCutError.getByText(message, { exact: true }).waitFor();
    assert.equal(await firstCut.getAttribute("aria-invalid"), "true");
    assert.equal(await p.locator(".toast").count(), 0);
  };
  await checkInvalidPhoto(
    { name: "notes.txt", mimeType: "text/plain", buffer: Buffer.from("notes") },
    "JPG 또는 PNG 파일을 선택하세요.",
  );
  await checkInvalidPhoto(
    {
      name: "large.jpg",
      mimeType: "image/jpeg",
      buffer: Buffer.alloc(12_000_001),
    },
    "사진은 12MB 이하여야 합니다.",
  );
  await checkInvalidPhoto(
    {
      name: "large.png",
      mimeType: "image/png",
      buffer: execFileSync(python, [
        "-c",
        "from PIL import Image;import sys;Image.new('L',(8001,4000)).save(sys.stdout.buffer,'PNG')",
      ]),
    },
    "사진 해상도가 너무 큽니다.",
  );
  await upload(0);
  await click("결과물 제출");
  await switchTo("브랜드");
  assert.equal(await orderButton.count(), 0);
  await p.locator(".review").waitFor();
  if (process.env.PREVIEW) {
    await p.locator(".review").evaluate((el) => el.scrollIntoView());
    await p.evaluate(() => scrollBy(0, -75));
    await p.screenshot({ path: "data/inspection.png" });
  }
  await toggleBrand(1);
  await p.getByText("구독 복구 후 이 컷을 검수할 수 있습니다.").waitFor();
  assert.equal(
    await p
      .getByRole("button", { name: "이 컷 승인", exact: true })
      .isDisabled(),
    true,
  );
  assert.equal(
    await p.getByRole("button", { name: "반려", exact: true }).isDisabled(),
    true,
  );
  await toggleBrand(0);
  await click("이 컷 승인");
  await wait();
  await fill("note", "경계 잘림");
  await click("반려");
  await switchTo("스튜디오");
  const revisionOrder = await downloadOrder();
  assert.equal(revisionOrder.stage, "revision");
  assert.ok(revisionOrder.revision > originalOrder.revision);
  assert.deepEqual(
    revisionOrder.products.flatMap((p) => p.cuts.map((c) => c.needsSubmission)),
    [false, true],
  );
  await upload(0);
  await click("결과물 제출");
  await switchTo("브랜드");
  await click("이 컷 승인");
  await wait();
  await p.getByText("모든 컷이 승인되었습니다.", { exact: false }).waitFor();
  assert.equal(await p.getByText("승인본 다운로드").count(), 2);
  await p.locator(".account").click();
  await p.locator(".demo").getByText("관리자", { exact: true }).click();
  await p.waitForURL("**/admin");
  await p.goto(url);
  await p.waitForURL("**/admin");
  assert.equal(await p.locator('button[aria-label="검색"]').count(), 0);
  await click("회원 관리");
  await p.reload();
  await p
    .getByRole("button", { name: "구독 중지", exact: true })
    .first()
    .waitFor();
  await p.getByRole("searchbox").fill("온도");
  await click("구독 중지");
  await fill("reason", "시연 일시 중지");
  await click("구독 중지 확정");
  await wait();
  await click("복구");
  await fill("reason", "재개");
  await click("구독 복구 확정");
  await wait();
  await click("변경 이력");
  await p.getByText("시연 일시 중지", { exact: false }).waitFor();
  await p.setViewportSize({ width: 390, height: 844 });
  await click("메뉴");
  await click("운영 현황");
  if (process.env.PREVIEW) await p.screenshot({ path: "data/admin.png" });
  await p.locator(".account").click();
  await click("로그아웃");
  await p.getByText("회원가입/로그인").waitFor();
  await p.reload();
  await p.locator(".hero").waitFor();
  await p.goBack();
  assert.equal(await p.locator(".project").count(), 0);
  await p.getByText("관리자 로그인", { exact: true }).waitFor();
  await p.goto(url);
  await click("회원가입/로그인");
  await click("이메일로 시작하기");
  await click("처음이라면 회원가입");
  await fill("name", "신규 브랜드");
  await fill("email", "brand@example.test");
  await fill("password", "test-password-123");
  await fill("passwordAgain", "test-password-123");
  await p.locator("[name=agree]").check();
  await click("가입하고 시작하기");
  await p.waitForURL("**/brand");
  await click("새 촬영 의뢰");
  if (process.env.PREVIEW)
    await p.screenshot({ path: "data/mobile-request.png" });
  assert.equal(
    await p
      .locator(".modal")
      .evaluate((el) => el.scrollWidth <= el.clientWidth + 1),
    true,
  );
  await click("닫기");
  await p.locator(".account").click();
  await click("비밀번호 변경");
  await fill("current", "test-password-123");
  await fill("new", "changed-password-123");
  await fill("confirm", "changed-password-123");
  await click("비밀번호 저장");
  await click("확인");
  await p.locator(".account").click();
  await click("로그아웃");
  await click("회원가입/로그인");
  await click("이메일로 시작하기");
  await fill("email", "brand@example.test");
  await fill("password", "changed-password-123");
  await click("로그인");
  await p.waitForURL("**/brand");
  await p.locator(".account").click();
  await click("로그아웃");
  await p.setViewportSize({ width: 1400, height: 950 });
  await click("기업 서비스");
  await p.waitForURL("**/business");
  await p.locator(".bizHero").waitFor();
  if (process.env.PREVIEW) await p.screenshot({ path: "data/business.png" });
  await fill("company", "테스트 기업");
  await fill("email", "inquiry@example.test");
  await fill("message", "입점 문의");
  await p.locator("[name=agree]").check();
  await click("문의 보내기");
  await p.getByText(/문의가 접수되었습니다/).waitFor();
  await click("기업 회원가입");
  await fill("name", "비공개 법인");
  await fill("registration", "1234567890");
  await p
    .locator("select[name=industry]")
    .selectOption({ label: "사진·영상 스튜디오" });
  await p.locator("select[name=size]").selectOption({ label: "1인" });
  await click("계속하기");
  await click("스튜디오 · 촬영 제공");
  await fill("email", "studio@example.test");
  await fill("password", "test-password-123");
  await fill("passwordAgain", "test-password-123");
  await p.locator("[name=agree]").check();
  await click("가입하고 시작하기");
  await p.waitForURL("**/profile");
  assert.equal(await p.locator("[name=activityName]").inputValue(), "");
  await fill("activityName", "테스트 촬영실");
  await fill("city", "경기 성남시");
  await p.getByLabel("의류 MEN", { exact: true }).check();
  await p.getByLabel("아웃도어 WOMEN", { exact: true }).check();
  await p.getByLabel("잡화(ACC) WOMEN", { exact: true }).check();
  await p.getByLabel("고스트컷", { exact: true }).check();
  await p.getByLabel("잡화 누끼컷", { exact: true }).check();
  assert.equal(await p.getByLabel("고스트컷 컷당 가격").inputValue(), "10000");
  await p.getByLabel("고스트컷 컷당 가격").fill("18000");
  await p.getByLabel("고스트컷 최대 컷 수").selectOption("4");
  await p.getByLabel("고스트컷 해시태그").fill("#입체핏, 여행복");
  await fill(
    "bio",
    "의류의 실루엣을 자연스럽게 살리는 고스트컷과 브랜드 영상을 촬영합니다.",
  );
  await p.locator("input[type=file]").setInputFiles([first, second]);
  await click("저장하고 공개하기");
  await p.getByText("포트폴리오 사진을 5장 이상 등록하세요.").waitFor();
  await p.locator("input[type=file]").setInputFiles([first, second, first]);
  await p.locator(".setcover").first().click();
  await p.locator(".galleryEdit img").first().waitFor();
  for (const width of [320, 390, 820, 1400]) {
    await p.setViewportSize({ width, height: 950 });
    assert.ok(
      await p.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth + 1,
      ),
    );
    if (process.env.PREVIEW)
      await p.screenshot({
        path: "data/studio-" + width + ".png",
        fullPage: true,
      });
  }
  await p.getByLabel("사진 2 촬영 분류").selectOption("잡화(ACC) WOMEN");
  await p.getByLabel("사진 2 컷 상품").selectOption("잡화 누끼컷");
  await click("할인 구간 추가");
  await p.getByLabel("할인 1 최소 컷 수").fill("10");
  await p.getByLabel("할인 1 할인율").fill("10");
  await fill("process", "제품 확인\n고스트컷 촬영\n보정과 납품");
  await fill("minCuts", "2");
  await click("저장하고 공개하기");
  await p.waitForURL("**/studio");
  await click("입점 정보 관리");
  assert.equal(await p.getByLabel("고스트컷 컷당 가격").inputValue(), "18000");
  assert.equal(
    await p.getByLabel("사진 2 컷 상품").inputValue(),
    "잡화 누끼컷",
  );
  await p.locator(".account").click();
  await click("로그아웃");
  await click("스튜디오");
  await p.locator(".search input").fill("#여행복");
  await p.getByRole("button", { name: "테스트 촬영실 상품 2개 보기" }).click();
  await p.waitForURL("**/studios#*");
  assert.equal(await p.locator(".products li").count(), 2);
  await p.getByText("#여행복").waitFor();
  await p.locator(".products button").filter({ hasText: "고스트컷" }).click();
  await p.waitForURL("**/product#*-1");
  const order = p.locator(".orderForm");
  const [photo, form] = await Promise.all(
    [".gallery", ".ordering > aside"].map((q) => p.locator(q).boundingBox()),
  );
  assert.ok(photo.x + photo.width <= form.x && Math.abs(photo.y - form.y) < 2);
  // 고스트컷 페이지에는 고스트컷으로 찍은 사진만 나온다.
  const cuts = await p.locator(".cutList li > span").allTextContents();
  assert.ok(cuts.length && cuts.every((name) => name.endsWith("고스트컷")));
  assert.equal(await p.getByLabel(/^사진 \d+ 보기$/).count(), cuts.length);
  await p.locator(".quoteButton").click();
  const sheet = p.locator(".quoteSheet");
  const total = async (box) =>
    Number((await box.locator(".total dd").textContent()).replace(/\D/g, ""));
  const once = await total(sheet);
  await sheet.getByLabel("테스트 촬영 늘리기").click();
  // 테스트 컷은 상품의 컷당 가격으로 더해진다.
  assert.equal(await total(sheet), once + 18000);
  await order.getByText("테스트 촬영 2컷", { exact: true }).waitFor();
  const before = await total(sheet);
  await sheet.getByLabel("디테일컷 추가 늘리기").click();
  await sheet.getByLabel("손이 많이 가는 제품 늘리기").click();
  // 디테일컷 1컷 3,000원 + 제품 1개의 2컷 × 4,000원
  assert.equal(await total(sheet), before + 11000);
  await sheet.getByLabel("세금계산서 발행").check();
  assert.equal(await total(sheet), Math.round((before + 11000) * 1.1));
  await sheet.getByRole("button", { name: "신청서 작성하기" }).click();
  assert.equal(await total(order), Math.round((before + 11000) * 1.1));
  await p.locator(".studioBar .primary").click();
  await order.getByText("촬영 희망일을 선택하세요.", { exact: true }).waitFor();
  await order.getByLabel("다음 달").click();
  await order.locator(".days button:not(:disabled)").nth(10).click();
  const dates = await order
    .locator(".schedule time")
    .evaluateAll((list) => list.map((t) => t.dateTime));
  assert.equal(dates.length, 6);
  assert.deepEqual(dates, [...dates].sort());
  await order.getByLabel("측면").check();
  await order.getByLabel("넥라인·허리").check();
  assert.ok(await order.getByLabel("원단 확대").isDisabled());
  await order.getByLabel("배경").selectOption("투명");
  assert.equal(await order.getByLabel("납품 파일형식").inputValue(), "PNG");
  await p.reload();
  await p.getByRole("heading", { name: "고스트컷", exact: true }).waitFor();
  await p.locator(".back").click();
  await p.waitForURL("**/studios#*");
  await p.getByRole("tab", { name: "컷 예시" }).click();
  await p.locator(".cutList img").first().waitFor();
  assert.ok((await p.locator(".cutList img").count()) >= 5);
  await p.locator(".cutList button").first().click();
  await p.locator(".studioViewer").getByLabel("다음 사진").click();
  await p.locator(".studioViewer").getByLabel("닫기").click();
  await p.getByRole("tab", { name: "가격·작업 방식" }).click();
  await p.getByText("8,000원 / 1컷", { exact: true }).waitFor();
  await p.getByText("18,000원 / 1컷", { exact: true }).waitFor();
  await p.getByText("고스트컷 촬영", { exact: true }).waitFor();
  const quote = p.locator(".studioSide .estimate");
  await quote.locator(".total dd").getByText("180,000원").waitFor();
  await quote.getByLabel("SKU당 컷 수", { exact: true }).fill("1");
  await quote.locator(".total dd").getByText("108,000원").waitFor();
  await quote.getByLabel("SKU 수량", { exact: true }).fill("1");
  await quote.getByText("2컷부터 의뢰할 수 있습니다.").waitFor();
  await p.getByRole("tab", { name: "문의" }).click();
  await p.getByText("아직 등록된 문의가 없습니다.").waitFor();
  const saves = p.locator(".studioBar .save");
  assert.equal((await saves.innerText()).trim(), "0");
  await saves.click();
  assert.equal((await saves.innerText()).trim(), "1");
  for (const width of [320, 390, 820, 1400]) {
    await p.setViewportSize({ width, height: 950 });
    assert.ok(
      await p.evaluate(
        () => document.documentElement.scrollWidth <= innerWidth + 1,
      ),
    );
  }
  await p.reload();
  await p.getByRole("heading", { name: "테스트 촬영실" }).waitFor();
  await p.locator(".back").click();
  await p.waitForURL("**/explore");
  await p.locator(".logo").click();
  for (const category of ["의류", "아웃도어", "잡화(ACC)"]) {
    await p
      .locator(".shortcuts")
      .getByRole("button", { name: category, exact: true })
      .click();
    await p.locator(".card").filter({ hasText: "테스트 촬영실" }).waitFor();
    assert.ok((await p.locator(".card").count()) >= 9);
    await p.locator(".logo").click();
  }
  await p.locator(".photoExamples .folio").nth(2).click();
  const maker = await p.locator(".studioLink").innerText();
  await p.locator(".studioLink").click();
  await p
    .locator(".studioPage")
    .getByRole("heading", { name: maker })
    .waitFor();
  await p.locator(".studioBar").getByText("촬영 의뢰하기").waitFor();
  console.log(
    "PASS: quote, sample, delivery, partial revision, approved downloads",
  );
} finally {
  await browser?.close();
  proc.kill();
}
