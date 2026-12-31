import cv2 as cv
import numpy as np
import local_ai

def refine(rgb,base,standard,report):
    import hanger_ai
    hybrid=hanger_ai.enabled()
    use_sam=True
    h,w=base.shape
    size=(768,max(1,round(768*h/w)))
    tiny=None
    if hybrid:
        reason=hanger_ai.reason(rgb,base,report.pop('kind',None),report.pop('prepared',''))
        tiny=cv.resize(rgb,size,interpolation=cv.INTER_AREA)
        report.update(hanger_ai.risk(tiny,base),mode='hybrid',reason=reason)
        use_sam=bool(reason)
        if not use_sam and not report['risk']:
            report['route']='초안 유지'
            return base
        standard=True
        report['route']='SAM 2 + General' if use_sam else 'General'
        if hanger_ai.available()<(2.1 if use_sam else 1.45):
            report['warning']='메모리 부족 · 정밀 검사 보류'
            return base
    small=cv.resize(base,size)
    cloth=small>.65
    if cloth.mean()<.04 or cloth.mean()>.84:
        report['warning']='의류 면적 확인'
        return base
    if tiny is None:tiny=cv.resize(rgb,size,interpolation=cv.INTER_AREA)
    import mask_cache
    def compute(name,inputs,fn):
        if not hybrid or not report.get('cache_enabled'):return fn()
        return mask_cache.compute(name,inputs,fn,report)
    def run_sam():
        try:
            y,x=np.unravel_index(cv.distanceTransform(cloth.astype('uint8'),cv.DIST_L2,5).argmax(),cloth.shape)
            def select():
                factor=min(1,1024/max(size))
                thumb=cv.resize(tiny,None,fx=factor,fy=factor)
                return local_ai.select(thumb,round(x*factor),round(y*factor),cloth)
            mask=compute('sam',(cloth,tiny,np.asarray([x,y],'int32')),select)
            report['sam_iou']=round(float((mask&cloth).sum()/(mask|cloth).sum()),3)
            return mask
        except Exception as exc:
            if not hybrid:raise
            report['warning']='SAM 2 보류 · '+type(exc).__name__
            return None
    mask=run_sam() if use_sam else None
    if not standard and report['sam_iou']<.68:
        report['warning']='SAM 2 의류 영역 불일치'
        return base
    target=mask.astype('f') if mask is not None else None
    if standard:
        other=compute('general',(tiny,),lambda:local_ai.biref(tiny))
        b=other>.5
        report['biref_iou']=round(float((b&cloth).sum()/(b|cloth).sum()),3)
        if report['biref_iou']<.78:
            report['warning']='BiRefNet 의류 영역 불일치'
            return base
        if mask is None:
            target=other
        elif report['sam_iou']<.68:
            report['warning']='SAM 2 부분 인식 · BiRefNet 교차 검사'
            target=other
        else:
            target=np.where(mask==(other>.5),other,small)
    # Never remove opaque fabric or extend the outline into clear background.
    weight=np.clip(1-abs(small-.5)*2.6,0,1)
    delta=(target-small)*weight*(.55 if standard else .25)
    change=cv.resize(delta,(w,h))
    change[(base<.12)|(base>.88)]=0
    candidate=np.clip(base+change,0,1)
    moved=np.count_nonzero((candidate>.5)!=(base>.5))
    report['moved']=int(moved)
    if moved>.004*h*w:
        # Limit a second attempt to the boundary of the original silhouette.
        report['first_moved']=int(moved)
        kernel=np.ones((5,5),'uint8')
        band=cv.morphologyEx((base>.5).astype('uint8'),cv.MORPH_GRADIENT,kernel)
        candidate=base+change*band*.35
        report['moved']=int(np.count_nonzero((candidate>.5)!=(base>.5)))
        if report['moved']>.004*h*w:
            report['warning']='윤곽 변화 과다 · 원래 누끼 유지'
            return base
        report['retry']='외곽 2픽셀 재검사 통과'
    return candidate
