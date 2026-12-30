"""Horizontal hip alignment for transparent front and back bottom previews."""
import numpy as np
import cv2 as cv
from PIL import Image

def _ease(x):
    t=np.clip(x,0,1)
    return t*t*(3-2*t)

def align(im,back=False):
    if im.mode!='RGBA':return im
    box=im.getchannel('A').point(lambda v:255 if v>128 else 0).getbbox()
    if not box:return im
    l,t,r,b=box
    h=b-t
    if min(h,r-l)<180 or im.width>=32767:return im
    n=int(.68*h)
    mask=np.asarray(im.getchannel('A').crop((0,t,im.width,t+n)))>128
    left=mask.argmax(1)
    right=im.width-1-mask[:,::-1].argmax(1)
    mid=(l+r-1)/2
    y=np.arange(n,dtype='f')/h
    radius=(right-left)/2
    offset=(right+left)/2-mid
    waist=round(np.median(offset[(y>.012)&(y<.055)]))
    if np.min(radius[y>.012])<.15*(r-l) or abs(waist)>.065*(r-l):return im
    if back and abs(waist)>.035*(r-l):
        from back_hip import correct
        extended=np.asarray(im.getchannel('A').crop((0,t,im.width,t+round(.77*h))))>128
        result=correct(im,box,extended,waist)
        if result is not None:return result
    def smooth(v,s):
        return cv.GaussianBlur(v.astype('f')[None],(0,0),s*h)[0]
    ramp=_ease((y-.058)/.048)
    taper=_ease((.455-y)/.105)
    side=(waist+(smooth(offset,.014)-waist)*ramp)*taper
    # Keep the waistband rigid. Spread the center movement along the front.
    center=waist*_ease((.66-y)/.23)
    goal=smooth(radius,.04)
    delta=(smooth(radius,.002)-goal)*ramp*taper
    if np.max(abs(delta))>.018*h or np.max(abs(side))>.065*(r-l):return im
    out=im.copy()
    x=np.arange(im.width,dtype='f')[None,:]
    for start in range(0,n,256):
        end=min(n,start+256)
        sl=slice(start,end)
        frac=np.clip((x-mid)/goal[sl,None],-1,1)
        blend=_ease((np.abs(frac)-.18)/.79)
        flow=center[sl,None]+blend*(side[sl,None]-center[sl,None]+delta[sl,None]*np.sign(frac))
        if np.max(np.abs(np.diff(flow,axis=1)))>.22 or np.max(abs(np.diff(flow,axis=0)),initial=0)>.38:return im
        patch=im.crop((0,t+start,im.width,t+end))
        yy=np.broadcast_to(np.arange(end-start,dtype='f')[:,None],flow.shape)
        pixels=cv.remap(np.asarray(patch.convert('RGBa')),(x+flow).astype('f'),yy,cv.INTER_CUBIC)
        out.paste(Image.fromarray(pixels,'RGBa').convert('RGBA'),(0,t+start))
    return out

