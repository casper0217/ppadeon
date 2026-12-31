"""Link each finished edit to its original and other views without sending photos."""
from pathlib import Path
from urllib.parse import quote
from html import escape
from qa import inside,atomic
from PIL import Image,ImageOps
import re

def render(root,items):
    groups={}
    for i in items:
        if i.get('source'):groups.setdefault(i['row'][0],[]).append(i)
    def link(path):
        return quote(path.relative_to(root).as_posix())
    page=['''<!doctype html><html lang="ko"><meta charset="utf-8"><title>옷결 · 원단 대조</title>
<style>
body{background:#edf2f5;color:#143338;margin:0;font:15px/1.6 "Malgun Gothic",sans-serif}header{position:sticky;top:0;z-index:2;background:#16383d;color:white;padding:15px 4vw}button,select{font:inherit;cursor:pointer;border-radius:6px;border:0;padding:6px 13px;margin:3px;background:white;color:#143338}header a{color:white}article{margin:2vw auto;width:min(94vw,1500px);background:white;border-radius:18px;padding:18px;box-sizing:border-box}h2{margin:0}section{display:grid;grid-template-columns:1fr 1fr;gap:12px}figure{margin:0}div.pic{height:clamp(300px,60vh,800px);overflow:hidden;background:var(--bg,#596674);position:relative}img{width:100%;height:100%;object-fit:contain}div.pic img{position:absolute;transform-origin:0 0;pointer-events:none}.refs{display:flex;gap:16px;flex-wrap:wrap}.refs img{width:95px;height:105px;vertical-align:middle}a{color:#106c65;text-decoration:none}strong{color:#9a4d26}details{margin:10px 0}small{color:#53616b}
</style><header><b>옷결 9.1.1　 원단 대조</b>　<a href="검수센터.html">검수센터</a>　배경
<button onclick="bg('#111')">검정</button><button onclick="bg('#596674')">회색</button><button onclick="bg('#fff')">흰색</button>　<select onchange="show(this.value)">''']
    sections=[]
    for group,items in groups.items():
        edits=[i for i in items if (i.get('outputs',{}).get('png') or i.get('outputs',{}).get('preview',{})).get('state')=='성공']
        if not edits:continue
        page.append(f'<option value="{len(sections)}">{escape(group)}</option>')
        refs=''.join(f'<a target="_blank" href="{link(path)}"><img loading="lazy" src="{link(path)}">{escape(i["row"][2])} ↗</a>' for i in items for path in [inside(root,i["source"])])
        out=[f'<article hidden><h2>{escape(group)}</h2><p>같은 제품의 사진을 열어 장식과 봉제선을 확인하세요.</p><div class="refs">{refs}</div>']
        for i in edits:
            original=inside(root,i['source'])
            saved=inside(root,(i['outputs'].get('png') or i['outputs']['preview'])['path'])
            with Image.open(saved) as im:w,h=im.size
            rec=i.get('fabric901') or i.get('repair853',{})
            out.append(f'<main><h3>{escape(i["row"][2])}　{escape(original.name)}　<strong>{escape(i.get("status",{}).get("검사 결과","확인 전"))}</strong></h3>')
            out.append('<button onclick="zoom(this,0,0,0)">전체</button>')
            areas=list(rec.get('regions',[]))
            if group.endswith('민소매'):
                with Image.open(saved) as im:
                    box=im.getchannel('A').getbbox()
                if box:
                    areas.extend([['왼쪽 목선',int(.38*w),box[1]+int(.04*w)],['오른쪽 목선',int(.62*w),box[1]+int(.04*w)]])
            for name,x,y in areas:
                k=8 if name in ('암홀','옆선 부품','허리 집게','넥 라벨') else 3
                out.append(f'<button onclick="zoom(this,{int(x)/w},{int(y)/h},{k})">{escape(name)} · {int(x)}</button>')
            out.append('<section>')
            for p,label in [(original,'촬영 원본'),(saved,'누끼 결과')]:
                out.append(f'<figure><a href="{link(p)}" target="_blank">{label} ↗</a><div class="pic"><img loading="lazy" src="{link(p)}"></div></figure>')
            out.append('</section><small>사진을 누르면 같은 위치가 양쪽에서 확대됩니다. 확대 상태에서 다시 누르면 전체로 돌아갑니다.</small>')
            out.append('<p><b>보정 이력　</b>'+escape(' / '.join(rec.get('events',[])) or '추가 원단 보정 기록 없음')+'</p><details><summary>검수 기록 보기</summary>'+escape(' / '.join(i.get('review_reasons',[])) or '기록 없음')+'</details></main>')
        sections.append(''.join(out)+'</article>')
    page+=['</select></header>']+sections+['''<script>
function bg(c){document.body.style.setProperty('--bg',c)}
function show(k){document.querySelectorAll('article').forEach((a,i)=>a.hidden=i!=k);scrollTo(0,0)}
function zoom(b,x,y,z){let m=b.closest('main');m.dataset.zoom=z;for(let im of m.querySelectorAll('.pic img')){
let w=im.clientWidth,h=im.clientHeight,s=Math.min(w/im.naturalWidth,h/im.naturalHeight);
if(!z||!isFinite(s)){im.style.transform='none';continue}
let a=s*im.naturalWidth,d=s*im.naturalHeight,f=z*w/a;
im.style.transform='translate('+(w/2-f*((w-a)/2+a*x))+'px,'+(h/2-f*((h-d)/2+d*y))+'px) scale('+f+')'}}
for(let d of document.querySelectorAll('.pic'))d.onclick=e=>{let im=d.firstChild,w=d.clientWidth,h=d.clientHeight,s=Math.min(w/im.naturalWidth,h/im.naturalHeight);zoom(d,.5+(e.offsetX-w/2)/s/im.naturalWidth,.5+(e.offsetY-h/2)/s/im.naturalHeight,+d.closest('main').dataset.zoom?0:5)}
show(0)
</script></html>''']
    if sections:atomic(root/'원단대조.html',''.join(page))
    return len(sections)
