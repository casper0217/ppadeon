"""Independent camera comparison and reversible local corrections."""
from pathlib import Path
import json
import cv2 as cv
import numpy as np
from PIL import Image, ImageOps, ImageDraw
import light_sleeves
import control6

SIZE = (480, 720)

def reference(photo):
    rgb = np.asarray(photo.resize(SIZE))
    lab = cv.cvtColor(rgb, cv.COLOR_RGB2LAB).astype('float32')
    backdrop = np.median(lab[32:80, 80:400], axis=(0,1))
    delta = lab - backdrop
    mask = ((delta[:,:,0] < -37) | (np.linalg.norm(delta[:,:,1:],axis=2)>11))
    mask[:, :28] = False
    mask[:, -28:] = False
    mask[:75] = False
    mask[-35:] = False
    mask = cv.morphologyEx(mask.astype('uint8'), cv.MORPH_OPEN, np.ones((5,5),'uint8'))
    count, labels, stats, _ = cv.connectedComponentsWithStats(mask)
    if count < 2:
        return None
    idx = 1 + stats[1:,4].argmax()
    x,y,w,h,area = stats[idx]
    if not (30000 < area < 230000 and x < 220 < x+w and h>210):
        return None
    return labels == idx

def score(image, ref):
    alpha = np.asarray(image.getchannel('A').resize(SIZE))
    inner = cv.erode(ref.astype('uint8'),np.ones((15,15),'uint8'))>0
    outer = cv.dilate(ref.astype('uint8'),np.ones((31,31),'uint8'))==0
    missing = inner & (alpha<125)
    excess = outer & (alpha>165)
    return int(missing.sum()), int(excess.sum()), missing

def defects(image, ref, top):
    if ref is None:
        return []
    loss, extra, missing = score(image, ref)
    warnings = []
    x,y,w,h = cv.boundingRect(ref.astype('uint8'))
    labels = ['깃·어깨' if top else '허리선','왼쪽 소매' if top else '왼쪽 옆선',
              '오른쪽 소매' if top else '오른쪽 옆선','밑단·기장','원단 내부']
    regions = [(0,0,1,.18),(0,.18,.28,.83),(.72,.18,1,.83),(0,.83,1,1),(.28,.18,.72,.83)]
    for name,(l,t,r,b) in zip(labels,regions):
        region = missing[y+int(h*t):y+int(h*b),x+int(w*l):x+int(w*r)]
        if region.sum()>max(320,ref.sum()*.009):
            warnings.append(name+' 손실 의심')
    if extra > .09*ref.sum():
        warnings.append('배경 잔존 또는 변형 의심')
    return warnings

def fabric_gaps(photo, image, ref):
    """Recover only enclosed holes with matching dark fabric on every side."""
    if ref is None or image.size != photo.size:
        return image, []
    gray = np.array(photo.convert('L').resize(SIZE))
    alpha = np.array(image.getchannel('A').resize(SIZE))
    core = cv.erode(ref.astype('uint8'),np.ones((15,15),'uint8'))
    _,labels,stats,_ = cv.connectedComponentsWithStats((alpha<100).astype('uint8'))
    patches = []
    for idx,(x,y,w,h,n) in enumerate(stats[1:],1):
        if not (25<n<1500 and x>8 and y>8 and x+w<472 and y+h<712):
            continue
        box = np.s_[y-6:y+h+6,x-6:x+w+6]
        inside = labels[box]==idx
        ring = (cv.dilate(inside.astype('uint8'),np.ones((9,9),'uint8'))>0)&~inside
        sample = gray[box]
        if not core[box][inside].all() or alpha[box][ring].min()<175:
            continue
        if sample[inside].max()>100 or abs(sample[inside].mean()-sample[ring].mean())>9:
            continue
        if abs(sample[inside].std()-sample[ring].std())>6:
            continue
        patches.append(idx)
    if not patches:
        return image, []
    region = (np.isin(labels,patches)*255).astype('uint8')
    mask = Image.fromarray(region).resize(image.size,Image.Resampling.BILINEAR)
    fixed = image.copy()
    fixed.paste(photo.convert('RGBA'),mask=mask)
    return fixed, patches

