"""Repair clip zones from adjacent folds on the same half of the waistband."""
import numpy as np
import cv2 as cv
from PIL import Image

def repair(image,rgb,patches):
    w,h=image.size
    k=w/1200
    out=np.array(image)
    count=0
    for l,r,t,b,*_ in patches:
        reverse=l+r>1200
        p=out[:,::-1] if reverse else out
        src=rgb[:,::-1] if reverse else rgb
        if reverse:l,r=1200-r,1200-l
        L,R,T,B=[round(z*k) for z in (l,r,t,b)]
        width=R-L
        offset=width+round(5*k)
        start=L-round(1.55*width)
        stop=R+offset+round(10*k)
        low=T-round(16*k)
        high=B+round(24*k)
        if start<0 or stop>w//2 or low<0 or high>=h:continue
        # Do not patch across a folded side seam or an existing garment edge.
        if (p[T:B,start:start+round(3*k),3]>100).mean()>.02:continue
        gray=cv.cvtColor(src[low:high,start:stop],cv.COLOR_RGB2GRAY).astype('f')
        blur=cv.GaussianBlur(gray,(0,0),max(1,k*.65))
        step=max(2,round(k*1.7))
        diff=blur[:-2*step]-blur[2*step:]
        # A sustained transition excludes the thin hanger rail above the band.
        diff=np.minimum(diff,blur[:-2*step]-blur[np.minimum(np.arange(len(diff))+step*5,len(blur)-1)])
        diff[round(39*k):]=0
        peak=diff.argmax(0)
        edge=peak+step+low
        xs=np.arange(start,stop)
        sel=(xs>=L+offset)&(xs<R+offset)&(diff.max(0)>25)
        if sel.sum()<width*.78:continue
        slope,intercept=np.polyfit(xs[sel],edge[sel],1)
        if abs(slope)>.24 or np.median(abs(edge[sel]-xs[sel]*slope-intercept))>3*k:continue
        anchor=np.where((xs<L-2*k)&(xs>L-12*k)&(diff.max(0)>25))[0]
        if len(anchor)<k*4:continue
        y1=np.median(edge[anchor])
        y2=R*slope+intercept
        if abs(y1-y2)>.22*width:continue
        edges=p[low:B,L-round(5*k):R+round(5*k),3]>127
        if not edges.any(0).all():continue
        ends=edges.argmax(0)+low
        y1=np.median(ends[:round(5*k)])
        y2=np.median(ends[-round(5*k):])
        if abs(y1-y2)>.22*width:continue
        if abs(y2-(R*slope+intercept))>5*k:continue
        yy,xx=np.mgrid[low:B,L:R]
        line=y1+(y2-y1)*(xx-L)/width
        sx=xx+offset
        sy=yy-line+edge[sx-start]+1.35*k
        tex=cv.remap(src,sx.astype('f'),sy.astype('f'),cv.INTER_LINEAR)
        blend=np.clip(np.minimum(np.minimum(xx-L,R-1-xx)/(3*k),(B-yy-6*k)/(9*k)),0,1)
        blend=np.maximum(blend,np.clip((yy-line+3*k)/k,0,1)*np.clip((6*k-yy+line)/(4*k),0,1))
        block=p[low:B,L:R]
        block[:,:,:3]=np.rint(block[:,:,:3]*(1-blend[...,None])+tex*blend[...,None])
        block[:,:,3]=np.clip((yy-line+.5)*255,0,255).astype('uint8')
        count+=1
        # Follow the outside contour using the intact camera pixels.
        if (p[low:high,start:start+round(3*k),3]>100).any():continue
        a=p[low:high,start:L,3]
        g=blur[:,:L-start]
        if g.shape[1]<10:continue
        hit=g<((np.median(g[:,:5])+np.median(g[-20:,-6:]))*.5)
        x=hit.argmax(1).astype('f')
        ok=hit.any(1)&(x>3)&(x<L-start-4)&(np.arange(len(x))+low>y1+4*k)
        if ok.sum()<width*.65:continue
        smooth=cv.GaussianBlur(np.interp(np.arange(len(x)),np.where(ok)[0],x[ok])[:,None],(1,0),sigmaX=0,sigmaY=3*k)[:,0]
        iy,ix=np.indices(a.shape)
        amt=np.clip(np.minimum((iy+low-y1-4*k)/(6*k),(high-low-iy)/(9*k)),0,1)
        amt*=np.clip((L-start-ix-1)/(2*k),0,1)
        dist=ix-smooth[:,None]
        if np.median(abs(a.argmax(1)[ok]-smooth[ok]))>10*k:continue
        region=p[low:high,start:L]
        original=src[low:high,start:L]
        colors=original[iy,np.maximum(ix,np.minimum(L-start-1,np.ceil(smooth+1.2*k).astype(int)[:,None]))]
        region[:,:,:3]=np.rint(region[:,:,:3]*(1-amt[...,None])+colors*amt[...,None])
        a[:]=np.rint(a*(1-amt)+amt*np.clip((dist+.5)*255,0,255))
    if not count:return image,0
    result=Image.fromarray(out)
    result.info.update(image.info)
    return result,count



