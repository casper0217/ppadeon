"""시연 모드(PPA_DEMO=1) 전용 가상 스튜디오. 실제 업체와 요금이 아니다."""

from collections import Counter
from itertools import zip_longest

GROUPS = ("의류", "잡화(ACC)", "이너웨어", "아웃도어")
GENDERS = ("MEN", "WOMEN")
CATEGORIES = tuple(f"{group} {gender}" for group in GROUPS for gender in GENDERS)
# 이전 프로필과 체험관 데이터(data/studios/preview.json)에서 쓰는 세부 의류
CLOTHING = tuple(
    "상의 아우터 팬츠 스커트 원피스 투피스/세트 트레이닝 이너웨어/잠옷 신발 가방".split()
)
ACCESSORY = "잡화 누끼컷"
# 컷 상품과 컷당 가격
PRICES = {"의류 누끼컷": 8000, ACCESSORY: 8000, "고스트컷": 10000, "마네킨컷": 10000}
DEMO_VERSION = 8  # 예시 내용을 바꾸면 올린다
MAX_PHOTOS = 12
# 아래 표에서 쓰는 줄임말
_C = dict(zip("cM cW aM aW iM iW oM oW".split(), CATEGORIES, strict=True))
_P = dict(zip("NAGM", PRICES, strict=True))
# id, 활동명, 지역, 촬영 분류, 컷 상품, 소개
STUDIOS = (
    (
        1,
        "스튜디오 온도",
        "서울 성동구",
        "cW",
        "NGM",
        "따뜻한 색감의 조명으로 여성복의 부드러운 질감을 담습니다. 상세 페이지에 바로 쓸 수 있는 단품 컷을 꾸준히 작업합니다.",
    ),
    (
        2,
        "포커스 랩",
        "서울 마포구",
        "cM",
        "NG",
        "남성복 정장과 아우터를 전문으로 촬영합니다. 어깨선과 라펠이 흐트러지지 않도록 형태를 먼저 잡습니다.",
    ),
    (
        3,
        "코지 노트",
        "서울 용산구",
        "iW iM",
        "NG",
        "잠옷과 홈웨어만 촬영하는 작은 스튜디오입니다. 포근한 원단의 두께와 촉감이 사진에서도 느껴지게 합니다.",
    ),
    (
        4,
        "오브제 서울",
        "서울 강남구",
        "aW aM",
        "A",
        "가방과 신발 같은 잡화를 전문으로 다룹니다. 가죽의 결과 금속 장식의 광택을 과하지 않게 살립니다.",
    ),
    (
        5,
        "데일리 무드",
        "서울 성동구",
        "oM oW aM",
        "NAG",
        "활동적인 브랜드와 주로 일합니다. 기능성 의류와 신발을 같은 배경에서 찍어 통일된 상품 목록을 만듭니다.",
    ),
    (
        6,
        "루아 스튜디오",
        "경기 성남시",
        "aW cW",
        "NAGM",
        "여성복과 가방을 함께 맡길 수 있습니다. 한 시즌 상품을 같은 조명으로 찍어 룩북처럼 이어지게 구성합니다.",
    ),
    (
        7,
        "포인트 스냅",
        "서울 서초구",
        "aM aW",
        "A",
        "신발과 가방의 정면, 측면, 바닥까지 정해진 각도로 촬영합니다. 상품이 많아도 구도가 흔들리지 않습니다.",
    ),
    (
        8,
        "소프트 랩",
        "서울 강서구",
        "iW iM",
        "N",
        "실크, 모달, 면처럼 얇고 부드러운 원단을 잘 찍습니다. 은은한 빛으로 주름과 비침을 줄입니다.",
    ),
    (
        133,
        "룩앤핏 스튜디오",
        "서울 중구",
        "cM cW",
        "NG",
        "남녀 의류의 핏을 한눈에 비교할 수 있게 촬영합니다. 사이즈와 색상이 다양한 브랜드에 잘 맞습니다.",
    ),
    (
        134,
        "프레임 서울",
        "서울 종로구",
        "cM iM",
        "NG",
        "군더더기 없는 화면 구성을 좋아합니다. 남성 기본 의류와 라운지웨어를 담백하게 보여 줍니다.",
    ),
    (
        135,
        "스튜디오 결",
        "서울 서대문구",
        "cW",
        "NGM",
        "레이스와 니트처럼 결이 중요한 옷을 섬세하게 담습니다. 원단 근접 컷을 함께 제공합니다.",
    ),
    (
        136,
        "어반 셔터",
        "서울 영등포구",
        "cM oM",
        "NG",
        "도시적인 남성복과 스포츠웨어를 촬영합니다. 대비가 또렷한 조명으로 옷의 윤곽을 강조합니다.",
    ),
    (
        137,
        "모먼트 하우스",
        "서울 송파구",
        "cW",
        "NM",
        "마네킨에 입혀 자연스러운 실루엣을 보여 줍니다. 원피스와 스커트의 퍼짐을 살리는 컷이 강점입니다.",
    ),
    (
        138,
        "무브 스튜디오",
        "인천 연수구",
        "oM oW",
        "NG",
        "트레이닝복과 레깅스 전문입니다. 신축성 있는 원단이 늘어나 보이지 않게 균형을 맞춥니다.",
    ),
    (
        107,
        "코튼 룸",
        "서울 은평구",
        "cM iM",
        "NG",
        "면 티셔츠와 잠옷처럼 매일 입는 옷을 촬영합니다. 색이 실제와 다르게 보이지 않도록 꼼꼼히 맞춥니다.",
    ),
    (
        108,
        "백앤슈 스튜디오",
        "서울 금천구",
        "aW aM",
        "A",
        "이름처럼 가방과 신발만 찍습니다. 반사가 심한 소재도 배경 정리까지 깔끔하게 마무리합니다.",
    ),
    (
        109,
        "스튜디오 린넨",
        "경기 고양시",
        "cW cM",
        "NG",
        "자연스러운 색감과 여백을 살린 촬영을 합니다. 린넨과 면 소재 브랜드의 의뢰가 많습니다.",
    ),
    (
        110,
        "클로젯 필름",
        "서울 광진구",
        "cM cW",
        "NGM",
        "누끼컷부터 마네킨컷까지 한곳에서 진행합니다. 상품별로 어울리는 컷을 먼저 제안해 드립니다.",
    ),
    (
        111,
        "화이트 월",
        "서울 동대문구",
        "cM cW",
        "N",
        "흰 배경 누끼컷에 집중합니다. 쇼핑몰 규격에 맞춘 파일을 빠르고 일정하게 납품합니다.",
    ),
    (
        112,
        "액티브 랩",
        "경기 하남시",
        "oW oM",
        "NG",
        "아웃도어와 피트니스 의류를 촬영합니다. 봉제선과 기능성 디테일을 확대 컷으로 보여 줍니다.",
    ),
    (
        113,
        "스튜디오 모어",
        "서울 강남구",
        "cW aW",
        "NAGM",
        "여성복과 잡화를 위한 올인원 스튜디오입니다. 네 가지 컷을 조합해 상세 페이지 한 벌을 완성합니다.",
    ),
    (
        114,
        "레더 앤 라이트",
        "서울 성동구",
        "aM cM",
        "NAG",
        "가죽 잡화와 남성 아우터를 주로 다룹니다. 깊이 있는 조명으로 소재의 무게감을 표현합니다.",
    ),
    (
        115,
        "슬립웰 스튜디오",
        "경기 부천시",
        "iW iM",
        "NG",
        "상·하의 세트 잠옷을 보기 좋게 구성합니다. 커플 상품도 같은 구도로 나란히 촬영합니다.",
    ),
    (
        116,
        "데님 하우스",
        "서울 마포구",
        "cW oW",
        "NG",
        "데님과 활동복의 워싱, 스티치를 선명하게 담습니다. 색이 비슷한 상품도 차이가 드러납니다.",
    ),
    (
        117,
        "컷앤컬러",
        "부산 해운대구",
        "cM iM",
        "NG",
        "정확한 색 재현이 강점입니다. 같은 디자인의 여러 색상을 한 번에 맡기기 좋습니다.",
    ),
    (
        118,
        "스튜디오 여백",
        "서울 종로구",
        "cW aW",
        "NAM",
        "여백이 있는 차분한 화면을 만듭니다. 상품이 돋보이도록 소품과 배경을 최소한으로 씁니다.",
    ),
    (
        119,
        "러닝 프레임",
        "경기 수원시",
        "oM aM",
        "NA",
        "러닝화와 트레이닝복을 함께 촬영합니다. 스포츠 브랜드의 시즌 상품을 정해진 일정에 맞춥니다.",
    ),
    (
        120,
        "하루 필름",
        "대구 중구",
        "cW iW",
        "NGM",
        "여성복과 잠옷을 편안한 분위기로 담습니다. 처음 촬영을 맡기는 브랜드도 쉽게 진행할 수 있습니다.",
    ),
    (
        121,
        "빈티지 셔터",
        "서울 용산구",
        "cM aM",
        "NAG",
        "클래식한 남성복과 구두, 가방을 촬영합니다. 오래된 소재의 질감과 깊은 색을 살립니다.",
    ),
    (
        122,
        "스튜디오 봄",
        "대전 유성구",
        "cW iW",
        "NGM",
        "밝고 맑은 색감의 촬영을 합니다. 봄·여름 원피스와 홈웨어 브랜드가 자주 찾습니다.",
    ),
    (
        123,
        "핏 포커스",
        "서울 구로구",
        "oW cW",
        "NG",
        "레깅스와 팬츠처럼 핏이 중요한 옷을 다룹니다. 허리선과 밑단을 수평으로 맞춰 정돈된 컷을 만듭니다.",
    ),
    (
        124,
        "노르 스튜디오",
        "경기 파주시",
        "cM oM",
        "NG",
        "겨울 아우터와 아웃도어를 넓은 공간에서 촬영합니다. 부피가 큰 옷도 형태를 살려 보여 줍니다.",
    ),
    (
        125,
        "홈웨어 랩",
        "서울 노원구",
        "iW iM",
        "NG",
        "집에서 입는 옷의 편안함을 전합니다. 세탁 전후 구김까지 관리해 깨끗한 상태로 촬영합니다.",
    ),
    (
        126,
        "스텝 스튜디오",
        "부산 부산진구",
        "aW aM",
        "A",
        "신발 전문 촬영 스튜디오입니다. 켤레 컷, 단독 컷, 밑창 컷을 정해진 순서로 빠짐없이 찍습니다.",
    ),
    (
        127,
        "토트 필름",
        "서울 강동구",
        "aW",
        "A",
        "여성 가방을 전문으로 촬영합니다. 속을 채워 형태를 잡고 손잡이와 잠금장치까지 자세히 보여 줍니다.",
    ),
    (
        128,
        "셋업 하우스",
        "서울 중구",
        "cM oW",
        "NG",
        "셋업과 활동복을 상·하의가 어울리게 구성합니다. 세트 컷과 단품 컷의 색을 똑같이 맞춥니다.",
    ),
    (
        129,
        "라이트 룸 서울",
        "서울 양천구",
        "aW iW",
        "NA",
        "부드러운 빛으로 여성 잡화와 잠옷을 촬영합니다. 선물용 상품처럼 정돈된 느낌을 냅니다.",
    ),
    (
        130,
        "스튜디오 플레인",
        "광주 서구",
        "oM oW",
        "N",
        "기본에 충실한 누끼컷을 합리적으로 제공합니다. 후드와 조거 팬츠처럼 수량이 많은 상품에 알맞습니다.",
    ),
    (
        131,
        "윈터 앤 코",
        "경기 용인시",
        "iM oM",
        "NG",
        "두툼한 후드와 남성 홈웨어를 촬영합니다. 묵직한 원단의 두께가 드러나도록 측면 조명을 씁니다.",
    ),
    (
        132,
        "리듬 스튜디오",
        "서울 관악구",
        "oW iW",
        "NG",
        "요가복과 라운지웨어를 산뜻하게 담습니다. 색상별 상품을 리듬감 있게 이어 보여 줍니다.",
    ),
)
# public/photos/samples의 예시 상품. 정면(<이름>)과 디테일(-a, -b)로 이루어진다.
ITEMS = {
    "의류 MEN": (
        "outer-0 top-1 outer-1 set-0 top-4 outer-3 top-2 outer-5 set-5 "
        "outer-7 top-6 outer-4 top-7 outer-6 set-3 outer-9 outer-8 top-5"
    ),
    "의류 WOMEN": (
        "dress-0 skirt-0 pants-1 top-3 dress-1 skirt-1 pants-0 set-1 dress-2 "
        "pants-2 skirt-2 top-0 dress-3 pants-3 skirt-3 set-2 dress-4 pants-4 "
        "skirt-4 top-8 dress-5 pants-5 skirt-5 set-4 dress-6 pants-6 skirt-6 "
        "top-9 dress-7 pants-7 skirt-7 set-6 dress-8 pants-8 skirt-8 set-7 "
        "dress-9 dress-10 top-10"
    ),
    "잡화(ACC) MEN": "shoes-5 bag-1 shoes-8 bag-3 shoes-1 bag-5 shoes-9 bag-8",
    "잡화(ACC) WOMEN": (
        "bag-0 shoes-2 bag-2 shoes-0 bag-4 shoes-3 bag-6 shoes-4 bag-7 shoes-7"
    ),
    "이너웨어 MEN": (
        "inner-0 inner-3 inner-10 inner-1 inner-12 inner-13 inner-14 inner-11"
    ),
    "이너웨어 WOMEN": (
        "inner-2 inner-4 inner-6 inner-5 inner-8 inner-7 inner-9 inner-15"
    ),
    "아웃도어 MEN": (
        "training-2 training-8 training-9 training-1 training-4 outer-2 "
        "training-13 training-6"
    ),
    "아웃도어 WOMEN": (
        "training-0 training-3 training-7 training-11 training-14 training-12 "
        "training-5 training-10"
    ),
}
MANNEQUINS = 9
# 옷걸이나 받침이 보이지 않아 고스트컷 예시로 쓸 수 있는 사진
GHOSTS = {
    *"set-0 set-3 set-5 outer-0 outer-1 outer-3 outer-4 outer-5 outer-6 outer-7".split(),
    *"outer-8 outer-9 outer-2 top-1 top-2 top-4 top-6 top-7 top-9 top-10".split(),
    *"dress-0 dress-1 dress-2 dress-3 dress-4 dress-5 dress-6 dress-7 dress-8".split(),
    *"dress-9 dress-10 set-1 set-2 set-4 set-6 set-7 pants-1 pants-3 pants-6".split(),
    *"pants-7 skirt-2 skirt-5 skirt-8 inner-2 inner-3 inner-5 inner-6 inner-7".split(),
    *"inner-8 inner-9 inner-10 inner-11 inner-15 training-0 training-1".split(),
    *"training-2 training-3 training-4 training-5 training-6 training-7".split(),
    *"training-8 training-9 training-10 training-11 training-12".split(),
    *"training-13 training-14".split(),
}
# 색만 다른 같은 제품. 한 스튜디오에 되도록 하나씩만 쓴다.
VARIANTS = [
    set(names.split())
    for names in (
        "dress-0 dress-9 dress-10",
        "dress-1 dress-7",
        "dress-2 dress-5 dress-8",
        "dress-4 dress-6",
        "set-0 set-3 set-5",
        "set-1 set-4 set-7",
        "outer-0 outer-1 outer-7",
        "outer-4 outer-8",
        "outer-5 outer-6 outer-9",
        "top-0 top-6",
        "top-2 top-9",
        "top-5 top-8",
        "pants-1 pants-6",
        "pants-3 pants-7",
        "skirt-1 skirt-6",
        "skirt-2 skirt-5 skirt-8",
        "skirt-3 skirt-7",
        "inner-0 inner-1 inner-13 inner-14",
        "inner-4 inner-12",
        "inner-2 inner-8 inner-15",
        "inner-5 inner-7 inner-10 inner-11",
        "inner-6 inner-9",
        "outer-2 training-0 training-4 training-7 training-9",
        "training-2 training-6 training-13 training-14",
        "training-3 training-11 training-12",
        "training-1 training-8 training-10",
        "bag-1 bag-7",
    )
]
TAGS = {
    "의류 누끼컷": (
        ("상세페이지필수", "깔끔한배경", "색감보정"),
        ("심플/모던", "컬러별촬영", "빠른납품"),
        ("디테일컷포함", "쇼핑몰규격", "베이직"),
    ),
    ACCESSORY: (
        ("소재질감", "광택표현", "다각도"),
        ("미니멀", "디테일강조", "형태보정"),
        ("신발/가방전문", "깔끔한배경", "색감보정"),
    ),
    "고스트컷": (
        ("입체핏", "착용감", "넥라인표현"),
        ("모델없이핏강조", "자연스러운볼륨", "상세페이지"),
    ),
    "마네킨컷": (
        ("실루엣강조", "착용핏", "룩북느낌"),
        ("전신핏", "페미닌", "길이감표현"),
    ),
}
# 분류별 촬영 방식과 보내기 전 준비
GROUP_NOTES = {
    "의류": (
        "의류는 스팀으로 구김을 편 뒤 좌우 균형을 맞춰 정면으로 찍고, 목둘레와 원단은 근접 컷으로 따로 담습니다.",
        "의류는 접힌 자국이 남지 않게 옷걸이에 걸거나 여유 있는 상자에 담아 주세요.",
    ),
    "잡화(ACC)": (
        "신발과 가방은 속을 채워 형태를 잡고, 금속과 가죽의 반사를 줄여 소재가 그대로 보이게 찍습니다.",
        "잡화는 스트랩, 끈 같은 부속과 형태를 잡는 종이를 함께 보내 주세요.",
    ),
    "이너웨어": (
        "잠옷은 상·하의를 함께 걸어 찍고, 실크와 면처럼 부드러운 원단은 은은한 빛으로 표현합니다.",
        "잠옷은 상·하의 짝을 라벨로 표시해 한 봉투에 담아 주세요.",
    ),
    "아웃도어": (
        "활동복은 신축성 있는 원단이 늘어나 보이지 않게 고정하고, 봉제선과 기능성 디테일을 확대해 보여 줍니다.",
        "아웃도어 상품은 로고 노출 범위와 강조할 기능을 미리 알려 주세요.",
    ),
}
# 컷 수가 많을수록 커지는 할인. min컷 이상이면 percent% 할인한다.
DISCOUNT_PLANS = (
    ((10, 5), (20, 10), (30, 15)),
    ((15, 7), (30, 12)),
    ((5, 3), (10, 8), (20, 12), (30, 18)),
    ((10, 10), (30, 20)),
)
PROCESS_PLANS = (
    (
        "의뢰서와 참고 이미지를 보고 구도, 배경, 컷 수를 정리해 견적을 보냅니다.",
        "제품이 도착하면 수량과 상태를 확인하고 스팀 다림질을 합니다.",
        "대표 제품 한 벌로 샘플 컷을 찍어 조명과 색감을 확인받습니다.",
        "승인된 샘플과 같은 조건으로 본 촬영을 진행합니다.",
        "먼지와 잔주름을 정리하고 실물과 색을 맞춰 보정합니다.",
        "컷별로 검수받고 수정까지 마친 뒤 제품을 돌려보냅니다.",
    ),
    (
        "판매할 쇼핑몰 규격을 확인하고 필요한 컷 목록을 함께 정합니다.",
        "제품을 받아 라벨을 붙이고 다림질과 형태 잡기를 합니다.",
        "샘플 컷 두 가지 구도를 보내 드리면 하나를 고릅니다.",
        "정한 구도로 전체 제품을 찍고 디테일 컷을 추가합니다.",
        "배경 정리와 색 보정을 마친 파일을 올려 드립니다.",
    ),
    (
        "브랜드 분위기를 들은 뒤 배경과 조명 시안을 제안합니다.",
        "제품 입고 후 소재별로 조명을 나눠 준비합니다.",
        "샘플 컷으로 배경과 색감을 먼저 확인받습니다.",
        "누끼컷을 먼저 찍고 고스트컷과 마네킨컷을 이어서 찍습니다.",
        "보정본을 컷별로 올리고 요청한 부분을 수정합니다.",
    ),
)
INCLUDES = (
    "기본 색 보정과 먼지 제거",
    "스팀 다림질",
    "JPG 또는 PNG 파일",
)
EXTRAS = ("테스트 촬영비", "소품 구매비", "왕복 배송비", "당일 급행 촬영")


