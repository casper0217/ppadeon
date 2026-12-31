import { execFileSync } from "node:child_process";
import { chromium } from "playwright-core";
import { spawn } from "node:child_process";
import { mkdtempSync, readFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import assert from "node:assert/strict";
const python =
  process.env.PYTHON ||
  (process.platform === "win32"
    ? ".venv/Scripts/python.exe"
    : ".venv/bin/python");
function portfolioPhoto(id) {
  const buffer = execFileSync(python, [
    "-c",
    "from PIL import Image;import sys;im=Image.open('public/photos/samples/'+sys.argv[1]+'.webp');im.thumbnail((750,750));im.save(sys.stdout.buffer,'JPEG')",
    String(id),
  ]);
  return { name: "studio" + id + ".jpg", mimeType: "image/jpeg", buffer };
}
const first = portfolioPhoto("A03_01_main"),
  second = portfolioPhoto("A03_02_alternate");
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
let editorServer;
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
      await p.locator("nav").getByText("새 촬영 의뢰", { exact: true }).count(),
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
  await p.locator(".edition").waitFor();
  await p.goto(url + "/studio");
  await p
    .getByText("이 페이지에 접근할 수 없습니다.", { exact: false })
    .waitFor();
  await p.locator(".logo").click();
  await p.locator(".edition").waitFor();
  await click("스튜디오 찾기");
  await click("스튜디오 온도 북마크");
  await wait();
  await p.reload();
  await click("북마크");
  await p.locator(".card").first().waitFor();
  assert.equal(await p.locator(".card").count(), 1);
  await p.locator(".logo").click();
  await click("새 촬영 의뢰");
  await click("바로 의뢰서 작성");
  await p.locator("[name=studio]").selectOption("1");
  const wizard = p.locator(".wizard");
  const brandField = wizard.getByLabel("브랜드명 또는 업체명");
  assert.equal(await brandField.inputValue(), (await (await p.request.get(url + "/api/state")).json()).user.name);
  await wizard.getByText("촬영 품목", { exact: true }).waitFor();
  await click("촬영 품목 추가");
  await click("촬영 품목 2 삭제");
  for (const [k, v] of Object.entries({
    title: "온빛 코스메틱",
    product0: "세럼 A",
  }))
    await fill(k, v);
  if (process.env.PREVIEW) await p.screenshot({ path: "data/request.png" });
  await click("다음");
  await wizard.getByLabel("촬영 가이드", { exact: true }).waitFor();
  for (const value of ["협의", "-5000", "1.5", "1e5", "500,000원"]) {
    await fill("budget", value);
    assert.equal(await wizard.locator("[name=budget]").inputValue(), "");
  }
  for (const [k, v] of Object.entries({
    criteria: "흰색",
    budget: "500000",
    sample: "2030-03-04",
    due: "2030-03-07",
  }))
    await fill(k, v);
  await click("다음");
  await wizard.getByText("500,000원", { exact: true }).waitFor();
  let created;
  let requestId;
  await p.route("**/api/job", async (route) => {
    const action = route.request().postDataJSON();
    assert.equal(action.action, "new");
    assert.equal(action.budget, "500000");
    assert.match(action.requestId, /^[0-9a-f]{32}$/);
    requestId = action.requestId;
    const saved = await route.fetch({ maxRetries: 0 });
    assert.equal(saved.status(), 200);
    created = await saved.json();
    await route.abort("connectionreset");
  }, { times: 1 });
  await click("견적 문의 보내기");
  await p.locator(".toast").filter({
    hasText: "저장 결과를 확인하지 못했습니다. 같은 버튼을 다시 눌러 주세요.",
  }).waitFor();
  const secondRequest = p.waitForResponse((response) => response.url().endsWith("/api/job"));
  await click("견적 문의 보내기");
  const replay = await secondRequest;
  assert.equal(replay.status(), 200);
  assert.equal(replay.request().postDataJSON().requestId, requestId);
  assert.equal(await replay.json(), created);
  const projects = (await (await p.request.get(url + "/api/state")).json()).jobs;
  assert.deepEqual(projects.filter((job) => job.title === "온빛 코스메틱").map((job) => job.id), [created]);
  console.log("PASS: retry after lost creation response kept one project");
  await p.locator(".work .projectChatOpen").click();
  await p.locator(".pcForm input[type=file]").setInputFiles(first);
  await p.getByLabel("메시지 입력").fill("테스트 구도 참고");
  await p.locator(".pcForm button[type=submit]").click();
  await p.locator(".pcMsg img").evaluate(el => el.decode());
  await p.keyboard.press("Escape");
  await switchTo("스튜디오");
  await p.locator(".logo").click();
  await p.locator(".hero").waitFor();
  assert.equal(new URL(p.url()).pathname, "/");
  await p.reload();
  await p.locator(".hero").waitFor();
  assert.equal(await p.locator(".bookmark").count(), 0);
  await click("검색");
  await p.locator(".card").first().click();
  await p.locator(".studioPage").waitFor();
  assert.equal(await p.locator(".studioBar").count(), 0);
  await p.goto(url + "/product#1-1");
  await p.locator(".studioPage .ordering").waitFor();
  assert.equal(await p.locator("#order-form, .studioBar").count(), 0);
  await p.setViewportSize({ width: 844, height: 390 });
  await click("메뉴");
  const menu = await p.locator("nav.expanded").boundingBox();
  const header = await p.locator("header").first().boundingBox();
  assert.ok(menu.y >= header.y + header.height - 1 && menu.y + menu.height <= 390);
  await p.locator(".navDismiss").click({ position: { x: 10, y: 290 } });
  assert.equal(await p.locator(".menu").getAttribute("aria-expanded"), "false");
  await p.setViewportSize({ width: 390, height: 844 });
  await click("메뉴");
  await click("홈");
  await p.locator(".hero").waitFor();
  await click("메뉴");
  await p.locator("nav").getByRole("button", { name: "작업 관리", exact: true }).click();
  await p.locator(".project").first().click();
  await p.setViewportSize({ width: 1280, height: 900 });
  console.log("PASS: studio home, explore, product preview and return to work");
  for (const [k, v] of Object.entries({
    mainCost: "100000",
    terms: "세금 포함",
  }))
    await fill(k, v);
  await p.getByText("100,000원", { exact: true }).waitFor();
  assert.equal(await p.locator("[name=shoot],[name=arrival],[name=reply],[name=valid]").count(), 0);
  await p.getByRole("group", { name: "기타 추가비용 금액 조정" }).getByText("+5천원").click();
  await p.getByText("105,000원", { exact: true }).waitFor();
  assert.equal(await p.locator("[name=otherReason]").evaluate(el => el.required), true);
  await fill("otherReason", "배경 합성");
  await click("견적서 보내기");
  await switchTo("브랜드");
  await p.getByText("기타 추가비용 사유 · 배경 합성").waitFor();
  assert.equal(await p.getByText(/유효기한|유효기간/).count(), 0);
  await click("테스트 일정·견적 확정");
  await fill("carrier", "테스트 택배");
  await fill("tracking", "TEST-123");
  await click("제품 전달 완료");
  await switchTo("스튜디오");
  await p.getByText("테스트 택배 · TEST-123").waitFor();
  await p.locator(".work .projectChatOpen").click();
  await p.locator(".pcMsg img").evaluate(el => el.decode());
  await p.keyboard.press("Escape");
  await click("제품 상태 확인 · 수령 완료");
  await upload(0);
  await click("테스트 촬영본 제출");
  await switchTo("브랜드");
  await toggleBrand(1);
  await p.getByText("구독 복구 후 테스트 촬영본을 검수할 수 있습니다.").waitFor();
  assert.equal(
    await p
      .getByRole("button", { name: "테스트 촬영 승인", exact: true })
      .isDisabled(),
    true,
  );
  assert.equal(
    await p
      .getByRole("button", { name: "테스트 재촬영 요청", exact: true })
      .isDisabled(),
    true,
  );
  await toggleBrand(0);
  await click("테스트 촬영 승인");
  await switchTo("스튜디오");
  const orderButton = p.getByRole("button", { name: "작업지시 JSON 받기" });
  const sampleButton = p.getByRole("button", { name: "승인 테스트 촬영본 받기" });
  const downloadOrder = async () => {
    const [file] = await Promise.all([
      p.waitForEvent("download"),
      orderButton.click(),
    ]);
    assert.match(file.suggestedFilename(), /^work-order-\d+-r\d+\.json$/);
    await wait();
    const buffer = readFileSync(await file.path());
    return {
      order: JSON.parse(buffer.toString("utf8")),
      input: { name: file.suggestedFilename(), mimeType: "application/json", buffer },
    };
  };
  assert.equal(await orderButton.count(), 0);
  assert.equal(await sampleButton.count(), 0);
  await fill("shoot", "2030-03-06");
  await fill("due", "2030-03-08");
  await click("일정 제안하기");
  await switchTo("브랜드");
  await click("본 촬영일·납기 확정");
  await switchTo("스튜디오");
  await click("본 촬영 시작");
  const { order: originalOrder, input: originalFile } = await downloadOrder();
  assert.equal(originalOrder.stage, "main");
  assert.deepEqual(
    originalOrder.products.flatMap((p) => p.cuts.map((c) => c.needsSubmission)),
    [true, true],
  );
  const [sample] = await Promise.all([
    p.waitForEvent("download"),
    sampleButton.click(),
  ]);
  assert.equal(sample.suggestedFilename(), originalOrder.approvedSample.id);
  const sampleBytes = readFileSync(await sample.path());
  assert.deepEqual(sampleBytes, first.buffer);

  // Use the real loopback HTTP handler without starting the image models.
  editorServer = spawn(process.env.PYTHON || resolve(python), ["-u", "-c", [
    "import start",
    "server = start.ThreadingHTTPServer(('127.0.0.1', 0), start.Handler)",
    "start.host = '127.0.0.1:' + str(server.server_port)",
    "start.origin = 'http://' + start.host",
    "print(start.origin + start.key)",
    "server.serve_forever()",
  ].join("\n")], { cwd: new URL("../../../otgyeol/app/", import.meta.url), windowsHide: true });
  const editorUrl = await new Promise((resolve, reject) => {
    editorServer.stdout.once("data", (bytes) => resolve(String(bytes).trim()));
    editorServer.on("error", reject);
    editorServer.on("exit", (code) => reject(Error(`옷결 서버 시작 실패 (${code})`)));
  });
  const editor = await browser.newPage();
  await editor.goto(editorUrl);
  const [review] = await Promise.all([
    editor.waitForEvent("popup"),
    editor.getByRole("link", { name: "작업지시 보기" }).click(),
  ]);
  await review.waitForLoadState("load");
  const orderInput = review.getByLabel("작업지시 JSON");
  const sampleInput = review.getByLabel("웹에서 받은 승인 테스트 촬영본 파일");
  await orderInput.setInputFiles({
    name: "work-order.json",
    mimeType: "application/json",
    buffer: Buffer.from('{"schemaVersion":1}'),
  });
  await review.getByText("작업지시를 읽을 수 없습니다.", { exact: false }).waitFor();
  await orderInput.setInputFiles(originalFile);
  await review.getByRole("heading", { name: "세럼 A" }).waitFor();
  await review.getByText("흰색", { exact: true }).waitFor();
  assert.equal(await review.getByText("제출 필요", { exact: false }).count(), 2);
  await sampleInput.setInputFiles(second);
  await review.getByText("작업지시의 승인 테스트 촬영본과 파일명이 다릅니다.", { exact: false }).waitFor();
  const sampleImage = review.getByRole("img", { name: "브랜드가 승인한 테스트 촬영본" });
  assert.equal(await sampleImage.isVisible(), false);
  await sampleInput.setInputFiles({
    ...first,
    name: sample.suggestedFilename(),
    buffer: Buffer.from("invalid image"),
  });
  await review.getByText("테스트 촬영본을 열 수 없습니다.", { exact: false }).waitFor();
  assert.equal(await sampleImage.isVisible(), false);
  await sampleInput.setInputFiles({
    ...first,
    name: sample.suggestedFilename(),
    buffer: sampleBytes,
  });
  await sampleImage.waitFor();
  assert.ok(await sampleImage.evaluate((image) => image.naturalWidth > 0));
  console.log("PASS: approved image and required cuts reached the 옷결 review screen");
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
  const rejectionReason = "구도가 승인 테스트 촬영본과 다릅니다.";
  await click("수정 위치 표시");
  await p.locator(".locating img").click();
  await p.locator(".markedPicture i").waitFor();
  await fill("note", rejectionReason);
  await click("반려");
  await switchTo("스튜디오");
  await p.locator(".thumbs button").last().click();
  await p.locator(".markedPicture i").waitFor();
  const { order: revisionOrder, input: revisionFile } = await downloadOrder();
  assert.equal(revisionOrder.stage, "revision");
  assert.ok(revisionOrder.revision > originalOrder.revision);
  assert.deepEqual(
    revisionOrder.products.flatMap((p) => p.cuts.map((c) => c.needsSubmission)),
    [false, true],
  );
  assert.deepEqual(
    revisionOrder.products.flatMap((p) => p.cuts.map((c) => c.rejectionReason)),
    [undefined, rejectionReason],
  );
  assert.deepEqual(
    revisionOrder.products.flatMap((p) => p.cuts.map((c) => c.reworkGuidance?.code)),
    [undefined, "framing_mismatch"],
  );
  await orderInput.setInputFiles(revisionFile);
  await review.getByText("수정 요청", { exact: false }).waitFor();
  assert.equal(await review.getByText("제출 필요", { exact: false }).count(), 1);
  assert.equal(await review.getByText("제출 완료", { exact: false }).count(), 1);
  await editor.close();
  await upload(0);
  await click("결과물 제출");
  await p.locator(".toast").filter({ hasText: "같은 사진 파일이 중복되었습니다." }).waitFor();
  await p.locator("input[type=file]").setInputFiles(portfolioPhoto("M08_01_main"));
  await click("결과물 제출");
  await switchTo("브랜드");
  await click("이 컷 승인");
  await wait();
  await p.getByText("모든 컷이 승인되었습니다.", { exact: false }).waitFor();
  assert.equal(await p.getByText("승인본 다운로드").count(), 2);
  await click("이전 조건으로 새 의뢰");
  assert.ok(await p.locator(".wizard input[name=product0]").inputValue());
  await p.keyboard.press("Escape");
  await p.locator("select[name=stars]").selectOption("5");
  await fill("body", "촬영 가이드를 잘 지켜주셨어요.");
  await p.locator("input[name=publish]").check();
  await click("후기 등록");
  await p.getByText("촬영 가이드를 잘 지켜주셨어요.", {exact:true}).waitFor();
  await p.getByLabel("스튜디오에 지급을 마쳤습니다.").check();
  await click("지급 완료 기록");
  await switchTo("스튜디오");
  await p.getByLabel("정산 금액을 받았습니다.").check();
  await click("입금 확인");
  await p.getByText("정산 · 정산 완료").waitFor();
  console.log("PASS: quote, schedule agreement, revision and settlement");
  await p.locator(".account").click();
  await p.locator(".demo").getByText("관리자", { exact: true }).click();
  await p.waitForURL("**/admin");
  await p.goto(url);
  await p.locator(".hero").waitFor();
  assert.equal(new URL(p.url()).pathname, "/");
  await click("운영 현황");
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
  await p.locator(".memberTypes").getByText("브랜드",{exact:true}).click();
  await click("회원 정보 저장");
  await p.waitForURL("**/brand");
  await click("새 촬영 의뢰");
  await click("바로 의뢰서 작성");
  assert.ok(await p.locator(".chatbotFab").isHidden());
  // 휴대폰 키보드가 열려도 입력 중인 필드와 '다음' 버튼이 모두 보여야 한다.
  const itemField = p.locator(".sku input").first();
  await itemField.focus();
  await p.evaluate(() => {
    Object.defineProperty(visualViewport, "height", { value: 360, configurable: true });
    visualViewport.dispatchEvent(new Event("resize"));
  });
  await p.waitForFunction(() => {
    const item = document.querySelector(".sku input").getBoundingClientRect();
    const next = document.querySelector(".wizardFoot .primary").getBoundingClientRect();
    return item.top >= 0 && item.bottom <= next.top && next.bottom <= visualViewport.height;
  });
  await p.evaluate(() => {
    delete visualViewport.height;
    visualViewport.dispatchEvent(new Event("resize"));
  });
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
  await p.locator(".businessButton").click();
  await p.waitForURL("**/business");
  await p.locator(".bizHero").waitFor();
  if (process.env.PREVIEW) await p.screenshot({ path: "data/business.png" });
  await fill("company", "테스트 기업");
  await fill("email", "inquiry@example.test");
  await fill("message", "입점 문의");
  await p.locator("[name=agree]").check();
  await click("문의 보내기");
  await p.getByText(/문의가 접수되었습니다/).waitFor();
  await click("브랜드 회원가입");
  await fill("name", "가입자");
  await fill("email", "studio@example.test");
  await fill("password", "test-password-123");
  await fill("passwordAgain", "test-password-123");
  await p.locator("[name=agree]").check();
  await click("가입하고 시작하기");
  await p.locator(".memberTypes").getByText("사업자 스튜디오",{exact:true}).click();
  await fill("name", "비공개 법인");
  await fill("registration", "1234567890");
  await p
    .locator("select[name=industry]")
    .selectOption({ label: "사진·영상 스튜디오" });
  await p.locator("select[name=size]").selectOption({ label: "1인" });
  await click("회원 정보 저장");
  await p.waitForURL("**/profile");
  assert.equal(await p.locator("[name=activityName]").inputValue(), "");
  await fill("activityName", "테스트 촬영실");
  await fill("city", "경기 성남시");
  await p.getByLabel("의류 MEN", { exact: true }).check();
  await p.getByLabel("아웃도어 WOMEN", { exact: true }).check();
  await p.getByLabel("잡화(ACC) WOMEN", { exact: true }).check();
  await p.getByLabel("고스트컷", { exact: true }).check();
  await p.getByLabel("옷걸이컷", { exact: true }).check();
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
    if (width <= 820) {
      const fields = await p.locator(".galleryEdit > div").first().evaluate((card) =>
        [...card.querySelectorAll("img, select")].map((el) => {
          const { top, bottom } = el.getBoundingClientRect();
          return { top, bottom };
        }),
      );
      assert.equal(fields.length, 3);
      assert.ok(fields[0].bottom <= fields[1].top && fields[1].bottom <= fields[2].top);
    }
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
  // 파일 이름에 컷 종류가 없으면 직접 골라야 저장된다.
  await click("저장하고 공개하기");
  await p.getByText("사진 1의 컷 종류를 선택하세요.").waitFor();
  for (const [i, cut] of ["고스트컷", "옷걸이컷", "고스트컷", "고스트컷", "디테일컷"].entries())
    await p.getByLabel(`사진 ${i + 1} 컷 종류`).selectOption(cut);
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
    await p.getByLabel("사진 2 컷 종류").inputValue(),
    "옷걸이컷",
  );
  await p.locator(".account").click();
  await click("로그아웃");
  await click("스튜디오 찾기");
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
  await order.getByText("테스트 촬영 희망일을 선택하세요.", { exact: true }).waitFor();
  await order.getByLabel("다음 달").click();
  await order.locator(".days button:not(:disabled)").nth(10).click();
  const dates = await order
    .locator(".schedule time")
    .evaluateAll((list) => list.map((t) => t.dateTime));
  assert.equal(dates.length, 4);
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
  // 저장은 로그인한 브랜드만 할 수 있다.
  await saves.click();
  await p.waitForURL("**/login");
  await p.goBack();
  await p.getByRole("heading", { name: "테스트 촬영실" }).waitFor();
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
  const groups = ["의류", "잡화 (ACC)", "이너웨어", "아웃도어", "키즈"];
  assert.deepEqual(await p.locator(".shortcuts button").allTextContents(), groups);
  for (const category of groups) {
    await p.locator(".shortcuts").getByText(category, { exact: true }).click();
    await p.locator(".tabs .active").filter({ hasText: category }).waitFor();
    const choices = p.locator(".groupLooks button");
    if (["의류", "이너웨어", "아웃도어"].includes(category)) {
      assert.deepEqual(await choices.allTextContents(), ["MEN", "WOMEN"]);
      for (const side of ["MEN", "WOMEN"]) {
        await p.getByRole("button", { name: side, exact: true }).click();
        await p.getByRole("button", { name: side, exact: true, pressed: true }).waitFor();
      }
      // 고른 성별의 스튜디오만 남는다. 다시 누르면 전체로 돌아간다.
      if (category === "의류")
        assert.equal(await p.locator(".card").filter({ hasText: "테스트 촬영실" }).count(), 0);
      await p.getByRole("button", { name: "WOMEN", exact: true }).click();
    } else {
      assert.equal(await choices.count(), 0);
    }
    if (["의류", "잡화 (ACC)"].includes(category)) {
      const listing = p.locator(".card").filter({ hasText: "테스트 촬영실" });
      while (!(await listing.count()) && await p.locator(".moreResults").isVisible())
        await p.locator(".moreResults").click();
      await listing.waitFor();
      assert.ok((await p.locator(".card").count()) >= 9);
    }
    await p.locator(".logo").click();
  }
  assert.equal(await p.locator(".photoExamples").count(), 0);
  const card = p.locator(".card").first();
  const maker = (await card.locator("h3").innerText()).trim();
  await card.click();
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
  editorServer?.kill();
  proc.kill();
}
