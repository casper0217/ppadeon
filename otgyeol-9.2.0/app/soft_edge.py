import numpy as np
import cv2 as cv
from PIL import Image

def soften(im):
    if im.mode!='RGBA':return None
    box=im.getchannel('A').getbbox()
    if not box:return None
    l,t,r,b=box
    if min(r-l,b-t)<180:return None
    size=max(r-l,b-t)
    sigma=min(24,max(2,size*.0055))
    pad=int(sigma*4)+2
    a=np.array(im.getchannel('A').crop((l,t,r,b)))
    y0=int(.55*(b-t))
    mask=np.pad(a[y0:].astype('f')/255,pad)
    def blur(s):
        return cv.GaussianBlur(mask,(0,0),s)[pad:-pad,pad:-pad]
    edge=blur(sigma)
    small=blur(max(.8,sigma*.23))
    old=a[y0:]/255.
    # Limit smoothing to convex tips. Never grow the silhouette.
    strength=np.clip((small-edge-.06)/.16,0,1)
    strength[:pad]=0
    target=np.clip((edge-.47)*sigma*2.35+.5,0,1)
    new=np.minimum(old,target+.12*(1-strength))
    new[edge<.39]=0
    new[:pad]=old[:pad]
    if (old-new).sum()>old.sum()*.003:return None
    a[y0:]=np.rint(new*255)
    result=im.copy()
    alpha=im.getchannel('A')
    alpha.paste(Image.fromarray(a),(l,t))
    result.putalpha(alpha)
    return result

def waist_finish(im):
    box=im.getchannel("A").getbbox()
    if not box or box[3]-box[1]<180:return im
    l,t,r,b=box
    H=int((b-t)*.36)
    patch=np.array(im.crop((l,t,r,t+H)))
    m=patch[:,:,3]>128
    u=np.where(m[:H//5].sum(0)>H*.07)[0]
    if len(u)<(r-l)*.3:return im
    lo,hi=u[0],u[-1]
    W=hi-lo
    x=np.arange(r-l)
    top=m.argmax(0)
    # Estimate the waistband only from its top-facing portion.
    core=top[lo+W//4:hi-W//4]
    target=float(np.median(core))
    valid=u[(top[u]<=target+.012*W)&(u>lo+.035*W)&(u<hi-.035*W)]
    if len(valid)<.75*W:return im
    # Hold both ends together so rising side seams cannot enter the band.
    inset=int(.035*W)
    left=valid[0]+inset
    right=valid[-1]-inset
    knots=valid[(valid>=left)&(valid<=right)]
    profile=np.interp(x,knots,top[knots])
    profile[:left]=np.percentile(top[valid[valid<=left]],20)
    profile[right:]=np.percentile(top[valid[valid>=right]],20)
    line=cv.GaussianBlur(profile[None],(0,0),max(1,W*.061))[0]
    if np.ptp(line)>H*.16 or np.max(abs(np.diff(line)))>.48:return im
    y=np.arange(H,dtype='f')[:,None]
    f=np.clip((H-y)/(.64*H),0,1)
    shift=(line-target)*f*f*(3-2*f)
    if np.max(abs(shift))*1.5/(.64*H)>.19:return im
    yy=(y+shift).astype('f')
    res=cv.remap(patch,np.broadcast_to(x,yy.shape).astype('f'),yy,cv.INTER_LINEAR)
    # Round only protruding tips; leave the gathered elastic intact.
    alpha=res[:,:,3].astype('f')/255
    level=np.median((alpha>.5).argmax(0)[left:right])
    alpha=np.minimum(alpha,np.clip(y-level+1,0,1))
    sigma=max(1,W*.004)
    blurred=cv.GaussianBlur(alpha,(0,0),sigma)
    edge=np.clip((blurred-.50)*sigma*2.35+.5,0,1)
    res[:,:,3]=np.rint(255*np.minimum(alpha,np.where(y<target+W*.06,edge,1)))


    out=im.copy()
    out.paste(Image.fromarray(res),(l,t))
    return out




