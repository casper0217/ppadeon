import cv2 as cv
import numpy as np
from PIL import Image

def front_preview(im):
    if im.mode!='RGBA':return None
    box=im.getchannel('A').getbbox()
    if not box:return None
    l,t,r,b=box
    scale=(b-t)/1140
    if scale<.35:return None
    W=round((r-l)/scale)
    if not 370<W<1450:return None
    a=np.asarray(im.crop(box).resize((W,1140)))[-135:]
    m=a[:,:,3]>180
    low=134-m[::-1].argmax(0)
    if np.count_nonzero(m[-80:,W//2-45:W//2+45])>4300:return None
    gray=cv.cvtColor(a[:,:,:3],cv.COLOR_RGB2GRAY).astype('f')
    u=np.arange(W)
    y=np.arange(135)[:,None]
    ridge=gray-(np.roll(gray,3,0)+np.roll(gray,-3,0))/2
    score=cv.blur(ridge,(7,1))
    ok=(low-y>=3)&(low-y<=26)&(y>84)&(abs(u-W/2)>46)&m&np.roll(m,3,0)
    v=np.where(ok,score,-100).argmax(0)
    good=(score[v,u]>9)&(v>0)&(gray[v,u]-gray[np.minimum(v+3,134),u]>10)
    hits=np.where(good)[0]
    limit=np.full(W,135.)
    for g in np.split(hits,np.where((np.diff(hits)>14)|(abs(np.diff(v[hits]))>8))[0]+1):
        if len(g)<55 or np.ptp(g)<95 or np.ptp(v[g])>22:continue
        line=np.interp(u,g,v[g])+1
        active=(abs(u-W/2)>45)&(u>=g[0]-32)&(u<=g[-1]+32)&(low-line<27)
        if np.max(low[g]-line[g])<10:continue
        inner=g[0] if g[0]>W/2 else g[-1]
        sign=1 if inner==g[0] else -1
        points=inner-sign*np.arange(1,40)
        anchors=points[low[points]<line[inner]-9]
        if len(anchors):
            anchor=anchors[0]
            span=abs(anchor-inner)
            blend=np.clip(sign*(inner-u)/span,0,1)
            line-=blend**1.45*min(21,line[inner]-low[anchor])
            active|=(blend>0)&(blend<1)&(low-line<40)
        limit[active]=np.minimum(limit[active],line[active])
    if limit.min()==135:return None
    arr=np.array(im)
    h=round(135*scale)
    limit=cv.GaussianBlur(limit[None],(9,1),1.7)[0]
    edge=cv.resize(limit.astype('f')[None],(r-l,1))*h/135
    alpha=np.clip(edge-np.arange(h)[:,None]+.5,0,1)
    arr[b-h:b,l:r,3]=np.minimum(arr[b-h:b,l:r,3],alpha*255)
    return Image.fromarray(arr)

