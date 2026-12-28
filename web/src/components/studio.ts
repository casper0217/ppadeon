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
};
export const categoriesOf = (s: StudioProfile): string[] =>
  s.categories || (s.category ? [s.category] : []);

export const worksOf = (s: StudioProfile) =>
  [s.cover, ...(s.gallery || [])].map((src, i) => ({
    src,
    category: s.workCategories?.[i] || categoriesOf(s)[0] || "",
    shot: s.workShots?.[i] || "작업 사진",
  }));

export type Work<T extends StudioProfile = StudioProfile> = {
  src: string;
  category: string;
  shot: string;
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
