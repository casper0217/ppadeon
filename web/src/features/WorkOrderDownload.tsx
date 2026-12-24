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
  async function download() {
    const order = await api(`jobs/${jobId}/work-order`);
    const blob = new Blob([JSON.stringify(order, null, 2) + "\n"], {
      type: "application/json",
    });
    const url = URL.createObjectURL(blob);
    const anchor = document.createElement("a");
    anchor.href = url;
    anchor.download = `work-order-${jobId}-r${order.revision}.json`;
    anchor.click();
    window.setTimeout(() => URL.revokeObjectURL(url), 1000);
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
        onClick={() => run(download)}
      >
        작업지시 JSON 받기
      </button>
    </>
  );
}