STUDIO_IDS = frozenset(row[0] for row in STUDIOS)


def _family(name):
    return next((min(group) for group in VARIANTS if name in group), name)


def studio_photos():
    """id → [(사진 경로, 분류, 컷 상품)]. 상품마다 서로 다른 제품을 여러 벌 보여 준다."""
    used = Counter()
    chosen = {uid: {cut: [] for cut in cuts} for uid, _, _, _, cuts, _ in STUDIOS}

    def pick(uid, kinds, cut):
        """이 스튜디오에 없는 제품 가운데 다른 곳에서 가장 적게 쓴 것을 고른다."""
        mine = chosen[uid]
        fits = [_C[k] for k in kinds.split() if (k[0] == "a") == (cut == "A")]
        category = fits[len(mine[cut]) % len(fits)]
        names = {name for rows in mine.values() for _, name in rows}
        families = Counter(map(_family, names))
        pool = [
            name
            for name in ITEMS[category].split()
            if name not in names and (cut != "G" or name in GHOSTS)
        ]
        if not pool:
            return
        # 고스트컷에 쓸 수 있는 사진은 되도록 고스트컷 몫으로 남긴다.
        name = min(
            pool,
            key=lambda n: (families[_family(n)], used[n], cut == "N" and n in GHOSTS),
        )
        used[name] += 1
        mine[cut].append((category, name))

    # 대표 사진이 겹치지 않도록 첫 사진부터 모든 스튜디오에 나눠 준다.
    for uid, _, _, kinds, cuts, _ in STUDIOS:
        pick(uid, kinds, cuts[0])
    for turn in range(6):
        for uid, _, _, kinds, cuts, _ in STUDIOS:
            for cut in cuts.replace("M", ""):
                if len(chosen[uid][cut]) <= turn < 7 - len(cuts):
                    pick(uid, kinds, cut)

    photos, dressed = {}, 0
    for uid, _, _, _, cuts, _ in STUDIOS:
        rows = {
            cut: [
                (f"/photos/samples/{name}.webp", category, _P[cut])
                for category, name in items
            ]
            for cut, items in chosen[uid].items()
        }
        if "M" in cuts:
            rows["M"] = [
                (
                    f"/photos/samples/mannequin-{(dressed + n) % MANNEQUINS}.webp",
                    "의류 WOMEN",
                    _P["M"],
                )
                for n in (0, 3, 6)
            ]
            dressed += 1
        fronts = [row for group in zip_longest(*rows.values()) for row in group if row]
        details = [
            (path.replace(".webp", "-a.webp"), category, cut)
            for path, category, cut in fronts
            if "mannequin" not in path
        ]
        size = min(MAX_PHOTOS, len(fronts) + (len(cuts) < 3) * 2)
        photos[uid] = (fronts + details)[:size]
    return photos


