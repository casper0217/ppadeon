import cv2 as cv,numpy as np,html,json
from PIL import Image,ImageOps

def read(p):
 with Image.open(p) as src:
  im=__import__('landscape912').upright(src).convert('RGBA')
  im.thumbnail((1600,1600))
  bg=Image.new('RGB',im.size,'white');bg.paste(im,mask=im.getchannel('A'))
  return np.asarray(bg)

def compare(a,b):
 gray=lambda x:cv.cvtColor(x,cv.COLOR_RGB2GRAY)
 x,y=gray(a),gray(b)
 sift=cv.SIFT_create(nfeatures=3200,contrastThreshold=.015)
 u,d=sift.detectAndCompute(x,None);v,e=sift.detectAndCompute(y,None)
 if d is None or e is None or min(len(d),len(e))<12:return None
 pairs=[(i.queryIdx,i.trainIdx) for i,j in cv.BFMatcher().knnMatch(d,e,k=2) if i.distance<.73*j.distance]
 if len(pairs)<12:return None
 p,q=[np.float32([keys[i[k]].pt for i in pairs]) for k,keys in enumerate((u,v))]
 m,inliers=cv.estimateAffinePartial2D(q,p,ransacReprojThreshold=4)
 if m is None:return None
 good=inliers.ravel()>0
 spread=cv.contourArea(cv.convexHull(p[good]))/x.size
 if good.sum()<12 or good.mean()<.45 or spread<.025:return None
 size=x.shape[::-1]
 aligned=cv.warpAffine(b,m,size,borderValue=(255,255,255))
 valid=cv.erode(cv.warpAffine(np.ones_like(y),m,size),np.ones((15,15),np.uint8))>0
 if valid.mean()<.45:return None
 def edge(g):return cv.Canny(cv.GaussianBlur(g,(3,3),0),35,95)>0
 scale=float(np.linalg.norm(m[0,:2]))
 if scale>1.05:
  x=cv.resize(cv.resize(x,None,fx=round(1/scale,3),fy=round(1/scale,3)),size)
 old,new=edge(x),edge(gray(aligned))
 delta=cv.absdiff(cv.GaussianBlur(x,(5,5),0),cv.GaussianBlur(gray(aligned),(5,5),0)).astype(np.float32)
 changed=cv.dilate((cv.blur(delta,(5,5))>10).astype(np.uint8),np.ones((5,5),np.uint8))>0
 def missing(i,j):return i & changed & valid & (cv.dilate(j.astype('uint8'),np.ones((7,7),np.uint8))==0)
 lost,added=missing(old,new),missing(new,old)
 overlay=a.copy()
 for mask,color in [(lost,(255,60,30)),(added,(0,180,255))]:
  overlay[cv.dilate(mask.astype('uint8'),np.ones((3,3),np.uint8))>0]=color
 return aligned,overlay,lost,added,dict(matches=int(good.sum()),coverage=round(float(valid.mean()),3),removed=int(lost.sum()),added=int(added.sum()),matrix=m.tolist())
