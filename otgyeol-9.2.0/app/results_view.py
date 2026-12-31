"""Offline results viewer. No model calls or changes to edited files."""
from pathlib import Path
from urllib.parse import quote
from PIL import Image
import json, re, hashlib, io
import qa

def explain(item,grade):
    if grade!='주의':return None
    from control6 import caution_reasons
    reasons=caution_reasons(item)
    rev=item.get('review66',{})
    events=rev.get('events',[])
    initial=list(dict.fromkeys(re.sub(r' *[(]\d+, *\d+[)]$','',m) for m in rev.get('initial_issues',[])))
    history=[]
    if rev.get('changed'):
        if initial:history.append('최초 검사 · '+' / '.join(initial))
        history.extend(events)
        if not item.get('inspection8',{}).get('advice') and not item.get('issues') and not item.get('aligned_check',{}).get('advice') and item['checks'].get('샘플 여백·비율')!='경고':
            reasons=['자동 보정으로 이미지가 바뀌어 주의로 표시했습니다. 보정 후에도 결함이 남았다는 뜻은 아닙니다.']
    tips=[]
    note=item.get('note','')
    if item.get('pin_review',{}).get('weak'):
        tips.append('표시한 부분이 원단 무늬나 봉제선을 따라 이어지는지, 핀 머리처럼 따로 튀어나와 있는지 확인하세요.')
    if '민소매 어깨 경계 확인' in note or any('어깨' in e for e in events):
        tips.append('양쪽 어깨 끝에 옷걸이 흔적이 남거나 원단이 잘려 나간 곳이 있는지 원본과 비교하세요.')
    elif '집게' in note:tips.append('집게가 있던 허리선에 파임이나 끊김이 있는지 확인하세요.')
    elif '핀 후보' in note:tips.append('핀과 주변 원단이 자연스럽게 구분되는지 확인하세요.')
    if '뒷목 복원' in note:tips.append('복원한 뒷목의 곡선과 원단 무늬가 자연스럽게 이어지는지도 확인하세요.')
    if not tips:tips.append('위 항목을 기준으로 원본과 최종 이미지를 비교하세요.')
    from review9 import evidence
    history.extend(evidence(item).get('history',[]))
    return dict(reasons=reasons,history=history,tips=tips)

def edits(item,dim,src,root,url):
    marks=[]
    if not dim or not src:return marks,''
    w,h=dim
    for kind,info,label in [('카라',item.get('collar_retry') or {},''),('지퍼',item.get('zipper_edit') or {},''),('목선',item.get('hanger920') or {},' · '.join((item.get('hanger920') or {}).get('events',[])))]:
        box=info.get('box')
        if not box or len(box)!=4:continue
        x,y,r,t=box
        if not (0<=x<r<=w and 0<=y<t<=h):continue
        marks.append([kind,info.get('description') or label or '목선 주변 옷걸이 정리',[(x+r)/(2*w),(y+t)/(2*h)]])
    for entry in item.get('aligned_check',{}).get('edits',[]):
        x,y,r,t=entry['box']
        marks.append([entry['kind'],entry['description'],[(x+r)/(2*w),(y+t)/(2*h)]])
    for edit in item.get('parts_retry',{}).get('edits',[]):
        x,y=edit['point']
        marks.append([edit['kind'],edit['description']+' · 양쪽을 함께 조정했습니다.',[x/w,y/h]])
    check=item.get('aligned_check',{})
    meta=item.get('outputs',{}).get('png') or item.get('outputs',{}).get('preview',{})
    if check.get('verified') and check.get('sha256') and check['sha256']==meta.get('sha256') and not item.get('manual_change'):
        for x,y in check.get('regional',{}).get('restored',[]):
            marks.append(['핀 후보','원본의 둥근 밝은 점이 보정 후 주변 원단과 비슷해졌습니다. 핀 제거 위치와 원단 결을 확인하세요.',[x/w,y/h]])
    overlay=''
    try:
        import control6
        folder=control6.folder(root,src)
        path=qa.inside(root,(folder/'changes.png').relative_to(root).as_posix())
        if path.exists():
            with Image.open(path) as raw:
                if raw.size!=tuple(dim):return marks,''
                from PIL import ImageChops,ImageFilter
                raw.thumbnail((1100,1550))
                a,b,c=raw.convert('RGB').split()
                masks=[v.point(lambda n:180 if n>85 else 0).filter(ImageFilter.MaxFilter(3)) for v in (a,b,c)]
                pic=Image.new('RGBA',raw.size)
                for mask,color in zip(masks,[(236,62,140),(0,181,143),(58,122,252)]):
                    pic.paste((*color,255),(0,0,*raw.size),mask)
                dest=folder/'보정영역.png'
                pic.save(dest)
                overlay=url(dest)
    except (OSError,ValueError):pass
    return marks,overlay

