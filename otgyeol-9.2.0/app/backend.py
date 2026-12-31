from functools import lru_cache
from pathlib import Path
from store910 import MODELS
from edit_timing import timed
import os
import numpy as np
import cv2 as cv
MODEL=(MODELS/'isnet.onnx')
EXPECTED='60920e99c45464f2ba57bee2ad08c919a52bbf852739e96947fbb4358c0d964a'

thread_limit=4
@lru_cache(maxsize=1)
def session():
    import onnxruntime as ort
    import hashlib
    with MODEL.open('rb') as f:
        if hashlib.file_digest(f,'sha256').hexdigest()!=EXPECTED:
            raise ValueError('IS-Net model integrity')
    opt=ort.SessionOptions()
    opt.enable_mem_pattern=False
    opt.enable_cpu_mem_arena=False
    opt.intra_op_num_threads=min(thread_limit,max(1,(os.cpu_count() or 2)//2))
    opt.add_session_config_entry('session.intra_op.allow_spinning','0')
    opt.log_severity_level=3
    engine=ort.InferenceSession(str(MODEL),opt,providers=['CPUExecutionProvider'])
    engine.disable_fallback()
    return engine

@timed('IS-Net')
def predict(rgb):
    x=cv.resize(rgb,(1024,1024),interpolation=cv.INTER_AREA).astype('f')
    x/=255
    x-=.5
    inputs={'input_image':np.ascontiguousarray(x.transpose(2,0,1)[None])}
    y=session().run(['output_image'],inputs)[0][0,0]
    if not np.isfinite(y).all() or y.max()-y.min()<.1:raise ValueError('IS-Net mask')
    return cv.resize(y,rgb.shape[1::-1],interpolation=cv.INTER_LINEAR)
