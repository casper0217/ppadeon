// 테스트 스튜디오만 있는 사이트에서 일반 브랜드의 챗봇 추천을 확인한다.
// SHOTS 폴더를 주면 화면을 저장한다.
import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import { join } from "node:path";
import { chromium } from "playwright-core";

const server = spawn(
  process.env.PYTHON || "python",
  ["-X", "utf8", "tests/browser/chatbot_demo.py", "0"],
  { env: { ...process.env, CHATBOT_TEST_QA_STUDIOS: "1" }, windowsHide: true },
);
let browser;
try {
  const baseURL = await new Promise((resolve, reject) => {
    const timeout = setTimeout(() => reject(Error("Server timed out")), 15000);
    server.once("exit", (code) => reject(Error("Server exited: " + code)));
    server.stderr.on("data", (data) => {
      const url = String(data).match(/http:\/\/127\.0\.0\.1:\d+/)?.[0];
      if (!url) return;
      clearTimeout(timeout);
      resolve(url);
    });
  });
  browser = await chromium.launch({ channel: "msedge" });
  for (const [size, width, height] of [
    ["pc", 1280, 900],
    ["mobile", 390, 844],
  ]) {
    const context = await browser.newContext({
      baseURL,
      viewport: { width, height },
    });
    const page = await context.newPage();
    page.setDefaultTimeout(8000);
    const errors = [];
    page.on("pageerror", (e) => errors.push(e.message));
    const login = await context.request.post("/api/auth", {
      data: { mode: "demo", id: 9 },
      headers: { "x-ppadeon": "web" },
    });
    assert.ok(login.ok());
    const { studios } = await (await context.request.get("/api/state")).json();
    assert.ok(studios.length && studios.every((s) => s.isQA));

    const chat = page.getByRole("dialog", { name: "브랜드 업무 도우미 챗봇" });
    const cards = chat.locator(".chatbotStudioCard");
    const openChat = async () => {
      await page.goto("/brand");
      await page.getByRole("button", { name: "업무 도우미 챗봇 열기" }).click();
    };
    const ask = async (question) => {
      await chat
        .getByRole("textbox", { name: "챗봇에게 질문하기" })
        .fill(question);
      await chat.getByRole("button", { name: "질문 보내기" }).click();
      await cards.first().waitFor();
    };

    // 직접 쓴 질문: 가방을 찍는 곳을 테스트 표시와 함께 보여 주고 의뢰로 보내지 않는다.
    await openChat();
    await ask("가방 촬영 잘하는 스튜디오 추천해줘");
    assert.equal(await cards.count(), 3);
    for (const card of await cards.all()) {
      const text = await card.innerText();
      assert.match(text, /테스트/);
      assert.match(text, /포트폴리오 보기/);
      assert.doesNotMatch(text, /견적/);
      assert.match(
        await card.getAttribute("aria-label"),
        /포트폴리오 보기$/,
      );
      const image = card.locator("img");
      await image.evaluate((el) => el.decode());
      const studio = studios.find((s) => text.includes(s.name));
      assert.match(studio.category, /^잡화/);
      const src = new URL(await image.getAttribute("src"), baseURL).pathname;
      assert.ok([studio.cover, ...studio.gallery].includes(src));
    }
    const label = await cards.first().getAttribute("aria-label");
    const target = studios.find((s) => label === s.name + " 포트폴리오 보기");
    await cards.first().click();
    await page.locator(".studioHead h1").waitFor();
    assert.equal(new URL(page.url()).pathname, "/studios");
    assert.equal(new URL(page.url()).hash, "#" + target.id);
    await page.locator(".cutList img").first().waitFor();
    assert.equal(await chat.count(), 0);

    // 컷 종류를 물으면 그 컷 사진을 보여 주고, 누르면 같은 사진이 있는 탭이 열린다.
    await openChat();
    await ask("고스트컷 스튜디오 추천해줘");
    for (const card of await cards.all())
      assert.match(await card.innerText(), /고스트컷/);

    // 추천 버튼: 분야를 골라도 의뢰할 수 없다고 먼저 알린다.
    await openChat();
    await chat.getByRole("button", { name: "스튜디오 추천" }).click();
    await chat
      .getByRole("group", { name: "촬영 분야 선택" })
      .getByRole("button", { name: "아웃도어", exact: true })
      .click();
    await cards.first().waitFor();
    await chat
      .getByText("아웃도어 분야의 테스트 스튜디오를 찾았어요.")
      .waitFor();
    assert.equal(await chat.getByText(/견적을 문의/).count(), 0);
    if (process.env.SHOTS) {
      await chat.locator(".chatbotMessage.user").last().scrollIntoViewIfNeeded();
      await page.waitForTimeout(300);
      await page.screenshot({
        path: join(process.env.SHOTS, `chatbot-${size}.png`),
      });
    }
    assert.deepEqual(errors, []);
    await context.close();
    console.log(`PASS ${size} test studios are labelled and open a portfolio`);
  }
} finally {
  await browser?.close();
  server.removeAllListeners("exit");
  server.kill();
}
