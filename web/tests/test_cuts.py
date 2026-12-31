"""사진과 컷 상품을 잇는 규칙 검사"""

import csv
import json
import unicodedata
from urllib.parse import quote

import pytest

from backend import cuts, demo_catalog

SOURCE = cuts.HERE.parents[1] / "data/studios/labels/source"
STUDIOS = {p["imageCode"]: (name, p) for _, name, p in demo_catalog.profiles()}


@pytest.mark.parametrize(
    "name,cut",
    [
        ("W01_와인벨벳팬츠_마네킹컷_정면_001.png", "마네킹컷"),
        ("W01_와인벨벳팬츠_고스트컷_정면_001.png", "고스트컷"),
        ("W01_와인벨벳팬츠_모델컷_정면워킹_001.png", "모델컷"),
        ("W01_와인벨벳팬츠_바닥컷_탑뷰_001.png", "바닥컷"),
        ("W01_와인벨벳팬츠_옷걸이컷_정면_001.png", "옷걸이컷"),
        ("W01_와인벨벳팬츠_디테일컷_허리밴드_001.png", "디테일컷"),
        ("W01_와인벨벳팬츠_연출컷_사선_001.png", "연출컷"),
        ("W01_와인벨벳팬츠_기획전컷_가로형_001.png", "기획전컷"),
        ("w01_와인 벨벳 팬츠_고스트컷_정면_001 (1).PNG", "고스트컷"),
        ("고스트컷 (2).jpg", "고스트컷"),
        ("고스트컷1.jpg", "고스트컷"),
        ("재킷 마네킨컷.jpg", "마네킹컷"),
        ("A02_버킷백_제품 단독컷_정면_001.png", "제품 단독컷"),
        # 역할 이름과 애매한 이름은 컷 종류로 읽지 않는다.
        ("W01_01_main.png", ""),
        ("W01_02_alternate.png", ""),
        ("A03_04_styled.png", ""),
        ("대표컷_다른 각도.png", ""),
        ("마네킹컷_고스트컷_비교.png", ""),
        ("", ""),
    ],
)
def test_cut_type_from_filename(name, cut):
    for text in (name, unicodedata.normalize("NFD", name), quote(name), "new/고스트컷/" + name if cut == "고스트컷" else name):
        assert cuts.parse_filename(text)["cut"] == cut


def test_filename_parts():
    assert cuts.parse_filename("W01_와인벨벳팬츠_고스트컷_정면_001.png") == {
        "studio_id": "W01",
        "product_name": "와인벨벳팬츠",
        "cut": "고스트컷",
        "direction": "front",
        "number": "001",
    }


def test_image_list_matches_sources():
    rows = list(cuts.IMAGES.values())
    files = [cuts.HERE.parent / "public" / r["image_url"].lstrip("/") for r in rows]
    assert len(rows) == 327 == len({r["sha256"] for r in rows}) == len(set(files))
    assert all(f.is_file() for f in files)
    for r in rows:
        written = cuts.parse_filename(r["file_name"])
        if r["filename_cut_type"]:
            assert cuts.TYPE_OF[written["cut"]] == r["filename_cut_type"] == r["cut_type"]
            assert written["studio_id"] == r["studio_id"]
        # 공개하는 사진은 메타데이터와 육안 판정이 모두 같다.
        same = r["metadata_cut_type"] and r["metadata_cut_type"] == r["visual_cut_type"]
        assert r["is_available"] == bool(same and r["validation_passed"])
        assert (r["primary_label"] in cuts.NAMES) == r["is_available"]
        assert {*r["secondary_labels"]} <= {*cuts.NAMES} - {r["primary_label"]}


def test_ghost_photos_are_paired_with_their_mannequin():
    with (SOURCE / "pairs.csv").open(encoding="utf-8-sig", newline="") as f:
        pairs = list(csv.DictReader(f))
    assert len(pairs) == 30
    for p in pairs:
        m, g = cuts.IMAGES[p["mannequin_id"]], cuts.IMAGES[p["ghost_id"]]
        assert (m["cut_type"], g["cut_type"]) == ("mannequin", "ghost")
        assert m["studio_id"] == g["studio_id"] and m["product_name"] == g["product_name"]
        assert g["source_image_id"] == m["image_id"] and m["sha256"] == p["source_sha256"]


