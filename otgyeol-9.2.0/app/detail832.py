import numpy as np
import cv2 as cv
from PIL import Image,ImageOps

def trim_pins(a):
    """Confirm scattered heads flanking a light vertical trim on a dark coat."""
    import detect6
    h,w=a.shape[:2]
    if w<1500:return set()
    image=Image.fromarray(a)
    points=[(x,y,r) for x,y,r in detect6.candidates(image)
            if abs(x-w/2)<.081*w and .30*h<y<.94*h]
    if len(points)!=3:return set()
    points.sort(key=lambda p:p[1])
    (x,y,r),(u,v,s),(l,t,b)=points
    if (min(v,t)<.72*h or abs(v-t)>.025*h or abs(l-u)<.07*w
        or (l-w/2)*(u-w/2)>=0 or v-y<.15*h or max(r,s,b)>1.3*min(r,s,b)
        or min(abs(x-u),abs(x-l))<.006*w):return set()
    # Do not treat a button row or a single isolated pearl as equipment.
    for px,py,d in points:
        if detect6.score(image,px,py,d)<.85:return set()
        local=a[py-3*d:py+3*d,px-3*d:px+3*d]
        if local[:,:,3].min()<220 or np.percentile(local[:,:,:3],90)>68:return set()
    for row in (y,(t+v)//2):
        strip=a[row-8:row+8,min(l,u)+2*b:max(l,u)-2*b]
        if np.count_nonzero((strip[:,:,0]>165)&(strip[:,:,3]>190))<16*.012*w:return set()
    return {(px,py) for px,py,_ in points}

def pearls(a,confirmed=()):
    h,w=a.shape[:2]
    scale=w/3333
    g=cv.cvtColor(a,cv.COLOR_RGBA2GRAY)
    n=0
    r=max(5,round(12*scale))
    for l,u in [(int(.045*w),int(.955*w))]:
        top=int(.19*h)
        q=g[top:int(.94*h),l:u]
        v=cv.subtract(q,cv.GaussianBlur(q,(0,0),max(2,5*scale)))
        m=((v>14)&(q>127)).astype('uint8')
        for x,y,dx,dy,size in cv.connectedComponentsWithStats(m)[2][1:]:
            if min(dx,dy)<7*scale or max(dx,dy)>18*scale or abs(dx-dy)>3*scale or size<.56*dx*dy:continue
            X=x+l+dx//2;Y=y+top+dy//2
            patch=a[Y-2*r:Y+2*r+1,X-2*r:X+2*r+1]
            if patch.shape[0]!=4*r+1 or patch.shape[1]!=4*r+1:continue
            yy,xx=np.mgrid[-2*r:2*r+1,-2*r:2*r+1]
            dist=np.hypot(xx,yy)
            if patch[:,:,3][dist>r].min()<180 or patch[2*r,2*r,3]<60:continue
            if abs(X-w/2)<.081*w and patch[2*r,2*r,3]>190:
                if not any(abs(X-px)<=2 and abs(Y-py)<=2 for px,py in confirmed):continue
            ring=patch[:,:,:3][(dist>r)&(dist<1.7*r)]
            core=patch[:,:,:3][dist<.35*r]
            if core.mean()-ring.mean()<32 or np.ptp(core.mean(0))>61 or ring.std(0).mean()>32:continue
            if np.percentile(ring.mean(1),90)>core.mean()-18:continue
            # Use a local sample with the smallest difference around the pin.
            border=(dist>r)&(dist<1.45*r)
            for offsets in ([(3,0),(-3,0),(0,3),(0,-3)],[(3,3),(-3,-3),(-3,3),(3,-3)]):
                best=None
                for vx,vy in offsets:
                    other=a[Y+(vy-2)*r:Y+(vy+2)*r+1,X+(vx-2)*r:X+(vx+2)*r+1]
                    if other.shape!=patch.shape or other[:,:,3].min()<125:continue
                    err=np.abs(other[border,:3].astype(float)-patch[border,:3]).mean()
                    if best is None or err<best[0]:best=err,other.copy()
                if not best or best[0]>20:continue
                mix=np.clip((1.13*r-dist)/(.34*r),0,1)[:,:,None]
                before=patch.copy()
                patch[:,:,:3]=np.rint(patch[:,:,:3]*(1-mix)+best[1][:,:,:3]*mix)
                if abs(X-w/2)>=.081*w or before[2*r,2*r,3]<=190:
                    patch[:,:,3]=np.rint(before[:,:,3]*(1-mix[:,:,0])+best[1][:,:,3]*mix[:,:,0])
                if patch[dist<.35*r,:3].mean()-ring.mean()>25:
                    patch[:]=before
                    continue
                break
            else:
                continue
            n+=1
    return n

def collar(a,src):
    h,w=a.shape[:2];c=w//2
    y=np.argmax(a[:,c,3]>160)
    if not .06*h<y<.31*h:return False
    r=int(.145*w);l=c-r
    t=y-int(.045*h);b=y+int(.039*h)
    raw=src[t:b,l:c+r]
    red,green,blue=raw.astype('int16').transpose(2,0,1)
    cream=(red>185)&(blue>135)&(red-blue>20)&(red-blue<66)&(green>160)
    core=cv.morphologyEx(cream.astype('uint8'),cv.MORPH_CLOSE,np.ones((7,7),np.uint8))
    count,labels,stats,_=cv.connectedComponentsWithStats(core)
    if count<2:return False
    region=labels==1+stats[1:,4].argmax()
    valid=region.sum(0)>w*.006
    if valid.mean()<.42 or not valid[r] or region[:,r].sum()>.035*h:return False
    ix=np.arange(2*r)
    line=np.interp(ix,ix[valid],region.argmax(0)[valid])
    line=cv.GaussianBlur(line[None],(0,1),w*.004)[0]
    end=len(region)-region[::-1].argmax(0)
    if np.median(raw[min(len(raw)-1,end[r]+15),r])>150:return False
    if abs(line[r]+t-y)>.023*h:return False
    # Only restore the pale facing backed by a dark garment.
    old=np.argmax(a[t:b,l:c+r,3]>128,axis=0)
    yy=np.arange(b-t)[:,None]
    zone=a[t:b,l:c+r]

    # Restore only the facing near the silhouette, never the lining or label.
    # Restore missing facing inside the existing silhouette only.
    inside=(zone[:,:,3]>200)&(yy>=old)&(yy<old+.013*h)
    missing=inside&region&(zone[:,:,0]<160)&(abs(ix-r)<.072*w)
    _,parts,stats,_=cv.connectedComponentsWithStats(missing.astype("uint8"))
    if len(stats)<2:return False
    missing=parts==(1+stats[1:,4].argmax())
    if not missing[:,r].any():return False
    if missing.sum()<.00035*h*w:return False
    spread=cv.dilate(missing.astype('uint8'),np.ones((7,7),'uint8'))
    mix=cv.GaussianBlur(spread.astype('f'),(0,0),max(1,w*.0006))
    mix*=np.clip((.079*w-abs(ix-r))/(.008*w),0,1)
    mix*=zone[:,:,3]>0
    zone[:,:,:3]=np.rint(zone[:,:,:3]*(1-mix[:,:,None])+raw*mix[:,:,None])
    return True

def finish(im,src,kind,pins,front=False):
    a=np.array(im)
    notes=''
    if kind=='long':
        with Image.open(src) as f:raw=np.asarray(__import__('landscape912').upright(f).convert('RGB'))
        if raw.shape[:2]==a.shape[:2] and collar(a,raw):notes+=' · 밝은 목둘레 원본 보호 확인'
    import quality841
    candidate=a.copy()
    if quality841.equipment(candidate,True) and not quality841.equipment(candidate):
        a=candidate
        notes+=' · 배경 장비 제거 후 재검사'
    if pins:
        confirmed=trim_pins(a) if front and kind=='long' else ()
        n=pearls(a,confirmed)
        if n:notes+=f' · 원형 핀 {n}곳 보정 확인'
    if not notes:return im,''
    out=Image.fromarray(a);out.info.update(im.info)
    return out,notes


def waist(image,rgb,patches):
    out=np.array(image)
    k=image.width/1200
    count=0
    for l,r,t,b,*_ in patches:
        L,R,T,B=[round(v*k) for v in (l,r,t,b)]
        D=R-L
        if T<40*k or B>=len(out) or L<3*D or R+3*D>=image.width:continue
        top=T-round(25*k)
        roi=out[top:B,:,3]>128
        edge=roi.argmax(0)+top
        pad=max(5,round(4*k))
        y0=np.median(edge[L-pad:L])
        y1=np.median(edge[R:R+pad])
        if min(y0,y1)<=top or abs(y0-y1)>.55*D:continue
        x=np.arange(L,R)
        line=np.linspace(y0,y1,D)
        best=None
        # Match both joins using only the intact fabric on this half.
        for dist in np.arange(D+pad,2*D+pad,max(2,round(2*k))):
            sx=x+(dist if l+r<1200 else -dist)
            sy=edge[sx]
            if sy.min()<=top or np.max(abs(np.diff(sy)))>6*k:continue
            test=np.arange(round(4*k),round(29*k))[:,None]
            cols=np.r_[0:5,D-5:D]
            sample=rgb[test+sy[cols],sx[cols]].astype(float)
            target=rgb[test+line[cols].astype(int),x[cols]].astype(float)
            score=np.mean(abs(sample-target))
            if best is None or score<best[0]:best=(score,sx,sy)
        if not best or best[0]>38:continue
        _,sx,sy=best
        yy=np.arange(top,B)[:,None]
        line+=np.clip(sy-cv.GaussianBlur(sy.astype('f')[None],(0,1),3*k)[0],-k,k)
        dy=np.maximum(yy-line,0)
        tex_y=np.minimum(len(rgb)-1,sy+dy+1.7*k)
        texture=cv.remap(rgb,np.broadcast_to(sx,dy.shape).astype('f'),tex_y.astype('f'),cv.INTER_LINEAR)
        # Keep the waistband stitching continuous across the two clip boundaries.
        if len(patches)==2:
            from studio import align_band
            texture=align_band(rgb,texture,L,R,top,B,k,limit=2*k)
        mix=np.clip(np.minimum(x-L,R-1-x)/(4*k),0,1)*np.clip((B-yy-4*k)/(9*k),0,1)
        zone=out[top:B,L:R]
        # Return to the original gathered fabric promptly below the metal jaws.
        if len(patches)==2:
            mix*=np.clip((B-yy-6*k)/(8*k),0,1)
        mix=np.maximum(mix,np.clip((5*k-dy)/(4*k),0,1))
        zone[:,:,:3]=np.rint(zone[:,:,:3]*(1-mix[:,:,None])+texture*mix[:,:,None])
        zone[:,:,3]=np.clip((yy-line+.5)*255,0,255)
        count+=1
    # Re-anchor a black waistband to the original below thin horizontal rails.
    if len(patches)==2:
        t=max(0,round(min(p[2] for p in patches)*k-32*k))
        b=round(max(p[3] for p in patches)*k)
        gray=cv.cvtColor(rgb[t:b],cv.COLOR_RGB2GRAY)
        if np.median(gray[-12:,image.width//3:2*image.width//3])<54:
            cloth=cv.morphologyEx((gray<76).astype('uint8'),cv.MORPH_OPEN,np.ones((round(5*k)|1,3),np.uint8))
            keep=cloth.sum(0)>18*k
            for l,r,*_ in patches:keep[round(l*k):round(r*k)]=False
            valid=np.where(keep & (out[t:b,:,3].max(0)>180))[0]
            if len(valid)>.26*image.width:
                low,high=valid[0],valid[-1]
                xx=np.arange(low,high)
                lines=np.interp(xx,valid,cloth.argmax(0)[valid])
                lines=cv.GaussianBlur(lines[None],(0,1),max(1,k*.6))[0]
                target=out[t:b,low:high]
                yy=np.arange(b-t)[:,None]
                narrow=(yy<lines+22*k)&(lines>k)
                fresh=rgb[t:b,low:high]
                sel=narrow&keep[xx]&(gray[:,low:high]<78)
                target[sel,:3]=fresh[sel]
                for l,r,*_ in patches:
                    L,R=round(l*k)-low,round(r*k)-low
                    if L<8 or R+8>=len(xx):continue
                    lines[L:R]=np.linspace(lines[L-1],lines[R],R-L)
                    narrow[:,L:R]=yy<lines[L:R]+22*k
                    sy=np.argmax(target[:,L:R,3]>180,axis=0)
                    ys=np.maximum(yy,sy+int(6*k))
                    fill=(yy>=lines[L:R]-1)&(yy<sy+int(6*k))
                    donor=target[np.minimum(len(target)-1,ys),np.arange(L,R),:3]
                    sx=xx[L:R]+(R-L+16)*(1 if l+r<1200 else -1)
                    if sx.min()>=low and sx.max()<high:
                        row=np.clip((yy-lines[L:R]+lines[sx-low]+4*k).astype(int),0,len(target)-1)
                        candidate=rgb[t+row,sx]
                        good=candidate.mean(2)<55
                        donor[good]=candidate[good]
                    target[:,L:R,:3][fill]=donor[fill]
                alpha=np.clip((yy-lines+1)*170,0,255)
                target[:,:,3][narrow]=alpha[narrow]
                # Cover only the illuminated rail or backdrop between dark folds.
                bad=narrow&(target[:,:,3]>0)&(target[:,:,:3].mean(2)>56)
                iy,ix=np.where(bad)
                target[iy,ix,:3]=target[np.minimum(len(target)-1,iy+round(6*k)),ix,:3]
    # Reject new steps at either clip joint. Keep unrelated repairs.
    for l,r,t,b,*_ in patches:
        L,R,T,B=[round(v*k) for v in (l,r,t,b)]
        top=max(0,T-round(32*k))
        if L<4 or R+4>=image.width or B<=top:continue
        box=(L-4,top,R+4,B)
        prev=np.array(image.crop(box))
        zone=out[top:B,L-4:R+4]
        def step(z):
            mask=z[:,:,3]>128
            edge=np.where(mask.any(0),mask.argmax(0),len(z))
            return np.max(abs(np.diff(edge)))
        if step(zone)>max(5*k,step(prev)+2*k):
            # Retry with a tapered transition before abandoning the patch.
            mask=np.clip((np.minimum(np.arange(zone.shape[1]),np.arange(zone.shape[1])[::-1])-4)/(5*k),0,1)
            retry=np.rint(prev*(1-mask[None,:,None])+zone*mask[None,:,None]).astype('uint8')
            if step(retry)<=max(5*k,step(prev)):
                zone[:]=retry
            else:
                zone[:]=prev
                count=max(0,count-1)
    result=Image.fromarray(out);result.info.update(image.info)
    return result,count




