from pathlib import Path
from PIL import Image,ImageDraw
import numpy as np,cv2 as cv,json
def candidates(im):
 g=np.array(im.convert('L'));h,w=g.shape
 points=[]
 for x,y,b,d,n in cv.connectedComponentsWithStats((g>132).astype('uint8'))[2][1:]:
  if not .0017*w<b<.006*w or abs(b-d)>4 or n<.47*b*d:continue
  u,v,r=int(x+b//2),int(y+d//2),int(max(b,d))
  if min(u,v,w-u,h-v)<4*r:continue
  patch=g[v-3*r:v+3*r,u-3*r:u+3*r]
  if np.percentile(patch,92)>118:continue
  points.append((u,v,r))
 return points
if __name__=='__main__':
 sheet=Image.new('RGB',(800,900));draw=ImageDraw.Draw(sheet)
 data=[]
 for p in sorted(Path('../check/cases20').glob('*.jpg')):
  im=Image.open(p)
  for x,y,r in candidates(im)[:12]:
   i=len(data);l=i%10*80;t=i//10*90
   sheet.paste(im.crop((x-5*r,y-5*r,x+5*r,y+5*r)).resize((80,76)),(l,t));draw.text((l,t+76),str(i));data.append([p.name,x,y,r])
 sheet.save('labels.jpg');Path('points.json').write_text(json.dumps(data));print(len(data))

from functools import lru_cache
def feature(im,x,y,r):
 a=np.asarray(im.crop((x-3*r,y-3*r,x+3*r,y+3*r)).convert('L').resize((24,24)),dtype='f')
 return (a-np.median(a)).ravel()/255
@lru_cache(None)
def weights():
 with np.load(Path(__file__).with_name('pin6.npz')) as f:return f['w'],float(f['b'])
def score(im,x,y,r):
 W,b=weights()
 return float(1/(1+np.exp(-np.clip(feature(im,x,y,r)@W+b,-30,30))))
