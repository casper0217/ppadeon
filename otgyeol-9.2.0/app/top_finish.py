"""Finish verified exposed vest sides and separated long cuffs."""
from PIL import Image
import numpy as np
import cv2 as cv
from vest_shape import ease,smooth

def finish(im,vest=False):
    if im is None or im.mode!='RGBA':return im,''
    box=im.getchannel('A').point(lambda v:255 if v>128 else 0).getbbox()
    if not box:return im,''
    l,t,r,b=box
    w,h=r-l,b-t
    if min(h,w)<300 or max(im.size)>=32000:return im,''
    m=np.asarray(im.getchannel('A').crop(box))>128
    y=np.arange(h,dtype='f')/h
    x=np.arange(im.width,dtype='f')[None,:]
    center=(l+r-1)/2
    if vest:
        # Only a continuous body with inward armholes. Ribbed fitted vests
        # already handled by torso_fit do not enter this branch.
        if not .5<w/h<1:return im,''
        a=m.argmax(1)
        z=m[:,::-1].argmax(1)
        radius=(w-a-z)*.5
        def med(u,v):return np.median(radius[(y>u)&(y<v)])
        chest=med(.43,.48)
        low=med(.93,.965)
        use=(y>.42)&(y<.966)
        if med(.17,.25)>.92*chest or med(.29,.31)>.95*chest:return im,''
        if np.max(abs(a[use]-z[use]))>.028*w or np.min(radius[use])<.94*chest:return im,''
        if np.min(m[use].sum(1)/(radius[use]*2))<.985:return im,''
        if not .985<low/chest<1.15:return im,''
        flare=low>chest*1.025
        goal=chest+(low-chest)*np.clip((y-.455)/.5,0,1) if flare else np.full_like(y,med(.48,.88))
        weight=ease((y-.39)/.13)
        def scale(v):
            ix=np.arange(h)
            # Carry the last stable width through the rounded hem corners.
            k=(y>.385)&(y<.968)
            src=smooth(np.interp(ix,ix[k],w/2-v[k]),h*.005)
            return 1+weight*(src/goal-1)
        left,right=scale(a),scale(z)
        if max(abs(left-1).max(),abs(right-1).max())>.055:return im,''
        out=im.copy()
        for j in range(int(.39*h),h,192):
            e=min(h,j+192)
            factor=np.where(x<center,left[j:e,None],right[j:e,None])
            sx=center+(x-center)*factor
            yy=np.broadcast_to(np.arange(e-j,dtype='f')[:,None],sx.shape)
            block=im.crop((0,t+j,im.width,t+e)).convert('RGBa')
            pix=cv.remap(np.asarray(block),sx.astype('f'),yy,cv.INTER_CUBIC)
            out.paste(Image.fromarray(pix,'RGBa').convert('RGBA'),(0,t+j))
        return out,'A라인 유지' if flare else '평행 정리'
    if not .85<w/h<1.35:return im,''
    # Need clear gaps between both cuffs and body before moving either one.
    gaps=[]
    for side in (m,m[:,::-1]):
        bottom=side[int(.92*h):int(.965*h)]
        if bottom[:,:int(w*.18)].mean()<.32:return im,''
        gap=np.flatnonzero(bottom[:,int(w*.12):int(w*.34)].mean(0)<.06)
        if not len(gap):return im,''
        gaps.append(.12+np.median(gap)/w)
    if abs(gaps[0]-gaps[1])>.04:return im,''
    hem=h-1-m[::-1].argmax(0)
    n=int(.17*w)
    diff=np.percentile(hem[:n],96)-np.percentile(hem[-n:],96)
    if not .002*h<abs(diff)<.023*h:return im,''
    f=(x-l)/w
    dx=ease((gaps[0]-f)/.095)-ease((gaps[1]-1+f)/.095)
    offset=(diff*.5*dx).astype('f')
    pad=int(abs(diff))+5
    if b+pad>im.height:return im,''
    out=im.copy()
    for j in range(int(h*.72),h+pad,192):
        e=min(j+192,h+pad)
        yy=np.arange(j,e,dtype='f')[:,None]
        sy=yy-j+pad+offset*ease((yy/h-.72)/.20)
        block=im.crop((0,t+j-pad,im.width,t+e+pad)).convert('RGBa')
        pix=cv.remap(np.asarray(block),np.broadcast_to(x,sy.shape),sy.astype('f'),cv.INTER_CUBIC)
        patch=Image.fromarray(pix,'RGBa').convert('RGBA')
        for u,v in [(0,int(l+w*gaps[0])),(int(r-w*gaps[1]),im.width)]:
            out.paste(patch.crop((u,0,v,e-j)),(u,t+j))
    return out,'소매 끝 정렬'

