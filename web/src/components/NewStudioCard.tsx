import { Tag } from "lucide-react";
import StudioBookmark from "./StudioBookmark";
import StudioImagePair from "./StudioImagePair";
import type { StudioProfile } from "./studio";

export type NewStudio = StudioProfile & {
  bio: string;
  newStudioOrder: number;
  newStudioPhotos: string[];
};

export default function NewStudioCard({
  studio,
  saved,
  eager,
  open,
  bookmark,
}: {
  studio: NewStudio;
  saved: boolean;
  /** 곧 보일 카드라 사진을 미리 불러온다. */
  eager: boolean;
  open: () => void;
  bookmark?: () => void;
}) {
  return (
    <li className="newStudioCard">
      <button className="newStudioLink" onClick={open}>
        <StudioImagePair
          studio={studio}
          photos={studio.newStudioPhotos}
          eager={eager}
        />
        <span className="newStudioName">
          <strong>{studio.name}</strong>
          <span className="productCount">
            <Tag size={14} />
            상품 <b>{studio.services?.length || 0}</b>
          </span>
        </span>
        <span className="newStudioBio">{studio.bio}</span>
      </button>
      {bookmark && (
        <StudioBookmark name={studio.name} saved={saved} toggle={bookmark} />
      )}
    </li>
  );
}