def test_products_only_use_their_own_verified_photos():
    studio_map = json.loads((SOURCE / "studio_map.json").read_text(encoding="utf-8-sig"))
    assert {s["studio_id"]: s["product_name"] for s in studio_map} == demo_catalog.PRODUCTS
    letters = dict(W="의류 WOMEN", M="의류 MEN", K="키즈")
    seen, sets = {}, set()
    for code, (_, profile) in STUDIOS.items():
        page = cuts.resolve(profile)
        photos = [page["cover"], *page["gallery"]]
        sets.add(frozenset(page["workShots"]))
        assert letters.get(code[0], page["category"]) == page["category"]
        for path, shot, kind in zip(photos, page["workShots"], page["workCategories"]):
            row = cuts._BY_URL[path]
            assert row["studio_id"] == code and row["is_available"]
            assert row["primary_label"] == shot and kind == page["category"]
            assert seen.setdefault(path, shot) == shot
        for service in page["services"]:
            assert service["specialty"] in page["workShots"]
            assert service["specialty"] not in cuts.RETIRED
        # 저장된 상품과 가격은 하나도 잃지 않는다.
        kept = cuts.resolve(profile, public=False)["services"]
        assert [s["price"] for s in kept] == [s["price"] for s in profile["services"]]
    assert len(seen) == 326 and len(sets) > 1
    assert not any(STUDIOS[c] for c in STUDIOS if len({*cuts.resolve(STUDIOS[c][1])["workShots"]}) == 0)


def test_product_only_cut_is_for_accessories():
    for code in ("A02", "A03", "A06", "A07"):
        page = cuts.resolve(STUDIOS[code][1])
        assert [(s["specialty"], s["price"]) for s in page["services"]] == [("제품 단독컷", 8000)]
        assert page["workShots"][0] == "제품 단독컷" and "_01_main" in page["cover"]
    used = [r["category"] for r in cuts.IMAGES.values() if r["primary_label"] == "제품 단독컷"]
    assert used == ["ACCESSORIES"] * 10
    shirt = dict(cover="/api/photo/a.jpg", categories=["의류 MEN"], workShots=["제품 단독컷"])
    assert cuts.resolve(shirt)["cover"] is None


def test_focus_lab_jacket():
    name, profile = STUDIOS["M05"]
    page = cuts.resolve(profile)
    assert name == "포커스 랩"
    assert [s["specialty"] for s in page["services"]] == ["옷걸이컷", "고스트컷"]
    photos = dict(zip([page["cover"], *page["gallery"]], page["workShots"]))
    assert photos["/photos/samples/M05_01_main.webp"] == "옷걸이컷"
    assert [p for p, c in photos.items() if c == "고스트컷"] == ["/photos/samples/M05_GH_001.webp"]


def test_product_without_photo_is_hidden_until_one_is_verified(monkeypatch):
    _, profile = STUDIOS["W10"]
    states = {s["specialty"]: s["status"] for s in cuts.resolve(profile, public=False)["services"]}
    assert states == {"바닥컷": cuts.OPEN, "고스트컷": cuts.NO_PHOTO}
    assert [s["specialty"] for s in cuts.resolve(profile)["services"]] == ["바닥컷"]
    # 다른 스튜디오의 고스트컷을 넣어도 공개되지 않는다.
    borrowed = cuts.IMAGES["W09_GH_001"]
    mixed = {**profile, "gallery": [*profile["gallery"], borrowed["image_url"]],
             "workImages": [*profile["workImages"], "W09_GH_001"]}
    page = cuts.resolve(mixed)
    assert borrowed["image_url"] not in page["gallery"] and len(page["services"]) == 1
    # 자기 고스트컷이 검수를 통과하면 상품이 저절로 공개된다.
    own = {**borrowed, "image_id": "W10_GH_001", "studio_id": "W10", "image_url": "/new.webp"}
    monkeypatch.setitem(cuts.IMAGES, "W10_GH_001", own)
    added = {**profile, "gallery": [*profile["gallery"], "/new.webp"],
             "workImages": [*profile["workImages"], "W10_GH_001"]}
    assert "고스트컷" in [s["specialty"] for s in cuts.resolve(added)["services"]]
    monkeypatch.setitem(cuts.IMAGES, "W10_GH_001", {**own, "is_available": False})
    assert "고스트컷" not in [s["specialty"] for s in cuts.resolve(added)["services"]]


def test_unclassified_photos_stay_private():
    held = {r["image_url"] for r in cuts.IMAGES.values() if not r["is_available"]}
    assert len(held) == 1
    for _, profile in STUDIOS.values():
        page = cuts.resolve(profile)
        assert held.isdisjoint([page["cover"], *page["gallery"]])
    # 화면에 직접 적어 둔 사진에도 미분류 사진이 없다.
    names = {url.rsplit("/", 1)[-1][:-5] for url in held}
    for file in (cuts.HERE.parent / "src").rglob("*.tsx"):
        text = file.read_text(encoding="utf-8")
        assert not [n for n in names if n in text], file


def test_studio_uploads(tmp_path, monkeypatch):
    profile = dict(
        cover="/api/photo/a.jpg", gallery=["/api/photo/b.jpg"], categories=["의류 MEN"],
        workShots=["의류 누끼컷", "고스트컷"],
        services=[dict(specialty="의류 누끼컷", price=1, unit="컷"), dict(specialty="고스트컷", price=2, unit="컷")],
    )
    page = cuts.resolve(profile)
    # 예전 누끼컷 사진은 근거가 없어 숨기고 고스트컷만 공개한다.
    assert page["cover"] == "/api/photo/b.jpg" and page["gallery"] == [] and page["price"] == 2
    assert cuts.resolve({**profile, "workShots": ["의류 누끼컷"] * 2})["cover"] is None


