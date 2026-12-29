"""Optional straight silhouette for tapered rib-knit sleeveless tops."""
import numpy as np
import cv2 as cv
from PIL import Image

def fit(im):
    box=im.getchannel('A').point(lambda x:255 if x>128 else 0).getbbox()
    if not box:return im
    l,t,r,b=box
    w,h=r-l,b-t
    if not (800<w<10000 and 1.42<h/w<1.85):return im
    mask=np.asarray(im.getchannel('A').crop(box))>128
    left=mask.argmax(1)
    right=w-mask[:,::-1].argmax(1)
    widths=right-left
    chest=slice(int(.4*h),int(.46*h))
    foot=slice(int(.88*h),int(.95*h))
    span=np.median(widths[chest])
    if not (.83*w<span<.99*w and .73<np.median(widths[foot])/span<.95):return im
    # Require repeated vertical ribbing across the central half.
    patch=np.asarray(im.crop((l+w//4,t+h//2,r-w//4,t+3*h//4)).convert('L'),dtype='f')
    spec=np.abs(np.fft.rfft(patch[::8],axis=1)).mean(0)
    if spec[28:70].max()<=max(1e-5,1.85*np.median(spec[15:105])):return im
    center=np.median((left+right)[chest])/2
    target=span*1.006
    if center-target/2<3 or center+target/2>w-3:return im
    y=np.arange(h,dtype='f')
    def smooth(a):
        return cv.GaussianBlur(a.astype('f')[:,None],(1,0),h*.009).ravel()
    def ramp(z):
        z=np.clip(z,0,1)
        return z*z*(3-2*z)
    ids=np.arange(h)
    def side(a):
        return smooth(np.interp(ids,ids[:int(.96*h)],a[:int(.96*h)]))
    lo,hi=side(left),side(right)
    if np.max(abs((lo+hi)[chest]/2-center))>.04*w:return im
    blend=ramp((y/h-.38)/.12)
    scale=1+blend*((hi-lo)/target-1)
    shift=blend*((hi+lo)/2-center)
    if scale.min()<.71 or scale.max()>1.09:return im
    hem=h-mask[::-1].argmax(0)
    valid=np.flatnonzero(hem>.96*h)
    if len(valid)<.61*w:return im
    bottom=smooth(np.interp(np.arange(w),valid,hem[valid]))
    dy=(bottom-np.percentile(bottom[valid],75))*.91
    out=im.copy()
    raw=np.asarray(im.crop(box))
    x=np.arange(w,dtype='f')[None,:]
    for start in range(int(.38*h),h,192):
        sl=slice(start,start+192)
        mx=((x-center)*scale[sl,None]+center+shift[sl,None]).astype('f')
        my=y[sl,None]+ramp((y[sl,None]/h-.78)/.16)*dy[np.clip(mx.round().astype(int),0,w-1)]
        out.paste(Image.fromarray(cv.remap(raw,mx,my.astype('f'),cv.INTER_CUBIC)),(l,t+start))
    return out

