"""Measurements on the same pre-symmetry grid as the delivered transparent image."""
import numpy as np
import cv2 as cv
from PIL import Image

def regions(raw,alpha):
    import review66
    src=Image.fromarray(raw)
    ref=review66.reference(src)
    if ref is None:return {}
    size=review66.SIZE
    fg=np.asarray(Image.fromarray(alpha).resize(size))>=125
    if fg.sum()<20000:return {}
    rgb=np.asarray(src.resize(size))
    h,w=fg.shape
    inner=cv.erode(ref.astype('uint8'),np.ones((15,15),'uint8'))>0
    missing=inner & ~fg
    bright=(rgb.min(2)>202)&~fg
    # Only exclude external strips with a continuous band of backdrop between
    # the disputed pixels and the actual edge. Keep all ambiguous rows.
    clear=cv.erode(bright.astype('uint8'),np.ones((1,9),'uint8'))>0
    x,y,b,c=cv.boundingRect(np.uint8(fg))
    report={}
    for right in [False,True]:
        flip=slice(None,None,-1) if right else slice(None)
        gap=np.cumsum(clear[:,flip],1)
        edge=fg[:,flip].argmax(1)
        edge[~fg.any(1)]=w//2
        u,v=np.where(missing[:,flip])
        separated=(v<w*.16)&(v<edge[u])&(gap[u,edge[u]]>gap[u,v])
        onside=v<w*.5
        total=int(onside.sum());excluded=int(separated.sum())
        other=(v<w*.5)&(v>=w*.16)
        clean=excluded>=500 and total-excluded<min(420,total*.22) and other.sum()<30 and np.max(v[onside])<w*.15
        if clean:
            report['오른쪽' if right else '왼쪽']=[excluded,total]
    # Count only the actual hem span, not the floor or stand near the sides.
    row=y+int(c*.83)
    if missing[row:,x:x+b].sum()<40 and np.any(fg[row:]) and report:
        report['밑단']=True
    return report

def restored(raw,rgba):
    # Compact neutral dots replaced by opaque local fabric; never edit the image.
    h,w=rgba.shape[:2]
    s=w/3333.
    before=cv.cvtColor(raw,cv.COLOR_RGB2GRAY)
    after=cv.cvtColor(rgba,cv.COLOR_RGBA2GRAY)
    mask=(before>140)&(cv.subtract(before,after)>55)&(rgba[:,:,3]>230)
    _,_,stats,_=cv.connectedComponentsWithStats(mask.astype('uint8'))
    findings=[]
    for x,y,b,c,n in stats[1:]:
        if not (5*s<=min(b,c) and max(b,c)<=20*s and min(b,c)>=.68*max(b,c) and n>.46*b*c):continue
        X=int(x+b//2);Y=int(y+c//2);r=int(max(b,c)*1.8)
        if X<r or Y<r or X+r>=w or Y+r>=h:continue
        sl=np.s_[Y-r:Y+r+1,X-r:X+r+1]
        d=np.hypot(*np.ogrid[-r:r+1,-r:r+1])/max(b,c)
        ring=(d>.78)&(d<1.45)
        if rgba[sl][:,:,3].min()<200:continue
        g=before[sl];f=after[sl]
        if np.median(g[d<.32])<np.percentile(g[ring],96)+55:continue
        if np.percentile(abs(g[ring].astype(float)-f[ring]),90)>6:continue
        if abs(float(np.median(f[d<.4]))-np.median(f[ring]))>22:continue
        if np.percentile(f[d<.45],95)>np.percentile(f[ring],95)+20:continue
        findings.append([X,Y])
    return findings[:12]

def measure(raw,rgba,item):
    info={}
    if item.get('garment',{}).get('kind') in ('top','long','vest'):
        info['regions']=regions(raw,rgba[:,:,3])
    if '핀' in item.get('note',''):
        info['restored']=restored(raw,rgba)
    return info

def separated(msg,rec,item):
    if not rec.get('regional') or msg not in item.get('review66',{}).get('warnings',[]):return False
    if item['checks'].get('원본 대조')!='통과' or item.get('review66',{}).get('changed'):return False
    if item.get('garment',{}).get('kind') not in ('top','long','vest'):return False
    evidence=rec.get('regional',{}).get('regions',{})
    if msg=='밑단·기장 손실 의심':
        return bool(evidence.get('밑단') and not rec.get('side'))
    for side in ['왼쪽','오른쪽']:
        if msg in (side+' 옆선 손실 의심',side+' 소매 손실 의심') and side in evidence:
            return not rec.get('side')
    return False
