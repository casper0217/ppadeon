"""Local contour refinement for near-symmetric, fitted sleeveless tops."""
import cv2 as cv
import numpy as np
from PIL import Image

def smooth(v,s):
    return cv.GaussianBlur(np.asarray(v,dtype='f')[None],(0,0),max(.9,s))[0]

def ease(v):
    v=np.clip(v,0,1)
    return v*v*(3-2*v)

def neck_join(im):
    """Fit a shared shallow back neck only between matching dark ribbed shoulders."""
    if im.mode!='RGBA' or im.width>=32767:return im
    box=im.getchannel('A').point(lambda p:255 if p>127 else 0).getbbox()
    if not box:return im
    l,t,r,b=box
    w,h=r-l,b-t
    if w<360 or not .45<w/h<.97:return im
    pad=round(.018*w)
    if t<pad:return im
    roi=(l,t-pad,r,t+round(.13*w))
    pixels=np.array(im.crop(roi))
    inside=pixels[:,:,3]>127
    edge=inside.argmax(0)
    sm=smooth(edge,.003*w)
    c=(w-1)*.5
    x=np.arange(w,dtype='f')
    peaks=[]
    for sign in [-1,1]:
        region=np.flatnonzero((sign*(x-c)>.125*w)&(sign*(x-c)<.285*w))
        peaks.append(region[sm[region].argmin()])
    a,b=peaks
    radius=(b-a)*.5
    level=np.median(sm[abs(x-c)<.035*w])
    high=(sm[a]+sm[b])*.5
    depth=level-high
    if not (.15*w<radius<.26*w and .015*w<depth<.064*w and
            abs(a+b-2*c)<.026*w and abs(sm[a]-sm[b])<.01*w):return im
    u=np.abs(x-c)-radius
    cols=np.where(u<.055*w)[0]
    if not inside[:,cols].any(0).all() or np.max(abs(sm[cols]-sm[::-1][cols]))>.025*w:return im
    if np.percentile(pixels[edge[cols]+round(.009*w),cols,:3],90)>110:return im
    # Follow the original centre, easing out the abrupt steps under the removed rail.
    shoulder=(sm+sm[::-1])*.5
    target=high+depth*(1-np.clip(1+u/radius,0,1)**4)
    target=smooth(np.where(u<0,target,shoulder),.005*w)
    ix=np.arange(w)
    sub=edge.astype('f')
    for j in range(-2,3):
        sub+=(float(j>=0)-pixels[np.clip(edge+j,0,len(pixels)-1),ix,3]/255.)
    # Retain the knit grain outside the two rail junctions.
    observed=sm+(sub-sm)*ease((.06*w-abs(u))/(.03*w))
    shift=(observed-target)*ease((.055*w-u)/(.04*w))*ease((abs(x-c)/radius-.27)/.32)
    if abs(shift).max()>.018*w:return im
    y=np.arange(len(pixels),dtype='f')[:,None]
    # Smooth the displacement field, never the knit. Sharp alpha steps otherwise
    # propagate into the rows of stitches underneath the rail.
    field=smooth(shift,.006*w)
    dy=field*ease((sm+.078*w-y)/(.074*w))
    if np.min(np.diff(dy,axis=0))<-.4:return im
    # Remap premultiplied color and alpha together to avoid a bright fringe.
    f=pixels.astype('f')
    f[:,:,:3]*=f[:,:,3:]/255
    warped=cv.remap(f,np.broadcast_to(x,dy.shape),(y+dy).astype('f'),cv.INTER_LINEAR)
    warped[:,:,:3]*=255/np.maximum(warped[:,:,3:],1)
    # Sample past the old translucent rim to avoid stretching a wire-colored
    # pixel vertically. Reflect the local knit within the short missing strip.
    rim=(abs(u)<.029*w)&(abs(y-target)<.021*w)
    coverage=np.clip(y-target+1,0,1)
    inset=max(4,round(w*.008))
    dist=y+dy-edge
    iy,ix2=np.where(rim&(coverage>0)&(dist<inset))
    sy=edge[ix2]+inset+np.rint(abs(dist[iy,ix2]-inset)).astype(int)
    if np.any(sy>=len(pixels)) or not inside[sy,ix2].all():return im
    mix=ease((.029*w-abs(u))/(.012*w))
    donor=pixels[sy,ix2,:3].astype('f')
    opacity=mix[ix2,None]
    warped[iy,ix2,:3]+=opacity*(donor-warped[iy,ix2,:3])
    warped[:,:,3][rim]=(warped[:,:,3]*(1-mix)+255*coverage*mix)[rim]
    change=(abs(dy)>.015)|rim
    pixels[change]=np.clip(np.rint(warped[change]),0,255).astype('uint8')
    result=im.copy()
    result.paste(Image.fromarray(pixels),roi)
    return result

