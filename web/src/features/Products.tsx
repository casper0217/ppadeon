import { won } from "../components/fields";
import { kindsFor, worksFor } from "../components/studio";

/** 스튜디오가 찍을 수 있는 컷 상품. 누르면 상품별 촬영 의뢰 페이지로 간다. */
export default function Products({ studio, except = "", open }) {
  const products = (studio.services || []).filter(
    (r) => r.specialty !== except && worksFor(studio, r.specialty).length,
  );
  if (!products.length)
    return (
      <p className="empty">
        {except
          ? "이 스튜디오의 다른 상품이 없습니다."
          : "아직 공개된 상품이 없습니다. 필요한 컷은 문의로 남겨 주세요."}
      </p>
    );
  return (
    <ul className="products">
      {products.map((product) => (
        <li key={product.specialty}>
          <button onClick={() => open(product.specialty)}>
            <img
              src={worksFor(studio, product.specialty)[0].src}
              alt={product.specialty + " 예시"}
            />
            <span>{studio.name}</span>
            <b>{product.specialty}</b>
            <strong>
              {product.unit}당 {won(product.price)}
            </strong>
            <span>1 SKU · 최대 {product.maxCuts || 5}컷</span>
            <span>{kindsFor(studio, product.specialty).join(" · ")}</span>
            <span className="tags">
              {(product.tags || []).map((tag) => (
                <i key={tag}>#{tag}</i>
              ))}
            </span>
          </button>
        </li>
      ))}
    </ul>
  );
}
