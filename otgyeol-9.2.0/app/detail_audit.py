"""Local comparison against the actual guide used for segmentation."""
import re
from pathlib import Path
import cv2 as cv
import numpy as np
from PIL import Image

def label(raw,rgba,x,y,s):
    # Track a curved label edge between two intact points on the sleeve.
    h,w=rgba.shape[:2]
    flip=x<w//2
    if flip:raw=raw[:,::-1];rgba=rgba[:,::-1];x=w-1-x
    l,r=max(0,x-round(170*s)),min(w,x+round(130*s))
    t,b=y-round(205*s),y+round(205*s)
    if t<0 or b>h or r-l<180*s:return
    src=np.float32(raw[t:b,l:r])
    mask=rgba[t:b,l:r,3]
    H,W=mask.shape
    edge=W-1-(mask[:,::-1]>130).argmax(1)
    if (mask.max(1)<180).any() or abs(np.median(edge)+l-x)>70*s:return
    smooth=cv.GaussianBlur(src,(3,5),1)
    g=np.linalg.norm(smooth[:,3:]-smooth[:,:-3],axis=2)
    g=np.pad(g,((0,0),(1,2)))
    rows=np.arange(H)
    base=np.interp(rows,[18,H-19],[np.median(edge[:37]),np.median(edge[-37:])])
    if abs(base[-1]-base[0])>180*s:return
    # Compare a family of smooth arcs, including a slight asymmetric bend.
    u=rows/(H-1)
    arc=4*u*(1-u)
    gray=src.mean(2)
    textile=((np.ptp(src,axis=2)<23)&(gray>135)&(gray<206)).astype('float32')
    density=cv.blur(textile,(11,13))
    scores=[]
    for height in np.arange(-6,54,1.5):
        for tilt in range(-22,23,4):
            curve=base+(height+tilt*(2*u-1))*arc*s
            idx=np.int32(np.rint(curve)).clip(1,W-2)
            inside=density[rows,(idx-7).clip(0,W-1)]
            outside=density[rows,(idx+7).clip(0,W-1)]
            score=(np.minimum(1,g[rows,idx]/55)*.6+.7*inside-.34*outside)*np.minimum(1,inside*2)
            score[edge>idx+5*s]=0
            scores.append((score.mean(),curve))
    score,curve=max(scores,key=lambda p:p[0])
    if score<.34:return
    for radius in [6,4,3]:
        idx=np.int32(np.rint(curve)).clip(radius,W-radius-1)
        offsets=np.arange(-radius,radius+1)
        strength=g[rows[:,None],idx[:,None]+offsets]
        delta=offsets[np.argmax(strength*np.exp(-offsets**2/(radius**2)),axis=1)]
        pos=idx+delta
        good=(density[rows,(pos-7).clip(0,W-1)]>.42)&(g[rows,pos]>13)&(pos>edge-6*s)
        if good.sum()<.31*H:break
        curve=np.polyval(np.polyfit(u[good],pos[good],4),u)
    line=np.minimum(curve+.15,edge+42*s)
    xx=np.arange(W)[None,:]
    missing=(xx>edge[:,None])&(xx<line[:,None])&(mask<120)
    if missing.sum()<170*s*s:return
    strip=src[missing]
    if np.mean(np.ptp(strip,axis=1)<32)<.65 or np.median(strip)<128:return
    if np.mean(np.max(strip,axis=1)<105)>.22:return
    # Accept only a light woven strip with visible ink next to retained material.
    block=(xx>line[:,None]-38*s)&(xx<line[:,None]-2*s)&(np.abs(u[:,None]-.5)<.27)
    if np.mean(np.ptp(src[block],axis=1)<35)<.62 or np.std(src[block])<14:return
    a=np.clip((line[:,None]-xx+.5)*255,0,255).astype('uint8')
    support=density[rows,np.int32(line-10*s).clip(0,W-1)]
    selected=rows[support>.50]
    if len(selected)<H*.33:return
    first,last=selected[0],selected[-1]
    # Blend into the existing sleeve at both ends rather than a horizontal step.
    if last+round(12*s)<H and abs(edge[last+round(12*s)]-line[last])<10*s:
        end=last+round(12*s)
        line[last:end+1]=np.linspace(line[last],edge[end],end-last+1)
        last=end
    limit=np.minimum((rows-first+1)/max(1,7*s),(last-rows+1)/max(1,3*s)).clip(0,1)
    boundary=edge+(line-edge)*limit
    a=np.uint8(np.clip((boundary[:,None]-xx+.5)*255,0,255))
    active=(a>0)&(xx>=edge[:,None]-64*s)&(u[:,None]>.03)&(u[:,None]<.995)&(rows[:,None]>=first)&(rows[:,None]<=last)
    a=np.maximum(mask,a)
    if not active.any():return
    roi=rgba[t:b,l:r]
    roi[active,:3]=src[active]
    roi[active,3]=a[active]
    ys,xs=np.where(active)
    if flip:xs=w-1-l-xs
    else:xs=xs+l
    return [int(xs.min()),int(ys.min()+t),int(xs.max()+1),int(ys.max()+t+1)]

