from pathlib import Path
from store910 import MODELS
import csv,json,hashlib,uuid,time
from collections import Counter
from functools import lru_cache
import numpy as np
from PIL import Image

VERSION='6.9.0'
FORMATS=('png','psd')
def storage_label(state):
    return {'성공':'파일 저장','부분 성공':'일부 파일 저장'}.get(state,state)

def digest(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
@lru_cache(maxsize=1)
def model_id():
    return digest((MODELS/'isnet.onnx'))
def inside(root,name):
    if Path(name).anchor or '..' in Path(name).parts or ':' in name:raise ValueError('외부 경로 금지')
    p=(root/name).resolve()
    if not p.is_relative_to(root.resolve()):raise ValueError('폴더 범위 초과')
    return p
def geometry(im):
    y,x=np.where(np.asarray(im.getchannel('A').resize((320,480)))>=128)
    if not len(x):raise ValueError('제품 영역 없음')
    return np.array([x.min()/320,y.min()/480,(319-x.max())/320,(479-y.max())/480])
def atomic(p,data):
    tmp=p.with_name(uuid.uuid4().hex+'.part')
    try:
        tmp.write_text(data,encoding='utf8',newline='')
        tmp.replace(p)
    finally:tmp.unlink(missing_ok=True)
def verified(p,im):
    with Image.open(p) as check:
        check.load()
        if check.size!=im.size:raise ValueError('해상도 불일치')
        icc=check.info.get('icc_profile')
        if check.format=='PSD':icc=next((r[-1] for r in check.resources if r[0]==1039),icc)
        if (icc or b'')!=(im.info.get('icc_profile') or b''):raise ValueError('ICC 불일치')
        if check.format=='PNG' and check.mode!='RGBA':raise ValueError('투명도 누락')
class Audit:
    def __init__(self,source,root,resume=False):
        self.root=root
        self.rows={}
        self.hashes={}
        self.path=root/'qa_manifest.json'
        if resume:
            self.data=json.loads(self.path.read_text(encoding='utf8'))
            if self.data['version'] not in (VERSION,'6.8.0') or self.data['model']!=model_id():raise ValueError('재개 버전 또는 모델 불일치')
            for item in self.data['items']:
                self.rows[inside(root,item['source'])]=item['row']
        else:
            cfg=source/'검수기준.json'
            import sys
            spec=json.loads(cfg.read_text(encoding='utf-8-sig')) if cfg.exists() and '--skip-review' not in sys.argv else {}
            needed=spec.get('필수컷',{})
            if not isinstance(needed,dict) or any(k not in ('정면','후면','세부') or type(v)!=int or v<0 for k,v in needed.items()):raise ValueError('필수컷 수량 오류')
            tol=spec.get('여백허용차',.04)
            if not 0<=tol<=1:raise ValueError('여백허용차 오류')
            refs={}
            for key,name in spec.get('샘플',{}).items():
                p=inside(source,name)
                with Image.open(p) as im:
                    if im.format!='PNG' or 'A' not in im.getbands() or im.getchannel('A').getextrema()[0]>0:raise ValueError('투명 PNG 필요')
                    refs[key]=[geometry(im).tolist(),im.width/im.height,digest(p)]
            self.data=dict(version=VERSION,model_name='IS-Net',model=model_id(),job=root.name,criteria=digest(cfg) if cfg.exists() else None,
                           required=needed,tolerance=tol,refs=refs,items=[])
        self.index={inside(root,i['source']):i for i in self.data['items']}
    def add(self,folder,p,role,note):
        src=folder/'원본'/p.name
        row=[folder.name,p.name,role,'분류만',note]
        item=dict(source=src.relative_to(self.root).as_posix(),row=row,outputs={},checks={},timing={})
        self.rows[src]=row
        self.index[src]=item
        self.data['items'].append(item)
        return row
    def copied(self,dest,row):
        h=digest(dest)
        self.index[dest]['sha256']=h
        key=(row[0],h)
        if key in self.hashes:
            row[4]=' / '.join(filter(None,[row[4],'동일 제품 중복 '+self.hashes[key]]))
            self.index[dest]['duplicate']=True
        else:self.hashes[key]=dest.name
    def plan(self,src,dst):
        self.index[src]['target']=dst.relative_to(self.root).as_posix()
        self.rows[src][3]='대기'
    def save(self):
        self.data['updated']=time.strftime('%Y-%m-%d %H:%M:%S')
        atomic(self.path,json.dumps(self.data,ensure_ascii=False,indent=2))
    def pending(self):
        for i in self.data['items']:
            if 'target' not in i:continue
            src=inside(self.root,i['source'])
            dst=inside(self.root,i['target'])
            if dst.parent.name!='누끼' or dst.parent.parent!=src.parent.parent or src.parent.name!='원본':raise ValueError('재개 경로 오류')
            try:
                if digest(src)!=i['sha256']:raise ValueError('원본 변경')
                for ext,out in i['outputs'].items():
                    if out['state']!='성공':continue
                    p=inside(self.root,out['path'])
                    if not p.exists():out['state']='누락'
                    elif digest(p)!=out['sha256']:raise ValueError('수정된 결과 보호 '+ext)
                if all(i['outputs'].get(e,{}).get('state')=='성공' for e in FORMATS) and i['row'][3]=='성공':continue
                i['row'][3]='대기'
                yield src,dst
            except Exception as e:i['row'][3]='실패';i['error']=str(e)
    def inspect(self,i,im,note):
        g=geometry(im)
        key=i['row'][0].split('_')[-1]+'/'+i['row'][2]
        ref=self.data['refs'].get(key)
        sample='미실시'
        if ref:
            sample='경고' if abs(g-ref[0]).max()>self.data['tolerance'] or abs(im.width/im.height-ref[1])>.01 else '통과'
        import quality
        try:i['issues']=quality.inspect(im,note)
        except Exception:i['issues']=['자동 검사 오류']
        i['note']=note
        i['checks']={'프레임':'경고' if g.min()==0 else '통과','샘플 여백·비율':sample,
                     'ICC':'보존 대상' if im.info.get('icc_profile') else '원본 없음','상품 손실':'미실시'}
    def finish(self,log):
        import io,html
        import quality
        import garment_profile
        def write_analysis():
            try:garment_profile.report(self.root,self.data['items'])
            except OSError as exc:log('의류분석.csv 저장 보류 · '+str(exc))
            else:log('원본 분석 기록 · 의류분석.csv')
        if self.data.get('skip_review'):
            write_analysis()
            self.save()
            counts=Counter(i['row'][3] for i in self.data['items'])
            log(f"작업 요약 · 파일 저장 {counts['성공']} · 검수 제외 · 처리 실패 {sum(counts[k] for k in ['실패','부분 성공','중단'])}")
            return
        quality.final_review(self.root,self.data['items'],log)
        write_analysis()
        api_counts=Counter()
        for i in self.data['items']:
            review=i.get('api_review')
            if not review:continue
            api_counts[review['status']]+=1
            label='API 정밀검수 · '+' / '.join([review['status']]+review['details'])
            i['checks']['API 정밀검수']=review['status']
            if review['status']!='통과' and label not in i['issues']:i['issues'].insert(0,label)
        if api_counts:log('API 정밀검수 결과 · '+' · '.join(f'{k} {v}장' for k,v in api_counts.items()))
        counts={}
        for i in self.data['items']:
            group,name,role,state,note=i['row']
            if state=='대기':i['row'][3]='중단'
            pair=counts.setdefault(group,[Counter(),Counter()])
            if 'sha256' in i and not i.get('duplicate'):
                pair[0][role]+=1
                if state=='성공':pair[1][role]+=1
        req=self.data['required']
        summary={}
        for group,(shot,done) in counts.items():
            summary[group]={k:{'필수':v,'촬영':shot[k],'출력':done[k] if k!='세부' or self.data.get('all_cuts') else None} for k,v in req.items()}
        self.data['groups']=summary
        buf=io.StringIO(newline='')
        w=csv.writer(buf)
        w.writerow(['제품','사진','유형','처리','검사 수행','검사 결과','작업자 검토','제출','PNG','PSD','ICC','샘플 여백·비율','필수컷','사유','API 정밀검수'])
        stats=Counter()
        for i in self.data['items']:
            group,name,role,state,note=i['row']
            stats[storage_label(state)]+=1
            checks=i['checks']
            reasons=[note,i.get('error',''),i.get('note','') if '확인' in i.get('note','') else '']
            reasons.extend(k for k,v in checks.items() if v=='경고')
            reasons.extend(k+' '+v.get('error','') for k,v in i['outputs'].items() if v['state']!='성공')
            if checks.get('ICC')=='원본 없음':reasons.append('원본 ICC 없음')
            missing=[]
            for k,c in summary[group].items():
                if c['촬영']<c['필수']:missing.append(k+' 촬영 부족')
                if c['출력'] is not None and c['출력']<c['필수']:missing.append(k+' 출력 부족')
                if k=='세부' and c['필수'] and c['출력'] is None:missing.append('세부 납품 수동 확인')
            required=' / '.join(missing) or ('수량 충족' if req else '미실시')
            reasons.extend(missing)
            reasons.extend(i.get('review66',{}).get('events',[]))
            reasons.extend(i.get('issues',[]))
            blocked=state!='성공' or bool(missing or i.get('issues') or checks.get('프레임')=='경고')
            result='실패' if state in ('부분 성공','실패') else '판정 불가' if state!='성공' else '경고' if any(reasons) else '기본 검사 통과'
            import control6
            result,alerts=control6.decision(i,missing)
            incomplete=i.get('inspection_error') or '자동 검사 오류' in i.get('issues',[])
            if incomplete:
                result='확인 필요'
                alerts=list(dict.fromkeys([i.get('inspection_error') or '자동 검사 오류']+list(alerts)))
            i['blocking_reasons']=alerts
            if alerts:reasons=['개별 확인 · '+' / '.join(alerts)]+[r for r in reasons if r not in alerts]
            elif result=='주의' and i.get('note'):reasons.append(i['note'])
            reasons=list(dict.fromkeys(filter(None,reasons)))
            blocked=result in ('처리 실패','편집 실패','확인 필요','검사 미실시')
            fields=[storage_label(state),'검수 미완료' if incomplete else '일부 수행' if checks else '미실시',result,'개별 확인' if blocked else '승인 대기','제출 불가' if blocked else '승인 전 보류']
            i['review_reasons']=list(dict.fromkeys(filter(None,reasons)))
            i['status']=dict(zip(['처리','검사 수행','검사 결과','작업자 검토','제출'],fields))
            line=[group,name,role,*fields,*[storage_label(i['outputs'].get(e,{}).get('state','미실시')) for e in FORMATS],
                  checks.get('ICC','미실시'),checks.get('샘플 여백·비율','미실시'),required,' / '.join(filter(None,reasons)),checks.get('API 정밀검수','미실시')]
            w.writerow(["'"+v if v.startswith(('=','+','-','@')) else v for v in line])
        self.save()
        rows=list(csv.reader(io.StringIO(buf.getvalue())))
        page="""<!doctype html><html lang="ko"><meta charset="utf-8"><title>옷결 작업 검수</title>
<style>body{font:15px/1.65 'Malgun Gothic';background:#f2f6f6;color:#163442;margin:3vw}
section{overflow:auto;background:white;border-radius:12px}table{border-collapse:collapse;width:100%}th,td{padding:12px;text-align:left;white-space:nowrap;border-bottom:1px solid #d7e2e2}
th{background:#174953;color:white}td:last-child{white-space:normal;min-width:260px}
td.warn{background:#fff1d4;color:#854209}button{padding:8px 16px;margin:10px 0;border-radius:8px;border:1px solid #92aeba;background:white;cursor:pointer}</style>
<h1>옷결 9.1.1 · 작업 검수</h1>
<p>정상 · 자동 검사 통과 ｜ 주의 · 보정 이력 또는 참고 사항 ｜ 확인 필요 · 개별 검토 대상</p><p>기본 검사는 출력 파일의 디코딩·해상도·ICC와 프레임 접촉을 확인합니다. 원단·로고 손상과 상품 색상은 직접 확인하세요. 모든 사진은 제출 전 승인이 필요합니다.</p>
<button onclick="for(const r of document.querySelectorAll('tbody tr'))r.hidden=this.dataset.f!=='1'&&r.cells[6].textContent!=='개별 확인';this.dataset.f=this.dataset.f==='1'?'0':'1';this.textContent=this.dataset.f==='1'?'전체 보기':'개별 확인만 보기'">개별 확인만 보기</button><section><table><thead><tr>"""
        page+=''.join('<th>'+html.escape(x)+'</th>' for x in rows[0])+'</tr></thead><tbody>'
        for row in rows[1:]:
            page+='<tr>'
            for x in row:
                cls='warn' if x in ('주의','확인 필요','편집 실패','처리 실패','실패','일부 파일 저장','중단','개별 확인','미실시','경고','제출 불가') else ''
                page+=f'<td class="{cls}">'+html.escape(x)+'</td>'
            page+='</tr>'
        atomic(self.root/'검수결과.html',page+'</tbody></table></section></html>')
        import control6
        try:
            import compare900
            if compare900.render(self.root,self.data['items']):log('원단대조.html 저장 · 제품별 원본과 누끼 동시 확대')
        except Exception as exc:
            log('원단 대조 화면 생성 보류 · '+str(exc)[:100])
        control6.gallery(self.root,self.data['items'])
        log('검수센터.html 저장 · 작업자 승인 별도')
        atomic(self.root/'검수결과.csv','\ufeff'+buf.getvalue())
        if not req:log('필수컷 미실시 · 기준 없음')
        if not self.data['refs']:log('샘플 검사 미실시 · 기준 없음')
        import quality
        try:
            dest=self.root/'확인필요'
            if dest.exists():dest=self.root/('확인필요_'+uuid.uuid4().hex[:6])
            log('검토 위치 · '+str(dest))
            log(dest.name+' · '+str(quality.collect(self.root,self.data['items'],dest))+'장')
        except Exception as e:log('재검수 수집 오류 '+str(e))
        log('검수결과.csv · '+' / '.join(k+' '+str(v) for k,v in stats.items())+' · 제출 전 승인 필요')
        totals=Counter(i['status']['검사 결과'] for i in self.data['items'])
        log('작업 요약 · 파일 저장 '+str(stats['파일 저장'])+' · '+' · '.join(f'{name} {totals[name]}' for name in ('정상','주의','확인 필요','편집 실패','처리 실패')))

def capture_time(p):
    from datetime import datetime
    try:
        with Image.open(p) as im:
            ex=im.getexif()
            sub=ex.get_ifd(34665)
            for raw in (sub.get(36867),ex.get(36867),sub.get(36868)):
                try:return datetime.strptime(raw,'%Y:%m:%d %H:%M:%S')
                except (TypeError,ValueError):pass
    except Exception:pass
    return None

def ordered_files(snapshot,log,times=None):
    times={} if times is None else times
    base=sorted(snapshot,key=lambda p:(snapshot[p][1],p.name))
    for p in base:times[p]=capture_time(p)
    known=sorted((p for p in base if times[p]),key=lambda p:(times[p],p.name))
    if base:log(f'촬영·디지털 생성 시각 {len(known)}/{len(base)}장 · 미상 컷은 수정 시각순 위치 유지')
    it=iter(known)
    return [next(it) if times[p] else p for p in base]
