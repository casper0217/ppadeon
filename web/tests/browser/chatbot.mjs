import assert from "node:assert/strict";
import { execFileSync, spawn } from "node:child_process";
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
  await page.locator(".hero h1").filter({ hasText: /Street\s*Focus/ }).waitFor();
  await page.locator(".hero h1").filter({ hasText: /Fine\s*Details/ }).waitFor({ timeout: 10000 });
  const slider = page.getByRole("slider", { name: "보정 전후 비교" });
  await slider.fill("70");
  assert.equal(await page.locator(".wipe span").evaluate(el => el.style.left), "70%");
  await page.locator(".works button").first().click();
  await page.locator("dialog.print[open] img").waitFor();
  await page.keyboard.press("Escape");
  await page.locator("dialog.print").waitFor({ state: "hidden" });
  await page.locator(".shortcuts").getByRole("button", { name: "아웃도어", exact: true }).click();
  await page.waitForURL(url => url.pathname === "/explore");
  await page.getByRole("button", { name: "아웃도어", exact: true, pressed: true }).waitFor();
  console.log("PASS team discover UI: automatic banner and category shortcut");
  await page.goto("/explore");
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
    ["촬영 레퍼런스", "의류 촬영 레퍼런스 찾아줘", "의류"],
    ["스튜디오 추천", "의류 촬영 스튜디오 추천해줘", "의류"],
    ["내 프로젝트", "지금 내가 처리해야 할 일이 뭐야?"],
    ["고객센터", "운영사 고객센터에 문의하고 싶어"],
  ];
  async function chooseQuick([label, question, category], baseline = false) {
    const matches = "**/api/chatbot";
    const stripQuickAction = route => {
      const { quickAction, category: _category, ...payload } = route.request().postDataJSON();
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
    if (category) {
      const picker = chat.getByRole("group", { name: "촬영 분야 선택" });
      await picker.getByRole("button", { name: category, exact: true }).click();
    }
    const received = await response;
    assert.equal(received.request().postDataJSON().message, question);
    assert.equal(received.request().postDataJSON().category, baseline ? undefined : category);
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
  await chat.getByText("의류 촬영 예시 1", { exact: true }).waitFor();
  assert.equal(await chat.locator(".chatbotReferences a").count(), 2);
  for (const image of await chat.locator(".chatbotReferences img").all()) {
    assert.ok(await image.evaluate((element) => element.complete && element.naturalWidth > 0));
  }
  assert.equal(reference.references.length, 2);
  const referenceTarget = new URL(reference.actions.find((action) => action.url).url);
  assert.equal(referenceTarget.hostname, "kr.pinterest.com");
  assert.match(referenceTarget.searchParams.get("q"), /의류/);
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
  console.log("PASS two-column recommendation cards and category-specific questions");

  const studios = await ask("원피스 촬영 스튜디오 추천해줘");
  await chat.locator(".chatbotStudioRecommendation").filter({ hasText: /^1위/ }).last().waitFor();
  assert.deepEqual(studios.actions.filter((action) => action.studioId).map((action) => action.studioId), [1, 6, 109]);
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

  await signIn(9, "/brand");
  await page.setViewportSize({ width: 1280, height: 850 });
  const studioSession = await browser.newContext({ baseURL, extraHTTPHeaders: { "x-ppadeon": "web" } });
  assert.equal((await studioSession.request.post("/api/auth", { data: { mode: "demo", id: 1 } })).status(), 200);
  const day = new Date();
  day.setDate(day.getDate() + 1);
  const today = day.toLocaleDateString("sv-SE");
  const dates = { sample: today, shoot: today, due: today };
  const created = await api("/api/job", {
    action: "new", studio: 1, title: "챗봇 다음 작업 가상 의뢰",
    budget: "협의", criteria: "흰 배경", cuts: "정면", ...dates,
  });
  assert.equal(created.status(), 200);
  const jobId = await created.json();
  const act = async (client, action, fields = {}) => {
    const state = await (await context.request.get("/api/state")).json();
    const version = state.jobs.find((job) => job.id === jobId).events.length;
    const result = await client.post("/api/job", {
      headers: { "x-ppadeon": "web" }, data: { id: jobId, version, action, ...fields },
    });
    assert.equal(result.status(), 200, await result.text());
  };
  await act(studioSession.request, "quote", {
    ...dates, valid: today, arrival: today, reply: today,
    testCost: 0, mainCost: 1000, editCost: 0, otherCost: 0, terms: "가상 의뢰",
  });
  await act(context.request, "approve");
  await act(context.request, "send");
  await act(studioSession.request, "receive");
  await open.click();
  const waiting = await chooseQuick(quickQuestions[2]);
  assert.deepEqual(waiting.actions, [{
    label: "프로젝트 상태 보기", page: "brand", jobId, projectAction: "project_status",
  }]);
  const raw = execFileSync(process.env.PYTHON || "python", [
    "-c", "from PIL import Image; import sys; Image.new('RGB',(12,12),'blue').save(sys.stdout.buffer,'PNG')",
  ]);
  const uploaded = await studioSession.request.post("/api/upload?job=" + jobId, {
    multipart: { file: { name: "sample.png", mimeType: "image/png", buffer: raw } },
  });
  assert.equal(uploaded.status(), 200);
  await act(studioSession.request, "sample", { photo: await uploaded.json() });
  await button("프로젝트 상태 보기").click();
  await chat.getByText("프로젝트 상태가 바뀌었어요. 최신 안내를 확인해 주세요.").waitFor();
  assert.equal(await button("프로젝트 상태 보기").count(), 0);
  await button("샘플 검수로 이동").click();
  await page.waitForURL("**/brand#" + jobId);
  await page.getByRole("button", { name: "샘플 승인", exact: true }).waitFor();

  await open.click();
  await chooseQuick(quickQuestions[2]);
  const adminSession = await browser.newContext({ baseURL, extraHTTPHeaders: { "x-ppadeon": "web" } });
  assert.equal((await adminSession.request.post("/api/auth", { data: { mode: "demo", id: 10 } })).status(), 200);
  const toggleBrand = async (active) => {
    const response = await adminSession.request.post("/api/toggle", {
      data: { id: 9, active, reason: "프로젝트 추천 권한 검증" },
    });
    assert.equal(response.status(), 200);
  };
  await toggleBrand(1);
  try {
    await button("샘플 검수로 이동").click();
    await chat.getByText("이 프로젝트는 현재 열 수 없어요.", { exact: true }).waitFor();
    assert.equal(await button("샘플 검수로 이동").count(), 0);
  } finally {
    await toggleBrand(0);
  }
  await studioSession.close();
  console.log("PASS project: stale action refreshed, correct project opened, revoked action removed");

  await button("챗봇 닫기").click();
  await open.click();
  const draftInput = chat.getByRole("textbox", { name: "챗봇에게 질문하기" });
  const nextFreeReply = (question) => page.waitForResponse((response) => {
    const r = response.request();
    return new URL(r.url()).pathname === "/api/chatbot" && r.method() === "POST"
      && r.postDataJSON().message === question && !r.postDataJSON().quickAction;
  });
  for (const [failure, question, label] of [
    [504, "가상 시간 초과 질문", /답변 시간이 초과됐어요/],
    [502, "가상 모델 장애 질문", /답변을 가져오지 못했어요/],
  ]) {
    const draft = " " + question + " ";
    await draftInput.fill(draft);
    const waitingForFailure = nextFreeReply(question);
    await button("질문 보내기").click();
    const dropped = await waitingForFailure;
    assert.equal(dropped.status(), failure);
    await chat.locator(".chatbotError").filter({ hasText: label }).waitFor();
    assert.equal(await draftInput.inputValue(), draft);

    const quick = await chooseQuick(quickQuestions[2]);
    assert.equal(quick.actions[0].jobId, jobId);
    assert.equal(await draftInput.inputValue(), draft);
    if (failure === 504) {
      await button("샘플 검수로 이동").click();
      await chat.waitFor({ state: "hidden" });
      await open.click();
      assert.equal(await draftInput.inputValue(), draft);
      await button("운영사 고객센터 문의 열기").click();
      await chat.getByRole("textbox", { name: "답변받을 이메일" }).fill("demo@example.test");
      await chat.getByRole("textbox", { name: "고객센터 문의 내용" }).fill("가상 모델 장애 이후 문의");
      await button("문의 접수").click();
      await chat.getByText("운영사 고객센터에 문의가 접수되었습니다.", { exact: true }).waitFor();
      assert.equal(await draftInput.inputValue(), draft);
    }

    await button("챗봇 닫기").click();
    await open.click();
    await button("대화 내역에서 확인").waitFor();
    assert.equal(await draftInput.inputValue(), draft);
    const waitingForRetry = nextFreeReply(question);
    await button("질문 보내기").click();
    const retry = await waitingForRetry;
    assert.equal(retry.status(), 200);
    assert.equal(retry.request().postDataJSON().requestId, dropped.request().postDataJSON().requestId);
    await page.waitForFunction(() => document.querySelector(".chatbotForm textarea")?.value === "");
    await chat.getByText("촬영 관리에서 프로젝트 상태와 다음 단계를 확인할 수 있어요.", { exact: true }).last().waitFor();
    assert.equal(await draftInput.inputValue(), "");
  }
  console.log("PASS model 504/502: draft preserved across project and support, retry reused request ID");

  const peer = await page.context().newPage();
  try {
    await peer.goto("/brand");
    const notice = chat.getByRole("button", { name: "대화 내역에서 확인" });
    const brandId = await page.evaluate(async () => (await (await fetch("/api/state")).json()).user.id);
    const prefix = `ppadeon:chat:pending:${brandId}:`;
    await peer.evaluate(key => {
      localStorage.setItem(key + "old", (Date.now() - 901000) + ":old");
      localStorage.setItem(key + "first", Date.now() + ":first");
      localStorage.setItem(key + "second", Date.now() + ":second");
    }, prefix);
    await notice.waitFor();
    await peer.evaluate(key => localStorage.removeItem(key + "first"), prefix);
    await page.waitForFunction(key => !localStorage.getItem(key + "old"), prefix);
    assert.ok(await notice.isVisible());
    await peer.evaluate(key => localStorage.removeItem(key + "second"), prefix);
    await notice.waitFor({ state: "hidden" });
    console.log("PASS pending request notices sync across tabs and expire independently");
  } finally {
    await peer.close();
  }

  await page.setViewportSize({ width: 320, height: 760 });
  await signIn(9, "/brand");
  await open.click();
  const outdoor = await chooseQuick(["촬영 레퍼런스", "아웃도어 촬영 레퍼런스 찾아줘", "아웃도어"]);
  assert.match(new URL(outdoor.actions[0].url).searchParams.get("q"), /아웃도어/);
  await chat.getByText("아웃도어 촬영 예시 1", { exact: true }).waitFor();
  assert.equal(await chat.locator(".chatbotReferences img").count(), 2);
  for (const [category, hasMatch] of [["잡화 (ACC)", true], ["키즈", true], ["키즈", false]]) {
    if (!hasMatch) {
      // Only the temporary demo DB is used by this browser test.
      const { studios } = await (await context.request.get("/api/state")).json();
      const kids = studios.filter(studio => studio.categories?.includes("키즈"));
      assert.equal(kids.length, 6);
      for (const { id } of kids) {
        const result = await adminSession.request.post("/api/toggle", {
          data: { id, active: 1, reason: "키즈 스튜디오가 없을 때 대체 추천 검증" },
        });
        assert.equal(result.status(), 200);
      }
    }
    await signIn(9, "/brand");
    await open.click();
    await button("스튜디오 추천").click();
    const picker = chat.getByRole("group", { name: "촬영 분야 선택" });
    for (const name of ["의류", "잡화 (ACC)", "이너웨어", "아웃도어", "키즈"]) {
      await picker.getByRole("button", { name, exact: true }).waitFor();
    }
    assert.ok(await picker.evaluate((el) => el.scrollWidth <= el.clientWidth));
    assert.ok(await picker.evaluate(el => {
      const short = [...el.querySelectorAll("button")].find(button => button.textContent === "의류");
      const long = [...el.querySelectorAll("button")].find(button => button.textContent === "잡화 (ACC)");
      return short.getBoundingClientRect().width < long.getBoundingClientRect().width;
    }));
    const received = page.waitForResponse(r => r.url().endsWith("/api/chatbot"));
    await picker.getByRole("button", { name: category, exact: true }).click();
    const response = await received;
    assert.equal(response.status(), 200);
    const answer = await response.json();
    const recommendedIds = answer.actions.filter(action => action.studioId).map(action => action.studioId);
    assert.ok(recommendedIds.length > 0);
    if (!hasMatch) {
      await chat.getByText(/다른 분야의 스튜디오에 촬영 가능 여부/).waitFor();
    }
    await button(hasMatch ? `${category} 스튜디오 찾기` : "전체 스튜디오 보기").click();
    await page.waitForURL(url =>
      url.pathname === "/explore" && url.searchParams.get("category") === (hasMatch ? category : null),
    );
    const tabs = page.locator(".tabs");
    const selected = tabs.getByRole("button", hasMatch
      ? { name: category, exact: true, pressed: true }
      : { pressed: true });
    const filterState = hasMatch ? "visible" : "hidden";
    await tabs.waitFor();
    await selected.waitFor({ state: filterState });
    const state = await (await context.request.get("/api/state")).json();
    for (const id of recommendedIds) {
      await page.getByRole("heading", { name: state.studios.find(studio => studio.id === id).name, exact: true }).waitFor();
    }
    await page.reload();
    await tabs.waitFor();
    await selected.waitFor({ state: filterState });
  }
  await adminSession.close();
  await open.click();
  const alternative = await chooseQuick(["스튜디오 추천", "키즈 촬영 스튜디오 추천해줘", "키즈"]);
  const offer = alternative.actions.find(action => action.studioId);
  assert.equal(offer.recommendation.rank, null);
  await chat.locator(".chatbotStudioRecommendation").filter({ hasText: "촬영 가능 여부 문의" }).last().waitFor();
  await button(offer.label).click();
  await page.getByRole("heading", { name: "새 촬영 의뢰" }).waitFor();
  console.log("PASS mobile categories: matching studios, alternatives, explore filters and quote action");

  let pinterestConnected = false;
  await page.route("**/api/pinterest/**", async route => {
    const path = new URL(route.request().url()).pathname;
    if (path.endsWith("/complete")) {
      assert.deepEqual(route.request().postDataJSON(), { state: "ppa-pinterest-demo", code: "test-code" });
      pinterestConnected = true;
    } else if (path.endsWith("/disconnect")) {
      pinterestConnected = false;
    }
    const data = path.endsWith("/pins")
      ? { items: [{ id: "101", title: "제품 레퍼런스", image: null, link: "https://www.pinterest.com/pin/101/" }], cursor: null }
      : path.endsWith("/boards")
        ? { items: [{ id: "10", name: "제품 촬영 보드" }], cursor: null }
        : { available: true, connected: pinterestConnected };
    await route.fulfill({ json: data });
  });
  await page.goto("/brand?state=ppa-pinterest-demo&code=test-code");
  const pinterest = chat.getByRole("region", { name: "Pinterest 촬영 레퍼런스" });
  await pinterest.getByRole("button", { name: "제품 촬영 보드" }).click();
  assert.equal(new URL(page.url()).search, "");
  const originalPin = pinterest.getByRole("link", { name: /제품 레퍼런스/ });
  assert.equal(await originalPin.getAttribute("href"), "https://www.pinterest.com/pin/101/");
  await pinterest.getByRole("button", { name: "계정 연결 해제" }).click();
  await pinterest.getByRole("button", { name: "Pinterest 계정 연결" }).waitFor();
  await pinterest.getByRole("button", { name: "돌아가기" }).click();
  await button("촬영 레퍼런스").click();
  await button("내 Pinterest 보드").click();
  await pinterest.getByRole("button", { name: "Pinterest 계정 연결" }).waitFor();
  console.log("PASS Pinterest callback, board selection, original Pin link and disconnect");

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
