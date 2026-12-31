"""Inspect the actual saved PNG and commit verified replacements as a set."""
from PIL import Image, ImageOps
import numpy as np
import cv2 as cv
import qa, control6, review66
from pathlib import Path
import tempfile, os

def sleeve_regions(src, im, spec=None):
    with Image.open(src) as raw:
        photo=__import__('landscape912').upright(raw).convert('RGB')
        if spec:photo=__import__('studio6').transform(photo,spec)
        rgb=np.asarray(photo.resize((800,1200)),dtype='float32')
    red, green, blue = cv.split(rgb)
    # Cool, nearly white cloth against a warmer studio wall.
    if np.median(red[380:660,330:470])<155 or np.median((red-blue)[70:140,130:670])<5:
        return [],None
    cloth = ((blue-red>1)&(blue-red<27)&(red>115)&(green>140)).astype('uint8')
    cloth = cv.morphologyEx(cloth,cv.MORPH_CLOSE,np.ones((7,7),'uint8'))
    _,labels,stats,_ = cv.connectedComponentsWithStats(cloth)
    if len(stats)<2:
        return [],None
    body = (labels==1+stats[1:,4].argmax()).astype('uint8')
    inner = cv.erode(body,np.ones((15,15),'uint8'))>0
    alpha = np.asarray(im.getchannel('A').resize((800,1200)))
    if inner[380:660,330:470].mean()<.75 or np.median(alpha[380:660,330:470])<235:
        return [],None
    regions=[]
    for side in [slice(0,230),slice(570,800)]:
        region=np.zeros_like(inner)
        region[320:870,side]=inner[320:870,side]
        if region.sum()<10000:
            return [],None
        regions.append(region)
    medians=[float(np.median(alpha[a])) for a in regions]
    failures=[]
    patch=np.zeros_like(body)
    for i,region in enumerate(regions):
        if medians[i]<205 and medians[1-i]>233 and np.mean(alpha[region]<210)>.45:
            failures.append(('왼쪽','오른쪽')[i]+' 소매 반투명 · 편집 실패')
            # Limit the change to supported cloth pixels on the affected side.
            x=slice(0,306) if i==0 else slice(494,800)
            patch[200:900,x]=body[200:900,x]
    return failures,patch

def repair_white(src, image, patch):
    with Image.open(src) as raw:
        photo=__import__('landscape912').upright(raw).convert('RGB')
    if photo.size!=image.size:
        return image
    raw=np.asarray(photo.resize((1600,2400)),dtype='float32')
    red,green,blue=cv.split(raw)
    signal=cv.GaussianBlur(blue-red,(7,7),0)
    shape=((signal>-2)&(red<222)&(red>100)).astype('uint8')
    shape=cv.morphologyEx(shape,cv.MORPH_CLOSE,np.ones((11,11),'uint8'))
    _,labels,stats,_=cv.connectedComponentsWithStats(shape)
    if len(stats)<2:return image
    cloth=labels==1+stats[1:,4].argmax()
    edge=cv.GaussianBlur(cloth.astype('float32'),(9,9),1.6)
    yy,xx=np.ogrid[:2400,:1600]
    side=xx if patch[:,:400].any() else 1599-xx
    limit=590-174*np.clip((yy-1210)/220,0,1)
    blend=np.clip((limit-side)/75,0,1)*np.clip((yy-395)/120,0,1)*np.clip((1780-yy)/100,0,1)
    mask=Image.fromarray((blend*255).astype('uint8')).resize(image.size)
    photo.putalpha(Image.fromarray((edge*255).astype('uint8')).resize(image.size))
    result=image.copy()
    result.paste(photo,mask=mask)
    return result

def commit(root,item,image,export):
    paths={ext:qa.inside(root,item['outputs'][ext]['path']) for ext in qa.work_formats()}
    folder=root/('review_'+qa.uuid.uuid4().hex)
    folder.mkdir()
    try:
        updates={}
        for ext,path in paths.items():
            p=folder/('new.'+ext)
            export(p,ext,image)
            qa.verified(p,image)
            control6.exportcheck(p,image,ext)
            updates[ext]=qa.digest(p)
        moved=[]
        try:
            for ext,path in paths.items():
                if qa.digest(path)!=item['outputs'][ext]['sha256']:
                    raise ValueError('저장 후 외부 수정 감지')
                backup=path.with_name('.'+qa.uuid.uuid4().hex+'.bak')
                os.replace(path,backup)
                moved.append((backup,path))
                os.replace(folder/('new.'+ext),path)
        except Exception:
            for backup,path in reversed(moved):
                os.replace(backup,path)
            raise
        for ext,h in updates.items():
            item['outputs'][ext]['sha256']=h
        for backup,_ in moved:
            backup.unlink(missing_ok=True)

    finally:
        for ext in qa.work_formats():
            (folder/('new.'+ext)).unlink(missing_ok=True)
        try:folder.rmdir()
        except OSError:pass

