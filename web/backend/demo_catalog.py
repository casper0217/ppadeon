"""시연 모드(PPA_DEMO=1) 전용 가상 스튜디오. 실제 업체와 요금이 아니다."""

CATEGORIES = (
    "상의",
    "아우터",
    "팬츠",
    "스커트",
    "원피스",
    "투피스/세트",
    "트레이닝",
    "이너웨어/잠옷",
    "신발",
    "가방",
)
SLUGS = dict(
    zip(
        CATEGORIES,
        "top outer pants skirt dress set training inner shoes bag".split(),
        strict=True,
    )
)
# id, 활동명, 지역, 촬영하는 의류(1~3종), 시작 단가
STUDIOS = (
    (1, "스튜디오 온도", "서울 성동구", "원피스 투피스/세트 스커트", 15000),
    (2, "포커스 랩", "서울 마포구", "아우터 상의", 18000),
    (3, "코지 노트", "서울 용산구", "이너웨어/잠옷 트레이닝", 12000),
    (4, "오브제 서울", "서울 강남구", "가방 신발", 20000),
    (5, "데일리 무드", "서울 성동구", "신발 트레이닝 상의", 22000),
    (6, "루아 스튜디오", "경기 성남시", "가방 원피스", 18000),
    (7, "포인트 스냅", "서울 서초구", "신발", 13000),
    (8, "소프트 랩", "서울 강서구", "이너웨어/잠옷", 16000),
    (133, "룩앤핏 스튜디오", "서울 중구", "상의 팬츠 아우터", 14000),
    (134, "프레임 서울", "서울 종로구", "상의 스커트", 17000),
    (135, "스튜디오 결", "서울 서대문구", "원피스", 25000),
    (136, "어반 셔터", "서울 영등포구", "아우터 팬츠 신발", 19000),
    (137, "모먼트 하우스", "서울 송파구", "원피스 스커트 투피스/세트", 23000),
    (138, "무브 스튜디오", "인천 연수구", "트레이닝 신발", 15000),
    (107, "코튼 룸", "서울 은평구", "상의 이너웨어/잠옷", 11000),
    (108, "백앤슈 스튜디오", "서울 금천구", "가방 신발", 16000),
    (109, "스튜디오 린넨", "경기 고양시", "상의 팬츠 투피스/세트", 14000),
    (110, "클로젯 필름", "서울 광진구", "아우터 원피스", 21000),
    (111, "화이트 월", "서울 동대문구", "상의 팬츠 스커트", 9000),
    (112, "액티브 랩", "경기 하남시", "트레이닝", 17000),
    (113, "스튜디오 모어", "서울 강남구", "투피스/세트 원피스", 28000),
    (114, "레더 앤 라이트", "서울 성동구", "가방 아우터", 24000),
    (115, "슬립웰 스튜디오", "경기 부천시", "이너웨어/잠옷", 13000),
    (116, "데님 하우스", "서울 마포구", "팬츠 스커트", 15000),
    (117, "컷앤컬러", "부산 해운대구", "상의 아우터 투피스/세트", 16000),
    (118, "스튜디오 여백", "서울 종로구", "원피스 가방", 22000),
    (119, "러닝 프레임", "경기 수원시", "트레이닝 신발 팬츠", 14000),
    (120, "하루 필름", "대구 중구", "스커트 투피스/세트", 12000),
    (121, "빈티지 셔터", "서울 용산구", "아우터 팬츠 가방", 18000),
    (122, "스튜디오 봄", "대전 유성구", "원피스 스커트 이너웨어/잠옷", 13000),
    (123, "핏 포커스", "서울 구로구", "팬츠 트레이닝", 10000),
    (124, "노르 스튜디오", "경기 파주시", "아우터 투피스/세트", 26000),
    (125, "홈웨어 랩", "서울 노원구", "이너웨어/잠옷 상의", 11000),
    (126, "스텝 스튜디오", "부산 부산진구", "신발", 14000),
    (127, "토트 필름", "서울 강동구", "가방", 15000),
    (128, "셋업 하우스", "서울 중구", "투피스/세트 팬츠", 20000),
    (129, "라이트 룸 서울", "서울 양천구", "스커트 원피스 가방", 17000),
    (130, "스튜디오 플레인", "광주 서구", "상의 트레이닝", 10000),
    (131, "윈터 앤 코", "경기 용인시", "아우터 이너웨어/잠옷", 19000),
    (132, "리듬 스튜디오", "서울 관악구", "트레이닝 스커트 이너웨어/잠옷", 16000),
)
EXTRA_SPECIALTIES = ("고스트컷", "마네킨컷", "VMD연출컷")
# 기존 공개 사진 중 의류·신발에 맞는 것
REAL_PHOTOS = {(2, "아우터"): 11, (4, "신발"): 14, (5, "신발"): 5}
# 사람이 입지 않은 예시 사진. 신발과 가방은 모두 제품컷이다.
PRODUCT_SHOTS = {
    *(f"top-{n}" for n in (0, 1, 4, 5, 6, 7, 8)),
    "pants-2",
    "pants-6",
    "training-6",
}
BIOS = (
    "{c} 촬영을 주로 합니다. 소재와 색감이 실제 제품과 가깝게 보이도록 조명을 맞춥니다.",
    "{c}의 핏과 디테일이 잘 보이는 상세 페이지용 컷을 촬영합니다.",
    "{c} 신상품 촬영을 빠르게 진행합니다. 샘플 컷으로 구도를 먼저 확인합니다.",
    "{c} 룩북과 단품 컷을 함께 촬영합니다. 브랜드 분위기에 맞춰 배경을 제안합니다.",
)


STUDIO_IDS = frozenset(row[0] for row in STUDIOS)


def sample_photos():
    """(id, 의류) → 사진 경로. 같은 의류 안에서 스튜디오마다 다른 사진을 쓴다."""
    paths, used = {}, dict.fromkeys(CATEGORIES, 0)
    for uid, _, _, items, _ in STUDIOS:
        for category in items.split():
            real = REAL_PHOTOS.get((uid, category))
            if real:
                paths[uid, category] = f"/photos/{real}.webp"
                continue
            paths[uid, category] = (
                f"/photos/samples/{SLUGS[category]}-{used[category]}.webp"
            )
            used[category] += 1
    return paths


def shot_type(path, category):
    name = path.rsplit("/", 1)[-1].removesuffix(".webp")
    if category in ("신발", "가방") or name in PRODUCT_SHOTS:
        return "제품컷"
    return "모델컷"


def profiles():
    """(id, 활동명, 프로필) 목록을 만든다."""
    paths = sample_photos()
    for i, (uid, name, city, items, price) in enumerate(STUDIOS):
        categories = items.split()
        photos = [paths[uid, c] for c in categories]
        shots = [shot_type(p, c) for p, c in zip(photos, categories, strict=True)]
        extra = "모델컷" if "모델컷" in shots else EXTRA_SPECIALTIES[i % 3]
        yield (
            uid,
            name,
            dict(
                category=categories[0],
                categories=categories,
                city=city,
                cover=photos[0],
                gallery=photos[1:],
                workCategories=categories,
                workShots=shots,
                price=price,
                services=[
                    dict(specialty="의류누끼컷", unit="컷", price=price),
                    dict(
                        specialty=extra,
                        unit="컷",
                        price=price + 10000 + i % 3 * 5000,
                    ),
                ],
                bio=BIOS[i % 4].format(c=", ".join(categories)),
            ),
        )
