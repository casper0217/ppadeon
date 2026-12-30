from PIL import Image
import numpy as n
import cv2 as c
def register(a,m):
 y,x=n.indices(m.shape,dtype='f')
 X=x.copy();Y=y.copy()
 def blur(v,s):return c.GaussianBlur(v,(0,0),s)
 for scale in [36,24,15,9,6]:
  z=c.remap(m,X,Y,0)
  f=blur(c.distanceTransform(z,2,5)-c.distanceTransform(1-z,2,5),scale*.4)
  e=(f[:,::-1]-f)*.5
  dx=c.Sobel(f,5,1,0)/8;dy=c.Sobel(f,5,0,1)/8
  w=n.exp(-(f/(scale*1.3))**2)
  e=n.clip(e,-scale,scale)*w
  den=blur(w,scale)+.08
  X+=blur(dx*e,scale)/den
  Y+=blur(dy*e,scale)/den
 return c.remap(a,X,Y,2),c.remap(m,X,Y,0),X,Y

def part_maps(m,bottom):
 h,w=m.shape
 y,x=n.indices(m.shape,dtype='f')
 rows,cols=n.where(m)
 top,end=rows.min(),rows.max()
 height=end-top
 def smooth(v,s):
  return c.GaussianBlur(v.astype('f')[None],(0,0),s)[0]
 def pair(v,ok):
  d=(v-v[::-1])*.5
  return smooth(n.where(ok&ok[::-1]&(abs(d)<height*.065),d,0),6)
 hi=m.argmax(0);lo=h-1-m[::-1].argmax(0)
 valid=lo>hi
 if bottom:
  # Ignore narrow clip gaps and keep a little waistband drape.
  u=n.where(valid&(hi<top+.14*height))[0]
  if len(u)<w*.24:return x,y
  line=smooth(n.interp(n.arange(w),u,hi[u]),5)
  target=n.percentile(line[u],10)
  upper=n.zeros(w,dtype="f")  # waistband alignment is handled once in waist_finish
  left=m.argmax(1);right=w-1-m[:,::-1].argmax(1)
  radius=(right-left)*.5
  active=(radius>w*.19)&(n.arange(h)<end-height*.13)&(n.arange(h)>top+.09*height)
  if active.sum()>height*.55:
   trend=smooth(n.interp(n.arange(h),n.where(active)[0],radius[active]),25)
   offset=smooth((radius-trend)*active,4)
   x+=n.clip((x-w/2)/n.maximum(radius[:,None],1),-1,1)*n.clip(offset[:,None],-5,5)*.75
 else:
  upper=pair(hi,valid&(hi<top+height*.58))
 lower=pair(lo,valid&(lo>end-height*.42))
 f=(y-top)/height
 return x,y+upper*n.clip((.55-f)/.40,0,1)+lower*n.clip((f-.40)/.36,0,1)

def preview(im,kind="top"):
 if 'A' not in im.getbands():return None
 box=im.getchannel('A').point(lambda a:255 if a>100 else 0).getbbox()
 if not box:return None
 l,t,r,b=box
 if min(r-l,b-t)<100 or box==(0,0,*im.size):return None
 pad=int(max(r-l,b-t)*.08)
 roi=(l-pad,t-pad,r+pad,b+pad)
 crop=im.crop(roi).convert('RGBa')
 w,h=crop.size
 scale=min(1,600/max(w,h))
 W,H=round(w*scale),round(h*scale)
 a=n.asarray(crop.resize((W,H)))
 m=(a[:,:,3]>100).astype('uint8')
 def error(v):return n.count_nonzero(v!=v[:,::-1])/max(1,v.sum())
 if error(m)>=.32 or not m.any():return None
 _,z,X,Y=register(a,m)

 y,x=n.indices(m.shape,dtype='f')
 X=x+.78*(X-x)
 Y=y+.78*(Y-y)
 u,v=part_maps(c.remap(m,X,Y,0),kind=="bottom")
 v=v.astype("f")
 X=c.remap(X,u,v,1,borderMode=c.BORDER_REPLICATE)
 Y=c.remap(Y,u,v,1,borderMode=c.BORDER_REPLICATE)
 if kind=="bottom":
  f=n.clip((y-pad*scale-.07*(b-t)*scale)/(.28*(b-t)*scale),0,1)
  f=f*f*(3-2*f)
  X=x+(X-x)*f
  Y=y+(Y-y)*f
 if error(c.remap(m,X,Y,0))>error(m)+.006:return None
 dx=c.resize((X-x)*(w/W),(w,h),interpolation=2)
 dy=c.resize((Y-y)*(h/H),(w,h),interpolation=2)
 dx+=n.arange(w,dtype='f')
 dy+=n.arange(h,dtype='f')[:,None]
 result=c.remap(n.asarray(crop),dx,dy,c.INTER_LINEAR)
 out=im.convert('RGBA')
 out.paste(Image.fromarray(result,'RGBa').convert('RGBA'),roi)
 return out



