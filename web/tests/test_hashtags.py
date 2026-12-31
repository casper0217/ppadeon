"""스튜디오가 입점할 때 상품에 적은 해시태그로 추천하는 규칙"""


def studio(id, *tags, price=100, **more):
    return {"id": id, "name": f"촬영팀{id}", "category": "상의", "categories": ["상의"],
            "city": "서울", "services": [], "startingPrice": price, "tags": list(tags), **more}


def test_tags_are_collected_from_every_product():
    from backend import hashtags

    services = [{"specialty": "마네킹컷", "tags": ["심플/모던", "#빠른납품"]},
                {"specialty": "바닥컷", "tags": ["빠른 납품", "", "색감보정"]}, {"specialty": "옷걸이컷"}]
    assert hashtags.tags_of({"services": services}) == ["심플", "모던", "빠른납품", "색감보정"]
    # 예전에 저장한 프로필처럼 상품이나 해시태그가 없거나 형식이 달라도 멈추지 않는다.
    for old in ({}, {"services": None}, {"services": ["마네킹컷", {"tags": None}, {"tags": "심플"}]}):
        assert hashtags.tags_of(old) == []


def test_similar_words_are_one_group():
    from backend import hashtags

    assert hashtags.group_of("미니멀") == hashtags.group_of("심플") == hashtags.group_of("#모던")
    assert hashtags.group_of("착용감") == hashtags.group_of("입체핏")
    assert hashtags.group_of("비건 화장품") == "비건화장품"
    names = [group["name"] for group in hashtags.GROUPS]
    assert len(names) == len(set(names))
    assert all(hashtags.group_of(name) == name for name in names)


def test_question_finds_hashtags_but_not_other_meanings():
    from backend import hashtags

    studios = [studio(1, "신발/가방전문"), studio(2, "비건")]
    assert hashtags.wanted("미니멀한 느낌이 좋아요", studios) == {"심플"}
    assert hashtags.wanted("비건 화장품이에요", studios) == {"비건"}
    # '서울 소재'의 소재나 '마감일'의 마감은 해시태그가 아니다.
    assert hashtags.wanted("서울 소재 스튜디오 마감일이 언제예요?", studios) == set()


def test_chatbot_recommends_by_hashtag_and_shows_why():
    from backend.chatbot import _actions, _matched_studios

    studios = [studio(1, "빠른납품", price=50), studio(2, "광택표현", "소재질감", price=300),
               studio(3, "심플", price=10)]
    question = "원단 질감 잘 살리는 스튜디오 추천해줘"
    assert [s["id"] for s in _matched_studios(question, studios)] == [2]
    shown = [a for a in _actions(question, [], studios) if "studioId" in a]
    assert [(a["studioId"], a["tags"]) for a in shown] == [(2, ["광택표현", "소재질감"])]
    # 해시태그를 묻지 않으면 이유를 붙이지 않고, 예전처럼 저렴한 순서로 추천한다.
    plain = [a for a in _actions("스튜디오 추천해줘", [], studios) if "studioId" in a]
    assert [a["studioId"] for a in plain] == [3, 1, 2]
    assert all("tags" not in a for a in plain)


def test_cut_names_are_not_hashtags():
    from backend.chatbot import _actions

    studios = [studio(1, "디테일컷포함", cutTypes={}), studio(2, "심플", cutTypes={"디테일컷": 2})]
    shown = [a for a in _actions("디테일컷 찍는 스튜디오 추천해줘", [], studios) if "studioId" in a]
    assert [(a["studioId"], a["cut"]) for a in shown] == [(2, "디테일컷")]
    assert "tags" not in shown[0]


def test_summary_sends_only_the_studio_own_hashtags():
    from backend.chatbot import _studio_summary

    summary = _studio_summary({"id": 1, "name": "촬영팀", "services": [
        {"specialty": "바닥컷", "price": 100, "tags": ["심플/모던", "색감보정"]}]})
    assert summary["tags"] == ["심플", "모던", "색감보정"]
