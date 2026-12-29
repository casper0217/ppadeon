import { chromium } from "playwright-core";
const browser = await chromium.launch({ channel: "msedge", headless: true });
try {
  const p = await browser.newPage({ viewport: { width: 1400, height: 990 } });
  p.on("pageerror", console.error);
  await p.goto("http://127.0.0.1:8715/", { waitUntil: "networkidle" });
  if (await p.locator(".photoExamples").count()) throw Error("Unexpected example gallery");
  await p.screenshot({ path: "data/desktop.png", fullPage: true });
  for (const width of [320, 360, 390, 430, 768, 1080]) {
    await p.setViewportSize({ width, height: 850 });
    const box = await p.locator(".right").boundingBox();
    if (box.x + box.width > width) throw Error("header overflow " + width);
  }
  await p.setViewportSize({ width: 390, height: 850 });
  await p.screenshot({ path: "data/mobile.png" });
  await p.locator(".shortcuts").getByText("잡화 (ACC)", { exact: true }).click();
  await p.locator("input.search, .search input").first().waitFor();
  if (await p.locator(".groupLooks img, .photoExamples").count())
    throw Error("Unexpected category examples");
  await p.locator(".logo").click();
  await p.getByText("회원가입/로그인").click({ timeout: 3000 });
  await p.locator("button.kakao").waitFor();
  for (const route of ["login", "company", "business"]) {
    for (const width of [320, 390, 1024, 1440]) {
      await p.setViewportSize({ width, height: 940 });
      await p.goto("http://127.0.0.1:8715/" + route, {
        waitUntil: "networkidle",
      });
      if (
        await p.evaluate(
          () => document.documentElement.scrollWidth > innerWidth,
        )
      )
        throw Error(route + " overflow " + width);
      if (width === 1024 || width === 390)
        await p.screenshot({
          path: "data/" + route + width + ".png",
          fullPage: route !== "business",
        });
    }
  }
  console.log("PASS: desktop and mobile");
} finally {
  await browser.close();
}
