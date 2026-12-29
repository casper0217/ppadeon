import numpy as np
import cv2 as cv
from PIL import Image

def clean(im):
    w,h=im.size
    if w<1600:return '핀 검사 해상도 부족 · 확인'
    x0,y0=int(.38*w),int(.28*h)
    box=x0,y0,int(.62*w),int(.52*h)
    a=np.array(im.crop(box))
    chrom=a[:,:,0].astype('f')-a[:,:,2]
    warm=((a[:,:,0]>178)&(chrom>20)).astype('uint8')
    _,lab,stats,_=cv.connectedComponentsWithStats(warm)
    tracks=[i for i,(x,y,b,l,n) in enumerate(stats) if i and y<8 and .05*h<l<.23*h and .005*w<n/l<.022*w]
    if len(tracks)!=2:
        points=ribbon(im)
        if points:return '리본 핀 2곳 복원 확인 '+' '.join(map(str,points))
        return '끈 두 개 미확인 · 원본 유지'
    edits=[]
    for i in tracks:
        x,y,b,l,n=stats[i]
        width=np.median((lab[l-100:l-25,x:x+b]==i).sum(1))
        if not 20<width<85:return '끈 폭 확인 · 원본 유지'
        radius=round(width*.32)
        region=(lab==i).astype('uint8')
        solid=cv.morphologyEx(region,cv.MORPH_CLOSE,cv.getStructuringElement(cv.MORPH_ELLIPSE,(2*radius+1,)*2))
        dist=cv.distanceTransform(solid,cv.DIST_L2,5)
        spots=((chrom<28)&(dist>width*.17)&(a[:,:,0]>110)).astype('uint8')
        _,_,ss,cent=cv.connectedComponentsWithStats(spots)
        candidates=[]
        for idx,(u,v,bw,bh,num) in enumerate(ss[1:],1):
            if not (.026*width**2<num<.19*width**2 and .55<bw/bh<1.9 and num>.43*bw*bh):continue
            cx,cy=np.rint(cent[idx]).astype(int)
            if not .48*width<l-cy<2.9*width or dist[cy,cx]<radius*.94:continue
            r=radius
            if cx<r or cx+r>=a.shape[1] or cy<4*r:continue
            yy,xx=np.ogrid[-r:r+1,-r:r+1]
            rr=np.hypot(yy,xx)/r
            target=chrom[cy-r:cy+r+1,cx-r:cx+r+1]
            if np.median(target[(rr>.66)&(rr<.93)])-np.median(target[rr<.32])<13:continue
            sy=cy-round(2.6*r)
            cols=np.flatnonzero(lab[sy]==i)
            if not len(cols):continue
            sx=round(float(np.median(cols)))
            if dist[sy,sx]<r or sx<r or sx+r>=a.shape[1]:continue
            patch=a[sy-r:sy+r+1,sx-r:sx+r+1].copy()
            if (chrom[sy-r:sy+r+1,sx-r:sx+r+1][rr<.9]<27).mean()>.03:continue
            candidates.append((cx,cy,r,patch,np.clip((1-rr)*4,0,1)[:,:,None]))
        if not candidates:continue
        if len(candidates)!=1:return '핀 후보 불확실 · 원본 유지 확인'
        edits+=candidates
    if not edits:return "끈 핀 미확인 · 원본 유지 확인"
    if len(edits)==2 and abs(edits[0][0]-edits[1][0])<.025*w:return '핀 위치 확인 · 원본 유지'
    for x,y,r,patch,weight in edits:
        orig=a[y-r:y+r+1,x-r:x+r+1]
        im.paste(Image.fromarray(np.rint(orig*(1-weight)+patch*weight).astype('uint8')),(x0+x-r,y0+y-r))
    return f'끈 핀 후보 {len(edits)}곳 복원 확인 '+' '.join(f'({x0+x},{y0+y})' for x,y,*_ in edits)
