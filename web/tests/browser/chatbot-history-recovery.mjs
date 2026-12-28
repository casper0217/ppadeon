import assert from "node:assert/strict";
import { existsSync, readFileSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { setTimeout as delay } from "node:timers/promises";
import { chromium } from "playwright-core";

const baseURL = process.env.PPA_HISTORY_TEST_URL;
assert.match(baseURL, /^http:\/\/127\.0\.0\.1:\d+$/);
const tokens = JSON.parse(process.env.PPA_HISTORY_TEST_TOKENS);
const turns = JSON.parse(process.env.PPA_HISTORY_TEST_TURNS);
const users = JSON.parse(process.env.PPA_HISTORY_TEST_USERS);
const login = JSON.parse(process.env.PPA_HISTORY_TEST_OTHER_LOGIN);
const historyPath = "/api/chatbot/history";
const deletePath = historyPath + "/delete";
const previousAnswer = "가상 유지 대상 질문의 답변";
const currentAnswer = "다른 계정의 가상 질문의 답변";
const committedQuestion = "전달 지연 검증용 가상 질문";
const pendingQuestion = "생성 지연 검증용 가상 질문";
const replayQuestion = "두 탭 동시 재시도 검증용 가상 질문";
const conflictingQuestion = "같은 요청 ID로 바꿔 보낸 가상 질문";
const delayedDeletedQuestion = "삭제 후 성공 응답 도착 검증용 가상 질문";
const statusRetryQuestion = "상태 확인 실패 뒤 재시도할 가상 질문";
const statusReloadQuestion = "상태 확인 실패 뒤 새로고침할 가상 질문";
const statusHistoryQuestion = "상태 확인 실패 뒤 내역에서 찾을 가상 질문";
const statusHistoryRetryQuestion = "내역 조회 실패 뒤 다시 불러올 가상 질문";
const modelFiles = dirname(process.env.PPA_HISTORY_TEST_FAULT);
const browser = await chromium.launch({ channel: "msedge", headless: true });

async function account(role) {
  const context = await browser.newContext({ baseURL, extraHTTPHeaders: { "x-ppadeon": "web" } });
  await context.addCookies([{ name: "ppd_demo24", value: tokens[role], url: baseURL, httpOnly: true }]);
  await context.route(/^https?:\/\//, (route) =>
    route.request().url().startsWith(baseURL + "/") ? route.continue() : route.abort(),
  );
  return context;
}

async function ids(context, path = historyPath) {
  const response = await context.request.get(path);
  assert.equal(response.status(), 200);
  return (await response.json()).turns.map(turn => turn.id);
}

async function openChat(page) {
  await page.getByRole("button", { name: "업무 도우미 챗봇 열기", exact: true }).click();
  return page.getByRole("dialog", { name: "브랜드 업무 도우미 챗봇" });
}

function chatButton(chat, name) {
  return chat.getByRole("button", { name, exact: true });
}

async function deleteFromTab(page, chat, id, answer) {
  const response = page.waitForResponse((result) => result.url().endsWith(deletePath));
  page.once("dialog", dialog => dialog.accept());
  await chat.locator(".chatbotMessage.assistant").filter({ hasText: answer })
    .getByRole("button", { name: "이 질문과 답변 삭제", exact: true }).click();
  const result = await response;
  assert.equal(result.request().postDataJSON().id, id);
  assert.equal(result.status(), 200);
  assert.deepEqual(await result.json(), { ok: true });
  await chat.getByText("선택한 질문과 답변을 삭제했습니다.", { exact: true }).waitFor();
}

async function verifyTwoTabs(brand) {
  const first = await brand.newPage();
  const second = await brand.newPage();
  try {
    const [firstChat, secondChat] = await Promise.all([first, second].map(async (tab) => {
      tab.setDefaultTimeout(10000);
      await tab.goto("/brand");
      const chat = await openChat(tab);
      await chatButton(chat, "대화 내역").click();
      return chat;
    }));

    for (const [key, question, remaining] of [
      ["tabRetry", "두 탭 삭제 재시도 질문", [turns.delete, turns.keep, turns.tabReload]],
      ["tabReload", "두 탭 다시 불러오기 질문", [turns.delete, turns.keep]],
    ]) {
      const answer = question + "의 답변";
      for (const tab of [firstChat, secondChat]) {
        await tab.getByText(question, { exact: true }).waitFor();
        await tab.getByText(answer, { exact: true }).waitFor();
      }
      await deleteFromTab(first, firstChat, turns[key], answer);
      assert.deepEqual(await ids(brand), remaining);

      if (key === "tabRetry") {
        await secondChat.getByText(answer, { exact: true }).waitFor();
        await deleteFromTab(second, secondChat, turns[key], answer);
      } else {
        await chatButton(secondChat, "새 대화로 돌아가기").click();
        const response = second.waitForResponse((result) => result.url().endsWith(historyPath));
        await chatButton(secondChat, "대화 내역").click();
        assert.equal((await response).status(), 200);
      }

      for (const chat of [firstChat, secondChat]) {
        await chat.getByText("가상 유지 대상 질문의 답변", { exact: true }).waitFor();
        assert.equal(await chat.getByText(question, { exact: true }).count(), 0);
        assert.equal(await chat.getByText(answer, { exact: true }).count(), 0);
      }
      assert.deepEqual(await ids(brand), remaining);
      console.log(`PASS two tabs: ${key === "tabRetry" ? "repeat delete" : "refresh history"}`);
    }
  } finally {
    await Promise.all([first.close(), second.close()]);
  }
}

async function holdNextResponse(page, path) {
  const captured = Promise.withResolvers();
  const release = Promise.withResolvers();
  await page.route(`**${path}`, async (route) => {
    try {
      const response = await route.fetch();
      captured.resolve(await response.json());
      await release.promise;
      await route.fulfill({ response, headers: { ...response.headers(), "x-test-held-response": "1" } });
    } catch (error) {
      captured.reject(error);
      throw error;
    }
  }, { times: 1 });
  return { captured: captured.promise, release: release.resolve };
}

async function logout(page) {
  await page.getByRole("button", { name: "동명 가상 브랜드", exact: true }).click();
  const response = page.waitForResponse((result) => result.url().endsWith("/api/auth"));
  await page.getByRole("button", { name: "로그아웃", exact: true }).click();
  assert.equal((await response).status(), 200);
}

async function verifyLogoutInAnotherTab(brand, staleTab, chat) {
  const signedOutTab = await brand.newPage();
  signedOutTab.setDefaultTimeout(10000);
  await signedOutTab.goto("/brand");
  await signedOutTab.getByRole("button", { name: "북마크", exact: true }).click();
  await signedOutTab.waitForURL("**/saved");
  const signedOutChat = await openChat(signedOutTab);
  await chatButton(signedOutChat, "대화 내역").click();
  const priorAnswer = signedOutChat.getByText(previousAnswer, { exact: true });
  await priorAnswer.waitFor();
  await chatButton(signedOutChat, "새 대화로 돌아가기").click();
  const delayed = await holdNextResponse(signedOutTab, historyPath);
  await chatButton(signedOutChat, "대화 내역").click();
  const oldHistory = await delayed.captured;
  assert.equal(oldHistory.enabled, true);
  assert.ok(oldHistory.turns.some((turn) => turn.id === turns.keep && turn.response.answer === previousAnswer));
  await signedOutChat.getByText("이전 대화를 불러오고 있어요…", { exact: true }).waitFor();
  await chatButton(signedOutChat, "챗봇 닫기").click();
  await chatButton(chat, "대화 내역").click();
  const retained = chat.getByText("가상 유지 대상 질문의 답변", { exact: true });
  await retained.waitFor();
  await logout(signedOutTab);

  const deletion = staleTab.waitForResponse((result) => result.url().endsWith(deletePath));
  staleTab.once("dialog", dialog => dialog.accept());
  await chat.locator(".chatbotMessage.assistant").filter({ hasText: "가상 유지 대상 질문의 답변" })
    .getByRole("button", { name: "이 질문과 답변 삭제", exact: true }).click();
  const denied = await deletion;
  assert.equal(denied.request().postDataJSON().id, turns.keep);
  assert.equal(denied.status(), 403);
  const signIn = chat.getByText("브랜드 계정으로 로그인해 주세요.", { exact: true });
  await signIn.waitFor();
  const retainedAfterDenial = await retained.count();

  await chatButton(chat, "새 대화로 돌아가기").click();
  const history = staleTab.waitForResponse((result) => result.url().endsWith(historyPath));
  await chatButton(chat, "대화 내역").click();
  const unavailable = await history;
  assert.equal(unavailable.status(), 403);
  assert.equal(Object.hasOwn(await unavailable.json(), "turns"), false);

  // Replay the signed-out session explicitly as well as checking the browser request.
  const cookie = { cookie: `ppd_demo24=${tokens.owner}` };
  assert.equal((await brand.request.get(historyPath, { headers: cookie })).status(), 403);
  assert.equal((await brand.request.post(deletePath, { headers: cookie, data: { id: turns.keep } })).status(), 403);
  console.log("PASS logout: lookup and delete rejected without or with the old session cookie");
  await signIn.waitFor();
  assert.equal(retainedAfterDenial, 0);
  assert.equal(await retained.count(), 0);
  console.log("PASS logout: the stale tab showed the sign-in prompt and cleared displayed history");
  return { signedOutTab, releaseHistory: delayed.release };
}

async function signInAsOther(page) {
  await page.getByRole("button", { name: "회원가입/로그인", exact: true }).waitFor();
  assert.equal(await page.getByRole("dialog", { name: "브랜드 업무 도우미 챗봇" }).count(), 0);
  await page.getByRole("button", { name: "회원가입/로그인", exact: true }).click();
  await page.getByRole("button", { name: "기존 계정 로그인", exact: true }).click();
  await page.getByLabel("이메일", { exact: true }).fill(login.email);
  await page.getByLabel("비밀번호", { exact: true }).fill(login.password);
  const signedIn = page.waitForResponse((result) => result.url().endsWith("/api/auth"));
  await page.getByRole("button", { name: "로그인", exact: true }).click();
  const response = await signedIn;
  assert.equal(response.status(), 200);
  const user = await response.json();
  assert.equal(user.id, users.other);
  assert.notEqual(user.id, users.owner);
  assert.equal(user.name, "동명 가상 브랜드");
}

async function verifySameNameAccountSwitch(brand, page) {
  await signInAsOther(page);
  const chat = await openChat(page);
  await chatButton(chat, "대화 내역").click();
  const ownEntry = chat.locator(".chatbotMessage.assistant").filter({ hasText: currentAnswer });
  await ownEntry.getByText(currentAnswer, { exact: true }).waitFor();
  for (const formerQuestion of ["가상 유지 대상 질문", "내역 장애 후 새 질문"]) {
    assert.equal(await chat.getByText(formerQuestion, { exact: true }).count(), 0);
  }
  assert.equal(await chat.getByText(previousAnswer, { exact: true }).count(), 0);
  const removeName = { name: "이 질문과 답변 삭제", exact: true };
  assert.equal(await chat.getByRole("button", removeName).count(), 1);
  assert.equal(await ownEntry.getByRole("button", removeName).count(), 1);
  assert.deepEqual(await ids(brand), [turns.other]);

  const oldDeletion = await brand.request.post(deletePath, { data: { id: turns.keep } });
  assert.equal(oldDeletion.status(), 404);
  assert.deepEqual(await ids(brand), [turns.other]);
  console.log("PASS same tab account switch: only the new account's history and delete button were shown");
}

async function watchForChatText(page, text) {
  await page.evaluate((oldAnswer) => {
    const audit = { exposed: false, observer: null };
    audit.observer = new MutationObserver(() => {
      if (document.querySelector(".chatbotMessages")?.textContent.includes(oldAnswer)) {
        audit.exposed = true;
      }
    });
    audit.observer.observe(document.body, { childList: true, subtree: true, characterData: true });
    window.historyNavigationAudit = audit;
  }, text);
  return () => page.evaluate(() => {
    const audit = window.historyNavigationAudit;
    audit.observer.disconnect();
    delete window.historyNavigationAudit;
    return audit.exposed;
  });
}

async function verifyDelayedHistory(brand, page, releaseHistory) {
  const chat = page.getByRole("dialog", { name: "브랜드 업무 도우미 챗봇" });
  const exposed = await watchForChatText(page, previousAnswer);
  const pending = page.waitForResponse((response) => response.headers()["x-test-held-response"] === "1");
  releaseHistory();
  const oldResponse = await pending;
  assert.equal(oldResponse.status(), 200);
  assert.ok((await oldResponse.json()).turns.some((turn) => turn.id === turns.keep));
  await page.evaluate(() => new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(resolve))));
  await chat.getByText(currentAnswer, { exact: true }).waitFor();
  assert.equal(await chat.getByText(previousAnswer, { exact: true }).count(), 0);
  assert.equal(await exposed(), false);
  assert.deepEqual(await ids(brand), [turns.other]);
  console.log("PASS delayed history: the first account's response arrived after the switch without rendering");
}

