// A tab is the recovery boundary. Never store passwords, files or API responses here.
const prefix = "ppadeon:form:v1:";
export function readDraft(key: string) {
  try {
    const saved = JSON.parse(sessionStorage.getItem(prefix + key) || "null");
    if (saved && Date.now() - saved.at < 12 * 3600_000) return saved.value;
    if (saved) clearDraft(key);
  } catch {
    /* Private browsing can disable storage. */
  }
  return null;
}
export function writeDraft(key: string, value: unknown) {
  try {
    sessionStorage.setItem(
      prefix + key,
      JSON.stringify({ at: Date.now(), value }),
    );
    return true;
  } catch {
    return false;
  }
}
export function clearDraft(key?: string) {
  try {
    if (key) sessionStorage.removeItem(prefix + key);
    else
      Object.keys(sessionStorage)
        .filter((k) => k.startsWith(prefix))
        .forEach((k) => sessionStorage.removeItem(k));
  } catch {
    /* Disabled storage */
  }
}
export function requestKey(
  uid: number,
  posting: boolean,
  pick?: {
    id?: number;
    repeat?: { id: number; editing?: boolean; revision?: number };
    quote?: unknown;
  },
) {
  const base = `request:${uid}:${posting ? "open" : pick?.id || "direct"}`;
  const source = pick?.repeat;
  if (source)
    return `${base}:${source.editing ? "edit" : "copy"}:${source.id}:${source.revision || 0}`;
  return pick?.quote ? base + ":estimate" : base;
}
