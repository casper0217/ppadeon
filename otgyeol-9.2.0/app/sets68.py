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

def role(p,known):
    # Folder names can be inherited from a project root. Only trust the immediate parent.
    src=bool(re.search(r'원본|original|촬영본',p.stem,re.I) or re.fullmatch(r'(촬영[ _-]*)?(원본|originals?|촬영본)',p.parent.name,re.I))
    edit=bool(re.search(r'수정|편집|보정|완성|최종|누끼|cut|edit|final',p.stem,re.I) or re.fullmatch(r'수정본?|편집본?|보정본?|완성본?|최종본?|누끼|cut|edits?|final',p.parent.name,re.I))
    with Image.open(p) as im:
        if im.width*im.height>65000000 or min(im.size)<240:
            raise ValueError('해상도 범위 밖')
        alpha='A' in im.getbands() and im.getchannel('A').getextrema()[0]<240
        camera=bool(im.getexif().get(272))
    edit=edit or alpha or p.suffix.lower()=='.psd'
    if known and sha(p) in known:src=True
    if src and edit:return None
    if edit:return 'edit'
    if src or camera:return 'src'
    return None

def features(p):
    with Image.open(p) as im:
        im.draft('RGB',(640,640))
        im.thumbnail((1000,1000))
        pic=ImageOps.exif_transpose(im).convert('RGBA')
    rgb=Image.new('RGB',pic.size,'white')
    rgb.paste(pic,mask=pic.getchannel('A'))
    gray=np.array(rgb.convert('L'))
    h,w=gray.shape
    mask=np.zeros_like(gray)
    mask[h//10:h-h//10,w//7:w-w//7]=255
    points,desc=cv.SIFT_create(nfeatures=900,contrastThreshold=.012).detectAndCompute(gray,mask)
    if desc is None or len(points)<12:raise ValueError('비교할 세부 특징 부족')
    return np.float32([pt.pt for pt in points]),desc,np.float32([w,h])

def evidence(src,target):
    a,d,wh=src
    b,e,_=target
    pairs=cv.BFMatcher().knnMatch(e,d,k=2)
    good=[x for x,y in pairs if x.distance<.73*y.distance]
    if len(good)<6:return 0
    u=np.float32([a[x.trainIdx] for x in good])
    v=np.float32([b[x.queryIdx] for x in good])
    mat,mask=cv.estimateAffinePartial2D(u,v,ransacReprojThreshold=7)
    if mat is None or not .5<mat[0,0]<2 or abs(mat[1,0])>.25:return 0
    hits=u[mask.ravel()!=0]
    # Repeated keypoints at one button or neck label are not independent evidence.
    cells=np.unique(np.floor(hits/wh*40),axis=0)
    if len(hits)<len(good)*.45 or len(cells)<5:return 0
    span=np.ptp(hits,axis=0)/wh
    if span[0]<.15 or span[1]<.20:return 0
    return len(cells)

def groups(paths,known=None,skip=None):
    known=known or {}
    if skip is None:skip=lambda p,reason:None
    files=set()
    for p in map(Path,paths):
        for f in (p.rglob('*') if p.is_dir() else [p]):
            if f.suffix.lower() in FORMATS and f.is_file():files.add(f.resolve())
    sources={}
    edits=[]
    for p in sorted(files):
        try:
            kind=role(p,known)
            if kind=='src':sources[p]=features(p)
            elif kind=='edit':edits.append(p)
            else:skip(p,'원본과 편집본 구분 불명확')
        except Exception as exc:skip(p,str(exc))
    matches={}
    for p in edits:
        try:
            if not sources:raise ValueError('확실한 촬영 원본 없음')
            feat=features(p)
            ranks=sorted(((evidence(f,feat),s) for s,f in sources.items()),reverse=True)
            score,src=ranks[0]
            same=key(src)==key(p)
            if score<(10 if same else 18):raise ValueError('동일 컷 근거 부족')
            if len(ranks)>1 and ranks[1][0]*2>=score:raise ValueError('유사 원본 경합')
            if not same and (any(key(s)==key(p) for s in sources) or
                             all(re.search(r'\d{6}x\d{6}_\d+',x.stem,re.I) for x in (p,src))):
                raise ValueError('파일명과 이미지 일치 정보 충돌')
            matches.setdefault(src,[]).append(p)
        except Exception as exc:skip(p,str(exc))
    for src in sources:
        targets=matches.get(src,[])
        if not targets:
            skip(src,'연결된 편집본 없음')
        elif len(targets)>3 or len({t.suffix.lower() for t in targets})!=len(targets):
            for f in [src]+targets:skip(f,'한 원본에 편집본 후보 중복')
        else:yield [src]+targets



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
    # groups() has already identified and validated the source.
    src=files[0]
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
    for p in files[1:]:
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
    excluded=[]
    changed=set()
    def skip(p,reason):
        excluded.append(p.name+' · 학습 제외 · '+reason[:130])
    for files in groups(paths,known,skip):
        try:
            record=analyze(home,files,known)
            records[record['sourceHash']]=record
            changed.update(personal67.category(record['name'])+'/'+mode for mode in record['modes'])
            accepted+=1
            history.insert(0,record['name']+' · 분석 완료 · '+', '.join(record['modes']))
        except Exception as exc:
            for p in files:skip(p,str(exc))
    history=history[:accepted]+excluded+history[accepted:]
    dump(home/'last_skipped.json',excluded)
    dump(home/'recent.json',history[:100])
    if accepted:
        dump(home/'sets.json',records)
        approved=combined(home,[r for r in rows.values() if r.get('approved')])
        personal67.train(home,approved)
        catalog=personal67.read(home/'catalog.json',{})
        for key,profile in catalog.items():
            if profile['passed'] and key in changed:
                personal67.manage(home,'enable',key)
    return f'이번 등록 {accepted}세트 · 학습 제외 {len(excluded)}개 파일\n'+summary(home)

def summary(home):
    records=personal67.read(home/'sets.json',{})
    recent=personal67.read(home/'recent.json',[])
    return '\n'.join([f'등록 {len(records)}세트',personal67.manage(home,'progress',''),'','최근 내역',*recent[:24]])
