from pathlib import Path
from store910 import MODELS
from edit_timing import timed
from functools import lru_cache
import cv2 as cv
import numpy as np

@lru_cache(maxsize=3)
def session(name):
    import onnxruntime as ort
    opt=ort.SessionOptions()
    opt.enable_mem_pattern=False
    opt.intra_op_num_threads=4
    opt.log_severity_level=3
    if name=='model':
        import hanger_ai
        if hanger_ai.enabled():
            opt.add_session_config_entry('session.intra_op.allow_spinning','0')
            opt.enable_cpu_mem_arena=False
            opt.graph_optimization_level=ort.GraphOptimizationLevel.ORT_ENABLE_BASIC
    return ort.InferenceSession(str((MODELS/(name+'.onnx'))),opt,providers=['CPUExecutionProvider'])

def prepare(rgb):
    x=cv.resize(rgb,(1024,1024)).astype('f')/255
    x-=[.485,.456,.406]
    x/=[.229,.224,.225]
    return np.ascontiguousarray(x.transpose(2,0,1)[None])

@timed('BiRefNet')
def biref(rgb):
    m=session('model')
    y=m.run(None,{m.get_inputs()[0].name:prepare(rgb)})[0][0,0]
    if y.min()<0 or y.max()>1:y=1/(1+np.exp(-np.clip(y,-40,40)))
    if not np.isfinite(y).all() or y.max()-y.min()<.1:raise ValueError('BiRefNet')
    return cv.resize(y,rgb.shape[1::-1])

@timed('SAM 2')
def select(buf,x,y,reference=None):
    rgb=buf if isinstance(buf,np.ndarray) and buf.ndim==3 else cv.imdecode(np.frombuffer(buf,np.uint8),cv.IMREAD_COLOR)[:,:,::-1]
    h,w=rgb.shape[:2]
    if not (0<=x<w and 0<=y<h and max(h,w)<=1024):raise ValueError()
    enc=session('sam2_hiera_tiny.encoder')
    f=dict(zip([t.name for t in enc.get_outputs()],enc.run(None,{'image':prepare(rgb)})))
    f.update(point_coords=np.array([[[x*1024/w,y*1024/h],[0,0]]],'f'),point_labels=np.array([[1,-1]],'f'),mask_input=np.zeros((1,1,256,256),'f'),has_mask_input=np.zeros(1,'f'))
    masks,scores=session('sam2_hiera_tiny.decoder').run(None,f)
    if reference is not None:
        def overlap(mask):
            union=np.count_nonzero(mask|reference)
            return np.count_nonzero(mask&reference)/max(1,union)
        return max((cv.resize(mask,reference.shape[::-1])>0 for mask in masks[0]),key=overlap)
    candidates=[]
    for mask,score in zip(masks[0],scores[0]):
        a=(cv.resize(mask,(w,h))>0).astype('uint8')
        if not a[y,x]:continue
        _,ids=cv.connectedComponents(a)
        m=(ids==ids[y,x]).astype('uint8')
        if not .0001<m.mean()<.72:continue
        contours,_=cv.findContours(m,cv.RETR_EXTERNAL,cv.CHAIN_APPROX_SIMPLE)
        pts=cv.approxPolyDP(max(contours,key=cv.contourArea),.85,True)[:,0]
        if len(pts)>2:candidates.append((float(score)-.45*m.mean(),pts.tolist()))
    if not candidates:raise ValueError('작은 영역을 구분하기 어려워요. 다른 지점을 클릭하거나 펜툴을 사용해 주세요.')
    return max(candidates)[1]
