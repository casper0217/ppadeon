import type { ShootingType } from "./shootingTypeData";

export default function ShootingTypeCard({
  type,
  open,
}: {
  type: ShootingType;
  open: () => void;
}) {
  return (
    <li className="shootingType">
      <button
        aria-label={type.title + " 사진 크게 보기"}
        aria-haspopup="dialog"
        data-wide={type.wide}
        onClick={open}
      >
        <img src={type.imageUrl} alt={type.imageAlt} loading="lazy" />
      </button>
      <h3>{type.title}</h3>
      <p>{type.description}</p>
    </li>
  );
}