def profiles():
    """(id, 활동명, 프로필) 목록을 만든다."""
    photos = studio_photos()
    for i, (uid, name, city, kinds, cuts, bio) in enumerate(STUDIOS):
        categories = [_C[k] for k in kinds.split()]
        works = photos[uid]
        notes = [
            GROUP_NOTES[g] for g in GROUPS if any(c.startswith(g) for c in categories)
        ]
        services = [
            dict(
                specialty=_P[cut],
                unit="컷",
                price=PRICES[_P[cut]],
                maxCuts=5 - (i + n) % 3,
                tags=list(TAGS[_P[cut]][i % len(TAGS[_P[cut]])]),
            )
            for n, cut in enumerate(cuts)
        ]
        # 제품 도착부터 납품까지의 영업일을 준비, 테스트, 보정으로 나눈다.
        lead, prep, test = 4 + i % 4, 1 + (i % 3 == 2), 1 + i % 2
        yield (
            uid,
            name,
            dict(
                demo=DEMO_VERSION,
                category=categories[0],
                categories=categories,
                city=city,
                cover=works[0][0],
                gallery=[path for path, _, _ in works[1:]],
                workCategories=[category for _, category, _ in works],
                workShots=[cut for _, _, cut in works],
                price=min(s["price"] for s in services),
                services=services,
                bio=bio,
                detail="\n".join(text for text, _ in notes),
                process=list(PROCESS_PLANS[i % 3]),
                discounts=[
                    dict(min=low, percent=rate) for low, rate in DISCOUNT_PLANS[i % 4]
                ],
                includes=list(INCLUDES),
                extras=list(EXTRAS),
                prep=[text for _, text in notes],
                leadDays=lead,
                prepDays=prep,
                testDays=test,
                editDays=lead - prep - test,
                revisions=1 + i % 3,
                minCuts=(1, 3, 5)[i % 3],
            ),
        )


