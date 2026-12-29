from pathlib import Path
import numpy as np,cv2 as cv
from PIL import Image,ImageOps
from alignment import compare
cv.setNumThreads(1)
def read(p):
 with Image.open(p) as im:return np.asarray(__import__('landscape912').upright(im).convert('RGBA'))
def subject(a):
 if a[:,:,3].min()<128:return a[:,:,3]>100
 g=a[:,:,:3].astype('int16')
 bg=np.median(np.concatenate([g[:4],g[-4:]],axis=0).reshape(-1,3),0).astype('int16')
 return np.max(np.abs(g-bg),2)>24
def resize(a,w=1100):
 s=min(1,w/max(a.shape[:2]));return cv.resize(a,None,fx=s,fy=s,interpolation=cv.INTER_AREA)
def canonical(a):
 g=cv.cvtColor(a,cv.COLOR_RGBA2GRAY);mask=subject(a)
 g[~mask]=255
 return cv.cvtColor(g,cv.COLOR_GRAY2RGB)
def signature(a):
 g=cv.resize(canonical(resize(a,320)),(32,32))[:,:,0]
 z=cv.dct(g.astype('f'))[:8,:8].flatten()[1:]
 return np.packbits(z>np.median(z)).tobytes().hex()
def align(a,b):
 x,y=resize(a),resize(b);H,W=a.shape[:2]
 cv.setRNGSeed(61)
 res=compare(canonical(x),canonical(y))
 if res is None:raise ValueError('공통 특징 부족 · 정렬 보류')
 m=np.array(res[-1]['matrix']);h,w=x.shape[:2]
 scale=float(np.linalg.norm(m[0,:2]));angle=float(np.degrees(np.arctan2(m[1,0],m[0,0])))
 if not .65<=scale<=1.55 or abs(angle)>15:raise ValueError('배율 또는 회전 범위 초과')
 f=subject(x);g=cv.warpAffine(subject(y).astype('uint8'),m,(w,h))>0
 iou=float((f&g).sum()/max(1,(f|g).sum()))
 if iou<.76:raise ValueError('실루엣 불일치 %.3f'%iou)
 m=np.diag([W/w,H/h])@m@np.diag([y.shape[1]/b.shape[1],y.shape[0]/b.shape[0],1])
 aligned=cv.warpAffine(b,m,(W,H))
 valid=cv.warpAffine(np.ones(b.shape[:2],'uint8'),m,(W,H),flags=cv.INTER_NEAREST)
 valid=cv.erode(valid,np.ones((15,15),'uint8'),borderType=cv.BORDER_CONSTANT,borderValue=0)>0
 fg=subject(a);bg=subject(aligned);common=valid&fg&bg
 if common.sum()<500:raise ValueError('제품 영역 부족')
 shift=[];diff=np.zeros_like(valid,dtype='uint8')
 for k in range(3):
  z=cv.subtract(a[:,:,k],aligned[:,:,k],dtype=cv.CV_16S)
  bias=int(np.median(z[common][::8]));shift.append(bias)
  np.maximum(diff,cv.convertScaleAbs(z,beta=-bias),out=diff)
 if diff[common].mean()>24:raise ValueError('정렬 후 제품 내부 잔차 과다')
 large=cv.morphologyEx(((diff>75)&common).astype('uint8'),cv.MORPH_OPEN,np.ones((5,5),'uint8'))
 if cv.connectedComponentsWithStats(large)[2][1:,4].max(initial=0)>.035*common.sum():raise ValueError('제품 내부의 큰 차이 · 오연결 확인')
 alpha=cv.absdiff(a[:,:,3],aligned[:,:,3])
 delta=valid&(((fg|bg)&((diff>32)|((diff>12)&(cv.blur(diff,(7,7))>20))))|((alpha>20)&(fg|bg)))
 return aligned,delta,valid,dict(matrix=m.tolist(),iou=iou,shift=shift,angle=angle)
def layers(p):
 if p.suffix.lower()!='.psd':return []
 with Image.open(p) as im:
  return [str(v[0]) for v in getattr(im,'layers',[])]
def maskfile(p,shape):
 with Image.open(p) as im:
  im=__import__('landscape912').upright(im)
  if 'A' in im.getbands() and im.getchannel('A').getextrema()[0]<255:im=im.getchannel('A')
  a=np.array(im.convert('L'))>127
 if a.shape!=shape:raise ValueError('마스크 크기 불일치')
 return a
