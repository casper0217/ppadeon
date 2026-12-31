"""Local AI pair benchmark. Run with bundled Python and an input folder."""
from pathlib import Path
from urllib.parse import quote
import json,sys,subprocess,time,secrets,shutil,hashlib,os,re,statistics

HERE=Path(__file__).resolve().parent
KEYS=['max','min']
def load(path):
    return json.loads(path.read_text('utf-8-sig'))
def save(path,data):
    temp=path.with_suffix('.tmp')
    temp.write_text(json.dumps(data,ensure_ascii=False,indent=2),'utf8')
    temp.replace(path)
def sha(path):
    with path.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def url(path,root):
    return quote(path.relative_to(root).as_posix())
def arm_data(folder):
    base=folder.parent
    stats=load(folder/'stats.json')
    maximum=folder.name=='max'
    events={}
    trace=folder/'events.jsonl'
    if trace.exists():
        for line in trace.read_text('utf8').splitlines():
            e=json.loads(line)
            if e.get('model') and e.get('photo'):
                events.setdefault(e['photo'],[]).append(e)
    reasons={'fashion':'분류 대상 없음','IS-Net':'분석 대상 없음','Windows OCR':'택 문자 판독 요청 없음',
             'siglip2':'분류 대상 없음','SAM 2':'유효한 영역 없음','Qwen':'추가 판정 요청 없음',
             'BiRefNet':'정밀화 요청 없음' if maximum else '위험 기준 미달 또는 편집 대상 없음',
             'LaMa':'허리 집게 복원 후보 없음'}
    if not maximum:
        for key in ('siglip2','Qwen','SAM 2','LaMa'):reasons[key]='최소형 설정에서 제외'
    log=folder/'실행.log'
    if log.exists() and '택 문자 인식 불가' in log.read_text('utf8',errors='replace'):
        reasons['Windows OCR']='문자 인식 실패 · 사진과 촬영 순서 사용'
    stats['unused']={m:why for m,why in reasons.items() if m not in stats['models']}
    entries={}
    manifest=next(folder.glob('옷결_*/qa_manifest.json'),None)
    if manifest is None:return {},dict(stats,error='실행 실패')
    root=manifest.parent
    view=root/'편집결과.html'
    info={}
    if view.exists():
        match=re.search(r'<script id="dataset" type="application/json">(.*?)</script>',view.read_text('utf8'),re.S)
        if match:info={v['name']:v for v in json.loads(match[1])['rows']}
    for item in load(manifest)['items']:
        group,name,role,state,_=item['row']
        output=item.get('outputs',{}).get('png',{})
        png=root/output.get('path','')
        row=info.get(name,{})
        ok=output.get('state')=='성공' and png.is_file() and sha(png)==output.get('sha256')
        markers=[[s,p] for s,p in row.get('flags',[]) if p]
        markers+=[[kind+' · '+desc,p] for kind,desc,p in row.get('marks',[]) if p]
        entries[name]=dict(src=url(png,base) if ok else '',hash=item.get('sha256'),group=group,role=role,
            grade=row.get('grade',state),marks=markers,seconds=item.get('timing',{}).get('total'),
            route=item.get('local850',{}),turn=row.get('turn',0),state=state,events=events.get(name,[]))
    stats['saved']=sum(bool(v['src']) for v in entries.values())
    times=[v['seconds'] for v in entries.values() if v['seconds'] is not None]
    if times:stats.update(mean=round(statistics.mean(times),2),median=round(statistics.median(times),2),p95=sorted(times)[int(.95*(len(times)-1)+.999999)])
    return entries,stats

def report(base):
    config=load(base/'experiment.json')
    data={k:arm_data(base/k) for k in KEYS}
    pairs=[]
    for name,record in config['files'].items():
        path=base/'원본'/name
        views=[data[k][0].get(name,{}) for k in record['order']]
        valid=all(v.get('src') and v.get('hash')==record['hash'] for v in views) and sha(path)==record['hash']
        pairs.append(dict(name=name,source=url(path,base),views=views,valid=valid,order=record['order']))
    summary={k:data[k][1] for k in KEYS}
    save(base/'실행통계.json',summary)
    payload=json.dumps(dict(pairs=pairs,stats=summary,id=config['id']),ensure_ascii=False).replace('<',r'\u003c')
    out=base/'매무새_비교.html'
    out.write_text((HERE/'compare_ai.html').read_text('utf8').replace('__DATA__',payload),'utf8')
    print('비교 가능',sum(x['valid'] for x in pairs),'/',len(pairs),out,flush=True)
    return out

def experiment(source,dest,catalog=None):
    import lite
    if not source.is_dir():raise ValueError('촬영 폴더 경로를 확인하세요')
    photos=list(lite.files(source))
    if not photos:raise ValueError('선택 폴더 바로 아래에 촬영 사진이 없습니다.')
    base=dest/('AI비교_'+time.strftime('%Y%m%d_%H%M%S')+'_'+secrets.token_hex(2))
    base.mkdir(parents=True)
    print(base,flush=True)
    frozen=base/'원본'
    frozen.mkdir()
    config={'id':secrets.token_hex(12),'files':{}}
    for path in photos:
        copy=frozen/path.name
        shutil.copy2(path,copy)
        digest=sha(copy)
        if digest!=sha(path):raise ValueError('촬영 중 파일 변경 '+path.name)
        config['files'][path.name]={'hash':digest,'order':KEYS if secrets.randbits(1) else KEYS[::-1]}
    flags=[]
    if catalog:
        copy=base/('상품표'+catalog.suffix)
        shutil.copy2(catalog,copy)
        flags=['--catalog',str(copy)]
    save(base/'experiment.json',config)
    for arm in KEYS:
        folder=base/arm
        folder.mkdir()
        print('최대 활용형' if arm=='max' else '최소 활용형',flush=True)
        start=time.perf_counter()
        cmd=[sys.executable,'-B','-X','utf8',str(HERE/'compare_worker.py'),arm,str(frozen),str(folder),*flags]
        with (folder/'실행.log').open('w',encoding='utf8') as log:
            with subprocess.Popen(cmd,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,encoding='utf8',errors='replace') as proc:
                for line in proc.stdout:
                    print(line,end='',flush=True)
                    log.write(line)
        elapsed=round(time.perf_counter()-start,2)
        trace=folder/'events.jsonl'
        events=[json.loads(line) for line in trace.read_text('utf8').splitlines()] if trace.exists() else []
        models={}
        for e in events:
            if 'model' not in e:continue
            m=models.setdefault(e['model'],dict(count=0,seconds=0,errors=[]))
            if e['state']=='ok':m['count']+=1
            elif e['state']!='loaded':m['errors'].append(e['state'])
            m['seconds']=round(m['seconds']+e.get('seconds',0),3)
        save(folder/'stats.json',dict(code=proc.returncode,wall=elapsed,peak=max([e.get('peakMB') or 0 for e in events]+[0]),models=models))
    return report(base)

if __name__=='__main__':
    sys.stdout.reconfigure(encoding='utf8')
    args=sys.argv[1:]
    if args[0]=='--report':page=report(Path(args[1]).resolve())
    else:page=experiment(*[Path(x).resolve() for x in args])
    if os.environ.get('OTG_OPEN')=='1':os.startfile(page)
