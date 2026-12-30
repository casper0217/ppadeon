import assert from "node:assert/strict";
import { execFileSync, spawn } from "node:child_process";
import { createHash } from "node:crypto";
import { mkdtempSync, renameSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { chromium } from "playwright-core";

const python =
  process.env.PYTHON ||
  (process.platform === "win32"
    ? ".venv/Scripts/python.exe"
    : ".venv/bin/python");
const dataDir = mkdtempSync(join(tmpdir(), "ppadeon-approved-zip-"));
const server = spawn(python, ["-m", "uvicorn", "server:app", "--port", "0"], {
  windowsHide: true,
  env: {
    ...process.env,
    PPA_DEMO: "1",
    PPA_DATA: dataDir,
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
        views: ["정면", "디테일", ...(name === "세럼 B" ? ["후면"] : [])]
          .map((label) => ({ label, count: 1 })),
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
      buffer,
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
  await act(studio, "proposeSchedule", { shoot: today, due: today });
  await act(brand, "confirmSchedule");
  await act(studio, "start");
  const originals = [];
  for (const color of ["blue", "orange", "red", "purple", "black"]) {
    originals.push(await upload(color));
  }
  const photos = Object.fromEntries(originals.map(({ key }, index) => [index, key]));
  const readJob = async () => (await (await studio.request.get("/api/state")).json())
    .jobs.find((job) => job.id === id);
  const beforeDelivery = await readJob();
  assert.equal(beforeDelivery.cuts.length, 5);
  const orderUrl = `/api/jobs/${id}/work-order`;
  const readOrder = async () => {
    const response = await studio.request.get(orderUrl);
    assert.equal(response.status(), 200, await response.text());
    return response.json();
  };
  const originalOrder = await readOrder();
  const originalCuts = originalOrder.products.flatMap((product) => product.cuts);
  assert.deepEqual(originalCuts.filter((cut) => cut.needsSubmission).map((cut) => cut.index), [0, 1, 2, 3, 4]);
  const checkDelivery = (revision, cutIds) => studio.request.get(
    `/api/jobs/${id}/delivery-check`,
    { params: new URLSearchParams([
      ["revision", String(revision)],
      ...cutIds.map((cutId) => ["cutIds", cutId]),
    ]) },
  );
  const incomplete = await checkDelivery(originalOrder.revision, originalCuts.slice(0, 4).map((cut) => cut.id));
  assert.equal(incomplete.status(), 200);
  assert.deepEqual(await incomplete.json(), {
    revision: originalOrder.revision,
    missingCuts: [{
      productId: originalOrder.products[1].id,
      productName: "세럼 B",
      cutId: originalCuts[4].id,
      cutName: "후면",
      sequence: 1,
      index: 4,
    }],
  });
  const complete = await checkDelivery(originalOrder.revision, originalCuts.map((cut) => cut.id));
  assert.equal(complete.status(), 200);
  assert.deepEqual((await complete.json()).missingCuts, []);
  assert.deepEqual(await readJob(), beforeDelivery);
  const { 4: lastPhoto, ...missing } = photos;
  assert.equal(lastPhoto, originals[4].key);
  const repeatedUpload = await upload("blue");
  assert.notEqual(repeatedUpload.key, photos[0]);
  assert.equal(repeatedUpload.digest, originals[0].digest);
  const invalidDeliveries = [
    ["missing cut", missing, /누락.*세럼 B · 후면 1/],
    ["repeated upload ID", { ...photos, 1: photos[0] }, /중복.*세럼 A · 정면 1.*세럼 A · 디테일 1/],
    ["identical files with distinct upload IDs", { ...photos, 1: repeatedUpload.key }, /중복.*세럼 A · 정면 1.*세럼 A · 디테일 1/],
    ["unknown cut index", { ...photos, 5: originals[0].key }, /목록에 없는 컷 번호.*5/],
  ];
  const failures = [];
  for (const [scenario, submitted, expected] of invalidDeliveries) {
    const response = await studio.request.post("/api/job", {
      data: { id, version, action: "deliver", photos: submitted },
    });
    const body = await response.json();
    const unchanged = JSON.stringify(await readJob()) === JSON.stringify(beforeDelivery);
    if (response.status() !== 400 || !expected.test(body.detail) || !unchanged) {
      failures.push({ scenario, status: response.status(), detail: body.detail, unchanged });
      if (!unchanged) break;
    }
  }
  assert.deepEqual(failures, []);
  const studioPage = await studio.newPage();
  await studioPage.goto(`/studio#${id}`);
  const submit = studioPage.getByRole("button", { name: "결과물 제출" });
  const waitForPreflight = () => studioPage.waitForResponse(
    (response) => new URL(response.url()).pathname === `/api/jobs/${id}/delivery-check`,
  );
  let initialUploads = 0;
  studioPage.on("request", (request) => {
    if (new URL(request.url()).pathname === "/api/upload") initialUploads++;
  });
  const missingCheck = waitForPreflight();
  await submit.click();
  await studioPage.getByText("이 컷에 제출할 사진을 선택하세요.").nth(4).waitFor();
  assert.equal((await missingCheck).status(), 200);
  assert.equal(initialUploads, 0);
  for (const [index, original] of originals.entries()) {
    await studioPage.locator(`input[type=file][name="${index}"]`).setInputFiles({
      name: `cut-${index}.png`,
      mimeType: "image/png",
      buffer: index === 1 ? originals[0].buffer : original.buffer,
    });
  }
  await submit.click();
  await studioPage.getByText(/중복.*세럼 A · 정면 1.*세럼 A · 디테일 1/).waitFor();
  assert.deepEqual(await readJob(), beforeDelivery);
  await act(studio, "deliver", { photos });
  for (const index of [0, 1, 3, 4]) await act(brand, "pass", { index });
  await act(brand, "reject", { index: 2, note: "경계 수정" });

  const page = await brand.newPage();
  const zip = page.getByRole("link", {
    name: "승인본 ZIP 다운로드",
    exact: true,
  });
  await page.goto(`/brand#${id}`);
  await page.getByText("승인 파일 4개").waitFor();
  assert.equal(await zip.count(), 0);

  const beforeRevision = await readJob();
  const revisedOrder = await readOrder();
  const revisedCuts = revisedOrder.products.flatMap((product) => product.cuts);
  assert.equal(revisedOrder.revision, beforeRevision.events.length);
  assert.deepEqual(revisedCuts.map((cut) => cut.id), originalCuts.map((cut) => cut.id));
  assert.deepEqual(
    revisedCuts.filter((cut) => cut.needsSubmission).map(({ index, rejectionReason }) => ({ index, rejectionReason })),
    [{ index: 2, rejectionReason: "경계 수정" }],
  );
  assert.deepEqual(revisedCuts.filter((cut) => cut.rejectionReason).map((cut) => cut.index), [2]);
  assert.deepEqual(
    revisedCuts.filter((cut) => cut.reworkGuidance).map((cut) => [cut.index, cut.reworkGuidance.code]),
    [[2, "manual_review"]],
  );
  const stale = await checkDelivery(originalOrder.revision, originalCuts.map((cut) => cut.id));
  assert.equal(stale.status(), 409);
  assert.match((await stale.json()).detail, /최신 작업지시/);
  const approvedOnly = await checkDelivery(
    revisedOrder.revision,
    revisedCuts.filter((cut) => !cut.needsSubmission).map((cut) => cut.id),
  );
  assert.equal(approvedOnly.status(), 200);
  assert.deepEqual((await approvedOnly.json()).missingCuts.map((cut) => cut.cutId), [revisedCuts[2].id]);
  assert.deepEqual(await readJob(), beforeRevision);
  const missingRevision = await studio.request.post("/api/job", {
    data: { id, action: "deliver", version: revisedOrder.revision, photos: {} },
  });
  assert.equal(missingRevision.status(), 400);
  assert.match((await missingRevision.json()).detail, /누락.*세럼 B · 정면 1/);
  assert.deepEqual(await readJob(), beforeRevision);
  const approvedIndices = [0, 1, 3, 4];
  const checkApprovedCuts = (job) => {
    for (const index of approvedIndices) {
      assert.deepEqual(job.files[index], beforeRevision.files[index]);
      assert.equal(job.files[index][0].result, "승인");
    }
  };
  const dropCommittedResponse = async (target, action) => {
    await target.route("**/api/job", async (route) => {
      assert.equal(route.request().postDataJSON().action, action);
      const response = await route.fetch({ maxRetries: 0 });
      assert.equal(response.status(), 200, await response.text());
      await route.abort("connectionreset");
    }, { times: 1 });
  };
  const retryNotice = "저장 결과를 확인하지 못했습니다. 같은 버튼을 다시 눌러 주세요.";
  const corrected = await upload("green");
  const staleState = async (route) => {
    const response = await route.fetch();
    const state = await response.json();
    const job = state.jobs.find((item) => item.id === id);
    job.events.pop();
    for (const entries of [job.cutDetails, job.cuts, job.files]) {
      [entries[1], entries[2]] = [entries[2], entries[1]];
    }
    await route.fulfill({ response, json: state });
  };
  await studioPage.route("**/api/state", staleState);
  await studioPage.reload();
  const staleInput = studioPage.locator('input[type=file][name="1"]');
  await staleInput.waitFor();
  assert.equal(await studioPage.locator("input[type=file]").count(), 1);
  const correctedInput = studioPage.locator('input[type=file][name="2"]');
  await staleInput.setInputFiles({
    name: "corrected.png", mimeType: "image/png", buffer: corrected.buffer,
  });
  let revisionUploads = 0;
  let revisionChecks = 0;
  studioPage.on("request", (request) => {
    if (new URL(request.url()).pathname === "/api/upload") revisionUploads++;
    if (new URL(request.url()).pathname === `/api/jobs/${id}/delivery-check`) revisionChecks++;
  });
  await studioPage.unroute("**/api/state", staleState);
  const staleCheck = waitForPreflight();
  await submit.click();
  assert.equal((await staleCheck).status(), 409);
  await studioPage.getByRole("status").getByText(/최신 작업지시를 불러왔습니다/).waitFor();
  assert.equal(await correctedInput.evaluate((input) => input.files[0]?.name), "corrected.png");
  assert.equal(revisionUploads, 0);
  assert.deepEqual(await readJob(), beforeRevision);
  await correctedInput.setInputFiles({
    name: "duplicate.png", mimeType: "image/png", buffer: originals[0].buffer,
  });
  const rejectedRework = studioPage.waitForResponse(
    (response) => new URL(response.url()).pathname === "/api/job",
  );
  await submit.click();
  assert.equal((await rejectedRework).status(), 400);
  await studioPage.getByText(/중복.*세럼 A · 정면 1.*세럼 B · 정면 1/).waitFor();
  assert.deepEqual(await readJob(), beforeRevision);
  await correctedInput.setInputFiles({
    name: "corrected.png", mimeType: "image/png", buffer: corrected.buffer,
  });
  let interruptedUpload;
  let uploadRequestKey;
  await studioPage.route("**/api/upload?*", async (route) => {
    uploadRequestKey = route.request().headers()["idempotency-key"];
    assert.match(uploadRequestKey, /^[0-9a-f]{32}$/);
    const saved = await route.fetch();
    assert.equal(saved.status(), 200);
    interruptedUpload = await saved.json();
    await route.abort("connectionreset");
  }, { times: 1 });
  await submit.click();
  await studioPage.getByText(retryNotice, { exact: true }).waitFor();
  assert.ok(interruptedUpload);
  assert.deepEqual(await readJob(), beforeRevision);
  const uploadRetry = studioPage.waitForResponse((response) =>
    new URL(response.url()).pathname === "/api/upload",
  );
  await dropCommittedResponse(studioPage, "deliver");
  await submit.click();
  const reusedUpload = await uploadRetry;
  assert.equal(reusedUpload.request().headers()["idempotency-key"], uploadRequestKey);
  assert.equal(await reusedUpload.json(), interruptedUpload);
  await studioPage.locator(".toast").filter({ hasText: retryNotice }).waitFor();
  const afterRevision = await readJob();
  assert.equal(afterRevision.status, "납품 검수");
  assert.equal(afterRevision.events.length, beforeRevision.events.length + 1);
  assert.equal(afterRevision.files[2].length, 2);
  assert.deepEqual(afterRevision.files[2][0], beforeRevision.files[2][0]);
  assert.equal(afterRevision.files[2][1].result, "대기");
  checkApprovedCuts(afterRevision);
  await submit.click();
  await studioPage.getByText("브랜드의 처리를 기다리고 있습니다.").waitFor({ timeout: 5000 });
  assert.equal(revisionUploads, 3);
  assert.equal(revisionChecks, 4);
  assert.deepEqual(await readJob(), afterRevision);
  const conflictingDelivery = await studio.request.post("/api/job", {
    data: {
      id, version: beforeRevision.events.length, action: "deliver",
      photos: { 2: corrected.key },
    },
  });
  assert.equal(conflictingDelivery.status(), 400);
  assert.deepEqual(await readJob(), afterRevision);

  await page.reload();
  const approveCut = page.getByRole("button", { name: "이 컷 승인" });
  await page.route("**/api/job", (route) => route.abort("connectionreset"), { times: 1 });
  await approveCut.click();
  await page.locator(".toast").filter({ hasText: retryNotice }).waitFor();
  assert.deepEqual(await readJob(), afterRevision);
  await dropCommittedResponse(page, "pass");
  await approveCut.click();
  await page.locator(".toast").filter({ hasText: retryNotice }).waitFor();
  const afterApproval = await readJob();
  assert.equal(afterApproval.status, "완료");
  assert.equal(afterApproval.events.length, afterRevision.events.length + 1);
  assert.deepEqual(afterApproval.files[2], [
    afterRevision.files[2][0],
    { ...afterRevision.files[2][1], result: "승인", note: "" },
  ]);
  checkApprovedCuts(afterApproval);
  await approveCut.click();
  await zip.waitFor({ timeout: 5000 });
  assert.deepEqual(await readJob(), afterApproval);
  const conflictingApproval = await brand.request.post("/api/job", {
    data: { id, version: afterRevision.events.length, action: "pass", index: 0 },
  });
  assert.equal(conflictingApproval.status(), 400);
  assert.deepEqual(await readJob(), afterApproval);
  const missingPage = await brand.newPage();
  await missingPage.goto(`/brand#${id}`);
  const missingKey = afterApproval.files[2].at(-1).photo.split("/").at(-1);
  assert.match(missingKey, /^[0-9a-f]{36}\.png$/);
  const originalFile = join(dataDir, missingKey);
  const backupFile = join(dataDir, "synthetic-backup.png");
  renameSync(originalFile, backupFile);
  try {
    const missingZIP = missingPage.waitForResponse((response) => response.url().endsWith("/approved-photos.zip"));
    await missingPage.getByRole("link", { name: "승인본 ZIP 다운로드" }).click();
    const failed = await missingZIP;
    assert.equal(failed.status(), 404);
    assert.equal(failed.headers()["content-disposition"], undefined);
    assert.match(failed.headers()["x-request-id"], /^[0-9a-f]{32}$/);
    assert.match(failed.headers()["content-type"], /^text\/html/);
    await missingPage.getByRole("heading", { name: "승인본을 다운로드하지 못했습니다." }).waitFor();
    await missingPage.getByText(failed.headers()["x-request-id"], { exact: true }).waitFor();
    assert.equal(await missingPage.getByRole("link", { name: "촬영 관리로 돌아가기" }).getAttribute("href"), `/brand#${id}`);
    assert.deepEqual(await readJob(), afterApproval);
  } finally {
    renameSync(backupFile, originalFile);
  }
  const [recoveredDownload] = await Promise.all([
    missingPage.waitForEvent("download"),
    missingPage.getByRole("link", { name: "다시 다운로드" }).click(),
  ]);
  assert.equal(recoveredDownload.suggestedFilename(), `project-${id}.zip`);
  await missingPage.close();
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
    "cut-05-v1.png": originals[4].digest,
  });
  await studioPage.reload();
  await studioPage
    .getByText("모든 컷이 승인되었습니다.", { exact: true })
    .waitFor();
  assert.equal(
    await studioPage.getByRole("link", { name: "승인본 ZIP 다운로드" }).count(),
    0,
  );
  console.log("PASS: five required cuts, invalid deliveries, lost responses, single revision and approval, approved ZIP contents");
} finally {
  if (browser) await browser.close();
  server.kill();
}
