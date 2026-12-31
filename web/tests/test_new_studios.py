import json

from backend import cuts, demo_catalog, new_studios


def pairs(**changes):
    rows = [dict(profile, id=uid, name=name) for uid, name, profile in demo_catalog.profiles()]
    for row in rows:
        row.update(changes.get(row["imageCode"], {}))
    return [(row, cuts.resolve(row)) for row in rows]


def marked(rows=None, **changes):
    found = pairs(**changes)
    new_studios.mark(found, rows)
    return sorted((s for _, s in found if s.get("isNewStudio")), key=lambda s: s["newStudioOrder"])


def test_ten_new_studios_have_two_verified_photos_of_their_own():
    studios = marked()
    assert [s["newStudioOrder"] for s in studios] == list(range(1, 11))
    assert len({s["id"] for s in studios}) == 10
    groups = [s["newStudioPhotos"][0].rsplit("/", 1)[1][0] for s in studios]
    assert set(groups) == set("WMAPOK")
    used = set()
    for studio, row in zip(studios, sorted(new_studios.ROWS, key=lambda r: r["newStudioOrder"])):
        photos = [cuts._BY_URL[url] for url in studio["newStudioPhotos"]]
        assert [p["image_id"] for p in photos] == row["images"]
        assert {p["studio_id"] for p in photos} == {row["studio"]}
        assert all(p["validation_passed"] and p["is_available"] for p in photos)
        assert photos[0]["primary_label"] != photos[1]["primary_label"]
        assert not {p["sha256"] for p in photos} & used
        used |= {p["sha256"] for p in photos}
        assert studio["services"] and studio["bio"]


def test_settings_can_hide_reorder_and_pick_photos():
    rows = [dict(studio="W05", isNewStudio=True, newStudioOrder=2),
            dict(studio=112, isNewStudio=True, newStudioOrder=1, images=[]),
            dict(studio="W06", isNewStudio=False, newStudioOrder=3)]
    first, second = marked(rows)
    assert (first["id"], second["newStudioOrder"]) == (112, 2)
    for studio in (first, second):
        a, b = (cuts._BY_URL[url]["primary_label"] for url in studio["newStudioPhotos"])
        assert a not in new_studios.PARTIAL and a != b


def test_studio_without_its_own_photos_products_or_bio_is_left_out():
    row = dict(studio="W06", isNewStudio=True, newStudioOrder=1, images=["W06_1", "W05_3"])
    assert marked([row]) == []
    row["images"] = ["W06_1", "W06_3"]
    assert len(marked([row])) == 1
    assert marked([row], W06={"services": []}) == []
    assert marked([row], W06={"bio": ""}) == []


def test_profile_cannot_mark_itself():
    assert marked([], W06={"isNewStudio": True, "newStudioOrder": 1}) == []
    json.dumps(new_studios.ROWS)
