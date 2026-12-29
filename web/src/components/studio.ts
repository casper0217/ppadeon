// 스튜디오의 의류 종류와 작업 사진. 이전 프로필에는 category 하나만 있다.
export type StudioProfile = {
  id: number;
  name: string;
  cover: string;
  gallery?: string[];
  category?: string;
  categories?: string[];
  workCategories?: string[];
  workShots?: string[];
  /** 사진 설명. 없으면 컷 상품 이름을 보여 준다. */
  workNotes?: string[];
  portfolioCode?: string;
  price?: number;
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

const ACCESSORY = "잡화(ACC)";
/** 컷 상품으로 찍을 수 있는 분류. 잡화 누끼컷은 잡화만, 나머지는 의류만 찍는다. */
export function kindsFor(studio: StudioProfile, product: string) {
  const kinds = categoriesOf(studio).filter(
    (c) => c.startsWith(ACCESSORY) === (product === "잡화 누끼컷"),
  );
  return kinds.length ? kinds : categoriesOf(studio);
}

export const worksOf = (s: StudioProfile) =>
  [s.cover, ...(s.gallery || [])].map((src, i) => ({
    src,
    category: s.workCategories?.[i] || categoriesOf(s)[0] || "",
    shot: s.workShots?.[i] || "작업 사진",
    note: s.workNotes?.[i] || s.workShots?.[i] || "작업 사진",
  }));

/** 그 상품으로 찍은 사진만 고른다. */
export const worksFor = (studio: StudioProfile, product: string) =>
  worksOf(studio).filter((w) => w.shot === product);

/** 상품에 연결된 첫 번째 예시 사진 */
export const pictureOf = (studio: StudioProfile, product: string) => {
  const works = worksOf(studio);
  return (works.find((w) => w.shot === product) || works[0]).src;
};

export type Work<T extends StudioProfile = StudioProfile> = {
  src: string;
  category: string;
  shot: string;
  note: string;
  studio: T;
  index: number;
};

/** 분야를 돌아가며 한 장씩 고른다. 아직 적게 나온 스튜디오를 먼저 보여 준다. */
export function mixedWorks<T extends StudioProfile>(
  studios: T[],
  cats: string[],
): Work<T>[] {
  const groups = cats.map((category) =>
    studios.flatMap((studio) =>
      worksOf(studio)
        .map((work, index) => ({ ...work, studio, index }))
        .filter((work) => work.category === category),
    ),
  );
  const used = new Map<number, number>();
  const count = (w: Work<T>) => used.get(w.studio.id) || 0;
  const result: Work<T>[] = [];
  while (groups.some((g) => g.length))
    for (const group of groups) {
      if (!group.length) continue;
      const least = Math.min(...group.map(count));
      const [work] = group.splice(
        group.findIndex((w) => count(w) === least),
        1,
      );
      used.set(work.studio.id, least + 1);
      result.push(work);
    }
  return result;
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
