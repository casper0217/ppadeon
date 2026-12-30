import { api } from "../api";

type Props = {
  jobId: number;
  active: boolean;
  hasCuts: boolean;
  run: (action: () => Promise<void>) => void;
};

export default function WorkOrderDownload({
  jobId,
  active,
  hasCuts,
  run,
}: Props) {
  function downloadFile(blob: Blob, name: string) {
    const url = URL.createObjectURL(blob);
    const anchor = document.createElement("a");
    anchor.href = url;
    anchor.download = name;
    anchor.click();
    window.setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  async function downloadOrder() {
    const order = await api(`jobs/${jobId}/work-order`);
    downloadFile(
      new Blob([JSON.stringify(order, null, 2) + "\n"], { type: "application/json" }),
      `work-order-${jobId}-r${order.revision}.json`,
    );
  }

  async function downloadSample() {
    const order = await api(`jobs/${jobId}/work-order`);
    const name = order.approvedSample.id;
    const response = await fetch(`/api/photo/${encodeURIComponent(name)}`);
    if (!response.ok) throw Error("승인 테스트 촬영본을 받지 못했습니다. 다시 시도해 주세요.");
    downloadFile(await response.blob(), name);
  }

  return (
    <>
      {!active && (
        <p className="warn">구독 복구 후 작업지시를 받을 수 있습니다.</p>
      )}
      {active && !hasCuts && (
        <p className="warn">
          제품과 컷의 연결을 확인한 뒤 작업지시를 받을 수 있습니다.
        </p>
      )}
      <button
        className="soft"
        type="button"
        disabled={!active || !hasCuts}
        onClick={() => run(downloadOrder)}
      >
        작업지시 JSON 받기
      </button>
      <button
        className="soft"
        type="button"
        disabled={!active || !hasCuts}
        onClick={() => run(downloadSample)}
      >
        승인 테스트 촬영본 받기
      </button>
    </>
  );
}
