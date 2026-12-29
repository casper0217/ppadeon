"""One source plus one to three renditions per example."""
from pathlib import Path
import re, json, os, hashlib
import cv2 as cv
import numpy as np
from PIL import Image,ImageOps
import personal67
from track65 import sha,dump,load,freeze

FORMATS={'.jpg','.jpeg','.png','.psd'}

def key(p):
    match=re.search(r'\d{6}x\d{6}_\d+',p.stem,re.I)
    if match:return match[0].lower()
    return re.sub(r'[_ -]*(원본|수정본?|편집본?|완성본?|original|edit(ed)?|final|cut)$','',p.stem.lower())

def groups(paths):
    buckets={}
    for p in map(Path,paths):
        if p.is_dir():
            for f in p.rglob('*'):
                if f.is_file() and f.suffix.lower() in FORMATS:
                    buckets.setdefault(key(f),[]).append(f)
        elif p.suffix.lower() in FORMATS:
            buckets.setdefault(key(p),[]).append(p)
    if len(buckets)>1 and sum(map(len,buckets.values()))<=4 and all(len(b)==1 for b in buckets.values()):
        return [sum(buckets.values(),[])]
    return list(buckets.values())

def source_score(p,known):
    if sha(p) in known:return 10
    if '원본' in p.parts or '원본' in p.stem or 'original' in p.stem.lower():return 8
    if re.search(r'(수정|편집|완성|cut|edit|final)',p.stem,re.I):return -2
    if p.suffix.lower()=='.psd':return -1
    with Image.open(p) as im:
        if 'A' in im.getbands():return 0
        return 5 if im.getexif().get(272) else 2

def render(p):
    with Image.open(p) as raw:
        if raw.width*raw.height>65000000:raise ValueError('해상도 제한')
        image=__import__('landscape912').upright(raw).convert('RGBA')
    if image.getchannel('A').getextrema()[0]<240:return image,True
    thumb=np.asarray(image.resize((600,900)))[:,:,:3].astype('float32')
    borders=np.concatenate([thumb[:5],thumb[-5:]])
    bg=np.median(borders,axis=(0,1))
    if np.percentile(np.abs(borders-bg),95)>8:raise ValueError('배경 불명확 · 투명 PNG 필요')
    diff=np.linalg.norm(thumb-bg,axis=2)
    mask=cv.morphologyEx((diff>18).astype('uint8'),cv.MORPH_CLOSE,np.ones((7,7),'uint8'))
    contours=cv.findContours(mask,cv.RETR_EXTERNAL,cv.CHAIN_APPROX_SIMPLE)[0]
    if not contours:raise ValueError('제품 영역 확인')
    mask.fill(0)
    cv.drawContours(mask,[max(contours,key=cv.contourArea)],-1,255,-1)
    image.putalpha(Image.fromarray(mask).resize(image.size,Image.Resampling.BILINEAR))
    return image,False

def align(base,target):
    def preview(im):
        pic=im.resize((480,720))
        canvas=Image.new('RGB',pic.size,'white')
        canvas.paste(pic,mask=pic.getchannel('A'))
        return np.array(canvas.convert('L'))
    a,b=preview(base),preview(target)
    def similarity(x,y):
        return cv.matchTemplate(x,y,cv.TM_CCOEFF_NORMED)[0,0]
    initial=similarity(a,b)
    if initial<.97:
        orb=cv.ORB_create(1600)
        p,d=orb.detectAndCompute(a,None)
        q,e=orb.detectAndCompute(b,None)
        if d is not None and e is not None and len(e)>2:
            matches=[x for x,y in cv.BFMatcher(cv.NORM_HAMMING).knnMatch(d,e,k=2) if x.distance<.72*y.distance]
            if len(matches)>=10:
                mat,inliers=cv.estimateAffinePartial2D(np.float32([q[x.trainIdx].pt for x in matches]),np.float32([p[x.queryIdx].pt for x in matches]))
                if mat is not None and inliers.sum()>=9 and .6<mat[0,0]<1.6 and abs(mat[1,0])<.25:
                    moved=cv.warpAffine(b,mat,(480,720),borderValue=255)
                    if similarity(a,moved)>max(.90,initial+.015):
                        scale=np.diag([base.width/480,base.height/720,1])
                        inv=np.diag([480/target.width,720/target.height,1])
                        transform=scale@np.vstack([mat,[0,0,1]])@inv
                        return Image.fromarray(cv.warpAffine(np.asarray(target),transform[:2],base.size))
    if initial<.88 or a.std()<4 or b.std()<4:raise ValueError('제품 일치 또는 정렬 확인 필요')
    return target.resize(base.size) if target.size!=base.size else target

