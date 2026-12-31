from pathlib import Path
from PIL import Image
import numpy as np,cv2 as cv
import csv,shutil
from qa import inside

def inspect(im,note):
    issues=[]
    a=np.asarray(im.getchannel('A').resize((400,600)))>90
    if max(a[420:590,:80].sum(0).max(),a[420:590,-80:].sum(0).max())>135:
        issues.append('측면 지지대 의심')
    if a[:65,170:230].sum()>15:issues.append('상단 옷걸이 확인')
    if '집게' in note:issues.append('허리선·집게 경계 확인')
    if '원단 손실' in note:issues.append('원단 손실 의심')
    if '소매 손실' in note:
        start = note.rfind(' · ', 0, note.index('소매 손실'))
        issues.append(note[start+3:] if start >= 0 else note)
    small=np.array(im.resize((1200,1800),Image.Resampling.NEAREST))
    gray=cv.cvtColor(small,cv.COLOR_RGBA2GRAY)
    bright=(gray>140)&(cv.morphologyEx(gray,cv.MORPH_TOPHAT,np.ones((11,11),np.uint8))>85)&(cv.erode(small[:,:,3],np.ones((19,19),np.uint8))>210)
    for x,y,w,h,n in cv.connectedComponentsWithStats(bright.astype('uint8'))[2][1:]:
        if 3<=w<=8 and 3<=h<=8 and n>=w*h*.55 and abs(w-h)<=2 and (x<420 or x>780):
            issues.append(f'핀 의심 ({round(x*im.width/1200)}, {round(y*im.height/1800)})')
            if len(issues)>6:break
    if '재검사 보류' in note or '복원 보류' in note or '복원 오류' in note:issues.append('복원 보류·옷걸이 확인')
    import re
    issues.extend(re.findall(r'소매 장식 의심 \(\d+, \d+\)',note))
    if '어깨 좌우 차이' in note:issues.append('어깨선 확인')
    return issues

def collect(root,items,dest):
    groups={}
    for i in items:groups.setdefault(i['row'][0],[]).append(i)
    dest.mkdir(parents=True,exist_ok=True)
    with (dest/'목록.csv').open('w',encoding='utf-8-sig',newline='') as f:
        writer=csv.writer(f);writer.writerow(['제품','파일','사유','원본 경로'])
        count=0
        for g,rows in groups.items():
            def needs(i):
                status=i.get('status',{}).get('검사 결과')
                return status in ('편집 실패','확인 필요','처리 실패','제한 검수')
            axes=rows[0].get('review_axes',{})
            group_issues=axes.get('product_notes',[]) if axes.get('product') in ('부족','초과','분류 확인') else []
            if not any(map(needs,rows)) and not group_issues and not axes.get('group_flags'):continue
            if group_issues:writer.writerow([g,'[상품 구성]',' / '.join(group_issues),str(root/g)])
            folder=inside(dest,g)
            folder.mkdir(parents=True,exist_ok=True)
            notes=['검수용 사본입니다. 수정할 때는 작업 폴더의 파일을 사용하세요.' if rows[0].get('copy_review',True) else '목록 전용 · 작업 폴더에서 원본과 누끼를 확인하세요.',str(root/g),'']
            notes.extend(group_issues)
            for i in rows:
                src=inside(root,i['source'])
                reasons=[]
                z=i.get('review_axes',{})
                if z.get('classification')=='분류 확인':
                    reason='[제품 분류] '+' / '.join(z['classification_notes'])
                    writer.writerow([g,src.name,reason,str(src)])
                    notes.append(src.name+' · '+reason)
                if needs(i):
                    reasons=list(i.get('blocking_reasons') or i.get('review_reasons') or i.get('issues') or ['개별 확인'])
                    count+=1
                files=[(src,'원본')]
                for ext in ('png','psd','jpg'):
                    meta=i['outputs'].get(ext,{})
                    if meta.get('path') and meta.get('state')=='성공':
                        files.append((inside(root,meta['path']),'누끼'))
                for path,section in (files if rows[0].get('copy_review',True) else []):
                    try:
                        target=folder/section/path.name
                        target.parent.mkdir(exist_ok=True)
                        shutil.copyfile(path,target)
                    except OSError:reasons.append('사본 생성 불가 · '+path.name)
                if reasons:
                    msg=' / '.join(dict.fromkeys(reasons))
                    writer.writerow([g,src.name,'[이미지 편집] '+msg,str(src)])
                    categories=[label for label,words in [('제품 분류','정후면 분류 리버서블 품번'),('배경 잔여','배경 겨드랑이 다리'),('원단 손실','손실 소매 밑단'),('장식·촬영 도구','핀 옷걸이 마네킹'),('파일 오류','실패 미완료')] if any(w in msg for w in words.split())]
                    notes.append('['+(' · '.join(categories) or '기타 확인')+']')
                    notes.append(f"{src.name} ({i['row'][2]}) · {msg}")
            (folder/'검토사유.txt').write_text(chr(10).join(notes),'utf-8-sig')
    return count


