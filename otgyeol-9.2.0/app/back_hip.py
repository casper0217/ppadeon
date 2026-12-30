"""Correct pronounced sideways drift in back trouser previews."""
import numpy as np
import cv2 as cv
from PIL import Image

def _smooth(v,sigma):
    return cv.GaussianBlur(np.asarray(v,dtype='f')[None],(0,0),sigma)[0]

def _ease(v):
    v=np.clip(v,0,1)
    return v*v*(3-2*v)

def _fold(im,mid,t,h,waist):
    # Work at 500 rows per garment. Track a dark valley between lighter panels.
    x0=int(mid)-round(.092*h)
    x1=int(mid)+round(.092*h)
    crop=im.crop((x0,t,x1,t+round(.70*h))).convert('L')
    gray=cv.resize(np.asarray(crop),(92,350),interpolation=cv.INTER_AREA).astype('f')
    narrow=cv.GaussianBlur(gray,(0,0),1.4,2)
    wide=cv.GaussianBlur(gray,(0,0),10,4)
    score=np.clip((wide-narrow)/np.maximum(3,wide*.22),-1,1.5)
    x=np.arange(92)-45.5
    y=np.arange(350)/500
    prior=waist*500/h*_ease((.32-y)/.22)
    score-=.00065*(x[None,:]-prior[:,None])**2
    score[:32]=0
    cost=-.04*(x-waist*500/h)**2
    parent=np.zeros_like(score,dtype=np.int8)
    for j in range(32,len(score)):
        u=np.pad(cost,1,constant_values=-1e6)
        moves=np.stack([u[:-2]-.32,cost,u[2:]-.32])
        parent[j]=moves.argmax(0)-1
        cost=moves.max(0)+score[j]
    path=np.empty(len(score),dtype=int)
    path[-1]=(cost-.035*x*x).argmax()
    for j in range(len(path)-1,32,-1):
        path[j-1]=path[j]+parent[j,path[j]]
    path[:32]=path[32]
    quality=np.median(score[np.arange(75,290),path[75:290]])
    if quality<.25:return None
    return _smooth(x[path],10)*h/500

def correct(im,box,mask,waist):
    l,t,r,b=box
    mid=(l+r-1)/2
    h=b-t
    n=round(.77*h)
    # Require two separate legs, excluding skirts and closed silhouettes.
    lower=np.asarray(im.getchannel('A').crop((l,t+int(.85*h),r,t+int(.9*h))))>128
    runs=np.diff(np.pad((lower.mean(0)>.65).astype('i'),1))
    starts=np.flatnonzero(runs==1)
    ends=np.flatnonzero(runs==-1)
    legs=np.flatnonzero(ends-starts>.21*(r-l))
    if len(legs)!=2 or not ends[legs[0]]<(r-l)/2<starts[legs[1]]:return None
    track=_fold(im,mid,t,h,waist)
    if track is None:return None
    y=np.arange(n,dtype='f')/h
    left=mask.argmax(1)-mid
    right=im.width-1-mask[:,::-1].argmax(1)-mid
    off=(right+left)/2
    rad=(right-left)/2
    cap=max(1,round(.01*h))
    for arr in (off,rad):arr[:cap]=np.median(arr[cap:3*cap])
    side=_smooth(off,.008*h)
    goal=_smooth(rad,.032*h)
    delta=(_smooth(rad,.0023*h)-goal)*_ease((y-.025)/.075)
    follow=_ease((y-.045)/.105)*_ease((.715-y)/.135)
    center=(side+follow*(np.interp(y*500,np.arange(len(track)),track)-side)).astype('f')
    fade=_ease((.755-y)/.14)
    if np.max(abs(side))>.078*(r-l) or np.max(abs(delta))>.018*h:return None
    out=im.copy()
    x=np.arange(im.width,dtype='f')[None,:]
    for u in range(0,n,256):
        v=min(n,u+256)
        sl=slice(u,v)
        f=(x-mid)/goal[sl,None]
        mix=_ease((np.abs(f)-.05)/.94)
        dx=(center[sl,None]+mix*(side[sl,None]+delta[sl,None]*np.sign(f)-center[sl,None]))*fade[sl,None]
        if np.max(abs(np.diff(dx,axis=1)))>.25 or np.max(abs(np.diff(dx,axis=0)),initial=0)>.5:return None
        block=np.array(im.crop((0,t+u,im.width,t+v)).convert('RGBa'))
        yy=np.broadcast_to(np.arange(v-u,dtype='f')[:,None],dx.shape)
        out.paste(Image.fromarray(cv.remap(block,x+dx,yy,cv.INTER_CUBIC),'RGBa').convert('RGBA'),(0,t+u))
    return out

