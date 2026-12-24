import cv2 as cv
import numpy as np

def refine(rgb,mask,kind,style,patches):
    h,w=rgb.shape[:2]
    m=cv.resize(mask,(w,h))
    if style=='old':return m
    # Subpixel contour. Smooth straight runs only where the tangent stays stable.
    if style!='fur':
        if patches:
            mask=mask.copy()
            stop=max(t[3] for t in patches)
            mask[:stop]=cv.morphologyEx(mask[:stop],cv.MORPH_OPEN,cv.getStructuringElement(cv.MORPH_ELLIPSE,(7,7)))
        curves,hier=cv.findContours(mask.copy(),cv.RETR_TREE,cv.CHAIN_APPROX_NONE)
        if not curves:return m
        x,y,b,d=cv.boundingRect(mask)
        out=np.zeros_like(m)
        for j,c in enumerate(curves):
            p=c[:,0].astype('f')
            if len(p)>100 and hier[0,j,3]<0:
                def avg(k):
                    return cv.blur(np.pad(p,((k,k),(0,0)),mode='wrap'),(1,2*k+1))[k:-k]
                fine=avg(2);wide=avg(12)
                tangent=np.roll(p,12,0)-np.roll(p,-12,0)
                stable=(np.linalg.norm(tangent,axis=1)>21)&(np.linalg.norm(fine-wide,axis=1)<1.65)
                side=(abs(tangent[:,1])>abs(tangent[:,0])*1.6)&(abs(p[:,0]-x-b*.5)>b*.29)
                protect=(p[:,1]<y+d*(.14 if kind=='bottom' else .09))|(p[:,1]>y+d*.95)|(abs(p[:,0]-x-b*.5)<b*.12)
                mix=cv.blur((stable&side&~protect).astype('f')[:,None],(1,7))
                if style=='auto':
                    rough=np.linalg.norm(p-fine,axis=1)
                    mix*=np.clip(2.2-cv.blur(rough[:,None],(1,21))*3,0,1)
                p=fine+(wide-fine)*mix
                p[protect]=fine[protect]
                if patches:
                    waist=p[:,1]<y+d*.14
                    p[waist]=(.55*fine+.45*avg(6))[waist]
            coords=np.rint(((p+.5)*[w/1200,h/mask.shape[0]]-.5)*16).astype('int32')
            cv.fillPoly(out,[coords],255 if hier[0,j,3]<0 else 0,lineType=cv.LINE_AA,shift=4)
        m=out
    # Sample actual foreground and background colours along the edge normal.
    radius=max(4,round(w/320))*(2 if style=='fur' else 1)
    band=cv.morphologyEx(m,cv.MORPH_GRADIENT,np.ones((radius*2+1,)*2,np.uint8))
    y,x=np.where(band>0)
    if not len(y):return m
    smooth=cv.GaussianBlur(m,(0,0),radius*.65)
    dx=cv.Sobel(smooth,cv.CV_32F,1,0)[y,x];dy=cv.Sobel(smooth,cv.CV_32F,0,1)[y,x]
    scale=radius*1.6/np.maximum(1,np.hypot(dx,dy))
    def sample(sign):
        return rgb[np.clip(np.rint(y+sign*dy*scale).astype(int),0,h-1),np.clip(np.rint(x+sign*dx*scale).astype(int),0,w-1)].astype('f')
    bg=sample(-1);v=sample(1)-bg
    l=(v*v).sum(1)
    value=np.clip(((rgb[y,x]-bg)*v).sum(1)/np.maximum(l,1),0,1)
    old=m[y,x]/255.
    confidence=np.clip((l-500)/6500,0,1)
    if style!='fur':
        confidence*=np.where((old<.05)&(value>.85),0.,1.)
        value=np.clip((value-.09)/.82,0,1)
    for left,right,low,high,*_ in patches:
        confidence[(x>=left*w/1200-5)&(x<=right*w/1200+5)&(y<high*h/mask.shape[0])]=0
    if style!="fur":confidence[(abs(old-value)>.85)|(old==0)]=0
    if style!="fur":confidence[old==1]=0
    m[y,x]=np.rint(255*(old+(value-old)*confidence))

    if kind=='top' and style!='fur':
        hardware(rgb,m,mask)
        sleeve(rgb,m,mask)
    return m


