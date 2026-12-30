"""Generate a review-only restoration of a collapsed plain short sleeve."""
import numpy as np
import cv2 as cv
from PIL import Image

def restore(im):
    if im.mode!='RGBA' or min(im.size)<400 or max(im.size)>=32000:return None
    w,h=im.size
    a=np.asarray(im)
    # Use a cleaned mask for measurements only; retain the high resolution edge.
    n=max(5,round(min(w,h)*.012))
    m=cv.morphologyEx((a[:,:,3]>170).astype('uint8'),cv.MORPH_OPEN,np.ones((n,n),'uint8'))
    _,labels,stats,_=cv.connectedComponentsWithStats(m)
    if len(stats)<2:return None
    idx=1+stats[1:,4].argmax()
    l,t,W,H,count=stats[idx]
    if count<.13*w*h or not .6<W/H<1.65:return None
    m=labels[t:t+H]==idx
    L=m.argmax(1)
    R=w-1-m[:,::-1].argmax(1)
    y=np.arange(H)/H
    # Find the torso from the stable section below both sleeves.
    band=(y>.62)&(y<.82)
    width=np.median((R-L)[band])
    if not .34*W<width<.78*W or np.ptp((R-L)[band])>.095*width:return None
    rows=np.arange(H)
    def trend(v):
        return np.polyval(np.polyfit(rows[band],v[band],1),rows)
    left,right=trend(L),trend(R)
    if np.max(np.abs(np.diff(left+right)))>.22:return None
    side=(y>.26)&(y<.57)
    reach=np.array([np.percentile((left-L)[side],97),np.percentile((R-right)[side],97)])
    if min(reach)<width*.075 or max(reach)<width*.29 or min(reach)>.60*max(reach):return None
    sign=1 if reach[1]>reach[0] else -1
    far=R-right if sign==1 else left-L
    near=left-L if sign==1 else R-right
    support=np.where((far>.085*width)&(y>.15)&(y<.68))[0]
    if len(support)<.16*H or y[support[-1]]>.63:return None
    peak=support[far[support].argmax()]
    if not .28<y[peak]<.55 or far[peak]>.75*width:return None
    if np.median(far[band])>.025*width or np.max(near[band])>.05*width:return None
    # Reject high contrast prints, patches or mismatched colours on the sleeves.
    colors=[]
    for s in (sign,-sign):
        region=[]
        for j in support[::5]:
            x1,x2=(right[j]+.035*width,R[j]-.018*width) if s==1 else (L[j]+.018*width,left[j]-.035*width)
            if x2-x1>.035*width:region.append(a[t+j,int(x1):int(x2):4,:3])
        if not region:return None
        pixels=np.concatenate(region).astype('f')
        med=np.median(pixels,axis=0)
        if np.mean(np.max(abs(pixels-med),axis=1)>48)>.012:return None
        colors.append(med)
    if np.max(abs(colors[0]-colors[1]))>22:return None
    # Remove disconnected rack components. Limit the preview to the garment.
    out=a.copy()
    out[:max(0,t-n),:,3]=0
    out[t+H+n:,:,3]=0
    # A pale support board can be connected at the neck and lower hem.
    if min(colors[0])>195:
        gray=cv.cvtColor(a[t:t+H,:,:3],cv.COLOR_RGB2GRAY)
        x=int(np.median((left+right)*.5))
        level=np.median(gray[band,x-int(width*.22):x+int(width*.22)])
        if level>190:
            strip=gray[:,x-int(width*.43):x+int(width*.43)]
            ends=np.flatnonzero((np.median(strip,1)>level-18)&(y>.77))
            if len(ends) and ends[-1]<H*.96:
                j=ends[-1]
                floor=j-int(.03*H)
                hits=gray[floor:j+int(.025*H)]>level-18
                last=hits.shape[0]-1-hits[::-1].argmax(0)+floor
                stable=np.flatnonzero(abs(np.arange(w)-x)<.474*width)
                last=np.interp(np.arange(w),stable,last[stable])
                edge=cv.GaussianBlur(last.astype('f')[None],(0,0),max(1,width*.004))[0]
                out[t+floor:,:,3]=np.minimum(out[t+floor:,:,3],np.clip(edge-np.arange(floor,h-t)[:,None]+.8,0,1)*255)
            upper=a[t:t+int(.16*H)]
            hit=(gray[:len(upper)]>level-19)&m[:len(upper)]&(upper[:,:,3]>235)
            hit=cv.morphologyEx(hit.astype('uint8'),cv.MORPH_OPEN,np.ones((max(3,n//2),)*2,'uint8')).astype(bool)
            tint=upper[:,:,2].astype('f')-upper[:,:,0]
            if np.median(a[t+int(.7*H),x-50:x+50,2].astype('f')-a[t+int(.7*H),x-50:x+50,0])>1:
                hit&=tint>=0
            first=hit.argmax(0)
            neck=(abs(np.arange(w)-x)<.235*width)&hit.any(0)
            first=np.interp(np.arange(w),np.flatnonzero(hit.any(0)),first[hit.any(0)]) if hit.any() else first
            start=cv.GaussianBlur(first.astype('f')[None],(0,0),max(1,width*.009))[0]
            out[:t+len(hit),neck,3]=np.minimum(out[:t+len(hit),neck,3],np.clip(np.arange(-t,len(hit))[:,None]-start[neck]+.7,0,1)*255)
    start=int(.018*H)
    stop=int(.615*H)
    X=np.arange(w,dtype='f')[None,:]
    axis=(left+right)/2
    if np.min(axis[support]-max(reach)-width/2)<0 or np.max(axis[support]+max(reach)+width/2)>=w:return None
    for j in range(start,stop,192):
        k=min(stop,j+192)
        pos=y[j:k,None]
        xx=2*axis[j:k,None]-X
        arm=right[j:k,None] if sign==1 else left[j:k,None]
        # Blend toward the shoulder only above the chest. Never copy the chest pocket.
        dist=(xx-arm)*sign/width
        blend=np.clip((dist+.25*np.clip((.20-pos)/.10,0,1))/.018,0,1)
        blend*=np.clip((pos-.018)/.017,0,1)*np.clip((.615-pos)/.04,0,1)
        src=out[t+j:t+k]
        yy=np.broadcast_to(np.arange(k-j,dtype='f')[:,None],xx.shape)
        ref=cv.remap(src,xx.astype('f'),yy,cv.INTER_LINEAR)
        alpha=blend.astype('f')[:,:,None]
        alpha[:,:,0]=np.where((pos<.185)&(src[:,:,3]>120)&(ref[:,:,3]<120),np.clip(blend*1.5,0,1),alpha[:,:,0])
        src[:]=np.rint(src*(1-alpha)+ref*alpha).astype('uint8')
    # Remove isolated translucent edges left by the shoulder overlap.
    band=out[t:t+int(.20*H),:,3]
    edge=np.where(np.arange(w)<axis[0]-.32*width,True,False) if sign==1 else np.arange(w)>axis[0]+.32*width
    band[:,edge]=np.clip((band[:,edge].astype('f')-115)*5,0,255)
    return Image.fromarray(out)

