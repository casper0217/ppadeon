import "../styles/hashtags.css";

/** 원하는 해시태그를 골라 스튜디오를 추천받는 버튼 */
export default function HashtagPicker({
  tags,
  picked,
  pick,
}: {
  tags: string[];
  picked: string[];
  pick: (tags: string[]) => void;
}) {
  if (!tags.length) return null;
  return (
    <div className="hashtags" role="group" aria-label="원하는 해시태그">
      {tags.map((tag) => {
        const on = picked.includes(tag);
        return (
          <button
            key={tag}
            aria-pressed={on}
            onClick={() =>
              pick(on ? picked.filter((t) => t !== tag) : [...picked, tag])
            }
          >
            #{tag}
          </button>
        );
      })}
    </div>
  );
}