def side_loss(src,a,runs_out=None):
    # Look for continued fabric outside the mask on each side. A parallel
    # stand separated from the garment by a bright gap is not fabric.
    h,w=a.shape
    findings=[]
    for right in (False,True):
        p=slice(int(h*.32),int(h*.78))
        width=int(w*.21)
        m=(a[p,::-1] if right else a[p])[:,:width]
        rgb=(src[p,::-1] if right else src[p])[:,:width]
        edge=(m>140).argmax(1)
        rows=np.where((edge>24)&(edge<width-32))[0]
        if len(rows)<10:continue
        x=edge[rows]
        delta=np.arange(-22,24)
        patch=np.float32(rgb[rows[:,None],x[:,None]+delta])
        inner=np.median(patch[:,32:43],axis=1)
        dist=np.linalg.norm(patch[:,:22]-inner[:,None],axis=2)
        match=(dist<38)&(patch[:,:22].mean(2)<190)
        run=np.cumprod(match[:,::-1],axis=1).sum(1)
        if np.count_nonzero(run>=15)>14:
            runs=np.split(rows[run>=15],np.where(np.diff(rows[run>=15])>2)[0]+1)
            if runs_out is not None:runs_out.extend((right,z+p.start) for z in runs if len(z)>=12)
            streak=max(runs,key=len)
            if len(streak)>=12:
                y=int(np.median(streak));pos=int(edge[y])
                findings.append([w-1-pos if right else pos,y+p.start])
    return findings

