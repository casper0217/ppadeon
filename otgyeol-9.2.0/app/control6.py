from pathlib import Path
from PIL import Image,ImageOps,ImageChops,ImageDraw
import numpy as np,cv2 as cv,re,json,struct
from qa import inside

def folder(root,src):
 return root/'편집기록'/src.parent.parent.name/src.stem

def exportcheck(p,im,ext):
 if ext in ('png','preview'):
  with Image.open(p) as a:
   if a.mode!='RGBA' or any(ImageChops.difference(a.getchannel(c),im.getchannel(c)).getbbox() for c in 'RGBA'):raise ValueError('PNG 픽셀 차이')
 elif ext=='psd':
  n=im.width*im.height
  with p.open('rb') as f:
   f.seek(26)
   for _ in range(2):f.seek(struct.unpack('>I',f.read(4))[0],1)
   f.seek(8,1)
   pad=(n%2 if struct.unpack('>h',f.read(2))[0]==-2 else 0)
   f.seek(-8*n-14-pad,2)
   for layer in (True,False):
    if not layer and pad:f.read(1)
    if not layer and f.read(6)!=bytes(6):raise ValueError('PSD 압축 형식')
    for c in 'RGBA':
     if layer and f.read(2)!=bytes(2):raise ValueError('PSD 채널 압축')
     if f.read(n)!=im.getchannel(c).tobytes():raise ValueError('PSD 채널 불일치 '+c)
 else:
  with Image.open(p) as a:
   expected=Image.new('RGB',im.size,'white');expected.paste(im,mask=im.getchannel('A'))
   diff=ImageChops.difference(a.convert('RGB'),expected)
   if np.mean(np.asarray(diff))>4:raise ValueError('JPG 합성 차이 초과')

def maxdiff(raw,im):
 r,g,b=ImageChops.difference(raw,im).split()
 return ImageChops.lighter(r,ImageChops.lighter(g,b))

def logedit(root,src,im,matte,item):
 dst=folder(root,src);dst.mkdir(parents=True,exist_ok=True)
 with Image.open(src) as f:raw=__import__('landscape912').upright(f).convert('RGB')
 w,h=im.size
 alpha=im.getchannel('A')
 arr=np.asarray(alpha);base=np.asarray(matte)
 count={};flags=[];maps=[]
 for tag,mask in [('알파감소',ImageChops.subtract(matte,alpha)),('알파증가',ImageChops.subtract(alpha,matte)),('RGB변경',maxdiff(raw,im.convert('RGB')))]:
  z=np.asarray(mask)>0
  count[tag]=int(z.sum())
  maps.append(mask.point(lambda x:min(x*5,255)))
 Image.merge('RGB',maps).save(dst/'changes.png',compress_level=1)
 thumb=im.copy();thumb.thumbnail((720,900))
 for key,color in [('black','#111111'),('gray','#949494'),('white','#ffffff')]:
  bg=Image.new('RGB',thumb.size,color);bg.paste(thumb,mask=thumb.getchannel('A'));bg.save(dst/(key+'.jpg'),quality=95)
 # Compare strongly supported interior, tolerating boundary motion.
 a=cv.resize(arr,(512,768));b=cv.resize(base,(512,768))
 loss=((cv.erode(b,np.ones((11,11),np.uint8))>230)&(a<40)).astype('uint8')
 for x,y,u,v,n in cv.connectedComponentsWithStats(loss)[2][1:]:
  if n>20:flags.append(f'내부 손실 후보 ({int((x+u/2)*w/512)}, {int((y+v/2)*h/768)})')
 # Detect original high-contrast details that disappear inside the retained garment.
 size=(800,1100)
 def edge(obj):
  return cv.Canny(np.array(obj.convert('L').resize(size)),55,130)
 core=cv.erode(cv.resize(arr,size),np.ones((15,15),np.uint8))>235
 missing=((edge(raw)>0)&core&(cv.dilate(edge(im),np.ones((13,13),np.uint8))==0)).astype('uint8')
 for x,y,u,v,n in cv.connectedComponentsWithStats(cv.dilate(missing,np.ones((5,5),np.uint8)))[2][1:]:
  if n>140:flags.append(f'원본 무늬 대조 ({int((x+u/2)*w/800)}, {int((y+v/2)*h/1100)})')
 item['evidence']=dict(count=count,flags=flags[:10])
 (dst/'changes.json').write_text(json.dumps(item['evidence'],ensure_ascii=False,indent=2),encoding='utf8')