# 화면 확인용 예시 문의. 화면에도 '예시'로 표시한다.
SAMPLE_QUESTIONS = (
    (
        "흰색 제품도 배경과 구분되게 찍을 수 있나요?",
        "네. 배경을 조금 어둡게 하고 옆에서 조명을 비춰 윤곽을 살립니다.",
    ),
    (
        "제품은 촬영 며칠 전에 보내야 하나요?",
        "촬영일 이틀 전까지 도착하면 다림질과 검수를 마치고 시작할 수 있습니다.",
    ),
    (
        "세로형과 정사각형 비율을 모두 받을 수 있나요?",
        "가능합니다. 촬영 요청사항에 필요한 비율을 적어 주세요.",
    ),
)


def sample_saves(uid):
    return 24 + uid * 37 % 460 if any(uid == row[0] for row in STUDIOS) else 0


def sample_questions(uid):
    if not any(uid == row[0] for row in STUDIOS):
        return []
    return [
        dict(
            id=f"sample-{n}",
            private=False,
            body=body,
            answer=reply,
            answered=True,
            brand=f"예시 브랜드 {'ABC'[n]}",
            created=f"2026.12.{20 - (uid + n * 6) % 18:02}",
            sample=True,
        )
        for n, (body, reply) in enumerate(SAMPLE_QUESTIONS[: 2 + uid % 2])
    ]


def is_untouched(profile):
    """예전 예시 그대로인 프로필인지 확인한다. 시험 사용자가 고친 프로필은 남긴다."""
    if "demo" in profile:
        return profile["demo"] != DEMO_VERSION
    # 첫 예시에만 있던 표시이다. 화면에서 저장한 프로필에는 컷 상품 이름이 들어간다.
    return bool({"모델컷", "제품컷"} & {*profile.get("workShots", [])}) or not (
        {"services", "categories"} & profile.keys()
    )
