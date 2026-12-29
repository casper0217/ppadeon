import { categoriesOf, type StudioProfile } from "./studio";
import fashionGroups from "../../backend/fashion-groups.json";

const groups = fashionGroups;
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
      name.replace(/\s*\(/, " (") === group.name && (!side || side === gender)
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
  const legacyCover = groupFor(selection)?.legacyCover;
  return (
    selection === "전체" ||
    categoriesOf(studio).some((item) => matchesItem(selection, item)) ||
    (studio.category === "패션" && Boolean(legacyCover) && studio.cover === legacyCover)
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
