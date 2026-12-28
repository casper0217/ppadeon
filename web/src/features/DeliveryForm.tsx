import { useRef, useState, type FormEventHandler } from "react";
import { api, ApiError, MAX_UPLOAD_BYTES, UnconfirmedSaveError } from "../api";
import { Field } from "../components/fields";

const photoTypes = ["image/jpeg", "image/png"];

type Props = {
  job: {
    id: number;
    cuts: string[];
    cutDetails?: { id: string }[] | null;
    events: unknown[];
    files: { result: string; note?: string }[][];
  };
  form: (
    action: (values: Record<string, FormDataEntryValue>) => Promise<void>,
  ) => FormEventHandler<HTMLFormElement>;
  upload: (file: File, jobId: number) => Promise<string>;
  refresh: () => Promise<unknown>;
  deliver: (photos: Record<string, string>, version: number) => Promise<unknown>;
};

type SelectedCut = { index: number; key: string; file: File };
type Submission = {
  version: number;
  selected: SelectedCut[];
  photos: Record<string, string>;
};

export default function DeliveryForm({ job, form, upload, refresh, deliver }: Props) {
  const [errors, setErrors] = useState<Record<string, string>>({});
  const [notice, setNotice] = useState("");
  const uploaded = useRef(new Map<string, { file: File; path: string }>());
  const unconfirmed = useRef<Submission | null>(null);
  const version = job.events.length;
  const structured = Boolean(job.cutDetails?.length);
  const pending = job.files
    .map((versions, index) => ({
      index,
      key: job.cutDetails?.[index]?.id ?? `legacy-${index}`,
      latest: versions.at(-1),
    }))
    .filter(({ latest }) => !latest || latest.result === "반려");

  async function submitDelivery(attempt: Submission) {
    try {
      await deliver(attempt.photos, attempt.version);
    } catch (error) {
      unconfirmed.current = error instanceof UnconfirmedSaveError ? attempt : null;
      throw error;
    }
    unconfirmed.current = null;
    uploaded.current.clear();
  }

  async function submit(values: Record<string, FormDataEntryValue>) {
    setNotice("");
    const issues: Record<string, string> = {};
    const selected: SelectedCut[] = [];
    for (const { index, key } of pending) {
      const file = values[String(index)];
      if (!(file instanceof File) || !file.size) {
        issues[key] = "이 컷에 제출할 사진을 선택하세요.";
      } else if (file.type && !photoTypes.includes(file.type)) {
        issues[key] = "JPG 또는 PNG 파일을 선택하세요.";
      } else if (file.size > MAX_UPLOAD_BYTES) {
        issues[key] = "사진은 12MB 이하여야 합니다.";
      } else {
        selected.push({ index, key, file });
      }
    }
    setErrors(issues);

    const previous = unconfirmed.current;
    if (previous?.version === version && selected.length === pending.length
      && previous.selected.length === selected.length
      && previous.selected.every(({ index, key, file }, i) =>
        index === selected[i].index && key === selected[i].key && file === selected[i].file)
    ) {
      // The first request may already have moved the job into review.
      await submitDelivery(previous);
      return;
    }
    unconfirmed.current = null;

    if (structured) {
      const query = new URLSearchParams({ revision: String(version) });
      for (const { key } of selected) query.append("cutIds", key);
      let missingCuts: { cutId: string }[];
      try {
        ({ missingCuts } = await api(`jobs/${job.id}/delivery-check?${query}`));
      } catch (error) {
        if (!(error instanceof ApiError) || error.status !== 409) throw error;
        await refresh();
        setErrors({});
        setNotice("최신 작업지시를 불러왔습니다. 선택한 사진을 확인한 뒤 다시 제출해 주세요.");
        return;
      }
      if (missingCuts.length) {
        setErrors({
          ...Object.fromEntries(missingCuts.map(({ cutId }) => [cutId, "이 컷에 제출할 사진을 선택하세요."])),
          ...issues,
        });
        return;
      }
    }
    if (Object.keys(issues).length) return;

    const photos: Record<string, string> = {};
    for (const { index, key, file } of selected) {
      try {
        const cached = uploaded.current.get(key);
        const path = cached?.file === file ? cached.path : await upload(file, job.id);
        uploaded.current.set(key, { file, path });
        photos[index] = path;
      } catch (error) {
        setErrors({
          [key]:
            error instanceof Error
              ? error.message
              : "사진을 올리지 못했습니다.",
        });
        return;
      }
    }
    await submitDelivery({ version, selected, photos });
  }

  return (
    <form onSubmit={form(submit)}>
      <p>편집한 JPG/PNG를 컷별로 등록하세요. 각 12MB · 3,200만 화소 이하</p>
      {notice && <p className="warn" role="status">{notice}</p>}
      {pending.map(({ index, key, latest }) => {
        const message = errors[key];
        const errorId = `delivery-error-${job.id}-${index}`;
        return (
          <div key={key}>
            <Field
              name={String(index)}
              label={
                latest?.note
                  ? `${job.cuts[index]} · ${latest.note}`
                  : job.cuts[index]
              }
              type="file"
              accept={photoTypes.join(",")}
              required={false}
              aria-invalid={Boolean(message)}
              aria-describedby={message ? errorId : undefined}
              onChange={() => {
                uploaded.current.delete(key);
                setErrors((current) => ({ ...current, [key]: "" }));
              }}
            />
            {message && (
              <p className="warn" role="alert" id={errorId}>
                {message}
              </p>
            )}
          </div>
        );
      })}
      <button className="primary">결과물 제출</button>
    </form>
  );
}
