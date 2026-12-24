import numpy as np
import cv2 as cv
from PIL import Image


def trim_rails(im):
    # Require both an abrupt outward jump and a bright gap behind the spike.
    a = np.array(im)
    h, w = a.shape[:2]
    unit = max(3, round(w * 0.003))
    for side in (a, a[:, ::-1]):
        x = (side[:, :, 3] > 127).argmax(1)
        for i in np.where(np.diff(x) < -1.7 * unit)[0]:
            if not 0.44 * h < i < 0.81 * h or not 3 * unit < x[i] < 0.135 * w:
                continue
            slope = (x[i] - x[i - 8 * unit]) / (8 * unit)
            if not -0.65 < slope < -0.12:
                continue
            left = x[i + 1]
            gap = side[i + 1 : i + 3 * unit, left : x[i], :3].min(2)
            if (gap > 175).mean() < 0.25:
                continue
            end = min(h, i + 35 * unit)
            for j in range(i + 1, end):
                limit = int(x[i] + slope * (j - i))
                if j > i + 4 * unit and limit <= x[j]:
                    break
                if limit <= 0:
                    break
                side[j, :limit, 3] = 0
                side[j, limit, 3] = min(
                    side[j, limit, 3], int(255 * (1 - (x[i] + slope * (j - i) - limit)))
                )
    return Image.fromarray(a)


