"""BiRefNet HR CPU process. Free the inference graph after each full garment."""
import sys, ctypes as ct, hashlib
from pathlib import Path
from store910 import MODELS
import numpy as np

SHA=["421f593b752700baf38a802932f2dfcbd38c306ee33c4f3036bddf4c683ad1ae","a79de073f42559dd234d5fc1ffd9d5250f6d6983345efec0df76162e2e8fb4cb","1649fed216253492720129a84a009f17d04243a4c286a53588c5c96a6a5ebd6e","d0f4fe48bd9e2b2af59a44047a081aba41873d69a6f88dbfdc23646c67abed85","58be87b72a12eac8c1dd9f52d9da8e786a8d5f6a9ec842b57b516ee00ade62d6","a87a0e5f2098d8054924f16f3c92d2f3fe83072842adb4c9626fe15157dc8063","29a047e34d57a050283907192fd99e4582bc1b811e7e53468714610302ed6637","f97ac402ed413ceffd7478bfe36a535f8c5449b70100190f0b050465beba8efd"]
def budget():
    mem=(ct.c_uint64*8)()
    mem[0]=64
    if not ct.windll.kernel32.GlobalMemoryStatusEx(mem):raise OSError('Memory status')
    return min(mem[2]+1024**3,mem[4]-1536*1024**2,8*1024**3)
def limit():
    cap=budget()
    if cap<4*1024**3:raise MemoryError('HR memory headroom')
    # Windows x64 JOBOBJECT_EXTENDED_LIMIT_INFORMATION, process commit limit
    kernel=ct.WinDLL('kernel32',use_last_error=True)
    kernel.CreateJobObjectW.restype=ct.c_void_p
    job=ct.c_void_p(kernel.CreateJobObjectW(None,None))
    data=(ct.c_uint64*18)()
    data[2]=0x100
    data[14]=cap
    if not job or not kernel.SetInformationJobObject(job,9,ct.byref(data),ct.sizeof(data)) or not kernel.AssignProcessToJobObject(job,ct.c_void_p(-1)):
        raise ct.WinError(ct.get_last_error())
    print('limit',cap,file=sys.stderr,flush=True)
def run():
    limit()
    import onnxruntime as ort
    opt=ort.SessionOptions()
    opt.enable_mem_pattern=False
    opt.enable_cpu_mem_arena=False
    opt.graph_optimization_level=ort.GraphOptimizationLevel.ORT_ENABLE_ALL
    opt.intra_op_num_threads=3
    opt.log_severity_level=3
    opt.add_session_config_entry('session.intra_op.allow_spinning','0')
    opt.add_session_config_entry('session.disable_prepacking','1')
    x=np.frombuffer(sys.stdin.buffer.read(),dtype=np.uint8).reshape(2048,2048,3).astype('f')
    x/=255.
    x-=[.485,.456,.406]
    x/=[.229,.224,.225]
    print('session ready',file=sys.stderr,flush=True)
    t={'input_image':np.ascontiguousarray(x.transpose(2,0,1)[None])}
    del x
    for i in range(8):
        with (MODELS/'hr_cpu'/f'{i}.onnx').open('rb') as f:
            if hashlib.file_digest(f,'sha256').hexdigest()!=SHA[i]:raise ValueError('HR stage integrity')
        print(i,file=sys.stderr,flush=True)
        engine=ort.InferenceSession(str(MODELS/'hr_cpu'/f'{i}.onnx'),opt,providers=['CPUExecutionProvider'])
        out=engine.run(None,{v.name:t[v.name] for v in engine.get_inputs()})
        print([z.shape for z in out],file=sys.stderr,flush=True)
        t.update(zip([v.name for v in engine.get_outputs()],out))
        if i==2:del t['/bb/layers.1/blocks.1/Add_1_output_0'], t['/bb/layers.0/blocks.1/Add_1_output_0']
        if i==4:t={k:v for k,v in t.items() if not k.startswith('/bb')}
        if i==5:t={k:v for k,v in t.items() if k in ('input_image','/Concat_2_output_0') or 'decoder_block2' in k}
        if i==6:t={'input_image':t['input_image'],'/decoder/decoder_block1/conv_out/Conv_output_0':out[0]}
        del engine
    y=t['output_image'][0,0]
    print('range',y.min(),y.max(),file=sys.stderr,flush=True)
    if y.min()<0 or y.max()>1:y=1/(1+np.exp(-np.clip(y,-40,40)))
    if y.shape!=(2048,2048) or not np.isfinite(y).all() or y.max()-y.min()<.1:raise ValueError('HR mask')
    sys.stdout.buffer.write(y.tobytes())
if __name__=='__main__':run(*sys.argv[1:])