async function verifyBrowserNavigation(brand, page) {
  const chat = page.getByRole("dialog", { name: "브랜드 업무 도우미 챗봇" });
  const exposed = await watchForChatText(page, previousAnswer);

  async function navigate(move) {
    const state = page.waitForResponse((result) => result.url().endsWith("/api/state"));
    await move();
    const response = await state;
    assert.equal(response.status(), 200);
    assert.equal((await response.json()).user.id, users.other);
    await chat.getByText(currentAnswer, { exact: true }).waitFor();
    assert.equal(await chat.getByText(previousAnswer, { exact: true }).count(), 0);
  }

  const signedInPath = new URL(page.url()).pathname;
  let backSteps = 0;
  while (new URL(page.url()).pathname !== "/saved" && backSteps < 6) {
    await navigate(() => page.goBack());
    backSteps += 1;
  }
  assert.equal(new URL(page.url()).pathname, "/saved");
  assert.ok(backSteps > 0);
  for (let step = 0; step < backSteps; step += 1) {
    await navigate(() => page.goForward());
  }
  assert.equal(new URL(page.url()).pathname, signedInPath);
  assert.equal(await exposed(), false);
  assert.deepEqual(await ids(brand), [turns.other]);
  console.log(`PASS browser navigation: ${backSteps} back and ${backSteps} forward steps stayed in the new account`);
}

