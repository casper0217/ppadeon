const won = (n) => Number(n).toLocaleString("ko-KR") + "원";
const photo = (id: string) => `/photos/samples/${id}.webp`;
const costs = {
  testCost: "샘플비",
  mainCost: "본 촬영비",
  editCost: "보정비",
  otherCost: "기타 비용",
};
const dates = {
  valid: "견적 유효기한",
  arrival: "제품 도착일",
  sample: "샘플 제출일",
  reply: "회신 기한",
  shoot: "본 촬영일",
  due: "최종 납기",
};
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
export { dates, costs, won, Field, photo };
