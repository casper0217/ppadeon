"""Per-category verified editing profiles and immutable run snapshots."""
from pathlib import Path
import json, hashlib, unicodedata, uuid
import numpy as np
import cv2 as cv
from PIL import Image, ImageOps
import experiment65, trial66, review66, recheck

MODES = ('경계','소매·원단','옷핀','옷걸이','형태')
from store910 import LEARNING as HOME

def category(name):
    return name.split(' / ')[0].split('_')[-1]

def read(p, default=None):
    return json.loads(p.read_text(encoding='utf8')) if p.exists() else default

def bucket(group):
    label = ''.join(unicodedata.normalize('NFKC',group).casefold().split())
    if not label:
        raise ValueError('제품 그룹 확인')
    return int(hashlib.sha256(experiment65.SEED+label.encode()).hexdigest(),16)%5

def transform(im, source, mode, strength):
    alpha = np.array(im.getchannel('A'))
    if mode=='형태' and isinstance(strength,str):
        import shape64
        w,h=im.size
        side = (0,w//2) if strength.endswith('왼쪽') else (w//2+1,w)
        start,end=side
        regions=[('shoulder',start,0,end,int(h*.40)),
                 ('symmetry',start,int(h*.32),end,int(h*.77)),
                 ('sleeve',start,int(h*.60),end,h)]
        adjusted,_=shape64.apply(np.array(im),regions)
        result=Image.fromarray(adjusted)
        result.info.update(im.info)
        return result
    if mode=='형태':
        size = max(1,round(abs(strength)*im.width/1000))
        kernel = cv.getStructuringElement(cv.MORPH_ELLIPSE,(size*2+1,)*2)
        operation = cv.MORPH_CLOSE if strength>0 else cv.MORPH_OPEN
        new = cv.morphologyEx(alpha,operation,kernel)
        result = im.copy()
        result.putalpha(Image.fromarray(new))
        return result
    if mode=='소매·원단':
        with Image.open(source) as raw:
            photo = __import__('landscape912').upright(raw).convert('RGB')
        if photo.size!=im.size:
            raise ValueError('촬영 원본 크기 불일치')
        ref = review66.reference(photo)
        from light_sleeves import reference
        pale = reference(source)
        if pale is not None:
            mask = Image.fromarray(pale).resize(im.size,Image.Resampling.BILINEAR)
        elif ref is not None:
            inner = cv.erode(ref.astype('uint8'),np.ones((7,7),'uint8'))
            mask = Image.fromarray(inner*255).resize(im.size,Image.Resampling.BILINEAR)
        else:
            return im
        gain = cv.subtract(np.asarray(mask),alpha)
        if np.mean(gain>40)>.15:
            return im
        result = im.copy()
        result.paste(photo.convert('RGBA'),mask=Image.fromarray((gain*strength).astype('uint8')))
        result.putalpha(Image.fromarray(alpha+(gain*strength).astype('uint8')))
        return result
    if mode=='옷핀':
        points,_ = review66.pinpoint(im)
        if not 1<=len(points)<=6:
            return im
        fixed = review66.remove_pins(im,points)
    elif mode=='옷걸이':
        wire = recheck.wires(im)
        if not wire:
            return im
        fixed = wire[0]
    else:
        raise ValueError('수정 유형 확인')
    return Image.blend(im,fixed,strength)

def distance(im, target, mode):
    if mode in ('형태','소매·원단'):
        return float(cv.absdiff(np.asarray(im.getchannel('A')),np.asarray(target.getchannel('A'))).sum())
    # Compare the visible output on a neutral backdrop, including transparency.
    def render(pic):
        canvas = Image.new('RGB',pic.size,(128,128,128))
        canvas.paste(pic,mask=pic.getchannel('A'))
        return np.asarray(canvas)
    return float(cv.absdiff(render(im),render(target)).sum())

def fit(rows,mode,directory):
    if mode=='경계':
        status = experiment65.train(rows,directory)
        report = read(directory/'report.json',{})
        report['status'] = status.replace(' · 운영 미적용','')
        report['excluded'] = [rows[x['index']]['name']+' '+x['reason'] for x in report.get('skipped',[])]
        report['passed'] = (directory/'alpha_candidate.npz').is_file()
        return report
    options = [-4,-2,-1,1,2,4,'균형 왼쪽','균형 오른쪽'] if mode=='형태' else [.5,.75,1.]
    groups = {}
    excluded = []
    seen = set()
    for row in rows:
        try:
            if row['sourceHash'] in seen:
                raise ValueError('동일 촬영본 중복')
            with Image.open(row['base']) as base, Image.open(row['edited']) as edited:
                im,target = base.convert('RGBA'),edited.convert('RGBA')
            before = distance(im,target,mode)
            if before<16:
                raise ValueError('해당 유형의 유효 변경 부족')
            scores = [distance(transform(im,row['original'],mode,s),target,mode)/before for s in options]
            group = ''.join(unicodedata.normalize('NFKC',row['group']).casefold().split())
            groups.setdefault(group,[]).append(scores)
            seen.add(row['sourceHash'])
        except (OSError,ValueError,cv.error) as error:
            excluded.append(row['name']+' '+str(error))
    train = [np.mean(v,axis=0) for k,v in groups.items() if bucket(k)<3]
    valid = [v for k,v in groups.items() if bucket(k)==3]
    hold = [v for k,v in groups.items() if bucket(k)==4]
    report = dict(passed=False,excluded=excluded,status=f'학습 {len(train)}/6 · 검증 {len(valid)}/2 · 유보 {len(hold)}/2')
    if len(train)<6 or len(valid)<2 or len(hold)<2:
        return report
    best = int(np.argmin(np.mean(train,axis=0)))
    ratios = [float(np.mean(np.array(v)[:,best])) for v in valid]
    mean = float(np.mean(ratios))
    passed = mean < .95 and all(max(np.array(v)[:,best])<=1 for v in valid)
    report.update(strength=options[best],passed=passed,ratios=ratios)
    report['status']+=f' · 검증 오차 변화 {(mean-1)*100:+.1f}% · 강도 {options[best]}'
    return report

def train(home,approved):
    from track65 import dump,sha
    runs = home/'profiles'
    runs.mkdir(exist_ok=True)
    catalog = read(home/'catalog.json',{})
    grouped = {}
    for row in approved:
        key = category(row['name'])+'/'+row.get('mode','경계')
        grouped.setdefault(key,[]).append(row)
    new = {}
    for key,rows in grouped.items():
        stamp = hashlib.sha256(json.dumps([(r['sourceHash'],r['baseHash'],r['editedHash'],r['group']) for r in rows]).encode()).hexdigest()
        if catalog.get(key,{}).get('stamp')==stamp:
            new[key]=catalog[key]
            continue
        for row in rows:
            if any(sha(row[k])!=row[h] for k,h in [('base','baseHash'),('edited','editedHash'),('original','sourceHash')]):
                raise ValueError('학습 자료 변경 · '+row['name'])
        version = uuid.uuid4().hex
        directory = runs/version
        directory.mkdir()
        report = fit(rows,key.split('/')[1],directory)
        report.update(key=key,stamp=stamp,version=version,count=len(rows))
        if report['passed'] and key.endswith('/경계'):
            report['checksum']=sha(directory/'alpha_candidate.npz')
        dump(directory/'profile.json',report)
        new[key]=report
    dump(home/'catalog.json',new)
    return ' · '.join(k+' '+v['status'] for k,v in new.items())

def manage(home,op,key):
    from track65 import dump
    catalog = read(home/'catalog.json',{})
    state = read(home/'deployment.json',{'active':{},'history':[]})
    if op=='progress':
        lines=['현재 적용 · '+(', '.join(k+' '+v[:8] for k,v in state['active'].items()) or '꺼짐')]
        for label,profile in catalog.items():
            lines.append(label+' · '+('통과' if profile['passed'] else '보류')+' · '+profile['status'])
            lines.extend(profile.get('excluded',[]))
        return '\n'.join(lines) if catalog else lines[0]+'\n승인 0장 · 유형별 최소 학습 6 / 검증 2 / 유보 2제품'
    if op=='rollback':
        if not state['history']:
            raise ValueError('이전 적용 기록 없음')
        state['active']=state['history'].pop()
    else:
        active=state['active'].copy()
        if op=='off':
            active.clear()
        elif op=='enable':
            profile=catalog.get(key)
            if not profile or not profile['passed']:
                raise ValueError(key+' 검증 통과 후보 없음')
            active[key]=profile['version']
        if active!=state['active']:
            state['history'].append(state['active'])
            state['active']=active
    dump(home/'deployment.json',state)
    return '다음 작업 적용 · '+(', '.join(k+' '+v[:8] for k,v in state['active'].items()) or '꺼짐')

def run_one(home,version,im,src,key):
    directory = home/'profiles'/version
    profile = read(directory/'profile.json')
    if not profile or not profile['passed'] or profile['key']!=key:
        raise ValueError('검증 기록 불일치')
    mode = key.split('/')[1]
    if mode=='경계':
        from track65 import sha
        model = directory/'alpha_candidate.npz'
        if sha(model)!=profile['checksum']:
            raise ValueError('후보 파일 변경')
        return trial66.predict(im,model)
    return transform(im,src,mode,profile['strength'])

def trial(home,row,key):
    profile=read(home/'catalog.json',{}).get(key)
    if not profile or not profile['passed']:
        raise ValueError(key+' 검증 통과 후보 없음')
    with Image.open(row['base']) as base:
        result = run_one(home,profile['version'],base.convert('RGBA'),row['original'],key)
    dest=home/'trial'
    dest.mkdir(exist_ok=True)
    result.save(dest/(row['id']+'.png'),compress_level=1)
    return key+' 시험 적용 · '+profile['version'][:8]

def batch(home,active,im,src,item,folder,flags):
    from PIL import ImageChops
    original=im
    messages=[]
    for mode in MODES[1:]+MODES[:1]:
        key=category(item['row'][0])+'/'+mode
        if key not in active:
            continue
        if mode=='형태' and '--shape-fit' not in flags:
            continue
        if (mode=='옷핀' and '--pins' not in flags) or (mode=='옷걸이' and '--fabric' not in flags):
            continue
        result=run_one(home,active[key],im,src,key)
        if result.size!=im.size:
            raise ValueError('학습 결과 크기 불일치')
        if not any(b.getbbox() for b in ImageChops.difference(im,result).split()):
            continue
        before=np.asarray(im.getchannel('A').resize((480,720)))
        after=np.asarray(result.getchannel('A').resize((480,720)))
        if np.mean((before>200)&(after<80))>.003 or np.mean((before<60)&(after>190))>.12:
            messages.append(key+' 손실 위험 · 유지')
            continue
        if mode in ('형태','소매·원단','옷걸이'):
            with Image.open(src) as raw:
                ref=review66.reference(__import__('landscape912').upright(raw).convert('RGB'))
            if ref is not None:
                old=review66.score(im,ref)
                new=review66.score(result,ref)
                if new[0]>old[0]+80 or new[1]>old[1]+100:
                    messages.append(key+' 원본 대조 보류 · 복원부 확인')
                    continue
        result.info.update(im.info)
        im=result
        messages.append(key+' 학습 적용 '+active[key][:8]+' · 복원부 확인')
    if im is not original:
        folder.mkdir(parents=True,exist_ok=True)
        original.save(folder/'학습전.png',compress_level=1)
    return im,messages
