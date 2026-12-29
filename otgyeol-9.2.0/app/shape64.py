"""Conservative silhouette matching. Reference side contributes geometry only."""
import cv2 as cv
import numpy as np

PROTECT={'keep','logo','button','label','asym'}
MODES={'shoulder','symmetry','sleeve'}

def _geometry(alpha):
    mask=(alpha>=128).astype('uint8')
    n,labels,stats,_=cv.connectedComponentsWithStats(mask)
    if n<2:return
    i=1+stats[1:,4].argmax()
    x,y,w,h,area=map(int,stats[i])
    if min(w,h)<60 or area<.87*mask.sum() or area>.94*mask.size:return
    m=labels[y:y+h,x:x+w]==i
    left=m.argmax(1)
    right=w-1-m[:,::-1].argmax(1)
    yy=np.arange(h)
    ok=(yy>h*.18)&(yy<h*.88)&(right-left>w*.23)
    if ok.sum()<.32*h:return
    center=(left+right)/2
    axis=round(np.median(center[ok])*2)/2
    slope=np.polyfit(yy[ok],center[ok],1)[0]
    if abs(slope)>.075 or np.percentile(abs(center[ok]-axis),85)>.055*w:return
    mirror=int(axis*2)-np.arange(w)
    both=(mirror>=0)&(mirror<w)
    common=np.count_nonzero(m[:,both]&m[:,mirror[both]])
    if common/(2*area-common)<.82:return
    edges=(left+x,right+x,m.argmax(0)+y,h-1-m[::-1].argmax(0)+y)
    return axis+x,x,y,w,h,edges

def apply(a,boxes):
    """Adjust marked edges only. Use shoulder for top, sleeve for cuff and symmetry for outer sides."""
    H,W=a.shape[:2]
    if a.dtype!=np.uint8 or a.shape!=(H,W,4):raise ValueError('uint8 RGBA required')
    out=a.copy();notes=[];rois=[];guards=[]
    for k,x,y,u,v in boxes:
        r=(max(0,int(x)),max(0,int(y)),min(W,int(u)),min(H,int(v)))
        if r[2]<=r[0] or r[3]<=r[1]:continue
        if k in MODES:rois.append((k,*r))
        elif k in PROTECT:guards.append(r)
    if not rois:return out,notes
    if any(b[0] in ('angle','side') for b in boxes):
        return out,['사선 또는 측면 촬영은 자동 형태 보정을 보류했습니다.']
    geo=_geometry(a[:,:,3])
    if geo is None:return out,['제품 중심축 불확실 · 사선, 비대칭 또는 누끼 상태를 확인하세요. 형태 보정을 보류했습니다.']
    axis,X,Y,w,h,edges=geo
    margin=max(3,int(.032*min(w,h)))
    taken=np.zeros((H,W),bool)
    for k,x,y,u,v in rois:
        kind={'shoulder':'어깨','symmetry':'측면','sleeve':'소매 끝'}[k]
        if min(u-x,v-y)<12:
            notes.append(kind+' 보류 · 여백을 포함해 넓게 선택하세요.');continue
        horizontal=k=='symmetry'
        if horizontal:
            if x<=axis<u:
                notes.append('측면 보류 · 한쪽만 선택하세요.');continue
            idx=np.arange(y,v)-Y
            ok=(idx>=0)&(idx<h)
            rows=idx.clip(0,h-1)
            side=0 if u<=axis else 1
            line=edges[side][rows]
            target=2*axis-edges[1-side][rows]
            ok&=(line>=x)&(line<u)
        else:
            idx=np.arange(x,u)-X
            mirror=int(2*(axis-X))-idx
            ok=(idx>=0)&(idx<w)&(mirror>=0)&(mirror<w)
            line=edges[2 if k=='shoulder' else 3][idx.clip(0,w-1)]
            target=edges[2 if k=='shoulder' else 3][mirror.clip(0,w-1)]
            ok&=(line>=y)&(line<v)
            if k=='shoulder':ok&=(line<Y+.4*h)
        delta=(target-line).astype('f')
        if ok.sum()<6 or np.median(abs(delta[ok]))>margin:
            notes.append(kind+' 보류 · 윤곽이 부족하거나 좌우 차이가 큽니다.');continue
        delta[~ok|(abs(delta)>margin)]=0
        d=cv.GaussianBlur(delta[:,None],(1,0),sigmaX=1,sigmaY=max(1,margin*.12)).ravel()
        # Compute inverse warp maps in strips; never copy opposite side pixels.
        changed=False
        pad=max(5,min(margin*2,min(u-x,v-y)*.25))
        for j in range(y,v,256):
            b=min(j+256,v)
            sy,sx=np.mgrid[j:b,x:u].astype('f')
            taper=np.minimum(np.minimum(sx-x,u-1-sx),np.minimum(sy-y,v-1-sy))
            for l,t,r,q in guards:
                distance=np.maximum(np.maximum(l-sx,sx-r+1),np.maximum(t-sy,sy-q+1))
                taper=np.minimum(taper,distance-margin-2)
            band=line[j-y:b-y,None] if horizontal else line[None,:]
            offset=(sx if horizontal else sy)-band
            disp=d[j-y:b-y,None] if horizontal else d[None,:]
            fade=np.exp(-.5*(offset/max(6,2*margin))**2)
            movement=.72*disp*fade*np.clip(taper/pad,0,1)
            movement=np.clip(movement,-pad*.36,pad*.36)
            sel=(abs(movement)>.08)&~taken[j:b,x:u]
            if not sel.any():continue
            if horizontal:sx-=movement
            else:sy-=movement
            lo=max(0,j-margin-1);hi=min(H,b+margin+1)
            src=a[lo:hi,x:u].astype('f')
            src[:,:,:3]*=src[:,:,3:]/255
            z=cv.remap(src,sx-x,sy-lo,cv.INTER_LINEAR,borderMode=cv.BORDER_REPLICATE)
            z[:,:,:3]*=255/np.maximum(z[:,:,3:],1)
            z=np.rint(z).clip(0,255).astype('uint8')
            sel&=(z[:,:,3]>0)|(a[j:b,x:u,3]>0)
            if np.any(z[sel]!=a[j:b,x:u][sel]):changed=True
            out[j:b,x:u][sel]=z[sel];taken[j:b,x:u][sel]=True
        if not changed:notes.append(kind+' · 보정할 차이가 작거나 보호 영역과 겹쳐 유지했습니다.')
    return out,notes
