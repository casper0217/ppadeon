import { useState, useRef } from "react";
import {
  ArrowLeft,
  ArrowRight,
  ChevronDown,
  CloudUpload,
  Download,
  FileArchive,
  Image as Photo,
  LockKeyhole,
  MonitorDown,
  PackageCheck,
  ShieldCheck,
  X,
} from "lucide-react";

export function StudioTools({ go }) {
  return (
    <section className="toolsPage">
      <button onClick={() => go("studio")}>
        <ArrowLeft size={16} /> 작업 관리
      </button>
      <div className="toolsBanner">
        <div>
          <small>STUDIO　/　WINDOWS</small>
          <h1>스튜디오 프로그램 설치</h1>
          <p>PC에서 사진을 편집하고, 발주별로 묶어 브랜드에 전달하세요.</p>
          <a className="primary" download href="/api/studio/tools/delivery">
            <Download size={18} /> 납품 도구 다운로드
          </a>
          <p className="toolsMeta">Windows 10 · 11　/　ZIP 설치 패키지</p>
        </div>
        <div className="toolsArt" aria-hidden="true">
          <div>
            <i />
            <i />
            <i />
            <div>
              <Photo />
              <Photo />
              <Photo />
            </div>
          </div>
          <FileArchive />
        </div>
      </div>
      <div className="toolSteps">
        <article>
          <MonitorDown />
          <h3>01　설치</h3>
          <p>
            압축을 모두 풀고 <b>Install.cmd</b>를 실행하세요. 시작 메뉴에서
            Ppadeon Delivery를 다시 열 수 있습니다.
          </p>
        </article>
        <article>
          <FileArchive />
          <h3>02　파일 묶기</h3>
          <p>
            편집한 JPG와 PNG를 선택해 ZIP으로 저장하세요. 사진은 이 단계에서 PC
            밖으로 전송되지 않습니다.
          </p>
        </article>
        <article>
          <PackageCheck />
          <h3>03　브랜드에 전달</h3>
          <p>
            작업 관리에서 본 촬영 프로젝트를 열고 ‘ZIP 일괄 납품’을 선택하세요.
          </p>
          <button onClick={() => go("studio")}>
            작업 관리로 이동 <ArrowRight size={16} />
          </button>
        </article>
      </div>
      <details className="editorSetup">
        <summary>
          <Photo size={22} /> 옷결 4.0 편집기 <span>별도 모델 필요</span>
          <ChevronDown size={18} />
        </summary>
        <p>
          이 패키지는 Windows x64용 소스 설치본입니다. Python 3.12와 py 실행기,
          인터넷 연결이 필요합니다. AI 모델과 보정용 이미지 6개는 포함되지
          않습니다.
        </p>
        <ol>
          <li>
            ZIP을 풀고 assets.json에 명시된 6개 파일을 app 폴더에 넣으세요.
          </li>
          <li>
            Install-Editor.cmd를 실행해 의존성을 설치하고 파일 검증을 마치세요.
          </li>
          <li>
            이후 Start-Editor.cmd로 실행하세요. 웹 납품용은 JPG 또는 PNG로
            저장하세요.
          </li>
        </ol>
        <a className="soft" download href="/api/studio/tools/otgyeol">
          <Download size={17} /> 옷결 설치 패키지
        </a>
      </details>
    </section>
  );
}

const mb = (bytes: number) =>
  (bytes / 1e6).toLocaleString("ko-KR", { maximumFractionDigits: 2 }) + " MB";