def changes(base,edited,transparent):
    a=np.asarray(base.getchannel('A'))
    b=np.asarray(edited.getchannel('A'))
    delta=cv.absdiff(a,b)
    changed=delta>=3
    modes=[]
    if changed.sum()>=16:
        band=cv.morphologyEx(a,cv.MORPH_GRADIENT,np.ones((7,7),'uint8'))>=32
        if transparent and (changed & ~band).sum()<=.05*changed.sum():
            modes.append('경계')
        else:
            if np.count_nonzero(cv.subtract(b,a)>48)>a.size*.001:
                modes.append('소매·원단')
            if transparent and changed.mean()<.12:modes.append('형태')
    old=np.array(base.convert('L'))
    new=np.array(edited.convert('L'))
    removed=(cv.subtract(old,new)>65)&(a>200)&(b>200)
    if removed.sum()>8:
        import review66,recheck
        if review66.pinpoint(base)[0]:modes.append('옷핀')
        if removed[:len(a)//3].any() and recheck.wires(base):modes.append('옷걸이')
    return modes

def analyze(home,files,known):
    if not 2<=len(files)<=4:raise ValueError('원본과 편집본 1~3개를 한 세트로 등록하세요')
    scores=sorted([(source_score(p,known),p) for p in files],reverse=True)
    if scores[0][0]==scores[1][0]:raise ValueError('촬영 파일 이름 끝에 _원본 표시 필요')
    src=scores[0][1]
    digest=sha(src)
    folder=home/'sets'/digest
    previous=known.get(digest)
    if previous:
        from track65 import materialize
        previous=dict(previous)
        materialize(previous)
        with Image.open(previous['base']) as pic:base=pic.convert('RGBA')
        label=previous['name'].split(' / ')[0]
        group=previous.get('group') or Path(previous['output']).parents[2].name+'-'+label
    else:
        import lite
        kind=lite.analyze(src)
        if not kind:raise ValueError('제품 유형 확인 필요')
        label=lite.kinds[kind[0]]
        group=digest
        base,_=lite.extract(src)
    options=[]
    for _,p in scores[1:]:
        image,transparent=render(p)
        target=align(base,image)
        if np.mean(np.asarray(target.getchannel('A'))>128)<.025:raise ValueError('제품 영역 부족')
        options.append((transparent,p.suffix.lower()=='.png',p,target))
    transparent,_,selected,edited=max(options,key=lambda z:z[:2])
    for _,_,p,other in options:
        if p!=selected:
            diff=cv.absdiff(np.asarray(edited.getchannel('A').resize((240,360))),np.asarray(other.getchannel('A').resize((240,360))))
            if diff.mean()>12:raise ValueError('편집본 사이 윤곽 불일치')
    modes=changes(base,edited,transparent)
    if not modes:raise ValueError('학습 가능한 차이 부족 · 기준본 및 수정 범위 확인')
    from track65 import preserve_source
    origin=dict(original=str(src),sourceHash=digest)
    preserve_source(origin)
    stored=Path(origin['original'])
    def archive(image):
        temp=folder/'pending.png'
        image.save(temp,compress_level=1)
        h=sha(temp)
        dest=folder/(h+'.png')
        if dest.exists() and sha(dest)==h:temp.unlink()
        else:os.replace(temp,dest)
        return str(dest),h
    first,h1=archive(base)
    last,h2=archive(edited)
    return dict(name=label+' / '+src.name,group=group,original=str(stored),sourceHash=digest,
                base=first,baseHash=h1,edited=last,editedHash=h2,modes=modes,
                selected=selected.name,formats=[p.suffix for p in files])

def combined(home,approved):
    records=personal67.read(home/'sets.json',{})
    existing={(r['sourceHash'],r.get('mode','경계')) for r in approved}
    return approved+[dict(r,mode=mode) for r in records.values() for mode in r['modes']
                     if (r['sourceHash'],mode) not in existing]

def ingest(home,rows,paths):
    records=personal67.read(home/'sets.json',{})
    known={r['sourceHash']:r for r in rows.values() if r.get('deferred') or Path(r['base']).exists()}
    history=personal67.read(home/'recent.json',[])
    accepted=0
    for files in groups(paths):
        try:
            record=analyze(home,files,known)
            records[record['sourceHash']]=record
            accepted+=1
            history.insert(0,record['name']+' · 분석 완료 · '+', '.join(record['modes']))
        except Exception as exc:
            history.insert(0,files[0].name+' · 확인 필요 · '+str(exc)[:130])
    dump(home/'recent.json',history[:100])
    if accepted:
        dump(home/'sets.json',records)
        approved=combined(home,[r for r in rows.values() if r.get('approved')])
        personal67.train(home,approved)
        catalog=personal67.read(home/'catalog.json',{})
        for key,profile in catalog.items():
            if profile['passed'] and any(key==personal67.category(r['name'])+'/'+mode for r in records.values() for mode in r['modes']):
                personal67.manage(home,'enable',key)
    return summary(home)

def summary(home):
    records=personal67.read(home/'sets.json',{})
    recent=personal67.read(home/'recent.json',[])
    return '\n'.join([f'등록 {len(records)}세트',personal67.manage(home,'progress',''),'','최근 내역',*recent[:24]])
