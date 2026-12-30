"""Optional preview for long-sleeve shirt fronts with a visible second hem."""
import numpy as np
import cv2 as cv
from PIL import Image

def clean(im):
    if im.mode!='RGBA':return None
    box=im.getchannel('A').point(lambda v:255 if v>128 else 0).getbbox()
    if not box:return None
    l,t,r,b=box
    w,h=r-l,b-t
    if min(w,h)<350 or not .78<w/h<1.4:return None
    # Separate cuffs from the shirt tail.
    band=np.asarray(im.getchannel('A').crop((l,t+int(.90*h),r,t+int(.945*h))))>128
    col=np.flatnonzero(band.mean(0)>.65)
    groups=[g for g in np.split(col,np.where(np.diff(col)>1)[0]+1) if len(g)>.06*w]
    if len(groups)!=3:return None
    g=groups[1]
    if not .43*w<len(g)<.74*w or abs(g.mean()-w/2)>.06*w:return None
    left=l+g[0]-int(.045*w)
    right=l+g[-1]+int(.045*w)
    W=right-left
    H=round(W*.25)
    a=np.asarray(im.crop((left,b-H,right,b)).resize((1000,250)))
    m=a[:,:,3]>150
    bot=249-m[::-1].argmax(0)
    if min(bot[120:880])<120 or np.median(bot[420:580])<230:return None
    gray=cv.cvtColor(a[:,:,:3],cv.COLOR_RGB2GRAY).astype('f')
    gray=cv.GaussianBlur(gray,(7,3),1.6,sigmaY=.65)
    # A folded seam has a darker band above a brighter exposed back panel.
    grad=cv.blur(np.roll(gray,-2,0)-np.roll(gray,2,0),(5,1))
    Y=np.arange(250)[:,None]
    gap=bot-Y
    ridge=(gray-np.roll(gray,5,0))
    score=np.clip((grad+.22*ridge)/9,-1,1.55)
    score[(gap<8)|(gap>79)|(~m)]=-3
    score[gap==1]=.22
    score[(gap>=2)&(gap<8)]=.04
    # Follow the front edge in image coordinates, allowing sloped side corners.
    start,end=65,936
    cost=score[:,start].copy()
    parent=np.zeros_like(score,dtype=np.int8)
    for x in range(start+1,end):
        v=np.pad(cost,1,constant_values=-1e6)
        prev=np.stack([v[:-2]-.17,cost,v[2:]-.17])
        parent[:,x]=prev.argmax(0)-1
        cost=score[:,x]+prev.max(0)
    xs=np.arange(start,end)
    path=np.empty(len(xs),dtype='i')
    path[-1]=cost.argmax()
    for j in range(len(xs)-1,0,-1):
        path[j-1]=path[j]+parent[path[j],xs[j]]
    diff=bot[xs]-path
    active=diff>10
    if active.mean()<.32 or np.percentile(diff,85)<21:return None
    if np.mean(grad[path[active],xs[active]]>4)<.36:return None
    if np.median(diff[350:510])<10:return None
    if np.count_nonzero(diff>75)>12:return None
    # Interpolate weak sections only between supported runs. Do not cut
    # stitching on the far panel once the exposed layer has ended.
    strong=(grad[path,xs]>3.4)&(diff>=8)
    support=cv.blur(strong.astype('f')[None],(41,1))[0]>.32
    good=strong&support
    if good.sum()<175:return None
    ix=np.flatnonzero(good)
    runs=np.split(ix,np.flatnonzero(np.diff(ix)>155)+1)
    ix=max(runs,key=len)
    if len(ix)<175:return None
    ax=xs[ix]
    ay=path[ix].astype(float)
    # Local robust linear fits follow a curved hem without toggling between layers.
    knots=np.arange(0,1000,4)
    curve=[]
    for k in knots:
        dx=ax-k
        weight=np.exp(-.5*(dx/40)**2)
        base=np.column_stack((dx,np.ones_like(dx)))
        ww=weight
        for _ in range(3):
            coef=np.linalg.lstsq(base*ww[:,None],ay*ww,rcond=None)[0]
            ww=weight/np.maximum(1,abs(base@coef-ay)/3)
        curve.append(coef[1])
    u=np.arange(1000)
    fit=np.interp(u,knots,curve)-1.8
    end=ax[-1]
    slope=(fit[end]-fit[end-48])/48
    fit[end:]=fit[end]+np.clip(slope,-.48,.32)*(u[end:]-end)
    fit=cv.GaussianBlur(fit[None],(0,0),9)[0]
    # Blend back into the outer contour at the two joins.
    distance=np.minimum(u-ax[0]+103,ax[-1]+142-u)
    weight=np.clip(distance/83,0,1)
    weight=weight*weight*(3-2*weight)
    line=(bot+3-weight*np.maximum(0,bot+3-fit)).astype('f')
    smooth=cv.GaussianBlur(line[None],(0,0),26)[0]
    line[170:880]=smooth[170:880]-.55
    line[(u<32)|(u>965)]=255
    bound=cv.resize(line[None],(W,1))*H/250
    alpha=np.array(im.getchannel('A'))
    patch=alpha[b-H:b,left:right]
    patch[:]=np.minimum(patch,np.clip((bound-np.arange(H)[:,None]+.4)/1.8,0,1)*255)
    out=im.copy()
    out.putalpha(Image.fromarray(alpha))
    return out