export function ArchivePanel({
  j,
  brand,
  active,
  act,
  run,
  form,
  refresh,
  go,
}) {
  const [file, select] = useState<File | null>(null);
  const [error, warn] = useState("");
  const [progress, update] = useState<number | null>(null);
  const [revision, setRevision] = useState(false);
  const picker = useRef<HTMLInputElement>(null);
  const history = j.deliveries ?? [];
  const latest = history.at(-1);
  const send = !brand && ["본 촬영", "수정 요청"].includes(j.status);
  const review = brand && j.status === "납품 검수";
  const busy = progress !== null;
  function choose(f?: File) {
    if (busy) return;
    if (picker.current) picker.current.value = "";
    const msg = !f
      ? ""
      : !f.name.toLowerCase().endsWith(".zip") || !f.size
        ? "사진을 담은 ZIP 파일 한 개를 선택하세요."
        : f.size > 128000000
          ? "ZIP은 128MB 이하로 선택하세요."
          : "";
    warn(msg);
    select(msg ? null : (f ?? null));
  }
  async function submit() {
    if (!file || busy) return;
    update(0);
    warn("");
    try {
      await new Promise<void>((resolve, reject) => {
        const xhr = new XMLHttpRequest();
        xhr.open(
          "POST",
          "/api/jobs/" + j.id + "/deliveries?revision=" + j.events.length,
        );
        xhr.responseType = "json";
        xhr.setRequestHeader("Content-Type", "application/zip");
        xhr.setRequestHeader("x-ppadeon", "web");
        xhr.upload.onprogress = (e) => {
          if (e.lengthComputable)
            update(Math.round((e.loaded * 100) / e.total));
        };
        xhr.onload = () =>
          xhr.status === 200
            ? resolve()
            : reject(
                new Error(
                  xhr.response?.detail ||
                    "납품에 실패했습니다. 프로젝트를 새로고침하세요.",
                ),
              );
        xhr.onerror = () =>
          reject(
            new Error("연결이 끊겼습니다. 새로고침 후 제출 여부를 확인하세요."),
          );
        xhr.send(file);
      });
      await refresh();
      select(null);
    } catch (e) {
      warn(e instanceof Error ? e.message : "제출 결과를 확인하세요.");
    } finally {
      update(null);
    }
  }
  return (
    <div className="shipPanel">
      <div className="shipInfo">
        <LockKeyhole size={16} /> {j.studio} <ArrowRight size={14} /> {j.brand}
      </div>
      {send && (
        <>
          {latest?.note && <p className="warn">수정 요청　{latest.note}</p>}
          {!latest.received && active && (
            <div className="flowNotice">
              <p>
                파일을 열어 본 뒤 작업자에게 수령 사실을 알릴 수 있어요. 검수는
                계속할 수 있어요.
              </p>
              <button
                className="soft"
                onClick={() =>
                  run(() => act("ackZip", j, { packageId: latest.id }))
                }
              >
                ZIP 수령 확인
              </button>
            </div>
          )}
          <p>
            요청한 {j.cuts.length}컷을 모두 담아 주세요. 브랜드가 ZIP 전체를
            검수하며 수정할 때도 전체 파일을 다시 제출합니다.
          </p>
          <input
            hidden
            type="file"
            ref={picker}
            accept=".zip,application/zip"
            onChange={(e) => choose(e.target.files?.[0])}
          />
          <div
            className="shipDrop"
            onDragOver={(e) => e.preventDefault()}
            onDrop={(e) => {
              e.preventDefault();
              if (e.dataTransfer.files.length === 1)
                choose(e.dataTransfer.files[0]);
              else {
                choose();
                warn("ZIP을 하나만 선택하세요.");
              }
            }}
          >
            {file ? (
              <>
                <FileArchive size={34} />
                <strong>{file.name}</strong>
                <span>{mb(file.size)}</span>
                <button disabled={busy} onClick={() => choose()}>
                  <X size={16} /> 선택 취소
                </button>
              </>
            ) : (
              <>
                <CloudUpload size={34} />
                <strong>편집본 ZIP을 여기에 놓으세요</strong>
                <span>JPG · PNG 최대 100장　/　장당 24MB　/　전체 128MB</span>
                <button
                  className="soft"
                  disabled={!active}
                  onClick={() => picker.current?.click()}
                >
                  ZIP 선택
                </button>
              </>
            )}
          </div>
          <small>
            압축 전후 각각 128MB 이하 · 사진당 3,200만 화소, 총 5억 화소 이하 ·
            암호 및 중첩 압축 제외
          </small>
          <small>
            파일명과 사진 속 위치 정보 등 메타데이터가 전달됩니다. 제출 전에
            확인하세요.
          </small>
          {busy && (
            <progress
              value={progress ?? 0}
              max="100"
              aria-label="업로드 진행률"
            />
          )}
          <div className="between">
            <button disabled={busy} onClick={() => go("studio-tools")}>
              <MonitorDown size={16} /> 납품 도구 설치
            </button>
            <button
              className="primary"
              disabled={!file || busy || !active}
              onClick={submit}
            >
              {busy
                ? progress === 100
                  ? "사진 검사 중…"
                  : progress + "% 전송 중"
                : error
                  ? "ZIP 다시 제출"
                  : "ZIP 제출"}{" "}
              <ArrowRight size={16} />
            </button>
          </div>
        </>
      )}
      {error && (
        <p role="alert" className="warn">
          {error} <button onClick={() => run(refresh)}>새로고침</button>
        </p>
      )}
      {!active && <p className="warn">구독을 복구한 뒤 이용하세요.</p>}
      {history.length > 0 && (
        <div className="shipHistory">
          <h4>편집본 ZIP　·　{history.length}건</h4>
          {history
            .slice()
            .reverse()
            .map((pkg, i) => (
              <article key={pkg.id}>
                <FileArchive />
                <div>
                  <strong>
                    편집본 v{history.length - i}　·　{pkg.status}
                  </strong>
                  <small>
                    {pkg.count}장　{mb(pkg.size)}　{pkg.time}
                  </small>
                  {pkg.note && <small>{pkg.note}</small>}
                  {pkg.received && (
                    <small>브랜드 수령 확인 · {pkg.received}</small>
                  )}
                </div>
                {active && (
                  <a
                    className="soft"
                    href={"/api/jobs/" + j.id + "/deliveries/" + pkg.id}
                    download
                  >
                    <Download size={16} /> 다운로드
                  </a>
                )}
              </article>
            ))}
        </div>
      )}
      {review && (
        <>
          <p>
            요청한 {j.cuts.length}컷과 편집 상태를 확인하세요. 전체 승인하면
            납품이 완료됩니다.
          </p>
          <div className="actions">
            <button
              className="primary"
              disabled={!active}
              onClick={() =>
                run(() => act("approveZip", j, { packageId: latest.id }))
              }
            >
              <ShieldCheck size={17} /> ZIP 전체 승인
            </button>
            <button disabled={!active} onClick={() => setRevision(!revision)}>
              {revision ? "닫기" : "수정 요청"}
            </button>
          </div>
          {revision && (
            <form
              onSubmit={form((v) =>
                act("reviseZip", j, { packageId: latest.id, note: v.note }),
              )}
            >
              <textarea
                required
                name="note"
                maxLength={500}
                placeholder="수정할 파일명과 요청 사항을 적어 주세요."
                aria-label="수정 요청 사유"
              />
              <button className="soft" disabled={!active}>
                수정 요청 보내기
              </button>
            </form>
          )}
        </>
      )}
      {!brand && j.status === "납품 검수" && (
        <p role="status">
          브랜드에 전달했습니다. 검수 결과를 기다리고 있습니다.
        </p>
      )}
      {j.status === "완료" && (
        <p role="status">최종 편집본이 승인되었습니다.</p>
      )}
    </div>
  );
}
