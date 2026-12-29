"""Manual, bounded garment repair. Works on straight RGBA, never writes to a."""
import cv2 as cv
import numpy as np

PROTECT = {'keep','logo','button','label','asym'}
REPAIR = {'pin','rod','clip','hanger','mannequin','fabric'}
NAMES = dict(pin='고정핀',rod='촬영봉',clip='집게',hanger='옷걸이',mannequin='마네킹',fabric='원단')


def _ring(mask, radius=3):
    return (cv.dilate(mask.astype('uint8'),np.ones((3,3),'uint8'),iterations=radius)>0)&~mask


def _pin(src,region):
    """Choose a compact light or dark dot nearest the middle of the confirmation."""
    yy,xx=np.where(region)
    cx,cy=xx.mean(),yy.mean()
    side=min(np.ptp(xx)+1,np.ptp(yy)+1)
    gray=cv.cvtColor(src,cv.COLOR_RGBA2GRAY)
    peak=None
    threshold=max(18, .55*abs(float(gray[round(cy),round(cx)])-np.median(gray[region])),float(np.median(np.abs(gray[region].astype(float)-np.median(gray[region]))))*3)
    for sign in (1,-1):
        extreme=((gray.astype('f')-np.median(gray[region]))*sign>threshold)&region
        _,ids,stats,centers=cv.connectedComponentsWithStats(extreme.astype('uint8'))
        for i,(x,y,w,h,n) in enumerate(stats[1:],1):
            d=np.linalg.norm(centers[i]-[cx,cy])
            if d>side*.28 or n<2 or n<.4*w*h or min(w,h)<.48*max(w,h) or max(w,h)>.72*side:
                continue
            score=d-.1*np.sqrt(n) - .08*abs(float(gray[round(centers[i,1]),round(centers[i,0])])-np.median(gray[region]))
            if peak is None or score<peak[0]:peak=(score,ids==i)
    if peak is None:return None
    return region&cv.dilate(peak[1].astype('uint8'),np.ones((3,3),'uint8'),iterations=2).astype(bool)


def _fabric(src,mask,forbid):
    """Compare shifted patches by matching the collar around the removed pixels."""
    rgb=src[:,:,:3]
    hole=mask.astype('uint8')
    repair=hole.copy()
    repair[_ring(mask,4)&forbid]=1
    base=cv.inpaint(rgb,repair,3,cv.INPAINT_NS)
    ring=_ring(mask,4)&~forbid&(src[:,:,3]>240)
    if ring.sum()<12:return base[mask],False
    ry,rx=np.where(ring)
    my,mx=np.where(mask)
    h,w=mask.shape
    dx,dy=int(np.ptp(mx))+7,int(np.ptp(my))+7
    best=None
    for fy,fx in ((0,1),(0,-1),(1,0),(-1,0),(1,1),(-1,-1),(-1,1),(1,-1)):
        for step in (1,1.5,2):
            u,v=int(fx*dx*step),int(fy*dy*step)
            if min(rx.min()+u,ry.min()+v,mx.min()+u,my.min()+v)<0:continue
            if max(rx.max()+u,mx.max()+u)>=w or max(ry.max()+v,my.max()+v)>=h:continue
            if forbid[my+v,mx+u].any() or (src[my+v,mx+u,3]<240).any():continue
            err=np.abs(rgb[ry,rx].astype('f')-rgb[ry+v,rx+u]).mean()
            if best is None or err<best[0]:best=(err,u,v)
    if best is None or best[0]>15:return base[mask],False
    _,u,v=best
    weight=(cv.distanceTransform(hole,cv.DIST_L2,3)[mask]/3).clip(0,1)[:,None]
    return np.rint(base[mask]*(1-weight)+rgb[my+v,mx+u]*weight).astype('uint8'),True


def apply(a,boxes):
    if not isinstance(a,np.ndarray) or a.ndim!=3 or a.shape[2]!=4 or a.dtype!=np.uint8:
        raise ValueError('8비트 RGBA 이미지가 필요합니다.')
    H,W=a.shape[:2]
    out=a.copy()
    protected=np.zeros((H,W),bool)
    touched=np.zeros_like(protected)
    jobs=[];warnings=[]
    for label,x,y,u,v in boxes:
        x,y,u,v=max(0,int(x)),max(0,int(y)),min(W,int(u)),min(H,int(v))
        if x>=u or y>=v:continue
        if label in PROTECT:protected[y:v,x:u]=True
        elif label in REPAIR:jobs.append((label,x,y,u,v))
    for label,x,y,u,v in jobs:
        name=NAMES[label]
        warn=lambda s:warnings.append(f'{name} ({x}, {y}) · {s}')
        w,h=u-x,v-y
        if w*h>min(H*W*.32,2400000):
            warn('범위가 넓어 보류했습니다. 나눠서 지정하세요.');continue
        pad=min(220,max(18,2*min(w,h)+14))
        l,t=max(0,x-pad),max(0,y-pad)
        crop=np.s_[t:min(H,v+pad),l:min(W,u+pad)]
        src=a[crop];dst=out[crop];alpha=src[:,:,3]
        guard=protected[crop]|touched[crop]
        region=np.zeros(alpha.shape,bool);region[y-t:v-t,x-l:u-l]=True
        if (guard&region).any():warn('보호 영역 또는 이미 처리한 영역은 제외했습니다.')
        region &= ~guard
        if not region.any():continue
        if label=='pin':
            found=_pin(src,region)
            if found is None:warn('중심의 핀을 구분하지 못해 보류했습니다. 주변 여백을 포함해 다시 지정하세요.');continue
            region=found
        edge=_ring(region,4)&~guard
        if not edge.any():warn('주변 참조 영역 부족으로 보류했습니다.');continue
        transparent=(alpha[edge]<20).mean()
        inside=region
        if label not in ('fabric','pin'):
            # Exposed equipment is cleared only on a transparent or uniform studio backdrop.
            if transparent>.70:
                inside=region&(alpha>0)
                dst[inside]=0
                touched[crop][inside]=True
                warn('배경과 접하는 제품 외곽을 확인하세요.');continue
            ring=src[edge,:3]
            bg=np.median(ring,axis=0)
            if bg.min()>205 and (np.abs(ring-bg).max(1)<14).mean()>.70:
                inside=region&(alpha>0)
                dst[inside,:3]=np.rint(bg).astype('uint8')
                touched[crop][inside]=True
                warn('밝은 배경과 제품 외곽을 확인하세요.');continue
            if label=='mannequin' or transparent>.04:
                warn('제품 경계와 겹쳐 보류했습니다. 노출된 부분과 원단 부분을 분리하세요.');continue
            warn('가려진 원단 복원 결과와 봉제선을 확인하세요.')
        if (alpha[region]<240).any() or transparent>.04:
            warn('반투명 경계가 있어 원단 복원을 보류했습니다.');continue
        if region.sum()>180000:
            warn('원단 복원 범위가 넓어 보류했습니다.');continue
        data,matched=_fabric(src,region,guard|region)
        dst[region,:3]=data
        touched[crop][region]=True
        if not matched and label!='pin':warn('유사 원단 부족으로 주변 보간을 사용했습니다.')
    return out,warnings
