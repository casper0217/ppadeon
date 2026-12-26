import { useRef, useState, type FormEventHandler } from "react";
import { MAX_UPLOAD_BYTES } from "../api";
import { Field } from "../components/fields";

const photoTypes = ["image/jpeg", "image/png"];

type Props = {
  job: {
    id: number;
    cuts: string[];
    files: { result: string; note?: string }[][];
  };
  form: (
    action: (values: Record<string, FormDataEntryValue>) => Promise<void>,
  ) => FormEventHandler<HTMLFormElement>;
  upload: (file: File, jobId: number) => Promise<string>;
  deliver: (photos: Record<string, string>) => Promise<unknown>;
};

export default function DeliveryForm({ job, form, upload, deliver }: Props) {
  const [errors, setErrors] = useState<Record<number, string>>({});
  const uploaded = useRef<Record<number, { file: File; path: string }>>({});
  const pending = job.files
    .map((versions, index) => ({ index, latest: versions.at(-1) }))
    .filter(({ latest }) => latest?.result !== "승인");

  async function submit(values: Record<string, FormDataEntryValue>) {
    const issues: Record<number, string> = {};
    const selected: { index: number; file: File }[] = [];
    for (const { index } of pending) {
      const file = values[String(index)];
      if (!(file instanceof File) || !file.size) {
        issues[index] = "이 컷에 제출할 사진을 선택하세요.";
      } else if (file.type && !photoTypes.includes(file.type)) {
        issues[index] = "JPG 또는 PNG 파일을 선택하세요.";
      } else if (file.size > MAX_UPLOAD_BYTES) {
        issues[index] = "사진은 12MB 이하여야 합니다.";
      } else {
        selected.push({ index, file });
      }
    }
    setErrors(issues);
    if (Object.keys(issues).length) return;

    const photos: Record<string, string> = {};
    for (const { index, file } of selected) {
      try {
        const cached = uploaded.current[index];
        const path = cached?.file === file ? cached.path : await upload(file, job.id);
        uploaded.current[index] = { file, path };
        photos[index] = path;
      } catch (error) {
        setErrors({
          [index]:
            error instanceof Error
              ? error.message
              : "사진을 올리지 못했습니다.",
        });
        return;
      }
    }
    await deliver(photos);
    uploaded.current = {};
  }

  return (
    <form onSubmit={form(submit)}>
      <p>편집한 JPG/PNG를 컷별로 등록하세요. 각 12MB · 3,200만 화소 이하</p>
      {pending.map(({ index, latest }) => {
        const message = errors[index];
        const errorId = `delivery-error-${job.id}-${index}`;
        return (
          <div key={index}>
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
                delete uploaded.current[index];
                setErrors((current) => ({ ...current, [index]: "" }));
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
