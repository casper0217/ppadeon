import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import { mkdir } from "node:fs/promises";
import { pathToFileURL } from "node:url";
import { chromium } from "playwright-core";

const proc = spawn(process.env.PYTHON || "python", ["-X", "utf8", "tests/browser/chatbot_demo.py", "0"], {
  windowsHide: true,
});
let browser;

try {
  const baseURL = await new Promise((resolve, reject) => {
    const timeout = setTimeout(() => reject(Error("Demo server startup timed out")), 10000);
    proc.once("error", reject);
    proc.once("exit", (code) => reject(Error("Demo server exited: " + code)));
    proc.stderr.on("data", (data) => {
      const url = String(data).match(/http:\/\/127\.0\.0\.1:\d+/)?.[0];
      if (url) {
        clearTimeout(timeout);
        resolve(url);
      } else if (String(data).includes("Error")) {
        process.stderr.write(data);
      }
    });
  });
  browser = await chromium.launch({ channel: "msedge", headless: true });
  const context = await browser.newContext({ baseURL });
  await context.route(/^https?:\/\//, (route) =>
    route.request().url().startsWith(baseURL + "/") ? route.continue() : route.abort(),
  );
  const page = await context.newPage();
  page.setDefaultTimeout(7000);
  const pageErrors = [];
  page.on("pageerror", (error) => pageErrors.push(error.message));
  const open = page.getByRole("button", { name: "업무 도우미 챗봇 열기" });
  const chat = page.getByRole("dialog", { name: "브랜드 업무 도우미 챗봇" });
  const button = (name) => chat.getByRole("button", { name, exact: true }).last();
  const api = (path, data) =>
    context.request.post(path, { data, headers: { "x-ppadeon": "web" } });
  const signIn = async (id, route) => {
    assert.equal((await api("/api/auth", { mode: "demo", id })).status(), 200);
    await page.goto(route);
  };
  const ask = async (question) => {
    await chat.getByRole("textbox", { name: "챗봇에게 질문하기" }).fill(question);
    const received = page.waitForResponse((response) =>
      new URL(response.url()).pathname === "/api/chatbot" && response.request().method() === "POST",
    );
    await button("질문 보내기").click();
    const response = await received;
    assert.equal(response.status(), 200);
    return response.json();
  };

  await page.setViewportSize({ width: 1280, height: 850 });
  await page.goto("/brand");
  await open.waitFor();
  const bookmark = page.getByRole("button", { name: "스튜디오 온도 북마크" });
  await bookmark.click();
  await page.waitForURL(url => url.pathname === "/login");
  assert.equal(await page.evaluate(() => localStorage.getItem("saved0")), null);
  await page.goto("/brand");
  await page.goto("/admin");
  await page.getByRole("button", { name: "홈으로 돌아가기" }).click();
  await page.waitForURL(url => url.pathname === "/");
  await open.click();
  await page.waitForURL(url => url.pathname === "/login");
  await page.getByRole("button", { name: "브랜드", exact: true }).click();
  await chat.waitFor();
  await signIn(10, "/admin");
  await page.getByRole("button", { name: "로그아웃하고 홈으로" }).click();
  await page.waitForURL(url => url.pathname === "/");
  await page.getByRole("button", { name: "촬영 의뢰", exact: true }).first().click();
  await page.waitForURL(url => url.pathname === "/login");
  await page.getByRole("button", { name: "브랜드", exact: true }).click();
  await page.getByRole("heading", { name: "새 촬영 의뢰" }).waitFor();
  console.log("PASS public browsing, administrator exit, and login continuation for chat and requests");
  await signIn(1, "/studio");
  await page.getByText("작업 관리", { exact: true }).first().waitFor();
  assert.equal(await open.count(), 0);
  assert.equal((await api("/api/chatbot", { message: "내 프로젝트" })).status(), 403);
  console.log("PASS studio: launcher hidden and chat API denied");

  await signIn(9, "/brand");
  await open.click();
  const quickCards = chat.locator(".chatbotQuick button");
  assert.equal(await quickCards.count(), 4);
  const grid = await chat.locator(".chatbotQuick").evaluate(
    element => getComputedStyle(element).gridTemplateColumns.split(" ").length,
  );
  assert.equal(grid, 2);
  const quickQuestions = [
    ["촬영 레퍼런스", "미니멀한 화장품 컷 무드 레퍼런스 찾아줘"],
    ["스튜디오 추천", "패션 의류 촬영 스튜디오 추천해줘"],
    ["내 프로젝트", "지금 내가 처리해야 할 일이 뭐야?"],
    ["고객센터", "운영사 고객센터에 문의하고 싶어"],
  ];
  async function chooseQuick([label, question], baseline = false) {
    const matches = "**/api/chatbot";
    const stripQuickAction = route => {
      const { quickAction, ...payload } = route.request().postDataJSON();
      assert.ok(quickAction);
      return route.continue({ postData: JSON.stringify(payload) });
    };
    if (baseline) await page.route(matches, stripQuickAction);
    const answers = chat.locator(".chatbotMessage.assistant:not(.pending) .chatbotMarkdown");
    const count = await answers.count();
    const response = page.waitForResponse(r =>
      new URL(r.url()).pathname === "/api/chatbot" && r.request().method() === "POST"
    );
    const started = performance.now();
    await button(label).click();
    const received = await response;
    assert.equal(received.request().postDataJSON().message, question);
    assert.equal(received.status(), 200);
    const result = await received.json();
    await answers.nth(count).waitFor();
    await chat.locator(".chatbotMessage.pending").waitFor({state: "hidden"});
    const elapsed = Math.round(performance.now() - started);
    if (baseline) await page.unroute(matches, stripQuickAction);
    return { ...result, elapsed };
  }
  const reference = await chooseQuick(quickQuestions[0]);
  assert.equal(await chat.locator(".chatbotMessage.user p").last().evaluate((element) => getComputedStyle(element).color), "rgb(255, 255, 255)");
  await chat.getByText("빠던 촬영 예시", { exact: true }).waitFor();
  assert.equal(await chat.locator(".chatbotReferences a").count(), 2);
  for (const image of await chat.locator(".chatbotReferences img").all()) {
    assert.ok(await image.evaluate((element) => element.complete && element.naturalWidth > 0));
  }
  assert.deepEqual(reference.references, []);
  const referenceTarget = new URL(reference.actions.find((action) => action.url).url);
  assert.equal(referenceTarget.hostname, "kr.pinterest.com");
  assert.match(referenceTarget.searchParams.get("q"), /화장품/);
  await page.evaluate(() => {
    window.open = (url) => { window.demoOpenedUrl = url; return null; };
  });
  await button("핀터레스트에서 레퍼런스 보기").click();
  assert.equal(await page.evaluate(() => window.demoOpenedUrl), referenceTarget.href);
  await mkdir("../evidence", { recursive: true });
  await page.screenshot({ path: "../evidence/reference-cards.png" });
  console.log("PASS reference: search link opened with matching query");
  const fast = [reference.elapsed];
  for (const quickQuestion of quickQuestions.slice(1)) fast.push((await chooseQuick(quickQuestion)).elapsed);
  if (process.env.CHATBOT_TEST_MODEL_DELAY) {
    for (const [index, quickQuestion] of quickQuestions.entries()) {
      const baseline = await chooseQuick(quickQuestion, true);
      assert.ok(baseline.elapsed > fast[index] + 500);
      console.log(`BENCH ${quickQuestion[0]} ${baseline.elapsed}ms -> ${fast[index]}ms`);
    }
  }
  console.log("PASS two-column recommendation cards send the original four questions");

  const studios = await ask("뷰티 촬영 스튜디오 추천해줘");
  assert.deepEqual(studios.actions.filter((action) => action.studioId).map((action) => action.studioId), [1, 8]);
  await button("스튜디오 온도에 견적 문의하기").waitFor();
  await mkdir("../evidence", { recursive: true });
  await page.screenshot({ path: "../evidence/brand-chatbot.png" });
  await button("스튜디오 온도에 견적 문의하기").click();
  const select = page.locator('select[name="studio"]');
  await select.waitFor();
  assert.equal(await select.inputValue(), "1");
  console.log("PASS studio: matching results open request wizard with chosen studio");

  await page.goto("/brand");
  await open.click();
  await page.setViewportSize({ width: 320, height: 720 });
  const bounds = await chat.boundingBox();
  assert.ok(bounds && bounds.x >= 0 && bounds.x + bounds.width <= 320);
  await button("운영사 고객센터 문의 열기").click();
  const submit = button("문의 접수");
  assert.ok(await submit.isDisabled());
  await chat.getByRole("textbox", { name: "답변받을 이메일" }).fill("demo@example.test");
  await chat.getByRole("textbox", { name: "고객센터 문의 내용" }).fill("시연용 견적 화면 문의");
  let inquiryRequestId;
  await page.route("**/api/chatbot/support", async (route) => {
    inquiryRequestId = route.request().postDataJSON().requestId;
    assert.ok(inquiryRequestId);
    const saved = await route.fetch({ maxRetries: 0 });
    assert.equal(saved.status(), 200);
    await route.abort("connectionreset");
  }, { times: 1 });
  await submit.click();
  await chat.locator(".chatbotError").waitFor();
  assert.equal(await chat.getByRole("textbox", { name: "고객센터 문의 내용" }).inputValue(), "시연용 견적 화면 문의");
  const inquiryRetry = page.waitForResponse((response) => response.url().endsWith("/api/chatbot/support"));
  await submit.click();
  const retried = await inquiryRetry;
  assert.equal(retried.status(), 200);
  assert.equal(retried.request().postDataJSON().requestId, inquiryRequestId);
  await chat.getByText("운영사 고객센터에 문의가 접수되었습니다.", { exact: true }).waitFor();
  await signIn(10, "/admin");
  const adminState = await (await context.request.get("/api/state")).json();
  assert.equal(adminState.inquiries.filter((item) => item.message.endsWith("시연용 견적 화면 문의")).length, 1);
  await page.locator("summary").filter({ hasText: "모노 브랜드" }).click();
  await page.getByText(/시연용 견적 화면 문의/).waitFor();
  assert.equal(await open.count(), 0);
  console.log("PASS support: retry after lost response keeps one inquiry in the admin inbox");

  if (process.env.PP_CHAT_PREVIEW) {
    await page.goto(pathToFileURL(process.env.PP_CHAT_PREVIEW).href);
    const preview = page.frameLocator("iframe");
    await preview.getByRole("button", { name: "Pinterest 검색어 확인" }).click();
    await preview.getByRole("link", { name: /Pinterest에서 검색 열기/ }).waitFor();
    await preview.getByRole("button", { name: "스튜디오 견적" }).click();
    await preview.getByRole("button", { name: "코스메 랩에 견적 문의하기" }).click();
    await preview.getByRole("heading", { name: "새 촬영 의뢰" }).waitFor();
    await preview.getByRole("button", { name: "운영사 고객센터", exact: true }).click();
    await preview.getByRole("button", { name: "운영사 고객센터 문의" }).click();
    await preview.getByRole("button", { name: "모의 문의 접수" }).click();
    await preview.getByRole("heading", { name: "시연 문의가 접수됐어요" }).waitFor();
    await preview.getByRole("button", { name: "내 프로젝트" }).click();
    await preview.getByRole("button", { name: "촬영 관리로 이동" }).click();
    await preview.getByRole("heading", { name: "평가용 캠페인" }).waitFor();
    const root = preview.locator("#ppadeon-check");
    assert.equal(await root.evaluate((element) => element.scrollWidth > element.clientWidth), false);
    console.log("PASS inline preview: all four flows interactive at 320px");
  }
  assert.deepEqual(pageErrors, []);
} finally {
  await browser?.close();
  proc.kill();
}
