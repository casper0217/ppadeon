"""Turn common apparel requests into targeted, bounded image searches."""

from dataclasses import dataclass
import re


# Prefer specific garments over their broader categories.
PRODUCTS = (
    (r"카드\s*(?:지갑|홀더)|\bcard\s*(?:wallet|holder)\b", "card wallet", "card holder", r"카드\s*(?:지갑|홀더)|\b(?:card\s*(?:wallets?|holders?|cases?)|wallets?)\b"),
    (r"미니\s*백|\bmini bag\b", "mini bag", "mini handbag", r"미니\s*백|\b(?:bag|handbag|purse)s?\b"),
    (r"재킷|자켓|\bjacket\b", "jacket", "jacket outfit", r"재킷|자켓|블레이저|\b(?:jackets?|blazers?)\b"),
    (r"청바지|데님\s*팬츠|\bjeans\b", "jeans", "denim pants", r"청바지|데님\s*(?:팬츠|바지)|\b(?:jeans|denim pants)\b"),
    (r"와이드\s*(?:팬츠|슬랙스|바지)|\bwide[- ]leg (?:pants|trousers)\b", "wide leg pants", "wide leg trousers", r"와이드\s*(?:팬츠|슬랙스|바지)|\bwide[- ]leg\b"),
    (r"바지|팬츠|슬랙스|\b(?:pants|trousers|slacks)\b", "pants", "trousers", r"바지|팬츠|슬랙스|청바지|\b(?:pants|trousers|slacks|jeans|chinos)\b"),
    (r"심리스\s*브라|브라(?:렛|탑)?(?![운질])|\b(?:bra|bralette)\b", "bra", "bralette", r"브라(?:렛|탑)?(?![운질])|\b(?:bras?|bralettes?)\b"),
    (r"가방|핸드백|숄더백|토트백|\b(?:bag|handbag|satchel|purse)\b", "bag", "handbag", r"가방|핸드백|숄더백|토트백|\b(?:bags?|handbags?|satchels?|purses?)\b"),
    (r"가디건|카디건|\bcardigan\b", "cardigan", "knit cardigan", r"가디건|카디건|\bcardigans?\b"),
    (r"니트|스웨터|\b(?:knit|sweater)\b", "knit sweater", "knitwear", r"니트|스웨터|\b(?:sweaters?|knitted|knitwear|knit)\b"),
    (r"탱크\s*톱|나시|\btank top\b", "tank top", "sleeveless top", r"탱크\s*톱|나시|\b(?:tank tops?|sleeveless tops?)\b"),
    (r"원피스|드레스|\bdress\b", "dress", "dress outfit", r"원피스|드레스|\b(?:dress|dresses)\b"),
    (r"티셔츠|\bt[- ]shirt\b", "t-shirt", "tee", r"티셔츠|\b(?:t[- ]shirts?|tees?)\b"),
    (r"셔츠|블라우스|\b(?:shirt|blouse)\b", "shirt", "blouse", r"셔츠|블라우스|\b(?:shirts?|blouses?)\b"),
    (r"신발|구두|운동화|스니커즈|\b(?:shoes|sneakers)\b", "shoes", "footwear", r"신발|구두|운동화|스니커즈|\b(?:shoes?|sneakers?|footwear)\b"),
    (r"이너웨어|속옷|\bunderwear\b", "underwear", "intimates", r"이너웨어|속옷|\b(?:underwear|intimates|lingerie)\b"),
)

COLORS = (
    ("ivory", r"아이보리|크림색|오프화이트|\b(?:ivory|cream|off[- ]white)\b"),
    ("beige", r"베이지|\b(?:beige|nude|sand)\b"),
    ("black", r"검정|검은|블랙|까만|\bblack\b"),
    ("white", r"흰색|화이트|하얀|\bwhite\b"),
    ("brown", r"갈색|브라운|\b(?:brown|chocolate)\b"),
    ("navy", r"네이비|남색|\bnavy\b"),
    ("gray", r"회색|그레이|\b(?:gray|grey)\b"),
    ("pink", r"분홍|핑크|\bpink\b"),
    ("red", r"빨간|빨강|레드|\bred\b"),
    ("blue", r"파란|파랑|블루|\bblue\b"),
    ("green", r"녹색|초록|그린|\bgreen\b"),
)

