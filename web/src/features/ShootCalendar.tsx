import { useState } from "react";
import { ChevronLeft, ChevronRight } from "lucide-react";
import {
  isWorkday,
  shortDate,
  toDate,
  toValue,
  type Stage,
} from "../components/schedule";

const LEGEND: [Stage["id"], string][] = [
  ["arrive", "제품 도착"],
  ["test", "테스트 촬영"],
  ["shoot", "본 촬영"],
  ["deliver", "이미지 납품"],
];

/** 촬영 희망일을 고르면 앞뒤 작업일을 같은 달력에 표시한다. */
export default function ShootCalendar({
  value,
  earliest,
  stages,
  choose,
}: {
  value: string;
  earliest: string;
  stages: Stage[];
  choose: (value: string) => void;
}) {
  const [month, turn] = useState(() => {
    const first = toDate(value || earliest);
    // 이번 달에 고를 수 있는 날이 거의 없으면 다음 달부터 보여 준다.
    if (!value) first.setDate(first.getDate() + 6);
    first.setDate(1);
    return first;
  });
  const start = new Date(month);
  start.setDate(1 - month.getDay());
  const days = Array.from({ length: 42 }, (_, i) => {
    const day = new Date(start);
    day.setDate(start.getDate() + i);
    return day;
  });
  const move = (amount: number) => {
    const next = new Date(month);
    next.setMonth(month.getMonth() + amount);
    turn(next);
  };
  const title = month.toLocaleDateString("ko-KR", {
    year: "numeric",
    month: "long",
  });
  return (
    <div className="calendar" role="group" aria-label="촬영 희망일 달력">
      <div className="between">
        <button
          type="button"
          aria-label="이전 달"
          disabled={toValue(month).slice(0, 7) <= earliest.slice(0, 7)}
          onClick={() => move(-1)}
        >
          <ChevronLeft size={18} />
        </button>
        <b aria-live="polite">{title}</b>
        <button type="button" aria-label="다음 달" onClick={() => move(1)}>
          <ChevronRight size={18} />
        </button>
      </div>
      <div className="days">
        {["일", "월", "화", "수", "목", "금", "토"].map((name) => (
          <span key={name}>{name}</span>
        ))}
        {days.map((day) => {
          const date = toValue(day);
          const stage = stages.find((s) => s.date === date && s.id !== "ship");
          const inside = day.getMonth() === month.getMonth();
          return (
            <button
              type="button"
              key={date}
              className={[stage?.id, inside ? "" : "outside"]
                .filter(Boolean)
                .join(" ")}
              disabled={date < earliest || !isWorkday(day)}
              aria-pressed={value === date}
              aria-label={shortDate(date) + (stage ? " " + stage.label : "")}
              onClick={() => choose(date)}
            >
              {day.getDate()}
            </button>
          );
        })}
      </div>
      <p className="legend">
        {LEGEND.map(([id, label]) => (
          <span key={id}>
            <i className={id} />
            {label}
          </span>
        ))}
      </p>
    </div>
  );
}
