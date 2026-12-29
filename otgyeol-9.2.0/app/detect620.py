"""Local proposals. No edits are made by this module."""
import numpy as np, cv2 as cv
from pathlib import Path
from imaging import read,resize
ROOT=Path(__file__).resolve().parent
def feature(a,box):
 x,y,u,v=box
 g=cv.cvtColor(a[y:v,x:u],cv.COLOR_RGBA2GRAY)
 z=cv.resize(g,(20,20),interpolation=cv.INTER_AREA).astype('f')
 center=z[9:11,9:11].mean()
 ring=z.copy();ring[7:13,7:13]=np.median(z)
 stats=np.array([(center-np.percentile(ring,94))/32,(center-np.median(z))/70,ring.std()/20,np.max(ring)/100,np.mean(ring>140)*8,np.mean(z>128)*8])
 return np.r_[((z-np.median(z))/max(28,z.std())).flatten().clip(-3,3)*.25,stats]
def fit(X,y):
 rng=np.random.default_rng(620)
 W=rng.normal(0,.045,(406,20));V=rng.normal(0,.15,20);b=0.
 for _ in range(240):
  h=np.tanh(X@W);d=(1/(1+np.exp(-np.clip(h@V+b,-20,20)))-y)/len(y)
  W-=.045*(X.T@((1-h*h)*d[:,None]*V)+.015*W)
  V-=.045*(h.T@d+.015*V);b-=.045*d.sum()
 return dict(W=W,V=V,b=b)
def score(x,m):
 return float(1/(1+np.exp(-np.tanh(x@m['W'])@m['V']-m['b'])))
def train(rows,dest):
 x=np.array([r[1] for r in rows]);y=np.array([r[2] for r in rows]);groups=np.array([r[0] for r in rows])
 if len(set(groups))<3 or len(rows)<20:raise ValueError('최소 3제품과 핀·보존 판정 총 20개 필요')
 report={}
 for g in sorted(set(groups)):
  t=groups==g
  if len(set(y[~t]))!=2:raise ValueError('한 제품을 제외해도 핀과 보존 예시가 모두 필요합니다')
  model=fit(x[~t],y[~t]);pred=np.array([score(a,model)>=.5 for a in x[t]])
  report[str(g)]=[int(sum(y[t])),int(sum(pred & (y[t]==1))),int(sum(pred & (y[t]==0))),int(sum(y[t]==0))]
 np.savez(dest,**fit(x,y))
 return report
def patch(x,y,r,w,h):
 span=max(5,int(r*2.5))
 return [max(0,x-span),max(0,y-span),min(w,x+span),min(h,y+span)]
