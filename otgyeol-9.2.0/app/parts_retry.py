"""One local retry per supported garment region. No mirroring or deletion."""
import cv2 as cv
import numpy as np
import hashlib
from PIL import Image

def ease(t):
    t=np.clip(t,0,1)
    return t*t*(3-2*t)

def bands(m,kind):
    h,w=m.shape
    cols=(np.arange(w)+.5)/w
    high=m.argmax(0)
    low=h-1-m[::-1].argmax(0)
    valid=m.any(0)
    specs=[]
    if kind in ('top','long'):
        specs=[('어깨',high,.225,.318,high<h*.29),
               ('소매',low,.032,.122,(low>h*.41)&(low-high>h*.07)),
               ('밑단',low,.265,.402,low>h*.69)]
    elif kind=='vest':
        specs=[('밑단',low,.115,.385,low>h*.85)]
    for name,line,l,r,ok in specs:
        use=valid&ok
        idx=np.flatnonzero((cols>=l)&(cols<=r)&use&use[::-1])
        if len(idx)<.89*w*(r-l):continue
        yield name,idx,line

def boxes(item):
    rec=item.get('aligned_check') or {}
    for entry in [item.get(k) for k in ('collar_retry','zipper_edit','hanger920')]+rec.get('edits',[]):
        if entry and entry.get('box'):yield entry['box']
    for x,y in rec.get('regional',{}).get('restored',[])+rec.get('side',[]):
        yield x-24,y-24,x+24,y+24

def digest(img,box):
    return hashlib.sha256(img.crop(tuple(box)).tobytes()).hexdigest()

def verify(im,record):
    return all(digest(im,r['box'])==r['sha256'] for r in record.get('patches',[]))

def detail_at_risk(raw,delta):
    # Protect rectangular pocket seams and clusters of high contrast lettering.
    # A rigid translation is fine; reject a differential displacement across detail.
    ratio=min(1.,420/max(raw.shape[:2]))
    mini=cv.resize(raw,None,fx=ratio,fy=ratio,interpolation=cv.INTER_AREA)
    y=cv.cvtColor(mini,cv.COLOR_RGBA2GRAY)
    inside=cv.erode(np.uint8(mini[:,:,3]>215),np.ones((9,9),'uint8'))
    edges=cv.Canny(y,40,90)*inside
    lines=cv.morphologyEx(edges,cv.MORPH_CLOSE,np.ones((3,3),'uint8'))
    shift=cv.resize(delta,(y.shape[1],y.shape[0]))
    for c in cv.findContours(lines,cv.RETR_LIST,cv.CHAIN_APPROX_SIMPLE)[0]:
        x,t,w,h=cv.boundingRect(c)
        if min(w,h)<16 or cv.contourArea(c)<.65*w*h:continue
        if np.ptp(shift[t:t+h,x:x+w])*ratio>1.5:return True
    # Repeated fine weave alone has few isolated bright/dark ink strokes.
    strong=cv.absdiff(y,cv.GaussianBlur(y,(0,0),2))>30
    ink=np.uint8(strong)*inside
    labels=cv.dilate(ink,np.ones((7,7),'uint8'))
    for x,t,w,h,n in cv.connectedComponentsWithStats(labels)[2][1:]:
        if min(w,h)<11 or n<140 or n<.38*w*h:continue
        if n>.38*inside.sum() or h>2.7*w:continue
        strokes=ink[t:t+h,x:x+w]
        if strokes.sum()<25 or np.ptp(y[t:t+h,x:x+w])<150:continue
        if np.ptp(shift[t:t+h,x:x+w])*ratio>1.5:return True
    return False

