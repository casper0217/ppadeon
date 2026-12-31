export type ShootingType = {
  id: string;
  /** backend/images.json의 cut_type과 같은 값 */
  cutType: string;
  title: string;
  description: string;
  imageId: string;
  imageUrl: string;
  imageAlt: string;
  displayOrder: number;
  /** 확대 화면에서 나란히 견줄, 같은 상품을 찍은 항목의 id */
  pairWith?: string;
  /** 가로로 긴 원본이라 자르지 않고 전체를 보여 준다. */
  wide?: boolean;
};

/**
 * 이용 가이드의 촬영 용어. 안내용 자료라 스튜디오 상품, 가격, 검색 분류에는 쓰지 않는다.
 * 사진은 backend/images.json에서 컷 종류가 확인된 것만 쓴다.
 */
export const shootingTypes: ShootingType[] = [
  {
    id: "product-only",
    cutType: "product_only",
    title: "제품 단독컷",
    description: "제품 하나를 중심으로 촬영해 형태와 디자인을 보여 주는 사진",
    imageId: "A03_1",
    imageUrl: "/photos/samples/A03_01_main.webp",
    imageAlt: "파란 배경 앞에 정면으로 세운 아이보리 캔버스 토트백",
    displayOrder: 1,
  },
  {
    id: "flat-lay",
    cutType: "flat_lay",
    title: "바닥컷",
    description: "제품을 평평하게 펼쳐 바로 위에서 찍은 사진",
    imageId: "W03_1",
    imageUrl: "/photos/samples/W03_01_main.webp",
    imageAlt: "마루에 펼친 세이지색 라운드 니트",
    displayOrder: 2,
  },
  {
    id: "hanger",
    cutType: "hanger",
    title: "옷걸이컷",
    description: "옷걸이에 걸어 어깨선과 전체 실루엣을 보여 주는 사진",
    imageId: "O01_1",
    imageUrl: "/photos/samples/O01_01_main.webp",
    imageAlt: "철사 옷걸이에 건 올리브색 항공 점퍼",
    displayOrder: 3,
  },
  {
    id: "mannequin",
    cutType: "mannequin",
    title: "마네킹컷",
    description: "마네킹에 의류를 입혀 착용 시의 핏과 형태를 보여 주는 사진",
    imageId: "W04_MN_001",
    imageUrl: "/photos/samples/W04_MN_001.webp",
    imageAlt: "목과 손이 보이는 흰 마네킹에 입힌 카멜색 울 블레이저",
    displayOrder: 4,
    pairWith: "ghost",
  },
  {
    id: "ghost",
    cutType: "ghost",
    title: "고스트컷",
    description: "마네킹을 촬영 후 지워 의류의 입체적인 형태만 남긴 사진",
    imageId: "W04_GH_001",
    imageUrl: "/photos/samples/W04_GH_001.webp",
    imageAlt: "마네킹 없이 입은 모양만 남은 카멜색 울 블레이저",
    displayOrder: 5,
    pairWith: "mannequin",
  },
  {
    id: "model",
    cutType: "model",
    title: "모델컷",
    description: "모델이 제품을 직접 착용해 실제 핏과 스타일을 보여 주는 사진",
    imageId: "W06_MD_001",
    imageUrl: "/photos/samples/W06_MD_001.webp",
    imageAlt: "네이비 셔츠 원피스를 입고 걷는 모델",
    displayOrder: 6,
  },
  {
    id: "detail",
    cutType: "detail",
    title: "디테일컷",
    description: "소재의 질감이나 봉제, 마감이 보이도록 가까이 찍은 사진",
    imageId: "W05_3",
    imageUrl: "/photos/samples/W05_03_detail.webp",
    imageAlt: "아이보리 케이블 카디건의 꽈배기 짜임과 단추",
    displayOrder: 7,
  },
  {
    id: "styled",
    cutType: "styled",
    title: "연출컷",
    description: "소품이나 배경을 활용해 제품의 분위기를 살린 사진",
    imageId: "M06_4",
    imageUrl: "/photos/samples/M06_04_styled.webp",
    imageAlt: "나무 스툴에 걸친 올리브색 카고 팬츠",
    displayOrder: 8,
  },
  {
    id: "campaign",
    cutType: "campaign",
    title: "기획전컷",
    description: "브랜드의 콘셉트를 담아 광고나 프로모션에 활용하는 사진",
    imageId: "K04_5",
    imageUrl: "/photos/samples/K04_05_campaign.webp",
    imageAlt: "하늘색 타일 벽 오른쪽에 걸고 왼쪽을 비운 노란 레인코트",
    displayOrder: 9,
    wide: true,
  },
].sort((a, b) => a.displayOrder - b.displayOrder);
