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
  price?: number | null;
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

/** 촬영하는 의류가 많이 겹치고 가격대가 비슷한 스튜디오를 고른다. */
export function similarStudios<T extends StudioProfile>(
  studios: T[],
  current: T,
  limit = 3,
): T[] {
  const mine = categoriesOf(current);
  const shared = (s: T) =>
    categoriesOf(s).filter((c) => mine.includes(c)).length;
  const gap = (s: T) => Math.abs((s.price || 0) - (current.price || 0));
  return studios
    .filter((s) => s.id !== current.id && shared(s) > 0)
    .sort((a, b) => shared(b) - shared(a) || gap(a) - gap(b))
    .slice(0, limit);
}
