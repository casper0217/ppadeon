import numpy as np
import cv2 as cv
from PIL import Image

def preserve(image,kind):
    if kind=='top':return lining(image)
    if kind not in ('bottom','long'):return ''
    w,h=image.size
    pants=kind=='bottom'
    left,top,right,end=(.32,.15,.68,.56) if pants else (.34,.50,.66,.96)
    box=(int(w*left),int(h*top),int(w*right),int(h*end))
    p=np.array(image.crop(box))
    a=p[:,:,3]
    red=p[:,:,0]
    warm=red.astype('int16')-p[:,:,2]
    if pants:
        # Only restore interior holes bounded by continuous waist fabric.
        _,labels,stats,_=cv.connectedComponentsWithStats((a<230).astype('uint8'))
        restore=np.zeros_like(a)
        for k,(x,y,b,d,n) in enumerate(stats[1:],1):
            if x*y==0 or x+b>=a.shape[1] or y+d>=a.shape[0]:continue
            if not .00008*w*h<n<.023*w*h or d<.026*h or b>.26*w:continue
            part=labels[y:y+d,x:x+b]==k
            if ((warm[y:y+d,x:x+b][part]>18)&(red[y:y+d,x:x+b][part]>160)).mean()<.55:continue
            # A flat warm studio backdrop seen through an opening is not a ribbon.
            # Require some retained material and a non-uniform surface.
            if np.std(red[y:y+d,x:x+b][part])<5:continue
            if (a[y:y+d,x:x+b][part]>65).mean()<.08:continue
            restore[y:y+d,x:x+b][part]=255
        protected=(a<230)&(restore==0)
        restore=cv.dilate(restore,np.ones((15,15),'uint8'))
        # Dilation may feather the surrounding cloth, never bridge to a separate hole.
        restore[protected]=0
    else:
        # Trace warm trim beside opaque dark cloth, excluding the open background.
        dark=((p[:,:,:3].max(2)<95)&(a>210)).astype('uint8')
        adjacent=cv.dilate(dark,np.ones((3,int(w*.024)|1),'uint8'))
        fabric=((red>112)&(red<239)&(warm>=14)&(adjacent>0)).astype('uint8')
        fabric=cv.morphologyEx(fabric,cv.MORPH_CLOSE,np.ones((7,5),'uint8'))
        _,labels,stats,_=cv.connectedComponentsWithStats(fabric)
        restore=np.zeros_like(a)
        for k,(x,y,b,d,n) in enumerate(stats[1:],1):
            if not (.075*h<d and .003*w<n/d<.065*w and b<.17*w):continue
            region=labels==k
            if (a[region]<245).mean()<.01:continue
            # Reject empty channels such as a warm background between two dark panels.
            if (a[region]>220).mean()<.12 or np.std(red[region])<5:continue
            restore[region]=255
        nearby=cv.dilate(restore,np.ones((9,int(.032*w)|1),np.uint8))>0
        restore[nearby & (red<233) & (warm>6)]=255
        restore=cv.GaussianBlur(restore,(5,5),.85)
    changed=np.count_nonzero(restore.astype('int16')-a>10)
    if changed<20:return ''
    if changed>.025*w*h:return ' · 원단 보호 범위 초과 보류'
    np.maximum(a,restore,out=a)
    image.paste(Image.fromarray(p),box[:2])
    return f" · {'허리끈' if pants else '밑단 테두리'} 투명도 복원 {changed}픽셀"



def lining(im):
    # Restore narrow enclosed alpha breaks only when their RGB matches opaque
    # woven material on both sides. Leave background-coloured gaps untouched.
    w,h=im.size
    box=(int(.28*w),int(.26*h),int(.72*w),int(.61*h))
    p=np.array(im.crop(box))
    a=p[:,:,3]
    _,lab,stats,_=cv.connectedComponentsWithStats((a<205).astype('uint8'))
    rgb=p[:,:,:3].astype('int16')
    paper=np.median(np.array(im.crop((0,0,w,max(1,h//20))))[::8,::8,:3],axis=(0,1))
    use=np.zeros_like(a)
    for k,(x,y,b,d,n) in enumerate(stats[1:],1):
        if min(x,y,a.shape[1]-x-b,a.shape[0]-y-d)<8:continue
        if not .00002*w*h<n<.002*w*h or d<.025*h or d<3*b:continue
        sl=np.s_[y:y+d,x-8:x+b+8]
        m=lab[sl]==k
        band=rgb[sl]
        edges=np.concatenate([band[:,:6],band[:,-6:]],axis=1)
        if min(a[sl][:,:6].mean(),a[sl][:,-6:].mean())<245:continue
        inside=band[m]
        if np.percentile(abs(inside-paper).max(1),10)<35:continue
        if np.percentile(abs(inside-np.median(edges,axis=(0,1))).max(1),85)>20:continue
        if np.std(inside[:,0])<4:continue
        use[sl][m]=255
    n=np.count_nonzero(use)
    if not n:return ''
    if n>.003*w*h:return ' · 안감 복원 보류'
    np.maximum(a,use,out=a)
    im.paste(Image.fromarray(p),box[:2])
    return f' · 안감 투명도 복원 {n}픽셀'
