import numpy as np,cv2 as cv
from pathlib import Path
from functools import lru_cache
from PIL import Image

@lru_cache(None)
def net():
    with np.load(Path(__file__).with_name('weave30.npz')) as f:return f['A'],f['B']

def fill(rgb,mask):
    out=cv.inpaint(rgb,mask,4,cv.INPAINT_NS)
    A,B=net()
    for l,t,w,h,n in cv.connectedComponentsWithStats((mask>0).astype('uint8'))[2][1:]:
        r=int(max(w,h))
        if r>48 or min(l,t,rgb.shape[1]-l-w,rgb.shape[0]-t-h)<r:continue
        s=np.s_[t-r:t+h+r,l-r:l+w+r]
        p=rgb[s].copy();hole=mask[s].copy()
        hole[:r]=0;hole[r+h:]=0;hole[:,:r]=0;hole[:,r+w:]=0
        y,x=np.where(hole>0)
        if (mask[s]>0).sum()!=len(y):continue
        z=np.stack([p[y+i*r,x+j*r] for i in (-1,0,1) for j in (-1,0,1) if i or j],2).astype('f')
        mean=z.mean(2)
        pred=mean+32*(np.maximum(((z-mean[:,:,None])/32)@A,0)@B)[:,:,0]
        ns=cv.inpaint(p,hole,4,cv.INPAINT_NS)
        alt=cv.inpaint(p,hole,3,cv.INPAINT_TELEA)
        ai=ns.copy()
        ai[y,x]=np.clip(.65*pred+.35*ns[y,x],0,255)
        ring=(cv.dilate(hole,np.ones((5,5),np.uint8))>0)&(hole==0)
        ref=np.median(p[ring],0)
        def score(q):
            g=cv.cvtColor(q,cv.COLOR_RGB2GRAY)
            lap=abs(cv.Laplacian(g,cv.CV_32F))
            return abs(lap[y,x].mean()-lap[ring].mean())+.4*abs(q[y,x].mean(0)-ref).mean()
        best=min([ns,alt,ai],key=score)
        out[s][y,x]=best[y,x]
    return out

def retry(im):
    w,h=im.size
    if w<900:return
    spots=[]
    for start,end in ((.035,.28),(.72,.965)):
        x=int(start*w);y=int(.31*h)
        p=np.asarray(im.crop((x,y,int(end*w),int(.71*h))))
        g=cv.cvtColor(p,cv.COLOR_RGBA2GRAY)
        m=((g>162)&(p[:,:,3]>205)&(np.ptp(p[:,:,:3],2)<42)).astype('uint8')
        for l,t,b,d,n in cv.connectedComponentsWithStats(m)[2][1:]:
            if not (.002*w<=b<=.0055*w and abs(b-d)<=2 and .55*b*d<n<.96*b*d):continue
            r=int(max(b,d));u=int(l+b//2);v=int(t+d//2)
            if min(u,v,p.shape[1]-u,p.shape[0]-v)<4*r:continue
            a=g[v-3*r:v+3*r,u-3*r:u+3*r]
            if np.percentile(a,95)>125 or np.std(a[a<145])>18 or p[v-3*r:v+3*r,u-3*r:u+3*r,3].min()<235:continue
            spots.append((x+u,y+v,r))
    if len(spots)!=2:return
    (x,y,r),(u,v,d)=spots
    if abs(x+u-w)>.065*w or abs(y-v)>.045*h or abs(d-r)>3:return
    out=im.copy()
    for i,j,k in spots:
        box=(i-4*k,j-4*k,i+4*k,j+4*k)
        p=np.array(im.crop(box));m=np.zeros(p.shape[:2],np.uint8)
        cv.circle(m,(4*k,4*k),int(.82*k),255,-1)
        p[:,:,:3]=fill(p[:,:,:3],m)
        if p[:,:,:3][m>0].mean()>145:return
        out.paste(Image.fromarray(p),box[:2])
    return out,(x-4*r,min(y-4*r,v-4*d),u+4*d,max(y+4*r,v+4*d)),'좌우 핀 재보정'

def split(groups,shots,shapes,flags):
    result=[]
    for anchor,rows in groups:
        part=[];lead=None
        for p,role in rows:
            if role in ('정면','후면') and p in shots and p in shapes:
                if lead is not None:
                    color=np.linalg.norm(shots[lead][1]-shots[p][1])
                    shape=np.mean(abs(shapes[lead]-shapes[p]))
                    if (shape>.10 and color>25) or (shape>.16 and color>14):
                        result.append((anchor,part));part=[];anchor=shots[p]
                        flags[p]='색상·윤곽 차이로 분리 확인'
                        lead=None
                    elif role==next(r for q,r in part if q==lead):
                        flags[p]='동일 방향 중복 확인'
                if lead is None:lead=p
            part.append((p,role))
        if part:result.append((anchor,part))
    return result