MATERIALS = (
    ("leather", r"가죽|레더|\bleather\b"),
    ("cotton", r"순면|코튼|(?<![가-힣])면\s*(?:소재|원단|니트|티셔츠|셔츠|바지|팬츠|탱크|가방|브라)|\bcotton\b"),
    ("denim", r"데님|청바지|\b(?:denim|jeans)\b"),
    ("wool", r"울\s*(?:소재|원단|니트|코트)|양모|\bwool\b"),
    ("linen", r"린넨|리넨|마\s*(?:소재|원단)|\blinen\b"),
    ("silk", r"실크|견사|\bsilk\b"),
    ("satin", r"새틴|샤틴|\bsatin\b"),
    ("suede", r"스웨이드|\bsuede\b"),
    ("knit", r"니트|편물|\b(?:knit|knitted|knitwear)\b"),
    ("lace", r"레이스|\blace\b"),
    ("canvas", r"캔버스|\bcanvas\b"),
)

STYLES = (
    ("cool tones", r"차가운|차갑|쿨\s*톤|\bcool tones?\b"),
    ("matte finish", r"매트한|매트\s*질감|무광|\bmatte\b"),
    ("minimal", r"미니멀|깔끔|\bminimal(?:ist)?\b"),
    ("layered outfit", r"레이어드|겹쳐\s*입|\blayer(?:ed|ing)\b"),
    ("seamless", r"심리스|무봉제|\bseamless\b"),
    ("ribbed", r"골지|\bribbed\b"),
    ("warm tones", r"따[뜻듯]|따스|웜\s*톤|\bwarm\b"),
    ("product photography", r"제품\s*(?:단독\s*)?촬영|제품\s*컷|\bproduct photography\b"),
)

PLACES = (
    ("Eiffel Tower Paris", r"에펠\s*(?:탑|타워)|\b(?:Eiffel Tower|Tour Eiffel)\b"),
    ("Florence Italy", r"피렌체|플로렌스|\b(?:Florence|Firenze)\b"),
    ("Kyoto Japan", r"교토|\bKyoto\b"),
    ("Paris France", r"파리|\bParis\b"),
)
SCENE_DETAILS = (
    ("sunset", r"해\s*질|일몰|노을"), ("sunlight", r"햇살|햇빛"),
    ("rainy", r"비\s*오|빗속"), ("stone walls", r"돌담"),
    ("wooden houses", r"목조"), ("alley", r"골목"),
    ("outdoor cafe", r"노천\s*카페"), ("piazza", r"광장"),
    ("cool tones", r"차가운|차갑|차가워|쿨\s*톤|\b(?:cool tones?|blue hour|cold tones?)\b"),
)
PANTS_PRODUCTS = {"pants", "wide leg pants", "jeans"}
PANTS_DISTRACTORS = r"운동화|스니커즈|구두|가방|셔츠|스웨터|코트|\b(?:sneakers?|shoes?|boots?|shirts?|handbags?|sweaters?|coats?)\b"
PRODUCT_SHOT = r"단독|제품\s*컷|플랫\s*레이|\b(?:flat[- ]?lay|product photography|product shot)\b"
STYLING = r"코디|착장|\b(?:outfits?|street style|how to style)\b"
WARM_TONES = r"따[뜻듯]|웜\s*톤|베이지|브라운|갈색|\b(?:warm|beige|brown|tan|rust|camel|khaki|cream|corduroy)\b"


@dataclass(frozen=True)
class SearchPlan:
    terms: tuple[str, ...]
    product: str | None = None
    product_pattern: str = ""
    attributes: tuple[tuple[str, str], ...] = ()
    colors: tuple[tuple[str, str], ...] = ()
    materials: tuple[tuple[str, str], ...] = ()
    place_pattern: str = ""

    def relevance(self, title: str) -> tuple[int, bool] | None:
        if self.place_pattern and not re.search(self.place_pattern, title, re.IGNORECASE):
            return None
        if not self.product:
            score = sum(bool(re.search(pattern, title, re.IGNORECASE)) for _, pattern in self.attributes)
            return (score, False)
        match = re.search(self.product_pattern, title, re.IGNORECASE)
        if not match:
            return None
        product_shot = False
        if self.product in PANTS_PRODUCTS and not self.place_pattern:
            headline = title.split("|", 1)[0]
            product_shot = bool(re.search(PRODUCT_SHOT, title, re.IGNORECASE))
            if re.search(PANTS_DISTRACTORS, title[:match.start()], re.IGNORECASE) or (
                re.search(STYLING, headline, re.IGNORECASE)
                and not re.search(PRODUCT_SHOT, headline, re.IGNORECASE)
            ):
                return None
        for requested, options in ((self.colors, COLORS), (self.materials, MATERIALS)):
            if requested and not any(re.search(pattern, title, re.IGNORECASE) for _, pattern in requested):
                if any(re.search(pattern, title, re.IGNORECASE) for _, pattern in options):
                    return None
        score = sum(bool(re.search(pattern, title, re.IGNORECASE)) for _, pattern in self.attributes)
        return (score, product_shot or match.start() < 45)


