"""Separate process for one local comparison arm. No changes to normal launch."""
import sys, ctypes, time, json
from pathlib import Path
import cv2 as cv
import numpy as np
import ai840, local_ai, matte850, fabric901, backend, lite

def memory():
    m=(ctypes.c_ulonglong*8)()
    m[0]=64
    if not ctypes.windll.kernel32.GlobalMemoryStatusEx(m):
        raise OSError('메모리 조회 실패')
    return m[2]/2**30 if m[4]>5*2**30 else 0.

def peak():
    class Counters(ctypes.Structure):
        _fields_=[('size',ctypes.c_uint32),('faults',ctypes.c_uint32),('peak',ctypes.c_size_t),('rest',ctypes.c_size_t*7)]
    c=Counters()
    if ctypes.windll.psapi.GetProcessMemoryInfo(ctypes.c_void_p(-1),ctypes.byref(c),ctypes.sizeof(c)):
        return round(c.peak/2**20)

def risk(image,alpha):
    # Pilot heuristic, measured on a common width before matte refinement.
    size=(768,max(1,round(768*alpha.shape[0]/alpha.shape[1])))
    a=cv.resize(alpha,size,interpolation=cv.INTER_AREA)
    gray=cv.cvtColor(cv.resize(image,size,interpolation=cv.INTER_AREA),cv.COLOR_RGB2GRAY)
    edge=cv.morphologyEx((a>.5).astype('uint8'),cv.MORPH_GRADIENT,np.ones((3,3),'uint8'))>0
    near=cv.dilate(cv.Canny(gray,20,60),np.ones((7,7),'uint8'))>0
    weak=1-float(near[edge].mean()) if edge.any() else 1.
    soft=np.count_nonzero((a>.1)&(a<.9))/max(1,int(edge.sum()))
    return dict(weak=round(weak,4),soft=round(soft,4),risk=bool(weak>.22 or soft>1.2 or not .04<(a>.5).mean()<.84))

