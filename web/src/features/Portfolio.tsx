import { useEffect, useState } from "react";
import { ArrowRight, ImagePlus, MapPin, X } from "lucide-react";
import { Field, won } from "../components/fields";

type Item = { path?: string; file?: File };
function Preview({ item }: { item: Item }) {
  const [url, setUrl] = useState(item.path);
  useEffect(() => {
    if (!item.file) {
      setUrl(item.path);
      return;
    }
    const local = URL.createObjectURL(item.file);
    setUrl(local);
    return () => URL.revokeObjectURL(local);
  }, [item]);
  return <img src={url} alt="포트폴리오 사진" />;
}
export function Profile({ u, cats, save, run }) {
  const [photos, update] = useState<Item[]>(() =>
    [u.cover, ...(u.gallery || [])].filter(Boolean).map((path) => ({ path })),
  );
  const [error, message] = useState("");
  return (
    <section className="portfolio">
      <h2>포트폴리오 관리</h2>
      <p>
        브랜드에 공개할 작업을 등록하세요. 첫 사진이 검색 결과에 표시됩니다.
      </p>
      <form
        onSubmit={(e) => {
          e.preventDefault();
          if (!photos.length) return message("대표 사진을 등록하세요.");
          const values = Object.fromEntries(new FormData(e.currentTarget));
          run(() => save(values, photos));
        }}
      >
        <div className="panel">
          <h3>스튜디오 정보</h3>
          <label>
            촬영 분야
            <select name="category" defaultValue={u.category}>
              {cats.slice(1).map((c) => (
                <option key={c}>{c}</option>
              ))}
            </select>
          </label>
          <Field
            label="활동 지역"
            name="city"
            placeholder="예) 서울 성동구"
            maxLength={40}
            value={u.city}
          />
          <Field
            label="시작 가격 (원)"
            name="price"
            type="number"
            max={999999999}
            value={u.price}
          />
          <Field
            label="스튜디오 소개"
            type="area"
            name="bio"
            maxLength={500}
            placeholder="촬영 방식과 장점, 포함된 서비스 등을 소개하세요."
            value={u.bio}
          />
          <button className="primary">저장하고 공개하기</button>
        </div>
        <div className="panel">
          <div className="between">
            <h3>작업 사진</h3>
            <b>{photos.length} / 6</b>
          </div>
          <p>
            공개 권한이 있는 JPG·PNG 파일만 선택하세요. 파일당 최대 12MB입니다.
          </p>
          <div className="galleryEdit">
            {photos.map((item, i) => (
              <div key={i}>
                <Preview item={item} />
                <button
                  className="remove"
                  type="button"
                  aria-label={"사진 " + (i + 1) + " 제외"}
                  onClick={() => update(photos.filter((_, n) => n !== i))}
                >
                  <X size={16} />
                </button>
                {i === 0 ? (
                  <em>대표 사진</em>
                ) : (
                  <button
                    type="button"
                    className="setcover"
                    onClick={() =>
                      update([item, ...photos.filter((_, n) => n !== i)])
                    }
                  >
                    대표로 설정
                  </button>
                )}
              </div>
            ))}
            {photos.length < 6 && (
              <label>
                <ImagePlus />
                사진 추가
                <input
                  type="file"
                  accept="image/jpeg,image/png"
                  multiple
                  onChange={(e) => {
                    const more = Array.from(e.target.files || []);
                    e.target.value = "";
                    if (more.length + photos.length > 6)
                      return message("사진은 최대 6장까지 등록할 수 있습니다.");
                    if (
                      more.some(
                        (f) =>
                          f.size > 12000000 ||
                          !["image/jpeg", "image/png"].includes(f.type),
                      )
                    )
                      return message("JPG·PNG 형식과 용량을 확인하세요.");
                    update([...photos, ...more.map((file) => ({ file }))]);
                    message("");
                  }}
                />
              </label>
            )}
          </div>
          {error && (
            <p role="alert" className="warn">
              {error}
            </p>
          )}
        </div>
      </form>
    </section>
  );
}

export function StudioDetail({ studio, request, view }) {
  const [current, pick] = useState(0);
  const images = [studio.cover, ...(studio.gallery || [])];
  return (
    <>
      <h2>{studio.name}</h2>
      <button className="detailCover" onClick={() => view(images[current])}>
        <img
          className="cover"
          src={images[current]}
          alt={studio.name + " 대표 작업"}
        />
      </button>
      {images.length > 1 && (
        <div className="thumbs">
          {images.map((src, i) => (
            <button
              key={src}
              aria-label={"작업 사진 " + (i + 1)}
              aria-pressed={i === current}
              onClick={() => pick(i)}
            >
              <img src={src} alt="" />
            </button>
          ))}
        </div>
      )}
      <p className="row">
        <MapPin size={16} />
        {studio.city} · {studio.category}
      </p>
      <p>
        {studio.bio || studio.category + " 제품의 특징을 살리는 스튜디오 촬영"}
      </p>
      <div className="between">
        <h3>{won(studio.price)}~</h3>
        <button className="primary" onClick={() => request(studio)}>
          촬영 의뢰하기 <ArrowRight size={15} />
        </button>
      </div>
    </>
  );
}