def hardware(rgb,m,mask):
    # A narrow central slider hanging below an otherwise broad hem.
    h,w=m.shape;k=w/1200
    bottom=mask.shape[0]-1-(mask[::-1]>0).argmax(0)
    x=490+np.argmax(bottom[490:710]);end=bottom[x]
    if not 65<x<1135:return
    hem=int(np.median(np.r_[bottom[x-40:x-18],bottom[x+18:x+40]]))
    if not 26<=end-hem<=41:return
    band=np.where(mask[end-6,x-20:x+20]>0)[0]
    if not len(band) or not 11<=np.ptp(band)<=19:return
    cx=x-20+(band[0]+band[-1]+1)/2
    l,r=round((cx-12)*k),round((cx+12)*k)
    t,b=round((end-31)*k),round((end+3)*k)
    g=cv.cvtColor(rgb[t:b,l:r],cv.COLOR_RGB2GRAY)
    bg=np.median(g[:,[0,-1]])
    if bg<218:return
    metal=(g<bg-15).astype('uint8')
    rows=[]
    for j,row in enumerate(metal):
        ids=np.flatnonzero(row)
        if len(ids)>1 and 6*k<np.ptp(ids)<19*k:rows.append((j,ids[0],ids[-1]))
    if len(rows)<19*k:return
    yy,xx=np.indices(g.shape)
    js,left,right=np.array(rows).T
    L=np.interp(yy,js,left);R=np.interp(yy,js,right)
    inside=(xx>=L)&(xx<=R)&(yy<=js[-1])
    # Isolate the two bright enclosed holes, leaving specular highlights intact.
    holes=(inside&(g>=bg-7)&(xx>L+1.3*k)&(xx<R-1.3*k)).astype('uint8')
    n,labels,stats,centers=cv.connectedComponentsWithStats(holes)
    for i in range(1,n):
        if stats[i,4]>8*k*k and abs(centers[i,0]-12*k)<3*k and (centers[i,1]<11*k or centers[i,1]>20*k):
            inside[labels==i]=False
    m[t:b,l:r]=inside*255
    a0=max(0,t-round(4*k))
    m[a0:t,l+round(7*k):r-round(7*k)]=255

def sleeve(rgb,m,mask):
    # A pale sewn label interrupts a sloping cuff beside the vertical support.
    h,w=m.shape;k=w/1200
    for a,z,image in [(mask,m,rgb),(mask[:,::-1],m[:,::-1],rgb[:,::-1])]:
        edge=1199-(a[:,::-1]>0).argmax(1)
        for y in np.flatnonzero(np.diff(edge)>9):
            if not 850<y<1370 or edge[y]<1070:continue
            hits=np.where(np.diff(edge[y-129:y-76])<-2)[0]
            if not len(hits):continue
            start=y-129+hits[-1]
            if not 9<edge[y+1]-edge[y]<38:continue
            lo=start-72;hi=y+8
            if not 35<edge[hi]-edge[lo]<75:continue
            mid=(start+y)//2
            sample=image[round(mid*k),round((edge[mid]+9)*k)].astype(float)
            if np.ptp(sample)>38 or sample.mean()<95:continue
            # Follow the cuff above the label, then the label's outer seam.
            rows=np.arange(round(lo*k),round(hi*k))
            fitted=np.interp(rows/k,[lo,start-55,start-28,start-6,start+35,hi-38,hi],
                [edge[lo],edge[lo]+5,edge[lo]+12,edge[lo]+14,edge[mid]+8,edge[mid]+16,edge[hi]])*k
            for j,cut in zip(rows,fitted):
                u=round(cut)
                z[j,u-round(32*k):u]=255
                z[j,u:]=0
                z[j,u]=round((cut-u+.5)*255)
            break
