"""Paired collar and cuff landmarks for light button-down shirts."""
import cv2 as cv
import numpy as np
from PIL import Image


def landmarks(im):
    alpha = im.getchannel("A").point(lambda v: 255 if v >= 128 else 0)
    box = alpha.getbbox()
    if not box:
        return []
    x, y, X, Y = box
    w, h = X-x, Y-y
    if min(w,h)<300 or not .85<w/h<1.45:
        return []
    mask = np.asarray(alpha.crop(box))>0
    top = mask.argmax(0)
    top[~mask.any(0)] = h
    def tip(f):
        i = int(w*f)
        return i + int(top[i:i+int(.16*w)].argmin())
    l, r = tip(.31), tip(.53)
    c = (l+r)//2
    if not (.13*w<r-l<.31*w and abs(c-w/2)<.055*w and
            max(top[l],top[r])<.045*h and
            .004*h<top[c]-max(top[l],top[r])<.065*h and
            all(.04*h<top[i]<.26*h for i in (int(.22*w),int(.78*w)))):
        return []
    points = []
    def pair(i,j,u,v):
        mid = int(round((u+v)/2))
        points.extend([(x+i,y+int(u),x+i,y+mid),(x+j,y+int(v),x+j,y+mid)])
    pair(l,r,top[l],top[r])
    for i in (int(.22*w), c, int(.78*w)):
        points.append((x+i,y+int(top[i]),x+i,y+int(top[i])))
    bottom = h-1-mask[::-1].argmax(0)
    bottom[~mask.any(0)] = 0
    k = int(.16*w)
    i, j = int(bottom[:k].argmax()), w-k+int(bottom[-k:].argmax())
    if min(bottom[i],bottom[j])<.90*h or abs(bottom[i]-bottom[j])>.05*h:
        return []
    pair(i,j,bottom[i],bottom[j])
    for i in (int(.25*w), c, int(.75*w)):
        points.append((x+i,y+int(bottom[i]),x+i,y+int(bottom[i])))
    return points


def clean(im):
    """Require paired, isolated highlights and a shadow on opaque fabric."""
    if not landmarks(im):
        return 0
    x,y,X,Y = im.getchannel("A").point(lambda v:255 if v>=128 else 0).getbbox()
    w,h = X-x,Y-y
    s = w/2792
    if s<.45:
        return 0
    d = round(22*s)
    pins = []
    for left in (x,X-int(.13*w)):
        t = y+int(.70*h)
        b = np.asarray(im.crop((left,t,left+int(.13*w),y+int(.90*h))))
        g = cv.cvtColor(b,cv.COLOR_RGBA2GRAY)
        diff = g.astype(float)-cv.GaussianBlur(g,(0,0),6*s)
        stats = cv.connectedComponentsWithStats(((diff>12)&(b[:,:,3]>210)).astype('uint8'))[2]
        candidates = []
        for i,j,u,v,n in stats[1:]:
            if not 1*s*s<=n<=32*s*s or max(u,v)>8*s:
                continue
            i,j = int(i+u//2),int(j+v//2)
            if i<d or j<d or i+d>=g.shape[1] or j+d>=g.shape[0]:
                continue
            patch = b[j-d:j+d,i-d:i+d].copy()
            grey = g[j-d:j+d,i-d:i+d]
            m = np.median(grey)
            if patch[:,:,3].min()<240 or m<160 or grey.min()>m-10 or grey.min()<m-80 or grey.std()>13:
                continue
            candidates.append((left+i,t+j,patch))
        if len(candidates)!=1:
            return 0
        pins.extend(candidates)
    if abs(pins[0][1]-pins[1][1])>.04*h:
        return 0
    mask = np.zeros((2*d,2*d),np.uint8)
    cv.circle(mask,(d,d),round(13*s),255,-1)
    for i,j,patch in pins:
        patch[:,:,:3] = cv.inpaint(patch[:,:,:3],mask,max(1,round(3*s)),cv.INPAINT_NS)
        im.paste(Image.fromarray(patch),(i-d,j-d))
    return 2
