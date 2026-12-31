"""Lossless per-user matte cache. Only successful single-channel results are stored."""
import hashlib, os, sys, tempfile, time
from functools import lru_cache
from pathlib import Path
import numpy as np
from store910 import MODELS

LIMIT=512*1024**2
ROOT=Path(os.environ['LOCALAPPDATA'])/'Otgyeol'/'mask-v1' if os.environ.get('LOCALAPPDATA') else None

@lru_cache(8)
def fingerprint(path,size,mtime,identity):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream,'sha256').digest()

def cache_key(name,inputs):
    import onnxruntime as ort
    from local_ai import __file__ as code
    files={'general':['model'],'sam':['sam2_hiera_tiny.encoder','sam2_hiera_tiny.decoder']}[name]
    key=hashlib.sha256(repr((name,ort.__version__,np.__version__,os.getenv('PROCESSOR_IDENTIFIER'),
                            os.cpu_count(),sys.byteorder)).encode())
    for f in [Path(code),Path(__file__),Path(__file__).with_name('matte850.py')]+[MODELS/(m+'.onnx') for m in files]:
        st=f.stat()
        key.update(fingerprint(f,st.st_size,st.st_mtime_ns,st.st_ino))
    for a in inputs:
        key.update(repr((a.shape,a.dtype.str)).encode())
        key.update(np.ascontiguousarray(a))
    return key.digest()

def trim():
    entries=[]
    for f in ROOT.glob('*.mask'):
        if len(f.stem)!=64 or any(c not in '0123456789abcdef' for c in f.stem):continue
        s=f.stat()
        entries.append((s.st_mtime_ns,s.st_size,f))
    total=0
    for stamp,size,path in sorted(entries,reverse=True):
        total+=size
        if total>LIMIT or stamp<time.time_ns()-7*86400*10**9:
            path.unlink(missing_ok=True)

def compute(name,inputs,fn,report):
    if ROOT is None or '--no-mask-cache' in sys.argv:return fn()
    dtype=np.dtype('float32' if name=='general' else 'bool')
    shape=inputs[0].shape[:2]
    size=shape[0]*shape[1]*dtype.itemsize
    try:
        key=cache_key(name,inputs)
        path=ROOT/(key.hex()+'.mask')
    except (OSError,ValueError):return fn()
    try:
        if path.stat().st_size==size+32:
            with path.open('rb') as stream:
                digest=stream.read(32)
                raw=stream.read(size)
            if len(raw)==size and hashlib.sha256(key+raw).digest()==digest:
                val=np.frombuffer(raw,dtype=dtype).reshape(shape)
                if np.isfinite(val).all():
                    report.setdefault('cache_hits',[]).append(name)
                    return val.copy()
    except OSError:pass
    val=fn()
    if val is None or val.dtype!=dtype or val.shape!=shape or not np.isfinite(val).all():return val
    tmp=None
    try:
        ROOT.mkdir(parents=True,exist_ok=True)
        raw=val.tobytes()
        with tempfile.NamedTemporaryFile(dir=ROOT,delete=False) as stream:
            tmp=Path(stream.name)
            stream.write(hashlib.sha256(key+raw).digest())
            stream.write(raw)
        tmp.replace(path)
        tmp=None
        trim()
    except OSError:
        report['cache_note']='마스크 캐시 저장 생략'
    finally:
        if tmp:
            try:tmp.unlink(missing_ok=True)
            except OSError:pass
    return val
