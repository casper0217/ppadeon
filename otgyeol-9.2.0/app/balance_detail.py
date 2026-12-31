"""Compare geometric candidates on the studio guide before matte inference."""
import numpy as np
import cv2 as cv

def ease(z):
    z=np.clip(z,0,1)
    return z*z*(3-2*z)

def torso(a,dx,kind):
    l,t,w,h=cv.boundingRect(a)
    rows=np.arange(len(a))
    q=(rows-t)/h
    body=(q>.46)&(q<.965)
    left=a.argmax(1)
    right=a.shape[1]-1-a[:,::-1].argmax(1)
    radius=(right-left+1)*.5
    def width(low,high):
        return np.median(radius[(q>low)&(q<high)])
    start=width(.46,.52);end=width(.91,.96)
    if start<.24*w or np.min(radius[body])<.22*w:return ''
    if (a[body].sum(1)/(radius[body]*2)).mean()<.987:return ''
    if kind!='vest' and not (width(.20,.29)>1.09*start and width(.42,.45)<1.06*start):return ''
    if not .80<end/start<1.24:return ''
    flare=end/start>1.035
    goal=start+(end-start if flare else 0)*np.clip((q-.49)/.45,0,1)
    if abs(width(.65,.71)-np.median(goal[(q>.65)&(q<.71)]))>.12*w:return ''
    # Retain fine seam relief. Apply only low-frequency drift to the side panels.
    sm=cv.GaussianBlur(np.interp(rows,rows[body],radius[body]).astype('f')[None],(0,1),.02*h)[0]
    shift=np.clip(sm-goal,-.14*start,.09*start)*ease((q-.405)/.135)
    axis=(np.arange(a.shape[1])-a.shape[1]/2)
    dx+=shift[:,None]*np.clip(axis[None,:]/np.maximum(goal[:,None],1),-1,1)
    return 'A라인 유지' if flare else '몸통 평행'

def measure(m,bottom):
    # Compare two sides around the actual garment centre, not the frame edge.
    l,t,w,h=cv.boundingRect(m)
    if min(w,h)<60:return np.full(4,1.)
    z=m[t:t+h,l:l+w]
    ys=np.arange(h)/h
    xs=np.abs((np.arange(w)+.5)/w-.5)
    hi=z.argmax(0)
    lo=h-1-z[::-1].argmax(0)
    def pair(edge,ok):
        valid=ok&ok[::-1]
        if valid.sum()<.05*w:return .08
        return np.percentile(abs(edge-edge[::-1])[valid],75)/h
    shoulder=pair(hi,(hi<.32*h)&(xs>.06)&(xs<(.22 if bottom else .36)))
    bottomline=pair(lo,(lo>.76*h)&(xs>.07)&(xs<.4))
    sides=(ys>.1)&(ys<.9)
    mis=np.count_nonzero(z[sides]!=z[sides,::-1])/max(1,z[sides].sum())
    sleeve=pair(lo,(xs>.34)&(lo>.1*h)&(lo>.01*h+hi)) if not bottom else 0
    return np.array([mis,shoulder,bottomline,sleeve])

def choose(a,field,bottom):
    y,x=np.indices(a.shape,dtype='f')
    area=float(a.sum())
    before=measure(a,bottom)
    weights=np.array([1,1.5,1.8,.65])
    best=None
    # Include canvas centring without letting a translated asymmetric design
    # masquerade as improved shoulder/hem geometry.
    def score(m,v):
        return float(v@weights+.22*np.count_nonzero(m!=m[:,::-1])/max(1,m.sum()))
    cost=score(a,before)
    for factor in (1.,.78,.55):
        f=field*factor
        # Check derivatives on the grid, including local area compression.
        du,dv=np.diff(f,axis=1),np.diff(f,axis=0)
        if max(np.abs(du).max(),np.abs(dv).max())>.76:continue
        det=(1+du[:-1,:,0])*(1+dv[:,:-1,1])-du[:-1,:,1]*dv[:,:-1,0]
        if det.min()<.45 or det.max()>1.85:continue
        m=cv.remap(a,x+f[:,:,0],y+f[:,:,1],0)
        if abs(float(m.sum())/area-1)>.17:continue
        after=measure(m,bottom)
        if np.any(after-before>[.009,.012,.012,.026]):continue
        value=score(m,after)
        if value<cost:
            best=f,m,factor
            cost=value
        if factor==1 and best and after[0]<.018:break
    return best
