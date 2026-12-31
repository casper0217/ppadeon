function(saved){
 let n=0,pending=0
 for(const r of rows){
  const v=saved[r.key]
  if(v&&v!=='대기'&&(v!=='승인'||allowed(r))){decisions[r.key]=v;n++}
 }
 const initial=decide,update=refresh
 const sent={...decisions}, byKey=new Map(rows.map(r=>[r.key,r]))
 function sync(values,origin){
  const delta={},context={}
  for(const [k,v] of Object.entries(values)){
   const r=byKey.get(k)
   if(!r||v===sent[k])continue
   delta[k]=sent[k]=v
   context[k]={name:r.name,group:r.group,role:r.role,grade:r.grade,flags:r.flags,advice:r.advice,why:r.why,edits:r.marks}
  }
  if(!Object.keys(delta).length)return
  pending++;window.chrome.webview.postMessage({delta,context,origin})
 }
 window.chrome.webview.addEventListener('message',e=>{if(e.data==='saved'&&--pending===0)dirty=false})
 let direct=false
 decide=function(v){
  const key=active?.key,prev=decisions[key]
  direct=true
  try{initial(v)}finally{direct=false}
  if(key&&decisions[key]!==prev)sync({[key]:decisions[key]},'direct')
 }
 refresh=function(){
  update()
  if(!direct)sync(decisions,'import')
 }
 const original=side
 side=function(){original();const hint=document.querySelector('.decision+small');if(hint)hint.textContent='← → 사진 이동 · 판정 자동 저장 · 자동 학습 꺼짐'}
 $('save').textContent='검토 기록 내보내기'
 controls();refresh()
 return n
}
