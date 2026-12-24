import numpy as np
import cv2 as cv
from PIL import Image, ImageOps
import re
import studio

kinds = {"bottom": "하의", "top": "상의", "long": "긴옷"}


def analyze(path, shapes=None):
    with Image.open(path) as a:
        if a.width * a.height > 65000000:
            raise ValueError("사진 크기 초과")
        a.draft("RGB", (900, 1300))
        im = ImageOps.exif_transpose(a).convert("RGB")
    if not 1.09 < im.height / im.width < 1.75:
        return None
    pic, m, k, _ = studio.segment(im)
    h, w = m.shape
    y = np.nonzero(m)[0]
    if not len(y) or k not in kinds:
        return None
    t, b = np.percentile(y, [0.2, 99.8]) / h
    if t < 0.097 or b > 0.929 or b - t < 0.34:
        return None
    g = cv.cvtColor(pic, cv.COLOR_RGB2GRAY).astype("f")
    v = np.abs(g[:, 10:] - g[:, :-10])[int(t * h) + 25 : int(b * h) - 50].mean(0)
    center = v[550:650]
    c = np.median(pic[600:1150:8, 360:840:8], axis=(0, 1))
    # Placket, central zip or open facing usually produce a vertical peak.
    front = center.max() > max(9, v[360:450].mean() * 1.65, center.mean() * 1.55)
    if shapes is not None:
        band = m[int(t * h) : int(b * h)] > 100
        shapes[path] = np.array(
            [np.median(block.sum(axis=1)) / w for block in np.array_split(band, 12)]
        )
    return k, c, bool(front)


def color(c):
    r, g, b = c
    if max(c) < 48:
        return "블랙"
    if max(c) - min(c) < 16:
        return "화이트" if g > 195 else "그레이"
    if b > r + 12:
        return "블루"
    if g > r + 10:
        return "그린"
    if r > g * 2.8 and b > g * 0.78:
        return "레드"
    if r > 185:
        return "핑크" if b > g else "베이지"
    return "브라운"


def features(path):
    with Image.open(path) as im:
        im.thumbnail((850, 850))
        gray = np.asarray(ImageOps.exif_transpose(im).convert("L"))
    points, desc = cv.ORB_create(900, fastThreshold=9).detectAndCompute(gray, None)
    return np.float32([k.pt for k in points]), desc


def similarity(a, b):
    if a[1] is None or b[1] is None or len(b[1]) < 2:
        return 0
    matches = [
        x
        for x, y in cv.BFMatcher(cv.NORM_HAMMING).knnMatch(a[1], b[1], k=2)
        if x.distance < 0.75 * y.distance
    ]
    if len(matches) < 6:
        return 0
    src = np.float32([a[0][m.queryIdx] for m in matches])
    dst = np.float32([b[0][m.trainIdx] for m in matches])
    _, mask = cv.estimateAffinePartial2D(src, dst, ransacReprojThreshold=4)
    return int(mask.sum()) if mask is not None else 0


def consecutive(a, b):
    nums = [re.search(r"(\d+)$", p.stem) for p in (a, b)]
    return not all(nums) or int(nums[1][1]) == int(nums[0][1]) + 1


def split_candidates(groups, shots):
    # A single contrasting full view next to a complete set, never auto-merge.
    out = []
    for anchor, rows in groups:
        if out and anchor and anchor[0] == "top" and rows[0][1] == "정면":
            prev, prior = out[-1]
            last = prior[-1][0]
            first = rows[0][0]
            isolated = len(rows) == 1 or rows[1][1] == "정면"
            if (
                prev
                and prev[0] == anchor[0]
                and isolated
                and prior[-1][1] == "후면"
                and any(r == "정면" for _, r in prior)
                and consecutive(last, first)
                and np.linalg.norm(shots[last][1] - anchor[1]) > 25
            ):
                out.append((anchor, rows[:1]))
                if len(rows) > 1:
                    rest = rows[1:]
                    out.append((shots[rest[0][0]], rest))
                continue
        out.append((anchor, rows))
    # A colour shift can split a lone back immediately before the reverse shot.
    fixed = []
    for i, (anchor, rows) in enumerate(out):
        if (
            fixed
            and anchor
            and anchor[0] == "top"
            and len(rows) == 1
            and rows[0][1] == "후면"
            and i + 1 < len(out)
        ):
            prev, prior = fixed[-1]
            nxt, after = out[i + 1]
            back = rows[0][0]
            if (
                prev
                and nxt
                and prev[0] == nxt[0] == "top"
                and len(after) == 1
                and after[0][1] == "정면"
                and prior[0][1] == "정면"
                and len(prior) > 1
                and all(r == "세부" for _, r in prior[1:])
                and consecutive(prior[-1][0], back)
                and consecutive(back, after[0][0])
                and np.linalg.norm(anchor[1] - prev[1])
                < np.linalg.norm(anchor[1] - nxt[1])
            ):
                fixed[-1] = (prev, prior + rows)
                continue
        fixed.append((anchor, rows))
    return fixed


def candidate_links(groups, shots):
    links = {}
    for idx, (anchor, rows) in enumerate(groups):
        if not idx or not anchor or len(rows) != 1 or anchor[0] != "top":
            continue
        prev, prior = groups[idx - 1]
        p, r = rows[0]
        last, side = prior[-1]
        if (
            prev
            and prev[0] == anchor[0]
            and r == "정면"
            and side == "후면"
            and any(role == "정면" for _, role in prior)
            and consecutive(last, p)
            and np.linalg.norm(shots[last][1] - anchor[1]) > 18
        ):
            links[p] = f"{idx:03d}"
    return links


def regroup(groups, flags, log):
    from functools import lru_cache

    cached = lru_cache(maxsize=8)(features)
    full = [[p for p, r in rows if r in ("정면", "후면")][:2] for _, rows in groups]
    revised = [[] for _ in groups]
    for i, (_, rows) in enumerate(groups):
        for p, r in rows:
            target = i
            if r == "세부" and len(groups) > 1:
                try:
                    scores = [
                        (
                            max(
                                (similarity(cached(p), cached(q)) for q in full[j]),
                                default=0,
                            ),
                            j,
                        )
                        for j in range(max(0, i - 1), min(len(groups), i + 2))
                    ]
                    scores.sort(reverse=True)
                    best, j = scores[0]
                    if best >= 12 and best >= 2 * scores[1][0]:
                        if j != i:
                            flags[p] = (
                                f"인접 제품 {j + 1:03d} 유사 · 이동 전 확인 ({best}점)"
                            )
                    elif best < 6:
                        flags[p] = "특징 부족 · 순서 기준"
                    else:
                        flags[p] = "제품 경계 확인"
                except Exception:
                    flags[p] = "비교 실패 · 순서 기준"
            revised[target].append((p, r))
    return [(a, rows) for (a, _), rows in zip(groups, revised) if rows]