def _matches(options, query):
    return tuple((term, pattern) for term, pattern in options if re.search(pattern, query, re.IGNORECASE))


def is_location_mood(query: str) -> bool:
    return bool(re.search(r"(?:느낌|분위기|무드)\s*[.!?~]*$", query) and _matches(PLACES, query))


def mood_brief(query: str) -> str:
    match = re.fullmatch(r"\s*([\w -]{1,48}?)\s*(?:느낌|분위기|무드)(?:를|로)?\s*(?:알려\s*(?:줘|주세요))?[.!?~\s]*", query)
    return match[1].strip() if match else ""


def is_product_mood(query: str) -> bool:
    if not re.search(r"느낌|분위기|무드", query):
        return False
    return any(re.search(f"(?:{pattern})[.!?~\\s]*$", query, re.I) for pattern, *_ in PRODUCTS)


def background_description(query: str) -> str:
    match = re.match(r"^(.{1,60}?)\s*배경(?:에서|으로|에|의)?\s*(?:촬영한|찍은|연출한)?\s*(.+)", query)
    if not match or not any(re.search(item[0], match[2], re.I) for item in PRODUCTS):
        return ""
    return re.sub(r"\s*(?:느낌|분위기|무드)(?:의)?$", "", match[1].strip()) or "배경"


def search_plan(query: str) -> SearchPlan:
    match = next((item for item in PRODUCTS if re.search(item[0], query, re.IGNORECASE)), None)
    places = _matches(PLACES, query)
    if places:
        place, pattern = places[0]
        scene = _matches(SCENE_DETAILS, query)
        colors, materials = _matches(COLORS, query), _matches(MATERIALS, query)
        attrs = colors + materials
        product, synonym, product_pattern = match[1:] if match else (None, None, "")
        common = [place, *(term for term, _ in scene + attrs)]
        primary = " ".join(common + ([product, "fashion editorial"] if product else ["street photography"]))
        retry = " ".join(common + ([synonym] if synonym else ["travel photography"]))
        if product and place == "Eiffel Tower Paris":
            retry = " ".join(['"Eiffel Tower"', *common[1:], f'"{product}"', "outfit"])
        return SearchPlan((primary, retry), product, product_pattern, scene + attrs, colors, materials, pattern)
    if not match:
        shorter = re.sub(r"\s*(?:제품\s*)?촬영\s*$", "", query).strip()
        mood = mood_brief(shorter)
        if mood:
            mood = re.sub(r"웜\s*톤|따[뜻듯]한", "warm tones", mood)
            mood = re.sub(r"와일드(?:한)?", "wild", mood)
            return SearchPlan((f"{mood} fashion editorial photography", f"{mood} photography moodboard"))
        return SearchPlan(tuple(dict.fromkeys(term for term in (query, shorter) if term)))

    _, product, synonym, product_pattern = match
    colors = _matches(COLORS, query)
    materials = _matches(MATERIALS, query)
    styles = _matches(STYLES, query)
    # Keep construction details such as “seamless” even when broadening.
    construction = tuple(pair for pair in styles if pair[0] in {"seamless", "ribbed"})
    mood = tuple(pair for pair in styles if pair not in construction)
    attributes = colors + materials + construction
    color_terms = [term for term, _ in colors]
    detail = [term for term, _ in materials + construction if term not in product.split()]
    prefix_styles = [term for term, _ in mood if term == "minimal"]
    styles_terms = [term for term, _ in mood if term not in {"minimal", "product photography"}]
    primary = " ".join([*prefix_styles, *color_terms, *detail, product, *styles_terms])
    secondary = " ".join([*color_terms, *detail, synonym])
    if re.search(r"누끼\s*컷|흰\s*배경", query):
        primary += " isolated on white background"
    background = background_description(query)
    if background:
        setting = re.sub(r"웹툰|웝툰", "webtoon", background) + " backdrop"
        return SearchPlan((f"{primary} {setting} photography", f"{secondary} {setting}"),
                          product, product_pattern, attributes, colors, materials)
    if product in PANTS_PRODUCTS:
        primary = " ".join([*color_terms, *detail, synonym, "product flat lay"])
        secondary = " ".join([*color_terms, *detail, product, "product photography"])
        if any(term == "warm tones" for term, _ in mood):
            attributes += (("warm tones", WARM_TONES),)
    for term in ("cool tones", "matte finish"):
        if any(style == term for style, _ in mood):
            if term not in primary:
                primary += " " + term
            secondary += " " + term
    return SearchPlan(tuple(dict.fromkeys((primary, secondary))), product, product_pattern,
                      attributes, colors, materials)
