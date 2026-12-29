import numpy as np, cv2 as c
from PIL import Image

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


def score(im):
    a=im.getchannel('A').point(lambda x:255 if x>=128 else 0)
    return mismatch(np.asarray(a.crop(a.getbbox())))

def fit(im,native=False,refine=False,polish=False):
    box=im.getchannel('A').point(lambda x:255 if x>=128 else 0).getbbox()
    if not box:return None
    l,t,r,b=box
    if min(l,t,im.width-r,im.height-b)<2 or min(r-l,b-t)<250:return None
    k=min(870/(r-l),1335/(b-t))
    w,h=round((r-l)*k),round((b-t)*k)
    ox,oy=(1000-w)//2,(1500-h)//2
    alpha=np.zeros((1500,1000),'uint8')
    alpha[oy:oy+h,ox:ox+w]=np.asarray(im.getchannel('A').crop(box).resize((w,h)))
    m=c.morphologyEx((alpha>127).astype('uint8'),c.MORPH_OPEN,np.ones((5,5),'uint8'))
    if mismatch(alpha)>21 or m.sum()<w*h*.32:return None
    widths=m.sum(1)
    ys=np.flatnonzero(widths>.14*w)
    if len(ys)<.83*h:return None
    top=ys[0];end=ys[-1]
    left=m.argmax(1);right=999-m[:,::-1].argmax(1)
    marks=[];labels={}
    def pair(name,x,y,X,Y):
        if abs(y-Y)>.055*h or abs(x+X-999)>.16*w:return
        mid=(y+Y)/2;half=(X-x)/2
        marks.extend([[499.5-half,mid,x,y],[499.5+half,mid,X,Y]])
        labels[name]=[[int(x),int(y)],[int(X),int(Y)]]
    def row(name,y):
        pair(name,left[y],y,right[y],y)
    row('neck',top+3)
    sh=top+int(.04*h)
    sh+=np.argmax((right-left)[sh:top+int(.17*h)]>.6*w)
    row('shoulder',sh)
    if refine:
        # Pair upper contour heights at equal distances from the central axis.
        upper=m.argmax(0)
        for j,fraction in enumerate((.14,.21,.28,.34)):
            offset=round(fraction*w)
            x,X=500-offset,499+offset
            a,bound=[np.median(upper[u-4:u+5]) for u in (x,X)]
            if top<=min(a,bound) and max(a,bound)<top+.18*h and abs(a-bound)<.028*h:
                pair('slope'+str(j),x,a,X,bound)
    for j in range(2,19):
        y=int(top+(end-top)*j/20)
        if widths[y]<.25*w:continue
        row('waist' if j==12 else str(j),y)
    bottom=1499-m[::-1].argmax(0)
    def lowest(lo,hi):
        xs=np.arange(int(500+lo*w),int(500+hi*w))
        xs=xs[m[:,xs].any(0)]
        if not len(xs):return None
        y=np.percentile(bottom[xs],95)
        return np.median(xs[bottom[xs]>=y-4]),y
    for name,lo,hi in [('hem',.09,.26),('cuff',.39,.49)]:
        a=lowest(-hi,-lo);d=lowest(lo,hi)
        if a and d and min(a[1],d[1])>top+.38*h:pair(name,*a,*d)
    pits=[]
    for side in (-1,1):
        for y in range(int(top+.23*h),int(top+.8*h)):
            line=m[y,500::side]
            jumps=np.flatnonzero(np.diff(line.astype(int))!=0)
            if len(jumps)>=3 and jumps[-3]>.15*w and jumps[-2]-jumps[-3]>5 and jumps[-1]-jumps[-2]>.045*w:
                pits.append((500+side*jumps[-3],y));break
    if len(pits)==2:pair('armpit',*pits[0],*pits[1])
    if len(marks)<18:return None
    # Inverse thin plate spline from paired landmarks, followed by v5 contour refinement.
    dst,src=np.split(np.array(marks)/1000,2,axis=1)
    def kernel(q):
        z=((q[:,None]-dst)**2).sum(2)
        return z*np.log(z+1e-14)
    L=np.c_[np.ones(len(dst)),dst]
    q=(np.indices((375,250))[::-1].transpose(1,2,0).reshape(-1,2)*4+1.5)/1000
    co=np.linalg.solve(np.block([[kernel(dst)+np.eye(len(dst))*.004,L],[L.T,np.zeros((3,3))]]),np.vstack([src-dst,np.zeros((3,2))]))
    shift=(np.c_[kernel(q),np.ones(len(q)),q]@co*250).reshape(375,250,2).astype('f')
    shift*=min(1,.135/max(1e-6,max_strain(shift)))
    grid=np.indices(alpha.shape,dtype='f')[::-1].transpose(1,2,0).copy()
    warp=grid+c.resize(shift*4,(1000,1500),interpolation=c.INTER_CUBIC)
    for strength in (1.,.65):
        f,_=paired_shift(c.remap(alpha,warp,None,c.INTER_LINEAR),False,strength)
        new=c.remap(warp,grid+f,None,c.INTER_LINEAR,borderMode=c.BORDER_REPLICATE)
        if max_strain(c.resize(new-grid,(250,375))*.25)<.25:warp=new
    if native and polish:
        # One small residual contour correction, on the field only. Preserve
        # the center strip at the lower opening and keep one RGB resampling.
        projected=c.remap(alpha,warp,None,c.INTER_LINEAR)
        f,_=paired_shift(projected,True,.48)
        if np.abs(f).max()>4:return None
        new=c.remap(warp,grid+f,None,c.INTER_LINEAR,borderMode=c.BORDER_REPLICATE)
        if max_strain(c.resize(new-grid,(250,375))*.25)>=.25:return None
        if mismatch(c.remap(alpha,new,None,c.INTER_LINEAR))+.05>=mismatch(projected):return None
        warp=new
    if native:
        # Return matched contours in the source canvas for PSD and pixel inspection.
        field=c.resize((warp-grid)[oy:oy+h,ox:ox+w],(r-l,b-t),interpolation=c.INTER_CUBIC)
        field*=np.array([(r-l)/w,(b-t)/h],dtype='f')
        pad=int(np.ceil(np.abs(field).max()))+8
        if min(l,t,im.width-r,im.height-b)<pad:return None
        field=c.copyMakeBorder(field,pad,pad,pad,pad,c.BORDER_REPLICATE)
        field[:,:,0]+=np.arange(l-pad,r+pad,dtype='f')
        field[:,:,1]+=np.arange(t-pad,b+pad,dtype='f')[:,None]
        out=Image.new('RGBA',im.size)
        out.paste(sample(im,field[:,:,0],field[:,:,1]),(l-pad,t-pad))
        if score(out)>=score(im) or abs(np.asarray(out.getchannel('A')).sum()/float(np.asarray(im.getchannel('A')).sum())-1)>.035:return None
        out.info.update(im.info)
        return out,labels
    xy=c.resize(warp,(2000,3000),interpolation=c.INTER_CUBIC)
    out=sample(im,(xy[:,:,0]-ox+.5)*(r-l)/w+l-.5,(xy[:,:,1]-oy+.5)*(b-t)/h+t-.5)
    if score(out)>=score(im) or abs(np.asarray(out.getchannel('A')).sum()/(4*alpha.sum())-1)>.045:return None
    if im.info.get('icc_profile'):out.info['icc_profile']=im.info['icc_profile']
    return out,labels

