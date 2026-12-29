from PIL import Image
import numpy as np,cv2 as cv
from pathlib import Path

def tag(im,rgb):
    w,h=im.size
    rect=im.getchannel('A').point(lambda v:255 if v>135 else 0).getbbox()
    if not rect:return ''
    x,y,r,b=rect;W=r-x;H=b-y
    if W<500:return ''
    notes=''
    for side in (0,1):
        width=int(.26*W)
        l=x if not side else r-width
        t=y+int(.24*H)
        box=(l,t,l+width,b)
        p=np.array(im.crop(box));raw=rgb[t:b,l:l+width]
        if not side:p=p[:,::-1];raw=raw[:,::-1]
        m=p[:,:,3]>125
        edge=width-1-m[:,::-1].argmax(1)
        edge[~m.any(1)]=-1
        edge=cv.medianBlur(edge.astype('f')[:,None],5).ravel()
        # Locate inward and outward steps delimiting a narrow missing strip.
        k=max(4,int(W*.006))
        drop=edge[:-k]-edge[k:]
        starts=np.where(drop>.005*W)[0];ends=np.where(drop<-.005*W)[0]+k
        if not len(starts) or not len(ends):continue
        gray=cv.cvtColor(raw,cv.COLOR_RGB2GRAY)
        contrast=cv.morphologyEx(gray,cv.MORPH_GRADIENT,np.ones((5,5),np.uint8))
        for i in np.split(starts,np.where(np.diff(starts)>1)[0]+1):
            a=int(i[np.argmax(drop[i])])
            z=ends[(ends>a+.024*H)&(ends<a+.145*H)]
            if not len(z) or a<k:continue
            j=int(z[0])
            end=min(len(edge)-1,j+2*k)
            j+=int(np.argmax(drop[j-k:end-k]*-1))
            j=min(len(edge)-1,j+k//3)
            if min(edge[a:j+1])<.12*width or max(abs(drop[a]),abs(drop[j-k-k//3]))>.036*W:continue
            rows=np.arange(a,j+1)
            pred=np.interp(rows,[a,j],edge[[a,j]])+np.sin(np.pi*(rows-a)/(j-a))*W*.0015
            gap=pred-edge[rows]
            if not .004*W<np.median(gap)<.032*W or np.mean(gap>.002*W)<.68:continue
            yy,xx=np.indices((len(rows),width))
            holes=(xx>edge[rows,None])&(xx<pred[:,None])&(p[a:j+1,:,3]<230)
            inside=(xx<edge[rows,None]-3)&(xx>edge[rows,None]-k)
            if not holes.any() or not inside.any():continue
            colors=raw[a:j+1][holes].astype('f')
            base=np.median(colors,0)
            diff=np.linalg.norm(base-np.median(raw[a:j+1][inside],0))
            texture=np.mean(contrast[a:j+1][holes]>35)
            if diff<22 or texture<.012:continue
            cx=l+int(np.median(pred)) if side else l+width-int(np.median(pred))
            pos=f' ({cx}, {t+(a+j)//2})'
            notes+=' · 소매 장식 의심'+pos
            if np.ptp(base)>32 or np.mean(np.linalg.norm(colors-base,axis=1)<43)<.65 or texture>.38:break
            # Keep the original print, never transfer pixels from the other sleeve.
            keep=((holes | ((xx>pred[:,None]-1.65*np.median(gap)) & (np.linalg.norm(raw[a:j+1]-base,axis=2)<45))) & (xx<pred[:,None]-1))
            p[a:j+1][keep,:3]=raw[a:j+1][keep]
            p[a:j+1][keep,3]=255
            im.paste(Image.fromarray(p if side else p[:,::-1]),box[:2])
            notes+=' 원본 복원 확인'
            break
    return notes

def align(im):
    a=im.getchannel('A')
    rect=a.point(lambda v:255 if v>150 else 0).getbbox()
    if not rect:return im,''
    x,y,r,b=rect;w=r-x;h=b-y
    if h>w*1.25 or w<500:return im,' · 어깨 교정 보류'
    H=int(h*.44)
    box=(x,y,r,y+H)
    p=np.array(im.crop(box))
    edge=(p[:,:,3]>150).argmax(0).astype('f')
    def smooth(v):return cv.GaussianBlur(v[:,None],(1,0),w*.009).ravel()
    z=smooth(edge)
    u=np.abs((np.arange(w)+.5)/w-.5)
    zone=(u>.165)&(u<.29)
    delta=(z-z[::-1])*.5
    if np.percentile(abs(delta[zone]),90)>.035*h or np.max(z[zone])>.39*h:return im,' · 어깨 좌우 차이 확인'
    weight=np.clip((u-.115)/.055,0,1)*np.clip((.355-u)/.06,0,1)
    shift=smooth(np.clip(delta,-.018*h,.018*h)*weight)
    Y,X=np.indices((H,w),dtype='f')
    D=Y+shift[None,:]*np.clip((H-1-Y)/(.13*h),0,1)*np.clip(Y/(.055*h),0,1)
    if np.min(np.diff(D,axis=0))<.65:return im,' · 어깨 변형 보류'
    q=np.array(Image.fromarray(cv.remap(np.array(Image.fromarray(p).convert('RGBa')),X,D.astype('f'),cv.INTER_LINEAR),'RGBa').convert('RGBA'))
    after=smooth((q[:,:,3]>150).argmax(0).astype('f'))
    err=lambda z:np.mean(abs(z-z[::-1])[zone])
    if err(after)>=err(z)*.85:return im,' · 어깨 원본 유지'
    out=im.copy();out.paste(Image.fromarray(q),box[:2])
    return out,f' · 어깨 윤곽 평균 높이차 {err(z):.1f}→{err(after):.1f}px'
