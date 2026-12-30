import numpy as np, cv2 as cv
from PIL import Image

def track(strip,start,end):
    v=strip.astype('f')
    contrast=cv.GaussianBlur(v,(15,3),3, sigmaY=.6)
    score=abs(contrast-np.roll(contrast,3,axis=0))
    score=score[start:end]
    if np.median(score.max(0))<2:return None
    reward=np.minimum(score/(np.median(score.max(0))+.01),1.6)
    n,w=score.shape
    path=np.zeros((n,w),int)
    val=reward[:,0]
    for j in range(1,w):
        pad=np.pad(val,1,constant_values=-100)
        opts=np.stack([pad[:-2]-.56,val,pad[2:]-.56])
        path[:,j]=opts.argmax(0)-1
        val=opts.max(0)+reward[:,j]
    p=np.zeros(w,int);p[-1]=val.argmax()
    for j in range(w-1,0,-1):p[j-1]=p[j]+path[p[j],j]
    conf=reward[p,np.arange(w)].mean()
    if conf<.60:return None
    return cv.GaussianBlur((p+start-1).astype('f')[None],(31,1),6)[0]

def seam_preview(im,stats=None,verify=True):
    if stats is None:stats=[]
    if im.mode!='RGBA':return None
    box=im.getchannel('A').getbbox()
    if not box:return None
    l,t,r,b=box
    k=(b-t)/1000
    if k<.4:return None
    w=round((r-l)/k)
    if not 300<w<1250:return None
    a=np.asarray(im.crop(box).resize((w,1000)))
    m=a[:,:,3]>160
    h=999-m[::-1].argmax(0)
    groups=np.split(u:=np.where((h>910)&m.any(0))[0],np.where(np.diff(u)>5)[0]+1)
    groups=[g for g in groups if len(g)>w*.23]
    if len(groups) not in (1,2):return None
    pants=len(groups)==2
    if not pants and len(groups[0])<w*.73:return None
    gray=cv.cvtColor(a[:,:,:3],cv.COLOR_RGB2GRAY)
    X=np.zeros(w,'f')
    for g in groups:
        x=g[20:-20]
        if len(x)<65:return None
        strip=gray[h[x]-np.arange(105)[:,None],x]
        line=track(strip,51,96) if pants else track(strip,15,46)
        if line is None:return None
        if stats is not None:stats.append((round(float(line.mean()),1),round(float(line.std()),2)))
        target=np.median(line)
        if pants and np.max(abs(line-target))>8:return None
        if line.std()<2:continue
        X[x]=np.clip(line-target,-16,16)*np.minimum(1,np.minimum(x-x[0],x[-1]-x)/23)
    if abs(X).max()<1.5:return None
    out=im.copy()
    H=min(b,round(210*k))
    patch=np.array(im.crop((l,b-H,r,b)))
    low=H-1-(patch[::-1,:,3]>128).argmax(0)
    y,x=np.indices(patch.shape[:2],dtype='f')
    dist=(low-y)/k
    weight=np.clip(dist/target,0,1)*np.clip((195-dist)/(195-target),0,1)
    yy=(y-k*weight*cv.resize(X[None],(r-l,1))).astype('f')
    if np.max(abs(np.diff(yy,axis=1)))>.18 or np.max(abs(np.diff(yy,axis=0)-1))>.10:return None
    res=cv.remap(patch,x,yy,cv.INTER_CUBIC,borderMode=cv.BORDER_REPLICATE)
    res[:,:,3]=patch[:,:,3]
    out.paste(Image.fromarray(res),(l,b-H))
    if verify:
        after=[]
        seam_preview(out,after,False)
        if len(after)!=len(stats) or any(q[1]>p[1]+.1 for p,q in zip(stats,after)):return None
    return out


