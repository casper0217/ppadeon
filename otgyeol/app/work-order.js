const orderInput = document.querySelector("#order");
const sampleInput = document.querySelector("#sample");
const orderStatus = document.querySelector("#order-status");
const sampleStatus = document.querySelector("#sample-status");
const sampleImage = document.querySelector("#sample-image");
const details = document.querySelector("#details");
const products = document.querySelector("#products");
let order;
let sampleUrl;

function hasValidCuts(product) {
  return typeof product?.label === "string"
    && Array.isArray(product.cuts) && product.cuts.length > 0
    && product.cuts.every((cut) => typeof cut?.label === "string"
      && Number.isInteger(cut.sequence) && typeof cut.needsSubmission === "boolean");
}

function clearSample() {
  if (sampleUrl) URL.revokeObjectURL(sampleUrl);
  sampleUrl = undefined;
  sampleImage.hidden = true;
  sampleImage.removeAttribute("src");
}

orderInput.addEventListener("change", async () => {
  const file = orderInput.files[0];
  order = undefined;
  details.hidden = true;
  sampleInput.value = "";
  clearSample();
  orderStatus.textContent = "";
  if (!file) return;
  try {
    const candidate = JSON.parse(await file.text());
    if (orderInput.files[0] !== file) return;
    if (candidate?.schemaVersion !== 1
      || !Number.isInteger(candidate.projectId)
      || !Number.isInteger(candidate.revision)
      || !["main", "revision"].includes(candidate.stage)
      || typeof candidate.approvedSample?.id !== "string"
      || !/^[0-9a-f]{36}\.(jpg|png)$/.test(candidate.approvedSample.id)
      || !Number.isInteger(candidate.approvedSample.version)
      || !Array.isArray(candidate.products) || candidate.products.length === 0
      || !candidate.products.every(hasValidCuts)) {
      throw Error("지원하지 않는 작업지시");
    }
    order = candidate;
  } catch {
    if (orderInput.files[0] === file) {
      orderStatus.textContent = "작업지시를 읽을 수 없습니다. 빠던에서 받은 작업지시 JSON을 선택해 주세요.";
    }
    return;
  }

  const stage = order.stage === "main" ? "본 촬영" : "수정 요청";
  orderStatus.textContent = `프로젝트 ${order.projectId} · ${stage} · 작업지시 버전 ${order.revision}`;
  sampleStatus.textContent = `테스트 촬영본 버전 ${order.approvedSample.version} · ${order.approvedSample.id}`;
  document.querySelector("#criteria").textContent = order.criteria?.notes ?? "";
  products.replaceChildren();
  for (const product of order.products) {
    const heading = document.createElement("h3");
    heading.textContent = product.label;
    const list = document.createElement("ul");
    for (const cut of product.cuts) {
      const item = document.createElement("li");
      const status = cut.needsSubmission ? "제출 필요" : "제출 완료";
      const processing = cut.processing === "preserve" ? " · 원본 유지" : "";
      item.textContent = `${cut.label} ${cut.sequence} · ${status}${processing}`;
      list.append(item);
    }
    products.append(heading, list);
  }
  details.hidden = false;
});

sampleInput.addEventListener("change", async () => {
  clearSample();
  const file = sampleInput.files[0];
  if (!order || !file) return;
  const sample = order.approvedSample;
  const dot = sample.id.lastIndexOf(".");
  const name = file.name.replace(/ \(\d+\)(?=\.(jpg|png)$)/, "");
  if (name !== sample.id) {
    sampleStatus.textContent = `작업지시의 승인 테스트 촬영본과 파일명이 다릅니다. ${sample.id} 파일을 선택해 주세요.`;
    return;
  }
  const url = URL.createObjectURL(file);
  sampleUrl = url;
  sampleImage.src = url;
  try {
    await sampleImage.decode();
  } catch {
    if (sampleUrl === url) {
      clearSample();
      sampleStatus.textContent = "테스트 촬영본을 열 수 없습니다. 승인 테스트 촬영본을 다시 받아 주세요.";
    }
    return;
  }
  if (sampleUrl !== url) return;
  sampleImage.hidden = false;
  sampleStatus.textContent = `승인 테스트 촬영본 버전 ${sample.version}`;
});
