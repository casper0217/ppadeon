from pathlib import Path
import cv2 as cv
import numpy as np
from PIL import Image

def finish(im):
    pic=im.convert('RGBA')
    pic.thumbnail((2000,3000),Image.Resampling.LANCZOS)
    p=np.array(pic)
    a=p[:,:,3]
    h,w=a.shape
    n,labels,stats,_=cv.connectedComponentsWithStats((a>65).astype('uint8'))
    if n<2:return
    main=1+stats[1:,4].argmax()
    x,t,b,H,area=stats[main]
    if min(x,t,w-x-b,h-t-H)<3 or H<.45*h or b<.28*w or H/b<.9:return
    if area<.95*(a>65).sum():return
    body=labels==main
    widths=body.sum(1)
    top=int(np.where(widths>b*.107)[0][0])
    if top-t>.22*H:return
    cx=int(np.median(np.nonzero(body[top:top+int(.045*H)])[1]))
    if abs(cx-(x+b/2))>.16*b:return
    # Look for a thin suspension wire followed by a continuous shoulder line.
    y0=max(0,top-int(.22*H))
    wire=np.any(a[y0:top,cx-b//8:cx+b//8]>12,axis=1)
    if wire.sum()<max(7,.009*H):return
    rgb=p[:,:,:3]
    dy=int(.17*b)
    region=rgb[top:top+dy,cx-dy:cx+dy].copy()
    red,green,blue=cv.split(region.astype('float32'))
    yy,xx=np.indices(red.shape)
    middle=abs(xx-dy)<.135*b
    denim=np.median(blue-red)>8 and np.median(red)<155
    warm=np.median(red-blue)>10
    stand=widths[top+int(.012*b)]>.24*b
    cut=top
    if denim:
        pale=(red>161)&(green>159)&(blue>161)
        profile=[]
        for col in range(dy-int(.034*b),dy+int(.034*b)):
            hit=np.where((red[:,col]<139)&(a[top:top+dy,cx-dy+col]>130))[0]
            if len(hit):profile.append(hit[0])
        if profile and np.median(profile)<.06*b:
            cut+=int(np.median(profile))
    elif warm:
        pale=(blue-red>2)&(blue>145)
    else:
        pale=(blue-red>4)&(blue>194)
    mask=(pale&middle&(a[top:top+dy,cx-dy:cx+dy]>80)&(yy<(.123 if stand else .082)*b)).astype('uint8')
    n,cc,st,_=cv.connectedComponentsWithStats(cv.dilate(mask,np.ones((5,5),'uint8')))
    use=np.zeros_like(mask)
    for i,(u,v,bw,bh,size) in enumerate(st[1:],1):
        if v<.022*b and u<dy+.045*b and u+bw>dy-.045*b and size>.00035*b*b:
            use[cc==i]=1
    if use.any() and use.sum()<.018*b*b:
        use=cv.dilate(use,np.ones((7,7),'uint8'))
        if stand and not warm and not denim:
            # Include dark shadow immediately beside the wire.
            use=cv.dilate(use,np.ones((5,13),'uint8'))
        region[:]=cv.inpaint(region,use,5,cv.INPAINT_TELEA)
        rgb[top:top+dy,cx-dy:cx+dy]=region
    if denim:
        # Sample from the first continuous fabric band, avoiding transparent RGB.
        valid=(red<155)&(blue>red+4)&(a[top:top+dy,cx-dy:cx+dy]>190)
        onset=np.where(valid[:,dy-int(.04*b):dy+int(.04*b)].mean(1)>.84)[0]
        if not len(onset) or onset[0]>.067*b:return
        cut=top+int(onset[0])
        repair=(use>0)&(yy>=cut-top)
        src_y=np.clip(yy+int(.009*b),0,dy-1)
        src_x=np.rint(dy+(xx-dy)*.67).astype(int)
        raw=np.stack((red,green,blue),axis=2).astype('uint8')
        target=raw[src_y,src_x]
        region[:]=raw
        repair &= (red>155) | (blue-red<4)
        region[repair]=target[repair]
        rgb[top:top+dy,cx-dy:cx+dy]=region
    if stand:cut+=max(1,int(.004*b))
    a[:cut]=0
    a[cut]=(a[cut].astype('f')*.55).astype('uint8')
    a[cv.dilate(body.astype('uint8'),np.ones((11,11),'uint8'))==0]=0
    result=Image.fromarray(p)
    crop=result.crop((x-2,cut-1,x+b+2,t+H+2))
    scale=min(1740/crop.width,2670/crop.height)
    crop=crop.resize((round(crop.width*scale),round(crop.height*scale)),Image.Resampling.LANCZOS)
    out=Image.new('RGBA',(2000,3000))
    out.paste(crop,((2000-crop.width)//2,(3000-crop.height)//2))
    if im.info.get('icc_profile'):out.info['icc_profile']=im.info['icc_profile']
    return out