def merge(i,reasons):
 reasons.extend(i.get('edgeWarnings',[]))
 import detect6
 reasons.extend(i.get('personal67',[]))
 reasons.extend(i.get('review66',{}).get('warnings',[]))
 reasons.extend(i.get('evidence',{}).get('flags',[]))
 if i.get('evidence'):i['checks']['상품 손실']='부분 검사 · 내부 알파 및 무늬'
 if '안감 합성 후보' in i.get('note',''):reasons.append('안감 후보 검토')
 if '보류' in i.get('note','') or '오류' in i.get('note',''):reasons.append('보정 보류·오류 확인')
 points=[];result=[]
 for reason in reasons:
  m=re.search(r'(핀 의심|핀 후보|외곽 파임) \((\d+), (\d+)\)',reason)
  if m:
   kind='핀 후보' if '핀' in m[1] else m[1];x,y=int(m[2]),int(m[3])
   if any(k==kind and (x-u)**2+(y-v)**2<=16**2 for k,u,v in points):continue
   points.append((kind,x,y));reason=f'{kind} ({x}, {y})'
  if reason not in result:result.append(reason)
 return result

def verified_history(i):
 rec=i.get('aligned_check') or {}
 out=i.get('outputs',{})
 meta=out.get('png') or out.get('preview') or {}
 pin=i.get('pin_review') or {}
 checks=i.get('checks',{})
 return (rec.get('verified') and rec.get('sha256') and rec['sha256']==meta.get('sha256')==pin.get('digest')
     and meta.get('state')=='성공' and not rec.get('warnings') and not rec.get('edits')
     and checks.get('프레임')=='통과' and checks.get('원본 대조')=='통과'
     and i.get('detail_review',{}).get('status')=='유지'
     and not any(i.get(k) for k in ('inspection_error','manual_change','edit_failed','partial_review','zipper_warning'))
     and not i.get('review66',{}).get('changed'))

def caution_reasons(i):
 from review9 import evidence
 audit=evidence(i)
 reasons=list(i.get('aligned_check',{}).get('advice',[]))
 reasons.extend(i.get('inspection8',{}).get('advice',[]))
 verified=verified_history(i) or bool(audit)
 if verified:
  reasons=[r for r in reasons if not r.startswith(('원본에서도 같은 직선','원본 소매와 대조했을 때 바깥으로 이어지는 뚜렷한 원단 손실은 없었습니다.','고리 제거 후 목 중앙에 솟은 철사 형태가 없습니다.'))]
 if audit and any('허리 중앙' in h for h in audit['history']):
  reasons=[r for r in reasons if r!='허리 중앙은 연속적입니다. 양쪽 끝 마감을 확인하세요.']
 events=i.get('review66',{}).get('events',[])
 completed=bool(audit and (audit['resolved'] and len(events)==2 and events[0] in audit['resolved'][0] or events and all(re.fullmatch(r'(어깨|소매) · 좌우 평균 높이 차이 [0-9.]+ → [0-9.]+픽셀',e) for e in events)))
 if i.get('review66',{}).get('changed') and not completed:reasons.append('검수 중 자동 보정으로 이미지가 변경됐습니다.')
 if i['checks'].get('샘플 여백·비율')=='경고':reasons.append('여백 또는 비율이 샘플 기준과 다릅니다.')
 pattern=audit['pattern'] if audit else (i['pin_review'].get('pattern',[]) if verified else [])
 from reference12 import reference
 refs=reference(i)
 weak=sum(r.startswith('핀 근거 약함 · ') and r not in refs and r not in pattern for r in i.get('issues',[]))
 if weak:reasons.append(f'핀 후보 {weak}곳에서 핀 머리로 볼 만한 독립된 밝은 점을 확인하지 못했습니다. 표시 위치를 확대해 보세요.')
 reasons.extend(r for r in i.get('issues',[]) if r not in audit.get('resolved',[]) and r!='같은 제품의 다른 컷 확인' and not r.startswith('핀 근거 약함 · '))
 parts=[p for p in i.get('note','').split(' · ') if any(k in p for k in ('복원','보정','잔상','자동 대칭','핀 후보','옷걸이 제거'))]
 # Routine work alone is not an unresolved warning after a complete check.
 checks=i.get('checks',{})
 if (checks.get('프레임')=='통과' and checks.get('원본 대조')=='통과'
     and i.get('detail_review',{}).get('status')=='유지'
     and not i.get('inspection_error') and not i.get('manual_change')):
  parts=[p for p in parts if not re.fullmatch(r'(?:밝은 테두리 [0-9]+픽셀 보정 확인|밝은 배경 잔상 [0-9]+픽셀 정리 확인|분리 잔상 정리|(?:8[.]2 )?경계 보정 [0-9]+픽셀|누끼 전 옷걸이 제거|자동 대칭)',p)]
 if audit:
  if any('목선 재검사' in h for h in audit['history']):parts=[p for p in parts if p!='목선 잔여 흰 선 재보정']
  if any('소매 재분리' in h for h in audit['history']):parts=[p for p in parts if p not in events]
  if any('허리 중앙' in h for h in audit['history']):
   parts=[p for p in parts if not re.fullmatch(r'누끼 전 집게 2곳 보정|허리 밴딩 복원|끈 핀 후보 [0-9]+곳 복원 확인( [(][0-9]+,[0-9]+[)])+|허리끈 투명도 복원 [0-9]+픽셀',p)]
 if verified and i.get('pin_review',{}).get('loop') and (not audit or audit['digest']==i['pin_review'].get('digest')):
  parts=[p for p in parts if p not in ('밑단 지퍼 고리 복원','지퍼 손잡이 보정')]
 if audit.get('metal'):
  parts=[p for p in parts if p!='밑단 아래로 드러난 지퍼 금속 부분을 원본에서 복원했습니다.']
 parts=[p for p in parts if p not in refs]
 reasons=[r for r in reasons if r not in refs]
 if parts:reasons.append('관련 편집 기록 · '+' · '.join(parts))
 return list(dict.fromkeys(reasons))