def refine(im):
    if im is None or im.mode!='RGBA':return im
    alpha=im.getchannel('A')
    box=alpha.point(lambda a:255 if a>128 else 0).getbbox()
    if not box:return im
    l,t,r,b=box
    w,h=r-l,b-t
    if min(w,h)<350 or not .47<w/h<.96 or im.width>=32767:return im
    m=np.asarray(alpha.crop(box))>128
    x=np.linspace(-1,1,w,dtype='f')
    y=np.linspace(0,1,h,dtype='f')
    L=m.argmax(1)
    R=m[:,::-1].argmax(1)
    side=(L+R)*.5
    hi=m.argmax(0)
    lo=m[::-1].argmax(0)
    # Wide shoulder tips followed by a shallow armhole, then a tapered torso.
    idx=np.argmin(side[:int(.19*h)])
    arm=(y>.24)&(y<.35)
    pit=(y>.37)&(y<.46)
    body=(y>.14)&(y<.96)
    if not (.03<idx/h<.145 and side[idx]<.015*w
            and .034*w<np.median(side[arm])<.15*w
            and np.max(side[arm])-np.min(side[pit])>.005*w
            and np.median(side[y>.9])>np.median(side[arm])
            and np.max(abs(L[body]-R[body]))<.04*w
            and m[body,w//2].all()):return im
    # Require a centered neck dip, paired shoulders and continuous hem.
    if not (.009*h<np.median(hi[abs(x)<.09])<.09*h
            and np.max(hi)<.18*h and np.max(abs(hi-hi[::-1]))<.035*h):return im
    span=np.flatnonzero(lo<.045*h)
    if len(span)<.52*w:return im
    edge=min(span[-1],w-1-span[0])-int(.016*w)
    if edge<.74*w or np.max(lo[w-1-edge:edge+1])>.042*h:return im
    # Target a shared curve. Retain fine knit texture at the boundary.
    v=np.arange(h)
    base=np.interp(v,v[idx+int(.012*h):int(.974*h)],side[idx+int(.012*h):int(.974*h)])
    target=smooth(base,.024*h)
    taper=ease((y-idx/h-.014)/.064)*ease((.994-y)/.04)
    dl=(smooth(L,.002*h)-target)*taper
    dr=(target-smooth(R,.002*h))*taper
    upper=smooth(hi,.003*w)
    symmetric=(upper+upper[::-1])/2
    shoulder=upper-smooth(symmetric,.009*w)
    shoulder*=ease((1-abs(x))/.035)*ease((abs(x)-.09)/.12)
    shoulder=smooth(shoulder,.008*w)*ease((abs(x)-.18)/.09)
    dl=smooth(dl,.0036*h)
    dr=smooth(dr,.0036*h)
    u=np.arange(w)
    base=np.interp(u,u[w-1-edge:edge+1],lo[w-1-edge:edge+1])
    hem=smooth(base,.005*w)
    curve=smooth((hem+hem[::-1])/2,.052*w)
    bottom=curve.mean()+.34*(curve-curve.mean())-hem
    if max(abs(dl).max(),abs(dr).max())>.022*w or max(abs(shoulder).max(),abs(bottom).max())>.018*h:return im
    pad=round(.03*h)
    xx=np.arange(-pad,w+pad,dtype='f')
    top_d=np.interp(xx,u,shoulder).astype('f')
    hem_d=np.interp(xx,u,bottom).astype('f')
    weight=ease((abs((xx-(w-1)/2)/w)-.15)/.23)
    src=im.crop((l-pad,t-2*pad,r+pad,b+2*pad)).convert('RGBa')
    out=im.copy()
    for j in range(0,h+2*pad,256):
        end=min(h+2*pad,j+256)
        yy=np.arange(j,end,dtype='f')[:,None]-pad
        rows=np.clip(yy.astype(int),0,h-1)
        dx=weight*np.where(xx<w/2,dl[rows],dr[rows])
        dy=top_d*ease((.17-yy/h)/.14)+hem_d*ease((yy/h-.74)/.23)
        if max(abs(np.diff(dx,axis=0)).max(initial=0),abs(np.diff(dy,axis=1)).max())>.46:return im
        pixels=cv.remap(np.asarray(src.crop((0,j,w+2*pad,end+2*pad))),
                        xx+pad+dx,yy+2*pad-j+dy,cv.INTER_CUBIC)
        out.paste(Image.fromarray(pixels,'RGBa').convert('RGBA'),(l-pad,t-pad+j))
    return out

