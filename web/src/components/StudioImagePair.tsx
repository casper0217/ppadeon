import CameraViewfinder from "./CameraViewfinder";
import { worksOf, type StudioProfile } from "./studio";

/** 한 스튜디오의 사진 두 장. 초점 효과는 마우스를 올린 사진에만 나타난다. */
export default function StudioImagePair({
  studio,
  photos,
  eager,
}: {
  studio: StudioProfile;
  photos: string[];
  eager: boolean;
}) {
  const works = worksOf(studio);
  return (
    <span className="studioPair">
      {photos.map((src) => {
        const work = works.find((w) => w.src === src);
        return (
          <span className="focusPhoto" key={src}>
            <img
              src={src}
              alt={[studio.name, work?.note, work?.cut]
                .filter(Boolean)
                .join(" ")}
              loading={eager ? "eager" : "lazy"}
            />
            <CameraViewfinder />
          </span>
        );
      })}
    </span>
  );
}
