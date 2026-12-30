import cv2 as cv
import numpy as np
from PIL import Image

def _trace(strip):
    # Search up from the silhouette for a continuous folded edge.
    band=cv.GaussianBlur(strip,(7,3),1.5,sigmaY=.55)
    ridge=band-.5*(np.roll(band,2,0)+np.roll(band,-2,0))
    energy=cv.blur(ridge,(7,1))
    score=energy[0:26].copy()
    score[:3]=0
    strength=np.percentile(score.max(0),70)
    if strength<2:return None
    score=np.clip(score/max(strength,3),0,1.6)
    score[0]=.38
    score[1:3]=.22
    cost=score[:,0].copy()
    parent=np.zeros(score.shape,'i')
    for j in range(1,score.shape[1]):
        v=np.pad(cost,1,constant_values=-10)
        a=np.stack([v[:-2]-.48,cost,v[2:]-.48])
        parent[:,j]=a.argmax(0)-1
        cost=a.max(0)+score[:,j]
    path=np.zeros(score.shape[1],'i')
    path[-1]=cost.argmax()
    for j in range(len(path)-1,0,-1):
        path[j-1]=path[j]+parent[path[j],j]
    # A second line parallel to the hem without two joins may be stitching.
    if np.median(path[:16])>5 or np.median(path[-16:])>5:return None
    if np.max(path)<9 or np.mean(path==25)>.22:return None
    if np.count_nonzero(path>4)<len(path)*.3:return None
    return path

def clean(im):
    box=im.getchannel('A').getbbox()
    if not box:return None
    l,t,r,b=box
    scale=(r-l)/1000
    H=round(195*scale)
    if H>b-t or scale<.5:return None
    a=np.asarray(im.crop((l,b-H,r,b)).resize((1000,195)))
    m=a[:,:,3]>190
    bottom=194-m[::-1].argmax(0)
    u=np.where(m[-145:].any(0))[0]
    groups=[g for g in np.split(u,np.where(np.diff(u)>1)[0]+1) if len(g)>240]
    if len(groups)!=2:return None
    gray=cv.cvtColor(a[:,:,:3],cv.COLOR_RGB2GRAY).astype('f')
    line=np.full(1000,200.,'f')
    for g in groups:
        x=g[28:-28]
        strip=gray[bottom[x]-np.arange(32)[:,None],x]
        path=_trace(strip)
        if path is None:continue
        active=np.flatnonzero(path>2)
        if active[0]<5 or active[-1]>len(x)-6:continue
        edge=(bottom[x]-path).astype('f')
        smooth=cv.GaussianBlur(edge[None],(49,1),9)[0]
        gap=bottom[x]-smooth
        j=np.arange(len(x))
        ease=np.clip(np.minimum(j-active[0]+12,active[-1]+12-j)/21,0,1)
        use=ease>0
        line[x[use]]=bottom[x[use]]+2.1-gap[use]*ease[use]**2*(3-2*ease[use])
    if line.min()==200:return None
    bound=cv.resize(line[None].astype('f'),(r-l,1))*H/195
    arr=np.array(im)
    alpha=arr[b-H:b,l:r,3]
    alpha[:]=np.minimum(alpha,np.clip(bound-np.arange(H)[:,None],0,1)*255)
    return Image.fromarray(arr)