def pinpoint(image):
    w,h = image.size
    if w < 800:
        return [],[]
    left, upper = int(w*.32), int(h*.24)
    roi = np.array(image.crop((left,upper,int(w*.68),int(h*.88))))
    gray = cv.cvtColor(roi,cv.COLOR_RGBA2GRAY)
    binary = ((gray>95)&(roi[:,:,3]>210)).astype('uint8')
    _,_,stats,_ = cv.connectedComponentsWithStats(binary)
    points = []
    radius = max(8,round(w*.009))
    for x,y,b,d,area in stats[1:]:
        if not (.0019*w <= max(b,d) <= .0055*w and min(b,d) >= .60*max(b,d) and area>.44*b*d):
            continue
        u,v = int(x+b//2),int(y+d//2)
        if min(u,v,gray.shape[1]-u,gray.shape[0]-v)<=radius:
            continue
        patch = gray[v-radius:v+radius,u-radius:u+radius]
        if patch.max()<190 or np.percentile(patch,90)>65 or patch.mean()>48:
            continue
        if roi[v-radius:v+radius,u-radius:u+radius,3].min()<215:
            continue
        points.append((u+left,v+upper,int(max(b,d))))
    pairs = [(a,b) for a in points for b in points if .065*w<b[0]-a[0]<.18*w
             and abs(a[1]-b[1])<.009*h and abs(a[0]+b[0]-w)<.10*w and abs(a[2]-b[2])<=2]
    if len(points)==4 and len(pairs)==2 and len(set(sum(pairs,())))==4:
        a,b = pairs
        if abs(a[0][1]-b[0][1])>.12*h and all(abs(i[0]-j[0])<.025*w for i,j in zip(a,b)):
            return points,points
    return points,[]

def remove_pins(image,points):
    result = image.copy()
    for x,y,d in points:
        r = d*2
        box = (x-r,y-r,x+r,y+r)
        patch = np.array(image.crop(box))
        mask = np.zeros(patch.shape[:2],'uint8')
        cv.circle(mask,(r,r),round(d*.82),255,-1)
        patch[:,:,:3] = cv.inpaint(patch[:,:,:3],mask,3,cv.INPAINT_TELEA)
        result.paste(Image.fromarray(patch),box)
    return result

def openings(photo,image,ref,kind):
    # Restrict proposals to narrow background channels open below the garment.
    if ref is None or kind not in ('상의','하의'):return None
    rgb=np.asarray(photo.resize(SIZE),dtype='f')
    bg=np.median(rgb[32:80,80:400],axis=(0,1))
    if bg.min()<155 or np.median(abs(rgb[32:80,80:400]-bg))>6:return None
    x,y,w,h=cv.boundingRect(ref.astype('uint8'))
    if w<80:return None
    yy,xx=np.indices(ref.shape)
    u=(xx-x)/w; v=(yy-y)/h
    zone=(abs(u-.5)<.135)&(v>.38) if kind=='하의' else (abs(u-.5)>.21)&(v>.24)
    dark=ref & (rgb.mean(2)<bg.mean()-45)
    side=cv.dilate(dark.astype('uint8'),np.ones((1,max(9,int(w*.22))),'uint8'))
    left=np.maximum.accumulate(dark,axis=1)
    right=np.maximum.accumulate(dark[:,::-1],axis=1)[:,::-1]
    clear=(~ref)&(np.max(abs(rgb-bg),axis=2)<9)
    n,labels=cv.connectedComponents(clear.astype('uint8'))
    open_bg=(labels==labels[-1,0])&clear
    area=zone & (v<.97)&left&right&open_bg&(side>0)
    core=cv.erode(area.astype('uint8'),np.ones((3,3),'uint8'))>0
    alpha=np.asarray(image.getchannel('A').resize(SIZE))
    target=core&(alpha>200)
    if not 65<=target.sum()<=ref.sum()*.025:return None
    return target

def process(root, src, image, item, pins, retry):
    with Image.open(src) as raw:
        photo = __import__('landscape912').upright(raw).convert('RGB')
    top = item['row'][0].endswith('상의')
    ref = reference(photo)
    if top:
        pale = light_sleeves.reference(src)
        if pale is not None:
            ref = cv.resize(pale,SIZE)>127
    initial = image
    problems = defects(image,ref,top)
    events = []
    attempts = 0
    if top:
        image, message = light_sleeves.check(src,image,repair=True)
        if message:
            problems.append(message.split(" →")[0])
            events.append(message)
            attempts += 1
    if problems and image is initial and ref is not None and retry:
        old_loss,old_extra,_ = score(image,ref)
        try:
            candidate = retry()
        except Exception as exc:
            candidate = image
            events.append('재분리 보류 · '+str(exc)[:80])
        loss,extra,_ = score(candidate,ref)
        attempts += 1
        if loss<=old_loss and extra<=old_extra and loss+extra < .8*(old_loss+old_extra):
            image = candidate
            events.append('형태 보정 취소 · 원본 재분리 채택')
        else:
            events.append('재분리 개선 부족 · 최초 유지')
            if candidate is not image:
                folder = control6.folder(root,src)
                folder.mkdir(exist_ok=True,parents=True)
                candidate.save(folder/'candidate_재분리.png',compress_level=1)
    if attempts<2 and ref is not None:
        candidate, gaps = fabric_gaps(photo,image,ref)
        if gaps:
            attempts += 1
            problems.append('어두운 원단 내부 손실 의심')
            if score(candidate,ref)[0]<score(image,ref)[0]:
                image = candidate
                events.append('어두운 원단 내부 복원부 확인')
    kind=item['row'][0].split('_')[-1]
    target=openings(photo,image,ref,kind)
    gap_warning=[]
    if target is not None:
        reason=('다리 사이' if kind=='하의' else '겨드랑이')+' 배경 잔여 의심'
        problems.append(reason)
        gap_warning=[reason]
        if attempts<2:
            attempts+=1
            mask=Image.fromarray(target.astype('uint8')*255).resize(image.size,Image.Resampling.BILINEAR)
            candidate=image.copy()
            candidate.paste((0,0,0,0),mask=mask)
            old=score(image,ref); new=score(candidate,ref)
            if new[0]<=old[0] and new[1]<old[1] and openings(photo,candidate,ref,kind) is None:
                image=candidate
                events.append(reason+' · 배경 감소, 원단 확인')
                gap_warning=[reason+' · 보정 후 확인']
    points,confirmed = pinpoint(image)
    corrected = False
    if pins and confirmed and attempts<2 and '긴옷' in item['row'][0]:
        candidate = remove_pins(image,confirmed)
        attempts += 1
        if not pinpoint(candidate)[0]:
            image = candidate
            corrected = True
            problems.append('중앙 핀 후보 4곳')
            events.append('중앙 핀 후보 4곳 보정 · 장식 확인')
    warnings = defects(image,ref,top)+gap_warning
    if corrected:
        warnings.append('중앙 핀 보정 4곳 · 복원부 확인')
    elif len(points)>12:
        warnings.append('반복 장식·핀 후보 수동 확인')
    elif points:
        warnings.extend(f'핀 후보 ({x}, {y})' for x,y,d in points)
    if '어두운 원단 내부 복원부 확인' in events:
        warnings.append('어두운 원단 내부 복원부 확인')
    if ref is None and not events:
        warnings.append('원본 윤곽 추정 불확실 · 직접 대조')
    directory = control6.folder(root,src)
    directory.mkdir(exist_ok=True,parents=True)
    if initial is not image:
        initial.save(directory/'최초.png',compress_level=1)
    if points or warnings:
        preview = image.resize((800,round(image.height*800/image.width)))
        draw = ImageDraw.Draw(preview)
        scale = 800/image.width
        for x,y,d in points[:30]:
            draw.ellipse((x*scale-13,y*scale-13,x*scale+13,y*scale+13),outline='red',width=3)
        if ref is not None:
            missing = score(image,ref)[2]
            for c in cv.findContours(missing.astype('uint8'),cv.RETR_EXTERNAL,cv.CHAIN_APPROX_SIMPLE)[0]:
                if cv.contourArea(c)>250:
                    x,y,w,h = cv.boundingRect(c)
                    draw.rectangle((x*800/480,y*preview.height/720,(x+w)*800/480,(y+h)*preview.height/720),outline='orange',width=3)
        preview.save(directory/'위치.png')
    item['review66'] = dict(events=events, warnings=warnings, attempts=attempts,
                            changed=image is not initial, initial_issues=problems)
    return image,' · '.join(events)

def history(root,items):
    import csv
    from collections import Counter
    totals = Counter()
    with (root/'오류이력.csv').open('w',encoding='utf-8-sig',newline='') as f:
        writer = csv.writer(f)
        writer.writerow(['제품','파일','최초 진단','시도','처리','최종 확인 사항'])
        for item in items:
            data = item.get('review66',{})
            issues = item.get('issues',[])
            if not data and not issues and not item.get('error'):
                continue
            totals.update(set(x.split(' (')[0] for x in issues))
            writer.writerow([*item['row'][:2], ' / '.join(data.get('initial_issues',[])),data.get('attempts',0),
                             ' / '.join(data.get('events',[])), ' / '.join(issues+[item.get('error','')])])
    (root/'반복오류.json').write_text(json.dumps(totals.most_common(),ensure_ascii=False,indent=2),encoding='utf8')
