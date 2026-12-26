import assert from "node:assert/strict";
import { execFileSync } from "node:child_process";
import { chromium } from "playwright-core";

const browser = await chromium.launch({ channel: "msedge", headless: true });
const context = await browser.newContext({ baseURL: "http://127.0.0.1:8719" });
const page = await context.newPage();
const headers = { "x-ppadeon": "web" };
let turnId;
try {
  assert.equal((await context.request.post("/api/auth", { headers, data: { mode: "demo", id: 9 } })).status(), 200);
  await page.goto("/brand");
  await page.getByRole("button", { name: "업무 도우미 챗봇 열기" }).click();
  const chat = page.getByRole("dialog", { name: "브랜드 업무 도우미 챗봇" });
  const question = `시연 저장 검증 ${Date.now()} 의류 촬영 준비를 간단히 알려줘`;
  await chat.getByRole("textbox", { name: "챗봇에게 질문하기" }).fill(question);
  const responsePromise = page.waitForResponse(r => new URL(r.url()).pathname === "/api/chatbot" && r.request().method() === "POST", { timeout: 90000 });
  await chat.getByRole("button", { name: "질문 보내기" }).click();
  const response = await responsePromise;
  assert.equal(response.status(), 200);
  const result = await response.json();
  assert.ok(result.turnId && result.answer && result.historyEnabled);
  turnId = result.turnId;
  const check = `import json,sys\nfrom backend.chatbot import _history_transaction\nwith _history_transaction() as db:\n row=db.execute("SELECT brand_id, question, response, deleted_at FROM chat_turns WHERE id=?", (int(sys.argv[1]),)).fetchone()\n print(json.dumps({'owner':row['brand_id'],'question':row['question'],'answer':row['response']['answer'],'deleted':row['deleted_at'] is not None}, ensure_ascii=False))`;
  const stored = JSON.parse(execFileSync(process.env.PYTHON, ["-c", check, String(turnId)], {
    encoding: "utf8", env: { ...process.env, PPA_DEMO: "1", PPA_SUPPORT_SUPABASE_TEST: "1", PPA_ENV_FILE: "C:/workspace2/.env", PYTHONUTF8: "1" },
  }));
  assert.equal(stored.owner, 9);
  assert.equal(stored.question, question);
  assert.equal(stored.answer, result.answer);
  assert.equal(stored.deleted, false);
  console.log("PASS FastAPI 응답과 Supabase 저장 질문·답변 일치");
  await page.reload();
  await page.getByRole("button", { name: "업무 도우미 챗봇 열기" }).click();
  assert.equal(await chat.getByText(question, { exact: true }).count(), 0);
  await chat.getByRole("button", { name: "대화 내역", exact: true }).click();
  await chat.getByText(question, { exact: true }).waitFor();
  const restoredAnswer = chat.getByText(question, { exact: true }).locator("xpath=../following-sibling::div[1]").locator(".chatbotMarkdown");
  assert.ok((await restoredAnswer.innerText()).trim().length > 0);
  console.log("PASS 새로고침 후 대화 내역에서 질문과 답변 복원");
} finally {
  if (turnId) {
    const deleted = await context.request.post("/api/chatbot/history/delete", { headers, data: { id: turnId } });
    console.log("테스트 대화 삭제", deleted.status());
  }
  await browser.close();
}
