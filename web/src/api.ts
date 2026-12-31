export const MAX_UPLOAD_BYTES = 12_000_000;
export const PORTFOLIO_BYTES = 20_000_000;

export class ApiError extends Error {
  constructor(message: string, readonly status: number) {
    super(message);
  }
}

export class UnconfirmedSaveError extends Error {
  constructor() {
    super("저장 결과를 확인하지 못했습니다. 같은 버튼을 다시 눌러 주세요.");
  }
}

export async function api(path, b?: any, requestHeaders?: Record<string, string>) {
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
            ...requestHeaders,
          },
          body: b instanceof FormData ? b : JSON.stringify(b),
        }
      : {},
  );
  if (!r.ok) {
    const detail = (await r.json().catch(() => null))?.detail;
    throw new ApiError(
      typeof detail === "string"
        ? detail
        : "요청을 처리할 수 없습니다. 다시 시도해 주세요.",
      r.status,
    );
  }
  return r.json();
}
