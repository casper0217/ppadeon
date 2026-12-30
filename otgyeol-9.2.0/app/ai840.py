from pathlib import Path
from store910 import MODELS
import ctypes as ct,sys,os,io,json,base64,http.client
import numpy as np
from PIL import Image,ImageOps
ROOT=Path(__file__).resolve().parent

def adapters():
    import uuid
    factory=ct.c_void_p()
    iid=(ct.c_byte*16).from_buffer_copy(uuid.UUID('7b7166ec-21c7-44ae-b21a-c9ae321ae369').bytes_le)
    def call(ptr,index,*types):
        fn=ct.cast(ptr,ct.POINTER(ct.POINTER(ct.c_void_p)))[0][index]
        return ct.WINFUNCTYPE(ct.c_long,ct.c_void_p,*types)(fn)
    if ct.windll.dxgi.CreateDXGIFactory(ct.byref(iid),ct.byref(factory)):return []
    result=[]
    try:
        for idx in range(16):
            a=ct.c_void_p()
            if call(factory,7,ct.c_uint,ct.c_void_p)(factory,idx,ct.byref(a)):break
            try:
                desc=ct.create_string_buffer(512)
                if not call(a,8,ct.c_void_p)(a,desc):
                    result.append((ct.c_size_t.from_buffer(desc,272).value,idx,ct.wstring_at(desc)))
            finally:call(a,2)(a)
    finally:call(factory,2)(factory)
    return result

def hardware():
    ram=(ct.c_ulonglong*8)();ram[0]=64;ct.windll.kernel32.GlobalMemoryStatusEx(ram)
    try:vram,idx,gpu=max(adapters(),default=(0,0,'CPU'))
    except Exception:vram,idx,gpu=0,0,'CPU'
    return ram[1]/2**30,vram/2**30,idx,gpu

def pixels(p):
    with Image.open(p) as f:
        if f.width*f.height>65000000:raise ValueError('size')
        f.draft('RGB',(300,300))
        im=__import__('landscape912').upright(f).convert('RGB').resize((224,224),Image.Resampling.BICUBIC)
    return np.ascontiguousarray((np.asarray(im,dtype='f')/127.5-1).transpose(2,0,1)[None])

def engine(name,device=None):
    import onnxruntime as ort
    opts=ort.SessionOptions();opts.intra_op_num_threads=3;opts.enable_mem_pattern=False
    opts.log_severity_level=3
    providers=['CPUExecutionProvider']
    if device is not None:providers.insert(0,('DmlExecutionProvider',{'device_id':device}))
    path=MODELS/(name+('_fp16' if device is not None else '_int8')+'.onnx')
    model=ort.InferenceSession(str(path),opts,providers=providers)
    if device is not None and model.get_providers()[0]!='DmlExecutionProvider':raise RuntimeError('GPU')
    return model

def embed(model,x):
    inp=model.get_inputs()[0]
    out=next(o for o in model.get_outputs() if o.name=='image_embeds' or len(o.shape)==2)
    vec=model.run([out.name],{inp.name:x.astype('float16') if 'float16' in inp.type else x})[0][0].astype('f')
    if not np.isfinite(vec).all() or np.linalg.norm(vec)<1e-6:raise ValueError('model output')
    return vec/np.linalg.norm(vec)


