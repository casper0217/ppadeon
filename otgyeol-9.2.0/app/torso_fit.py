"""Fit exposed torso edges while leaving overlapping sleeves and shaped hems alone."""
import cv2 as cv
import numpy as np
from PIL import Image
from vest_shape import smooth,ease

def fit(im,mode='auto'):
    if im is None or im.mode!='RGBA':return im
    box=im.getchannel('A').point(lambda v:255 if v>128 else 0).getbbox()
    if not box:return im
    l,t,r,b=box
    h,w=b-t,r-l
    if min(h,w)<280 or not .45<w/h<1.55 or im.width>=32000:return im
    m=np.asarray(im.getchannel('A').crop(box))>128
    y=np.arange(h,dtype='f')/h
    core=(y>.43)&(y<.97)
    # Ignore separated sleeves, open fronts, side slits and strong asymmetry.
    if np.mean(m[core,w//2])<.998:return im
    a=m.argmax(1)
    z=m[:,::-1].argmax(1)
    radii=(w-a-z)/2
    if np.min(radii[core])<.26*w or np.percentile(abs(a[core]-z[core]),98)>.055*w:return im
    if np.mean(m[core].sum(1)/(2*radii[core]))<.99:return im
    def width(start,stop):
        return np.median(radii[(y>=start)&(y<stop)])
    chest=width(.425,.465)
    waist=width(.60,.68)
    hem=width(.91,.96)
    slope=(hem-chest)/chest
    if mode=='auto' and slope>=-.012:return im
    if slope<-.20 or waist<min(chest,hem)*.96 or waist>max(chest,hem)*1.05:return im
    if abs(width(.86,.89)-hem)>.045*chest:return im
    # Require a bare armhole or a short sleeve ending above the measured torso.
    arm=width(.26,.335)
    vest=arm<chest*1.02 and width(.085,.12)>arm*1.045
    tee=arm>chest*1.09 and width(.41,.44)<chest*1.04
    if not (vest or tee):return im
    if tee and np.max(radii[core])>chest*1.045:return im
    if mode not in ('auto','straight','flare'):return im
    # Keep chest volume, cap horizontal enlargement at the hem.
    target=min(chest*.70+waist*.30,hem*1.15)
    f=np.clip((y-.42)/.58,0,1)
    goal=target*(1+(.04 if mode=='flare' else 0)*f)
    if vest:
        # Leave a narrow seam allowance beneath the target edge near the armhole join.
        allowance=.006*w*np.exp(-((y-.411)/.048)**2)
    else:allowance=np.zeros_like(y)
    if goal[-1]>.495*w or goal[-1]>hem*1.20:return im
    start=.245 if vest else .435
    ramp=ease((y-start)/(.16 if vest else .12))
    rows=np.arange(h)
    valid=(y>start-.01)&(y<.974)
    def profile(v):
        return smooth(np.interp(rows,rows[valid],v[valid]),.0035*h)
    left=profile(w/2-a)
    right=profile(w/2-z)
    # Horizontal scaling distributes displacement across ribs without stretching a border.
    mid=(l+r-1)*.5
    x=np.arange(im.width,dtype='f')[None,:]-mid
    out=im.copy()
    for u in range(int(h*start),h,192):
        v=min(h,u+192)
        sl=slice(u,v)
        radius=np.where(x<0,left[sl,None],right[sl,None])
        factor=1+ramp[sl,None]*(radius/(goal+allowance)[sl,None]-1)
        if np.max(abs(factor-1))>.19:return im
        yy=np.broadcast_to(np.arange(v-u,dtype='f')[:,None],factor.shape)
        src=im.crop((0,t+u,im.width,t+v)).convert('RGBa')
        block=cv.remap(np.asarray(src),(x*factor+mid).astype('f'),yy,cv.INTER_CUBIC)
        # Limit isolated seam tips to the shared curve, with a subpixel soft edge.
        if vest:
            bound=goal[sl,None]+.6+(1-ease((y[sl,None]-.28)/.085))*.04*w
            cover=np.clip((bound-np.abs(x)+1)/2,0,1)
            block=np.rint(block*cover[:,:,None]).astype('uint8')
        out.paste(Image.fromarray(block,'RGBa').convert('RGBA'),(0,t+u))
    return out

