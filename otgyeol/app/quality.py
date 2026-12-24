import numpy as np
import cv2 as cv
from PIL import Image


def tiny582(image):
    mask = (np.asarray(image.getchannel("A")) >= 128).astype("uint8")
    counts = []
    for plane in [mask, 1 - mask]:
        stats = cv.connectedComponentsWithStats(plane, connectivity=8)[2][1:]
        counts.append(
            int(
                np.sum(
                    (stats[:, 4] <= 9)
                    & (stats[:, 0] > 0)
                    & (stats[:, 1] > 0)
                    & (stats[:, 0] + stats[:, 2] < image.width)
                    & (stats[:, 1] + stats[:, 3] < image.height)
                )
            )
        )
    return counts


def proof58(before, after, dst, notes, count):
    from PIL import ImageDraw, ImageFont

    proof = Image.new("RGB", (1200, 966), "#18242e")
    draw = ImageDraw.Draw(proof)
    font = ImageFont.truetype("C:/Windows/Fonts/malgun.ttf", 19)

    def show(pic, x, y, size):
        pic.thumbnail(size)
        proof.paste(pic, (x + (size[0] - pic.width) // 2, y), pic.getchannel("A"))

    for i, (pic, title) in enumerate([(before, "5.8 기준"), (after, "5.8.1 대비별")]):
        draw.text((i * 400 + 18, 10), title, font=font, fill="white")
        show(pic.copy(), i * 400, 48, (397, 583))
    a = np.asarray(before.getchannel("A"))
    x, y, w, h = before.getchannel("A").point(lambda v: 255 if v > 127 else 0).getbbox()
    for j, (label, ratio) in enumerate(
        [("상단", 0.08), ("옆선", 0.53), ("밑단", 0.95)]
    ):
        cy = int(y + (h - y) * ratio)
        xs = np.flatnonzero(a[cy] > 127)
        cx = int(xs[0]) if len(xs) else x
        draw.text((805, 8 + j * 210), label + "  이전 / 이후", font=font, fill="white")
        for k, pic in enumerate((before, after)):
            show(
                pic.crop((cx - 97, cy - 81, cx + 97, cy + 81)),
                803 + k * 197,
                43 + j * 210,
                (194, 162),
            )
    # Look for the two open spaces between sleeve and torso.
    mid = (x + w) // 2
    gaps = []
    for sign in (-1, 1):
        found = None
        for row in range(int(y + 0.32 * (h - y)), int(y + 0.93 * (h - y)), 5):
            line = a[row, mid::sign] > 127
            cuts = np.flatnonzero(line[1:] != line[:-1])
            if (
                line[0]
                and len(cuts) >= 3
                and cuts[0] > 0.12 * (w - x)
                and cuts[1] - cuts[0] > 9
                and cuts[2] - cuts[1] > 0.035 * (w - x)
            ):
                found = (mid + sign * int(cuts[0]), row)
                break
        gaps.append(found)
    if any(gaps) and (not all(gaps) or abs(gaps[0][1] - gaps[1][1]) > 0.095 * (h - y)):
        notes.append("소매 안쪽 비대칭")
    hem = []
    for sign in (-1, 1):
        col = mid + sign * int((w - x) * 0.235)
        ys = np.flatnonzero(a[y:h, col] > 127)
        hem.append((col, y + int(ys[-1]) if len(ys) else h))
    if abs(hem[0][1] - hem[1][1]) > 0.035 * (h - y):
        notes.append("밑단 높이 차이")
    for i, (cx, cy) in enumerate([gaps[0] or hem[0], gaps[1] or hem[1], *hem]):
        draw.text(
            (i * 300 + 8, 720),
            ["왼쪽 안쪽", "오른쪽 안쪽", "왼쪽 밑단", "오른쪽 밑단"][i],
            font=font,
            fill="white",
        )
        show(
            after.crop((cx - 145, cy - 100, cx + 145, cy + 100)),
            i * 300 + 4,
            754,
            (290, 200),
        )

    draw.text(
        (15, 646),
        " · ".join(notes) or "자동 경고 없음 · 얇은 원단과 집게 자국은 직접 확인",
        font=font,
        fill="#ffc997",
    )
    draw.text(
        (15, 677),
        dst.stem + "   |   경계 조정 " + str(count) + " px",
        font=font,
        fill="white",
    )
    folder = dst.parent.parent / "누끼검토"
    folder.mkdir(exist_ok=True)
    proof.save(folder / (dst.stem + "_비교.jpg"), quality=95)
