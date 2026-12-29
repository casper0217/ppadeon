from pathlib import Path
import sys,os,hashlib,shutil,time,json,uuid,msvcrt
sys.path.insert(0,str(Path(__file__).resolve().parent))
from PIL import Image,ImageChops
from store910 import LEARNING as home
def sha(p):
 with Path(p).open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def load(p):return json.loads(Path(p).read_text(encoding='utf-8-sig'))
def dump(p,data):
 temp=p.with_suffix('.tmp')
 temp.write_text(json.dumps(data,ensure_ascii=False),encoding='utf8');os.replace(temp,p)
def signature(p):
 s=Path(p).stat();return [s.st_size,s.st_mtime_ns]
def freeze(p,h):
 dest=home/(h+'.png')
 if dest.exists() and sha(dest)!=h:raise ValueError('기준본 무결성 확인 필요')
 if not dest.exists():
  tmp=dest.with_suffix('.part');shutil.copyfile(p,tmp)
  if sha(tmp)!=h:raise ValueError('저장 중 · 다음 검사에서 재확인')
  os.replace(tmp,dest)
 return str(dest)
def baseline(root,item,p,h):
 # Defer only when a verified PSD and its matching PNG are both present.
 o=item['outputs'].get('psd',{})
 if o.get('state')=='성공' and o.get('sha256'):
  try:
   psd=(root/o['path']).resolve()
   if psd.is_relative_to(root) and psd.is_file() and sha(psd)==o['sha256']:
    with Image.open(p) as im:
     if im.mode=='RGBA':
      import control6
      control6.exportcheck(psd,im,'psd')
      return dict(base=str(p),restorePsd=str(psd),restoreHash=o['sha256'],
                  rgbaHash=hashlib.sha256(im.tobytes()).hexdigest(),size=list(im.size),deferred=True)
  except (OSError,KeyError,ValueError):pass
 return dict(base=freeze(p,h))

def materialize(r):
 if not r.get('deferred'):return
 p=Path(r['output'])
 h=r['baseHash']
 if (home/(h+'.png')).exists() and sha(home/(h+'.png'))==h:
  r.update(base=str(home/(h+'.png')),deferred=False);return
 if p.is_file() and sha(p)==h:
  r.update(base=freeze(p,h),deferred=False);return
 psd=Path(r['restorePsd'])
 if sha(psd)!=r['restoreHash']:raise ValueError('기준 PSD가 변경됨 · '+r['name'])
 w,y=r['size']
 n=w*y
 with psd.open('rb') as f:
  if f.read(4)!=b'8BPS':raise ValueError('PSD 형식 확인')
  f.seek(-4*n,2)
  im=Image.merge('RGBA',[Image.frombytes('L',(w,y),f.read(n)) for _ in range(4)])
 if hashlib.sha256(im.tobytes()).hexdigest()!=r['rgbaHash']:raise ValueError('기준 화소 불일치')
 with Image.open(psd) as doc:icc=doc.resources.get(1039) if isinstance(doc.resources,dict) else next((v for k,_,v in doc.resources if k==1039),None)
 tmp=home/(uuid.uuid4().hex+'.png')
 try:
  for level in (1,6):
   im.save(tmp,compress_level=level,dpi=(300,300),icc_profile=icc)
   digest=sha(tmp)
   if digest==h:break
  r.update(base=freeze(tmp,digest),baseHash=digest,exportHash=h,deferred=False)
 finally:tmp.unlink(missing_ok=True)

def preserve_source(r):
 src=Path(r['original'])
 dst=home/'sets'/r['sourceHash']/('original'+src.suffix.lower())
 dst.parent.mkdir(parents=True,exist_ok=True)
 if not dst.exists():
  tmp=dst.with_suffix('.part')
  shutil.copyfile(src,tmp)
  if sha(tmp)!=r['sourceHash']:raise ValueError('원본 변경')
  os.replace(tmp,dst)
 if sha(dst)!=r['sourceHash']:raise ValueError('보관 원본 변경')
 r.update(original=str(dst))

