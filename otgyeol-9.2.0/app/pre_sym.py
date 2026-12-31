"""Estimate symmetry on an opaque studio photograph before any neural matte."""
import cv2 as cv
import numpy as np
from PIL import Image
import studio,natural_fit

def smooth(x,s):
    return cv.GaussianBlur(np.asarray(x,'f')[None],(0,1),s)[0]
def ease(x):
    x=np.clip(x,0,1)
    return x*x*(3-2*x)

def pants(a,pic,wood,back=False):
    if not wood or len(studio.waist(pic,a,wood))!=2:return None
    l,t,w,h=cv.boundingRect(a)
    H,W=a.shape
    row=np.arange(H,dtype='f')
    x=np.arange(W,dtype='f')
    q=(row-t)/h
    left=a.argmax(1)
    right=W-1-a[:,::-1].argmax(1)
    mid=(left+right)*.5
    valid=(q>.033)&(q<.944)&((right-left)>w*.43)
    if valid.sum()<h*.86:return None
    idx=np.where(valid)[0]
    center=smooth(np.interp(row,idx,mid[idx]),h*.024)
    mask=a.copy()
    u=a.argmax(0)
    ok=(u>=t)&(u<t+.068*h)
    band=(q>.038)&(q<.055)
    ok&=(x>np.median(left[band])+.027*w)&(x<np.median(right[band])-.027*w)
    for cx,cy,slope,r in studio.clips(pic,wood):
        ok[cx-r-6:cx+r+7]=False
    if ok.sum()<w*.27:return None
    # Ignore the thin metal crossbar above dark fabric. Require a continuous
    # run of cloth, then interpolate across the two clips.
    gray=cv.cvtColor(pic,cv.COLOR_RGB2GRAY)
    tone=np.median(gray[t+round(.095*h):t+round(.15*h),int(W*.42):int(W*.58)])
    if tone<110:
        dark=(gray<min(145,tone+56)).astype('uint8')
        dark[:t-6]=0
        solid=cv.morphologyEx(dark,cv.MORPH_OPEN,np.ones((17,3),'uint8'))
        v=solid.argmax(0)
        ok&=(v>=t-5)&(v<t+.056*h)
        if ok.sum()<w*.24:return None
        u=v
    line=smooth(np.interp(x,x[ok],u[ok]),w*.014)
    level=np.median(line[ok])
    if np.ptp(line)>.066*h or np.ptp(center)>.11*w:return None
    # Carry the hanger with the waist. A smooth transition keeps the pockets intact.
    dx=np.broadcast_to(center[:,None]-W/2,a.shape).copy()
    # Sample the waist in source coordinates after translating the centre.
    aligned_line=np.interp(x+center[t]-W/2,x,line).astype('f')
    dy=(1-ease((q-.045)/.27))[:,None]*(aligned_line-level)[None,:]
    y=row[:,None]
    # Use the trouser gap only where two separate legs are visible.
    m=cv.remap(mask,x+dx,y+dy,0)
    half=W//2
    li=half-1-m[:,:half][:,::-1].argmax(1)
    ri=half+m[:,half:].argmax(1)
    split=(q>.50)&(q<.948)&(ri-li>6)&(ri-li<w*.48)
    if split.sum()>h*.03:
        pos=row[split]
        d=smooth(np.interp(row,pos,((li+ri)*.5-half)[split]),h*.022)
        dx+=np.clip(d,-w*.04,w*.04)[:,None]*ease((row-pos[0]+.12*h)/(.15*h))[:,None]*(1-ease((abs(x-half)/w-.09)/.32))
    m=cv.remap(mask,x+dx,y+dy,0)
    hem=H-1-m[::-1].argmax(0)
    good=(hem>t+h*.91)&(hem[::-1]>t+h*.91)&(abs(hem-hem[::-1])<h*.055)
    if good.sum()<.38*w:return None
    delta=smooth(np.interp(x,x[good],((hem-hem[::-1])*.5)[good]),w*.017)
    dy+=ease((q-.65)/.28)[:,None]*delta
    if split.sum()>h*.03 and np.ptp(center)>.033*w:
        from back_hip import _fold
        rectified=cv.remap(pic,x+dx,y+dy,1)
        track=_fold(Image.fromarray(rectified),half,t,h,0)
        if not back and track is not None:
            # A rear view may be labelled front. Only follow a coherent
            # off-axis crease, never a contrasting tie, placket or print.
            core=track[75:290]
            belt=rectified[t+round(.06*h):t+round(.30*h),half-round(.10*w):half+round(.10*w)]
            if (split.sum()<.10*h or np.median(abs(core))<.025*w
                or abs(np.median(core))<.85*np.median(abs(core))
                or np.max(abs(core))>.085*w or np.percentile(belt,99)-np.median(belt)>55):
                track=None
        if track is not None:
            shift=np.interp(q*500,np.arange(len(track)),track)
            fade=ease((q-.04)/.095)*ease((min(.765,float(row[split][0]-t)/h)-q)/.13)
            dx+=((shift*fade)[:,None]*(1-ease((abs(x-half)/w-.035)/.33))).astype('f')
    return dx,dy

