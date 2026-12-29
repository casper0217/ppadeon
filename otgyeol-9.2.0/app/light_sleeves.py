"""Check pale yellow shirts against the camera image, independently of AI alpha."""
import cv2 as cv
import numpy as np
from PIL import Image, ImageOps


def reference(source):
    with Image.open(source) as raw:
        if not 0.58 < raw.width / raw.height < 0.76:
            return None
        raw.draft('RGB', (1400, 2100))
        small = __import__('landscape912').upright(raw).convert('RGB').resize((1400, 2100))
    rgb = np.asarray(small, dtype=np.float32)
    red, green, blue = cv.split(rgb)
    contrast = cv.GaussianBlur(2 * green - red - blue, (7, 7), 0)
    body = contrast[650:1200, 520:880]
    if np.median(body) < 17 or np.median(green[650:1200, 520:880]) < 170:
        return None
    if np.mean(contrast[:240] > 16) > .08:
        return None
    edges, _ = cv.findContours((contrast > 16).astype('uint8'), cv.RETR_EXTERNAL,
                               cv.CHAIN_APPROX_SIMPLE)
    if not edges:
        return None
    outline = max(edges, key=cv.contourArea)
    x, y, w, h = cv.boundingRect(outline)
    if not (45 < x < 300 and 1100 < x+w < 1355 and 180 < y < 600
            and 1250 < y+h < 1840 and .18 < cv.contourArea(outline)/contrast.size < .48):
        return None
    mask = np.zeros(contrast.shape, np.uint8)
    cv.drawContours(mask, [outline], -1, 255, -1)
    mask = cv.medianBlur(mask, 7)
    if np.mean(mask[650:1200, 520:880] > 0) < .95:
        return None
    return mask


def compare(mask, image):
    alpha = np.asarray(image.getchannel('A').resize((1400, 2100)))
    interior = cv.erode(mask, np.ones((23, 23), np.uint8)) > 0
    losses = []
    for label, side in [('왼쪽', slice(0, 360)), ('오른쪽', slice(1040, 1400))]:
        region = interior[720:1560, side]
        if region.sum() < 34000:
            return [], False
        opacity = alpha[720:1560, side][region].mean() / 255
        if opacity < .78:
            losses.append(label)
    outside = cv.dilate(mask, np.ones((65, 65), np.uint8)) == 0
    safe = (np.mean(alpha[650:1200, 520:880]) > 220 and
            np.count_nonzero(outside & (alpha > 160)) < .015 * interior.sum())
    return losses, safe


def check(source, image, repair=False):
    mask = reference(source)
    if mask is None:
        return image, ''
    sides, safe = compare(mask, image)
    if not sides:
        return image, ''
    message = '·'.join(sides) + ' 소매 손실 의심'
    if repair and safe:
        with Image.open(source) as raw:
            candidate = __import__('landscape912').upright(raw).convert('RGB')
        if candidate.size == image.size:
            candidate.putalpha(Image.fromarray(mask).resize(image.size, Image.Resampling.BILINEAR))
            # Preserve the smoother AI collar when both masks agree on its placement.
            original = np.asarray(image.getchannel('A').resize((1400,2100)))
            y,x = np.nonzero(mask)
            top = int(y.min())
            band = np.s_[top:top+135, 480:920]
            if np.mean(np.abs(original[band].astype(float)-mask[band])) < 22:
                yy,xx = np.ogrid[:2100,:1400]
                fade = np.clip((top+140-yy)/42,0,1)*np.clip((250-abs(xx-700))/45,0,1)
                fade *= (yy>=top-12)
                weight = Image.fromarray((fade*255).astype('uint8')).resize(image.size)
                candidate.paste(image,mask=weight)
            if not compare(mask, candidate)[0]:
                return candidate, message + ' → 원본 색상 기준 재분리 · 깃과 소매 확인'
    return image, message + ' · 원본 대조 확인'
