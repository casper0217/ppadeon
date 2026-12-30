const won = (n) => Number(n).toLocaleString("ko-KR") + "원";
const photo = (id: string) => `/photos/samples/${id}.webp`;
const costs = {
  testCost: "테스트 촬영비",
  mainCost: "본 촬영비",
  editCost: "보정비",
  otherCost: "기타 추가비용",
};
const requestDates = { sample: "테스트 촬영 일정", due: "최종 납기 예정일" };
// Keep free-text budgets on existing requests readable.
export const budgetLabel = (value: string | number) =>
  /^[0-9]+$/.test(String(value))
    ? BigInt(value).toLocaleString("ko-KR") + "원"
    : value;
// Historical project states stay unchanged in jobs.doc and the agent API.
export function displayStage(value: string) {
  return (
    (
      {
        "견적 요청": "견적 문의",
        거절: "반려",
        "샘플 촬영": "테스트 촬영",
        "샘플 검토": "테스트 촬영본 검수",
        "샘플 수정": "테스트 재촬영 요청",
        "샘플 승인": "테스트 촬영 승인",
        완료: "납품 완료",
      } as Record<string, string>
    )[value] ?? value
  );
}
export const testCopy = (text: string) =>
  text
    .replaceAll("샘플 테스트", "테스트 촬영")
    .replaceAll("샘플 촬영", "테스트 촬영")
    .replaceAll("샘플 컷", "테스트 컷")
    .replaceAll("샘플 승인", "테스트 촬영 승인")
    .replaceAll("샘플", "테스트 촬영본");

export function MoneyField({
  name,
  label,
  value,
  change,
}: {
  name: string;
  label: string;
  value: string;
  change: (value: string) => void;
}) {
  const increments = [1000, 5000, 10000, 100000, 1000000];
  return (
    <div className="moneyField">
      <label>
        {label} (원)
        <input
          name={name}
          type="number"
          min="0"
          max="999999999"
          required
          value={value}
          onChange={(e) => change(e.target.value)}
        />
      </label>
      <div role="group" aria-label={label + " 금액 조정"}>
        {increments.map((amount, i) => (
          <button
            type="button"
            key={amount}
            disabled={Number(value) + amount > 999999999}
            onClick={() => change(String(Number(value) + amount))}
          >
            +{["1천", "5천", "1만", "10만", "100만"][i]}원
          </button>
        ))}
        <button type="button" onClick={() => change("0")}>
          초기화
        </button>
      </div>
    </div>
  );
}
const today = new Date().toLocaleDateString("sv-SE");
function Field({ label, name, type = "text", value = "", ...props }: any) {
  const common = { name, required: true, defaultValue: value, ...props };
  return (
    <label>
      {label}
      {type == "area" ? (
        <textarea {...common} />
      ) : (
        <input
          type={type}
          min={type == "date" ? today : type == "number" ? 0 : undefined}
          {...common}
        />
      )}
    </label>
  );
}
export { requestDates, costs, won, Field, photo };
