import cv2 as cv, numpy as np
from PIL import Image
def blob(mask):
    n,labels,stats,centers=cv.connectedComponentsWithStats(mask.astype('uint8'))
    if n<2:raise ValueError("no foreground")
    h,w=mask.shape
    value=stats[1:,4]*np.exp(-6*((centers[1:,0]/w-.5)**2+(centers[1:,1]/h-.52)**2))
    if np.max(value)<.05*h*w:raise ValueError("subject too small")
    return (labels==1+np.argmax(value)).astype('uint8')

def detect(photo):
    cv.setRNGSeed(90)
    w=min(880,round(1400*photo.width/photo.height))
    h=round(w*photo.height/photo.width)
    pic=np.array(photo.resize((w,h),Image.Resampling.LANCZOS))
    smooth=cv.GaussianBlur(pic,(5,5),1.1).astype('f')
    y,x=np.ogrid[:h,:w]
    l=smooth.mean(2)
    warm=smooth[...,0]-smooth[...,2]
    # Select the large central object. The top crop is estimated from the
    # first rows with a substantial garment width after opening.
    middle=warm[h*3//10:h*7//10,w*4//10:w*6//10]
    gold=np.median(middle)>14
    likely=((warm>14)|(l<119)) if gold else ((l<205)|((warm>14)&(l<232)))
    likely&=(y<h*.984)&(y>h*.015)
    k=cv.getStructuringElement(cv.MORPH_ELLIPSE,(19,19))
    obj=blob(cv.morphologyEx(likely.astype('uint8'),cv.MORPH_OPEN,k))
    width=obj.sum(1)
    top=np.where(width>width.max()*.071)[0][0]
    d=cv.distanceTransform(obj,cv.DIST_L2,5)
    outer=cv.distanceTransform(1-obj,cv.DIST_L2,5)
    g=np.where(obj,cv.GC_PR_FGD,cv.GC_PR_BGD).astype('uint8')
    # Upright pulls hanging below the hem are sometimes only a few pixels
    # wide. Extend the search below the torso without marking it all as cloth.
    hem=(h-1-np.argmax(obj[::-1],axis=0))
    mid=np.arange(int(w*.38),int(w*.62))
    level=int(np.median(hem[mid]))
    below=(y>=level-3)&(y<=level+.085*h)&(np.abs(x-w*.5)<.17*w)
    g[(outer>25)&~below]=cv.GC_BGD
    g[below&likely]=cv.GC_PR_FGD
    if gold:g[(warm<11)&(l>128)&(outer>6)]=cv.GC_BGD
    if gold:g[(warm>18)&(d>4)]=cv.GC_FGD
    g[d>24]=cv.GC_FGD
    g[(y<top-4)|(x<2)|(x>w-3)]=cv.GC_BGD
    if not np.any(g==cv.GC_FGD):raise ValueError('no reliable interior')
    cv.grabCut(pic,g,None,None,None,3,cv.GC_INIT_WITH_MASK)
    a=blob(g%2)
    # Keep slender components only if connected to the actual central hem.
    # Leave the shadow to one side disconnected.
    tight=(np.mean(pic,axis=2)<206) & below
    anchored=blob((a>0)|tight)
    if gold:
        # Internal white labels surrounded by solid fabric are not background.
        empty=1-a
        contours,_=cv.findContours(a,cv.RETR_EXTERNAL,cv.CHAIN_APPROX_SIMPLE)
        bound=np.zeros_like(a)
        cv.drawContours(bound,contours,-1,1,-1)
        a[(bound>0)&(empty>0)&(y<level-h*.07)]=1
    else:
        search=anchored[level+3:level+int(h*.085),mid]
        pos=np.where((search.sum(1)<w*.046)&(search.sum(1)>0))[0]
        if len(pos):
            start=level+3+int(pos[0])
            stop=level+int(h*.085)
            zone=anchored[start:stop,mid].copy()
            n,labels,stats,_=cv.connectedComponentsWithStats(zone)
            options=[]
            for j in range(1,n):
                ox,oy,sw,sh,area=stats[j]
                if oy!=0 or sw>w*.052 or sh<h*.015:continue
                light=l[start:stop,mid][labels==j]
                options.append((np.percentile(light,5),j))
            if options:
                score,j=min(options)
                if score<120:
                    a[start:stop,mid]=(labels==j).astype('uint8')
                    a=blob(a)
    return a
