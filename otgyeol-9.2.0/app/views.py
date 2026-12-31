from pathlib import Path
import cv2 as cv,numpy as np
from PIL import Image
def normalized(mask):
    c=max(cv.findContours(mask.astype('uint8'),cv.RETR_EXTERNAL,cv.CHAIN_APPROX_SIMPLE)[0],key=cv.contourArea)
    x,y,w,h=cv.boundingRect(c)
    solid=np.zeros_like(mask,dtype='uint8')
    cv.drawContours(solid,[c],0,1,-1)
    return cv.resize(solid[y:y+h,x:x+w],(160,200),interpolation=cv.INTER_NEAREST),(x,y,w,h)
def choose(mask,role):
    body,box=normalized(mask)
    with np.load(Path(__file__).with_name('views.npz')) as db:
        templates=db['masks'];primary=db['primary'];back=db['back']
    mirror=np.sum(body&body[:,::-1])/np.sum(body|body[:,::-1])
    scores=(templates&body).sum((1,2))/(templates|body).sum((1,2))
    scores-=.014*(back!=(role=='후면'))
    order=np.argsort(-scores)
    best=order[0]
    protect=(mirror<.91 and not (primary[best] and scores[best]>.85 and mirror>.79)) or (not primary[best] and scores[best]>.80) or scores[best]<.70
    weights=np.exp(45*(scores-scores.max()))*np.where(primary,1.,.2)
    ref=np.average(templates,axis=0,weights=weights)
    msg=f" · {'사선·비대칭 보호' if protect else '대칭 기준'} (좌우 {mirror:.2f}, 유사도 {scores[best]:.2f})"
    return protect,ref,box,msg
def repair(im,ref,box):
    # Only small enclosed gaps in consistent fabric, away from placket and neckline.
    x,y,w,h=box
    alpha=np.asarray(im.getchannel('A'))
    mask=cv.resize(alpha,(500,750),interpolation=cv.INTER_AREA)
    n,lab,stats,_=cv.connectedComponentsWithStats((mask<80).astype('uint8'))
    fixes=[]
    for i,(l,t,b,d,area) in enumerate(stats[1:],1):
        if not (3<=area<=65 and max(b,d)<=15 and min(b,d)<=6):continue
        u=(l+b/2-x)/w;v=(t+d/2-y)/h
        if not (.09<u<.91 and abs(u-.5)>.095 and .14<v<.84):continue
        if ref[int(v*200),int(u*160)]<.94:continue
        if min(l,t)<5 or l+b>=495 or t+d>=745:continue
        rect=(int((l-4)*im.width/500),int((t-4)*im.height/750),int((l+b+4)*im.width/500),int((t+d+4)*im.height/750))
        a=np.array(im.crop(rect))
        hole=(a[:,:,3]<200).astype('uint8')
        if not hole.any() or hole[0].any() or hole[-1].any() or hole[:,0].any() or hole[:,-1].any():continue
        ring=(cv.dilate(hole,np.ones((9,9),np.uint8))>0)&(a[:,:,3]>245)
        if ring.sum()<30 or a[:,:,:3][ring].std(0).max()>11:continue
        a[:,:,:3]=cv.inpaint(a[:,:,:3].copy(),hole,4,cv.INPAINT_NS)
        a[:,:,3][hole>0]=255
        fixes.append((rect,Image.fromarray(a)))
    if len(fixes)>3:return ' · 다중 구멍 복원 보류 확인'
    for rect,patch in fixes:im.paste(patch,rect[:2])
    return f' · 원단 미세 복원 {len(fixes)}곳 확인' if fixes else ''

def detached_side_rail(im):
    """Remove a tall frame-edge stand only across a fully transparent gap."""
    w,h=im.size
    alpha=im.getchannel('A')
    mask=np.asarray(alpha)
    if not (mask[:,0].any() or mask[:,-1].any()):return ''
    _,labels,stats,_=cv.connectedComponentsWithStats(np.uint8(mask>0))
    if len(stats)<3:return ''
    main=1+int(stats[1:,4].argmax())
    x,y,b,c,size=stats[main]
    if b<.4*w or c<.45*h or abs(x+b/2-w/2)>.1*w:return ''
    removed=[]
    for i,(l,t,bw,bh,n) in enumerate(stats[1:],1):
        if i==main or bw>.125*w or bh<.58*h or bh<8*bw or n>.2*size:continue
        if not (l==0 and bw+.04*w<x or l+bw==w and l>x+b+.04*w):continue
        if t!=0 and t+bh!=h:continue
        removed.append(i)
    if not removed:return ''
    cleaned=mask.copy()
    for i in removed:
        cleaned[labels==i]=0
        # Clear near-invisible matte dust only within the removed stand's span.
        l,_,bw,_,_=stats[i]
        strip=cleaned[:,l:l+bw]
        strip[strip<=1]=0
    im.putalpha(Image.fromarray(cleaned))
    return ' · 하의와 분리된 화면 가장자리 촬영대 제거'

