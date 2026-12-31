"""Hybrid editing. Classification and manual selections keep their own settings."""
import ctypes,sys
import cv2 as cv
import numpy as np

def enabled():
    return not any(x in sys.argv for x in ('--lite84','--standard84','--baseline'))

def available():
    m=(ctypes.c_ulonglong*8)()
    m[0]=64
    if not ctypes.windll.kernel32.GlobalMemoryStatusEx(m):return 0
    return min(m[2],m[4])/2**30

def risk(rgb,alpha):
    size=(768,max(1,round(768*alpha.shape[0]/alpha.shape[1])))
    a=cv.resize(alpha,size,interpolation=cv.INTER_AREA)
    if rgb.shape[:2]!=size[::-1]:
        rgb=cv.resize(rgb,size,interpolation=cv.INTER_AREA)
    gray=cv.cvtColor(rgb,cv.COLOR_RGB2GRAY)
    edge=cv.morphologyEx((a>.5).astype('uint8'),cv.MORPH_GRADIENT,np.ones((3,3),'uint8'))>0
    near=cv.dilate(cv.Canny(gray,20,60),np.ones((7,7),'uint8'))>0
    weak=1-float(near[edge].mean()) if edge.any() else 1.
    soft=np.count_nonzero((a>.1)&(a<.9))/max(1,int(edge.sum()))
    return dict(weak=round(weak,4),soft=round(float(soft),4),risk=bool(weak>.22 or soft>1.2 or not .04<(a>.5).mean()<.84))

def reason(rgb,alpha,kind,prepared):
    if prepared.startswith('누끼 전 '):return prepared
    if kind in ('vest','long'):return '민소매·긴옷 목선 보호'
    if kind=='bottom':
        import studio
        h,w=alpha.shape
        if studio.hanger(cv.resize(rgb,(1200,round(h*1200/w)),interpolation=cv.INTER_AREA)):
            return '하의 집게 확인'
    # Narrow foreground above a broad neckline, including an attached hook.
    top=cv.resize(alpha,(480,720))[:290,150:330]>.15
    width=top.sum(1)
    broad=np.flatnonzero(width>85)
    if len(broad):
        stop=broad[0]
        if ((width[:stop]>1)&(width[:stop]<60)&top[:stop,55:125].any(1)).sum()>=5:
            return '목 위 고리 후보'
    return ''

def restore(rgb,mask,where):
    """Compare a single LaMa proposal with the existing donor fill, inside the mask only."""
    if not enabled() or np.count_nonzero(mask)<32:return ''
    try:
        import fabric901
        if available()<1.2:return ' · '+where+' LaMa 메모리 부족 · 기존 복원 유지'
        x,y,w,h=cv.boundingRect(np.uint8(mask))
        extent=min(*mask.shape,max(512,w+64,h+64))
        if extent<96 or max(w,h)>extent:return ' · '+where+' 복원 범위 확인'
        l=int(np.clip(x+(w-extent)//2,0,mask.shape[1]-extent))
        u=int(np.clip(y+(h-extent)//2,0,mask.shape[0]-extent))
        sl=np.s_[u:u+extent,l:l+extent]
        patch=rgb[sl]
        hit=np.uint8(mask[sl]>0)
        if hit.mean()>.2:return ' · '+where+' 복원 범위 확인'
        band=(cv.dilate(hit,np.ones((17,17),np.uint8))>0)&(hit==0)
        if band.sum()<64:return ' · '+where+' 주변 원단 부족'
        pred=fabric901.candidate(cv.resize(patch,(512,512)),cv.resize(hit,(512,512),interpolation=cv.INTER_NEAREST))
        pred=cv.resize(pred,(extent,extent))
        area=hit>0
        color,g=fabric901.quality(patch,band)
        def score(a):
            c,t=fabric901.quality(a,area)
            return np.abs(c.astype(float)-color).mean()+.45*abs(t-g)
        c,t=fabric901.quality(pred,area)
        if (np.max(abs(c-color))<15 and .65*g<t<1.4*g+1 and
            np.abs(pred[area]-patch[area]).mean()<21 and score(pred)+.8<score(patch)):
            weights=np.clip(cv.distanceTransform(hit,cv.DIST_L2,3)[area]/6,0,1)[:,None]
            patch[area]=np.rint(patch[area]*(1-weights)+pred[area]*weights)
            return ' · '+where+' LaMa 국소 복원'
        return ' · '+where+' LaMa 대조 후 기존 원단 유지'
    except Exception as exc:
        return ' · '+where+' LaMa 보류 · 기존 복원 유지 '+type(exc).__name__

def clips(work,patches,a):
    if not enabled():return ''
    k=work.shape[1]/1200
    results=[]
    for l,r,t,b,*_ in patches:
        x0,x1,y0,y1=[round(j*k) for j in (l,r,t,b)]
        if not (0<=x0<x1<=work.shape[1] and 0<=y0<y1<=len(work)):continue
        if x1-x0>512 or y1-y0>512:continue
        x=max(0,(x0+x1)//2-256);y=max(0,(y0+y1)//2-256)
        part=work[y:y+512,x:x+512]
        if part.shape[:2]!=(512,512) or x0<x or y0<y:continue
        mask=np.zeros((512,512),np.uint8)
        inside=cv.resize(np.uint8(a[t:b,l:r]>0),(x1-x0,y1-y0),interpolation=cv.INTER_NEAREST)
        pad=max(3,round(4*k))
        inside[:,:pad]=0;inside[:,-pad:]=0;inside[-round(12*k):]=0
        inside[inside.cumsum(0)<pad]=0
        mask[y0-y:y1-y,x0-x:x1-x]=inside
        results.append(restore(part,mask,'집게'))
    return ''.join(results)