def _initial_native(im):
    base=fit(im,native=True)
    if not base:return None
    try:
        alt=fit(im,native=True,refine=True)
        if alt and score(alt[0])+.02<score(base[0]):
            # Check that neck, cuffs and lower hem retain their area.
            x,y,r,b=base[0].getchannel('A').point(lambda v:255 if v>128 else 0).getbbox()
            for lo,hi in ((0,.16),(.16,.78),(.78,1)):
                box=(x,y+round((b-y)*lo),r,y+round((b-y)*hi))
                old,new=[np.asarray(z[0].getchannel('A').crop(box)).sum() for z in (base,alt)]
                if abs(float(new)/max(1,float(old))-1)>.02:return base
            return alt
    except (ValueError,np.linalg.LinAlgError):pass
    return base


def best_native(im):
    original=_initial_native(im)
    if not original:return None
    baseline,labels=original
    try:
        improved=fit(im,native=True,refine=any(k.startswith('slope') for k in labels),polish=True)
        if improved is None or score(improved[0])+.05>=score(baseline):return original
        # Local area and mirror tests reject changes hiding a sleeve/hem loss.
        profiles=[]
        for image in (baseline,improved[0]):
            a=image.getchannel('A')
            box=a.point(lambda v:255 if v>=128 else 0).getbbox()
            profiles.append(np.asarray(a.crop(box).resize((400,600))))
        for start,end in ((0,100),(100,470),(470,600)):
            before,after=[p[start:end] for p in profiles]
            if mismatch(after)>mismatch(before)+.10:return original
            if abs(float(after.sum())/max(1,float(before.sum()))-1)>.005:return original
        return improved
    except (ValueError,np.linalg.LinAlgError,c.error):
        return original