def edge58(im):
    # Estimate local foreground/background brightness only near the mask boundary.
    alpha = np.array(im.getchannel("A"))
    light = np.asarray(im.convert("L"))
    result = alpha.copy()
    h, w = alpha.shape
    regions = np.zeros((3, 2), int)
    for start in range(0, h, 384):
        lo = max(0, start - 20)
        hi = min(h, start + 404)
        a = alpha[lo:hi]
        y = light[lo:hi].astype("f")
        hard = (a >= 128).astype("uint8")

        def estimate(m):
            m = cv.erode(m, np.ones((7, 7), np.uint8)).astype("f")
            count = cv.blur(m, (25, 25))
            return cv.blur(m * y, (25, 25)) / np.maximum(count, 0.001), count

        fg, n = estimate(hard)
        bg, b = estimate(1 - hard)
        near = cv.morphologyEx(hard, cv.MORPH_GRADIENT, np.ones((5, 5), np.uint8)) > 0
        valid = near & (n > 0.12) & (b > 0.12) & (bg > 155) & (bg - fg > 38)
        target = np.clip((bg - y) / np.maximum(bg - fg, 1), 0, 1) * 255
        delta = np.clip((target - a) * 0.65, -95, 95)
        delta[(a == 255) & (target > 55)] = 0
        delta[(a == 0) & (target < 200)] = 0
        halo = valid & (bg - fg > 75) & (target < 44) & (y >= bg - 9)
        delta[halo] = 0.92 * (target[halo] - a[halo])
        part = slice(start - lo, start - lo + 384)
        result[start : start + 384] = np.rint(
            np.where(valid, a + delta, a)[part]
        ).astype("uint8")
        yy, xx = np.where(
            (
                near
                & (np.abs(target - a - delta) > 150)
                & (bg - fg > 26)
                & (bg > 155)
                & (n > 0.12)
                & (b > 0.12)
            )[part]
        )
        np.add.at(regions, ((yy + start) * 3 // h, xx * 2 // w), 1)
    out = im.copy()
    out.putalpha(Image.fromarray(result))
    notes = []
    for j, label in enumerate(["상단", "중간 옆선", "하단"]):
        if regions[j].max() > max(75, h * 0.045):
            notes.append(label + " 경계 확인")
    if np.any(alpha[[0, -1]]) or np.any(alpha[:, [0, -1]]):
        notes.append("프레임 접촉")
    return out, notes, int(np.count_nonzero(result != alpha))


def adaptive581(base, old, audit=None):
    if audit is None:
        audit = {}
    audit.update(
        dict.fromkeys(
            "band normal geometry samples residual eligible strong blocked changed_inside changed_outside".split(),
            0,
        )
    )
    # Local samples along inward normals, full resolution, RGB untouched.
    a = np.array(old.getchannel("A"))
    m = (np.asarray(base.getchannel("A")) >= 128).astype("uint8")
    rgb = np.asarray(base.convert("RGB"))
    h, w = m.shape
    radius = max(3, min(6, round(w / 800)))
    band = cv.morphologyEx(
        m, cv.MORPH_GRADIENT, np.ones((2 * radius + 1,) * 2, np.uint8)
    )
    yy, xx = np.nonzero(band)
    audit["band"] = len(xx)
    smooth = cv.GaussianBlur(m.astype("f"), (0, 0), radius)
    dx = cv.Sobel(smooth, cv.CV_32F, 1, 0)[yy, xx]
    dy = cv.Sobel(smooth, cv.CV_32F, 0, 1)[yy, xx]
    del smooth
    length = np.hypot(dx, dy)
    dx /= np.maximum(length, 0.001)
    dy /= np.maximum(length, 0.001)
    stats = [0, 0, 0, 0]
    for start in range(0, len(xx), 100000):
        sl = slice(start, start + 100000)
        x, y = xx[sl], yy[sl]
        ok = length[sl] > 0.18
        audit["normal"] += int((ok).sum())

        def sample(k):
            u = np.clip(np.rint(x + k * radius * dx[sl]).astype(int), 0, w - 1)
            v = np.clip(np.rint(y + k * radius * dy[sl]).astype(int), 0, h - 1)
            ok[:] &= m[v, u] == int(k > 0)
            return rgb[v, u].astype("f")

        f, g, b, c = map(sample, (2, 3.5, -2, -3.5))
        audit["geometry"] += int((ok).sum())
        norm = lambda z: np.sqrt(np.mean(z * z, axis=1))
        ok &= (norm(b - c) < 9) & (norm(f - g) < 19) & (b.min(1) > 145)
        audit["samples"] += int((ok).sum())
        v = (f + g - b - c) * 0.5
        contrast = norm(v)
        d = rgb[y, x].astype("f") - (b + c) * 0.5
        t = np.clip((d * v).sum(1) / np.maximum((v * v).sum(1), 1), 0, 1)
        ok &= norm(d - t[:, None] * v) < 13
        audit["residual"] += int((ok).sum())
        high = ok & (contrast >= 85)
        medium = (
            ok
            & (contrast >= 48)
            & (contrast < 85)
            & (norm(f - g) < 10)
            & (norm(b - c) < 5)
        )
        prev = a[y, x].astype("f")
        audit["eligible"] += int((high | medium).sum())
        target = 255 * t
        # Keep ambiguous edges and limit any extension beyond the existing mask.
        strong = high & ((t < 0.12) | (t > 0.88))
        audit["strong"] += int((strong).sum())
        change = np.where(
            strong, 0.95, np.where(high, 0.58, np.where(medium, 0.32, 0))
        ) * (target - prev)
        change = np.clip(change, np.where(high, -225, -45), np.where(high, 65, 30))
        change[prev == 0] = 0
        audit["blocked"] += int(((prev == 0) & (high | medium)).sum())
        change[(prev == 255) & (t > 0.16)] = 0
        new = np.rint(prev + change).astype("uint8")
        a[y, x] = new
        audit["changed_outside"] += int(((prev < 128) & (new != prev)).sum())
        audit["changed_inside"] += int(((prev >= 128) & (new != prev)).sum())
        stats[0] += int((high & (new != prev)).sum())
        stats[1] += int((medium & (new != prev)).sum())
        stats[2] += int((new < prev).sum())
        stats[3] += int((new > prev).sum())
    out = old.copy()
    out.putalpha(Image.fromarray(a))
    return out, stats