def inspect(root,src,item,flags,retry,export,log,curve_main=None,matte=None):
    path=qa.inside(root,item['outputs']['png' if 'png' in qa.FORMATS else 'preview']['path'])
    with Image.open(path) as saved:
        initial=saved.convert('RGBA')
    image=__import__("hanger920").clean_above(initial,item,src)
    notes=[]
    log('저장 후 자동 검수 · '+src.name)
    if item['row'][2] in ('정면','후면'):
        image,message=review66.process(root,src,image,item,'--pins' in flags,retry)
        if message:
            notes.append(message)
        record=item['review66']
        if item['row'][0].endswith('상의'):
            failures,patch=sleeve_regions(src,image)
            if failures:
                record['initial_issues'].extend(failures)
                log(' / '.join(failures)+' · 복구 시도')
                if record['attempts']<2:
                    record['attempts']+=1
                    fixed=repair_white(src,image,patch)
                    if not sleeve_regions(src,fixed)[0]:
                        image=fixed
                        record['events'].append('반투명 소매 원단 복원 · 재검사 통과')
                remaining,_=sleeve_regions(src,image)
                record['warnings'].extend(remaining)
                item['edit_failed']=bool(remaining)
                if not remaining:
                    record['warnings']=[w for w in record['warnings'] if not w.startswith('원본 윤곽 추정 불확실')]
    if item['row'][2] in ('정면','후면') and '--baseline' not in flags:
        import studio6
        if item['row'][0].endswith(('패딩','청재킷','상의')):
            image=studio6.recover(image,src,item)
        if item.get('pre_symmetry'):
            item['studio6']=dict(events=['누끼 전 대칭 유지'],warnings=[])
        else:
            image=studio6.run(image,item)
        if item.get('edge_retry'):
            item['studio6']['warnings'].append('소매 재분리 확인' if item['edge_retry']['accepted'] else '소매 경계 불규칙 · 직접 확인')
        notes.extend(item['studio6']['events'])
    if curve_main and '--baseline' not in flags:
        shaped=curve_main(src,item,image)
        if shaped is not image:
            notes.append('메인 누끼 곡선 보정')
            image=shaped
    if matte is not None and item['row'][2] in ('정면','후면') and '--baseline' not in flags:
        if item['row'][0].endswith('상의') and item['row'][2]=='정면' and not item.get('protect_shape'):
            try:
                import hanger_stage
                image,tail_note=hanger_stage.tail(image)
                if tail_note:
                    notes.append(tail_note)
                    item['review66']['events'].append(tail_note)
                    log(tail_note+' '+src.name)
            except Exception as exc:log('뒷밑단 보류 · '+str(exc)[:90])
        import detail_check
        try:
            if item.get('pre_symmetry'):
                image=detail_check.test_candidate(src,image,item,matte)
                report=item['detail_review']
                if report['events']:
                    notes.extend(report['events'])
                    item['review66']['events'].extend(report['events'])
                log('디테일 검수 · '+report['status']+' · '+src.name)
            else:
                item['detail_review']=dict(status='정렬 미확인 · 복원 보류')
        except Exception as exc:
            item['detail_review']=dict(status='판정 불가',warnings=['디테일 대조 오류 · '+type(exc).__name__])
            log('디테일 대조 보류 · '+str(exc)[:120])
    if '--baseline' not in flags:
        import zipper_detail
        updated=zipper_detail.protect(image,src,item,log)
        if updated is not image:
            image=updated
            notes.append(item['zipper_edit']['description'])
            item.setdefault('review66',{}).setdefault('events',[]).append(notes[-1])
        import detail_audit
        protected=detail_audit.process(image,src,item,log)
        if protected is not image:
            image=protected
            notes.extend(edit['description'] for edit in item['aligned_check']['edits'])
        if '--shape-fit' in flags:
            import collar_retry
            fixed=collar_retry.apply(image,qa.inside(root,item['source']),item,log)
            if fixed is not image:
                image=fixed
                notes.append(item['collar_retry']['description'])
                item['review66'].setdefault('events',[]).append(notes[-1])
            import parts_retry
            adjusted=parts_retry.apply(image,item,log)
            if adjusted is not image:
                image=adjusted
                for change in item['parts_retry']['edits']:
                    notes.append(change['description'])
                    item['review66'].setdefault('events',[]).append(notes[-1])
                    log(notes[-1])
    if image is not initial:
        directory=control6.folder(root,src)
        directory.mkdir(exist_ok=True,parents=True)
        initial.save(directory/'최초.png',compress_level=1)
        try:
            commit(root,item,image,export)
        except Exception:
            item.pop('parts_retry',None)
            item.pop('collar_retry',None)
            item.pop('aligned_check',None)
            item.pop('zipper_edit',None)
            detail=item.get('detail_review',{})
            if detail.get('events'):
                detail.update(status='저장 실패',events=[],warnings=['디테일 복원 저장 실패'])
                for candidate in detail.get('comparison',[]):candidate['adopted']=False
            raise
        item['review66']['changed']=True
        with Image.open(path) as saved:
            if item['row'][0].endswith('상의') and sleeve_regions(src,saved,item.get('studio6',{}).get('transform'))[0]:
                item['edit_failed']=True
    return image,' · '.join(notes)
