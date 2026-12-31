import mmap,struct,sys
from pathlib import Path
from store910 import MODELS
def read(a,i):
 v,b=0,0
 while True:
  x=a[i];i+=1;v|=(x&127)<<b
  if x<128:return v,i
  b+=7
def fields(a):
 i=0
 while i<len(a):
  s=i;k,i=read(a,i)
  if k%8==2:
   n,i=read(a,i);v=a[i:i+n];i+=n
  elif k%8==0:v,i=read(a,i)
  else:
   n={1:8,5:4}[k%8];v=a[i:i+n];i+=n
  yield k//8,v,a[s:i]
def txt(v):return bytes(v).decode()
def vals(a,k):return [v for j,v,_ in fields(a) if j==k]
def names(a,k):return [txt(v) for v in vals(a,k)]
f=(MODELS/'birefnet_hr.onnx').open('rb')
data=memoryview(mmap.mmap(f.fileno(),0,access=mmap.ACCESS_READ))
graph=vals(data,7)[0];nodes=vals(graph,1)

import hashlib
assert hashlib.sha256(data).hexdigest()=='db0217e99b25e0c4f6f4dca2892ff1f7ea7aba38fb6ad84f93122a4024be536a'
def var(n):
 return bytes([n]) if n<128 else bytes([128+n%128])+var(n>>7)
def record(k,b):
 if isinstance(b,str):b=b.encode()
 return var(8*k+2)+var(len(b))+b
def node(op,inputs,outputs):
 attrs=record(5,record(1,'axis')+b'\x18\x01\xa0\x01\x02') if op in ('Split','Concat') else b''
 return record(1,b''.join(record(1,t) for t in inputs)+b''.join(record(2,t) for t in outputs)+record(3,outputs[0]+'_op')+record(4,op)+attrs)
# Pinned batch-one graph. Compute independent groups of attention heads,
# keeping the softmax dimension intact. Broadcast the shifted window mask.
replace={}
for end in (1316,1530,2847,3061):
 start=end-(33 if end in (1530,3061) else 3)
 assert names(nodes[start],4)==names(nodes[end],4)==['MatMul']
 masked=end-start>3
 inputs=names(nodes[start],1)+names(nodes[start+1],1)[1:]+names(nodes[end],1)[1:]
 assert len(inputs)==4
 ops=[]
 pre='hr'+str(end)+'_'
 namesets=[[pre+c+str(i) for i in range(6)] for c in 'qkbv']
 for t,group in zip(inputs,namesets):ops.append(node('Split',[t],group))
 results=[]
 for i,(q,k,b,v) in enumerate(zip(*namesets)):
  x=pre+str(i)
  ops.extend([node('MatMul',[q,k],[x+'m']),node('Add',[x+'m',b],[x+'a'])])
  if masked:ops.append(node('Add',[x+'a',names(nodes[end-13],2)[0]],[x+'t']))
  ops.extend([node('Softmax',[x+('t' if masked else 'a')],[x+'s']),node('MatMul',[x+'s',v],[x+'y'])])
  results.append(x+'y')
 ops.append(node('Concat',results,names(nodes[end],2)))
 for i in range(start,end):
  if i in (start,start+1,end-1) or names(nodes[i],4)[0] in ('Reshape','Add'):replace[i]=b''
 replace[end]=b''.join(ops)
for start in (1363,1603,2894,3134):
 pre='fc'+str(start)+'_'
 inputs=[pre+str(i) for i in range(8)]
 ops=[node('Split',[names(nodes[start],1)[0]],inputs)]
 ends=[]
 for idx,ip in enumerate(inputs):
  remap={names(nodes[start],1)[0]:ip}
  for i in range(start,start+12):
   op=names(nodes[i],4)[0]
   if op=='Constant':continue
   out=names(nodes[i],2)[0]
   remap[out]=ip+'_'+str(i)
   ops.append(node(op,[remap.get(t,t) for t in names(nodes[i],1)],[remap[out]]))
   replace[i]=b''
  ends.append(remap[out])
 ops.append(node('Concat',ends,[out]))
 replace[start+11]=b''.join(ops)

