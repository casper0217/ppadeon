import cv2 as cv,numpy as np
from PIL import Image
import backend

def classify(im,path,shapes,views):
    pic=np.asarray(im.resize((600,900),Image.Resampling.LANCZOS))
    m=backend.predict(pic)>.5
    rows=np.where(m.sum(1)>150)[0]
    if not len(rows):return None
    t,b=rows[[0,-1]]
    if b>865 or b-t<420 or not 55<t<290:return None
    band=m[t:b]
    widths=np.array([np.median(q.sum(1)) for q in np.array_split(band,8)])
    if not (225<widths.min() and widths.max()<525 and widths[1]<widths[0]*.995
            and widths[3]>widths[1]*.96 and widths[-1]>.69*widths[0]
            and widths[-1]<1.5*widths[0]):return None
    mid=int(np.median((band.argmax(1)+599-band[:,::-1].argmax(1))/2))
    if abs(mid-300)>50:return None
    collar=pic[t:t+80,mid-58:mid+58].astype('f')
    def tag(v):
        d=np.median(v[:,36:80],1)-np.median(v[:,np.r_[0:21,95:116]],1)
        return np.convolve(d[10:62],np.ones(7)/7,'valid')
    tone=tag(collar.mean(2))
    warm=tag(collar[:,:,0]-collar[:,:,2])
    c=np.median(pic[t+160:b-60:6,mid-75:mid+75:5],axis=(0,1))
    front=tone.min()<-13 or (c.mean()<65 and tone[7:].max()>9) or (c.mean()>185 and warm.max()>6)
    if shapes is not None:shapes[path]=np.array([np.median(q.sum(1))/600 for q in np.array_split(band,12)])
    if views is not None:views[path]=0.
    return 'vest',c,bool(front)

def clean(mask):
    w,h=mask.size
    a=np.asarray(mask.resize((900,1350)))
    # Remove thin hanger loops outside the continuous shoulder silhouette.
    m=cv.morphologyEx((a>120).astype('uint8'),cv.MORPH_OPEN,cv.getStructuringElement(cv.MORPH_ELLIPSE,(19,19)))
    n,l,stats,_=cv.connectedComponentsWithStats(m)
    if n<2:return mask
    i=stats[1:,4].argmax()+1
    if stats[i,4]<.17*a.size:return mask
    keep=cv.dilate((l==i).astype('uint8'),np.ones((5,5),np.uint8))
    keep[550:]=1
    smooth=cv.GaussianBlur(keep*255,(5,5),.7)
    return Image.fromarray(np.minimum(np.asarray(mask),cv.resize(smooth,(w,h))))