async function sendFreeQuestion(chat, question) {
  await chat.getByRole("textbox", { name: "챗봇에게 질문하기" }).fill(question);
  await chatButton(chat, "질문 보내기").click();
}

async function waitForTestCondition(condition, description) {
  for (let attempt = 0; attempt < 160; attempt += 1) {
    if (condition()) return;
    await delay(50);
  }
  assert.fail(description);
}

function replayQuestionFromTab(tab, body) {
  return tab.evaluate(async (sameBody) => {
    const response = await fetch("/api/chatbot", {
      method: "POST",
      headers: { "x-ppadeon": "web", "Content-Type": "application/json" },
      body: JSON.stringify(sameBody),
    });
    return { status: response.status, data: await response.json() };
  }, body);
}

async function verifyConcurrentFreeQuestionRetries(other) {
  const brand = await account("answerOwner");
  const [first, second] = await Promise.all([brand.newPage(), brand.newPage()]);
  const releaseModel = join(modelFiles, "release-replay-model");
  try {
    await Promise.all([first, second].map(async (tab) => {
      tab.setDefaultTimeout(10000);
      await tab.goto("/brand");
    }));
    const chat = await openChat(first);
    const lostResponse = Promise.withResolvers();
    lostResponse.promise.catch(() => {});
    await first.route("**/api/chatbot", async (route) => {
      try {
        const body = route.request().postDataJSON();
        assert.equal(body.message, replayQuestion);
        assert.match(body.requestId, /^[0-9a-f-]{36}$/);
        writeFileSync(join(modelFiles, "replay-request-id"), body.requestId);
        const response = await route.fetch();
        assert.equal(response.status(), 200);
        const bodyFromServer = await response.json();
        await route.abort("connectionreset");
        lostResponse.resolve(bodyFromServer);
      } catch (error) {
        lostResponse.reject(error);
        throw error;
      }
    }, { times: 1 });

    const original = first.waitForRequest((request) => request.url().endsWith("/api/chatbot"));
    await sendFreeQuestion(chat, replayQuestion);
    const body = (await original).postDataJSON();
    await waitForTestCondition(() => existsSync(join(modelFiles, "replay-model-started")),
      "The original request must enter the mock model before the retries");

    const retries = Promise.all([first, second].map((tab) => replayQuestionFromTab(tab, body)));
    retries.catch(() => {});
    const attempts = join(modelFiles, "replay-lock-attempts");
    await waitForTestCondition(() => existsSync(attempts) && readFileSync(attempts, "utf8").trim().split("\n").length === 3,
      "Both retries must reach the advisory lock while the original model call is pending");
    writeFileSync(releaseModel, "");

    const savedAnswer = await lostResponse.promise;
    assert.ok(Number.isInteger(savedAnswer.turnId));
    assert.equal(savedAnswer.answer, replayQuestion + "의 모의 답변");
    for (const replay of await retries) {
      assert.equal(replay.status, 200);
      assert.deepEqual(replay.data, savedAnswer);
    }
    await chat.getByText(/답변을 가져오지 못했어요/).waitFor();
    assert.equal(await chatButton(chat, "대화 내역 열기").count(), 0);
    assert.equal(await chat.getByRole("textbox", { name: "챗봇에게 질문하기" }).inputValue(), replayQuestion);
    const uiRetry = first.waitForResponse((response) => response.url().endsWith("/api/chatbot"));
    await chatButton(chat, "질문 보내기").click();
    const uiResponse = await uiRetry;
    assert.equal(uiResponse.request().postDataJSON().requestId, body.requestId);
    assert.equal(uiResponse.status(), 200);
    assert.deepEqual(await uiResponse.json(), savedAnswer);
    await chat.getByText(savedAnswer.answer, { exact: true }).waitFor();
    assert.equal((await ids(brand)).filter((id) => id === savedAnswer.turnId).length, 1);
    console.log("PASS concurrent free question retries: both tabs received the original saved turn after a lost response");

    const conflict = await replayQuestionFromTab(second, { ...body, message: conflictingQuestion });
    assert.equal(conflict.status, 409);
    assert.deepEqual(conflict.data, { detail: "같은 요청 ID에 다른 질문을 사용할 수 없습니다." });
    const history = await brand.request.get(historyPath);
    assert.equal(history.status(), 200);
    const stored = (await history.json()).turns;
    assert.equal(stored.some((turn) => turn.question === conflictingQuestion), false);
    const originalTurn = stored.filter((turn) => turn.id === savedAnswer.turnId);
    assert.equal(originalTurn.length, 1);
    assert.equal(originalTurn[0].question, replayQuestion);
    assert.equal(originalTurn[0].response.answer, savedAnswer.answer);
    await chatButton(chat, "대화 내역").click();
    await chat.getByText(savedAnswer.answer, { exact: true }).waitFor();
    assert.equal(await chat.getByText(replayQuestion, { exact: true }).count(), 1);
    assert.equal(await chat.getByText(conflictingQuestion, { exact: true }).count(), 0);
    console.log("PASS changed question under the same request ID: 409, original question and answer preserved");

    const secondChat = await openChat(second);
    const sentAgain = second.waitForResponse((response) => response.url().endsWith("/api/chatbot"));
    await sendFreeQuestion(secondChat, replayQuestion);
    const newResponse = await sentAgain;
    const newBody = newResponse.request().postDataJSON();
    assert.equal(newBody.message, body.message);
    assert.match(newBody.requestId, /^[0-9a-f-]{36}$/);
    assert.notEqual(newBody.requestId, body.requestId);
    assert.equal(newResponse.status(), 200);
    const newAnswer = await newResponse.json();
    assert.ok(Number.isInteger(newAnswer.turnId));
    assert.notEqual(newAnswer.turnId, savedAnswer.turnId);
    assert.equal(newAnswer.answer, replayQuestion + "의 두 번째 모의 답변");
    writeFileSync(join(modelFiles, "new-question-request-id"), newBody.requestId);
    await secondChat.getByText(newAnswer.answer, { exact: true }).waitFor();

    await chatButton(secondChat, "대화 내역").click();
    await secondChat.getByText(savedAnswer.answer, { exact: true }).waitFor();
    await secondChat.getByText(newAnswer.answer, { exact: true }).waitFor();
    assert.equal(await secondChat.getByText(replayQuestion, { exact: true }).count(), 2);
    const refreshed = await brand.request.get(historyPath);
    assert.equal(refreshed.status(), 200);
    const sameQuestion = (await refreshed.json()).turns.filter((turn) => turn.question === replayQuestion);
    assert.equal(sameQuestion.length, 2);
    assert.deepEqual(sameQuestion.find((turn) => turn.id === savedAnswer.turnId), originalTurn[0]);
    assert.equal(sameQuestion.find((turn) => turn.id === newAnswer.turnId)?.response.answer, newAnswer.answer);
    console.log("PASS same question under a new request ID: two distinct answers and unchanged original history");

    await deleteFromTab(second, secondChat, newAnswer.turnId, newAnswer.answer);
    await secondChat.getByText(newAnswer.answer, { exact: true }).waitFor({ state: "hidden" });
    await secondChat.getByText(savedAnswer.answer, { exact: true }).waitFor();
    const deletedReplay = await replayQuestionFromTab(first, newBody);
    assert.equal(deletedReplay.status, 410);
    assert.deepEqual(deletedReplay.data, { detail: "삭제된 대화입니다. 새로운 질문을 입력해 주세요." });

    const afterDelete = await brand.request.get(historyPath);
    assert.equal(afterDelete.status(), 200);
    const remaining = (await afterDelete.json()).turns;
    assert.equal(remaining.some((turn) => turn.id === newAnswer.turnId), false);
    assert.deepEqual(remaining.filter((turn) => turn.question === replayQuestion), originalTurn);
    assert.equal(await secondChat.getByText(replayQuestion, { exact: true }).count(), 1);
    assert.equal(await secondChat.getByText(newAnswer.answer, { exact: true }).count(), 0);
    console.log("PASS deleted request retry: 410, only the other turn with the same question remains");

    await chatButton(chat, "새 대화로 돌아가기").click();
    const delayed = await holdNextResponse(first, "/api/chatbot");
    try {
      await sendFreeQuestion(chat, delayedDeletedQuestion);
      const oldReply = await delayed.captured;
      assert.ok(Number.isInteger(oldReply.turnId));
      const statusPath = `${historyPath}/${oldReply.turnId}/status`;
      const beforeDeletion = await brand.request.get(statusPath);
      assert.equal(beforeDeletion.status(), 200);
      assert.deepEqual(await beforeDeletion.json(), { available: true });
      assert.equal((await other.request.get(statusPath)).status(), 404);
      await chatButton(secondChat, "새 대화로 돌아가기").click();
      await chatButton(secondChat, "대화 내역").click();
      await secondChat.getByText(oldReply.answer, { exact: true }).waitFor();
      await deleteFromTab(second, secondChat, oldReply.turnId, oldReply.answer);

      const exposed = await watchForChatText(first, oldReply.answer);
      const delivered = first.waitForResponse((response) => response.headers()["x-test-held-response"] === "1");
      const checked = first.waitForResponse((response) => response.url().endsWith(statusPath));
      delayed.release();
      assert.equal((await delivered).status(), 200);
      assert.equal((await checked).status(), 410);
      await chat.getByText("삭제된 대화입니다. 새로운 질문을 입력해 주세요.", { exact: true }).waitFor();
      assert.equal(await exposed(), false);
      assert.equal(await chat.getByText(oldReply.answer, { exact: true }).count(), 0);
      assert.equal(await chat.getByText(delayedDeletedQuestion, { exact: true }).count(), 0);
      assert.ok(!(await ids(brand)).includes(oldReply.turnId));
      assert.ok((await ids(brand)).includes(savedAnswer.turnId));
      assert.equal((await other.request.get(statusPath)).status(), 404);
      writeFileSync(join(modelFiles, "delayed-deleted-turn-id"), String(oldReply.turnId));
      console.log("PASS delayed success arrived after deletion: status was 410 and response never rendered");
    } finally {
      delayed.release();
    }
  } finally {
    writeFileSync(releaseModel, "");
    await brand.close();
  }
}

