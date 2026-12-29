import { categoriesOf, type StudioProfile } from "./studio";

const groups = [
  {
    name: "의류",
    icon: "의류",
    items: ["상의", "팬츠", "스커트", "원피스", "투피스/세트", "아우터"],
    MEN: ["M10_01_main", "M05_01_main", "M09_01_main", "M08_01_main"],
    WOMEN: ["W06_01_main", "W03_01_main", "W04_01_main", "W01_01_main"],
  },
  {
    name: "잡화 (ACC)",
    icon: "잡화(ACC)",
    items: ["잡화", "ACC", "가방", "신발"],
    ACC: ["A04_01_main", "A06_01_main", "A03_01_main", "A08_01_main"],
  },
  {
    name: "이너웨어",
    icon: "이너웨어",
    items: ["이너웨어/잠옷"],
    MEN: ["P02_01_main", "P04_01_main", "P06_01_main", "P02_04_styled"],
    WOMEN: ["P01_01_main", "P03_01_main", "P05_01_main", "P01_04_styled"],
  },
  {
    name: "아웃도어",
    icon: "아웃도어",
    items: ["트레이닝", "아우터"],
    MEN: ["O01_01_main", "O03_01_main", "O05_01_main", "O01_04_styled"],
    WOMEN: ["O02_01_main", "O04_01_main", "O06_01_main", "O02_04_styled"],
  },
  {
    name: "키즈",
    icon: "키즈",
    items: ["아동복", "유아복", "KIDS"],
  },
];
export default groups;

export function groupFor(selection: string) {
  return groups.find((g) => g.name === selection.split("/")[0]);
}

export function matchesItem(selection: string, item: string) {
  const group = groupFor(selection);
  // 입점 정보의 분류(의류 MEN)는 성별까지 정해져 있다.
  const [, name, gender] = item.match(/^(.+) (MEN|WOMEN)$/) || [];
  if (group && gender) {
    const side = selection.split("/")[1];
    return (
      name.replace("(", " (") === group.name && (!side || side === gender)
    );
  }
  return (
    !group ||
    group.items.includes(item) ||
    item === group.name ||
    item === selection ||
    (selection === group.name &&
      ["MEN", "WOMEN"].some((side) => item === group.name + "/" + side))
  );
}

export function matchesGroup(selection: string, studio: StudioProfile) {
  return (
    selection === "전체" ||
    categoriesOf(studio).some((item) => matchesItem(selection, item)) ||
    (studio.category === "패션" &&
      ((studio.cover === "/photos/11.webp" &&
        selection.split("/")[0] === "의류") ||
        (studio.cover === "/photos/5.webp" && selection === "잡화 (ACC)")))
  );
}

export function GroupLooks({
  selection,
  select,
}: {
  selection: string;
  select: (s: string) => void;
}) {
  const group = groupFor(selection);
  if (!group) return null;
  const side = selection.split("/")[1];
  const examples =
    group.ACC ??
    (side === "MEN" ? group.MEN : side === "WOMEN" ? group.WOMEN : null);
  return (
    <div className="groupLooks">
      {group.MEN && (
        <div role="group" aria-label={group.name + " 세부 분류"}>
          {["MEN", "WOMEN"].map((label) => (
            <button
              key={label}
              aria-pressed={side === label}
              onClick={() =>
                select(side === label ? group.name : group.name + "/" + label)
              }
            >
              {label}
            </button>
          ))}
        </div>
      )}
      {examples && (
        <figure>
          <figcaption>
            {group.name} {side} · 촬영 스타일 예시
          </figcaption>
          {examples.map((file) => (
            <img key={file} src={"/photos/samples/" + file + ".webp"} alt="" />
          ))}
        </figure>
      )}
    </div>
  );
}
