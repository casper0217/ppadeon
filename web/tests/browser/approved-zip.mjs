import assert from "node:assert/strict";
import { execFileSync, spawn } from "node:child_process";
import { createHash } from "node:crypto";
import { mkdtempSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { chromium } from "playwright-core";

const python =
  process.env.PYTHON ||
  (process.platform === "win32"
    ? ".venv/Scripts/python.exe"
    : ".venv/bin/python");
const server = spawn(python, ["-m", "uvicorn", "server:app", "--port", "0"], {
  windowsHide: true,
  env: {
    ...process.env,
    PPA_DEMO: "1",
    PPA_DATA: mkdtempSync(join(tmpdir(), "ppadeon-approved-zip-")),
  },
});
let browser;
try {
  const url = await new Promise((resolve, reject) => {
    server.stderr.on("data", (bytes) => {
      const address = String(bytes).match(/http:\/\/127\.0\.0\.1:\d+/);
      if (address) resolve(address[0]);
    });
    server.once("error", reject);
    server.once("exit", () => reject(Error("ZIP 시연 서버 시작 실패")));
  });
  browser = await chromium.launch({ channel: "msedge", headless: true });

  async function account(id) {
    const context = await browser.newContext({
      baseURL: url,
      extraHTTPHeaders: { "x-ppadeon": "web" },
    });
    const login = await context.request.post("/api/auth", {
      data: { mode: "demo", id },
    });
    assert.equal(login.status(), 200);
    return context;
  }

  const brand = await account(9);
  const studio = await account(1);
  const today = new Date().toLocaleDateString("sv-SE");
  const dates = { sample: today, shoot: today, due: today };
  const request = await brand.request.post("/api/job", {
    data: {
      action: "new",
      studio: 1,
      title: "승인본 검증",
      budget: "협의",
      criteria: "흰 배경",
      ...dates,
      products: ["세럼 A", "세럼 B"].map((name) => ({
        name,
        views: ["정면", "디테일"].map((label) => ({ label, count: 1 })),
      })),
    },
  });
  assert.equal(request.status(), 200);
  const id = await request.json();
  let version = 1;
  async function act(account, action, details = {}) {
    const response = await account.request.post("/api/job", {
      data: { id, version, action, ...details },
    });
    assert.equal(response.status(), 200, await response.text());
    version++;
  }

  async function upload(color) {
    const buffer = execFileSync(python, [
      "-c",
      "from PIL import Image; import sys; Image.new('RGB',(24,24),sys.argv[1]).save(sys.stdout.buffer,'PNG')",
      color,
    ]);
    const response = await studio.request.post(`/api/upload?job=${id}`, {
      multipart: {
        file: { name: "sample.png", mimeType: "image/png", buffer },
      },
    });
    assert.equal(response.status(), 200, await response.text());
    return {
      key: await response.json(),
      digest: createHash("sha256").update(buffer).digest("hex"),
    };
  }

  await act(studio, "quote", {
    ...dates,
    valid: today,
    arrival: today,
    reply: today,
    testCost: 0,
    mainCost: 50000,
    editCost: 0,
    otherCost: 0,
    terms: "테스트",
  });
  await act(brand, "approve");
  await act(brand, "send");
  await act(studio, "receive");
  await act(studio, "sample", { photo: (await upload("white")).key });
  await act(brand, "accept");
  await act(studio, "start");
  const originals = [];
  for (const color of ["blue", "orange", "red", "purple"]) {
    originals.push(await upload(color));
  }
  await act(studio, "deliver", {
    photos: Object.fromEntries(originals.map(({ key }, index) => [index, key])),
  });
  for (const index of [0, 1, 3]) await act(brand, "pass", { index });
  await act(brand, "reject", { index: 2, note: "경계 수정" });

  const page = await brand.newPage();
  const zip = page.getByRole("link", {
    name: "승인본 ZIP 다운로드",
    exact: true,
  });
  await page.goto(`/brand#${id}`);
  await page.getByText("승인 파일 3개").waitFor();
  assert.equal(await zip.count(), 0);

  const corrected = await upload("green");
  await act(studio, "deliver", { photos: { 2: corrected.key } });
  await act(brand, "pass", { index: 2 });
  await page.reload();
  const [download] = await Promise.all([
    page.waitForEvent("download"),
    zip.click(),
  ]);
  assert.equal(download.suggestedFilename(), `project-${id}.zip`);
  const contents = JSON.parse(
    execFileSync(
      python,
      [
        "-c",
        "import hashlib,json,sys,zipfile; z=zipfile.ZipFile(sys.argv[1]); print(json.dumps({n:hashlib.sha256(z.read(n)).hexdigest() for n in z.namelist()}))",
        await download.path(),
      ],
      { encoding: "utf8" },
    ),
  );
  assert.deepEqual(contents, {
    "cut-01-v1.png": originals[0].digest,
    "cut-02-v1.png": originals[1].digest,
    "cut-03-v2.png": corrected.digest,
    "cut-04-v1.png": originals[3].digest,
  });
  const studioPage = await studio.newPage();
  await studioPage.goto(`/studio#${id}`);
  await studioPage
    .getByText("모든 컷이 승인되었습니다.", { exact: true })
    .waitFor();
  assert.equal(
    await studioPage.getByRole("link", { name: "승인본 ZIP 다운로드" }).count(),
    0,
  );
  console.log("PASS: four required cuts, one revision, approved ZIP contents");
} finally {
  if (browser) await browser.close();
  server.kill();
}
