export const MAX_UPLOAD_BYTES = 12_000_000;

export async function api(path, b?: any) {
  const r = await fetch(
    "/api/" + path,
    b
      ? {
          method: "POST",
          headers: {
            "x-ppadeon": "web",
            ...(b instanceof FormData
              ? {}
              : { "Content-Type": "application/json" }),
          },
          body: b instanceof FormData ? b : JSON.stringify(b),
        }
      : {},
  );
  if (!r.ok) {
    const detail = (await r.json().catch(() => null))?.detail;
    throw Error(
      typeof detail === "string"
        ? detail
        : "요청을 처리할 수 없습니다. 다시 시도해 주세요.",
    );
  }
  return r.json();
}