def attach(rows,root):
 errors=0
 manifest=load(root/'qa_manifest.json')
 for item in manifest['items']:
  o=item.get('outputs',{}).get('png',{})
  if o.get('state')!='성공':continue
  try:
   p=(root/o['path']).resolve();src=(root/item['source']).resolve()
   if not all(x.is_relative_to(root) for x in (p,src)):raise ValueError('경로 확인')
   ident=hashlib.sha256(str(p).encode()).hexdigest()
   if ident in rows:continue
   h=o['sha256'];sig=signature(p)
   if sha(p)!=h:raise ValueError('기준본 변경')
   pins=[]
   if not manifest.get('skip_review'):
    import detect620,numpy as np
    with Image.open(p) as image:
     data=np.array(image.convert('RGBA'));data[data[:,:,3]<100]=255
    pins=[box[1:] for box in detect620.proposals(data) if box[0]=='pin']
   import control6
   folder=control6.folder(root,src)
   recorded=item.get('review66',{})
   first=folder/'최초.png'
   initial=str(first) if recorded.get('changed') and first.is_file() else ''
   summary=' · '.join(recorded.get('events',[])+item.get('issues',[]))
   rows[ident]=dict(initial=initial,summary=summary,pins=pins,id=ident,name=p.parent.parent.name+' / '+p.name,original=str(src),sourceHash=sha(src),**baseline(root,item,p,h),baseHash=h,edited='',status='파일 저장',output=str(p),sig=sig,version=manifest.get('version','6.9.0'))
  except Exception as err:print('확인 필요',err);errors+=1
 return errors
def change(r,p):
 materialize(r)
 h=sha(p)
 with Image.open(r['base']) as a, Image.open(p) as b:
  if b.format!='PNG' or 'A' not in b.getbands() or a.size!=b.size:raise ValueError('동일 크기 투명 PNG만 지원')
  alpha=ImageChops.difference(a.getchannel('A'),b.getchannel('A')).getbbox()
  same=not alpha and not ImageChops.difference(a.convert('RGB'),b.convert('RGB')).getbbox()
 if same:
  r.update(eligible=False,status='기준본과 동일',edited='',group='',approved=False);return
 r.update(status='수정 감지 · 승인 대기' if alpha else '색상 수정 · 승인 대기 · 옷핀 또는 옷걸이 확인',edited=freeze(p,h),editedHash=h,eligible=True,approved=False,group='')
def edit(r,boxes):
 materialize(r)
 import numpy as np,restore63,shape64
 if not boxes:raise ValueError('영역을 지정하세요')
 with Image.open(r['base']) as im:a=np.array(im.convert('RGBA'));icc=im.info.get('icc_profile')
 for k,x,y,u,v in boxes:
  if not 0<=x<u<=a.shape[1] or not 0<=y<v<=a.shape[0]:raise ValueError('영역 오류')
 b,notes=restore63.apply(a.copy(),boxes)
 if any(z[0] in ('sleeve','shoulder','symmetry') for z in boxes):
  b,n=shape64.apply(b,boxes);notes.extend(n)
 for k,x,y,u,v in boxes:
  if k in ('keep','button','logo','asym','label'):b[y:v,x:u]=a[y:v,x:u]
 if np.array_equal(a,b):raise ValueError('변경 없음 · '+' '.join(notes))
 p=Path(r['output']);p=p.parent.parent/'부분보정'/(p.stem+'_'+uuid.uuid4().hex[:8]+'.png')
 p.parent.mkdir(exist_ok=True);Image.fromarray(b).save(p,icc_profile=icc)
 change(r,p);r.update(eligible=False,status='부분보정 후보 · 학습 제외')
 return '부분보정 폴더에 PNG 저장 · '+' '.join(notes)
def verify_approval(r):
 for path,key in [('original','sourceHash'),('edited','editedHash'),('base','baseHash')]:
  if sha(r[path])!=r[key]:raise ValueError('학습 파일 변경 · '+r['name'])

