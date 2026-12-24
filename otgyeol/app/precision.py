"""Local high precision rack segmentation. No remote inference."""
from pathlib import Path
import cv2 as cv
import numpy as np
import hashlib

_session=None
_last=None

def predict(pic):
    global _session,_last
    key=hashlib.sha256(pic.tobytes()).digest()
    if _last and key==_last[0]:return _last[1:]
    if _session is None:
        import onnxruntime as ort
        opt=ort.SessionOptions()
        opt.enable_mem_pattern=False
        opt.intra_op_num_threads=4
        opt.log_severity_level=3
        path=str(Path(__file__).with_name('isnet.onnx'))
        _session=ort.InferenceSession(path,opt,providers=['DmlExecutionProvider','CPUExecutionProvider'])
    h,w=pic.shape[:2]
    def run(src):
        x=cv.resize(src,(1024,1024),interpolation=cv.INTER_AREA).astype('f')/255-.5
        y=_session.run(None,{_session.get_inputs()[0].name:np.ascontiguousarray(x.transpose(2,0,1)[None])})[0][0,0]
        return cv.resize(y,src.shape[1::-1])
    a=run(pic)
    pad=round(w*.11)
    b=run(cv.copyMakeBorder(pic[:,::-1],0,0,pad,pad,cv.BORDER_REPLICATE))[:,pad:-pad][:,::-1]
    dual=False
    try:
        import local_ai
        bi=local_ai.biref(pic)
        u=(a+b)>1
        v=bi>.5
        if (u&v).sum()>.72*(u|v).sum():
            a,b=.55*a+.45*bi,.55*b+.45*bi
            dual=True
    except Exception:
        pass
    _last=(key,a,b,dual)
    return _last[1:]

def refine(rgb,pic,mask,alpha,kind,patches,style,warn=None):
    # Limit model influence to a strip around known edges. Resample only
    # uncertain pixels, leaving hardware, trim and repairs intact.
    a,b,dual=predict(pic)
    if not dual and warn is not None:warn.append("BiRefNet 결과를 확인할 수 없어 기존 정밀 방식으로 처리했어요.")
    overlap=np.count_nonzero((a>.5)&(mask>0))/max(1,np.count_nonzero((a>.5)|(mask>0)))
    if overlap<.72:return False
    h,w=alpha.shape
    x0,y0,bw,bh=cv.boundingRect(mask)
    band=cv.morphologyEx(alpha,cv.MORPH_GRADIENT,np.ones((15,15),np.uint8))
    ys,xs=np.where(band>0)
    u=(xs+.5)*mask.shape[1]/w-.5
    v=(ys+.5)*mask.shape[0]/h-.5
    keep=(v>y0+bh*(.14 if kind=='bottom' else .09))&(v<y0+bh*.955)
    if kind=='top':keep&=(abs(u-600)<440)&(abs(u-600)>55)
    if kind=='long':keep&=(abs(u-600)>85)
    for l,r,t,end,*_ in patches:keep&=~((u>l-10)&(u<r+10)&(v<end+10))
    y,x=ys[keep],xs[keep]
    if not len(y):return False
    iy=np.clip(np.rint(v[keep]).astype(int),0,len(mask)-1)
    ix=np.clip(np.rint(u[keep]).astype(int),0,mask.shape[1]-1)
    p=a[iy,ix];q=b[iy,ix]
    # Estimate coverage from native RGB samples on both sides of the contour.
    sm=cv.GaussianBlur(alpha,(0,0),3)
    dx=cv.Sobel(sm,cv.CV_32F,1,0)[y,x];dy=cv.Sobel(sm,cv.CV_32F,0,1)[y,x]
    norm=np.maximum(np.hypot(dx,dy),1)
    def read(k):
        return rgb[np.clip(np.rint(y+k*dy/norm).astype(int),0,h-1),np.clip(np.rint(x+k*dx/norm).astype(int),0,w-1)].astype('f')
    fg=read(10);bg=read(-10);diff=fg-bg
    strength=(diff**2).sum(1)
    val=np.clip(((rgb[y,x]-bg)*diff).sum(1)/np.maximum(strength,1),0,1)
    old=alpha[y,x]/255.
    if style!='fur':val=np.clip((val-.28)/.44,0,1)
    ok=(strength>1600)&(abs(p-q)<.22)&(np.abs(val-(p+q)*.5)<.57)&(norm>18)
    new=np.where(ok,val,old)
    alpha[y,x]=np.rint(new*255)
    if style!='fur':
        # Fit a level contour to the new boundary, then rasterise with
        # one-pixel coverage. Do not feather the resulting alpha.
        if kind=='bottom':
            j0,j1=int((y0+.16*bh)*h/len(mask)),int((y0+.94*bh)*h/len(mask))
            i0,i1=int(.425*w),int(.575*w)
            zone=alpha[j0:j1,i0:i1]
            cloth=rgb[j0:j1,i0:i1]
            if np.median(pic[int(y0+bh*.28):int(y0+bh*.45),535:650])<155:
                pale=(cloth.min(2)>167)&(np.ptp(cloth,axis=2)<60)&(cloth[:,:,0]>209)
                count,ids=cv.connectedComponents(((zone<32)|pale).astype(np.uint8))
                valid=np.bincount(ids[zone<32],minlength=count)>100
                zone[pale&valid[ids]]=0
        fitted=cv.GaussianBlur(alpha,(0,0),max(1.3,w/1650))
        values=fitted[y,x].astype('f')
        clean=np.clip((values-127.5)*max(3.2,w/660)+127.5,0,255)
        reliable=(abs(p-q)<.25)&(strength>1300)
        alpha[y[reliable],x[reliable]]=clean[reliable].astype('uint8')
    return True