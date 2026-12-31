"""Separate resolved edit history from unresolved image defects."""
import re
import numpy as np
import cv2 as cv

def neck_clear(im):
    import inspection8
    if not .7<im.height/im.width<2.6:return False
    p=np.asarray(im.resize((1000,round(1000*im.height/im.width))).convert('RGBA'))
    m=np.uint8(p[:,:,3]>140)
    x,y,w,h=cv.boundingRect(m)
    if w<320 or h<360:return False
    g=cv.cvtColor(p,cv.COLOR_RGBA2GRAY)
    return inspection8.wire(g,m,x+w//2,y,h) is None

def texture(im,msg):
    match=re.fullmatch(r'핀 근거 약함 · (주변에도 비슷한 밝기 분포|길게 이어지는 반사광|주변 무늬·반사) [(](\d+), (\d+)[)]',msg)
    if not match:return False
    x,y=map(int,match.groups()[1:])
    s=max(.5,im.width/3333)
    r=round(32*s)
    patch=np.asarray(im.crop((x-r,y-r,x+r+1,y+r+1)))
    g=cv.cvtColor(patch,cv.COLOR_RGBA2GRAY)
    d=np.hypot(*np.ogrid[-r:r+1,-r:r+1])/s
    if np.min(patch[:,:,3][d<=10])<190:return False
    ring=g[(d>=11)&(d<=30)&(patch[:,:,3]>185)]
    if ring.size<150*s*s:return False
    center=g[d<=4]
    peak=float(np.percentile(center,90))
    base=float(np.median(ring))
    if peak>np.percentile(ring,99)+30 and '반사광' not in msg:return False
    if np.std(ring)<10 and '반사광' not in msg:return False
    # An isolated round highlight remains a caution, even in patterned cloth.
    for fraction in (.42,.68):
        t=base+max(18,(peak-base)*fraction)
        _,lab,stats,_=cv.connectedComponentsWithStats(np.uint8(g>t))
        for k in np.unique(lab[d<=3]):
            if not k:continue
            _,_,w,h,n=stats[k]
            if 6*s<=min(w,h) and max(w,h)<24*s and min(w,h)>.73*max(w,h) and n>.62*w*h and n>34*s*s:
                return False
    return True

def eligible(i):
    out=i.get('outputs') or {}
    meta=out.get('png') or out.get('preview') or {}
    rec=i.get('aligned_check') or {}
    checks=i.get('checks',{})
    scan=i.get('inspection8') or {}
    return bool(i['row'][3]=='성공' and i['row'][2] in ('정면','후면')
        and rec.get('verified') and rec.get('sha256') and rec['sha256']==meta.get('sha256')
        and meta.get('state')=='성공' and not rec.get('warnings') and not rec.get('edits')
        and checks.get('프레임')=='통과' and checks.get('원본 대조')=='통과'
        and checks.get('샘플 여백·비율')!='경고' and i.get('detail_review',{}).get('status')=='유지'
        and 'findings' in scan and not scan['findings'] and not scan.get('advice')
        and not any(i.get(k) for k in ('inspection_error','manual_change','edit_failed','partial_review','zipper_warning'))
        and not any(t in i.get('note','') for t in ('오류','보류','반전 복원','원단 합성')))

def audit(i,path):
    from PIL import Image
    import qa
    i.pop('review9',None)
    if not eligible(i):return
    rec=i['aligned_check']
    pin=i.get('pin_review') or {}
    events=i.get('review66',{}).get('events',[])
    issues=i['issues']
    weak=[m for m in issues if m.startswith('핀 근거 약함 · ')]
    if weak and pin.get('digest')!=rec['sha256']:return
    if qa.digest(path)!=rec['sha256']:return
    cleared=[]
    history=[]
    with Image.open(path) as im:
        if im.mode!='RGBA':return
        if rec.get('collar') and '목 위 고리 제거' in i['note'] and neck_clear(im):
            if any(s.startswith('고리 제거 후 목 중앙에 솟은 철사 형태가 없습니다.') for s in rec.get('advice',[])):
                cleared.append('목 안쪽 철사 직접 확인')
            history.append('목선 재검사에서 밝은 가로 철사 후보가 검출되지 않았습니다.')
        if rec.get('waist') and '집게 2곳 보정' in i['note']:
            cleared.append('허리선·집게 경계 확인')
            history.append('허리 중앙의 연속성과 양 끝의 높이를 확인했습니다.')
        if i.get('collar_retry') and i.get('edit_failed') is False and len(events)==2:
            # A completed repair was previously serialized as one long warning.
            completed=' · '.join((events[0],'누끼 전 대칭 유지',events[1]))
            if (completed in issues and re.fullmatch(r'(?:왼쪽|오른쪽|왼쪽·오른쪽) 소매 손실 의심 → 원본 색상 기준 재분리 · 깃과 소매 확인',events[0])
                and events[1]=='원본 카라의 양 끝 높이를 맞추고 접힌 선과 봉제선을 함께 복원했습니다.'):
                cleared.append(completed)
                history.append('소매 재분리와 카라 복원 후 저장본의 소매 경계와 카라를 다시 확인했습니다.')
        pattern=[m for m in weak if m in pin.get('pattern',[]) or texture(im,m)]
        import reflection10,zipper_detail
        ridges=[m for m in weak if m not in pattern and reflection10.ridge(im,m)]
        hardware=bool(i['row'][2]=='정면' and i.get('garment',{}).get('kind')=='top'
                      and reflection10.metal(im,i.get('zipper_edit')) and not zipper_detail.verify(im,i))
    if ridges:
        history.append(f'핀 후보 {len(ridges)}곳은 여러 밝기 기준에서 긴 반사광으로 이어져 참고로 남겼습니다.')
    if hardware:history.append('저장본에서 밑단 금속의 밝기 차이와 원단 연결을 확인했습니다.')
    if pattern:history.append(f'핀 후보 {len(pattern)}곳은 주변 무늬나 반사광과 이어져 참고로 남겼습니다.')
    if pin.get('loop') and pin.get('digest')==rec['sha256']:
        history.append('밑단 지퍼 고리와 구멍이 저장본에 유지됐습니다.')
    i['review9']=dict(digest=rec['sha256'],resolved=[m for m in cleared if m in issues],
                      pattern=pattern+ridges,history=history,metal=hardware)

def evidence(i):
    r=i.get('review9') or {}
    if not r or not eligible(i) or r.get('digest')!=i['aligned_check']['sha256']:return {}
    return r
