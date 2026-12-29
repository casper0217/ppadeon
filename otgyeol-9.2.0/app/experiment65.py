"""Offline alpha-edge candidate experiment. No installation or RGB prediction."""
from pathlib import Path
import hashlib
import json
import unicodedata
import numpy as np
from PIL import Image
import cv2 as cv

MIN_GROUPS = 10
SEED = b'alpha-edge-650-v1'
FEATURES = ['bias','alpha','alpha2','soft','mean3','mean7','min3','max3','min7','max7','median3']

def _digest(value):
    return hashlib.sha256(value).hexdigest()

def _read(path):
    with Image.open(path) as im:
        if im.format!='PNG' or im.mode!='RGBA' or getattr(im,'n_frames',1)!=1:
            raise ValueError('단일 RGBA PNG 필요')
        if im.getexif().get(274,1)!=1:
            raise ValueError('방향 정보 정규화 필요')
        if im.width*im.height>60000000:
            raise ValueError('분석 해상도 범위 초과')
        return np.asarray(im.getchannel('A')).copy()

def _features(a,y,x):
    z=a[y,x].astype(float)/255
    vals=[np.ones_like(z),z,z*z,4*z*(1-z)]
    for k in (3,7):
        vals.append(cv.blur(a,(k,k))[y,x]/255.)
    for k in (3,7):
        kernel=np.ones((k,k),'uint8')
        vals.extend([cv.erode(a,kernel)[y,x]/255.,cv.dilate(a,kernel)[y,x]/255.])
    vals.append(cv.medianBlur(a,3)[y,x]/255.)
    return np.stack(vals,axis=1)

def _patches(a,b):
    if a.shape!=b.shape:raise ValueError('크기 불일치')
    if min(a.shape)<32:raise ValueError('크기 부족')
    d=cv.absdiff(a,b)
    changed=d>=3
    if changed.sum()<16:raise ValueError('유효 알파 변경 부족')
    band=cv.morphologyEx(a,cv.MORPH_GRADIENT,np.ones((7,7),'uint8'))>=32
    if (changed & ~band).sum()>.05*changed.sum():raise ValueError('경계 밖 변경 또는 정렬 오류')
    if changed.sum()>a.size*.12:raise ValueError('수정 범위 초과')
    y,x=np.where(band)
    if len(y)<64:raise ValueError('경계 표본 부족')
    if len(y)>30000:
        rng=np.random.default_rng(650)
        take=rng.choice(len(y),30000,replace=False)
        y,x=y[take],x[take]
    features=_features(a,y,x)
    old=a[y,x].astype(float)
    target=b[y,x].astype(float)
    if (np.abs(target-old)>=3).sum()<8:raise ValueError('변경 패치 부족')
    return features,old,target

def _metrics(samples,w):
    scores=[]
    for X,old,target in samples:
        before=np.abs(old-target)
        after=np.abs(np.clip(np.rint(old+np.clip(X@w,-128,128)),0,255)-target)
        keep=before<3
        scores.append([float(before.mean()),float(after.mean()),
                       float(np.maximum(0,after-before)[keep].max(initial=0)),
                       float(before.max()),float(after.max())])
    z=np.asarray(scores)
    return dict(before=float(z[:,0].mean()),after=float(z[:,1].mean()),
                stable_max=float(z[:,2].max()),worst_image_delta=float((z[:,1]-z[:,0]).max()),
                worst_pixel_delta=float((z[:,4]-z[:,3]).max()))

def train(rows,dest):
    """Write an experiment report plus, only on improvement, a separate candidate."""
    dest=Path(dest)
    dest.mkdir(parents=True,exist_ok=True)
    if any(dest.iterdir()):return '학습 보류 · 빈 실험 폴더가 필요합니다.'
    report=dict(schema='alpha-edge-650-v1',deployed=False,total=len(rows),sources=[],skipped=[],metrics={})
    def finish(status):
        report['status']=status
        (dest/'report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf8')
        return status
    groups={};seen={};near=[];used=set()
    for i,row in enumerate(rows):
        try:
            raw=row['group']
            if not isinstance(raw,str):raise ValueError('제품 ID 오류')
            group=''.join(unicodedata.normalize('NFKC',raw).casefold().split())
            if not group:raise ValueError('제품 ID 없음')
            g=_digest(SEED+group.encode('utf8'))
            a,b=_read(row['base']),_read(row['edited'])
            source,target=(_digest(str(im.shape).encode()+im.tobytes()) for im in (a,b))
            if (source,target) in used and seen.get(source)==g:
                raise ValueError('중복 쌍')
            if source in seen or target in seen:
                return finish('학습 보류 · 중복 알파 또는 승인 이력 충돌')
            sample=_patches(a,b)
            thumb=cv.resize(a,(48,48),interpolation=cv.INTER_AREA)
            if any(k!=g and cv.absdiff(t,thumb).mean()<1. for k,t in near):
                return finish('학습 보류 · 제품 간 유사 실루엣 확인 필요')
            near.append((g,thumb));used.add((source,target));seen[source]=seen[target]=g
            groups.setdefault(g,[]).append(sample)
            report['sources'].append(dict(index=i,group=g,base_alpha=source,edited_alpha=target))
        except (KeyError,TypeError,OSError,ValueError,cv.error,Image.DecompressionBombError) as e:
            report['skipped'].append(dict(index=i,reason=str(e) if isinstance(e,ValueError) else type(e).__name__))
    # Stable assignment even as extra products are added.
    training=[k for k in groups if int(k,16)%5<3]
    validation=[k for k in groups if int(k,16)%5==3]
    reserved=[k for k in groups if int(k,16)%5==4]
    report['split']=dict(training=training,validation=validation,reserved=reserved)
    if len(groups)<MIN_GROUPS or len(training)<6 or len(validation)<2 or len(reserved)<2:
        return finish(f'학습 보류 · 유효 {len(groups)}제품 · 학습 {len(training)}/6, 검증 {len(validation)}/2, 유보 {len(reserved)}/2 (각 최소)')
    # Equal weight for each product, then each view within that product.
    n=len(FEATURES)
    gram=np.eye(n)*.0001
    rhs=np.zeros(n)
    for key in training:
        for X,old,target in groups[key]:
            weight=1/(len(training)*len(groups[key])*len(X))
            gram+=weight*(X.T@X)
            rhs+=weight*(X.T@(target-old))
    w=np.linalg.solve(gram,rhs)
    metrics=report['metrics']={g:_metrics(groups[g],w) for g in validation}
    ms=list(metrics.values())
    before=np.mean([m['before'] for m in ms])
    after=np.mean([m['after'] for m in ms])
    if after>=.95*before or any(m['worst_image_delta']>0 or m['stable_max']>3 or m['worst_pixel_delta']>0 for m in ms):
        return finish('학습 보류 · 알파 경계 검증 기준 미달 · 기존 모델 유지')
    np.savez(dest/'alpha_candidate.npz',weights=w,features=np.array(FEATURES),max_change=128)
    return finish(f'경계 보정 후보 저장 · 검증 {len(validation)}제품 · 평균 오차 {before:.2f} → {after:.2f} · 운영 미적용')
