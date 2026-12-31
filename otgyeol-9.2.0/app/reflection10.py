"""Read-only second pass for hardware and weak pin reflections."""
import re
import cv2 as cv
import numpy as np

def ridge(image,text):
    point=re.fullmatch(r'핀 근거 약함 · (주변에도 비슷한 밝기 분포|주변 무늬·반사|독립된 원형 밝은 점 미확인) [(](\d+), (\d+)[)]',text)
    if not point or image.mode!='RGBA':return False
    x,y=map(int,point.groups()[1:])
    s=max(.5,image.width/3333)
    r=round(50*s)
    if x<r or y<r or x+r>=image.width or y+r>=image.height:return False
    p=np.asarray(image.crop((x-r,y-r,x+r+1,y+r+1)))
    g=cv.cvtColor(p,cv.COLOR_RGBA2GRAY)
    alpha=p[:,:,3]
    d=np.hypot(*np.ogrid[-r:r+1,-r:r+1])/s
    if alpha[r,r]<225:return False
    ring=g[(d>10)&(d<26)&(alpha>180)]
    if len(ring)<620*s*s:return False
    base=float(np.median(ring))
    peak=float(np.percentile(g[d<=3],85))
    if peak-base<27:return False
    cy,cx=np.unravel_index(np.argmax(g*((d<4)&(alpha>160))),g.shape)
    spans=[]
    for fraction in (.18,.32,.5,.68):
        _,labels,stats,_=cv.connectedComponentsWithStats(np.uint8((g>base+(peak-base)*fraction)&(alpha>160)))
        k=labels[cy,cx]
        if not k:return False
        # Never bypass a separate round spot near the candidate.
        for key in np.unique(labels[d<4]):
            if not key:continue
            _,_,w,h,n=stats[key]
            if 3*s<=min(w,h) and max(w,h)<26*s and min(w,h)>.72*max(w,h) and n>.47*w*h:return False
        _,_,w,h,n=stats[k]
        spans.append((max(w,h)/s,max(w,h)/min(w,h)))
    return bool(spans[0][0]>=35 and spans[1][0]>=24 and
                sum(length>=15 and ratio>=1.45 for length,ratio in spans)>=3)

def metal(image,info):
    if not info or info.get('holes')!=[] or image.mode!='RGBA':return False
    l,t,r,b=info['box']
    if not (0<=l<r<=image.width and 0<t<b<=image.height and t>.48*image.height
            and abs((r+l)/2-image.width/2)<image.width*.12):return False
    h=b-t
    if h<4 or r-l<4:return False
    region=np.asarray(image.crop((l,t-h,r,b)))
    a=region[:,:,3]>150
    g=cv.cvtColor(region,cv.COLOR_RGBA2GRAY)
    # Verify that the metal itself touches the garment above, not just a
    # neighboring strip of fabric in a larger verification window.
    _,labels,stats,_=cv.connectedComponentsWithStats(a.astype(np.uint8))
    for k in np.unique(labels[0]):
        if not k:continue
        m=labels[h:]==k
        if m.sum()<max(20,.15*m.size) or not m[int(.7*h):].any():continue
        if np.mean(g[h:][m]>145)>.08 and np.percentile(g[h:][m],90)-float(np.percentile(g[h:][m],10))>38:
            return True
    return False
