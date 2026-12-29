"""Small, paired outline corrections in garment-pixel units. No RGB reflection."""
from PIL import Image
import cv2 as c,numpy as np

def ease(t):
    t=np.clip(t,0,1)
    return t*t*(3-2*t)

def mismatch(mask):
    a=mask>127
    return 100*np.count_nonzero(a^a[:,::-1])/max(1,np.count_nonzero(a|a[:,::-1]))

def blur(a,sigma):
    return c.GaussianBlur(a,(0,0),sigma,borderType=c.BORDER_REPLICATE)

def max_strain(d):
    # Largest singular value of the displacement gradient, excluding translation.
    u,v=np.gradient(d,axis=(1,0))
    uu=(u*u).sum(2)
    vv=(v*v).sum(2)
    uv=(u*v).sum(2)
    return float(np.sqrt(.5*(uu+vv+np.hypot(uu-vv,2*uv))).max())

def paired_shift(alpha,protect_center=True,strength=1.0):
    """Fit a smooth inverse field from paired alpha contours at two scales.
    Neither side is promoted to template. Ill-conditioned tangential motion is
    penalized. No visual features from the opposite RGB image are copied.
    """
    h,w=alpha.shape
    step=w/250
    m=c.resize(alpha,(250,round(h/step)),interpolation=c.INTER_AREA).astype('f')/255
    grid=np.indices(m.shape,dtype='f')[::-1].transpose(1,2,0).copy()
    dx=np.abs(grid[...,0]-124.5)
    lock=ease((dx-7)/19) if protect_center else np.ones_like(dx)
    if protect_center:
        # Allow collar alignment, but protect the bottom hardware.
        lock=1-(1-lock)*ease((grid[...,1]/len(m)-.53)/.16)
    d=np.zeros_like(grid)
    for optical,spread in [(3.2,10.),(1.6,6.),(1.2,4.5)]:
        a=blur(c.remap(m,grid+d,None,c.INTER_LINEAR),optical)
        b=a[:,::-1]
        gy,gx=np.gradient(.5*(a+b))
        rhs=(b-a)*.5
        xx,xy,yy,xr,yr=[blur(p,spread) for p in (gx*gx,gx*gy,gy*gy,gx*rhs,gy*rhs)]
        ridge=.045*(xx+yy)+.000038
        xx+=ridge
        yy+=ridge
        det=xx*yy-xy*xy
        delta=np.dstack(((yy*xr-xy*yr)/det,(xx*yr-xy*xr)/det))
        delta=blur(delta*lock[...,None],spread*.77)
        # Spread local corrections further when the local scale budget is tight.
        for _ in range(6):
            candidate=(d+delta)*lock[...,None]
            if max_strain(candidate)<=.112:break
            delta=blur(delta,3.)
        d=candidate*min(1,.112/max(1e-8,max_strain(candidate)),4.5/max(1e-8,float(np.abs(candidate).max())))
    d*=strength
    full=c.resize(d*step,(w,h),interpolation=c.INTER_LINEAR)
    return full,round(max_strain(d),4)

def sample(im,mx,my):
    # Premultiply before interpolation so the new background never picks up a matte.
    a=np.asarray(im.convert('RGBa'))
    out=c.remap(a,mx,my,c.INTER_CUBIC)
    np.minimum(out[...,:3],out[...,3:4],out=out[...,:3])
    return Image.fromarray(out,'RGBa').convert('RGBA')

def balance(im,strength=1.,protect_center=True,zip_guide=None):
    a=np.array(im.getchannel('A'))
    f,strain=paired_shift(a,protect_center,strength)
    h,w=a.shape
    yy,xx=np.ogrid[:h,:w]
    if zip_guide:
        axis=np.interp((yy+.5)*1000/w-.5,*zip(*zip_guide)).astype('f')
        f[...,0]+=axis*(w/1000)*ease((156-np.abs((xx+.5)*1000/w-500))/114)*strength
    before=mismatch(a)
    # An outline regression or new clipping rejects the change.
    for ratio in [1.,.65,.35]:
        x=(xx.astype('f')+ratio*f[...,0])
        y=(yy.astype('f')+ratio*f[...,1])
        mask=c.remap(a,x,y,c.INTER_LINEAR)
        if mismatch(mask)<before and not any(p.max()>127 for p in (mask[0],mask[-1],mask[:,0],mask[:,-1])):
            return sample(im,x,y),round(strain*ratio,4)
    return im,0.

def edge_color(im,depth,protect=True):
    """Replace studio-coloured fringe using the nearest interior, never shrink alpha."""
    rgb=np.array(im)
    a=rgb[...,3]
    inside=(a>=192).astype('uint8')
    dist=c.distanceTransform(inside,c.DIST_L2,5)
    edge=(a>0)&(dist<depth)
    if protect:
        h,w=a.shape
        edge[h*2//3:,int(w*.46):int(w*.54)]=False
    if not np.any(edge):return im
    yy,xx=np.where(edge)
    normal=blur(dist,max(.8,depth*.45))
    gy,gx=np.gradient(normal)
    scale=(depth+.9-dist[yy,xx])/np.maximum(.25,np.hypot(gx[yy,xx],gy[yy,xx]))
    iy=np.clip(np.rint(yy+gy[yy,xx]*scale).astype(int),0,len(a)-1)
    ix=np.clip(np.rint(xx+gx[yy,xx]*scale).astype(int),0,a.shape[1]-1)
    donor=rgb[iy,ix,:3].astype('f')
    color=rgb[yy,xx,:3].astype('f')
    contrast=np.abs(color-donor).max(1)
    weight=ease(1-dist[yy,xx]/depth)*(.34+.66*ease((contrast-3)/20))
    weight*=a[iy,ix]>250
    rgb[yy,xx,:3]=np.rint(color+(donor-color)*weight[:,None])
    return Image.fromarray(rgb)

