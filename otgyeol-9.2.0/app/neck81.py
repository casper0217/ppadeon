import numpy as np, cv2 as cv
from PIL import Image

def repair(im):
    w,h=im.size
    box=im.getchannel('A').point(lambda v:255 if v>127 else 0).getbbox()
    if not box:return im,''
    l,t,r,b=box
    if not (.4*w<r-l<.96*w and .38*h<b-t<.88*h):return im,''
    scale=w*.36/600
    roi=(round(.32*w),t,round(.68*w),t+round(110*scale))
    p=np.array(im.crop(roi))
    small=cv.resize(p,(600,110),interpolation=cv.INTER_AREA).astype('f')
    red,g,blue,a=small.transpose(2,0,1)
    yy,xx=np.indices(a.shape)
    ok=(a>180)&(abs(xx-300)<108)
    white=(g>156)&(np.ptp(small[:,:,:3],2)<38)&ok
    fabric=np.median(g[52:80,270:330])
    if fabric<150:
        seed=white&(yy<58)
        if fabric>105:seed &= (g>177)&(yy<33)
        if seed[:16,265:335].sum()<250 or seed[36:,275:325].sum()>60:return im,''
        # Require strong contrast on both sides of the collar centre.
        if min(seed[:35,245:285].sum(),seed[:35,315:355].sum())<100:return im,''
        kind='contrast'
    elif fabric>185 and np.median((g-blue)[54:85,265:335])>4:
        seed=ok&(blue-g>0)&(g>130)&(yy<85)
        if seed[:27,260:340].sum()<300:return im,''
        kind='curve'
    else:return im,''
    joined=cv.morphologyEx(seed.astype('uint8'),cv.MORPH_CLOSE,np.ones((5,7),np.uint8))
    n,lab,stats,_=cv.connectedComponentsWithStats(joined)
    ids=[i for i in range(1,n) if stats[i,1]<15 and stats[i,4]>80]
    mask=np.isin(lab,ids)&seed
    if not mask.any():return im,''
    y,x=np.where(mask)
    if not (94<np.ptp(x)<214 and 550<len(x)<4900 and 10<y.max()<84):return im,''
    if kind=='curve' and (min(mask[22:,:260].sum(),mask[22:,340:].sum())<35 or mask[40:,270:330].sum()>45):return im,''
    if kind=='contrast' and np.median(g[48:70,265:335])>145:return im,''
    mask=cv.dilate(mask.astype('uint8'),cv.getStructuringElement(cv.MORPH_ELLIPSE,(9,11)))
    mask=cv.resize(mask,(p.shape[1],p.shape[0]),interpolation=cv.INTER_NEAREST)

    rgb=p[:,:,:3].copy()
    if kind=='contrast' and y.max()<35:
        # Reuse ribbing in the same column and feather its transition.
        deepest=np.max(np.where(mask,np.arange(len(mask))[:,None],0),axis=0)
        row=np.arange(len(mask))[:,None]
        donor=np.clip(2*deepest+2-row,0,len(mask)-1)
        fixed=rgb[donor,np.arange(len(deepest))]
        mask=((row<=deepest)&(deepest>0)).astype('uint8')
    elif kind=='contrast':
        # Follow the inside of the denim stand. Avoid sampling the background.
        row,col=np.indices(mask.shape)
        u=col/scale
        toward=np.where(u<300,1,-1)
        source_x=np.clip(col+np.rint(toward*scale*18).astype(int),0,mask.shape[1]-1)
        source_y=np.where(row<22*scale,row+round(25*scale),row)
        fixed=rgb[source_y,source_x]
        inner=(u>261)&(u<363)&(row<23*scale)
        fixed[inner]=rgb[(row+round(26*scale))[inner],col[inner]]
        border=np.clip((row/scale-11+np.minimum(12,((u-310)/19)**2))*.7,0,1)
        p[:,:,3]=np.minimum(p[:,:,3],np.rint(255*border))
    else:
        # Include the shadow on the lower edge of a pale hanger.
        mask=cv.dilate(mask,cv.getStructuringElement(cv.MORPH_ELLIPSE,(int(6*scale)|1,int(9*scale)|1)))
        fixed=cv.inpaint(rgb,mask,max(3,round(scale*5)),cv.INPAINT_TELEA)
    blend=cv.GaussianBlur(mask.astype('f'),(0,0),scale*1.15)[...,None]
    p[:,:,:3]=np.clip(rgb*(1-blend)+fixed*blend,0,255).astype('uint8')
    out=im.copy()
    out.paste(Image.fromarray(p),roi[:2])
    return out,' · 8.1 목 안쪽 옷걸이 복원 · 목선 확인'
