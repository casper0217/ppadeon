"""Local evidence evaluated only in the aligned source coordinate system."""
import numpy as np
import cv2 as cv

def background(raw,alpha,right,rows):
    # Color continuity alone confuses a brown check with a brown backdrop.
    # Require flat material outside, texture inside and a persistent color step.
    if len(rows)<12:return False
    rgb=raw[:,::-1] if right else raw
    mask=alpha[:,::-1] if right else alpha
    rows=np.arange(int(rows[0])-8,int(rows[-1])+9)
    if rows[0]<0 or rows[-1]>=len(mask):return False
    x=(mask[rows]>140).argmax(1)
    if x.min()<43 or x.max()+40>=mask.shape[1] or np.max(np.abs(np.diff(x)))>4:return False
    ix=rows[:,None],x[:,None]+np.arange(-42,40)
    a=mask[ix]
    if np.any(a[:,:36]>80) or np.any(a[:,49:]<195):return False
    patch=rgb[ix].astype(np.float32)
    outer=patch[:,:38]
    inner=patch[:,48:]
    if np.max(np.std(outer,axis=(0,1)))>8:return False
    if np.median(np.abs(np.diff(outer,axis=1)))>2:return False
    if np.median(np.abs(np.diff(inner,axis=1)))<4:return False
    distance=np.linalg.norm(np.median(inner,axis=1)-np.median(outer,axis=1),axis=1)
    return bool(np.median(distance)>32 and np.mean(distance>22)>.74)

def hem(raw,alpha,regions):
    # Require both a separated support and an uninterrupted light gap beneath
    # the actual hem. Reject gaps inside the body or a truncated photo.
    if not any(s in regions for s in ('왼쪽','오른쪽')):return False
    fg=alpha>140
    x,y,w,h=cv.boundingRect(np.uint8(fg))
    if h<600:return False
    cols=np.flatnonzero(fg[y+int(.90*h):].any(0))
    if len(cols)<.40*w or np.max(np.diff(cols))>4:return False
    ends=len(fg)-1-fg[::-1,cols].argmax(0)
    if ends.max()+85>=len(fg):return False
    if np.any(np.abs(np.diff(ends[10:-10]))>18):return False
    above=raw[ends-25,cols]
    if np.percentile(above.mean(1),95)>160:return False
    below=raw[ends[:,None]+np.arange(10,85,3),cols[:,None]].min(2)
    return bool(np.mean(below<195)<.003 and np.all(below[:,5:]>190)
                and np.mean(below[:,0]<190)<.015)

def measure(raw,alpha,item,record):
    import detail_audit
    runs=[]
    side=detail_audit.side_loss(raw,alpha,runs)
    if side!=record.get('side'):return {}
    regions=record.get('regional',{}).get('regions',{})
    clean=bool(runs) and all(background(raw,alpha,right,rows) for right,rows in runs)
    hem_clear=('밑단·기장 손실 의심' in item.get('review66',{}).get('warnings',[])
               and hem(raw,alpha,regions))
    return dict(clear=clean,hem=hem_clear,sides=sorted(set('오른쪽' if right else '왼쪽' for right,_ in runs)))

def reason(msg,rec,item):
    evidence=rec.get('boundary11') or {}
    checks=item.get('checks',{})
    review=item.get('review66',{})
    if (not evidence or checks.get('원본 대조')!='통과' or checks.get('프레임')!='통과'
        or item.get('detail_review',{}).get('status')!='유지' or review.get('changed')
        or item.get('partial_review') or rec.get('warnings') or not item.get('pre_symmetry')
        or item.get('inspection8',{}).get('findings') or item.get('inspection8',{}).get('advice')
        or any(e.get('kind')!='라벨' for e in rec.get('edits',[]))):return None
    if msg=='원단 손실 의심' and evidence.get('clear') and rec.get('side'):
        return '소매 바깥은 색이 균일하고 안쪽의 원단 무늬가 이어지지 않아 소매 손실 경고를 참고로 옮겼습니다.'
    if msg not in review.get('warnings',[]):return None
    if msg=='밑단·기장 손실 의심' and evidence.get('hem'):
        return '밑단 아래로 밝은 배경이 이어지고 촬영대가 옷과 분리돼 있어 기장 경고를 참고로 옮겼습니다.'
    for side in ('왼쪽','오른쪽'):
        if (msg in (side+' 옆선 손실 의심',side+' 소매 손실 의심')
            and evidence.get('sides') and side not in evidence['sides']
            and side in rec.get('regional',{}).get('regions',{})):
            return side+'은 촬영대와 옷 사이에 배경이 이어져 반대편 소매와 별도로 경고를 해제했습니다.'
    return None
