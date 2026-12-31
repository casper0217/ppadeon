import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import { chromium, webkit } from "playwright-core";

// All sessions belong to a disposable local demo. Never target a shared database.
const server = spawn(process.env.PYTHON || "python", ["-X", "utf8", "tests/browser/chatbot_demo.py", "0"], {
  windowsHide: true,
  env: { ...process.env, PPA_TARGET: "", PPA_CLOUD: "", PPA_LOCAL_POSTGRES: "", PPA_DEMO_POSTGRES: "" },
});
try {
  const baseURL = await new Promise((resolve, reject) => {
    server.stderr.on("data", chunk => {
      const local = String(chunk).match(/http:\/\/127\.0\.0\.1:\d+/);
      if (local) resolve(local[0]);
    });
    server.once("exit", () => reject(Error("Demo exited")));
    server.once("error", reject);
  });
  const safari = process.env.ENGINE === "webkit";
  const browser = safari ? await webkit.launch() : await chromium.launch({
    channel: process.platform === "win32" ? "msedge" : undefined,
  });
  try {
    const page = await browser.newPage({
      baseURL, viewport: { width: 390, height: 844 }, isMobile: true, hasTouch: true,
    });
    page.setDefaultTimeout(8000);
    const errors = [];
    page.on("pageerror", error => errors.push(error.message));
    await page.route("**/*", r => new URL(r.request().url()).origin === baseURL ? r.continue() : r.abort());
    for (const path of ["/?from=qa", "/explore?category=food", "/studios#1", "/product#1-1",
      "/freelance", "/creators", "/board", "/business", "/guide", "/login", "/signup"]) {
      const ready = path.startsWith("/business") ? ".bizLogo" :
        ["/login", "/signup"].includes(path) ? ".accessCard" : "header .logo";
      assert.equal((await page.goto(path)).status(), 200);
      await page.locator(ready).waitFor();
      assert.equal((await page.reload()).status(), 200);
      await page.locator(ready).waitFor();
      assert.equal(page.url(), baseURL + path);
    }
    await page.goto("/business");
    await page.locator(".bizLogo").click();
    await page.locator(".hero").waitFor();
    assert.equal(page.url(), baseURL + "/");
    for (const [role, id] of [["brand", 9], ["studio", 1]]) {
      await page.goto("/" + role + "#123");
      await page.waitForURL(url => url.pathname === "/login" && url.hash === "#123");
      await page.locator(".emailStart").click();
      await page.reload();
      await page.locator('input[type="password"]').first().waitFor();
      assert.equal(new URL(page.url()).hash, "#123");
      await page.locator(".backLink").click();
      await page.locator(".accessCard").waitFor();
      const auth = data => page.request.post("/api/auth", { data, headers: { "x-ppadeon": "web" } });
      assert.equal((await auth({mode:"demo",id})).status(), 200);
      await page.reload();
      await page.waitForURL("**/" + role + "#123");
      await page.locator("header .logo").click();
      await page.locator(".hero").waitFor();
      assert.equal(page.url(), baseURL + "/");
      await page.reload();
      await page.locator(".hero").waitFor();
      for (const guest of ["login", "signup"]) {
        await page.goto("/" + guest);
        await page.waitForURL("**/" + role);
      }
      await page.goto("/admin");
      await page.getByText("이 페이지에 접근할 수 없습니다.", {exact:false}).first().waitFor();
      assert.equal((await auth({mode:"out"})).status(), 200);
    }
    assert.deepEqual(errors, []);
    console.log("PASS", browser.browserType().name(), "public routes, reload, login, dashboards, bookmarks and admin guard");
  } finally {
    await browser.close();
  }
} finally {
  server.kill();
}