async function verifyStatusCheckRetry() {
  const brand = await account("other");
  try {
    const page = await brand.newPage();
    page.setDefaultTimeout(10000);
    await page.goto("/brand");
    const chat = await openChat(page);
    const draft = chat.getByRole("textbox", { name: "챗봇에게 질문하기", exact: true });
    const isQuestion = (result) => new URL(result.url()).pathname === "/api/chatbot";
    const isTurnStatus = (result) => {
      const path = new URL(result.url()).pathname;
      return path.startsWith(`${historyPath}/`) && path.endsWith("/status");
    };

    async function saveWithFailedStatus(question) {
      writeFileSync(join(modelFiles, "fail-turn-status"), "");
      const submitted = page.waitForResponse(isQuestion);
      const statusFailed = page.waitForResponse(isTurnStatus);
      await sendFreeQuestion(chat, question);
      const response = await submitted;
      assert.equal(response.status(), 200);
      const answer = await response.json();
      const body = response.request().postDataJSON();
      assert.match(body.requestId, /^[0-9a-f-]{36}$/);
      assert.ok(Number.isInteger(answer.turnId));
      assert.equal(answer.answer, question + "의 모의 답변");
      const failed = await statusFailed;
      assert.equal(new URL(failed.url()).pathname, `${historyPath}/${answer.turnId}/status`);
      assert.equal(failed.status(), 503);
      assert.deepEqual(await failed.json(), { detail: "대화 상태를 확인하지 못했습니다. 잠시 후 다시 시도해 주세요." });
      await chat.getByText("답변은 저장됐어요. 대화 내역에서 확인할 수 있어요.", { exact: true }).waitFor();
      await chatButton(chat, "대화 내역 열기").waitFor();
      assert.equal(await draft.inputValue(), question);
      assert.equal(await chat.getByText(answer.answer, { exact: true }).count(), 0);
      return { answer, body };
    }

    async function savedTurns(questionText) {
      const response = await brand.request.get(historyPath);
      assert.equal(response.status(), 200);
      return (await response.json()).turns.filter(({ question }) => question === questionText);
    }

    const { answer: firstAnswer, body: firstBody } = await saveWithFailedStatus(statusRetryQuestion);
    const beforeRetry = await savedTurns(statusRetryQuestion);
    assert.equal(beforeRetry.length, 1);
    assert.equal(beforeRetry[0].id, firstAnswer.turnId);
    assert.equal(beforeRetry[0].response.answer, firstAnswer.answer);

    const resent = page.waitForResponse(isQuestion);
    const statusRecovered = page.waitForResponse(isTurnStatus);
    await chatButton(chat, "질문 보내기").click();
    const retryResponse = await resent;
    assert.equal(retryResponse.status(), 200);
    assert.deepEqual(retryResponse.request().postDataJSON(), firstBody);
    assert.deepEqual(await retryResponse.json(), firstAnswer);
    const recovered = await statusRecovered;
    assert.equal(new URL(recovered.url()).pathname, `${historyPath}/${firstAnswer.turnId}/status`);
    assert.equal(recovered.status(), 200);
    await chat.getByText(firstAnswer.answer, { exact: true }).waitFor();
    assert.equal(await draft.inputValue(), "");
    assert.deepEqual(await savedTurns(statusRetryQuestion), beforeRetry);
    writeFileSync(join(modelFiles, "status-retry-request-id"), firstBody.requestId);
    console.log("PASS status check 503 after chat commit: same request and turn, displayed only after recovery");

    const { answer: reloadAnswer, body: reloadBody } = await saveWithFailedStatus(statusReloadQuestion);
    const beforeReload = await savedTurns(statusReloadQuestion);
    assert.equal(beforeReload.length, 1);
    assert.equal(beforeReload[0].id, reloadAnswer.turnId);
    assert.equal(beforeReload[0].response.answer, reloadAnswer.answer);

    let postsAfterFailure = 0;
    page.on("request", (request) => {
      if (request.method() === "POST" && new URL(request.url()).pathname === "/api/chatbot") postsAfterFailure += 1;
    });
    await page.reload({ waitUntil: "domcontentloaded" });
    const reopened = await openChat(page);
    assert.equal(await reopened.getByRole("textbox", { name: "챗봇에게 질문하기", exact: true }).inputValue(), "");
    await chatButton(reopened, "대화 내역").click();
    await reopened.getByText(reloadAnswer.answer, { exact: true }).waitFor();
    assert.equal(await reopened.getByText(statusReloadQuestion, { exact: true }).count(), 1);
    assert.equal(await reopened.getByText(reloadAnswer.answer, { exact: true }).count(), 1);
    assert.deepEqual(await savedTurns(statusReloadQuestion), beforeReload);
    assert.equal(postsAfterFailure, 0);
    writeFileSync(join(modelFiles, "status-reload-request-id"), reloadBody.requestId);
    console.log("PASS reload after status check 503: exactly one existing history turn, no new question POST");

    async function verifyHistoryShortcut(question, failHistory = false) {
      await chatButton(reopened, "새 대화로 돌아가기").click();
      const { answer, body } = await saveWithFailedStatus(question);
      const beforeOpen = await savedTurns(question);
      assert.equal(beforeOpen.length, 1);
      assert.equal(beforeOpen[0].id, answer.turnId);
      const requestsBeforeOpen = postsAfterFailure;
      const timeOrigin = await page.evaluate(() => performance.timeOrigin);
      const isHistory = (response) => new URL(response.url()).pathname === historyPath;
      if (failHistory) writeFileSync(process.env.PPA_HISTORY_TEST_FAULT, "");
      const loaded = page.waitForResponse(isHistory);
      await chatButton(reopened, "대화 내역 열기").click();
      const initialResponse = await loaded;
      if (failHistory) {
        assert.equal(initialResponse.status(), 503);
        assert.deepEqual(await initialResponse.json(), { detail: "이전 대화를 불러오지 못했습니다. 잠시 후 다시 시도해 주세요." });
        await reopened.getByText(/이전 대화를 불러오지 못했습니다/).waitFor();
        assert.equal(await reopened.getByText(answer.answer, { exact: true }).count(), 0);
        assert.equal(await reopened.locator(".chatbotMessage").count(), 0);
        const retried = page.waitForResponse(isHistory);
        await chatButton(reopened, "다시 불러오기").click();
        assert.equal((await retried).status(), 200);
      } else {
        assert.equal(initialResponse.status(), 200);
      }
      await reopened.getByText(answer.answer, { exact: true }).waitFor();
      assert.equal(await reopened.getByText(question, { exact: true }).count(), 1);
      assert.equal(await reopened.getByText(answer.answer, { exact: true }).count(), 1);
      assert.equal(await chatButton(reopened, "대화 내역 열기").count(), 0);
      assert.equal(await page.evaluate(() => performance.timeOrigin), timeOrigin);
      assert.equal(postsAfterFailure, requestsBeforeOpen);
      assert.deepEqual(await savedTurns(question), beforeOpen);
      return body.requestId;
    }

    const historyRequestId = await verifyHistoryShortcut(statusHistoryQuestion);
    writeFileSync(join(modelFiles, "status-history-request-id"), historyRequestId);
    console.log("PASS history shortcut after status check 503: existing answer displayed without reload or new question POST");

    const historyRetryId = await verifyHistoryShortcut(statusHistoryRetryQuestion, true);
    writeFileSync(join(modelFiles, "status-history-retry-request-id"), historyRetryId);
    console.log("PASS history shortcut after two 503 responses: retrying only history recovered the existing answer");
  } finally {
    await brand.close();
  }
}

