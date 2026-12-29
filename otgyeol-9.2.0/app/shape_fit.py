"""Conservative silhouette fitting on a studio guide, before final segmentation."""
import cv2 as cv
import numpy as np
from PIL import Image
import studio

def plan(a,kind,strength=1.,local_only=False):
    h,w=a.shape
    y,x=np.nonzero(a)
    if kind not in ('top','bottom') or not x.size:return None,'유형 불확실'
    top=kind=='top'
    t,b=int(y.min()),int(y.max())
    H=b-t
    if H<h*.34 or t<h*.08 or b>h*.94 or x.min()<10 or x.max()>w-11:return None,'전체 윤곽 부족'
    L=a.argmax(1)
    R=w-1-a[:,::-1].argmax(1)
    mid=(L+R)/2
    c=round(float(np.median(mid[t+H//4:t+H//2])))
    half=min(c,w-1-c)
    if half<w*.41:return None,'중심축 불확실'
    left=a[t:b+1,c-half:c][:,::-1]>0
    right=a[t:b+1,c+1:c+1+half]>0
    union=(left|right).sum()
    mismatch=(left^right).sum()/max(1,union)
    if mismatch>.12 or union<.22*H*w:return None,'비대칭 의심'
    # Compare paired upper edges and hems in matched distance bands.
    radius=np.percentile(np.maximum(c-L[t:b],R[t:b]-c),94)
    def height(lo,hi,upper):
        band=slice(int(radius*lo),int(radius*hi))
        u,v=left[:,band],right[:,band]
        ok=u.any(0)&v.any(0)
        if ok.sum()<max(10,.65*len(ok)):return None
        if not upper:u,v=u[::-1],v[::-1]
        return float(np.median((u.argmax(0)-v.argmax(0))[ok]))*(1 if upper else -1)
    shoulder=height(.32,.55,True) if top else 0
    hem=height(.76 if top else .28,.93 if top else .8,False)
    if None in (hem,shoulder) or max(abs(shoulder),abs(hem))>.065*H:return None,'비대칭 또는 가려짐'

    yy,xx=np.ogrid[:h,:w]
    def ramp(v):
        z=np.clip(v,0,1)
        return z*z*(3-2*z)
    r=np.abs(xx-c)/radius
    q=(yy-t)/H
    side=np.sign(c-xx)
    dy=side*(shoulder*.33*ramp((r-.16)/.21)*(1-ramp((q-.15)/.42))*ramp((q+.12)/.17)
             +hem*.36*ramp((r-(.55 if top else .11))/.21)*ramp((q-.55)/.38))
    # Smooth lateral offset of the outer edges, with the centre locked.
    d=np.clip(mid-c,-.018*w,.018*w).astype('f')
    d[:t+int(.18*H)]=0
    d[b-int(.06*H):]=0
    dx=cv.GaussianBlur(d[:,None],(1,0),sigmaX=0,sigmaY=H*.05)*.58*ramp((r-.35)/.53)
    parts=[]
    if max(abs(shoulder),abs(hem))<4 or local_only:
        dx.fill(0);dy.fill(0)
    else:parts.append('외곽')
    # Opposite vertical offsets keep the mean curve of every paired sample.
    edge=a.argmax(0).astype(float)
    axis=c
    if top:
        peaks=[int(np.argmin(edge[c-150:c-40])+c-150),int(np.argmin(edge[c+40:c+150])+c+40)]
        axis=round(sum(peaks)/2)
        span=min(146,round((peaks[1]-peaks[0])*.62))
    else:
        span=min(190,int(radius*.44))
        axis=round(float(np.median(mid[t+int(.045*H):t+int(.065*H)])))
    dist=np.arange(span)
    lft,rgt=edge[axis-dist],edge[axis+dist]
    valid=(np.minimum(lft,rgt)>t-1)&(np.maximum(lft,rgt)<t+H*(.118 if top else .069))
    diff=lft-rgt
    valid &= np.abs(diff)<(.038*H if top else .022*H)
    if valid.mean()>.72 and abs(axis-c)<45 and np.sum(valid)>40:
        delta=np.interp(dist,dist[valid],diff[valid])
        smooth=cv.GaussianBlur(delta[:,None],(1,0),sigmaX=0,sigmaY=14).ravel()
        amp=np.clip(smooth*.32,-6,6)*ramp((dist-14)/42)*ramp((span-dist)/30)
        if top:
            peak_diff=edge[peaks[0]]-edge[peaks[1]]
            if 3<=abs(peak_diff)<24:
                weight=ramp((dist-span*.65)/(.16*span))*ramp((span-dist)/20)
                amp=amp*(1-weight)+np.clip(peak_diff*.34,-6,6)*weight
        elif np.median(abs(delta[35:int(span*.78)]))<3:
            amp.fill(0)
        if np.max(abs(amp))>.55:
            offset=np.zeros(w)
            offset[axis-dist]=amp;offset[axis+dist]=-amp
            fade=ramp((q+.08)/.09)*(1-ramp((q-.095)/(.15 if top else .065)))
            if not top:fade*=ramp((yy-t+9)/35)
            dy+=offset[None,:]*fade
            parts.append('깃' if top else '허리 곡선')
    if not top:
        # Track a continuous opening from the hems; translate both sides together.
        rows=[]; shifts=[]
        for row in range(b-int(.065*H),t+int(.45*H),-1):
            strip=a[row,c-155:c+156]
            gaps=np.flatnonzero(strip==0)
            if len(gaps)<4 or gaps[0]==0 or gaps[-1]==310 or np.diff(gaps).max()>3:break
            rows.append(row);shifts.append((gaps[0]+gaps[-1])/2-155)
        if len(rows)>70 and max(map(abs,shifts))<48:
            move=np.interp(np.arange(h),rows[::-1],shifts[::-1])
            move=cv.GaussianBlur(move[:,None],(1,0),sigmaX=0,sigmaY=35)
            shift=np.clip(move*.62,-13,13)*ramp((yy-rows[-1]+90)/115)
            if abs(shift).max()>1 and np.ptp(move[rows])>3:
                dx+=shift*(1-ramp((r-.20)/.38))
                parts.append('다리 안쪽')
    if not top and not local_only:
        parts.extend(trousers(a,dx,dy,axis,t,b,radius))
    dx*=strength;dy*=strength
    if max(abs(dx).max(),abs(dy).max())<.4:return None,'차이 미미'
    return np.stack((dx,dy),axis=2).astype('f'),' · '.join(parts)
def fit(im,strength=1.,local_only=False):
    w,h=im.size
    if not 1.09<h/w<1.75 or max(w,h)>=32767:return im,'비율 제외'
    pic,a,k,_=studio.segment(im.resize((1200,round(h*1200/w)),Image.Resampling.LANCZOS))
    field,msg=plan(a,k,strength,local_only)
    if field is None:return im,msg
    if k=='bottom' and not local_only and cords(pic,a,field,strength):msg+=' · 허리끈 및 매듭'
    if k=='top' and refine_front(pic,a,field,strength):msg+=' · 안감 곡선 및 앞섶 정렬'
    src=np.asarray(im)
    dst=np.empty_like(src)
    fh,fw=a.shape
    xx=np.arange(w,dtype='f')[None,:]
    for y in range(0,h,192):
        yy=np.arange(y,min(y+192,h),dtype='f')[:,None]
        gx,gy=np.broadcast_arrays((xx+.5)*(fw/w)-.5,(yy+.5)*(fh/h)-.5)
        m=cv.remap(field,gx,gy,cv.INTER_LINEAR,borderMode=cv.BORDER_REPLICATE)
        m[:,:,0]=xx+m[:,:,0]*(w/fw)
        m[:,:,1]=yy+m[:,:,1]*(h/fh)
        cv.remap(src,m,None,cv.INTER_CUBIC,dst=dst[y:y+192],borderMode=cv.BORDER_REPLICATE)
    return Image.fromarray(dst),'형태 보정 · '+msg






def refine_front(pic,a,field,strength):
    # Only a continuous contrasting trim connected to a matching stand collar.
    h,w=a.shape
    rows=np.flatnonzero(a.any(1))
    t,b=rows[0],rows[-1]
    H=b-t
    edge=a.argmax(0)
    c=int(np.median((a.argmax(1)+w-1-a[:,::-1].argmax(1))[t+H//4:t+H//2])/2)
    l=c-154+edge[c-154:c-44].argmin()
    r=c+44+edge[c+44:c+154].argmin()
    if not 145<r-l<285 or max(edge[l],edge[r])>t+25:return False
    red=pic[:,:,0].astype('f')-pic[:,:,1:].max(2)
    band=red[t+int(.09*H):t+int(.79*H),c-75:c+76]
    hits=band>40
    valid=(hits.sum(1)>=1)&(hits.sum(1)<=11)
    if valid.mean()<.80:return False
    points=np.flatnonzero(valid)
    trace=band.argmax(1)[valid]+c-75
    if np.ptp(trace)>40 or np.percentile(abs(np.diff(trace)),95)>3:return False
    if np.mean(red[t+35:t+65,l+35:r-35]>32)<.5:return False
    def ease(z):
        z=np.clip(z,0,1)
        return z*z*(3-2*z)
    def blur(z,s):
        return cv.GaussianBlur(z.astype('f')[:,None],(1,0),s).ravel()
    y,x=np.ogrid[:h,:w]
    line=blur(np.interp(np.arange(h),points+t+int(.09*H),trace),6)
    target=np.median(trace)
    offset=np.clip(line-target,-14,14)*min(.96,.91*strength)
    field[:,:,0]+=offset[:,None]*ease((y-t-38)/45)*ease((t+H*.88-y)/(.1*H))*ease((167-abs(x-target))/125)
    # Retain the collar depth and remove small, uneven folds on the rear rim.
    u=np.arange(l,r+1)
    rim=edge[u]
    base=(rim[0]+rim[-1])/2
    depth=np.median(rim[len(u)//3:2*len(u)//3])-base
    if not 10<depth<45 or rim.max()>t+68:return True
    s=(u-l)/(r-l)
    curve=base+3+depth*.81*4*s*(1-s)
    delta=blur(rim-curve,3)
    v=np.arange(w)
    d=np.interp(v,u,delta)*ease((v-l+55)/55)*ease((r+55-v)/55)
    fade=ease((t+94-y)/46)*ease((y-t+60)/55)*ease((x-l+65)/65)*ease((r+65-x)/65)
    field[:,:,1]+=fade*(np.clip(d,-15,15)*min(.97,.92*strength)-field[:,:,1])
    return True


def ease(z):
    z=np.clip(z,0,1)
    return z*z*(3-2*z)

def trousers(a,dx,dy,c,t,b,R):
    h,w=a.shape
    H=b-t
    y,x=np.ogrid[:h,:w]
    q=(y-t)/H
    d=(x-c)/R
    center=(a.argmax(1)+w-1-a[:,::-1].argmax(1))/2
    m=cv.GaussianBlur(np.clip(center-c,-23,23).astype('f')[:,None],(1,0),34)
    outer=ease((abs(d)-.28)/.34)*ease((q-.055)/.17)
    dx+=outer*(.77*m-dx)
    parts=['골반 및 바깥선']
    # Pair heights at matching distances, retaining the shared outward slope.
    z=np.arange(int(R*.24),int(R*.86))
    ends=h-1-a[::-1].argmax(0)
    delta=ends[c-z]-ends[c+z]
    keep=(abs(delta)<H*.055)&(np.minimum(ends[c-z],ends[c+z])>b-.09*H)
    if keep.mean()>.78:
        slope=cv.GaussianBlur(np.interp(abs(x[0]-c),z[keep],delta[keep]).astype('f')[None,:],(0,1),34)
        dy+=ease((q-.80)/.16)*ease((abs(d)-.06)/.13)*(-np.sign(d)*np.clip(slope*.39,-15,15)-dy)
        parts.append('밑단 경사')
    rows=[];mid=[];width=[]
    for i in range(b-int(.057*H),t+int(.46*H),-1):
        gaps=np.flatnonzero(a[i,c-152:c+153]==0)-152
        if len(gaps)<4 or abs(gaps).max()>=148 or np.diff(gaps).max()>3:break
        rows.append(i);mid.append(gaps.mean());width.append(len(gaps))
    if len(rows)>75 and max(map(abs,mid))<45:
        offset=np.interp(np.arange(h),rows[::-1],mid[::-1])
        offset=cv.GaussianBlur(offset.astype('f')[:,None],(1,0),23)
        start=rows[-1]
        lean=abs(mid[0]-mid[-1])
        pinch=min(15.,width[0]*.12,lean*.65)
        offset+=np.clip((y-rows[0]),0,.05*H)*np.clip((mid[0]-mid[-1])/len(rows),-.16,.16)
        target=.96*offset+np.clip(d*10,-1,1)*pinch*ease((y-start)/(b-start))
        blend=ease((y-start+150)/150)*(1-ease((abs(d)-.22)/.42))
        dx+=blend*(target-dx)
        parts.append('밑위 및 간격')
    return parts

def cords(pic,a,field,strength):
    h,w=a.shape
    t,b=np.flatnonzero(a.any(1))[[0,-1]]
    H=b-t
    c=int(np.median((a.argmax(1)+w-1-a[:,::-1].argmax(1))[t+60:t+95])/2)
    x0=c-122
    gray=cv.cvtColor(pic,cv.COLOR_RGB2GRAY)[:,x0:c+123]
    bg=np.median(gray[t+145:t+360])
    threshold=max(128,bg+32)
    if threshold>195:return False
    tracks=[]
    for y in range(t+int(.16*H),t+int(.56*H)):
        idx=np.flatnonzero(gray[y]>threshold)
        groups=[g.mean()+x0 for g in np.split(idx,np.flatnonzero(np.diff(idx)>2)+1) if 3<=len(g)<=25]
        if len(groups)==2 and 25<groups[1]-groups[0]<125:tracks.append((y,*groups))
        if len(tracks)>35:break
    if len(tracks)<30:return False
    start,l,r=np.median(tracks,axis=0).astype(int)
    paths=[]
    for pos in (l,r):
        path=[]
        for i in range(start,t+int(.56*H)):
            z=np.flatnonzero(gray[i,pos-x0-12:pos-x0+13]>threshold)
            if len(z)<2 or len(z)>22:break
            pos+=int(round(z.mean()))-12
            if abs(pos-c)>104:break
            path.append(pos)
        if len(path)<125 or len(path)>=int(.56*H)+t-start-2:return False
        paths.append(path)
    ends=[start+len(p) for p in paths]
    if not 22<abs(ends[0]-ends[1])<.16*H:return False
    y,x=np.ogrid[:h,:w]
    mid=(l+r)/2
    if abs(mid-c)>31:return False
    # Keep knot, loops and tips intact with broad, continuous shifts.
    field[:,:,0]+=np.clip(mid-c,-12,12)*.68*strength*ease((y-t-40)/65)*(1-ease((y-start)/180))*(1-ease((abs(x-mid)-80)/90))
    # Compare the visible bow wings independently of the dangling tips.
    part=gray[t+60:start-28]>threshold
    by,bx=np.nonzero(part)
    bx=bx+x0-mid
    wings=[by[(bx*sign>34)&(bx*sign<84)] for sign in (-1,1)]
    if min(map(len,wings))>80:
        diff=np.median(wings[0])-np.median(wings[1])
        if 3<abs(diff)<36:
            arm=ease((abs(x-mid)-17)/28)*(1-ease((abs(x-mid)-74)/48))
            band=ease((y-t-48)/40)*(1-ease((y-start+54)/65))
            field[:,:,1]+=np.sign(mid-x)*arm*band*np.clip(diff*.26,-6,6)*strength
    # Shift both strands together, retaining the natural difference in length.
    ends_mid=(np.median(paths[0][-35:])+np.median(paths[1][-35:]))/2
    corr=np.clip(ends_mid-c,-11,11)*.79*strength
    field[:,:,0]+=corr*ease((y-start)/150)*(1-ease((y-max(ends)-32)/110))*(1-ease((abs(x-c)-85)/85))
    for j,path in enumerate(paths):
        end=ends[j]
        amt=np.clip((end-ends[1-j])*.28*strength,-37,37)
        other=paths[1-j]
        centers=np.interp(y[:,0]-start,np.arange(len(path)),path)
        other_x=np.interp(y[:,0]-start,np.arange(len(other)),other)
        sep=abs(centers-other_x)[:,None]
        center=cv.GaussianBlur(centers[:,None],(1,0),18)
        along=ease((y-start+20)/(end-start-66))*(1-ease((y-end-68)/155))
        across=1-ease((abs(x-center)-12)/np.maximum(26,sep*.72))
        field[:,:,1]+=amt*along*across
    return True
