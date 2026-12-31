"""Recheck only point-like pin warnings against the final transparent image."""
import re
import numpy as np
import cv2 as cv

POINT=re.compile(r'핀 후보(?: 확인)? \((\d+),\s*(\d+)\)')
SOFT='핀 근거 약함'
def classify(image,x,y,aligned=False):
    # An isolated round highlight must be contrasted against the surrounding
    # fabric. Long connected ridges and transparent margins are poor support.
    s=max(.5,image.width/3333)
    r=round(32*s)
    if not (r<=x<image.width-r and r<=y<image.height-r):return None
    patch=np.asarray(image.crop((x-r,y-r,x+r+1,y+r+1)))
    g=cv.cvtColor(patch,cv.COLOR_RGBA2GRAY)
    alpha=patch[:,:,3]
    yy,xx=np.ogrid[-r:r+1,-r:r+1]
    d=np.hypot(xx,yy)/s
    center=(d<=3)&(alpha>=160)
    ring=(d>=12)&(d<=21)&(alpha>=180)
    if not center.any() or ring.sum()<20:return '외곽 경계'
    peak=float(np.percentile(g[center],90))
    base=float(np.median(g[ring]))
    contrast=peak-base
    middle=float(np.median(g[center]))
    high=float(np.percentile(g[ring],98))
    # A weave or continuous reflection repeats the same brightness nearby.
    distinct=middle-high>=30 or (high-base<16 and peak-high>=26)
    # A ridge broadens into a crease at lower contrast. Only weaken
    # connected, elongated reflections; retain isolated heads on dark fabric.
    if aligned and distinct and middle-base>35 and np.min(alpha[d<=10])>195:
        elongated=0
        for ratio in (.25,.39):
            _,lab,stats,_=cv.connectedComponentsWithStats(np.uint8(g>base+ratio*(middle-base)))
            k=lab[r,r]
            if not k:continue
            _,_,u,v,n=stats[k]
            if max(u,v)>28*s and max(u,v)>1.6*min(u,v):elongated+=1
        if elongated==2 and high-base>20 and middle<200:return '길게 이어지는 반사광'
    for f in (.35,.6):
        threshold=base+max(18,contrast*f)
        _,labels,stats,_=cv.connectedComponentsWithStats(((g>threshold)&(alpha>=150)).astype('uint8'))
        for k in np.unique(labels[center]):
            if not k:continue
            a,b,w,h,n=stats[k]
            if min(w,h)<3*s or max(w,h)>24*s or min(w,h)<.58*max(w,h) or n<.45*w*h:continue
            if distinct and contrast>=32 and np.mean(g[ring]>threshold)<.26:return None
    if not distinct and high-base>=16:return "주변에도 비슷한 밝기 분포"
    if np.mean(alpha[d<12]<160)>.10:return '외곽 경계'
    if np.std(g[ring])>=15:return '주변 무늬·반사'
    return '독립된 원형 밝은 점 미확인'

def assess(image,messages,aligned=False):
    if image.mode!='RGBA':raise ValueError('투명 이미지 필요')
    other=[];points=[]
    for text in messages:
        m=POINT.fullmatch(text)
        if not m:other.append(text);continue
        x,y=map(int,m.groups())
        why=classify(image,x,y,aligned)
        points.append((x,y,why,text))
    # Prefer stronger evidence when both detectors flag one location.
    kept=[]
    for x,y,why,text in sorted(points,key=lambda p:bool(p[2])):
        if any((x-u)**2+(y-v)**2<=(max(3,image.width*.003))**2 for u,v in kept):continue
        kept.append((x,y))
        other.append(f'{SOFT} · {why} ({x}, {y})' if why else text)
    return other

def refine(root,item,log):
    item.pop("pin_review",None)
    import qa
    from PIL import Image
    messages=item.get('issues',[])
    if not any(POINT.fullmatch(m) for m in messages):return
    try:
        out=item['outputs']
        meta=out.get('png') or out['preview']
        path=qa.inside(root,meta['path'])
        if meta['state']!='성공' or qa.digest(path)!=meta['sha256']:raise ValueError('검수본 변경')
        with Image.open(path) as im:
            ref=item.get('aligned_check') or {}
            aligned=(ref.get('verified') and ref.get('sha256')==meta['sha256'] and not ref.get('warnings')
                     and not item.get('manual_change') and not item.get('inspection_error')
                     and item.get('checks',{}).get('원본 대조')=='통과')
            updated=assess(im,messages,aligned)
            repeated=[m for m in updated if pattern(im,m)]
            import zipper_detail
            loop=bool((item.get('zipper_edit') or {}).get('holes')) and not zipper_detail.verify(im,item)
        item['pin_review']={'pattern':repeated,'loop':loop,'digest':meta['sha256'],'initial':[m for m in messages if POINT.fullmatch(m)],'weak':sum(m.startswith(SOFT) for m in updated)}
        item['issues']=updated
    except Exception as exc:
        log('핀 후보 재검사 보류 · 기존 경고 유지 · '+str(exc)[:90])


def pattern(im,msg):
    # Only discount repeated highlights, never uncertain silhouettes or isolated dots.
    m=re.fullmatch(r'핀 근거 약함 · 주변에도 비슷한 밝기 분포 [(]([0-9]+), ([0-9]+)[)]',msg)
    if not m:return False
    x,y=map(int,m.groups())
    s=max(.5,im.width/3333)
    r=round(24*s)
    patch=np.asarray(im.crop((x-r,y-r,x+r+1,y+r+1)))
    yy,xx=np.ogrid[-r:r+1,-r:r+1]
    d=np.hypot(xx,yy)/s
    if np.min(patch[:,:,3][d<=13])<180:return False
    g=cv.GaussianBlur(cv.cvtColor(patch,cv.COLOR_RGBA2GRAY),(3,3),.7)
    ring=g[(d>=12)&(d<22)&(patch[:,:,3]>=180)]
    peak=float(g[d<=4].max())
    # Test repeated knit highlights against the texture beyond the first ring.
    wide=round(62*s)
    window=np.asarray(im.crop((x-wide,y-wide,x+wide+1,y+wide+1)))
    if window[:,:,3].min()>195:
        texture=cv.GaussianBlur(cv.cvtColor(window,cv.COLOR_RGBA2GRAY),(3,3),.7)
        mid=float(np.median(g[d<=3]))
        _,labels,stats,_=cv.connectedComponentsWithStats(np.uint8(texture>=mid-9))
        sizes=[n for u,v,w,h,n in stats[1:] if 5*s*s<n<260*s*s and max(w,h)<32*s]
        if (len(sizes)>=9 and np.std(ring)>15 and peak<=np.percentile(texture,99.5)+7
            and mid<=np.percentile(texture,92) and np.mean(texture>=mid-9)>.12):
            return True
    if peak>np.percentile(ring,98)+12:return False
    base=float(np.median(ring))
    middle=float(np.median(g[d<=3]))
    for t in (middle-16,peak-28):
        _,labels,stats,_=cv.connectedComponentsWithStats(np.uint8(g>t))
        for k in np.unique(labels[d<=4]):
            if not k:continue
            _,_,w,h,n=stats[k]
            if (labels[d<=4]==k).sum()>=6*s*s and 3*s<=min(w,h) and max(w,h)<=25*s and min(w,h)>=.55*max(w,h) and n>=.42*w*h:return False
    return True