def ribbon(im):
    """Two thin light ribbons against a darker waist, each with one neutral pin head."""
    w,h=im.size
    if w<1600:return []
    x0,y0=int(.36*w),int(.24*h)
    a=np.array(im.crop((x0,y0,int(.64*w),int(.53*h))))
    red=a[:,:,0].astype('int16')
    chrom=red-a[:,:,2]
    scale=w/3333
    _,_,stats,cent=cv.connectedComponentsWithStats(((chrom<27)&(red>140)).astype('uint8'))
    bright=cv.morphologyEx(((red>181)&(chrom>18)).astype('uint8'),cv.MORPH_CLOSE,np.ones((9,9),'uint8'))
    if len(stats)>2500:return []
    found=[]
    for (x,y,b,d,n),(fx,fy) in zip(stats[1:],cent[1:]):
        if not (18*scale**2<n<160*scale**2 and .56<b/d<1.7 and n>.44*b*d):continue
        cx,cy=round(fx),round(fy)
        if min(cx,a.shape[1]-cx,cy,a.shape[0]-cy)<int(150*scale):continue
        def segment(row):
            run=bright[row]
            cols=np.flatnonzero(run==0)
            left=cols[cols<cx];right=cols[cols>cx]
            if not len(left)*len(right):return None
            lo,hi=left[-1],right[0]
            if not 23*scale<hi-lo<66*scale or abs(cx-(lo+hi)/2)>12*scale:return None
            return int((lo+hi)//2)
        trace=[segment(cy+round(j*scale)) for j in (-43,-50,-32,19,30,120,139)]
        if None in trace[:5] or any(z is not None for z in trace[5:]):continue
        if max(trace[:5])-min(trace[:5])>28*scale:continue
        r=round(14*scale)
        sx,sy=trace[2],cy-round(32*scale)
        yy,xx=np.ogrid[-r:r+1,-r:r+1]
        rr=np.hypot(xx,yy)/r
        donor=a[sy-r:sy+r+1,sx-r:sx+r+1].copy()
        if np.percentile(donor[:,:,0][rr<.87],5)<178:continue
        if np.median(chrom[cy-r:cy+r+1,cx-r:cx+r+1][rr>.8])-np.mean(chrom[y:y+d,x:x+b])<7:continue
        # Follow the offset shadow, then match the weave around the defect.
        local=red[cy-r:cy+r+1,cx-r:cx+r+1]
        shadow=(local<np.median(donor[:,:,0])-28)&(rr<.94)
        if shadow.sum()>10*scale**2:
            dy,dx=np.mean(np.argwhere(shadow)-r,axis=0)
            cx+=round(np.clip(dx,-4*scale,4*scale))
            cy+=round(np.clip(dy,-5*scale,5*scale))
        orig=a[cy-r:cy+r+1,cx-r:cx+r+1].astype('f')
        edge=np.maximum(abs(xx),abs(yy))/r
        ring=(rr>.82)&(orig[:,:,0]>180)
        if ring.sum()<.23*ring.size:return []
        best=None
        for delta in range(round(25*scale),round(66*scale)):
            row=cy-delta
            mid=segment(row)
            if mid is None:mid=trace[2]
            for col in range(mid-3,mid+4):
                tile=a[row-r:row+r+1,col-r:col+r+1].astype('f')
                if np.percentile(tile[:,:,0][rr<.88],5)<170:continue
                diff=(orig-tile)[ring]
                bias=np.median(diff,axis=0)
                cost=np.mean(np.minimum(np.abs(diff-bias),16))+.15*np.mean(abs(bias))
                if best is None or cost<best[0]:
                    best=(cost,np.clip(tile+np.clip(bias,-7,7),0,255))
        if best is None or best[0]>12:return []
        donor=best[1].copy()
        speck=(donor[:,:,0]<174)&(rr<.76)
        donor[speck]=cv.medianBlur(donor,5)[speck]
        weight=np.clip((1-.65*edge-.35*rr)*4,0,1)
        weight*=weight*(3-2*weight)
        weight*=np.maximum(rr<.76,np.clip((donor[:,:,0]-164)/18,0,1))
        found.append((cx,cy,r,donor,weight[:,:,None]))
    if len(found)!=2 or not min(f[0] for f in found)<.14*w<max(f[0] for f in found):return []
    points=[]
    for x,y,r,p,weight in found:
        orig=a[y-r:y+r+1,x-r:x+r+1]
        im.paste(Image.fromarray(np.rint(orig*(1-weight)+p*weight).astype('uint8')),(x0+x-r,y0+y-r))
        points.append((x0+x,y0+y))
    return points