class Classifier:
    def __init__(self,log,profile_only=False):
        self.log=log;self.vec={};self.models=[]
        ram,mem,device,gpu=hardware()
        standard='--standard84' in sys.argv or ('--lite84' not in sys.argv and ram>=29 and mem>=7.4)
        if standard and (ram<14 or mem<5.5):
            log('표준형 메모리 부족 · 일반형으로 전환');standard=False
        self.standard=standard
        self.qwen=standard and '--qwen84' in sys.argv
        log(f'로컬 분류 · {"표준형" if standard else "일반형"} · RAM {ram:.1f}GB · {gpu} {mem:.1f}GB')
        if profile_only:return
        for name in ['fashion','siglip2']:
            if name=='siglip2' and not (self.standard or '--second84' in sys.argv):break
            try:
                try:
                    model=engine(name,device if self.standard else None)
                    embed(model,np.zeros((1,3,224,224),'f'))
                except Exception:
                    if not self.standard:raise
                    log(name+' GPU 초기화 실패 · CPU 경량 모델 사용')
                    model=engine(name)
                with np.load(ROOT/(name+'.npz')) as ref:
                    self.models.append((name,model,ref['vec'],ref['labels']))
                log(name+' · '+model.get_providers()[0])
            except Exception as e:log(name+' 로딩 실패 · 기존 규칙 병행 '+type(e).__name__)
    def release(self):
        self.models.clear();self.vec.clear()
    def check(self,p,shot,flags):
        self.last_vote={}
        if not self.models:return shot
        try:
            x=pixels(p)
            vectors=[];votes=[]
            for name,m,ref,labels in self.models:
                v=embed(m,x);vectors.append(v)
                score=ref@v
                candidates=np.where(score<.992)[0]
                top=candidates[np.argsort(score[candidates])[-3:]]
                if len(top)<3 or score[top[-1]]<.57:continue
                votes.extend(labels[top].tolist())
            self.vec[p]=np.concatenate(vectors)/np.sqrt(len(vectors))
            if len(self.vec)>1024:self.vec.pop(next(iter(self.vec)))
            if not votes:return shot
            full=sum(r in ('정면','후면') for r in votes)/len(votes)
            self.last_vote={'full_ratio':round(full,3),'votes':len(votes)}
            # Reference set lacks sleeveless tops. Never demote these by similarity.
            if shot is not None and shot[0]!='vest' and full<=.17 and len(votes)>=3 and score[top[-1]]>.78 and __import__('sort831').framing(p)[1]>.15:
                flags[p]='AI 확대컷 의심 · 전체 여부 확인'
                self.log(p.name+' · AI 세부 판정')
                return None
            if shot is not None and full<.65 or shot is None and full>.84:
                flags[p]='AI와 윤곽 판정 다름 · 전체컷 확인'
                if self.qwen:
                    decision=self.ask(p)
                    self.last_vote['decision']=decision
                    if decision=='DETAIL':return None
                    if decision in ('FRONT','BACK') and shot is not None:
                        return shot[0],shot[1],decision=='FRONT'
            return shot
        except Exception as ex:
            self.log('AI 분류 보류 · '+type(ex).__name__+' · '+p.name);return shot
    def pair(self,a,b,same,compatible,flags):
        if a not in self.vec or b not in self.vec:return same
        score=float(self.vec[a]@self.vec[b])
        if same and score<.42:
            flags[b]='AI 유사도 낮음 · 제품 경계 확인'
            return False
        if not same and compatible and score>.94:
            flags[b]='AI 유사 상품 묶음 · 앞뒤 확인'
            return True
        return same
    def ask(self,p):
        # Optional local Ollama only. No redirects or model pulls.
        conn=http.client.HTTPConnection('127.0.0.1',11434,timeout=60)
        try:
            buf=io.BytesIO()
            with Image.open(p) as raw:
                im=__import__('landscape912').upright(raw).convert('RGB');im.thumbnail((640,640));im.save(buf,'JPEG')
            data=json.dumps(dict(model='qwen3-vl:4b',stream=False,keep_alive=0,options={'temperature':0,'num_predict':24},messages=[dict(role='user',content='Classify the garment photo. Reply only FRONT or BACK for a fully visible garment, DETAIL for a partial crop, UNKNOWN otherwise.',images=[base64.b64encode(buf.getvalue()).decode()])]))
            conn.request('POST','/api/chat',data,{'Content-Type':'application/json'})
            res=conn.getresponse()
            if res.status!=200:raise ValueError('model')
            result=json.loads(res.read(65536))['message']['content'].strip().upper()
            self.log('로컬 Qwen 교차 확인 · '+p.name+' · '+(result if result in ('FRONT','BACK','DETAIL') else '보류'))
            return result
        except Exception:
            self.qwen=False;self.log('로컬 Ollama 또는 qwen3-vl:4b 미준비 · 두 모델로 계속')
        finally:conn.close()