def upper(a,kind,front=False):
    l,t,w,h=cv.boundingRect(a)
    H,W=a.shape
    pad=round(.085*max(w,h))
    m=cv.copyMakeBorder(a[t:t+h,l:l+w],pad,pad,pad,pad,cv.BORDER_CONSTANT)
    ratio=600/max(m.shape)
    m=cv.resize(m,None,fx=ratio,fy=ratio,interpolation=0)
    if np.count_nonzero(m!=m[:,::-1])>.28*m.sum():return None
    _,_,X,Y=natural_fit.register(m,m)
    y,x=np.indices(m.shape,dtype='f')
    u,v=natural_fit.part_maps(cv.remap(m,X,Y,0),False)
    fields=[]
    for z,grid in [(X,x),(Y,y)]:
        d=cv.remap(z,u,v.astype('f'),1,borderMode=1)-grid
        d=cv.resize(d/ratio,(w+2*pad,h+2*pad),interpolation=2)
        fields.append(cv.copyMakeBorder(d[pad:pad+h,pad:pad+w],t,H-t-h,l,W-l-w,cv.BORDER_REPLICATE))
    dx,dy=fields
    dx+=l+w/2-W/2
    if kind=='long' and front:
        # Translate the collar and label together. Curving the hanger bar
        # also destroys the straight-line evidence used to remove it.
        row,col=np.ogrid[:H,:W]
        anchor=(t+round(.06*h),W//2)
        weight=(1-ease((abs(col-W/2)/w-.115)/.21))*(1-ease(((row-t)/h-.11)/.19))
        for component in (dx,dy):
            component+=weight*(component[anchor]-component)
    return dx,dy

def rigid_top(im,a,style):
    # One rigid transform for the entire photograph. A tilted torso can be
    # levelled without resampling local folds, sleeve ends or the neckline.
    l,t,w,h=cv.boundingRect(a)
    H,W=a.shape
    m=a[t:t+h]
    y=np.arange(h)/h
    mid=(m.argmax(1)+W-1-m[:,::-1].argmax(1))*.5
    high=np.median(mid[(y>.09)&(y<.21)])
    low=np.median(mid[(y>.68)&(y<.85)])
    angle=np.clip(-np.degrees(np.arctan2(low-high,h*.615)),-3.,3.)
    if abs(angle)<.35:angle=0.
    def score(mask):
        return np.count_nonzero(mask!=mask[:,::-1])/max(1,np.count_nonzero(mask))
    best=None
    for degrees in (0.,angle):
        mat=cv.getRotationMatrix2D((W/2,t+h/2),float(degrees),1)
        mat[0,2]+=W/2-(high+low)/2
        z=cv.warpAffine(a,mat,(W,H),flags=cv.INTER_NEAREST)
        if abs(np.count_nonzero(z)/np.count_nonzero(a)-1)>.001:continue
        value=score(z)
        if best is None or value<best[0]:best=value,mat,degrees
    if best is None or best[0]>=score(a):return im,style+' · 원단 보호'
    value,mat,degrees=best
    mat[:,2]*=im.width/W
    if degrees==0:
        mat[0,2]=round(mat[0,2])
    out=cv.warpAffine(np.asarray(im),mat,im.size,flags=cv.INTER_CUBIC,borderMode=cv.BORDER_REPLICATE)
    return Image.fromarray(out),f'원본 선대칭 · {style} · 원단 보호 · 중심 정렬 {degrees:.1f}도 · 좌우 윤곽 차이 {score(a):.1%} → {value:.1%}'

def fit(im,kind,strength=1.,role=None,product=''):
    if kind not in ('bottom','top','long','vest') or not 1.05<im.height/im.width<1.9:return im,'유형 확인'
    pic,a,k,wood=studio.segment(im)
    if not wood and kind!='bottom':
        import hanger_stage
        guide=hanger_stage.collar(pic,a)
        if guide is not None:a=guide
    l,t,w,h=cv.boundingRect(a)
    H,W=a.shape
    if t<.04*H or h<.38*H or t+h>.974*H or l<10 or l+w>W-10 or abs(l+w/2-W/2)>.1*W:return im,'전체 윤곽 확인'
    if (kind=='bottom')!=(k=='bottom') or k=='waist':return im,'유형 불일치'
    if kind=='top':
        rows=a[t:t+h]
        widths=W-rows.argmax(1)-rows[:,::-1].argmax(1)
        chest=np.median(widths[round(.34*h):round(.48*h)])
        body=np.median(widths[round(.65*h):round(.84*h)])
        short=.63<w/h<1.42 and .46*w<body<.87*w and chest>1.15*body
        if short or '반팔' in product:return rigid_top(im,a,'반팔')
        if '니트' in product or (w/h<.82 and body>.88*w and chest>.80*w):
            return rigid_top(im,a,'니트·긴소매')
    fields=pants(a,pic,wood,role=="후면") if kind=='bottom' else upper(a,kind,role=='정면')
    if fields is None:return im,'기준점 부족'
    dx,dy=fields
    import balance_detail
    style=balance_detail.torso(a,dx,kind) if kind in ('top','vest') else ''
    scale=np.clip(strength,.65,1.05)
    field=np.stack((dx,dy),axis=2).astype('f')*float(scale)
    chosen=balance_detail.choose(a,field,kind=='bottom')
    if chosen is None:
        if kind=='top':return rigid_top(im,a,'상의')
        return im,'부분 대칭 악화 또는 변형 보호'
    field,m,factor=chosen
    if kind=='top':
        # Bound shear as well as total area. A narrow neck can be crushed
        # even when the intersection of the two silhouettes is high.
        grad=np.stack([np.diff(field,axis=axis)[:H-1,:W-1] for axis in (0,1)])
        if np.max(np.abs(grad))>.22 or np.percentile(np.abs(grad),99)>.11:
            return rigid_top(im,a,'상의')
    def err(z):return np.count_nonzero(z!=z[:,::-1])/max(1,z.sum())
    if err(m)>.20 or err(m)>err(a)+.006:return im,'비대칭 디자인 확인'
    w,h=im.size
    src=np.asarray(im)
    out=np.empty_like(src)
    xx=np.arange(w,dtype='f')[None,:]
    for j in range(0,h,192):
        yy=np.arange(j,min(j+192,h),dtype='f')[:,None]
        u,v=np.broadcast_arrays((xx+.5)*(W/w)-.5,(yy+.5)*(H/h)-.5)
        f=cv.remap(field,u,v,1,borderMode=1)
        cv.remap(src,xx+f[:,:,0]*(w/W),yy+f[:,:,1]*(h/H),2,dst=out[j:j+192],borderMode=1)
    return Image.fromarray(out),f'원본 선대칭 · 좌우 윤곽 차이 {err(a):.1%} → {err(m):.1%}'+(' · '+style if style else '')+(' · 강도 조정 '+str(factor) if factor<1 else '')