def proposals(a,model=None):
 H,W=a.shape[:2];g=cv.cvtColor(a,cv.COLOR_RGBA2GRAY)
 scale=max(3,round(W*.004));pts=[]
 if model is None:model=ROOT/'pin620.npz'
 with np.load(model) as m:
  for mode in (cv.MORPH_TOPHAT,cv.MORPH_BLACKHAT):
   z=cv.morphologyEx(g,mode,cv.getStructuringElement(cv.MORPH_ELLIPSE,(scale*2+1,)*2))
   for x,y,w,h,n in cv.connectedComponentsWithStats((z>42).astype('uint8'))[2][1:].tolist():
    r=max(w,h)
    if not .0013*W<=r<=.007*W or min(w,h)<.62*r or n<.43*w*h:continue
    cx,cy=x+w//2,y+h//2
    if not .07*W<cx<.93*W or cy<H*.12 or a[cy,cx,3]<120:continue
    box=patch(cx,cy,r,W,H)
    s=score(feature(a,box),m)
    if mode==cv.MORPH_BLACKHAT:s=min(.49,s)
    x0,y0,x1,y1=box
    tile=g[y0:y1,x0:x1]
    contrast=float(g[cy,cx])-np.percentile(tile,90)
    if mode==cv.MORPH_TOPHAT and (s<.5 or contrast<45):continue
    if mode==cv.MORPH_BLACKHAT and (np.percentile(tile,10)-float(g[cy,cx])<70 or np.median(tile)<135):continue
    pts.append((s,box))
 result=[]
 for s,box in sorted(pts,reverse=True):
  x,y,u,v=box
  if any(l<=(x+u)/2<=r and t<=(y+v)/2<=b for _,l,t,r,b in result):continue
  result.append(['pin',*box])
  if len(result)>=8:break
 img=resize(a,1000);h,w=img.shape[:2];gray=cv.cvtColor(img,cv.COLOR_RGBA2GRAY)
 def add(k,x,y,u,v,pad):
  result.append([k,max(0,int((x-pad)*W/w)),max(0,int((y-pad)*H/h)),min(W,int((u+pad)*W/w)),min(H,int((v+pad)*H/h))])
 lines=cv.HoughLinesP(cv.Canny(gray,25,90),1,np.pi/360,32,minLineLength=int(.09*w),maxLineGap=9)
 poles=[];top=[]
 for x,y,u,v in ([] if lines is None else lines.reshape(-1,4).tolist()):
  dx=abs(u-x);dy=abs(v-y)
  if dy>.16*h and dx<.055*dy and abs(x-w/2)>.29*w:poles.append((dy,x,y,u,v))
  if max(y,v)<.32*h and .2*w<min(x,u) and max(x,u)<.8*w and dx>.05*w and dy<dx*.85:top.append((x,y,u,v))
 for length,x,y,u,v in sorted(poles,reverse=True):
  if any(z[0]=='rod' and (z[1]+z[3])/2<x*W/w+.055*W and (z[1]+z[3])/2>x*W/w-.055*W for z in result):continue
  partners=[(x2,u2) for _,x2,y2,u2,v2 in poles if .007*w<abs(x2-x)<.048*w and min(max(y,v),max(y2,v2))-max(min(y,v),min(y2,v2))>.45*length]
  if not partners and length<.28*h:continue
  ends=[x,u]+[z for pair in partners for z in pair]
  add('rod',min(ends),min(y,v),max(ends),max(y,v),6)
 if top:
  xx=[x for l in top for x in l[::2]];yy=[y for l in top for y in l[1::2]]
  add('hanger',min(xx),min(yy),max(xx),max(yy),8)
 # Paired small vertical fixtures near waist rail.
 bars=[]
 for x,y,b,d,n in cv.connectedComponentsWithStats((gray<110).astype('uint8'))[2][1:].tolist():
  if .15*w<x<.85*w and .05*h<y<.29*h and .009*w<b<.08*w and b*.8<d<.1*h:bars.append((x,y,b,d))
 for x,y,b,d in bars[:50]:
  if any(abs(x-u)>.16*w and abs(y-v)<.022*h and (x-w/2)*(u-w/2)<0 for u,v,_,_ in bars):
   add('clip',x,y,x+b,y+d,4)
   if sum(z[0]=='clip' for z in result)>=4:break
 # Light low-saturation forms below dark cuffs.
 hsv=cv.cvtColor(img[:,:,:3],cv.COLOR_RGB2HSV)
 light=((gray>142)&(gray<249)&(hsv[:,:,1]<105)&(img[:,:,3]>150)).astype('uint8')
 for x,y,b,d,n in sorted(cv.connectedComponentsWithStats(cv.morphologyEx(light,cv.MORPH_OPEN,np.ones((5,5),'uint8')))[2][1:].tolist(),key=lambda z:-z[4]):
  if abs(x+b/2-w/2)<.23*w or not .38*h<y<.85*h or not .035*h<d<.19*h or not .015*w<b<.14*w:continue
  if np.mean(gray[y-15:y,x:x+b]<115)>.25:add('mannequin',x,y,x+b,y+d,6)
  if sum(z[0]=='mannequin' for z in result)>=2:break
 return result


def fit_user(active,record,verify,files):
 import json,datetime
 dest=Path('experiments')/datetime.datetime.now().strftime('%Y%m%d%H%M%S%f')
 rows={k:[] for k in ('pin','rod','hanger','clip','mannequin')}
 sources=[]
 for cut,v in active():
  rec=record(v);verify(rec)
  pid=cut.split('/')[0]
  if int(__import__('hashlib').sha256(pid.encode()).hexdigest(),16)%10>=6:continue
  a=read(files(cut)['original'])
  sources.append([cut,v])
  for label,*box in rec['boxes']:
   if label not in rows and label not in ('keep','logo','button','label','asym'):continue
   f=feature(a,box)
   for name in rows:
    rows[name].append((pid,f,int(label==name)))
 dest.mkdir(parents=True)
 results={}
 for k,records in rows.items():
  try:results[k]=train(records,dest/(k+'.npz'))
  except ValueError as err:results[k]=str(err)
 (dest/'evaluation.json').write_text(json.dumps(dict(results=results,sources=sources),ensure_ascii=False,indent=2),encoding='utf8')
 return str(dest.resolve())+' · 후보 모델 '+str(len(list(dest.glob('*.npz'))))+'개 · 자동 적용 안 함'
