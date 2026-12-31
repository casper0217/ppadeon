import groups from "../../backend/tag-groups.json";
import { categoriesOf, type StudioProfile } from "./studio";

// 스튜디오가 입점할 때 상품마다 적은 해시태그로 추천한다. 비슷한 말은 tag-groups.json의
// 한 묶음으로 보고, 챗봇(backend/hashtags.py)도 같은 규칙을 쓴다.
const plain = (text: string) =>
  text.normalize("NFC").toLowerCase().replace(/[#\s·]/g, "");

/** 상품마다 적은 해시태그를 겹치지 않게 모은다. '심플/모던'은 둘로 나눈다. */
export function tagsOf(studio: StudioProfile) {
  const found = new Map<string, string>();
  for (const service of studio.services || [])
    for (const tag of service.tags || [])
      for (const part of tag.split("/"))
        if (plain(part) && !found.has(plain(part)))
          found.set(plain(part), part.trim().replace(/^#/, ""));
  return [...found.values()];
}

/** 태그가 속한 묶음. 묶음에 없는 태그는 적힌 말 그대로 한 묶음이 된다. */
export const groupOf = (tag: string) =>
  groups.find((g) => g.words.some((word) => plain(tag).includes(word)))
    ?.name || plain(tag);

/** 묶음마다 그 스튜디오가 적은 태그 */
function grouped(studio: StudioProfile) {
  const found = new Map<string, string[]>();
  for (const tag of tagsOf(studio)) {
    const name = groupOf(tag);
    found.set(name, [...(found.get(name) || []), tag]);
  }
  return found;
}

/** 고를 수 있는 해시태그. 두 곳 이상이 쓴 묶음만 보여 준다. */
export function choices(studios: StudioProfile[], limit = 12) {
  const count = new Map<string, number>();
  for (const studio of studios)
    for (const name of grouped(studio).keys())
      count.set(name, (count.get(name) || 0) + 1);
  const known = groups.map((g) => g.name).filter((name) => count.has(name));
  const others = [...count.keys()]
    .filter((name) => !known.includes(name))
    .sort((a, b) => count.get(b)! - count.get(a)!);
  return [...known, ...others]
    .filter((name) => count.get(name)! > 1)
    .slice(0, limit);
}

export type Liked<T> = { studio: T; weight: number };
export type Recommendation<T> = { studio: T; tags: string[] };

/**
 * 해시태그로 스튜디오를 추천 순서대로 늘어놓고, 추천한 이유가 되는 태그를 함께 돌려준다.
 *
 * - 고른 해시태그가 있으면 하나라도 맞는 곳만 남기고 많이 맞는 순서로 놓는다.
 * - 고르지 않았으면 저장하거나 본 스튜디오(liked)와 해시태그, 분류가 비슷한 순서로 놓고
 *   이미 아는 곳은 뒤로 보낸다. 비교할 곳이 없으면 null을 돌려준다.
 *
 * 여러 곳이 쓰는 흔한 태그보다 드문 태그가 맞을 때 점수가 높다.
 */
export function recommend<T extends StudioProfile>(
  studios: T[],
  picked: string[],
  liked: Liked<T>[],
): Recommendation<T>[] | null {
  const tagged = liked.filter(({ studio }) => tagsOf(studio).length);
  if (!picked.length && !tagged.length) return null;
  const all = studios.map((studio) => ({ studio, own: grouped(studio) }));
  const rarity = (name: string) =>
    Math.log(
      1 + all.length / (1 + all.filter(({ own }) => own.has(name)).length),
    );
  const strength = (own: Map<string, string[]>, name: string) =>
    own.has(name) ? (1 - 0.5 ** own.get(name)!.length) * rarity(name) : 0;

  // 저장하거나 본 스튜디오의 해시태그를 모은 취향
  const taste = new Map<string, number>();
  for (const { studio, weight } of tagged) {
    const own = grouped(studio);
    for (const name of own.keys())
      taste.set(name, (taste.get(name) || 0) + weight * strength(own, name));
  }
  const size = (values: number[]) => Math.hypot(...values) || 1;
  const similar = (own: Map<string, string[]>) => {
    const mine = [...own.keys()].map((name) => strength(own, name));
    const shared = [...own.keys()].reduce(
      (sum, name) => sum + strength(own, name) * (taste.get(name) || 0),
      0,
    );
    return shared / size(mine) / size([...taste.values()]);
  };
  const total = liked.reduce((sum, { weight }) => sum + weight, 0) || 1;
  const sameKind = (studio: T) =>
    liked.reduce((sum, { studio: other, weight }) => {
      const mine = categoriesOf(studio);
      return categoriesOf(other).some((c) => mine.includes(c))
        ? sum + weight
        : sum;
    }, 0) / total;

  const known = new Set(liked.map(({ studio }) => studio.id));
  return all
    .map(({ studio, own }) => {
      const reasons = picked.length
        ? picked.filter((name) => own.has(name))
        : [...own.keys()]
            .filter((name) => taste.has(name))
            .sort(
              (a, b) =>
                strength(own, b) * taste.get(b)! -
                strength(own, a) * taste.get(a)!,
            );
      const affinity = 0.7 * similar(own) + 0.3 * sameKind(studio);
      const score = picked.length
        ? [
            reasons.length,
            reasons.reduce((sum, name) => sum + strength(own, name), 0),
            affinity,
          ]
        : [known.has(studio.id) ? 0 : 1, affinity];
      return {
        studio,
        tags: reasons.flatMap((name) => own.get(name)!).slice(0, 3),
        score: [...score, studio.savedCount || 0],
      };
    })
    .filter(({ tags }) => !picked.length || tags.length)
    .sort((a, b) => {
      const i = a.score.findIndex((n, k) => Math.abs(n - b.score[k]) > 1e-9);
      return i < 0 ? a.studio.id - b.studio.id : b.score[i] - a.score[i];
    })
    .map(({ studio, tags }) => ({ studio, tags }));
}
