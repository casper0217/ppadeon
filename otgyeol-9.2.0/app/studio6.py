"""Conservative postflight for isolated studio garments."""
from PIL import Image
import numpy as np
import cv2 as cv

def transform(im, spec):
    size, offset = spec
    canvas = Image.new(im.mode, im.size, 'white' if im.mode=='RGB' else (0,0,0,0))
    canvas.paste(im.resize(tuple(size),Image.Resampling.LANCZOS),tuple(offset))
    canvas.info.update(im.info)
    return canvas

def wire(im,box,fix):
    x,y,r,b=box
    w=r-x
    roi=(x+w*29//100,y,x+w*71//100,y+(b-y)//5)
    a=np.array(im.crop(roi))
    gray=cv.cvtColor(a[:,:,:3],cv.COLOR_RGB2GRAY)
    white=((gray>172)&(a[:,:,3]>190)).astype('uint8')
    n,labels,stats,_=cv.connectedComponentsWithStats(white)
    mask=np.zeros_like(white)
    for i,(u,v,d,h,area) in enumerate(stats[1:],1):
        if v>w*.06 or h<w*.018 or area>w*w*.009:continue
        if u>w*.26 or u+d<w*.16:continue
        if d<w*.03 or area/(d*h)<.38:mask[labels==i]=1
    if not mask.any():return 0
    # Recover disconnected sloping wire segments beside an already detected stem.
    for i,(u,v,d,h,area) in enumerate(stats[1:],1):
        if w*.035<v<w*.13 and w*.025<d<w*.16 and .12<h/d<.9 and area<d*w*.012:
            ys,xs=np.where(labels==i)
            if len(xs)>12 and abs(np.corrcoef(xs,ys)[0,1])>.8:
                mask[labels==i]=1
    if not fix:return int(mask.sum())
    # A single vertical zip, drawcord or print is not hanger evidence.
    yy,xx=np.where(mask)
    mid=mask.shape[1]//2
    if (xx<mid-.035*w).sum()<.01*w or (xx>mid+.035*w).sum()<.01*w:
        return 0
    if yy.min()>.02*w or not np.any((abs(xx-mid)<.018*w)&(yy<.025*w)):
        return 0
    k=max(3,int(w*.004)|1)
    mask=cv.dilate(mask,np.ones((k,k),np.uint8))
    rgb=a[:,:,:3].copy()
    if np.median(gray[a[:,:,3]>190])>135:return 0
    rgb[a[:,:,3]<100]=np.median(rgb[a[:,:,3]>190],axis=0)
    a[:,:,:3]=cv.inpaint(rgb,mask,k,cv.INPAINT_TELEA)
    im.paste(Image.fromarray(a),roi[:2])
    return int(mask.sum())

def run(im,item):
    report=item['studio6']=dict(events=[],warnings=[])
    warn=report['warnings'].append
    event=report['events'].append
    group,_,role=item['row'][:3]
    if group.endswith(('상의','긴옷')) and '--pins' in __import__('sys').argv:
        im,count=sleeve_notches(im)
        if count:
            event('양 소매 고정핀 파임 복원')
            warn('소매 복원부 확인')
    alpha=im.getchannel('A')
    box=alpha.point(lambda x:255 if x>120 else 0).getbbox()
    if not box:
        warn('누끼 비어 있음')
        return im
    W,H=im.size
    x,y,r,b=box
    out=im.copy()
    small=np.asarray(alpha.resize((480,720)))>120
    n,lab,stats,_=cv.connectedComponentsWithStats(small.astype('uint8'))
    if n<2:return im
    main=1+stats[1:,4].argmax()
    mx,my,mw,mh,ma=map(int,stats[main])
    if ma<30000:
        warn('원단 면적 부족')
        return im
    for i,(u,v,d,h,area) in enumerate(stats[1:],1):
        if i==main:continue
        if area>150:
            warn('분리된 영역 확인')
            continue
        if mx<=u+d+7 and u-7<=mx+mw and my<=v+h+7 and v-7<=my+mh:continue
        if d>25 or h>25:continue
        rect=(max(0,int((u-2)*W/480)),max(0,int((v-2)*H/720)),min(W,int((u+d+2)*W/480)),min(H,int((v+h+2)*H/720)))
        out.paste((0,0,0,0),rect)
        event('외곽 고립 잔여물 제거')
    box=out.getchannel('A').point(lambda x:255 if x>120 else 0).getbbox()
    x,y,r,b=box
    if min(x,y,W-r,H-b)<2 or (r-x)*(b-y)<W*H*.13:
        warn('원단 잘림 또는 배경 잔존 확인')
        return im
    if group.endswith('하의'):
        band=small[my:my+mh//5,mx:mx+mw]
        cols=np.arange(mw)
        valid=(cols>mw*.32)&(cols<mw*.68)&band.any(0)
        if valid.sum()>35:
            tops=band.argmax(0)
            slope,base=np.polyfit(cols[valid],tops[valid],1)
            tilt=float(np.degrees(np.arctan(slope*H*480/(W*720))))
            if np.percentile(abs(tops[valid]-slope*cols[valid]-base),90)>6:
                warn('허리선 불규칙 · 집게 잔존 확인')
            elif .7<abs(tilt)<4 and '--shape-fit' in __import__('sys').argv:
                turned=out.rotate(tilt,resample=Image.Resampling.BICUBIC)
                tx,ty,tr,tb=turned.getbbox()
                if min(tx,ty,W-tr,H-tb)>3:
                    report['rotation']=tilt
                    out=turned
                    x,y,r,b=turned.getchannel('A').point(lambda x:255 if x>120 else 0).getbbox()
                    event('허리선 기울기 보정')
            elif abs(tilt)>=4:warn('허리선 수동 확인')
    if group.endswith('패딩') and role=='정면':
        count=wire(out,box,False)
        if count:
            candidate=out.copy()
            if wire(candidate,box,True) and wire(candidate,box,False)<count:
                out=candidate
                event('후드 흰 철사 부분 재보정')
                warn('후드 복원부 육안 확인')
            else:warn('후드 철사 후보 확인')
    if group.endswith(('패딩','청재킷','상의','긴옷','하의','민소매')):
        scale=min(.80*W/(r-x),.80*H/(b-y),1.12)
        spec=((round(W*scale),round(H*scale)),(round((W-scale*(x+r))/2),round((H-scale*(y+b))/2)))
        fixed=transform(out,spec)
        fx,fy,fr,fb=fixed.getbbox()
        if min(fx,fy,W-fr,H-fb)>0:
            report['transform']=spec
            fixed.info['studio_transform']=spec
            out=fixed
            event('중앙 배치 및 비율 유지')
    if 'rotation' in report:out.info['studio_rotation']=report['rotation']
    if not report['events']:
        return im
    return out

def jag(im):
    mask=np.asarray(im.getchannel('A').resize((960,1440)))>128
    rows=np.flatnonzero(mask.sum(1)>100)
    if len(rows)<100:return 0
    a=mask[rows[len(rows)//8:len(rows)*4//5]]
    return sum(int((abs(np.diff(t.argmax(1),2))>7).sum()) for t in (a,a[:,::-1]))

def recover(im,src,item):
    score=jag(im)
    if score<10:return im
    import backend,landscape912
    with Image.open(src) as f:
        photo=landscape912.upright(f).convert('RGB')
    if photo.size!=im.size:return im
    raw=backend.predict(np.asarray(photo))
    matte=Image.fromarray(np.clip(raw*255,0,255).astype('uint8'))
    a=np.asarray(im.getchannel('A').resize((480,720)))>128
    b=np.asarray(matte.resize((480,720)))>128
    overlap=(a&b).sum()/max(1,(a|b).sum())
    item['edge_retry']={'before':score,'overlap':float(overlap),'accepted':False}
    if overlap<.90:return im
    # Keep repaired collar and bottom. Replace outer sleeve zones only.
    W,H=im.size
    x,y,r,t=im.getbbox()
    gate=np.zeros((720,480),np.uint8)
    left,right=int((x+.24*(r-x))*480/W),int((r-.24*(r-x))*480/W)
    gate[int((y+.065*(t-y))*720/H):int(t*720/H)+3,:left]=255
    gate[int((y+.065*(t-y))*720/H):int(t*720/H)+3,right:]=255
    photo.putalpha(matte)
    result=Image.composite(photo,im,Image.fromarray(cv.GaussianBlur(gate,(7,7),1)).resize(im.size))
    result.info.update(im.info)
    after=jag(result)
    item['edge_retry'].update(after=after,accepted=after<score*.55)
    return result if after<score*.55 else im

def sleeve_notches(im):
    # Paired narrow slots ending in round pin holes on otherwise dark sleeves.
    alpha=np.asarray(im.getchannel('A'))
    x,y,r,b=im.getbbox()
    width=r-x
    if width<900:return im,0
    hits=[]
    for flip in (False,True):
        side=alpha[:,::-1] if flip else alpha
        side=side[:, :im.width//2]>128
        edge=side.argmax(axis=1)
        radius=max(10,round(width*.012))
        slope=(np.roll(edge,radius)+np.roll(edge,-radius))/2
        delta=edge-slope
        rows=np.arange(im.height)
        valid=(rows>y+.32*(b-y))&(rows<y+.7*(b-y))&(delta>.009*width)&(delta<.045*width)
        for run in np.split(rows[valid],np.flatnonzero(np.diff(rows[valid])>1)+1):
            if not width*.002<len(run)<width*.009:continue
            lo,hi=int(run[0]-5),int(run[-1]+6)
            start,end=int(edge[lo]),int(edge[hi])
            if abs(start-end)>width*.01 or min(start,end)<5:continue
            if max(start,end)>(im.width-width)//2+width*.14:continue
            hits.append((flip,lo,hi,start,end,int(edge[run].max()+7)))
    if len(hits)!=2 or hits[0][0]==hits[1][0] or abs(hits[0][1]-hits[1][1])>.055*(b-y):return im,0
    out=np.array(im)
    for flip,lo,hi,start,end,right in hits:
        arr=out[:,::-1] if flip else out
        left=min(start,end)-3
        if right<=left or right-left>.06*width:return im,0
        for line in (lo,hi):
            ref=arr[line,max(start,end)+2:right]
            if not len(ref) or np.median(ref[:,:3])>75 or np.median(ref[:,3])<240:return im,0
        for row in range(lo+1,hi):
            t=(row-lo)/(hi-lo)
            boundary=round((1-t)*start+t*end)
            xx=np.arange(left,right)
            top=arr[lo,xx+start-boundary].astype(float)
            bottom=arr[hi,xx+end-boundary]
            arr[row,left:right]=np.round(top*(1-t)+bottom*t).astype('uint8')
    repaired=Image.fromarray(out)
    repaired.info.update(im.info)
    return repaired,2
