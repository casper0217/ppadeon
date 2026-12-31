import cutTypes from "../../backend/cut-types.json";

// 스튜디오의 의류 종류와 작업 사진. 이전 프로필에는 category 하나만 있다.
export type StudioProfile = {
  memberType?: string;
  freelance?: {duty:string; experience:string; workplace:string};
  id: number;
  name: string;
  cover: string;
  gallery?: string[];
  category?: string;
  categories?: string[];
  workCategories?: string[];
  /** 사진마다 확인된 대표 컷 종류. 확인 전이면 비어 있다. 서버의 cuts.py가 정한다. */
  workShots?: string[];
  /** 사진마다 붙은 보조 컷 종류 */
  workTags?: string[][];
  /** 사진 설명. 없으면 컷 상품 이름을 보여 준다. */
  workNotes?: string[];
  portfolioCode?: string;
  /** 시연용 가상 스튜디오 */
  demo?: boolean;
  price?: number | null;
  services?: Product[];
  savedCount?: number;
};

export type Work = {
  src: string;
  category: string;
  cut: string;
  tags: string[];
  note: string;
};

export type Discount = { min: number; percent: number };

/** 컷 수에 맞는 할인율. 가장 높은 구간 하나만 적용한다. */
export const discountFor = (tiers: Discount[] | undefined, cuts: number) =>
  Math.max(
    0,
    ...(tiers || []).filter((t) => cuts >= t.min).map((t) => t.percent),
  );

export const categoriesOf = (s: StudioProfile): string[] =>
  s.categories || (s.category ? [s.category] : []);

/** 큰 분류(의류)나 성별까지 정한 분류(의류 MEN)에 맞는지 확인한다. */
export const inCategory = (category: string, filter: string) =>
  filter === "전체" || category === filter || category.startsWith(filter + " ");

export type Product = {
  specialty: string;
  price: number;
  unit: string;
  maxCuts?: number;
  tags?: string[];
};

/** 사진과 상품에 쓰는 컷 종류. 서버와 같은 목록을 쓴다. */
export const CUTS = cutTypes.map((c) => c.name);

/** 공백을 뺀 글에서 컷 종류를 찾아 [컷 종류, 나머지 글]로 나눈다. */
export function cutIn(text: string): [cut: string, rest: string] {
  for (const { name, words } of cutTypes)
    for (const word of [name, ...words])
      if (text.includes(word))
        return [name, text.replace(word, "").replace("사진", "")];
  return ["", text];
}

/** 확인된 컷 종류. 확인 전인 사진은 스튜디오와 운영팀에게만 보인다. */
export const captionOf = (work: Work) =>
  [work.category, work.note, work.cut || "컷 종류 확인 중"]
    .filter(Boolean)
    .join(" · ");

export const worksOf = (s: StudioProfile): Work[] =>
  [s.cover, ...(s.gallery || [])].filter(Boolean).map((src, i) => ({
    src,
    category: s.workCategories?.[i] || categoriesOf(s)[0] || "",
    cut: s.workShots?.[i] || "",
    tags: s.workTags?.[i] || [],
    note: s.workNotes?.[i] || "",
  }));

/** 그 컷 상품의 사진. 대표 컷 종류가 같은 사진만 쓰고 다른 사진으로 대신하지 않는다. */
export const worksFor = (studio: StudioProfile, product: string) =>
  worksOf(studio).filter((w) => w.cut === product);

/** 스튜디오가 가진 사진의 컷 종류와 장수 */
export const heldCuts = (studio: StudioProfile) =>
  CUTS.map((name) => ({ name, count: worksFor(studio, name).length })).filter(
    (c) => c.count,
  );

/** 컷 상품으로 찍는 분류. 그 상품의 사진에 붙은 분류를 따른다. */
export function kindsFor(studio: StudioProfile, product: string) {
  const kinds = [...new Set(worksFor(studio, product).map((w) => w.category))];
  return kinds.filter(Boolean).length
    ? kinds.filter(Boolean)
    : categoriesOf(studio);
}

/**
 * 추천 카드에 쓰는 대표 사진. 스튜디오가 직접 올린 대표 사진을 먼저 쓰고, 시연용이나
 * 테스트 스튜디오처럼 지정한 사진이 없으면 가로형인 기획전컷, 연출컷 순으로 고른다.
 */
export function representativeWork(s: StudioProfile): Work {
  const works = worksOf(s);
  const chosen = !s.demo && !s.portfolioCode && works[0];
  return (
    chosen ||
    works.find((w) => w.cut === "기획전컷") ||
    works.find((w) => w.cut === "연출컷") ||
    works[0]
  );
}

/** 두 목록이 얼마나 겹치는지 0~1로 나타낸다. */
const overlap = (a: string[], b: string[]) => {
  const all = new Set([...a, ...b]);
  return all.size ? a.filter((x) => b.includes(x)).length / all.size : 0;
};

/**
 * 함께 보면 좋은 스튜디오. 분류, 촬영 방식, 상품 태그로 본 스타일, 가격, 저장 수 순으로
 * 비교한다. 같은 분류가 모자라면 큰 분류가 같은 곳, 나머지 스튜디오 순으로 넓힌다.
 */
export function similarStudios<T extends StudioProfile>(
  studios: T[],
  current: T,
  saved: number[] = [],
  limit = 3,
): T[] {
  const cuts = (s: T) => heldCuts(s).map((c) => c.name);
  const tags = (s: T) => [
    ...new Set((s.services || []).flatMap((r) => r.tags || [])),
  ];
  const groups = (s: T) => categoriesOf(s).map((c) => c.split(" ")[0]);
  const liked = studios.filter((s) => saved.includes(s.id)).flatMap(categoriesOf);
  const score = (s: T) => [
    overlap(categoriesOf(s), categoriesOf(current)),
    overlap(groups(s), groups(current)),
    overlap(cuts(s), cuts(current)),
    overlap(tags(s), tags(current)),
    -Math.abs((s.price || 0) - (current.price || 0)),
    categoriesOf(s).filter((c) => liked.includes(c)).length,
    s.savedCount || 0,
  ];
  const ranked = studios
    .filter((s) => s.id !== current.id && s.cover)
    .map((s) => ({ s, score: score(s) }))
    .sort((a, b) => {
      const i = a.score.findIndex((n, k) => n !== b.score[k]);
      return i < 0 ? a.s.id - b.s.id : b.score[i] - a.score[i];
    });
  const ids = new Set<number>();
  const photos = new Set([representativeWork(current)?.src]);
  return ranked
    .map(({ s }) => s)
    .filter((s) => {
      const photo = representativeWork(s).src;
      if (ids.has(s.id) || photos.has(photo)) return false;
      ids.add(s.id);
      photos.add(photo);
      return true;
    })
    .slice(0, limit);
}
