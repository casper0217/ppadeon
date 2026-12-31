from pathlib import Path
import sys, subprocess
from PIL import Image
import numpy as np
import cv2 as cv
import local_ai, backend

def infer(rgb):
    backend.session.cache_clear()
    local_ai.session.cache_clear()
    data=Image.fromarray(rgb).resize((2048,2048),Image.Resampling.BILINEAR).tobytes()
    worker=Path(__file__).with_name('hr_worker.py')
    result=subprocess.run([sys.executable,'-B','-X','utf8',str(worker)],
        creationflags=subprocess.CREATE_NO_WINDOW,input=data,stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=900)
    if result.returncode:raise RuntimeError(result.stderr.decode('utf8','replace').strip()[-130:] or str(result.returncode))
    return np.frombuffer(result.stdout,dtype=np.float32).reshape(2048,2048)

def apply(rgb,base,small,cloth,mask,report):
    import time
    start=time.monotonic()
    hr=infer(rgb)
    report['hr_seconds']=round(time.monotonic()-start,1)
    report['model']='BiRefNet HR 2048'
    b=cv.resize(hr,small.shape[::-1])>.5
    overlap=float((b&cloth).sum()/(b|cloth).sum())
    report['biref_iou']=round(overlap,3)
    if overlap<.78:
        report['warning']='HR 의류 영역 불일치 · IS-Net 유지'
        return base
    if report['sam_iou']>=.68:
        agree=cv.resize((mask==b).astype('uint8'),base.shape[::-1],interpolation=cv.INTER_NEAREST)
    else:
        agree=None
        report['warning']='SAM 2 부분 인식 · IS-Net과 HR 교차 검사'
    result=cv.resize(hr,base.shape[::-1])
    for j in range(0,len(base),256):
        a=base[j:j+256]
        v=result[j:j+256]
        weight=np.clip(1-abs(a-.5)*2.64,0,1)*.75
        if agree is not None:weight*=agree[j:j+256]
        v[:]=a+(v-a)*weight
    report['moved']=int(np.count_nonzero((base>.5)!=(result>.5)))
    if report['moved']>.004*base.size:
        report['warning']='HR 윤곽 변화 과다 · IS-Net 유지'
        return base
    return result

