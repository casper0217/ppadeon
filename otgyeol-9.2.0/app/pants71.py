"""Paired contour landmarks for upright, separated trouser legs."""
import numpy as np
import cv2


def landmarks(im):
    mask = np.asarray(im.getchannel("A")) > 127
    n, labels, stats, _ = cv2.connectedComponentsWithStats(mask.astype("uint8"))
    if n < 2:
        return []
    k = 1 + np.argmax(stats[1:, 4])
    x, y, w, h, area = map(int, stats[k])
    if min(w, h) < 100 or not .32 < w / h < 1.05 or area < .38*w*h:
        return []
    m = labels[y:y+h, x:x+w] == k

    def spans(j):
        edges = np.flatnonzero(np.diff(m[j], prepend=False, append=False))
        return [(int(a), int(b-1)) for a,b in edges.reshape(-1,2) if b-a > .08*w]

    rows = [int(t*h) for t in (.04,.12,.25,.4,.55,.7,.81,.9,.94)]
    bounds = [spans(j) for j in rows]
    if any(not s for s in bounds) or any(len(s)!=2 for s in bounds[-2:]):
        return []
    mid = [(s[0][0]+s[-1][1])/2 for s in bounds]
    cx = float(np.median(mid))
    if max(abs(v-cx) for v in mid) > .07*w:
        return []
    pts = []

    def pair(a,b,u,v):
        if abs(a+b-2*cx) > .13*w or abs(u-v) > .06*h:
            return False
        d = cx-(a+b)/2
        pts.extend([(x+a,y+u,x+a+d,y+(u+v)/2),
                    (x+b,y+v,x+b+d,y+(u+v)/2)])
        return True

    for j,s in zip(rows,bounds):
        pair(s[0][0],s[-1][1],j,j)
        if len(s)==2 and j>.6*h:
            if not pair(s[0][1],s[1][0],j,j):
                return []
    a,b = bounds[0][0][0]+int(.02*w), bounds[0][-1][1]-int(.02*w)
    if b-a < .35*w or not m[rows[0],a] or not m[rows[0],b]:
        return []
    if not pair(a,b,int(m[:,a].argmax()),int(m[:,b].argmax())):
        return []
    (l,i),(r,o) = bounds[-1]
    if min(i-l,o-r)<.19*w or not i<cx<r:
        return []
    for t in (.045,.35,.65,.955):
        a,b = round(l+t*(i-l)),round(o-t*(o-r))
        u,v = [h-1-int(m[::-1,c].argmax()) for c in (a,b)]
        if not pair(a,b,u,v):
            return []
    for j in range(rows[-2],int(.48*h),-1):
        s = spans(j)
        if len(s)==1:
            if j > .86*h:
                return []
            pts.append((x+gap,y+j,x+cx,y+j))
            return pts
        if len(s)!=2:
            return []
        gap = (s[0][1]+s[1][0])/2
        if abs(gap-cx)>.07*w:
            return []
    return []
