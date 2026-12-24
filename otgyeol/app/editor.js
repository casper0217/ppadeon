'use strict';
const $=id=>document.getElementById(id), all=q=>[...document.querySelectorAll(q)];
const icons={
help:'M22 12a10 10 0 1 1-20 0 10 10 0 1 1 20 0 M9 9a3 3 0 1 1 4.5 2.6Q12 12 12 14M12 17h.01',
save:'M12 3v12m-5-5 5 5 5-5M4 15v4q0 2 2 2h12q2 0 2-2v-4',
box:'M3 5h18v5H3zM5 10v10h14V10m-9 4h4',
plus:'M5 12h14M12 5v14',minus:'M5 12h14',close:'M6 6l12 12M6 18 18 6',
trash:'M4 6h16M9 6V3h6v3M6 6l1 15h10l1-15M10 10v7m4-7v7',
photo:'M3 5q0-2 2-2h14q2 0 2 2v14q0 2-2 2H5q-2 0-2-2zM3 17l6-6 5 5 3-3 4 4M16 6a2 2 0 1 0 0 4 2 2 0 1 0 0-4',
shield:'M12 2 4 5v7q0 6 8 10 8-4 8-10V5zM8 12l3 3 5-6',
undo:'M3 10h12a6 6 0 0 1 0 12h-4M8 5l-5 5 5 5',
redo:'M21 10H9a6 6 0 0 0 0 12h4m3-17 5 5-5 5',
split:'M12 2v20M9 5H3v14h6m6-14h6v14h-6',axis:'M12 2v3m0 3v3m0 3v3m0 3v2M8 6l-5 12h5zM16 6l5 12h-5z',
fit:'M9 4H4v5m11-5h5v5M4 15v5h5m6 0h5v-5',
tune:'M3 7h4m4 0h10M3 17h10m4 0h4M11 7a2 2 0 1 1-4 0 2 2 0 1 1 4 0M17 17a2 2 0 1 1-4 0 2 2 0 1 1 4 0',
brush:'M10 14 19 3q3-1 2 2L13 16M12 17q0 5-9 4c3-2 0-7 6-7q3 0 3 3z',
hand:'M7 12V5a1.5 1.5 0 0 1 3 0v6-8a1.5 1.5 0 0 1 3 0v8-7a1.5 1.5 0 0 1 3 0v7-5a1.5 1.5 0 0 1 3 0v9a7 7 0 0 1-12 5l-5-7q0-3 3-1l2 2z',
wind:'M3 8h9a3 3 0 1 0-3-3M2 12h17a2 2 0 1 0-2-2M5 16h9a3 3 0 1 1-3 3',
erase:'M4 17q-1-1 0-2L15 4q1-1 2 0l4 4q1 1 0 2L11 20H7zM9 10l7 6M11 20h10',
heal:'M4 14 14 4a4.25 4.25 0 0 1 6 6L10 20a4.25 4.25 0 0 1-6-6M9 9l6 6m-5-3h.1m2-2h.1m0 4h.1m2-2h.1',
stamp:'M4 20h16M3 17v-2q0-3 5-3 3 0 1-4a4 4 0 1 1 6 0q-2 4 1 4 5 0 5 3v2z',
grid:'M3 3h18v18H3zM3 9h18M3 15h18M9 3v18m6-18v18M3 3h6v6H3zM9 9h6v6H9zM15 15h6v6h-6z',
magic:'M12 4q0 8 8 8-8 0-8 9 0-9-9-9 9 0 9-8M20 2v5m-2.5-2.5h5M5 3v4M3 5h4',
check:'M21 12a9 9 0 1 1-9-9q2 0 3 .6M8 11l4 4 9-10',clock:'M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0M12 6v6l3 2'
};
function icon(k){return '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="'+icons[k]+'"/></svg>'}
all('[data-i]').forEach(b=>{b.insertAdjacentHTML('afterbegin',icon(b.dataset.i)); if(b.title)b.setAttribute('aria-label',b.title)});
const W=2000,H=3000,ed=$('edited'),paper=$('paper'),view=$('view'),mc=$('marks').getContext('2d');
const clamp=(x,a,b)=>Math.max(a,Math.min(b,x));
function canvas(w=W,h=H){let c=document.createElement('canvas');c.width=w;c.height=h;return c}
function toBlob(c,t='image/png'){return new Promise((ok,no)=>c.toBlob(b=>b?ok(b):no(Error('이미지 저장 실패')),t,.97))}
async function imageOf(src){let i=new Image();i.src=src;await i.decode();return i}
let items=[],cur=null,base=null,serial=0,uid=0,demo=[],working=false,locked=false,loading=false,notice,dirty=false;
let zoom=1,tx=0,ty=0,mode='after',line=false,split=.5,shade='#FFFFFF',grid=false,tool='pan',hand=false,donor=null,gesture=null,space=false;
const options=()=>({precision:$('precision').value,edge:$('edge').value,mode:$('cut').checked?'auto':'full',studio:+($('shoot').value==='studio'),pins:$('pins').value,neck:+$('neck').checked,s:+$('power').value/100,fit:+$('size').value/100});
let pinIndex=0;
const lens=document.createElement('div');
lens.id='pinCompare';lens.hidden=true;
lens.innerHTML='<div><img alt="고정핀 원본">원본</div><div><canvas width="96" height="96"></canvas>현재</div>';
$('pinBox').append(lens);
function pinPos([x,y,r]){let f=hand?1:cur.cfg.fit/.94;return [W/2+(x-W/2)*f,H/2+(y-H/2)*f,r*f]}
function pinStatus(){
 let studio=$('shoot').value==='studio';
 $('pinBox').hidden=!studio;
 $('neckLabel').textContent=studio?'옷걸이 · 허리 집게 보정':'흰 옷걸이 보정';
 $('fitHelp').textContent=studio?'옷 종류에 맞춰 크기와 여백을 맞춰요.':'배경을 지우고 상품을 중앙에 배치해요.';
 $('pins').disabled=!$('cut').checked;
 const d=cur?.data,n=d?.pins?.length||0;
 $('pinLine').hidden=!ready()||!d?.kind;
 $('pinText').textContent=cur?.cfg.pins==='off'?'고정핀 보정 꺼짐':!n?'감지한 핀 없음':n+(cur.cfg.pins==='review'?'곳 감지 · 원본 유지':'곳 메움');
 $('pinZoom').hidden=!n;
 $('pinZoom').textContent=pinIndex?'다음 핀 '+pinIndex+'/'+n:'위치 확대';
 lens.hidden=!pinIndex||!d?.pinPhotos?.[pinIndex-1]||!ready();
 if(!lens.hidden){
  let [x,y,r]=pinPos(d.pins[pinIndex-1]),k=r*3.35;
  lens.querySelector('img').src=d.pinPhotos[pinIndex-1];
  let c=lens.querySelector('canvas').getContext('2d');
  c.clearRect(0,0,96,96);c.drawImage(ed,x-k,y-k,k*2,k*2,0,0,96,96)
 }
}
$('pinZoom').onclick=()=>{
 if(!ready()||!cur.data.pins.length)return;
 let pins=cur.data.pins;
 let [x,y]=pinPos(pins[pinIndex%pins.length]);pinIndex=pinIndex%pins.length+1;
 setMode('after');zoom=8;fitView();
 let k=paper.getBoundingClientRect().width/W;
 tx=(W/2-x)*k;ty=(H/2-y)*k;fitView();pinStatus();
 toast('고정핀 '+pinIndex+' / '+pins.length+' · 화면 가운데를 확인하세요.')
};
$('shoot').onchange=()=>{pinStatus()};
function toast(s){$('toast').textContent=s;$('toast').hidden=false;clearTimeout(notice);notice=setTimeout(()=>$('toast').hidden=true,3500)}
function ready(){return cur?.state==='done' && !loading && !!base}
function update(){
 const ok=ready()&&!locked;
 $('inspect').disabled=!ok; $('remove').disabled=!cur||locked;$('save').disabled=!ok;$('batch').disabled=locked||!items.some(i=>i.state==='done')||items.some(i=>['pending','working'].includes(i.state));
 $('undo').disabled=!ok||!cur.actions.length;$('redo').disabled=!ok||!cur.redo.length;
 $('reset').disabled=$('undo').disabled;
 $('apply').disabled=locked||!cur||!['done','error'].includes(cur.state);
 $('applyAll').disabled=locked||!items.length||items.some(i=>['pending','working'].includes(i.state));
 $('neck').disabled=!$('cut').checked;pinStatus();
 $('count').textContent=items.length;$('filename').textContent=cur?cur.file.name:'사진을 추가해 주세요';
 $('dimensions').textContent=ok?cur.data.size.join(' × ')+' px':'';
 $('empty').hidden=!!cur;$('err').hidden=cur?.state!=='error';
 $('loading').hidden=!(cur && (['working','pending'].includes(cur.state)||loading));
 $('activity').textContent=loading?'편집 화면 준비 중':cur?.state==='pending'?'순서를 기다리는 중':cur?.cfg.precision==='C'&&cur.cfg.studio?'원본과 AI 경계를 대조하는 중':'외곽선과 대칭을 분석하는 중';
 paper.style.display=ready()?'block':'none';
 if(cur?.state==='error')$('why').textContent=cur.error;
 items.forEach(i=>{
  i.node.classList.toggle('current',i===cur);
  let el=i.node.querySelector('small'),bad=i.state==='error'||i.data?.warnings?.length>0,done=i.state==='done';
  el.className=bad?'warn':done?'ok':'';
  el.innerHTML=icon(bad?'help':done?'check':'clock')+({error:'다시 확인',pending:'대기 중',working:'보정 중',done:i.actions.length?'직접 수정':bad?'확인 필요':'보정 완료'})[i.state]
 });
 let r=$('report');
 r.querySelector('b').textContent=ready()?(cur.data.accurate?'C 정밀 · ':'')+'윤곽 차이　'+cur.data.score+'%':'자동 보정 안내';
 const info=cur?.data;
 const kindName={bottom:'하의',long:'긴 아우터',top:'짧은 상의'};
 r.querySelector('p').textContent=ready()?(info.warnings.join(' · ')|| (info.kind?kindName[info.kind]+' · '+(info.clips?'집게 '+info.clips+'곳 보정. 허리선을 확인하세요.':info.kind==='bottom'?'허리선을 확인하세요.':'목 안쪽, 소매와 밑단을 확인하세요.'):info.repaired?'목 안쪽을 메웠어요. 확대해서 원단과 박음질을 확인해 주세요.':info.alpha?'원본 투명 영역을 사용했어요.':'옷걸이, 택, 지퍼 끝은 확대해서 확인해 주세요.')):'사진을 추가하면 순서대로 보정해요. 원본 파일은 그대로 유지돼요.';
 r.title=ready()?'좌우 외곽을 겹쳐 어긋난 면적의 비율입니다. 자동 대칭 보정 전 '+cur.data.initial+'% · 직접 수정 전 수치입니다.':'';
}
function ranges(){
 for (let k of ['power','size','radius']){
  let el=$(k);$(k+'Val').textContent=el.value+(k==='radius'?' px':'%');
  el.style.setProperty('--at',100*(el.value-el.min)/(el.max-el.min)+'%')
 }
}
function readOptions(i){
 for(let k of ['sharp']){$(k).value=i[k];$(k+'Val').textContent=i[k]+'%'}
 $('precision').value=i.cfg.precision;$('edge').value=i.cfg.edge; $('cut').checked=i.cfg.mode==='auto';$('neck').checked=!!i.cfg.neck;
 $('shoot').value=i.cfg.studio?'studio':'wall';$('pins').value=i.cfg.pins;
 $('power').value=Math.round(i.cfg.s*100);$('size').value=Math.round(i.cfg.fit*100);ranges()
}
for(let k of ['power','size','radius'])$(k).oninput=ranges;
$('cut').onchange=update;
function fitView(){
 let k=Math.min((view.clientWidth-48)/W,(view.clientHeight-40)/H)*zoom;
 tx=clamp(tx,-W*k*.87,W*k*.87);ty=clamp(ty,-H*k*.87,H*k*.87);
 paper.style.width=W*k+'px';paper.style.height=H*k+'px';paper.style.transform='translate(calc(-50% + '+tx+'px),calc(-50% + '+ty+'px))';
 $('scale').textContent=Math.round(zoom*100)+'%';
}
new ResizeObserver(fitView).observe(view);
function resetView(){zoom=1;tx=ty=0;pinIndex=0;lens.hidden=true;fitView()}
function changeZoom(amount,dx=0,dy=0){
 let old=zoom;zoom=clamp(zoom*amount,.55,10);tx=dx+(tx-dx)*zoom/old;ty=dy+(ty-dy)*zoom/old;fitView()
}
$('fit').onclick=$('scale').onclick=resetView;
$('plus').onclick=()=>changeZoom(1.3);$('minus').onclick=()=>changeZoom(1/1.3);
view.onwheel=e=>{if(!ready())return;e.preventDefault();let b=view.getBoundingClientRect();changeZoom(e.deltaY<0?1.14:1/1.14,e.clientX-b.x-b.width/2,e.clientY-b.y-b.height/2)};
function setMode(s){
 mode=s;$('before').hidden=s==='after';$('divider').hidden=s!=='split';$('mid').hidden=!line;
 $('before').style.clipPath=s==='split'?'inset(0 '+(100-split*100)+'% 0 0)':'';
 $('divider').style.left=split*100+'%';all('[data-mode]').forEach(b=>b.classList.toggle('on',b.dataset.mode===s));
 paper.style.cursor=mode==='split'?'ew-resize':tool==='pan'||mode==='before'?'grab':'crosshair';
 $('cursor').hidden=true;
}
all('[data-mode]').forEach(b=>b.onclick=()=>setMode(b.dataset.mode));
$('axis').onclick=()=>{line=!line;$('axis').setAttribute('aria-pressed',line);setMode(mode)};
function background(c,check=false){
 shade=c.toUpperCase();grid=check;paper.classList.toggle('grid',grid);paper.style.backgroundColor=grid?'':shade;
 $('hex').value=shade;$('color').value=shade;$('checker').classList.toggle('on',grid);
 all('#colors button').forEach(b=>b.classList.toggle('on',!grid&&b.title===shade))
}
for(let col of ['#E9E9E9','#FFFFFF','#F5F2EB','#CAD5DF','#8C9395','#344547','#171A1D']){
 let b=document.createElement('button');b.style.background=col;b.title=col;b.setAttribute('aria-label',col);b.onclick=()=>background(col);$('colors').append(b)
}
$('color').oninput=e=>background(e.target.value);
$('hex').onchange=e=>{let c=e.target.value.trim().replace(/^#/,'');if(/^[a-f0-9]{6}$/i.test(c))background('#'+c);else e.target.value=shade};
$('hex').onkeydown=e=>{if(e.key==='Enter')e.target.blur()};
$('checker').onclick=()=>background(shade,!grid);
function makeItem(f){
 const i={file:f,id:++uid,state:'pending',sharp:0,cfg:options(),actions:[],redo:[],node:document.createElement('button')};
 let row=i.node;row.className='item';row.innerHTML='<img alt=""><div><strong></strong><small></small></div>';
 row.onclick=()=>select(i);row.title=f.name;row.querySelector('strong').textContent=(f.sample?'예제 · ':'')+f.name;
 i.thumb=URL.createObjectURL(f);row.querySelector('img').src=i.thumb;
 $('list').append(row);items.push(i);return i
}
function addFiles(files){
 if(locked)return;
 let group=[...files].filter(f=>/\.(jpg|jpeg|webp|png)$/i.test(f.name));
 if(!group.length)return toast('JPG, PNG, WEBP 파일을 선택해 주세요.');
 if(group.length!==files.length)toast('지원하지 않는 형식은 제외했어요.');
 if(items.length&&items.every(i=>i.demo&&!i.actions.length)&&!files[0]?.sample){
  for(let i of items){i.node.remove();URL.revokeObjectURL(i.thumb)}items=[];cur=null;
 }
 let first;
 for(let f of group){let i=makeItem(f);i.demo=!!f.sample;first??=i}
 if(!first.demo&&$("order").value==="early")tab(true);
 select(first);pump()
}
async function api(url,body){
 if(body instanceof File){
   try{body=await body.arrayBuffer()}
   catch{throw Error('원본을 읽을 수 없어요. 파일 위치를 확인하고 사진을 다시 추가해 주세요.')}
 }
 let r;
 for(let delay of [0,700,2000]){
   if(delay)await new Promise(resolve=>setTimeout(resolve,delay));
   try{r=await fetch(url,{method:'POST',headers:{'X-Editor':'1'},body});break}
   catch(e){if(delay===2000)throw Error('연결이 끊겼어요. Otgyeol.exe를 다시 실행한 뒤 새 창에 사진을 추가해 주세요.')}
 }
 if(!r.ok)throw Error((await r.json()).error||'처리할 수 없어요.');return r
}
async function pump(){
 if(working)return;
 working=true;let i;
 while((i=items.find(t=>t.state==='pending'))){
  i.state='working';update();
  try{
   if(i.file.size>64*1024*1024)throw Error('파일당 최대 64 MB까지 지원해요.');
   let r=await api('edit?'+new URLSearchParams({...i.cfg,fit:.94}),i.file);
   i.data=await r.json();i.state='done';if(!i.demo)dirty=true
  }catch(e){i.state='error';i.error=e.message==='Failed to fetch'?'편집기에 다시 연결할 수 없어요. 프로그램을 다시 열어 주세요.':e.message}
  if(i===cur)await display(i);
  else update()
 }
 working=false;update()
}
async function decode(i){
 let [rgb,mask]=await Promise.all([imageOf(i.data.rgb),imageOf(i.data.mask)]);
 let layer=canvas(),ctx=layer.getContext('2d',{willReadFrequently:true});
 ctx.drawImage(mask,0,0);
 let im=ctx.getImageData(0,0,W,H),a=im.data;
 for(let j=0;j<a.length;j+=4)a[j+3]=a[j];
 ctx.putImageData(im,0,0);ctx.globalCompositeOperation='source-in';ctx.drawImage(rgb,0,0);
 return {rgb,layer,raw:i.data.raw?await imageOf(i.data.raw):layer}
}
async function display(i){
 let id=++serial;loading=false;base=null;pinIndex=0;
 if(i?.state!=='done'){update();return}
 loading=true;update();
 try{
  let b=await decode(i);if(id!==serial||i!==cur)return;
  base=b;$('before').src=i.data.before;render(ed,i,b);loading=false;update();fitView()
 }catch(e){if(id===serial){loading=false;i.state='error';i.error='이미지를 표시할 수 없어요. 다시 시도해 주세요.';update()}}
}
function select(i){
 if(locked||gesture)return;
 cur=i;donor=null;resetView();setMode('after');if(i){readOptions(i);i.node.scrollIntoView({block:'nearest'})}
 return display(i)
}
const changed=(i,c)=>Object.keys(c).some(k=>k!=='fit'&&i.cfg[k]!==c[k]);
function processSet(group){
 if(!group.length||locked||gesture)return;
 if(group.some(i=>i.actions.length&&changed(i,options()))&&!confirm('다시 보정하면 해당 사진의 부분 수정이 초기화돼요. 계속할까요?'))return;
 const choice=options();

 group.forEach(i=>{i.sharp=+$('sharp').value;
 if(changed(i,choice)){i.actions=[];i.redo=[]}
 if(i.state==='done'&&!changed(i,choice)){i.cfg={...choice};dirty=true;return}
 i.data=null;i.state='pending';i.cfg={...choice}});
 resetView();setMode('after');display(cur);pump()
}
$('apply').onclick=$('retry').onclick=()=>processSet([cur]);$('applyAll').onclick=()=>processSet(items);
$('remove').onclick=()=>{
 if(!cur||locked||gesture)return;
 if(cur.actions.length&&!confirm('부분 수정 내용도 목록에서 지워져요. 원본은 유지돼요. 계속할까요?'))return;
 let k=items.indexOf(cur);items.splice(k,1);cur.node.remove();URL.revokeObjectURL(cur.thumb);
 select(items[k]||items[k-1]||null);if(!items.length)dirty=false;
};
$('add').onclick=$('open').onclick=()=>$('files').click();
$('files').onchange=e=>{if(e.target.files.length)addFiles(e.target.files);e.target.value=''};
window.ondragover=e=>{e.preventDefault();if(!locked)$('drop').hidden=false};
window.ondragleave=e=>{if(!e.relatedTarget)$('drop').hidden=true};
window.ondrop=e=>{e.preventDefault();$('drop').hidden=true;if(e.dataTransfer.files.length)addFiles(e.dataTransfer.files)};
async function examples(automatic=false){
 if(locked)return;
 if(items.some(i=>i.demo))return select(items.find(i=>i.demo));
 let files=[];
 for(let n of demo){let r=await fetch('demo/'+n);if(!r.ok)continue;
 let f=new File([await r.blob()],n,{type:'image/jpeg'});f.sample=true;files.push(f)}
 if(files.length&&(!automatic||!items.length)&&!items.some(i=>i.demo))addFiles(files)
}
$('samples').onclick=()=>examples(false);

const tips={pan:'드래그해서 이동하고 마우스 휠로 확대하세요.',push:'바꾸고 싶은 방향으로 가볍게 끌어 주세요. 한 번에 움직일 수 있는 거리를 작게 제한했어요.',erase:'옷 바깥에 남은 배경이나 택을 지우세요. 투명 확인을 켜면 경계가 잘 보여요.',restore:'잘려 나간 원단이나 지퍼 위를 칠해 누끼 전의 사진에서 복원해요.',heal:'옷 안쪽에 남은 옷걸이와 얼룩을 짧게 칠하세요. 주변 원단으로 메워요.',clone:'먼저 복사할 원단을 클릭하고, 옮길 곳을 칠하세요. Alt를 누른 채 클릭하면 다시 지정해요.'};
function pick(t){
 tool=t;donor=null;mc.clearRect(0,0,W,H);
 all('[data-tool]').forEach(b=>b.classList.toggle('on',b.dataset.tool===t));
 $('toolTip').textContent=tips[t];$('source').hidden=t!=='clone';setMode('after')
}
function tab(manual){
 if(locked||gesture)return;
 hand=manual;$('handBox').hidden=!manual;$('autoBox').hidden=manual;
 $('handTab').classList.toggle('active',manual);$('autoTab').classList.toggle('active',!manual);
 $('options').scrollTop=0;pick('pan')
 if(ready()){render(ed,cur,base);setMode('after');fitView()}
 $('flowHint').textContent=$('order').value==='early'?'대칭을 맞춘 사진입니다. 다음 단계에서 누끼와 원단 보정을 적용해요.':'누끼와 목 복원 이후의 사진입니다.'
}
$('handTab').onclick=()=>tab(true);$('autoTab').onclick=()=>tab(false);
all('[data-tool]').forEach(b=>b.onclick=()=>{if(!locked&&!gesture)pick(b.dataset.tool)});
$('source').onclick=()=>pick('clone');
function bounds(a,pad=6){
 let left=W,top=H,right=0,bottom=0;
 for(let [x,y] of a.pts){left=Math.min(left,x);top=Math.min(top,y);right=Math.max(right,x);bottom=Math.max(bottom,y)}
 const r=a.r+pad,x=Math.max(0,Math.floor(left-r)),y=Math.max(0,Math.floor(top-r));
 return [x,y,Math.min(W,Math.ceil(right+r))-x,Math.min(H,Math.ceil(bottom+r))-y]
}
function paintPath(c,pts,r,colour){
 c.strokeStyle=c.fillStyle=colour;c.lineCap='round';c.lineJoin='round';c.lineWidth=r*2;
 c.beginPath();c.arc(...pts[0],r,0,Math.PI*2);c.fill();
 if(pts.length===1)return;
 c.beginPath();c.moveTo(...pts[0]);for(let p of pts.slice(1))c.lineTo(...p);c.stroke()
}
function liquify(ctx,a){
 const [cx,cy]=a.pts[0],[ex,ey]=a.pts.at(-1),r=a.r;
 let dx=ex-cx,dy=ey-cy;
 let ratio=Math.min(.68,.14*r/Math.max(1,Math.hypot(dx,dy)));dx*=ratio;dy*=ratio;
 const [x,y,w,h]=bounds({...a,pts:[[cx,cy]]},Math.ceil(r*.15)+3);
 let orig=ctx.getImageData(x,y,w,h),target=new ImageData(new Uint8ClampedArray(orig.data),w,h),src=orig.data,dst=target.data;
 for(let i=0;i<h;i++)for(let j=0;j<w;j++){
  let u=((j+x-cx)**2+(i+y-cy)**2)/(r*r);if(u>=1)continue;
  let amount=(1-u)**2,fx=clamp(j-dx*amount,0,w-1.001),fy=clamp(i-dy*amount,0,h-1.001);
  let ix=Math.floor(fx),iy=Math.floor(fy),sx=fx-ix,sy=fy-iy,t=(iy*w+ix)*4,k=(i*w+j)*4;
  for(let ch=0;ch<4;ch++,t++)dst[k+ch]=(src[t]*(1-sx)+src[t+4]*sx)*(1-sy)+(src[t+4*w]*(1-sx)+src[t+4*w+4]*sx)*sy
 }
 ctx.putImageData(target,x,y)
}
function applyStroke(ctx,a,b){
 if(a.tool.startsWith("pen"))return penApply(ctx,a,b);
 if(a.tool==='heal'){ctx.putImageData(a.patch,a.x,a.y);return}
 if(a.tool==='push'){liquify(ctx,a);return}
 let [x,y,w,h]=bounds(a);
 let brush=canvas(w,h),bc=brush.getContext('2d');
 bc.translate(-x,-y);
 if(a.tool==='clone'){
  const first=a.pts[0],dx=first[0]-a.donor[0],dy=first[1]-a.donor[1];
  bc.drawImage(ctx.canvas,dx,dy)
 }else if(a.tool==='restore')bc.drawImage(b.rgb,0,0);
 else bc.fillRect(x,y,w,h);
 const mk=canvas(w,h),c=mk.getContext('2d');c.translate(-x,-y);
 if(a.tool==='clone')c.filter='blur('+Math.max(.8,a.r*.14)+'px)';
 paintPath(c,a.pts,a.tool==='clone'?a.r*.82:a.r,'white');
 bc.globalCompositeOperation='destination-in';bc.drawImage(mk,x,y);
 ctx.save();ctx.globalCompositeOperation=a.tool==='erase'?'destination-out':'source-over';
 ctx.drawImage(brush,x,y);ctx.restore()
}
function render(dst,i,b,final=false){
 const early=$('order').value==='early',editing=!final&&hand;

 let c=dst.getContext('2d',{willReadFrequently:true});
 c.clearRect(0,0,W,H);
 const before=early&&i.data.raw&&(editing||i.actions.length);
 c.drawImage(before?b.raw:b.layer,0,0);
 for(let a of i.actions)applyStroke(c,a,before?{rgb:b.raw}:b);
 if(editing)return;
 if(before){
  // Keep brush colours from the pre-cut photo. Move the derived
  // silhouette and automatic repair pixels with each manual push.
  const edited=c.getImageData(0,0,W,H).data;
  const tmp=canvas(),ref=tmp.getContext('2d',{willReadFrequently:true});
  ref.drawImage(b.raw,0,0);c.clearRect(0,0,W,H);c.drawImage(b.layer,0,0);
  for(const a of i.actions){
   if(a.tool==='push')liquify(ref,a);
   if(['push','erase','restore','penCut','penKeep'].includes(a.tool))applyStroke(c,a,b)
  }
  const orig=ref.getImageData(0,0,W,H).data,im=c.getImageData(0,0,W,H),z=im.data;
  for(let k=0;k<z.length;k+=4){
   if(!z[k+3]||!edited[k+3])continue;
   if(orig[k]!=edited[k]||orig[k+1]!=edited[k+1]||orig[k+2]!=edited[k+2]){
    z[k]=edited[k];z[k+1]=edited[k+1];z[k+2]=edited[k+2]
   }
  }
  c.putImageData(im,0,0);tmp.width=1
 }
 tone(dst,i);
 const ratio=i.cfg.fit/.94;
 if(ratio<1){
  const tmp=canvas();tmp.getContext('2d').drawImage(dst,0,0);
  c.clearRect(0,0,W,H);c.imageSmoothingQuality='high';
  c.drawImage(tmp,W*(1-ratio)/2,H*(1-ratio)/2,W*ratio,H*ratio);tmp.width=1
 }
}
function undo(redo=false){
 if(!ready()||locked||gesture)return;
 let src=redo?cur.redo:cur.actions,dest=redo?cur.actions:cur.redo;
 if(!src.length)return;dest.push(src.pop());render(ed,cur,base);dirty=true;setMode('after');update()
}
$('undo').onclick=()=>undo();$('redo').onclick=()=>undo(true);
$('reset').onclick=()=>{if(cur?.actions.length&&confirm('현재 사진의 부분 수정을 모두 지울까요?')){
 cur.actions=[];cur.redo=[];render(ed,cur,base);dirty=true;update()
}};
function point(e){
 let b=paper.getBoundingClientRect();return [clamp((e.clientX-b.left)/b.width*W,0,W-1),clamp((e.clientY-b.top)/b.height*H,0,H-1)]
}
function moveLine(e){split=clamp(point(e)[0]/W,.005,.995);setMode('split')}
function preview(){
 mc.clearRect(0,0,W,H);
 let a=gesture;if(!a?.pts)return;
 if(a.tool==='push'){
  let p=a.pts[0],end=a.pts.at(-1);mc.beginPath();mc.moveTo(...p);mc.lineTo(...end);mc.lineWidth=6;mc.strokeStyle='#1e8564';mc.stroke()
 }else paintPath(mc,a.pts,a.r,a.tool==='erase'?'rgba(238,82,61,.48)':'rgba(23,170,135,.46)')
}
view.onpointerdown=e=>{
 if(!ready()||locked||gesture||e.button===2||(!paper.contains(e.target)&&!space&&tool!=='pan'&&e.button!==1))return;
 let p=point(e);
 if(space||e.button===1||mode==='before'||(mode==='after'&&tool==='pan')){
  gesture={tool:'pan',x:e.clientX-tx,y:e.clientY-ty};
 }else if(mode==='split'){gesture={tool:'split'};moveLine(e)}
 else if(tool==='clone'&&(!donor||e.altKey)){
  donor=p;toast('원단을 지정했어요. 복사할 곳을 칠하세요.');return
 }else gesture={tool,pts:[p],r:Math.max(tool==='push'?32:2,+$('radius').value/2),donor};
 gesture.id=e.pointerId;view.setPointerCapture(e.pointerId);preview();e.preventDefault()
};
view.onpointermove=e=>{
 if(!ready()||locked)return;
 if(hand&&tool!=='pan'&&!space&&mode==='after'){
  const b=view.getBoundingClientRect(),d=Math.max(tool==='push'?64:4,+$('radius').value)*paper.getBoundingClientRect().width/W;
  Object.assign($('cursor').style,{left:e.clientX-b.x+'px',top:e.clientY-b.y+'px',width:d+'px',height:d+'px'});
  $('cursor').hidden=!paper.contains(document.elementFromPoint(e.clientX,e.clientY))
 }
 if(!gesture||gesture.id!==e.pointerId)return;
 if(gesture.tool==='pan'){tx=e.clientX-gesture.x;ty=e.clientY-gesture.y;fitView()}
 else if(gesture.tool==='split')moveLine(e);
 else {gesture.pts.push(point(e));preview()}
};
view.onpointerleave=()=>$('cursor').hidden=true;
view.onpointercancel=()=>{gesture=null;preview()};
view.onpointerup=async e=>{
 if(!gesture||gesture.id!==e.pointerId)return;
 const a=gesture;gesture=null;if(!a.pts)return;
 a.pts.push(point(e));let ctx=ed.getContext('2d');
 try{
  if(a.tool==='heal'){
    locked=true;update();toast('주변 원단으로 메우고 있어요…');
    const [x,y,w,h]=bounds(a,50);
    let part=canvas(w,h),mk=canvas(w,h),m=mk.getContext('2d');
    let pc=part.getContext('2d');pc.drawImage(ed,-x,-y);
    m.fillStyle='black';m.fillRect(0,0,w,h);m.translate(-x,-y);paintPath(m,a.pts,a.r,'white');
    let [t,s]=await Promise.all([toBlob(part),toBlob(mk)]);
    let res=await api('heal?n='+t.size,new Blob([t,s])),patch=await createImageBitmap(await res.blob());
    pc.clearRect(0,0,w,h);pc.drawImage(patch,0,0);patch.close();a.x=x;a.y=y;a.patch=pc.getImageData(0,0,w,h);
    $('toast').hidden=true
  }
  applyStroke(ctx,a,hand&&$("order").value==="early"?{rgb:base.raw}:base);cur.actions.push(a);cur.redo=[];dirty=true
 }catch(ex){toast(ex.message)}
 finally{locked=false;preview();update()}
};
window.onkeydown=e=>{
 if(document.querySelector('dialog[open]')||e.target.matches('input,select,textarea'))return;
 if(e.code==='Space'){space=true;e.preventDefault()}
 if((e.metaKey||e.ctrlKey)&&['KeyZ','KeyY'].includes(e.code)){e.preventDefault();undo(e.shiftKey||e.code==='KeyY')}
 if(['BracketLeft','BracketRight'].includes(e.code)){
 $('radius').value=+$('radius').value+(e.code==='BracketLeft'?-8:8);ranges()}
};
window.onkeyup=e=>{if(e.code==='Space')space=false};
window.onblur=()=>{space=false};

// Write stored ZIPs locally. PNG and JPEG are already compressed.
const crcTable=Array.from({length:256},(_,i)=>{for(let j=0;j<8;j++)i=(i&1)?0xedb88320^(i>>>1):i>>>1;return i>>>0});
async function pack(entries){
 let body=[],dirs=[],off=0,total=0;
 const u16=v=>[v&255,v>>>8&255],u32=v=>[...u16(v),...u16(v>>>16)];
 let now=new Date(),day=(now.getFullYear()-1980)*512+(now.getMonth()+1)*32+now.getDate(),time=now.getHours()*2048+now.getMinutes()*32+Math.floor(now.getSeconds()/2);
 for(let [name,b] of entries){
  let a=new Uint8Array(await b.arrayBuffer()),crc=-1;
  for(let x of a)crc=crcTable[(crc^x)&255]^(crc>>>8);
  let f=new TextEncoder().encode(name);
  const core=[...u16(20),...u16(2048),0,0,...u16(time),...u16(day),...u32(~crc),...u32(a.length),...u32(a.length),...u16(f.length),0,0];
  let head=new Uint8Array([...u32(0x04034b50),...core,...f]);
  let dir=new Uint8Array([...u32(0x02014b50),20,0,...core,0,0,0,0,0,0,0,0,0,0,...u32(off),...f]);
  body.push(head,b);dirs.push(dir);total+=dir.length;off+=head.length+b.size;
  if(off+total>4294967000)throw Error('용량이 커요. 사진을 나눠 저장해 주세요.')
 }
 const n=entries.length;
 return new Blob([...body,...dirs,new Uint8Array([...u32(0x06054b50),0,0,0,0,...u16(n),...u16(n),...u32(total),...u32(off),0,0])],{type:'application/zip'})
}
let group=[];
function saveBox(many){
 if(locked||gesture)return;
 const pool=many&&items.some(i=>!i.demo)?items.filter(i=>!i.demo):items;
 group=many?pool.filter(i=>i.state==='done'):[cur];
 if(!group.length)return;
 $('titleSave').textContent=many?'일괄 저장':'현재 사진 저장';
 $('summary').textContent=many?'보정 완료 '+group.length+'장'+(pool.length>group.length?' · 실패한 '+(pool.length-group.length)+'장 제외':'')+(pool.length!==items.length?' · 예제 제외':''):cur.file.name;
 $('caption').textContent='PSD는 제품과 배경이 분리돼요. JPG 배경은 '+shade+'예요. 여러 파일은 ZIP으로 저장해요.';
 $('resolution').options[0].textContent=group.length===1?'원본 크기 · '+group[0].data.size.join(' × ')+' px':'사진별 원본 크기 · '+group.length+'장';
 $('export').showModal()
}
$('save').onclick=()=>saveBox(false);$('batch').onclick=()=>saveBox(true);
$('guide').onclick=()=>$('help').showModal();
all('.close').forEach(b=>b.onclick=()=>{if(!locked)b.closest('dialog').close()});
$('export').oncancel=e=>{if(locked)e.preventDefault()};
function deliver(b,n){
 let url=URL.createObjectURL(b),a=document.createElement('a');a.href=url;a.download=n;document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),90000)
}
async function outputs(queue,fmt,w){
 let entries=[],used=new Set(),preset=w;
 for(let i of queue){
   $('caption').textContent=(queue.indexOf(i)+1)+' / '+queue.length+'　보정본 준비 중…';
   let [w,h]=preset===0?i.data.size:preset<0?[+$('pw').value,+$('ph').value]:[preset,preset*1.5];
   if(preset!==0&&(![w,h].every(x=>Number.isInteger(x)&&x>=32&&x<=8000)||w*h>24000000))throw Error('픽셀 크기를 확인해 주세요.');
   const target=Math.min(w,h/1.5),wide=Math.min(4800,Math.round(target));
   const b=i===cur&&base?base:await decode(i);
   let src=canvas();
   if(wide>W){
    const response=await api('edit?'+new URLSearchParams({...i.cfg,fit:.94,large:wide}),i.file);
    const img=await imageOf((await response.json()).full);
    src.width=wide;src.height=img.height;
    const ctx=src.getContext('2d'),f=i.cfg.fit/.94;
    ctx.drawImage(img,wide*(1-f)/2,img.height*(1-f)/2,wide*f,img.height*f);
    if(i.actions.length){
      const tmp=canvas(),plain=canvas(),neutral={...i,actions:i.actions.slice(0,i.actions.findLastIndex(t=>!t.tool.startsWith('pen'))+1),sharp:0};
      render(tmp,neutral,b,true);render(plain,{...neutral,actions:[]},b,true);
      const a=tmp.getContext('2d').getImageData(0,0,W,H),q=plain.getContext('2d').getImageData(0,0,W,H);
      const aa=new Uint32Array(a.data.buffer),qq=new Uint32Array(q.data.buffer);
      for(let j=0;j<aa.length;j++){if(aa[j]===qq[j]){aa[j]=0;qq[j]=0}else qq[j]=0xffffffff}
      plain.getContext('2d').putImageData(q,0,0);tmp.getContext('2d').putImageData(a,0,0);
      ctx.globalCompositeOperation='destination-out';ctx.drawImage(plain,0,0,wide,img.height);
      ctx.globalCompositeOperation='source-over';ctx.drawImage(tmp,0,0,wide,img.height)
    }
    // Replay trailing pen edits as native vector paths at export resolution.
    const ctxPen=src.getContext('2d');
    ctxPen.save();ctxPen.translate(wide*(1-f)/2,img.height*(1-f)/2);ctxPen.scale(wide*f/W,img.height*f/H);
    for(const a of i.actions.slice(i.actions.findLastIndex(t=>!t.tool.startsWith('pen'))+1))penApply(ctxPen,a,b);
    ctxPen.restore();
    tone(src,i)
   }else render(src,i,b,true)
   let first=i.file.name.replace(/\.[^.]+$/,'').replace(/[\\/:*?"<>|\x00-\x1f]/g,'_').slice(0,100)||'photo',stem=first,num=2;
   while(used.has(stem.toLowerCase()))stem=first+'_'+num++;
   used.add(stem.toLowerCase());
   for(let type of fmt==='all'?['png','jpeg','psd']:[fmt]){
    let out=canvas(w,h),c=out.getContext('2d');c.imageSmoothingQuality='high';
    if(type==='jpeg'){c.fillStyle=shade;c.fillRect(0,0,w,h)}
    c.drawImage(src,(w-target)/2,(h-target*1.5)/2,target,target*1.5);
    let blob=type==='psd'?layeredPSD(c,w,h,shade):await density(out,type);
    entries.push([stem+'_edit_'+w+(type==='psd'?'.psd':type==='png'?'.png':'_'+shade.slice(1)+'.jpg'),blob]);
    out.width=1
   }
   if(src!==ed)src.width=1
 }
 return entries
}
$('download').onclick=async()=>{
 if(locked)return;locked=true;$('download').disabled=true;
 try{
  let fmt=document.querySelector('input[name=format]:checked').value,w=+$('resolution').value;
  for(let [id,max] of [['dpi',1200],['quality',100]])if(!Number.isInteger(+$(id).value)||+$(id).value<1||+$(id).value>max)throw Error('PPI 1~1200, JPG 품질 1~100으로 입력하세요.');
  let files=await outputs(group,fmt,w);
  if(files.length>1)deliver(await pack(files),'Otgyeol_'+group.length+'_'+(w||'original')+'.zip');
  else deliver(files[0][1],files[0][0]);
  if(items.every(i=>group.includes(i)||i.demo&&!i.actions.length))dirty=false;
  $('export').close();toast('저장을 요청했어요. 브라우저 다운로드를 확인하세요.')
 }catch(e){$('caption').textContent='저장 중 오류가 발생했어요. '+e.message}
 finally{$('download').disabled=false;locked=false;update()}
};
async function ping(){
 try{let r=await fetch('ping');demo=(await r.json()).samples;$('samples').hidden=!demo.length}
 catch{toast('연결이 끊겼어요. 작업한 사진을 저장하고 프로그램을 다시 열어 주세요.')}
}
window.onbeforeunload=e=>{if(dirty){e.preventDefault();e.returnValue=''}};
function tone(dst,i){const W=dst.width,H=dst.height;
 const c=dst.getContext('2d');
 if(i.sharp){
 const im=c.getImageData(0,0,W,H),p=im.data,q=p.slice(),stride=W*4;
 for(let t=stride+4;t<p.length-stride-4;t+=4){
 if(q[t+3]<250||q[t-1]<250||q[t+7]<250||q[t-stride+3]<250||q[t+stride+3]<250)continue;
 for(let u=t;u<t+3;u++)p[u]+=i.sharp/100*(4*q[u]-q[u-4]-q[u+4]-q[u-stride]-q[u+stride])*.4
 }
 c.putImageData(im,0,0)
 }
}
for(let k of ['sharp'])$(k).oninput=()=>{
 $(k+'Val').textContent=$(k).value+'%';
 if(ready()&&!locked){cur[k]=+$(k).value;render(ed,cur,base);dirty=true}
}
$('manualStart').onclick=()=>{
 if(!ready()||locked)return;
 if(JSON.stringify(cur.cfg)!==JSON.stringify(options()))processSet([cur]);
 tab(true)
};
$('finish').onclick=()=>tab(false);
$('order').onchange=()=>tab(hand);
ranges();background('#E9E9E9');update();fitView();
setInterval(ping,45000);
ping().then(()=>{if(demo.length&&!items.length)examples(true).catch(()=>toast('사진을 추가해 주세요.'))});

function layeredPSD(c,w,h,bg){
 const pixels=c.getImageData(0,0,w,h).data,n=w*h;
 const word=x=>[x>>>8&255,x&255],long=x=>[...word(x>>>16),...word(x)];
 const ascii=s=>Array.from(s,k=>k.charCodeAt(0));
 const block=a=>[...long(a.length),...a];
 const color=[1,3,5].map(k=>parseInt(bg.slice(k,k+2),16));
 const rec=(name,ids)=>{
  const label=[name.length,...ascii(name)];
  while(label.length%4)label.push(0);
  return [...long(0),...long(0),...long(h),...long(w),...word(ids.length),
    ...ids.flatMap(id=>[...word(id),...long(n+2)]),...ascii('8BIMnorm'),255,0,0,0,
    ...block([...long(0),...long(0),...label])];
 };
 const records=[...word(2),...rec('Product',[-1,0,1,2]),...rec('Background',[0,1,2])];
 const length=records.length+7*(n+2),pad=length%2;
 const parts=[new Uint8Array([...ascii('8BPS'),...word(1),...long(0),0,0,...word(3),...long(h),...long(w),...word(8),...word(3),...long(0),...long(28),...ascii('8BIM'),...word(1005),0,0,...long(16),...[0,1].flatMap(()=>[...long(+$('dpi').value*65536),...word(1),...word(1)]),...long(length+pad+8),...long(length+pad),...records])];
 const zero=new Uint8Array(2);
 for(let k of [3,0,1,2]){
  const plane=new Uint8Array(n);
  for(let i=0;i<n;i++)plane[i]=pixels[4*i+k];
  parts.push(zero,plane)
 }
 for(let v of color)parts.push(zero,new Uint8Array(n).fill(v));
 parts.push(new Uint8Array(pad+4),zero);
 for(let k=0;k<3;k++){
  const plane=new Uint8ClampedArray(n);
  for(let i=0;i<n;i++)plane[i]=color[k]+(pixels[4*i+k]-color[k])*pixels[4*i+3]/255;
  parts.push(plane)
 }
 return new Blob(parts,{type:'image/vnd.adobe.photoshop'})
}
$('resolution').onchange=()=>{$('dims').hidden=$('resolution').value!=='-1'};
$('pw').oninput=()=>{if($('ratio').checked)$('ph').value=Math.round(+$('pw').value*1.5)};
$('ph').oninput=()=>{if($('ratio').checked)$('pw').value=Math.round(+$('ph').value/1.5)};
$('ratio').onchange=$('pw').oninput;
async function density(out,type){
 const dpi=+$('dpi').value;
 const blob=await new Promise((ok,no)=>out.toBlob(b=>b?ok(b):no(Error('인코딩 실패')),'image/'+type,+$('quality').value/100));
 const a=new Uint8Array(await blob.arrayBuffer()),v=new DataView(a.buffer);
 if(type==='jpeg'){
  if(v.getUint16(2)===0xffe0&&v.getUint32(6)===0x4a464946){
   a[13]=1;v.setUint16(14,dpi);v.setUint16(16,dpi)
  }else throw Error('JPG 해상도 기록 실패')
 }else{
  for(let j=8;j<a.length;j+=12+v.getUint32(j)){
   if(v.getUint32(j+4)!==0x70485973)continue;
   for(let k of [8,12])v.setUint32(j+k,Math.round(dpi/.0254));
   a[j+16]=1;let crc=-1;
   for(let x of a.subarray(j+4,j+17))crc=crcTable[(crc^x)&255]^(crc>>>8);
   v.setUint32(j+17,~crc);return new Blob([a],{type:blob.type})
  }
  const chunk=new Uint8Array(21),d=new DataView(chunk.buffer);
  d.setUint32(0,9);d.setUint32(4,0x70485973);
  d.setUint32(8,Math.round(dpi/.0254));d.setUint32(12,Math.round(dpi/.0254));chunk[16]=1;
  let crc=-1;for(let x of chunk.subarray(4,17))crc=crcTable[(crc^x)&255]^(crc>>>8);
  d.setUint32(17,~crc);return new Blob([a.subarray(0,33),chunk,a.subarray(33)],{type:blob.type})
 }
 return new Blob([a],{type:blob.type})
}

function penPath(ctx,pts,curve){
 ctx.beginPath();ctx.moveTo(...pts[0]);
 const n=pts.length;
 for(let j=0;j<n;j++){
  const a=pts[(j+n-1)%n],b=pts[j],c=pts[(j+1)%n],d=pts[(j+2)%n];
  if(curve&&n>2)ctx.bezierCurveTo(b[0]+(c[0]-a[0])/6,b[1]+(c[1]-a[1])/6,c[0]-(d[0]-b[0])/6,c[1]-(d[1]-b[1])/6,...c);
  else ctx.lineTo(...c)
 }
 ctx.closePath()
}
function penApply(ctx,a,b){
 ctx.save();penPath(ctx,a.pts,a.curve);
 if(a.tool==='penCut'){ctx.globalCompositeOperation='destination-out';ctx.fill()}
 else {ctx.clip();ctx.drawImage(b.rgb,0,0)}
 ctx.restore()
}
let nodes=[],dragNode=-1,proofZoom=1,proofImg=null;
function sketch(){
 const c=$('trace'),ctx=c.getContext('2d'),r=4/proofZoom;
 ctx.clearRect(0,0,c.width,c.height);
 if(!nodes.length)return;
 ctx.strokeStyle='#00dbb5';ctx.lineWidth=1.8/proofZoom;
 penPath(ctx,nodes,$('curve').checked);ctx.stroke();
 for(const p of nodes){ctx.beginPath();ctx.arc(...p,r,0,7);ctx.fillStyle='white';ctx.fill();ctx.stroke()}
}
function proofScale(n){
 const box=$('scrollProof'),s=box.scrollLeft+box.clientWidth/2,t=box.scrollTop+box.clientHeight/2;
 const ratio=n/proofZoom;proofZoom=n;
 $('sheetProof').style.width=proofImg.width*n+'px';$('sheetProof').style.height=proofImg.height*n+'px';
 box.scrollLeft=s*ratio-box.clientWidth/2;box.scrollTop=t*ratio-box.clientHeight/2;sketch()
}
$('inspect').onclick=async()=>{
 if(!ready()||locked||gesture)return;
 locked=true;update();toast('저장할 크기로 검수 화면을 준비하고 있어요.');
 try{
 const size=cur.data.size;
 const files=await outputs([cur],'png',size[0]<=4800&&size[0]*size[1]<=24000000?0:2000);
 proofImg=await createImageBitmap(files[0][1]);nodes=[];dragNode=-1;
 for(const id of ['proofPhoto','trace']){
 const c=$(id);c.width=proofImg.width;c.height=proofImg.height
 }
 $('proofPhoto').getContext('2d').drawImage(proofImg,0,0);
 $('actual').textContent=proofImg.width+' × '+proofImg.height;
 samMode=false;$('samPick').textContent='SAM 2 부분 선택';$('proof').showModal();proofZoom=1;proofScale(1/devicePixelRatio);
 const box=$('scrollProof');box.scrollLeft=(box.scrollWidth-box.clientWidth)/2;box.scrollTop=box.scrollHeight*.1;
 }catch(e){toast(e.message)}
 finally{locked=false;update()}
};
$('proof').onclose=()=>{proofImg?.close();proofImg=null;for(const id of ['trace','proofPhoto'])$(id).width=1};
for(let n of [1,2,4,8])$('z'+n).onclick=()=>proofScale(n/devicePixelRatio);
$('whole').onclick=()=>proofScale(Math.min($('scrollProof').clientWidth/proofImg.width,$('scrollProof').clientHeight/proofImg.height));
$('backProof').onchange=()=>{$('scrollProof').style.background=$('backProof').value};
$('curve').onchange=sketch;
$('popNode').onclick=()=>{nodes.pop();sketch()};
$('clearNodes').onclick=()=>{nodes=[];sketch()};
function coords(e){const b=$('trace').getBoundingClientRect();return [(e.clientX-b.left)/proofZoom,(e.clientY-b.top)/proofZoom]}
let samMode=false,samBusy=false;
function samView(on){
 samMode=on;
 $('samPick').textContent=on?'선택 취소':'SAM 2 부분 선택';
 const w=proofImg.width,h=proofImg.height,k=Math.min(w,Math.round(h/1.5))/W*cur.cfg.fit/.94;
 const c=$('proofPhoto').getContext('2d');
 c.clearRect(0,0,w,h);
 if(on)c.drawImage(base.rgb,(w-W*k)/2,(h-H*k)/2,W*k,H*k);
 else c.drawImage(proofImg,0,0);
 $('proofNote').textContent=on?'살리거나 지울 작은 부분의 가운데를 클릭하세요.':'';
}
$('samPick').onclick=()=>{if(!samBusy)samView(!samMode)};
$('trace').onpointerdown=async e=>{
 const [x,y]=coords(e);
 if(samBusy)return;
 if(samMode){
 const img=proofImg,w=img.width,h=img.height,k=Math.min(w,Math.round(h/1.5))/W*cur.cfg.fit/.94;
 const X=Math.floor((x-w/2)/k+W/2),Y=Math.floor((y-h/2)/k+H/2);
 if(X<0||Y<0||X>=W||Y>=H)return;
 const l=Math.max(0,Math.min(X-240,W-480)),t=Math.max(0,Math.min(Y-240,H-480));
 samBusy=true;
 try{
 const patch=canvas(480,480);
 patch.getContext('2d').drawImage(base.rgb,l,t,480,480,0,0,480,480);
 $('proofNote').textContent='SAM 2 분석 중…';
 const r=await api('sam?x='+(X-l)+'&y='+(Y-t),await toBlob(patch));
 const {pts}=await r.json();
 if(proofImg!==img)return;
 nodes=pts.map(([i,j])=>[(i+l-W/2)*k+w/2,(j+t-H/2)*k+h/2]);
 $('curve').checked=false;samView(false);sketch();
 }catch(err){if(proofImg===img)$('proofNote').textContent=err.message}
 finally{samBusy=false}
 return;
 }
 dragNode=nodes.findIndex(p=>Math.hypot(p[0]-x,p[1]-y)<9/proofZoom);
 if(dragNode<0)dragNode=nodes.push([x,y])-1;
 $('trace').setPointerCapture(e.pointerId);sketch()
};
$('trace').onpointermove=e=>{if(dragNode>=0){nodes[dragNode]=coords(e);sketch()}};
$('trace').onlostpointercapture=()=>dragNode=-1;
for(let tool of ['penCut','penKeep'])$(tool).onclick=()=>{
 if(nodes.length<3){$('proofNote').textContent='점을 세 개 이상 찍어 영역을 닫아 주세요.';return}
 const w=proofImg.width,h=proofImg.height,k=Math.min(w,Math.round(h/1.5))/W*cur.cfg.fit/.94;
 const pts=nodes.map(([x,y])=>[(x-w/2)/k+W/2,(y-h/2)/k+H/2]);
 cur.actions.push({tool,pts,curve:$('curve').checked});cur.redo=[];dirty=true;
 $('proof').close();tab(false);setMode('after');update()
}