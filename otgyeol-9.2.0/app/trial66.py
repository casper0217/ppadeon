"""Isolated candidate trials. Batch inference never reads the trial folder."""
import json
from pathlib import Path
import numpy as np
import cv2 as cv
from PIL import Image
import experiment65

def progress(home, approved):
    info = home/'current.json'
    if not info.exists() or not approved:
        return '승인 '+str(len(approved))+'장 · 학습 0/6 · 검증 0/2 · 유보 0/2 · 유효 제품 기준'
    run = home/'runs'/info.read_text(encoding='utf8')
    report = json.loads((run/'report.json').read_text(encoding='utf8'))
    parts = report.get('split',{})
    counts = [len(parts.get(key,[])) for key in ('training','validation','reserved')]
    lines = [f'승인 {len(approved)}장 · 학습 {counts[0]}/6 · 검증 {counts[1]}/2 · 유보 {counts[2]}/2',report['status']]
    for skip in report['skipped']:
        lines.append(approved[skip['index']]['name']+' — '+skip['reason'])
    for i,m in enumerate(report.get('metrics',{}).values(),1):
        lines.append(f"검증 {i} · 평균 오차 {m['before']:.3f} → {m['after']:.3f}")
    return '\n'.join(lines)

def predict(im,model):
    with np.load(model,allow_pickle=False) as data:
        weights = data['weights']
        if list(data['features'])!=experiment65.FEATURES or not np.isfinite(weights).all():
            raise ValueError('학습 후보 형식 오류')
    result = im.convert('RGBA')
    alpha = np.array(result.getchannel('A'))
    output = alpha.copy()
    for first in range(0,len(alpha),256):
        start = max(0,first-3)
        tile = alpha[start:first+259]
        band = cv.morphologyEx(tile,cv.MORPH_GRADIENT,np.ones((7,7),'uint8'))>=32
        y,x = np.where(band[first-start:first-start+256])
        if not len(y):
            continue
        delta = experiment65._features(tile,y+first-start,x) @ weights
        output[y+first,x] = np.clip(np.rint(alpha[y+first,x]+np.clip(delta,-128,128)),0,255)
    result.putalpha(Image.fromarray(output))
    return result

def apply(base,model,target):
    with Image.open(base) as im:
        alpha=np.asarray(im.getchannel('A'))
        result=predict(im,model)
    output=np.asarray(result.getchannel('A'))
    result.save(target,format='PNG',compress_level=1)
    return int(np.count_nonzero(alpha!=output))

def trial(home,row):
    info = home/'current.json'
    if not info.exists():
        raise ValueError('검증을 통과한 학습 후보가 없습니다')
    model = home/'runs'/info.read_text(encoding='utf8')/'alpha_candidate.npz'
    if not model.exists():
        raise ValueError('검증을 통과한 학습 후보가 없습니다')
    dest = home/'trial'
    dest.mkdir(exist_ok=True)
    path = dest/(row['id']+'.png')
    changed = apply(row['base'],model,path)
    return f'시험 적용 · 경계 {changed}픽셀 변경 · 왼쪽 기준본 / 오른쪽 시험본'
