"""Local edge colour decontamination and alpha refinement for studio photographs."""
from PIL import Image,ImageOps
import numpy as np, cv2 as cv

def refine(im,src):
    with Image.open(src) as raw:
        raw.draft('RGB',(450,600))
        thumb=np.asarray(__import__('landscape912').upright(raw).convert('RGB').resize((300,450)))
    bg=np.median(np.concatenate([thumb[:,15:35],thumb[:,-35:-15]],1),axis=(0,1)).astype('f')
    if bg.min()<145:return im,''
    a=np.asarray(im)
    alpha=a[:,:,3]
    h,w=alpha.shape
    scale=np.clip(w/3000,.5,2)
    # Only consider exterior transitions. Keep internal transparency and fine details.
    band=((alpha>2)&(alpha<252)).astype('uint8')
    if band.sum()>w*h*.14:return im,' · 경계 보정 보류'
    blur=cv.GaussianBlur(alpha,(0,0),2*scale)
    y,x=np.where(band)
    if not len(y):return im,''
    dx=cv.Sobel(blur,cv.CV_32F,1,0)[y,x]
    dy=cv.Sobel(blur,cv.CV_32F,0,1)[y,x]
    mag=np.hypot(dx,dy)
    dx/=np.maximum(mag,1)
    dy/=np.maximum(mag,1)
    def at(r):
        return a[np.clip(np.rint(y+dy*r*scale).astype(int),0,h-1),np.clip(np.rint(x+dx*r*scale).astype(int),0,w-1)].astype('f')
    near=at(5)
    core=at(16)
    far=at(30)
    outer=at(-16)
    ok=(mag>6/scale)&(outer[:,3]<65)&(far[:,3]>238)&(core[:,3]>175)
    if not ok.any():return im,''
    current=a[y,x,:3].astype('f')
    inner=np.median(np.stack([near[:,:3],core[:,:3],far[:,:3]]),0)
    contrast=np.linalg.norm(inner-bg,axis=1)
    t=alpha[y,x].astype('f')/255
    strong=np.clip((contrast-45)/110,0,1)
    # Keep the half-opacity contour fixed on pale fabric. Narrow broad transitions.
    variability=np.abs(core[:,:3]-far[:,:3]).mean(1)
    texture=np.clip((variability-14)/40,0,1)
    gain=(1.45+1.45*(1-strong)+.7*strong)*(1-.35*texture)
    delta=bg-inner
    spill=np.clip(((current-inner)*delta).sum(1)/(contrast**2+160),0,1)
    shift=.095*strong*spill
    u=np.clip((t-.5-shift)*gain+.5,0,1)
    u=u*u*(3-2*u)
    blend=np.clip(mag*scale/26,0,1)*np.clip((far[:,3]-238)/12,0,1)*ok
    # Fade the weak tail beyond a confirmed transition without affecting
    # distant fine structures. Otherwise partial correction leaves a second halo.
    confidence=np.zeros_like(alpha)
    confidence[y,x]=np.rint(255*blend).astype('uint8')
    k=2*round(scale*17)+1
    local=cv.dilate(confidence,np.ones((k,k),np.uint8))[y,x]/255.
    tail=np.clip((.29-t)/.16,0,1)*local
    final=(t+(u-t)*blend)*(1-tail)

    mix=blend*spill*np.clip((.97-t)*2.6,0,1)*(.5+.45*strong)
    out=a.copy()
    out[y,x,3]=np.rint(final*255).astype('uint8')
    out[y,x,:3]=np.rint(current+(inner-current)*mix[:,None]).astype('uint8')
    if np.count_nonzero((t>=.5)!=(final>=.5))>.003*np.count_nonzero(alpha>=128):
        return im,' · 경계 면적 확인 보류'
    result=Image.fromarray(out)
    result.info.update(im.info)
    return result,' · 8.2 경계 보정 '+str(np.count_nonzero(abs(final-t)>.02))+'픽셀'

def inspect(im):
    a=np.asarray(im)
    mask=a[:,:,3]
    y,x=np.where((mask>25)&(mask<230))
    if not len(y):return {},[]
    alpha=mask[y,x,None].astype('f')/255
    stats={}
    for name,bg in [('검정',0),('회색',128),('흰색',255)]:
        tone=a[y,x,:3].astype('f')
        comp=alpha*tone+(1-alpha)*bg
        stats[name]=int(np.count_nonzero(np.abs(comp-bg).mean(1)>20))
    perimeter=max(1,cv.countNonZero(cv.morphologyEx((mask>127).astype('uint8'),cv.MORPH_GRADIENT,np.ones((3,3),np.uint8)))/2)
    stats['width']=round(len(y)/perimeter,2)
    return stats,(['누끼 경계 번짐 확인'] if max(stats.values())/perimeter>im.width*.0025 else [])