async function verifyLateFreeAnswers() {
  const brand = await account("answerOwner");
  const [page, pendingPage] = await Promise.all([brand.newPage(), brand.newPage()]);
  let releaseAnswer;
  try {
    const [ownerChat, pendingChat] = await Promise.all([page, pendingPage].map(async (tab) => {
      tab.setDefaultTimeout(10000);
      await tab.setViewportSize({ width: 1280, height: 980 });
      await tab.goto("/brand");
      return openChat(tab);
    }));

    const held = await holdNextResponse(page, "/api/chatbot");
    releaseAnswer = held.release;
    await sendFreeQuestion(ownerChat, committedQuestion);
    const firstAnswer = await held.captured;
    assert.equal(firstAnswer.answer, committedQuestion + "의 모의 답변");
    assert.ok(Number.isInteger(firstAnswer.turnId));
    assert.ok((await ids(brand)).includes(firstAnswer.turnId));

    const pending = pendingPage.waitForResponse((result) => result.url().endsWith("/api/chatbot"), { timeout: 35000 });
    pending.catch(() => {});
    // The first tab has not received its answer. A second question needs explicit opt-in.
    await chatButton(pendingChat, "새 질문 보내기").click();
    await sendFreeQuestion(pendingChat, pendingQuestion);
    const started = join(modelFiles, "pending-model-started");
    await waitForTestCondition(() => existsSync(started), "The model must be generating when logout starts");

    await logout(page);
    await signInAsOther(page);
    const newChat = await openChat(page);
    await newChat.getByRole("textbox", { name: "챗봇에게 질문하기" }).waitFor();
    const exposed = await watchForChatText(page, firstAnswer.answer);
    const arrived = page.waitForResponse((result) => result.headers()["x-test-held-response"] === "1");
    held.release();
    writeFileSync(join(modelFiles, "release-pending-model"), "");

    const late = await arrived;
    assert.equal(late.status(), 200);
    assert.deepEqual(await late.json(), firstAnswer);
    const rejected = await pending;
    assert.equal(rejected.status(), 403);
    assert.deepEqual(await rejected.json(), { detail: "브랜드 계정으로 다시 로그인해 주세요." });
    await page.evaluate(() => new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(resolve))));
    assert.equal(await exposed(), false);
    assert.equal(await newChat.getByText(committedQuestion, { exact: true }).count(), 0);
    assert.equal(await newChat.getByText(firstAnswer.answer, { exact: true }).count(), 0);
    assert.equal(await newChat.getByText(pendingQuestion + "의 모의 답변", { exact: true }).count(), 0);
    await chatButton(newChat, "대화 내역").click();
    await newChat.getByText(currentAnswer, { exact: true }).waitFor();
    assert.deepEqual(await ids(brand), [turns.other]);
    console.log("PASS late free answers: committed reply stayed with the first account; reply generated after logout returned 403");
  } finally {
    releaseAnswer?.();
    writeFileSync(join(modelFiles, "release-pending-model"), "");
    await brand.close();
  }
}

