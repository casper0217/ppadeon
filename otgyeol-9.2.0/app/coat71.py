"""Restore weak opacity on solid black lower coat panels, without moving edges."""
import cv2 as cv
import numpy as np
from PIL import Image


def clean(im):
    if im.mode != 'RGBA':
        return 0
    alpha = im.getchannel('A')
    bounds = alpha.point(lambda v: 255 if v >= 128 else 0).getbbox()
    if not bounds:
        return 0
    l, t, r, b = bounds
    w, h = r - l, b - t
    if w < 400 or h < w * 1.15:
        return 0
    y0 = t + int(.46 * h)
    box = (l, y0, r, b)
    p = np.asarray(im.crop(box))
    a = p[:, :, 3].copy()
    value = p[:, :, :3].max(2)
    solid = ((a >= 205) & (value < 46) &
             ((value - p[:, :, :3].min(2)) < 16)).astype('uint8')
    # Require matched black panels and one reliably opaque reference.
    refs = []
    for x in (.30, .70):
        s = np.s_[int(.21*h):int(.48*h), int((x-.08)*w):int((x+.08)*w)]
        if solid[s].mean() < .85:
            return 0
        refs.append((np.median(a[s]), np.median(value[s])))
    if max(row[0] for row in refs) < 252 or abs(refs[0][1]-refs[1][1]) > 14:
        return 0
    # Keep transparent gaps, narrow details and the outer contour unchanged.
    radius = max(4, round(.005*w))
    core = cv.erode(solid, np.ones((radius*2+1,)*2, 'uint8'),
                    borderType=cv.BORDER_CONSTANT, borderValue=0)
    count, labels, stats, _ = cv.connectedComponentsWithStats(
        (core & (a < 255)).astype('uint8'))
    selected = np.zeros(count, 'uint8')
    for i, (x, y, width, height, area) in enumerate(stats[1:], 1):
        if area < .007*w*h or height < .12*h or width < .06*w:
            continue
        if np.count_nonzero((labels == i) & (a < 245)) > .003*w*h:
            selected[i] = 1
    if not selected.any():
        return 0
    weight = cv.GaussianBlur(selected[labels].astype('float32'), (0, 0), radius*.35)
    weight *= solid
    weight *= np.clip(np.arange(b-y0, dtype='float32')[:,None]/(.09*h), 0, 1)
    out = np.rint(a + (255-a)*weight).astype('uint8')
    changed = int(np.count_nonzero(out != a))
    if changed:
        alpha.paste(Image.fromarray(out), (l, y0))
        im.putalpha(alpha)
    return changed
