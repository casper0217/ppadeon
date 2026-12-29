"""Local QA of sleeveless full views. All tolerances use a 4000px reference width."""
import cv2 as cv
import protect900
import numpy as np
from PIL import Image, ImageOps

def smooth(x,sigma):
    return cv.GaussianBlur(x.astype('f')[:,None],(1,0),sigma).ravel()

def component(mask,k=0):
    a=mask.astype('uint8')
    if k:a=cv.morphologyEx(a,cv.MORPH_CLOSE,np.ones((k,k),np.uint8))
    _,labels,stats,_=cv.connectedComponentsWithStats(a)
    for i,box in enumerate(stats[1:],1):
        yield box.tolist(),labels,i

def loop(raw,cut,debug=False):
    # Outside on left. Require a curved, neutral metal arc in the SOURCE.
    g=cv.cvtColor(raw,cv.COLOR_RGB2GRAY)
    a=cut[:,:,3]
    x=np.arange(g.shape[1])
    e=(a>145).argmax(1)
    e[e==0]=480
    corner=e[60:410].argmin()+60
    median=np.median(g[corner+40:corner+330,350:425])
    metal=(np.ptp(raw,2)<32)&(g>103)&(g<(187 if median>165 else 208))
    metal[:,390:]=False
    metal=cv.morphologyEx(metal.astype('uint8'),cv.MORPH_CLOSE,np.ones((5,5),'uint8'))
    metal=cv.morphologyEx(metal,cv.MORPH_OPEN,cv.getStructuringElement(cv.MORPH_ELLIPSE,(9,9)))
    for (l,t,w,h,n),lab,i in component(metal,7):
        if debug and n>500:print('cc',round(median),corner,l,t,w,h,n)
        if not (52<w<=390 and 175<h<540 and 2200<n<34000 and abs(t-corner)<110):continue
        ys=np.arange(t,t+h)
        region=lab[ys]==i
        end=region.shape[1]-region[:,::-1].argmax(1)
        start=region.argmax(1)
        arc=(start[:h//5].max()+start[-h//5:].max())/2-start[h//3:2*h//3].min()
        touch=(end>=e[ys]-7)&(end<e[ys]+110)
        if debug:print('arc',arc,'touch',touch.sum(),np.percentile(end-e[ys],[10,50,90]))
        if arc<33 or touch.sum()<14 or not touch[:h//3].any() or not touch[-h//3:].any():continue
        # Fit the cloth edge to the two contact areas and the exposed armhole below.
        y=np.arange(len(e))
        known=np.zeros(len(e),bool)
        ref=e.astype('f')
        ref[ys[touch]]=end[touch]+1
        known[ys[touch]]=True
        known[t+h+9:min(len(e),t+h+118)]=True
        known[ys[(end<e[ys]-10)&(start<e[ys]-40)]]=True
        z=(y-t)/h
        for _ in range(5):
            if known.sum()<60 or known[:t+h//3].sum()<6:break
            fit=np.polyval(np.polyfit(z[known],ref[known],2),z)
            known&=(abs(fit-ref)<max(5,18-_*3))
        else:
            if debug:print('fit',round(fit[t]),round(fit[t+h//2]),round(fit[t+h]), 'edge',e[t],e[t+h//2],e[t+h])
            if t+h+12>=len(e):continue
            if abs(fit[t+h]-e[t+h+12])>13 or abs(fit[t]-e[corner])>56:continue
            if np.max(np.abs(np.diff(fit[ys])))>.63:continue
            # Trim only the span that could contain the loop and its contact stubs.
            zone=(y>=t-26)&(y<=t+h+106)
            # Search from inside the knit for the last non-fabric pixel.
            dx=x[None,:]-fit[:,None]
            if median>165:
                reject=(g<192)|((g>233)&(dx<8))
                limit=15
            elif np.median(np.ptp(raw[corner+40:corner+300,350:420],2))>29:
                reject=(np.ptp(raw,2)<26)|(g>197)
                limit=33
            else:
                reject=g>max(77,min(123,median+24))
                limit=12
            runs=cv.morphologyEx(reject.astype('uint8'),cv.MORPH_OPEN,np.ones((3,3),'uint8'))
            edge=np.where((runs>0)&(dx<limit)&(dx>-20),x,-1).max(1)
            edge=np.where(edge>0,edge+2.5,fit+1.)
            line=smooth(edge,4)
            line=np.maximum(line,smooth(cv.dilate(edge[:,None].astype('f'),np.ones((7,1),'uint8')).ravel(),2)-.8)
            sel=(y>=t)&(y<t+h+10)
            # Upper envelope bridges the narrow metal bar crossing a rear fold.
            weights=np.ones(sel.sum())
            for step in range(7):
                arcfit=np.polyval(np.polyfit(z[sel],line[sel],2,w=weights),z)
                weights=np.where(arcfit[sel]<line[sel],1.,.15)
            if np.max(abs(arcfit[sel]-fit[sel]))>45:arcfit=fit+np.clip(np.percentile((line-fit)[sel],96),1,34)
            line=np.maximum(arcfit+.7,smooth(line,6))
            line=smooth(line,5)
            if np.max(np.abs(np.diff(line[sel])))>.61 or np.min(np.diff(line[sel]))<-.03:
                offset=np.percentile((line-fit)[sel],96)
                line=fit+np.clip(offset,1,34)
            if line[t]-fit[t]>14:
                # A second layer can sit behind the front strap. Follow the front
                # strap to the lower contact instead of cutting across the tip.
                delta=np.clip(np.percentile((edge-fit)[t+h//2:t+h],98),0,34)
                line=fit+5+np.clip((y-t)/(.78*h),0,1)*delta
            blend=np.clip(np.minimum((y-t+26)/25,(t+h+106-y)/92),0,1)
            blend=blend**2*(3-2*blend)
            line=line*blend+np.minimum(line,e)*(1-blend)
            change=zone&(line>e+3)
            if change.sum()<6:continue
            if np.max((line-e)[zone])>125:continue
            return zone,protect900.guard(raw,line,e,t,h,metal)
    return None

def light_hits(img,box):
    """Low-contrast pearl heads. Require a bright glint AND a dark circular rim."""
    l,t,r,b=box
    s=img.width/4000
    y0=round(t+.29*(b-t))
    y1=round(t+.49*(b-t))
    hits=[]
    for left in (l,r-round(.23*(r-l))):
        roi=np.array(img.crop((left,y0,left+round(.23*(r-l)),y1)))
        g=cv.cvtColor(roi,cv.COLOR_RGBA2GRAY)
        if (g[roi[:,:,3]>230]>165).sum()<.18*g.size:continue
        circles=cv.HoughCircles(cv.GaussianBlur(g,(5,5),max(1,s)),cv.HOUGH_GRADIENT,1,23*s,
              param1=24,param2=17,minRadius=max(4,round(9*s)),maxRadius=round(16*s))
        if circles is None:continue
        for cx,cy,rad in circles[0,:80]:
            x,y=int(cx),int(cy)
            p=round(2.3*rad)
            if min(x,y,g.shape[1]-x-1,g.shape[0]-y-1)<p:continue
            patch=roi[y-p:y+p+1,x-p:x+p+1]
            if patch[:,:,3].min()<235:continue
            span=roi[y,:,3]>155
            dist=(x-span.argmax()) if left==l else (len(span)-1-span[::-1].argmax()-x)
            if dist<38*s or dist>240*s:continue
            if y+y0<t+.37*(b-t):continue
            v=g[y-p:y+p+1,x-p:x+p+1]
            d=np.hypot(*np.mgrid[-p:p+1,-p:p+1])/rad
            ring=v[d>1.4]
            level=np.median(ring)
            if not 166<level<244 or ring.std()>7:continue
            rim=v[(d>.78)&(d<1.2)]
            core=v[d<.60]
            if np.percentile(rim,15)>level-5 or float(core.max())<level+11:continue
            if np.percentile(core,80)<level+2 or np.ptp(patch[d<.7,:3].mean(0))>23:continue
            hits.append((x+left,y+y0,int(np.ceil(1.52*rad))))
    return hits

def erase_pair(img,hits):
    if len(hits)!=2:return False
    (x,y,r),(u,v,q)=hits
    if u-x<.37*img.width or abs(y-v)>.043*img.width or abs(r-q)>.25*max(r,q):return False
    edits=[]
    for x,y,r in hits:
        p=2*r
        rect=(x-p,y-p,x+p+1,y+p+1)
        target=np.array(img.crop(rect))
        if target[:,:,3].min()<245:return False
        d=np.hypot(*np.mgrid[-p:p+1,-p:p+1])
        best=8.
        chosen=None
        for dx,dy in [(0,-3),(0,3),(-3,0),(3,0),(-4,-2),(4,2)]:
            sample=np.asarray(img.crop((x-p+dx*r,y-p+dy*r,x+p+1+dx*r,y+p+1+dy*r)))
            if sample[:,:,3].min()<245:continue
            def contrast(p):
                g=p[:,:,:3].astype('f').mean(2)
                return np.mean(abs(np.diff(g,axis=1))[d[:,1:]<r])
            ref=target[:,:,:3].astype('f').mean(2)
            rim=np.mean(abs(np.diff(ref,axis=1))[(d[:,1:]>r*1.3)&(d[:,1:]<r*1.95)])
            if contrast(sample)<.85*rim:continue
            error=abs(sample[d>r,:3].astype('f')-target[d>r,:3]).mean()
            if error<best:
                chosen=sample
                best=error
        if chosen is None:return False
        mix=np.clip((r*1.16-d)/(.31*r),0,1)[:,:,None]
        target[:,:,:3]=np.rint(target[:,:,:3]*(1-mix)+chosen[:,:,:3]*mix)
        edits.append((Image.fromarray(target),rect))
    for patch,rect in edits:img.paste(patch,rect)
    return True

def badges(raw,alpha,t,b,right):
    # Inspect a strip outside the straight torso seam. Protect small raised
    # hardware only where the JPEG has a connected, high-contrast silhouette.
    w=raw.width
    s=w/4000
    start=round(t+.49*(b-t));stop=round(t+.87*(b-t))
    band=np.asarray(alpha.crop((0,start,w,stop)))[:,::-1 if right else 1]
    xs=(band>155).argmax(1)
    if xs.min()<90*s or xs.max()>.4*w:return
    seam=smooth(xs,round(36*s))
    outer=(seam-xs)
    peaks=(outer>=cv.dilate(outer[:,None],np.ones((max(3,round(85*s)),1),'uint8')).ravel())&(outer>3*s)
    for pos in np.flatnonzero(peaks)[:15]:
        x=int(round(seam[pos]+outer[pos]*.28));y=start+int(pos)
        if right:x=w-1-x
        p=round(56*s)
        rect=(x-p,y-p,x+p+1,y+p+1)
        rgb=np.array(raw.crop(rect))
        a=np.array(alpha.crop(rect))
        if right:rgb=rgb[:,::-1].copy();a=a[:,::-1].copy()
        g=cv.cvtColor(rgb,cv.COLOR_RGB2GRAY)
        bg=np.median(g[:,:max(2,p//6)],axis=1)
        if bg.min()<206:continue
        ext=(bg[:,None]-g>12)
        ext[:,p+1:]=False
        # Exclude the body itself if it reaches the outer half of this window.
        rim=ext.argmax(1)
        rim[~ext.any(1)]=p
        yy=np.arange(2*p+1)
        ok=abs(yy-p)>.53*p
        border=np.polyval(np.polyfit(yy[ok],rim[ok],1),yy)
        ext&=np.arange(2*p+1)<(border[:,None]-2*s)
        ext=cv.morphologyEx(ext.astype('uint8'),cv.MORPH_OPEN,np.ones((3,3),'uint8'))
        for (l,top,bw,bh,n),lab,i in component(ext,3):
            if not (7*s<bw<44*s and 10*s<bh<48*s and top<=p<=top+bh and l+bw>=border[p]-5*s and n>65*s*s):continue
            active=lab==i
            if g[active].std()<21 or g[active].min()>143:continue
            for row in np.flatnonzero(active.any(1)):
                xx=np.flatnonzero(active[row])
                active[row,xx[-1]:p+round(3*s)]=True
            cover=cv.GaussianBlur(active.astype('f'),(0,0),max(.55,.8*s))
            new=np.maximum(a,np.rint(255*cover).astype('uint8'))
            if (new.astype('i2')-a).sum()/255>8*s*s:
                yield rect,(new[:,::-1] if right else new),x,y
            break

def shoulders(img,raw,box):
    # Work in local coordinates and apply only an opacity ceiling back at native resolution.
    w=img.width
    s=w/4000
    top=box[1]+round(100*s)
    height=round(900*s)
    if top+height>img.height:return
    alpha=np.array(img.getchannel('A').crop((0,top,w,top+height)))
    for right in (False,True):
        band=alpha[:,::-1] if right else alpha
        area=band[round(60*s):round(410*s)]>145
        pos=area.argmax(1)
        pos=pos[pos>0]
        if not len(pos):continue
        x=int(pos.min())-round(240*s)
        width=round(480*s)
        if x<0 or x+width>w//2:continue
        if right:x=w-x-width
        rect=(x,top,x+width,top+height)
        photo=np.array(raw.crop(rect).resize((480,900)))
        cut=np.array(img.crop(rect).resize((480,900)))
        if right:photo=photo[:,::-1];cut=cut[:,::-1]
        result=loop(photo,cut)
        if result is None:continue
        zone,line=result
        cap=np.full((900,480),255,'uint8')
        cap[zone]=np.clip((np.arange(480)-line[zone,None]+.5)*160,0,255)
        if right:cap=cap[:,::-1]
        target=np.minimum(alpha[:,x:x+width],cv.resize(cap,(width,height)))
        changes=(alpha[:,x:x+width].astype('i2')-target)
        if not 42*s*s<changes.sum()/255<24000*s*s:continue
        yy,xx=np.where(changes>32)
        if not len(xx):continue
        yield rect,target,int(np.median(xx))+x,int(np.median(yy))+top

def run(im,src,pins=True):
    record=dict(issues=[],events=[],warnings=[],attempts=0,regions=[])
    box=im.getchannel('A').getbbox()
    if not box or im.width<1600 or box[2]-box[0]<im.width*.44 or box[3]-box[1]<im.height*.45:return im,record
    with Image.open(src) as f:raw=__import__('landscape912').upright(f).convert('RGB')
    if raw.size!=im.size:
        record['warnings'].append('원본 크기 불일치 · 민소매 재작업 보류')
        return im,record
    result=im.copy()
    if pins:
        hits=light_hits(im,box)
        if hits:
            record['regions']+=[['암홀',x,y] for x,y,_ in hits[:2]]
            record['issues'].append('밝은 원단 원형 핀 후보')
            if erase_pair(result,hits) and not light_hits(result,box):
                record['events'].append('양쪽 밝은 핀 보정 후 재검사 통과')
            else:
                result=im.copy()
                record['warnings'].append('밝은 원단 핀 후보 · 단독 또는 복원 불확실')
    protect900.neck(result,raw,box,record)
    masks=list(shoulders(im,raw,box))
    for rect,target,x,y in masks:
        record['issues'].append(f'어깨 고리 잔존 ({x}, {y})')
        record['regions'].append(['어깨 바깥',x,y])
        patch=result.crop(rect)
        pixels=np.array(patch)
        original=np.array(raw.crop(rect))
        bright=(np.ptp(original,2)<30)&(original.mean(2)>89)
        colored=(np.ptp(original,2)>30)&(original.mean(2)<200)
        if colored.mean()>.19:
            contact=bright&(target>20)&(cv.dilate((target<128).astype('uint8'),np.ones((5,95),'uint8'))>0)
            yy,xx=np.where(contact)

            if 0<len(xx)<5200:
                for offset in (54,78,-55):
                    v=np.clip(yy+round(offset*im.width/4000),0,len(target)-1)
                    u=np.clip(xx+round(offset*.14)*(1 if x<im.width/2 else -1),0,target.shape[1]-1)
                    use=colored[v,u]&contact[yy,xx]&(target[v,u]>200)
                    pixels[yy[use],xx[use],:3]=original[v[use],u[use]]
                    contact[yy[use],xx[use]]=False
                patch=Image.fromarray(pixels)
        patch.putalpha(Image.fromarray(target))
        result.paste(patch,rect)
    if masks:
        record['events'].append(f'어깨 옷걸이 {len(masks)}곳 정리')
        # Verify the fitted boundary against the original arc, not the new bbox.
        for rect,target,x,y in masks:
            checked=np.asarray(result.crop(rect).getchannel('A'))
            if np.any(checked>target):record['warnings'].append(f'어깨 재검사 실패 ({x}, {y})')
        if not record['warnings']:record['events'].append('어깨 마스크 적용 확인')
    a=result.getchannel('A')
    for right in (False,True):
        for rect,mask,x,y in badges(raw,a,box[1],box[3],right):
            # Restore the source hardware, never clone over it.
            patch=result.crop(rect)
            before=np.asarray(patch.getchannel('A'))
            change=mask>before
            if change.sum()>.00016*im.width**2:continue
            rgb=np.array(patch)
            rgb[change,:3]=np.array(raw.crop(rect))[change]
            rgb[:,:,3]=mask
            result.paste(Image.fromarray(rgb),rect)
            record['regions'].append(['옆선 부품',x,y])
            record['issues'].append(f'옆선 부품 잘림 후보 ({x}, {y})')
            record['events'].append(f'원본 옆선 부품 보존 ({x}, {y})')
            if np.any(np.array(result.crop(rect).getchannel('A'))<before):
                record['warnings'].append(f'옆선 재검사 필요 ({x}, {y})')
    record['attempts']=int(bool(record['events']))
    return result,record

def recheck(image,record):
    """Independent contour and texture scan after export; no second network call."""
    warnings=[]
    s=image.width/4000
    box=image.getchannel('A').getbbox()
    if not box:return ['의류 윤곽 없음']
    for name,x,y in record['regions']:
        if name=='어깨 바깥':
            p=round(210*s)
            a=np.asarray(image.getchannel('A').crop((x-p,y-2*p,x+p,y+2*p)))
            if x>image.width//2:a=a[:,::-1]
            edge=(a>145).argmax(1)
            active=(edge>4)&(edge<2*p-4)
            # Armhole boundary should run smoothly inward after the tip.
            tip=int(edge[active].min()) if active.any() else 0
            if not tip:
                warnings.append(f'어깨 경계 확인 ({x}, {y})')
                continue
            rows=np.flatnonzero(active&(edge==tip))
            d=np.diff(edge)
            valid=active[:-1]&active[1:]&(np.arange(len(d))>rows[0]+5*s)
            if np.any(abs(d[valid])>max(3,4*s)):
                warnings.append(f'어깨 돌출 재확인 ({x}, {y})')
        elif name=='옆선 부품':
            p=round(22*s)
            patch=image.crop((x-p,y-p,x+p,y+p))
            if patch.getchannel('A').getextrema()[1]<160:
                warnings.append(f'옆선 부품 재확인 ({x}, {y})')
    if any(n=='암홀' for n,x,y in record['regions']):
        warnings.extend(f'원형 핀 재확인 ({x}, {y})' for x,y,r in light_hits(image,box))
    return list(dict.fromkeys(warnings))