async function verifyVoiceQuestions() {
  const brand = await account("other");
  try {
    await brand.addInitScript(() => {
      window.voiceSessions = [];
      class MockRecognition {
        start() { window.voiceSessions.push(this); }
        stop() { this.onend?.(); }
        abort() { this.aborted = true; this.onend?.(); }
        deliver(text) {
          this.onresult?.({ resultIndex: 0, results: [{ isFinal: true, 0: { transcript: text } }] });
          this.onend?.();
        }
      }
      Object.defineProperty(window, "SpeechRecognition", { configurable: true, value: undefined });
      Object.defineProperty(window, "webkitSpeechRecognition", { configurable: true, value: MockRecognition });
    });
    const page = await brand.newPage();
    page.setDefaultTimeout(10000);
    const home = await page.goto("/brand");
    assert.match(home.headers()["permissions-policy"], /microphone=\(self\)/);
    const api = await brand.request.get(historyPath);
    assert.match(api.headers()["permissions-policy"], /microphone=\(\)/);
    let chat = await openChat(page);
    assert.equal(await chat.getByRole("combobox", { name: "음성 입력 언어" }).count(), 0);
    assert.equal(await chat.locator(".chatbotVoiceStatus").count(), 0);

    let requests = 0;
    page.on("request", (request) => { if (request.url().endsWith("/api/chatbot")) requests += 1; });
    const draft = chat.getByRole("textbox", { name: "챗봇에게 질문하기" });
    await draft.fill("브랜드 촬영 문의");
    await chatButton(chat, "말로 질문하기").click();
    await chat.getByText("듣고 있어요…", { exact: true }).waitFor();
    assert.equal(await page.evaluate(() => window.voiceSessions.at(-1).lang), "ko-KR");
    await page.evaluate(() => window.voiceSessions.at(-1).deliver("촬영은 얼마나 걸리나요?"));
    await chatButton(chat, "말로 질문하기").waitFor();
    const question = "브랜드 촬영 문의 촬영은 얼마나 걸리나요?";
    assert.equal(await draft.inputValue(), question);
    assert.equal(requests, 0);
    const send = page.waitForResponse((response) => response.url().endsWith("/api/chatbot"));
    await chatButton(chat, "질문 보내기").click();
    const sent = await send;
    assert.equal(sent.status(), 200);
    assert.equal(sent.request().postDataJSON().message, question);
    await chat.getByText("외부 모델을 사용하지 않는 가상 답변입니다.", { exact: true }).waitFor();
    assert.equal(requests, 1);

    await draft.fill("보관할 초안");
    await chatButton(chat, "말로 질문하기").click();
    await page.evaluate(() => window.voiceSessions.at(-1).onerror({ error: "not-allowed" }));
    await chat.getByText("브라우저에서 마이크 사용을 허용해 주세요.", { exact: true }).waitFor();
    assert.equal(await draft.inputValue(), "보관할 초안");
    await chatButton(chat, "말로 질문하기").click();
    await chatButton(chat, "음성 입력 중지").click();
    await chatButton(chat, "말로 질문하기").waitFor();

    await chatButton(chat, "말로 질문하기").click();
    await chatButton(chat, "챗봇 닫기").click();
    assert.equal(await page.evaluate(() => window.voiceSessions.at(-1).aborted), true);
    await page.evaluate(() => window.voiceSessions.at(-1).deliver("닫은 뒤 도착한 음성"));
    chat = await openChat(page);
    assert.equal(await chat.getByRole("textbox", { name: "챗봇에게 질문하기" }).inputValue(), "보관할 초안");
    assert.equal(await chat.getByRole("combobox", { name: "음성 입력 언어" }).count(), 0);

    await chatButton(chat, "챗봇 닫기").click();
    await page.evaluate(() => {
      Object.defineProperty(window, "webkitSpeechRecognition", { configurable: true, value: undefined });
    });
    chat = await openChat(page);
    await chat.getByText("이 브라우저에서는 음성 입력을 사용할 수 없어요.", { exact: true }).waitFor();
    assert.equal(await chatButton(chat, "말로 질문하기").isDisabled(), true);
    await chat.getByRole("textbox", { name: "챗봇에게 질문하기" }).fill("키보드 질문");
    assert.equal(await chatButton(chat, "질문 보내기").isEnabled(), true);
    console.log("PASS Korean-only voice input: no selector, existing draft, one manual send, denied permission, cancellation and unsupported browser");
  } finally {
    await brand.close();
  }
}