def neckline(raw,img,alpha,kind):
    h,w=alpha.shape
    left=int(w*.34);right=w-left
    m=alpha[:h//2,left:right]>150
    if not m.any(0).all():return {}
    y=m.argmax(0)
    if y.min()<.03*h or y.max()>.39*h:return {}
    # Check the same high-gradient runs as quality841, including vertical ones.
    top=max(0,int(np.median(y)-h*.045));end=int(np.median(y)+h*.09)
    roi=np.s_[top:end,left:right]
    g=cv.cvtColor(img[roi],cv.COLOR_RGBA2GRAY)
    orig=cv.cvtColor(raw[roi],cv.COLOR_RGB2GRAY)
    fg=alpha[roi]>180
    matched=[]
    for axis in [0,1]:
        v=g if axis==0 else g.T
        m=fg if axis==0 else fg.T
        before=orig if axis==0 else orig.T
        diff=np.diff(v.astype('int16'),axis=0)
        valid=(np.abs(diff)>12)&m[1:]&m[:-1]
        kernel=np.ones((1,max(8,int(w*(.048 if axis==0 else .019)))),np.uint8)
        lines=cv.morphologyEx(valid.astype('uint8'),cv.MORPH_OPEN,kernel)>0
        if lines.any():
            matched.append(float(np.mean(np.abs(diff[lines]-np.diff(before.astype('int16'),axis=0)[lines])<5)))
    result={'same_line':bool(matched and min(matched)>.96)}
    # A hook occupies a narrow central run above a continuous collar.
    mid=len(y)//2;band=int(.034*w)
    center=y[mid-band:mid+band]
    flanks=np.r_[y[mid-2*band:mid-band],y[mid+band:mid+2*band]]
    result['collar']=bool(center.min()>=np.median(flanks)-.006*h and np.max(abs(np.diff(center)))<.005*h
                          and np.percentile(center,95)-np.min(center)<.008*h)
    if kind=='bottom':
        central=y[int(.14*len(y)):int(.86*len(y))]
        result['waist']=bool(np.max(abs(np.diff(central)))<.004*w and np.ptp(central)<.012*h)
    return result

def internal(src,alpha):
    # Small, fully enclosed opaque features only. Do not fill openings near
    # hardware, light background, necklines or mesh.
    h,w=alpha.shape
    l,t,r,d=int(.2*w),int(.28*h),int(.8*w),int(.72*h)
    roi=alpha[t:d,l:r]
    n,labels,stats,_=cv.connectedComponentsWithStats(np.uint8(roi<70))
    found=[]
    for k,(x,y,b,c,count) in enumerate(stats[1:],1):
        if not (min(b,c)>=6 and max(b,c)<w*.05 and count>=64 and x>15 and y>15 and x+b<r-l-15 and y+c<d-t-15):continue
        section=np.s_[y-12:y+c+12,x-12:x+b+12]
        hole=labels[section]==k
        ring=(cv.dilate(hole.astype('uint8'),np.ones((13,13),np.uint8))>0)&~hole
        if (roi[section][ring]>190).mean()<.92:continue
        colors=src[t:d,l:r][section]
        fill=colors[hole]
        if np.percentile(fill.mean(1),90)>182 or np.ptp(fill,axis=1).mean()<22:continue
        if np.linalg.norm(np.median(colors[ring],axis=0)-np.median(fill,axis=0))>35:continue
        if np.std(fill.mean(1))<9:continue
        found.append((x+l,y+t,b,c,labels[y:y+c,x:x+b]==k))
    return found

def process(im,source,item,log):
    if not item.get('pre_symmetry') or item['row'][2] not in ('정면','후면') or im.width<1500:return im
    try:
        with Image.open(source) as photo:
            if photo.size!=im.size:return im
            raw=np.asarray(photo.convert('RGB'))
        w,h=im.size
        rgba=np.array(im)
        if rgba.shape!=(h,w,4):return im
        opaque=rgba[::13,::13,3]>235
        if opaque.sum()<1500:return im
        delta=np.abs(raw[::13,::13][opaque].astype('int16')-rgba[::13,::13,:3][opaque]).max(1)
        if (delta<6).mean()<.94:return im
        rec={'edits':[],'warnings':[]}
        kind=item.get('garment',{}).get('kind')
        note=item.get('note','')
        for x,y in re.findall(r'소매 장식 의심 \((\d+),\s*(\d+)\)',note):
            box=label(raw,rgba,int(x),int(y),w/3333)
            if box:rec['edits'].append(dict(kind='라벨',box=box,description='소매 라벨의 인쇄 부분과 곡선을 같은 쪽 원본에서 복원했습니다.',point=[int(x),int(y)]))
        alpha=rgba[:,:,3]
        holes=internal(raw,alpha) if kind in ('top','long','vest') else []
        if 0<len(holes)<=2:
            for x,y,b,c,part in holes:
                area=rgba[y:y+c,x:x+b]
                area[part,:3]=raw[y:y+c,x:x+b][part]
                area[part,3]=255
                rec['edits'].append(dict(kind='내부',box=list(map(int,[x,y,x+b,y+c])),description='주변과 색·질감이 이어지는 내부 누락 부분을 원본으로 복원했습니다. 단추와 장식을 확인하세요.'))
        elif holes:rec['warnings'].append('반복 투명 영역 · 망사 및 장식 확인')
        rec['warnings'].extend(hardware(raw,rgba))
        rec.update(neckline(raw,rgba,alpha,kind))
        rec['side']=side_loss(raw,alpha)
        import regional_review
        try:rec['regional']=regional_review.measure(raw,rgba,item)
        except Exception as exc:
            log('부분 대조 보류 · 기존 경고 유지 · '+str(exc)[:90])
        if rec.get('side') and kind in ('top','long','vest'):
            try:
                import boundary11
                rec['boundary11']=boundary11.measure(raw,alpha,item,rec)
            except Exception as exc:
                log('소매·밑단 추가 대조 보류 · 기존 경고 유지 · '+str(exc)[:90])
        rec['verified']=True
        item['aligned_check']=rec
        if rec['edits']:
            result=Image.fromarray(rgba);result.info.update(im.info)
            for entry in rec['edits']:log(entry['description'])
            return result
    except Exception as exc:
        item.pop('aligned_check',None)
        log('원본 위치 대조 보류 · 기존 검수 유지 · '+str(exc)[:90])
    return im

def hardware(src,rgba):
    # Look for compact original structures erased INSIDE the retained piece.
    # Source and result have already been registered. Ignore neck and hem.
    h,w=src.shape[:2]
    scale=max(1,w//1300)
    top=int(.25*h)
    rgb=src[top:int(.8*h):scale,::scale]
    out=rgba[top:int(.8*h):scale,::scale]
    a=out[:,:,3]
    g=cv.cvtColor(rgb,cv.COLOR_RGB2GRAY)
    final=cv.cvtColor(out,cv.COLOR_RGBA2GRAY)
    diff=cv.absdiff(g,final)
    support=cv.erode(np.uint8(a>200),np.ones((9,9),np.uint8))
    lost=(diff>24)&(support>0)
    change=cv.morphologyEx(np.uint8(lost),cv.MORPH_CLOSE,np.ones((5,5),np.uint8))
    marks=[]
    for x,y,b,c,n in cv.connectedComponentsWithStats(change)[2][1:]:
        if n<65 or min(b,c)<5 or max(b,c)<14 or max(b,c)>w*.22/scale:continue
        old=g[y:y+c,x:x+b];new=final[y:y+c,x:x+b]
        edges=np.count_nonzero(cv.Canny(old,45,95))
        if edges<20 or np.count_nonzero(cv.Canny(new,45,95))>edges*.52:continue
        reason='끈·벨트' if max(b,c)>3*min(b,c) else '단추·스냅·버클·장식'
        marks.append(f'{reason} 무늬 손실 후보 ({(x+b//2)*scale}, {top+(y+c//2)*scale})')
    return marks[:8]

def bind(item):
    rec=item.get('aligned_check')
    if not rec:return
    outputs=item.get('outputs',{})
    meta=outputs.get('png') or outputs.get('preview') or outputs.get('jpg',{})
    if meta.get('state')=='성공' and not item.get('inspection_error'):
        rec['sha256']=meta.get('sha256')

def reconcile(item):
    rec=item.get('aligned_check') or {}
    out=item.get('outputs',{})
    meta=out.get('png') or out.get('preview') or out.get('jpg',{})
    old=item.get('issues',[])
    if (not rec.get('verified') or not rec.get('sha256') or rec['sha256']!=meta.get('sha256')
        or item.get('inspection_error') or item.get('manual_change') or item.get('edit_failed')
        or any('검사 실패' in m or '검사 오류' in m for m in old)):return
    import regional_review
    keep=[];advice=[]
    kind=item.get('garment',{}).get('kind')
    checks=item['checks']
    tags=[f"소매 장식 의심 ({e['point'][0]}, {e['point'][1]})" for e in rec['edits'] if e.get('point')]
    for msg in old:
        import boundary11
        explanation=boundary11.reason(msg,rec,item)
        if explanation:
            advice.append(explanation)
        elif msg in tags:
            advice.append('라벨 복원 후 글자와 외곽선 확인')
        elif msg in ('허리선 직선 합성 경계 의심','목선 직선 합성 경계 의심') and rec.get('same_line'):
            advice.append('원본에서도 같은 직선이 확인됐습니다.')
        elif msg=='허리선 단차 확인' and kind=='bottom' and rec.get('waist'):
            advice.append('허리 중앙은 연속적입니다. 양쪽 끝 마감을 확인하세요.')
        elif msg=='고리 잔존 의심' and rec.get('collar') and '목 위 고리 제거' in item.get('hanger920',{}).get('events',[]):
            advice.append('고리 제거 후 목 중앙에 솟은 철사 형태가 없습니다. 깃을 확인하세요.')
        elif msg=='원단 손실 의심' and kind in ('top','long','vest') and not rec.get('side') and checks.get('원본 대조')=='통과' and re.search(r'원단 손실 의심 \d+px',item.get('note','')):
            advice.append('원본 소매와 대조했을 때 바깥으로 이어지는 뚜렷한 원단 손실은 없었습니다. 잔털과 얇은 가장자리를 확인하세요.')
        elif regional_review.separated(msg,rec,item):
            advice.append(msg.split(' 손실')[0]+' · 대칭 보정 후 원본에서 의심 영역과 옷 사이에 배경이 이어져 촬영대 쪽 경고를 제외했습니다.')
        else:keep.append(msg)
    if rec['edits']:advice.append('부자재 복원 영역을 확대해 마감을 확인하세요.')
    if '원단 손실 의심' in keep:
        keep.extend(f'소매 경계 대조 ({x}, {y})' for x,y in rec.get('side',[]))
    rec['advice']=list(dict.fromkeys(advice))
    rec['original']=old
    item['issues']=list(dict.fromkeys(keep+rec['warnings']))

