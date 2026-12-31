"""Human-review mode. Only reduce cautions, never blocking findings."""
import re

WEAK=re.compile(r'핀 근거 약함 · (주변에도 비슷한 밝기 분포|주변 무늬·반사|길게 이어지는 반사광|외곽 경계|독립된 원형 밝은 점 미확인) [(]\d+, \d+[)]')
HISTORY=re.compile(r'측면 보정|긴옷 촬영대·목선 보정 확인|(?:소매 핀|원형 핀) \d+곳 (?:복원|보정) 확인')
NECK='목 안쪽 옷걸이·라벨 확인'

def reference(item):
    rec=item.get('aligned_check') or {}
    out=item.get('outputs') or {}
    meta=out.get('png') or out.get('preview') or {}
    checks=item.get('checks') or {}
    scan=item.get('inspection8') or {}
    note=item.get('note','')
    digest=meta.get('sha256')
    if (not digest or meta.get('state')!='성공' or not rec.get('verified')
        or digest!=rec.get('sha256') or rec.get('warnings')
        or item.get('row',[])[2:4] not in (['정면','성공'],['후면','성공'])
        or 'findings' not in scan or scan.get('findings') or scan.get('advice')
        or checks.get('프레임')!='통과' or checks.get('원본 대조')!='통과'
        or checks.get('샘플 여백·비율')=='경고'
        or item.get('detail_review',{}).get('status')!='유지'
        or item.get('detail_review',{}).get('warnings')
        or any(item.get(k) for k in ('manual_change','inspection_error','edit_failed','partial_review','zipper_warning'))
        or any(t in note for t in ('오류','보류','반전 복원','원단 합성','불확실'))):
        return set()
    pin=item.get('pin_review') or {}
    weak=[m for m in item.get('issues',[]) if m.startswith('핀 근거 약함 · ')]
    if weak and (pin.get('digest')!=digest or pin.get('weak')!=len(weak) or not all(WEAK.fullmatch(m) for m in weak)):
        return set()
    edits=rec.get('edits',[])
    label=bool(edits and all(e.get('kind')=='라벨' and e.get('point') and e.get('box') for e in edits))
    if edits and not label:return set()
    if rec.get('side') and not rec.get('boundary11',{}).get('clear'):return set()
    refs=set(weak)
    if weak:
        refs.update(p for p in note.split(' · ') if HISTORY.fullmatch(p))
    if rec.get('collar') and '목선 보정 확인' in note:refs.add(NECK)
    if pin.get('loop') and pin.get('digest')==digest:
        refs.update(('밑단 지퍼 고리 복원','지퍼 손잡이 보정'))
    for msg in rec.get('advice',[]):
        if msg.endswith('촬영대 쪽 경고를 제외했습니다.') or msg.endswith('소매 손실 경고를 참고로 옮겼습니다.'):
            refs.add(msg)
    if label:
        refs.update(('라벨 복원 후 글자와 외곽선 확인','부자재 복원 영역을 확대해 마감을 확인하세요.'))
        for e in edits:
            x,y=e['point']
            refs.add(f'소매 장식 의심 ({x}, {y}) 원본 복원 확인')
            refs.add(e.get('description',''))
    return refs