def test_old_qa_profiles_are_matched_by_code_and_role():
    profile = dict(
        portfolioCode="M05", cover="/api/photo/x.jpg", gallery=["/api/photo/y.jpg"],
        workNotes=["블랙 코팅 재킷 · 대표컷", "블랙 코팅 재킷 · 연출컷"],
        workShots=["의류 누끼컷", "고스트컷"], categories=["의류 MEN"], services=[],
    )
    assert cuts.resolve(profile)["workShots"] == ["옷걸이컷", "연출컷"]


def test_qa_catalog_connects_only_unedited_seed_photos():
    rows = [r for r in cuts.IMAGES.values() if r["studio_id"] == "W02" and r["original_role"]]
    profile = dict(
        isQA=True, portfolioCode="W02", cover="/api/photo/1.jpg",
        gallery=[f"/api/photo/{i}.jpg" for i in range(2, 6)],
        workNotes=[r["product_name"] + " · " + r["original_role"] for r in rows],
        workShots=["의류 누끼컷"] * 5, category="의류 WOMEN",
        services=[dict(specialty="의류 누끼컷", price=8000), dict(specialty="마네킨컷", price=10000)],
    )
    page = cuts.resolve(profile)
    assert [s["specialty"] for s in page["services"]] == ["옷걸이컷", "마네킹컷"]
    assert [s["price"] for s in page["services"]] == [8000, 10000]
    images = dict(zip(page["workShots"], [page["cover"], *page["gallery"]]))
    assert images["옷걸이컷"] == profile["cover"]
    assert images["마네킹컷"] == "/photos/samples/W02_MN_001.webp"
    assert len(profile["gallery"]) == 4
    owner = cuts.resolve(profile, public=False)
    assert len(owner["workImages"]) == 7
    assert cuts.image_ids(owner)[images["마네킹컷"]] == "W02_MN_001"
    assert len(cuts.resolve(dict(profile, isQA=False))["gallery"]) == 4
    saved = dict(profile, workImages=owner["workImages"][:5], workNotes=[])
    assert len(cuts.resolve(saved)["gallery"]) == 4
    del saved["workShots"]
    assert len(cuts.resolve(saved)["gallery"]) == 6


def test_duplicate_catalog_photo_and_duplicate_upload_path_are_shown_once():
    profile = dict(
        cover="/api/photo/1.jpg", gallery=["/photos/samples/W02_01_main.webp", "/x", "/x"],
        workImages=["W02_1"], workShots=["", "", "디테일컷", "바닥컷"],
        services=[dict(specialty="바닥컷", price=8000)],
    )
    page = cuts.resolve(profile)
    assert page["gallery"] == ["/x"]
    assert page["workShots"] == ["옷걸이컷", "디테일컷"]
    assert page["services"] == []
    assert cuts.resolve(profile, public=False)["gallery"] == profile["gallery"]


def test_97_new_photos_are_linked_once_to_their_own_qa_studio():
    linked = []
    for code, (_, template) in STUDIOS.items():
        profile = dict(template, isQA=True, portfolioCode=code,
                       cover="/api/photo/1.jpg", gallery=[f"/api/photo/{n}.jpg" for n in range(2, 6)],
                       workImages=[f"{code}_{n}" for n in range(1, 6)])
        page = cuts.resolve(profile)
        for path in [page["cover"], *page["gallery"]]:
            if path.startswith("/photos/"):
                assert cuts._BY_URL[path]["studio_id"] == code
                linked.append(path)
    assert len(linked) == len(set(linked)) == 97
    team = dict(
        isQA=True, portfolioCode="T01", cover="/api/photo/team.jpg",
        gallery=[f"/api/photo/team{n}.jpg" for n in range(2, 6)],
        workNotes=["와인 벨벳 팬츠 · " + role for role in ("대표컷", "다른 각도", "디테일", "연출컷", "기획전")],
    )
    assert cuts.resolve(team)["gallery"] == team["gallery"]


def test_local_team_photos_do_not_inherit_another_studios_catalog():
    team = dict(
        isQA=True, portfolioCode="T01", photoSource="local", category="의류 WOMEN",
        cover="/api/photo/jacket.jpg", gallery=["/api/photo/detail.jpg"],
        workNotes=["핑크 재킷 · 대표컷", "핑크 재킷 · 디테일"],
        workShots=["옷걸이컷", "디테일컷"],
        services=[dict(specialty="옷걸이컷", price=8000)],
    )
    assert cuts.image_ids(team) == {}
    page = cuts.resolve(team)
    assert page["workNotes"] == team["workNotes"]
    assert page["workShots"] == team["workShots"]
    assert page["services"] == team["services"]