def task(op,d):
 index=home/'list.json';rows={r['id']:r for r in load(index)} if index.exists() else {}
 note='';errors=0
 import personal67,sets68
 if op=='sets':return sets68.ingest(home,rows,d['paths'])
 if op=='overview':return sets68.summary(home)
 mode=d.get('mode','경계')
 if mode not in personal67.MODES:raise ValueError('학습 유형 확인')
 key=personal67.category(rows[d['id']]['name'])+'/'+mode if d.get('id') in rows else ''
 if op in ('progress','enable','off','rollback'):
  return personal67.manage(home,op,key)
 if op=='trial':
  materialize(rows[d['id']])
  return personal67.trial(home,rows[d['id']],key)
 if op=='importMany':
  names={}
  matched=set()
  for r in rows.values():
   if r.get('duplicateOf') and not Path(r['output']).exists():continue
   names.setdefault(Path(r['output']).name.casefold(),[]).append(r)
  for path in d['paths']:
   matches=names.get(Path(path).name.casefold(),[])
   if len(matches)!=1:raise ValueError('이름 중복 또는 미일치 · 개별 가져오기 '+Path(path).name)
   if matches[0]['id'] in matched:raise ValueError('동일 컷 중복 선택')
   matched.add(matches[0]['id'])
   change(matches[0],Path(path))
  op='bulkDone'
 if op in ('bulkApprove','bulkReject'):
  selected=[rows[k] for k in d['ids']]
  if not selected:raise ValueError('선택한 컷 없음')
  for r in selected:
   if op=='bulkReject':
    r.update(status='반려',approved=False,group='')
    continue
   if not r.get('eligible') or not r.get('edited') or signature(r['output'])!=r['sig']:
    raise ValueError('수정본 확인 · '+r['name'])
   verify_approval(r)
   preserve_source(r)
   group=r.get('group') or Path(r['output']).parent.parent.parent.name+'-'+Path(r['output']).parent.parent.name
   r.update(approved=True,status='승인 · '+mode,group=group,mode=mode)
  op='bulkDone'
 if op=='choose':
  r=rows[d['id']]
  key=d['path']
  if key not in ('initial','base','edited') or not r.get(key):raise ValueError('선택할 이미지가 없습니다')
  if key=='base':materialize(r)
  dest=home/'선택본'/r['id']
  dest.mkdir(parents=True,exist_ok=True)
  dest=dest/(key+'_'+uuid.uuid4().hex[:8])
  dest.mkdir()
  temp=dest/'선택.tmp'
  shutil.copyfile(r[key],temp)
  os.replace(temp,dest/'선택.png')
  return '선택본 저장 · '+str(dest/'선택.png')
 if op=='bulkDone':pass
 elif op=='attach':errors=attach(rows,Path(d['root']).resolve())
 elif op=='scan':
  for r in rows.values():
   try:
    p=Path(r['output'])
    if not p.is_file():
     if r.get('deferred'):materialize(r)
     if r.get('duplicateOf') in rows and Path(rows[r['duplicateOf']]['output']).is_file():continue
     raise FileNotFoundError(p)
    sig=signature(p)
    if sig==r['sig'] or time.time()-p.stat().st_mtime<4:continue
    new=dict(r);change(new,p)
    if signature(p)==sig:r.update(new,sig=sig)
   except Exception as err:print('확인 필요',err);errors+=1
 else:
  r=rows[d['id']]
  if op=='import':change(r,Path(d['path']))
  elif op=='edit':note=edit(r,d['boxes'])
  elif op=='reject':r.update(status='반려',approved=False,group='')
  elif op=='approve':
   group=d['group'].strip()
   if not group or not r.get('eligible') or not r['edited']:raise ValueError('같은 제품의 그룹명과 수정본이 필요합니다')
   if signature(r['output'])!=r['sig']:raise ValueError('결과 변경 · 잠시 후 새로고침')
   verify_approval(r)
   preserve_source(r)
   r.update(approved=True,status='승인 · '+mode,group=group,mode=mode)
  else:raise ValueError(op)
 if op!="scan" or not index.exists() or load(index)!=list(rows.values()):dump(index,list(rows.values()))
 approved=[r for r in rows.values() if r.get('approved')]
 if op in ('approve','reject','import','edit','scan','bulkDone'):
  key=hashlib.sha256(json.dumps([(r['id'],r['group'],r['editedHash'],r.get('mode')) for r in approved]).encode()).hexdigest()
  state=home/'active_set.json'
  if not state.exists() or load(state)!=key:
   try:note+=' '+personal67.train(home,sets68.combined(home,approved))
   except Exception as err:
    (home/'catalog.json').unlink(missing_ok=True)
    return '승인 저장됨 · 학습 실패 '+str(err)
   dump(state,key)
 pending=sum('대기' in r['status'] for r in rows.values())
 total=sum(not r.get('duplicateOf') or Path(r['output']).exists() for r in rows.values())
 return f'학습센터 · 기준 {total}장 / 검토 {pending} / 승인 {len(approved)} / 확인 필요 {errors} '+note
def locked(op,d):
 home.mkdir(exist_ok=True,parents=True)
 with (home/'lock').open('a+b') as f:
  deadline=time.monotonic()+(180 if op=='attach' else 3)
  while True:
   try:
    f.seek(0)
    msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,1)
    break
   except PermissionError:
    if time.monotonic()>=deadline:raise
    time.sleep(.25)
  return task(op,d)
def capture(root,log):
 try:log(locked('attach',dict(root=str(root))))
 except Exception as e:log('학습 등록 오류 '+str(e))
if __name__=='__main__':
 try:print(locked(sys.argv[1],load(sys.argv[2]) if len(sys.argv)>2 else {}))
 except Exception as e:print('확인 필요 · '+str(e));sys.exit(1)

