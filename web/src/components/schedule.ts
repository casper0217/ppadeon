// 촬영 희망일을 기준으로 스튜디오의 작업 순서에 맞춘 예상 일정을 계산한다.
// 주말과 공휴일은 쉬는 날로 본다. 실제 일정은 견적서에서 확정한다.
const HOLIDAYS =
  "01-01 03-01 05-01 05-05 06-06 07-17 08-15 10-03 10-09 12-25".split(" ");
// 해마다 바뀌는 음력 명절과 대체공휴일. 매년 월력요항을 보고 다음 해를 추가한다.
const YEARLY = (
  "2027-02-08 2027-02-09 2027-05-03 2027-05-13 2027-07-19 2027-08-16 " +
  "2027-09-14 2027-09-15 2027-09-16 2027-10-04 2027-10-11 2027-12-27"
).split(" ");

export type WorkDays = {
  prepDays?: number | null; // 제품 도착부터 테스트 촬영까지
  testDays?: number | null; // 테스트 촬영부터 본 촬영까지
  editDays?: number | null; // 본 촬영부터 보정본 납품까지
};

export const toDate = (value: string) => new Date(value + "T12:00:00");
export const toValue = (date: Date) => date.toLocaleDateString("sv-SE");

export const isWorkday = (date: Date) =>
  date.getDay() % 6 !== 0 &&
  !HOLIDAYS.includes(toValue(date).slice(5)) &&
  !YEARLY.includes(toValue(date));

/** 영업일 기준으로 days일 뒤(음수면 앞)의 날짜 */
export function addWorkdays(date: Date, days: number) {
  const result = new Date(date);
  for (let left = Math.abs(days); left > 0;) {
    result.setDate(result.getDate() + Math.sign(days));
    if (isWorkday(result)) left -= 1;
  }
  return result;
}

const daysOf = (studio: WorkDays) => ({
  prep: studio.prepDays ?? 1,
  test: studio.testDays ?? 1,
  edit: studio.editDays ?? 3,
});

export type Stage = {
  id: "ship" | "arrive" | "test" | "shoot" | "deliver" | "return";
  label: string;
  date: string;
};

export function scheduleOf(
  studio: WorkDays,
  shoot: string,
  returned = false,
): Stage[] {
  const { prep, test, edit } = daysOf(studio);
  const day = toDate(shoot);
  const testing = addWorkdays(day, -test);
  const arrive = addWorkdays(testing, -prep);
  const deliver = addWorkdays(day, edit);
  const stages: [Stage["id"], string, Date][] = [
    ["ship", "제품 발송 마감", addWorkdays(arrive, -1)],
    ["arrive", "제품 도착·상태 확인", arrive],
    ["test", "테스트 촬영·샘플 확인", testing],
    ["shoot", "본 촬영", day],
    ["deliver", "보정 이미지 납품", deliver],
  ];
  // 납품 후 하루 검수하고 다음 날 반송하면 그다음 날 도착한다.
  if (returned)
    stages.push(["return", "제품 반송 도착", addWorkdays(deliver, 3)]);
  return stages.map(([id, label, date]) => ({
    id,
    label,
    date: toValue(date),
  }));
}

/** 오늘 제품을 보낸다고 할 때 가장 빠른 촬영일 */
export function earliestShoot(studio: WorkDays, today = new Date()) {
  const { prep, test } = daysOf(studio);
  const start = toDate(toValue(today));
  const ship = isWorkday(start) ? start : addWorkdays(start, 1);
  return toValue(addWorkdays(ship, 1 + prep + test));
}

export const shortDate = (value: string) =>
  toDate(value).toLocaleDateString("ko-KR", {
    month: "long",
    day: "numeric",
    weekday: "short",
  });