def final_review(root,items,log):
    import qa
    log('최종 검수 · 저장 파일과 제품 분류 확인 중')
    import garment_profile
    garment_profile.group_checks(items)
    groups={}
    for i in items:groups.setdefault(i['row'][0],[]).append(i)
    for group,rows in groups.items():
        for i in rows:
            i.pop('inspection8',None)
            i.pop('review9',None)
            checked_path=None
            state=i['row'][3]
            reasons=[i['inspection_error']] if i.get('inspection_error') else []
            if '마네킹 경계' in i.get('note',''):reasons.append('마네킹 제거 후 목 안쪽·소매 확인')
            if '사선·비대칭 보호' in i.get('note',''):reasons.append('사선·비대칭 구도 확인')
            if '원단 미세 복원' in i.get('note',''):reasons.append('원단 복원 위치 확인')
            if any(k in i.get('note','') for k in ('핀 재보정','원단 합성','반전 복원','복원 오류','복원 보류')):reasons.append('원단 복원 결과 확인')
            if state=='성공':
                for ext in qa.work_formats():
                    try:
                        meta=i['outputs'][ext]
                        p=inside(root,meta['path'])
                        if qa.digest(p)!=meta['sha256']:raise ValueError()
                        if ext in ('preview','png') and i['row'][2] in ('정면','후면'):
                            import audit32
                            with Image.open(p) as final:
                                for kind,x,y,*_ in audit32.scan(final)[:12]:
                                    reasons.append(f'{ext} {kind} ({x}, {y})')
                            if '복원부 확인' in i.get('note',''):reasons.append('복원부 확대 확인')
                        if ext in ('png','preview'):
                            with Image.open(p) as im:
                                import zipper_detail,collar_retry,parts_retry
                                try:
                                    import inspection8
                                    i['inspection8']=inspection8.scan(im,inside(root,i['source']),i)
                                    checked_path=p
                                except Exception as exc:
                                    reasons.append('부분 검수 오류 · '+str(exc)[:75])
                                if i.get('parts_retry') and not parts_retry.verify(im,i['parts_retry']):
                                    reasons.append('부분 보정 저장본 불일치 · 원본 대조 필요')
                                if i.get('collar_retry') and not collar_retry.verify(im,i['collar_retry']):
                                    reasons.append('카라 보정 저장본 불일치 · 원본 대조 필요')
                                if i.get('zipper_warning'):reasons.append(i['zipper_warning'])
                                reasons.extend(zipper_detail.verify(im,i))
                                reasons.extend(garment_profile.review(i,im))
                                reasons.extend(inspect(im,i.get('note','')))
                                if group.endswith('_상의') and i['row'][2] in ('정면','후면'):
                                    import inspection68
                                    failures,_=inspection68.sleeve_regions(inside(root,i['source']),im)
                                    i['edit_failed']=bool(failures)
                                    reasons.extend(failures)
                                if group.endswith('_상의') and i['row'][2] in ('정면','후면'):
                                    import light_sleeves
                                    _, warning = light_sleeves.check(inside(root,i['source']), im)
                                    if warning:
                                        reasons.append('최종 결과 ' + warning)
                                if im.getchannel('A').getbbox() is None:reasons.append('투명 결과')
                                if '긴옷' in group or '목선 보정' in i.get('note',''):reasons.append('목 안쪽 옷걸이·라벨 확인')
                                try:
                                    import recheck
                                    if i['row'][2] in ('정면','후면') and recheck.wires(im):reasons.append('옷걸이 사선 의심')
                                    recheck.mark(root,inside(root,i['source']),im,reasons)
                                except Exception as e:reasons.append('검수표시 오류 '+str(e)[:60])
                    except Exception:reasons.append(ext+' 최종 검사 실패')
            elif state!='분류만':reasons.append('미완료')
            reasons.extend(i.get('detail_review',{}).get('warnings',[]))
            if i['checks'].get('프레임')=='경고':reasons.append('화면 경계 접촉')
            import control6
            i['issues']=control6.merge(i,reasons)
            if state=='성공':
                import pin_review
                pin_review.refine(root,i,log)
                import detail_audit
                detail_audit.reconcile(i)
                if checked_path:
                    try:
                        inspection8.reconcile(i,checked_path)
                        import review9
                        review9.audit(i,checked_path)
                    except Exception as exc:
                        i['issues'].append('부분 검수 대조 오류 · '+str(exc)[:75])
    try:
        import control6
        control6.cross(root,items)
        import recheck
        recheck.gallery(root,items)
    except Exception as e:log('제품검수 화면 생성 실패 '+str(e))
    log('최종 검수 완료 · 참고 포함 경고 '+str(sum(any(i['issues'] for i in rows) for rows in groups.values()))+'개 제품')

