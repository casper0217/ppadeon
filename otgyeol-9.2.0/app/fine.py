import cv2 as cv
import numpy as np
from PIL import Image

def pull(rgb,mask):
    h,w=rgb.shape[:2]
    if not 1.15<h/w<1.8 or w<1500:return False
    a=np.asarray(mask)
    l,r=int(w*.36),int(w*.64)
    center=a[:,l:r]>100
    bottom=h-1-center[::-1].argmax(0)
    top=np.median(bottom)
    end=int(bottom.max())
    if not (.35*h<top<.84*h and .011*h<end-top<.047*h):return False
    x=int(np.median(np.where(bottom>end-.005*h)[0]))+l
    u=round(w*.024)
    y0=end-round(u*1.16)
    y1=end+u//3
    box=(x-u,y0,x+u,y1)
    area=a[y0:y1,x-u:x+u]
    color=rgb[y0:y1,x-u:x+u].astype('f')
    if color.shape[:2]!=(y1-y0,2*u):return False
    bg=np.median(color[-u//8:],axis=(0,1))
    dist=np.max(np.abs(color-bg),axis=2)
    if bg.min()<160 or np.percentile(dist[-u//8:],95)>8:return False
    edges=(dist>16).astype('uint8')
    solid=cv.morphologyEx(edges,cv.MORPH_CLOSE,np.ones((3,3),'uint8'))
    n,labels,stats,centers=cv.connectedComponentsWithStats(1-solid)
    holes=[]
    for j in range(1,n):
        xx,yy,bw,bh,count=stats[j]
        cx,cy=centers[j]
        if (xx>0 and yy>0 and xx+bw<2*u and yy+bh<len(area)
            and abs(cx-u)<u*.18 and u*.12<bw<u*.52 and .06*u<bh<.35*u
            and count>.012*u*u and np.median(dist[labels==j])<8):
            holes.append((cy,j))
    if len(holes)!=2:return False
    holes.sort()
    if not (.40*u<holes[1][0]-holes[0][0]<.92*u and holes[1][0]>.72*u):return False
    # Keep enclosed metal highlights and limit edits to this confirmed pull.
    outside=np.isin(labels,np.unique(np.r_[labels[-1],labels[:,0],labels[:,-1]]))
    matte=(~outside)|(solid>0)
    for _,j in holes:matte[labels==j]=False
    yy,xx=np.indices(area.shape)
    zone=(abs(xx-u)<.39*u)&(yy>=max(0,holes[0][0]-.16*u))
    m=cv.GaussianBlur(matte.astype('f'),(3,3),.55)
    if not .15<np.mean(m[zone]>.5)<.65:return False
    patch=np.where(zone,np.rint(m*255),area).astype('uint8')
    mask.paste(Image.fromarray(patch),box)
    return True


def sleeve(rgb,mask):
    # Only trim a low-opacity halo against a flat, bright backdrop.
    w,h=mask.size
    count=0
    for x in [0,int(w*.81)]:
        box=(x,int(h*.30),x+int(w*.19),int(h*.80))
        a=np.array(mask.crop(box))
        y,z=np.where((a>0)&(a<174))
        if not len(y):continue
        dx=cv.Sobel(a,cv.CV_32F,1,0)[y,z]
        dy=cv.Sobel(a,cv.CV_32F,0,1)[y,z]
        strength=np.maximum(np.hypot(dx,dy),1)
        xi=z+x;yi=y+box[1]
        def sample(step):
            return rgb[np.clip(yi+np.rint(dy*step/strength).astype(int),0,h-1),
                       np.clip(xi+np.rint(dx*step/strength).astype(int),0,w-1)].astype('f')
        bg,far,fg,px=sample(-9),sample(-14),sample(9),sample(0)
        good=(strength>35)&(bg.min(1)>192)&(fg.max(1)<120)&(np.abs(bg-far).max(1)<7)&(np.abs(px-bg).max(1)<20)
        est=np.clip(((bg-px)*(bg-fg)).sum(1)/np.maximum(((bg-fg)**2).sum(1),1),0,1)
        before=a[y,z]
        new=np.minimum(before,np.rint(est*255)).astype('uint8')
        # Taper the correction at transitions instead of switching abruptly.
        change=np.zeros_like(a,dtype='f')
        change[y[good],z[good]]=before[good]-new[good]
        smooth=cv.GaussianBlur(change,(7,7),1.25)[y,z]
        blend=np.clip((50-np.abs(px-bg).max(1))/30,0,1)
        delta=np.minimum(smooth, np.maximum(before.astype('f')-est*255,0))*blend
        a[y,z]=np.rint(before-delta).astype('uint8')
        count+=int(np.sum(before!=a[y,z]))
        mask.paste(Image.fromarray(a),box)
    return count


def inspect_edges(rgb,mask,bottom):
    # Work on narrow regions. Never remove opaque pixels or dark threads.
    w,h=mask.size
    boxes=[(.39,.59,.61,.88)] if bottom else [(0,.32,.18,.78),(.82,.32,1,.78)]
    notes=[]
    for l,t,r,b in boxes:
        x,y,u,v=int(w*l),int(h*t),int(w*r),int(h*b)
        if min(u-x,v-y)<40:continue
        region=(x,y,u,v)
        a=np.array(mask.crop(region))
        gray=cv.cvtColor(rgb[y:v,x:u],cv.COLOR_RGB2GRAY)
        strong=(a>=180).astype('uint8')
        near=cv.dilate(strong,np.ones((25,25),'uint8'))>0
        local=cv.dilate(strong,np.ones((7,7),'uint8'))>0
        # Suspect dark original detail just outside the cut on bright backdrops.
        risk=(a<16)&near&(gray<110)&(cv.dilate(gray,np.ones((15,15),'uint8'))>205)
        if risk.sum()>24:notes.append(f'원단 손실 의심 {x+int(np.median(np.where(risk)[1]))}px 부근 확인')
        hi=cv.dilate(gray,np.ones((9,9),'uint8'))
        lo=cv.erode(gray,np.ones((9,9),'uint8'))
        weak=(a>0)&(a<=48)&~local&near&(gray>207)&(hi-lo<=5)
        if bottom:
            # Limit to the gap between two opaque legs.
            weak &= (np.maximum.accumulate(strong,axis=1)>0)&(np.maximum.accumulate(strong[:,::-1],axis=1)[:,::-1]>0)
        n=int(weak.sum())
        if n:
            a[weak]=0
            mask.paste(Image.fromarray(a),region)
            notes.append(f'밝은 배경 잔상 {n}픽셀 정리 확인')
    return notes