def run():
    mode,source,out,*options=sys.argv[1:]
    assert mode in ('max','min','hybrid')
    full=mode=='max'
    import track65
    track65.capture=lambda root,log:log('비교 실험 · 학습 등록 제외')
    sys.argv=['lite.py',source,out,'--batch','--formats=png','--pins','--shape-fit','--fabric','--mirror','--lite84',*options]
    if mode=='hybrid':
        sys.argv.remove('--lite84')
        sys.argv.extend(['--auto84','--no-mask-cache'])
    elif full:sys.argv.append('--second84')
    else:local_ai.skip_rod_sam=True
    trace=Path(out)/'events.jsonl'
    current={'stage':'init'}
    def event(**data):
        with trace.open('a',encoding='utf8') as f:
            print(json.dumps({**current,**data},ensure_ascii=False),file=f)
    session_init=lite.Session.__init__
    def start(self,root,emit):
        def capture(message):
            if message.startswith('누끼 작업 중 '):
                current.update(photo=message[8:],stage='edit')
            emit(message)
        session_init(self,root,capture)
    lite.Session.__init__=start
    def timed(module,name,model):
        original=getattr(module,name)
        def wrapped(*args,**kw):
            t=time.perf_counter()
            state='ok'
            try:
                result=original(*args,**kw)
                if result is None:state='unavailable'
                return result
            except Exception as e:
                state=type(e).__name__+' '+str(e)[:120]
                raise
            finally:
                event(model=model,state=state,seconds=round(time.perf_counter()-t,3),peakMB=peak())
        setattr(module,name,wrapped)
    for module,fn,key in [(backend,'predict','IS-Net'),(local_ai,'biref','BiRefNet'),(local_ai,'select','SAM 2'),
                          (lite.tether_tags,'read_text','Windows OCR'),
                          (fabric901,'candidate','LaMa'),(ai840.Classifier,'ask','Qwen')]:
        timed(module,fn,key)
    old_init=ai840.Classifier.__init__
    def init(self,*args,**kw):
        old_init(self,*args,**kw)
        if mode!='hybrid':self.qwen=full
        for name in (['fashion','siglip2'] if full else ['fashion']):
            event(model=name,state='loaded' if any(x[0]==name for x in self.models) else 'unavailable')
    ai840.Classifier.__init__=init
    old_check=ai840.Classifier.check
    def check(self,path,*args):
        current.update(photo=path.name,stage='classify')
        event()
        return old_check(self,path,*args)
    ai840.Classifier.check=check
    old_embed=ai840.embed
    def embed(model,x):
        start=time.perf_counter()
        result=old_embed(model,x)
        if current['stage']!='init':
            event(model=Path(model._model_path).stem.replace('_int8',''),state='ok',seconds=round(time.perf_counter()-start,3))
        return result
    ai840.embed=embed
    from functools import lru_cache
    default_session=local_ai.session
    @lru_cache(maxsize=1)
    def general():
        import onnxruntime as ort
        opts=ort.SessionOptions()
        opts.intra_op_num_threads=4
        opts.enable_cpu_mem_arena=False
        opts.enable_mem_pattern=False
        opts.graph_optimization_level=ort.GraphOptimizationLevel.ORT_ENABLE_BASIC
        return ort.InferenceSession(str(local_ai.MODELS/'model.onnx'),opts,providers=['CPUExecutionProvider'])
    if mode!='hybrid':
        local_ai.session=lambda name:general() if name=='model' else default_session(name)
    original=fabric901.run
    def fabric(im,src,kind,role,standard):
        use=full and memory()>1.0
        if full and not use:event(model='LaMa',state='memory')
        return original(im,src,kind,role,use)
    if mode!='hybrid':fabric901.run=fabric
    def refine(rgb,base,standard,report):
        report.update(risk(rgb,base),mode=mode)
        if not full and not report['risk']:
            report['route']='초안 유지'
            return base
        report['route']='SAM 2 + General' if full else 'General'
        size=(768,max(1,round(768*base.shape[0]/base.shape[1])))
        tiny=cv.resize(rgb,size,interpolation=cv.INTER_AREA)
        a=cv.resize(base,size)
        cloth=a>.65
        def overlap(mask):
            return round(float((mask&cloth).sum()/max(1,(mask|cloth).sum())),4)
        sam=None
        if full and cloth.any():
            try:
                y,x=np.unravel_index(cv.distanceTransform(cloth.astype('uint8'),cv.DIST_L2,5).argmax(),cloth.shape)
                scale=min(1,1024/max(size))
                thumb=cv.resize(tiny,None,fx=scale,fy=scale)
                sam=local_ai.select(cv.imencode('.png',thumb[:,:,::-1])[1],round(x*scale),round(y*scale),cloth)
                report['sam_iou']=overlap(sam)
            except Exception as exc:
                report['warning']='SAM 2 실패 '+str(exc)[:90]
        if memory()<(1.45 if not getattr(refine,'loaded',False) else .75):
            report['warning']='메모리 부족 · General 생략'
            event(model='BiRefNet',state='memory')
            return base
        other=local_ai.biref(tiny)
        refine.loaded=True
        report['biref_iou']=overlap(other>.5)
        if report['biref_iou']<.78:
            report['warning']='General 불일치 · 초안 유지'
            return base
        target=np.where(sam==(other>.5),other,a) if sam is not None and report['sam_iou']>=.68 else other
        delta=(target-a)*np.clip(1-abs(a-.5)*2.6,0,1)*.55
        change=cv.resize(delta,base.shape[::-1])
        change[(base<.12)|(base>.88)]=0
        for attempt in range(2):
            candidate=np.clip(base+change,0,1)
            moved=int(np.count_nonzero((candidate>.5)!=(base>.5)))
            report['moved']=moved
            if moved<=.004*base.size:return candidate
            if not attempt:
                band=cv.morphologyEx((base>.5).astype('uint8'),cv.MORPH_GRADIENT,np.ones((5,5),'uint8'))
                change*=band*.35
        report['warning']='윤곽 변화 과다 · 초안 유지'
        return base
    if mode!='hybrid':matte850.refine=refine
    try:lite.main()
    finally:event(peakMB=peak(),stage='end')

if __name__=='__main__':run()