def decision(i,missing):
 row=i['row']
 if row[3]=='분류만':return '검사 미실시',[]
 if row[3]!='성공':return '처리 실패',[i.get('error') or row[3]]
 issues=i.get('issues',[])
 if i.get('edit_failed') or '투명 결과' in issues:return '편집 실패',issues or ['상품 손실']
 note=i.get('note','')
 alerts=list(missing)
 if i.get('inspection_error'):alerts.append(str(i['inspection_error']))
 if row[4]:alerts.append(row[4])
 if i['checks'].get('프레임')=='경고':alerts.append('화면 경계 접촉')
 if '핀 후보 불확실' in note or '핀 위치 확인' in note:alerts.append('끈 핀 판정 불확실')
 if '집게' in note and '집게 2곳 보정' not in note:alerts.append('집게 제거 미확인')
 info={'사선·비대칭 구도 확인','같은 제품의 다른 컷 확인','복원부 확대 확인','원단 복원 위치 확인','목 안쪽 옷걸이·라벨 확인'}
 if '집게 2곳 보정' in note:info.add('허리선·집게 경계 확인')
 if not any(k in note for k in ('오류','보류','반전 복원','원단 합성')):info.add('원단 복원 결과 확인')
 from review9 import evidence
 info.update(evidence(i).get('resolved',[]))
 alerts.extend(reason for reason in issues if reason not in info and not reason.startswith('핀 근거 약함 · '))
 if alerts:return '확인 필요',list(dict.fromkeys(alerts))
 if caution_reasons(i):
  return '주의',[]
 return '정상',[]

def grade(i,missing):
 return decision(i,missing)[0]

