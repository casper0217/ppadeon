"""Conservative hanger removal on aligned RGB, before model inference."""
import cv2 as cv
import numpy as np
from PIL import Image
import studio

def collar(pic,a):
    # Look for a rail crossing the air gap above a dark round collar.
    l,t,w,h=cv.boundingRect(a)
    if not (w>470 and h>740 and 95<t<560 and abs(l+w/2-600)<65):return
    top=np.argmax(a,0)
    c=round(l+w/2)
    d=min(230,int(w*.29))
    peaks=[]
    for side in [-1,1]:
        xs=c+side*np.arange(60,d)
        v=cv.GaussianBlur(top[xs].astype('f')[None],(9,1),2)[0]
        peaks.append(xs[v.argmin()])
    left,right=peaks
    if min(c-left,right-c)<85 or abs(left+right-2*c)>32:return
    y=int(np.median(top[c-32:c+32]))
    if not (15<y-top[left]<82 and 15<y-top[right]<82):return
    g=cv.cvtColor(pic,cv.COLOR_RGB2GRAY)
    if np.median(g[y+5:y+20,c-65:c+65])>78:return
    rail=g[t-22:y-3,c-75:c+75]
    if (np.min(rail,0)<185).mean()<.88 or np.median(rail)<195:return
    # Interpolate only the short occluded sections on the two collar slopes.
    result=a.copy()
    for x,s in [(left,1),(right,-1)]:
        u=x+s*np.arange(0,min(65,(right-left)//4))
        edge=top[u]
        if min(edge)<t-3 or max(edge)>y+10:return
        line=np.interp(np.arange(len(u)),[0,len(u)-1],[edge[0],edge[-1]])
        rows=np.arange(t-3,y+21)[:,None]
        wire=(g[rows,u]>82)&(g[rows,u]<195)&(rows>=line-3)&(rows<=line+17)
        hits=np.where(wire.sum(0)>=3)[0]
        if len(hits)<4 or len(hits)>49:return
        i=max(0,hits[0]-2);j=min(len(u)-1,hits[-1]+3)
        cols=u[i:j+1]
        base=np.linspace(edge[i],edge[j],len(cols))
        result[t-3:y+21,cols]=rows>=base
    return result

def prepare(im,kind):
    if kind not in ('bottom','top','vest','long') or im.width<900:return im,''
    pic,a,k,wood=studio.segment(im)
    H,W=a.shape
    w,h=im.size
    if W!=1200 or abs(H*w/W-h)>2:return im,''
    if kind=='bottom' and wood and k=='bottom':
        patches=studio.waist(pic,a,wood)
        if len(patches)!=2:return im,''
        end=max(p[3] for p in patches)
        if not wood[1]+wood[3]<end<.35*H:return im,''
        # Extend donor overlap below the jaws so the return blend stays on cloth.
        patches=[(l,r,t,b+10,d,v) for l,r,t,b,d,v in patches]
        work=studio.retouch(np.asarray(im),patches,[])
        message='누끼 전 집게 2곳 보정 · 허리 밴딩 복원'
    elif kind!='bottom' and not wood:
        a=collar(pic,a)
        if a is None:return im,''
        end=int(np.argmax(a,0)[600]+46)
        if kind=='vest':end=max(end,int(cv.boundingRect(a)[1]+.15*H))
        work=np.array(im)
        message='누끼 전 옷걸이 제거 · 뒷목 복원'
    else:return im,''
    # Replace fixture pixels only on the background side of the guide.
    bg=np.median(pic[:end:4,75:165:3],axis=(0,1))
    if min(bg)<178 or np.ptp(bg)>42:return im,''
    stop=round(end*w/W)
    zone=work[:stop]
    mask=cv.resize(a[:end].astype('f'),(w,stop),interpolation=cv.INTER_LINEAR)
    if kind!='bottom':
        # Only clone the narrow neutral wire, never the centre label.
        top=np.argmax(a,0)
        c=round(cv.boundingRect(a)[0]+cv.boundingRect(a)[2]/2)
        y=int(np.median(top[c-32:c+32]))
        for sign in (-1,1):
            xs=c+sign*np.arange(60,min(230,int(cv.boundingRect(a)[2]*.29)))
            peak=xs[top[xs].argmin()]
            x0,x1=sorted([round((peak+sign*6)*w/W),round((peak-sign*64)*w/W)])
            xx=np.arange(x0,x1)
            base=np.interp(xx*W/w,np.arange(W),top)*w/W
            yy=np.arange(round((y+20)*w/W))[:,None]
            block=zone[:len(yy),x0:x1]
            gray=cv.cvtColor(block,cv.COLOR_RGB2GRAY)
            target=(yy>=base-2)&(yy<base+26*w/W)&(gray>49)&(gray<225)
            target=cv.dilate(target.astype("uint8"),np.ones((5,5),"uint8"))>0
            donor=zone[round(24*w/W):len(yy)+round(24*w/W),x0:x1].copy()
            if not target.any() or np.percentile(donor[target],95)>92:return im,''
            block[target]=donor[target]
    outside=mask<.5
    if kind=='vest':
        # Remove lateral loops without flattening the armhole edging.
        outside &= (cv.cvtColor(zone,cv.COLOR_RGB2GRAY)>78)|(np.arange(stop)[:,None]<round((y+5)*w/W))
    if kind in ('top','long'):
        outside[:, :c-240]=False
        outside[:, c+240:]=False
    zone[outside]=np.uint8(bg)
    return Image.fromarray(work),message

def tail(im):
    from shirt_tail import clean
    trial=clean(im)
    if trial is None:return im,''
    a=np.asarray(im.getchannel('A'))
    b=np.asarray(trial.getchannel('A'))
    lost=(a>128)&(b<=128)
    total=np.count_nonzero(a>128)
    if not .001*total<lost.sum()<.022*total:return im,''
    l,t,r,bot=im.getbbox()
    yy,xx=np.nonzero(lost)
    if yy.min()<bot-.115*(bot-t) or abs(xx.mean()-(l+r)/2)>.165*(r-l):return im,''
    if np.max(lost.sum(0))>.045*(bot-t):return im,''
    return trial,' · 앞판 경계 대조 후 뒷밑단 정리'