def rail(im):
    a=np.asarray(im.resize((400,600)))
    m=a[:,:,3]>80
    sides=m[:160,:35].any(1)|m[:160,-35:].any(1)
    if not sides.any():return ''
    bottom=np.flatnonzero(sides)[-1]
    if m[:160,-35:].any() and m[:160,:35].any():bottom=min(np.flatnonzero(m[:160,-35:].any(1))[-1],np.flatnonzero(m[:160,:35].any(1))[-1])
    if bottom>143:return ''
    # Find a narrow gap following a cross-frame rail, then sustained opaque textile.
    solid=(m & ((a[:,:,:3].max(2)<190)|(np.ptp(a[:,:,:3],axis=2)>32)))
    run=cv.morphologyEx(solid.astype('uint8'),cv.MORPH_OPEN,np.ones((6,9),np.uint8))
    starts=np.flatnonzero(run[bottom+2:220,95:305].sum(1)>14)
    if not len(starts) or starts[0]<4:return ''
    start=bottom+2+starts[0]
    if run[start+20:start+55].mean()<.2:return ''
    alpha=im.getchannel('A')
    alpha.paste(0,(0,0,im.width,round((start-2)*im.height/600)))
    im.putalpha(alpha)
    return ' · 상단 촬영대 분리 확인'


def extensions(im):
    a=np.array(im.resize((400,600)))
    rgb=a[:,:,:3];m=a[:,:,3]>80
    neutral=(np.ptp(rgb,axis=2)<26)&(rgb.min(2)>125)&m
    if neutral[:65,145:255].sum()<900 and neutral[540:,130:270].sum()<550:return ''
    if ((np.ptp(rgb,axis=2)>32)|(rgb.max(2)<95))[200:400,145:255].mean()<.65:return ''
    yy,xx=np.indices(m.shape)
    zone=((yy<175)&(abs(xx-200)<65))|((yy>330)&((abs(xx-200)>100)|(yy>465)))
    cut=np.zeros_like(m,np.uint8)
    for c in cv.findContours((neutral&zone).astype('uint8'),cv.RETR_EXTERNAL,cv.CHAIN_APPROX_SIMPLE)[0]:
        x,y,w,h=cv.boundingRect(c)
        if h<12 or w<5 or w>122:continue
        if y<65 or y+h>540 or (y>330 and (x<90 or x+w>310)):
            cv.drawContours(cut,[c],0,1,-1)
    if not cut.any():return ''
    # Refine at original resolution, preserving colored and dark cloth.
    alpha=np.array(im.getchannel('A'))
    for c in cv.findContours(cut,cv.RETR_EXTERNAL,cv.CHAIN_APPROX_SIMPLE)[0]:
        x,y,w,h=cv.boundingRect(c)
        l,t,r,b=max(0,x-2),max(0,y-2),min(400,x+w+2),min(600,y+h+2)
        box=(int(l*im.width/400),int(t*im.height/600),int(r*im.width/400),int(b*im.height/600))
        patch=np.array(im.crop(box))[:,:,:3]
        remove=cv.resize(cv.dilate(cut[t:b,l:r],np.ones((5,5),np.uint8)),(patch.shape[1],patch.shape[0]))
        remove=(remove>0)&(np.ptp(patch,axis=2)<33)&(patch.min(2)>110)
        alpha[box[1]:box[3],box[0]:box[2]][remove]=0
    im.putalpha(Image.fromarray(alpha))
    return ' · 마네킹 경계 확인'+hand(im)

def hand(im):
 a=np.asarray(im.resize((400,600)))
 g=cv.cvtColor(a,cv.COLOR_RGBA2GRAY)
 m=(a[:,:,3]>90)
 pale=(np.ptp(a[:,:,:3],axis=2)<25)&(g>96)&m
 z=np.zeros_like(g);z[235:465,30:149]=1;z[235:465,251:370]=1
 for c in cv.findContours((pale&z).astype('uint8'),cv.RETR_EXTERNAL,cv.CHAIN_APPROX_SIMPLE)[0]:
  x,y,w,h=cv.boundingRect(c)
  if not (9<=w<=45 and 15<=h<=80 and .85<h/w<4 and 240<y<410):continue
  if (m[y-12:y-2,x:x+w]&(g[y-12:y-2,x:x+w]<76)).mean()<.65:continue
  if m[y+h+3:y+h+10,x:x+w].mean()>.05:continue
  box=(int((x-5)*im.width/400),int((y-12)*im.height/600),int((x+w+5)*im.width/400),int((y+h+8)*im.height/600))
  p=np.array(im.crop(box));v=cv.cvtColor(p,cv.COLOR_RGBA2GRAY)
  dark=((v<75)&(p[:,:,3]>150)).astype('uint8')
  dark=cv.morphologyEx(dark,cv.MORPH_OPEN,np.ones((5,5),np.uint8))

  rows=np.indices(v.shape)[0]
  top=round(11*im.height/600)
  valid=(dark[:top].mean(0)>.6)
  boundary=np.argmax((dark==0)&(rows>=int(top*.5)),0)
  valid&=(boundary>0)&(boundary<top*1.8)
  if valid.sum()<.48*v.shape[1]:continue
  xx=np.arange(len(valid));fit=np.polyfit(xx[valid],boundary[valid],1)
  if abs(fit[0])>.7 or np.median(abs(np.polyval(fit,xx[valid])-boundary[valid]))>4:continue
  border=np.where(valid,boundary,np.polyval(fit,xx))
  remove=rows>=border+1
  if ((v<75)&remove&(p[:,:,3]>170)).sum()>.02*remove.sum():continue
  p[:,:,3][remove]=0
  im.paste(Image.fromarray(p),box[:2])
  return ' · 마네킹 손 경계 확인'
 return ''