def make(root,items,skip=False):
    if not any(i.get('target') for i in items):return False
    cache=root/'편집기록'/'목록미리보기'
    def path(rel):
        if not rel:return None
        try:
            p=qa.inside(root,rel)
            if p.is_file():return p
        except (OSError,ValueError):pass
    def url(p):
        return quote(p.relative_to(root).as_posix()) if p else ''
    rows=[]
    for item in items:
        group,name,role,state,memo=item['row']
        a={} if skip else item.get('review_axes',{})
        out=item.get('outputs',{})
        src=path(item.get('source'))
        def result(kind):
            v=out.get(kind,{})
            if v.get('state')=='성공':return path(v.get('path'))
        png=result('png')
        jpg=result('jpg')
        preview=png or jpg or result('preview')
        psd=result('psd')
        grade=a.get('image','검사 미실시')
        if state in ('실패','부분 성공','중단') or (state=='성공' and not preview):grade='처리 실패'
        dim=None;thumb='';turn=0
        try:
            if src:
                import landscape912
                mark=landscape912.marker(src)
                if mark.is_file():turn=int(mark.read_text('ascii').strip())
            p=preview or src
            if p:
                cache.mkdir(parents=True,exist_ok=True)
                ident=hashlib.sha256((url(p)+str(p.stat().st_mtime_ns)+str(turn)).encode()).hexdigest()[:24]
                small=cache/(ident+'.png')
                with Image.open(p) as im:
                    if preview:dim=im.size
                    if not small.is_file():
                        im.draft('RGB',(110,140))
                        im.thumbnail((110,140))
                        if not png:im=landscape912.upright(im)
                        stream=io.BytesIO()
                        im.save(stream,'PNG')
                        small.write_bytes(stream.getvalue())
                thumb=url(small)
        except Exception:pass
        messages=([item.get('error')] if item.get('error') else [])
        if not skip:
            messages+=item.get('inspection8',{}).get('findings',[])+item.get('inspection8',{}).get('advice',[])+item.get('blocking_reasons',[])+item.get('issues',[])+a.get('limits',[])
        from review9 import evidence
        audit={} if skip else evidence(item)
        messages=[s for s in messages if s not in audit.get('resolved',[])]
        flags=[]
        for msg in dict.fromkeys(filter(None,messages)):
            m=re.search(r'\((\d+),\s*(\d+)\)',msg)
            point=None
            if m and dim and any(t in msg for t in ('부분 검수','원본 무늬 대조','내부 손실 후보','핀 의심','외곽 파임','핀 후보','핀 근거 약함','소매 장식','소매 경계 대조','무늬 손실 후보')):
                x,y=map(int,m.groups())
                if 0<=x<dim[0] and 0<=y<dim[1]:point=[x/dim[0],y/dim[1]]
            flags.append([msg,point])
        note=item.get('note','')
        if not skip:
            for msg in note.split(' · '):
                if msg.startswith('원단 손실 의심') and item.get('aligned_check',{}).get('advice') and '원단 손실 의심' not in messages:continue
                if any(msg in resolved.split(' · ') for resolved in audit.get('resolved',[])):continue
                if any(t in msg for t in ('미확인','손실 의심','단차 확인','어깨 경계 확인')) and msg not in messages:
                    flags.append([msg,None])
        events=[] if skip else item.get('review66',{}).get('events',[])
        marks,overlay=edits(item,dim,src,root,url)
        advice=list(item.get('aligned_check',{}).get('advice',[]))
        advice.extend(audit.get('history',[]))
        if grade=='정상' and not skip:
            from reference12 import reference
            refs=reference(item)
            advice.extend(t for t,pt in flags if t in refs and not pt)
            flags=[[t,pt] for t,pt in flags if t not in refs or pt]
            if any(t.startswith('핀 근거 약함 · ') and t not in audit.get('pattern',[]) for t,pt in flags):
                advice.append('핀으로 단정할 근거가 약한 위치는 참고 목록에 남겼습니다.')
            advice=list(dict.fromkeys(advice))
        if grade=='정상' and not audit:
            pin=item.get('pin_review',{})
            if pin.get('pattern'):advice.append(f"핀 후보 {len(pin['pattern'])}곳은 주변과 밝기가 비슷하며 독립된 밝은 점이 없어 참고로 표시했습니다.")
            if pin.get('loop'):advice.append('복원한 지퍼와 밑단이 이어지고 고리 구멍이 열려 있습니다.')
        # Use the cached preview alpha so reopening a job avoids decoding full-size images.
        transparent=False
        if preview and preview != jpg and thumb:
            try:
                with Image.open(small) as sample:
                    transparent=sample.convert('RGBA').getchannel('A').getextrema()[0]<255
            except (OSError,ValueError):pass
        rows.append(dict(transparent=transparent,advice=advice,marks=marks,overlay=overlay,group=group,name=name,role=role,state=state,grade=grade,why=explain(item,grade),src=url(src),png=url(preview),jpg=url(jpg),format="PNG" if png else "JPG" if jpg else "PSD 미리보기",psd=url(psd),
            classification=a.get('classification','미검사'),classificationNotes=a.get('classification_notes',[]),
            groupFlags=a.get('group_flags',[]),submission=item.get('status',{}).get('제출',''),
            thumb=thumb,turn=turn,dim=dim,product=a.get('product','검사 미실시'),notes=a.get('product_notes',[]),
            key=a.get('key',''),flags=flags,note=note,events=events,checks={} if skip else item.get('checks',{}),
            detail=a.get('detail','미실시'),api={} if skip else item.get('api_review',{}),partial=bool(item.get('partial_review'))))
    payload=json.dumps(dict(rows=rows,skip=skip,job=root.name),ensure_ascii=False).replace('<',r'\u003c')
    page=Path(__file__).with_name('results_view.html').read_text('utf8').replace('__PAYLOAD__',payload)
    qa.atomic(root/'편집결과.html',page)
    return True

def publish(root,items,log,skip=False):
    try:
        if make(root,items,skip):log('편집결과.html 준비 완료')
    except Exception as exc:log('편집 결과 화면 생성 보류 · '+str(exc)[:130])