# Only keep the ancestors of the requested outputs and their original weights.
# Deformable 7x7 convolution is linear over the 64 input channels.
def channel_chunks(end,num):
 first=end-54
 assert names(nodes[first],4)==['Reshape']
 ip=names(nodes[first],1)[0];wt=names(nodes[end],1)[1]
 prefix=f'chunk{end}_'
 def ids(s):return [prefix+s+str(j) for j in range(num)]
 pieces=[node('Split',[ip],ids('x')),node('Split',[wt],ids('w'))]
 chain=[first]+[end-48+d+10*r for r in range(4) for d in [0,1,2,4]]+list(range(end-13,end-8))+[end-6,end-4,end-3,end-1,end]
 for i in range(first-1,end+1):
  if i in chain:replace[i]=b''
  elif names(nodes[i],4)==['Constant']:
   replace[i]=record(1,bytes(nodes[i]).replace(struct.pack('<q',64),struct.pack('<q',64//num)))
 for j in range(num):
  mapping={ip:ids('x')[j],wt:ids('w')[j]}
  for i in chain:
   n=nodes[i];key=names(n,2)[0];mapping[key]=prefix+str(i)+'_'+str(j)
   b=b''.join(record(k,mapping.get(txt(v),txt(v))) if k in (1,2,3) else raw for k,v,raw in fields(n) if k!=3)
   pieces.append(record(1,b))
  current=mapping[key]
  if j:
   result=key if j==num-1 else prefix+'sum'+str(j)
   pieces.append(node('Add',[last,current],[result]))
   current=result
  last=current
 replace[end]=b''.join(pieces)
channel_chunks(22970,16)
channel_chunks(22848,4)
folder=MODELS/'hr_cpu'
folder.mkdir(exist_ok=True)
import json
def spec(key):
 if key=='input_image':return bytes(vals(graph,11)[0])
 return record(1,key)+record(2,record(1,b'\x08\x01'))
cuts=[['/bb/layers.0/blocks.1/Add_1_output_0'],['/bb/Transpose_1_output_0','/bb/layers.1/blocks.1/Add_1_output_0'],['/bb/Transpose_'+str(i)+'_output_0' for i in range(2,5)],['/bb_1/Transpose_'+str(i)+'_output_0' for i in range(1,5)],['/Concat_2_output_0','/Concat_4_output_0','/decoder/decoder_block3/conv_out/Conv_output_0'],['/decoder/decoder_block2/conv_out/Conv_output_0'],['/decoder/decoder_block1/conv_out/Conv_output_0'],['output_image']]
prev={'input_image'}
weights={names(x,8)[0]:raw for k,x,raw in fields(graph) if k==5}
ins=[names(v,1) for v in nodes];outs=[names(v,2) for v in nodes]
for j,outputs in enumerate(cuts):
 need=set(outputs);ops=[]
 for i in reversed(range(len(nodes))):
  if not need.intersection(outs[i]):continue
  need.difference_update(outs[i]);need.update(ins[i]);need.difference_update(prev)
  ops.append(i)
 used=set.union(*(set(ins[i]) for i in ops))&prev
 assert not (need-set(weights)-{''}),need-set(weights)
 if j==7:
  def edge(i,inputs,out):
   return record(1,b''.join(record(1,t) for t in inputs)+record(2,out)+b''.join(r for k,v,r in fields(nodes[i]) if k>2 and k!=3))
  x,w,b=ins[23056]
  a0=ins[22997][0]
  replace[22990]=node('Conv',[a0,'proj1',b],['reduced'])+node('Shape',['reduced'],outs[22990])
  replace[22997]=edge(22997,['reduced']+ins[22997][1:],outs[22997][0])
  replace[23055]=node('Conv',[ins[23055][1],'proj2'],['detail'])
  replace[23056]=node('Add',[ins[23055][0],'detail'],['output_image'])
  need.remove(w)
  def tensor(key,raw):
   return record(5,b''.join(var(8)+var(n) for n in (1,len(raw)//4,1,1))+var(16)+var(1)+record(8,key)+record(9,raw))
  buf=bytes(vals(vals(weights[w],5)[0],9)[0])
  assert len(buf)==960
  weights['proj1']=tensor('proj1',buf[:768]);weights['proj2']=tensor('proj2',buf[768:])
  need.update(['proj1','proj2'])
 parts=[replace[i] if i in replace else record(1,bytes(nodes[i])) for i in reversed(ops)]
 parts+=[record(2,'stage'+str(j))]+[weights[n] for n in sorted(need) if n]
 parts+=[record(11,spec(n)) for n in sorted(used)]+[record(12,spec(n)) for n in outputs]
 target=folder/(str(j)+'.onnx')
 with target.open('wb') as w:
  for k,v,raw in fields(data):
   if k!=7:w.write(raw);continue
   w.write(var(58)+var(sum(map(len,parts))))
   for chunk in parts:w.write(chunk)
 print(j,target.stat().st_size,hashlib.sha256(target.read_bytes()).hexdigest(),flush=True)
 prev.update(outputs)