def gallery(root,items):
 import review66, review_axes
 review66.history(root,items)
 from html import escape
 from urllib.parse import quote
 def url(p):return quote(p.resolve().relative_to(root.resolve()).as_posix())
 page=['''<!doctype html><meta charset=utf-8><title>옷결 9.1.1 검수</title><style>body{margin:3%;font:16px/1.55 Malgun Gothic;background:#eef2f4;color:#16303a}article,header{background:white;padding:20px;margin-bottom:18px}header{position:sticky;top:0}main{display:flex;gap:1%}a{color:#006857;flex:1}img{width:100%;max-height:470px;object-fit:contain}button,select{font:inherit;padding:5px}strong{color:#ae4528}</style><header><b>옷결 9.1.1 · 제품 검수</b>　<a href="분류검토.html">제품 분류 확인</a>　<a href="제품검수.html">확대 비교</a>　<a href="오류이력.csv">오류 이력</a>　<a href="반복오류.json">반복 오류</a>　<button onclick="save()">검토 기록 저장</button>　<input type=file onchange="load(this)"><br>위치 표시는 빨간 원이 핀 후보, 주황 상자가 원단 확인 구역입니다. 변경 지도에서 빨강은 알파 감소, 초록은 증가, 파랑은 RGB 변화입니다. 작업자 판단은 JSON 파일로 저장하고 다시 불러올 수 있습니다.</header>''']
 if (root/'원단대조.html').is_file():
  page[0]=page[0].replace('<a href="분류검토.html">','<a href="원단대조.html">원단 대조</a>　<a href="분류검토.html">')
 page.append(review_axes.header(items))
 for i in sorted(items,key=lambda q:('처리 실패','편집 실패','확인 필요','제한 검수','주의','정상','검사 미실시').index(q.get('status',{}).get('검사 결과',grade(q,[])))):
  if not i.get('source'):continue
  src=inside(root,i['source']);d=folder(root,src)
  page.append(review_axes.card(i)+('<span>API 정밀검수 · '+escape(i['api_review']['status'])+'</span>　' if i.get('api_review') else '')+'<strong>'+escape(i.get('status',{}).get('검사 결과',grade(i,[])))+'</strong> '+escape(i['row'][0]+' / '+src.name)+' <select data-key="'+escape(i.get('review_axes',{}).get('key',i['source']))+'"><option>대기</option><option>승인</option><option>반려</option><option>보류</option></select><p>'+escape(' · '.join(filter(None,i.get('blocking_reasons') or i.get('issues',[]))))+'</p><main>')
  if i.get('manual_change') or i.get('status',{}).get('검사 결과') in ('처리 실패','편집 실패','검사 미실시'):
   page[-1]=page[-1].replace('<option>승인</option>','<option disabled>승인</option>')
  out=i.get('outputs',{})
  png=out.get('png') or out.get('jpg') or out.get('preview',{})
  if png.get('path') and png.get('state')=='성공':
   final=inside(root,png['path'])
   if final.is_file():page.append(f'<a href="{url(final)}">최종 이미지<img loading="lazy" src="{url(final)}"></a>')
  api=i.get('api_review',{})
  if api.get('local_conflict'):
   page.append('</main><p>API 통과 · 별도 로컬 경고 '+escape(' / '.join(api['local_conflict']))+'</p><main>')
  if api.get('checks'):
   page.append('</main><details><summary>'+escape(api.get('model','')+' · 항목별 근거')+'</summary>'+''.join('<p>'+escape(title+' · '+entry['status']+' · '+entry['reason'])+'</p>' for title,entry in api['checks'].items())+'</details><main>')
  record=i.get('review66',{})
  if record:
   notes=record.get('initial_issues',[])+record.get('events',[])
   if notes:page.append('</main><p>최초 진단 및 조치 · '+escape(' · '.join(notes))+'</p><main>')
  for label,p in [('원본',src),('최초',d/'최초.png'),('학습 전',d/'학습전.png'),('위치 표시',d/'위치.png'),('검정',d/'black.jpg'),('회색',d/'gray.jpg'),('흰색',d/'white.jpg'),('변경 지도',d/'changes.png')]:
   if p.is_file():page.append(f'<a href="{url(p)}">{label}<img loading="lazy" src="{url(p)}"></a>')
  page.append('</main>')
  for ext,meta in i.get('outputs',{}).items():
   if ext!='preview' and meta.get('state')=='성공':page.append(f'<a href="{url(inside(root,meta["path"]))}">{ext.upper()} 열기</a>　')
  for png in sorted(d.glob('candidate*.png')):page.append(f'<a href="{url(png)}">{escape(png.stem[9:])} 후보 PNG</a>　')
  for f in sorted(d.glob('candidate*.jpg')):page.append(f'<a href="{url(f)}">보류 후보 · 왼쪽 편집 전 / 오른쪽 제안<img loading="lazy" src="{url(f)}"></a>')
  page.append('</article>')
 page.append('''<script>const rows=[...document.querySelectorAll('select')];function save(){const a=document.createElement('a');a.download='review.json';a.href=URL.createObjectURL(new Blob([JSON.stringify(Object.fromEntries(rows.map(r=>[r.dataset.key,r.value])))]));a.click()}async function load(e){const data=JSON.parse(await e.files[0].text());let miss=0;for(let r of rows){const v=data[r.dataset.key];if(!v)miss++;r.value=(v==='승인'&&r.options[1].disabled)?'대기':['승인','반려','보류'].includes(v)?v:'대기'}if(miss)alert('기록 없음 또는 파일·기준 불일치 '+miss+'장 · 대기 유지')}</script>''')
 (root/'검수센터.html').write_text(''.join(page),encoding='utf8')