def retry(image,item):
    if item.get('protect_shape'):return image
    if image.mode!='RGBA' or min(image.size)<950:return image
    kind=item.get('garment',{}).get('kind')
    if kind not in ('top','long','vest') or item['row'][2] not in ('정면','후면'):return image
    if any(item.get(k) for k in ('manual_change','edit_failed','inspection_error','parts_retry')):return image
    if any(t in item.get('note','') for t in ('마네킹','비대칭 디자인','사선 구도')):return image
    alpha=image.getchannel('A')
    mask=np.uint8(np.asarray(alpha)>140)
    l,t,w,h=cv.boundingRect(mask)
    if min(w,h)<720 or not .48<w/h<1.44 or min(l,t,image.width-l-w,image.height-t-h)<10:return image
    m=mask[t:t+h,l:l+w]
    if np.count_nonzero(m!=m[:,::-1])>.115*m.sum():return image
    protect=list(boxes(item))
    result=image
    changes=[]
    pad=round(.025*h)
    current=np.pad(m,((pad,pad),(0,0)))
    for name,idx,line in bands(m,kind):
        d=line[idx]-line[::-1][idx]
        bias=float(np.median(d))
        if not .005*h<abs(bias)<.029*h or np.mean(d*np.sign(bias)>0)<.86:continue
        if np.percentile(abs(d-bias),80)>max(.009*h,abs(bias)*.9):continue
        if name=='어깨':
            left,right=.125,.329
            top,base=0,.36
        elif name=='소매':
            left,right=0,.218
            top,base=max(.32,float(np.min(line[idx]))/h-.37),1
        else:
            left,right=(.21,.46) if kind!='vest' else (.035,.46)
            top,base=.665,1
        margin=round(.024*h)
        x0,x1=int(w*left),int(w*right)
        y0,y1=round(h*top),round(h*base)
        if y0==0:y0=-min(t-2,margin)
        if y1==h:y1+=min(image.height-t-h-2,margin)
        if np.min(line[idx])-y0<.018*h or y1-np.max(line[idx])<.018*h:continue
        # Only translate a thin region. Keep the fabric between shoulders and hem fixed.
        xx=np.arange(x0,x1,dtype='f')[None,:]/w
        yy=np.arange(y0,y1,dtype='f')[:,None]/h
        if name=='어깨':weight=ease((xx-left)/.09)*ease((right-xx)/.115)*ease((base-yy)/.185)
        elif name=='소매':weight=ease((right-xx)/.094)*ease((yy-top)/.24)
        else:weight=ease((xx-left)/.075)*ease((right-xx)/.096)*ease((yy-top)/.19)
        X=np.arange(x0,x1)
        rects=[(l+x0,t+y0,l+x1,t+y1),(l+w-x1,t+y0,l+w-x0,t+y1)]
        for x,y,r,b in protect:
            for a,c,e,f in rects:
                if x>=e or r<=a or b<=c or y>=f:continue
                if a==rects[1][0]:u,v=l+w-r,l+w-x
                else:u,v=x-l,r-l
                dist=np.maximum(np.maximum(u-X,X-v+1)[None,:],np.maximum(y-t-yy*h,yy*h+t-b+1))
                weight*=ease((dist-3)/(.085*w))
        # Cap shear and local scale change. Skip work that would fight a protected detail.
        shift=weight*np.float32(np.clip(bias*.47,-.008*h,.008*h))
        shear=max(np.abs(np.diff(shift,axis=k)).max() for k in (0,1))
        if shear>.11:shift*=.11/shear
        sy,sx=np.indices(shift.shape,dtype='f')
        pieces=[]
        trial=current.copy()
        for side,box in enumerate(rects):
            crop=result.crop(box)
            raw=np.asarray(crop)
            delta=shift if not side else -shift[:,::-1]
            if detail_at_risk(raw,delta):break
            # Premultiplied interpolation avoids pulling background colour into the cutout.
            warped=cv.remap(np.asarray(crop.convert('RGBa')),sx,sy+delta,cv.INTER_LINEAR,borderMode=cv.BORDER_REPLICATE)
            part=np.array(Image.fromarray(warped,'RGBa').convert('RGBA'))
            static=(abs(delta)<.016)|((part[:,:,3]==0)&(raw[:,:,3]==0))
            part[static]=raw[static]
            if (part[:2,:,3]>128).any() and y0<0:break
            if (part[-2:,:,3]>128).any() and y1>h:break
            x=box[0]-l
            trial[pad+y0:pad+y1,x:x+x1-x0]=part[:,:,3]>140
            pieces.append((box,Image.fromarray(part)))
        if len(pieces)!=2:continue
        def score(z):
            edge=z.argmax(0) if name=='어깨' else h-1-z[::-1].argmax(0)
            return np.abs(edge[idx]-edge[::-1][idx])
        before=score(current);after=score(trial)
        if np.mean(after)>.75*np.mean(before) or np.percentile(after,90)>np.percentile(before,90):continue
        if abs(int(trial.sum())-int(current.sum()))>.002*int(current.sum()):continue
        if np.count_nonzero(trial!=trial[:,::-1])>np.count_nonzero(current!=current[:,::-1]):continue
        if np.any((trial!=current)[:,round(.46*w):round(.54*w)]):continue
        if result is image:result=image.copy()
        for box,piece in pieces:result.paste(piece,box)
        current=trial
        v1,v2=round(float(before.mean()),1),round(float(after.mean()),1)
        pos=int(idx[len(idx)//2])
        changes.append(dict(kind=name,boxes=rects,before=v1,after=v2,point=[l+pos,t+int(line[pos]-bias*.4)],
                     description=f'{name} · 좌우 평균 높이 차이 {v1} → {v2}픽셀'))
    if not changes:return image
    for box in protect:
        if digest(result,box)!=digest(image,box):return image
    patches=[dict(box=list(box),sha256=digest(result,box)) for entry in changes for box in entry['boxes']]
    item['parts_retry']=dict(edits=changes,patches=patches)
    return result

def apply(image,item,log):
    try:return retry(image,item)
    except Exception as exc:
        log('부분 보정 보류 · 기존 이미지 유지 · '+str(exc)[:120])
        return image