try {
  const brand = await account("owner");
  const other = await account("other");
  await verifyTwoTabs(brand);
  const page = await brand.newPage();
  page.setDefaultTimeout(10000);
  await page.goto("/brand");
  const chat = await openChat(page);
  const button = (name) => chatButton(chat, name);
  const original = chat.getByText("가상 삭제 대상 질문의 답변", { exact: true });
  const retained = chat.getByText("가상 유지 대상 질문의 답변", { exact: true });
  const remove = chat.locator(".chatbotMessage.assistant").filter({ hasText: "가상 삭제 대상 질문의 답변" })
    .getByRole("button", { name: "이 질문과 답변 삭제", exact: true });

  assert.deepEqual(await ids(brand), [turns.delete, turns.keep]);
  assert.deepEqual(await ids(other, historyPath + "?account_id=" + users.owner), [turns.other]);
  const crossDelete = () => other.request.post(deletePath, { data: { id: turns.delete } });
  assert.equal((await crossDelete()).status(), 404);

  await button("대화 내역").click();
  await original.waitFor();
  await retained.waitFor();
  let committed;
  await page.route("**/api/chatbot/history/delete", async (route) => {
    assert.equal(route.request().postDataJSON().id, turns.delete);
    const result = await route.fetch({ maxRetries: 0 });
    committed = result.status();
    await route.abort("connectionreset");
  }, { times: 1 });
  page.once("dialog", dialog => dialog.accept());
  await remove.click();
  await chat.getByText("삭제 결과를 확인하지 못했어요. 같은 대화를 다시 삭제해 주세요.", { exact: true }).waitFor();
  assert.equal(committed, 200);
  assert.deepEqual(await ids(brand), [turns.keep]);
  await original.waitFor();
  assert.equal((await crossDelete()).status(), 404);

  const retry = page.waitForResponse((response) => response.url().endsWith(deletePath));
  page.once("dialog", dialog => dialog.accept());
  await remove.click();
  assert.equal((await retry).status(), 200);
  await original.waitFor({ state: "hidden" });
  await retained.waitFor();
  assert.deepEqual(await ids(brand), [turns.keep]);
  assert.deepEqual(await ids(other), [turns.other]);
  console.log("PASS delete commit with lost response: owner retry succeeded, only the selected turn disappeared");

  await button("새 대화로 돌아가기").click();
  writeFileSync(process.env.PPA_HISTORY_TEST_FAULT, "");
  const failure = page.waitForResponse((response) => response.url().endsWith(historyPath));
  await button("대화 내역").click();
  assert.equal((await failure).status(), 503);
  await chat.getByText(/이전 대화를 불러오지 못했습니다/).waitFor();
  assert.equal(await retained.count(), 0);
  await button("다시 불러오기").click();
  await retained.waitFor();
  assert.equal(await original.count(), 0);

  await button("새 대화로 돌아가기").click();
  writeFileSync(process.env.PPA_HISTORY_TEST_FAULT, "");
  await button("대화 내역").click();
  await chat.getByText(/이전 대화를 불러오지 못했습니다/).waitFor();
  await button("새 대화로 돌아가기").click();
  await chat.getByRole("textbox", { name: "챗봇에게 질문하기" }).fill("내역 장애 후 새 질문");
  await button("질문 보내기").click();
  await chat.getByText("외부 모델을 사용하지 않는 가상 답변입니다.", { exact: true }).waitFor();
  await button("내 프로젝트").click();
  await button("스튜디오 찾아보기").waitFor();
  await button("고객센터").click();
  await button("운영사 고객센터 문의").click();
  await chat.getByRole("textbox", { name: "답변받을 이메일" }).fill("example@example.test");
  await chat.getByRole("textbox", { name: "고객센터 문의 내용" }).fill("가상 내역 조회 장애 후 문의");
  await button("문의 접수").click();
  await chat.getByText("운영사 고객센터에 문의가 접수되었습니다.", { exact: true }).waitFor();
  console.log("PASS history 503: stale list hidden, refresh recovered, new question, projects and support worked");
  const { signedOutTab, releaseHistory } = await verifyLogoutInAnotherTab(brand, page, chat);
  await verifySameNameAccountSwitch(brand, signedOutTab);
  await verifyDelayedHistory(brand, signedOutTab, releaseHistory);
  await verifyBrowserNavigation(brand, signedOutTab);
  await verifyConcurrentFreeQuestionRetries(other);
  await verifyLateFreeAnswers();
  await verifyVoiceQuestions();
  await verifyStatusCheckRetry();
} finally {
  await browser.close();
}