def propose(root,src,im,out,label):
 d=folder(root,src);d.mkdir(parents=True,exist_ok=True)
 box=ImageChops.difference(im.convert('RGB'),out.convert('RGB')).getbbox()
 if not box:box=ImageChops.difference(im.getchannel('A'),out.getchannel('A')).getbbox()
 if not box:return
 x,y,r,b=box;box=max(0,x-50),max(0,y-50),min(im.width,r+50),min(im.height,b+50)
 p=im.crop(box);q=out.crop(box)
 for a in (p,q):a.thumbnail((880,720))
 sheet=Image.new('RGB',(p.width*2,p.height),'white')
 sheet.paste(p,mask=p.getchannel('A'));sheet.paste(q,(p.width,0),q.getchannel('A'))
 sheet.save(d/('candidate'+label+'.jpg'),quality=96)
 out.save(d/('candidate'+label+'.png'),compress_level=1)

def protect(im):
 a=np.array(im.resize((240,320)))
 both=(a[:,:,3]>230)&(a[:,::-1,3]>230)
 diff=np.abs(a[:,:,:3].astype('f')-a[:,::-1,:3]).mean(2)
 return np.count_nonzero((diff>65)&both)>.025*max(1,both.sum())

def edge(im):
 # Only soften bright fringe of dark material in narrow semi-transparent bands.
 a=np.array(im);alpha=a[:,:,3];g=cv.cvtColor(a,cv.COLOR_RGBA2GRAY)
 dark=(alpha>245)&(g<85)
 k=np.ones((5,5),np.uint8)
 valid=(alpha>18)&(alpha<195)&(g>140)&(cv.dilate(dark.astype('uint8'),k)>0)
 if not valid.any():return im,0
 weight=cv.blur(dark.astype('f'),(5,5))[valid]
 for c in range(3):
  v=a[:,:,c]
  target=cv.blur(v*dark.astype('f'),(5,5))[valid]/np.maximum(weight,.001)
  v[valid]=np.clip(.55*v[valid]+.45*target,0,255)
 out=Image.fromarray(a);out.info.update(im.info)
 return out,int(valid.sum())

def cross(root,items):
 # Match distinctive local structures only within an already grouped product.
 import detect6
 from collections import defaultdict
 groups=defaultdict(list)
 for i in items:
  if i.get('source') and i['row'][3]=='성공':groups[i['row'][0]].append(i)
 for rows in groups.values():
  if len(rows)<2:continue
  orb=cv.ORB_create(nfeatures=1200)
  feats=[]
  for i in rows:
   with Image.open(inside(root,i['source'])) as f:
    pic=__import__('landscape912').upright(f).convert('L');pic.thumbnail((840,1100))
    feats.append(orb.detectAndCompute(np.array(pic),None)[1])
  for j,i in enumerate(rows):
   if feats[j] is None:continue
   matches={}
   for k,q in enumerate(rows):
    if k==j or feats[k] is None:continue
    pairs=cv.BFMatcher(cv.NORM_HAMMING,crossCheck=True).match(feats[j],feats[k])
    matches[q['row'][1]]=sum(m.distance<39 for m in pairs)
   i['cross_matches']=matches
   if matches and max(matches.values())<5:i.setdefault('group_alerts',[]).append('동일 제품 공통 특징 부족 · 분류 검토')
