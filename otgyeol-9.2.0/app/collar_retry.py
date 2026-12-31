"""Retry folded pale shirt collars using the original, after all shape passes."""
from PIL import Image, ImageOps
import numpy as np
import cv2 as cv

def smooth(x,s):
    return cv.GaussianBlur(x.astype('f')[None,:],(0,1),s)[0]
def ease(x):
    x=np.clip(x,0,1)
    return x*x*(3-2*x)

def profile(src,im):
    W,H=src.size
    s=W/1200
    if W<1800 or not 1.2<H/W<1.8 or im.size!=src.size:return
    sz=(1200,round(H/s))
    raw=np.asarray(src.resize(sz))
    mask=np.asarray(im.getchannel('A').resize(sz))>145
    x,y,w,h=cv.boundingRect(np.uint8(mask))
    if not (810<w<1150 and 715<h<1260 and 120<y<600 and abs(x+w/2-600)<55):return
    alpha=mask.argmax(0)
    if not np.all((alpha[400:800]>=y)&(alpha[400:800]<=y+170)):return
    # Locate the collar against the neutral studio backdrop.
    rgb=raw[120:680,340:860].astype('f')
    bg=np.median(rgb[:45],axis=0)
    if np.percentile(bg,5)<196 or np.std(bg[:,1])>9:return
    diff=np.linalg.norm(rgb-bg,axis=2)
    fg=cv.morphologyEx(np.uint8(diff>26),cv.MORPH_OPEN,np.ones((6,5),'uint8'))
    edge=fg.argmax(0)+120
    e=smooth(edge,2)
    left=np.argmin(e[85:214])+85
    right=np.argmin(e[307:435])+307
    center=(right+left)/2+340
    c=round(center)-340
    slope=(e[right]-e[left])/(right-left)
    central=np.median(e[c-25:c+25])
    rise=central-(e[left]+e[right])/2
    if not (155<right-left<260 and abs(center-600)<70 and abs(slope)<.095 and 5<rise<42):return
    sign=rgb[int(central)-120+30,c]
    if min(sign)<135 or np.ptp(sign)>65 or np.max(abs(np.diff(e[left-40:right+40])))>4:return
    if min(e[left-48]-e[left],e[right+48]-e[right])<32:return
    if max(e[left-48]-e[left],e[right+48]-e[right])>93:return
    if not (170<central<505):return
    return center,central-1,float(np.median(alpha[580:621])),slope,left+340,right+340,alpha,e

def trial(src,im,front,scale):
    info=profile(src,im)
    if not info:return
    cx,cy,ty,slope,L,R,alpha,e=info
    s=im.width/1200
    theta=np.arctan(slope)
    co,si=np.cos(theta)/scale,np.sin(theta)/scale
    depth=153 if front else 120
    l,r,t,b=round(373*s),round(827*s),round((ty-65)*s),round((ty+depth+65)*s)
    box=l,t,r,b
    yy,xx=np.indices((b-t,r-l),dtype='f')
    X=(xx+l)/s-600;Y=(yy+t)/s-ty
    u=np.float32((cx+co*X-si*Y)*s);v=np.float32((cy+si*X+co*Y)*s)
    roi=cv.remap(np.asarray(src),u,v,cv.INTER_CUBIC)
    prev=np.array(im.crop(box))
    cols=np.arange(r-l)
    old=(prev[:,:,3]>127).argmax(0)
    if old.min()<4*s or old.max()>(125+65)*s:return
    # The reference edge is selected by a local gradient near the coarse boundary.
    bg=np.median(roi[:round(12*s)],axis=0)
    D=np.linalg.norm(roi.astype('f')-bg,axis=2).astype('f')
    near=(D>23)&(Y<115)
    pred=cv.morphologyEx(np.uint8(near),cv.MORPH_OPEN,np.ones((9,5),'uint8')).argmax(0)
    if pred.min()<10*s:return
    g=cv.GaussianBlur(D,(0,0),1.8)
    grad=cv.Sobel(g,cv.CV_32F,0,1,ksize=3)
    offset=np.arange(-round(8*s),round(8*s)+1)[:,None]
    scores=grad[pred+offset,cols]*np.exp(-.5*(offset/(4*s))**2)
    raw=smooth(pred+offset[scores.argmax(0),0]+.5,1.3*s)
    zone=abs(X[0])<148
    if np.percentile(scores.max(0)[zone],5)<9:return
    weight=ease((220-abs(X[0]))/53)
    new=raw*weight+old*(1-weight)
    if np.max(abs(new-old))>42*s or np.max(abs(np.diff(new)))>5.2:return
    before=float(np.percentile(abs(new-old)[zone],90)/s)
    if before<3.2:return
    # Keep the entire fold, collar points, label and upper stitches on one rigid transform.
    mix=ease((218-abs(X))/55)*ease((depth+35-Y)/60)
    shift=(old-new)[None,:]*ease((100-Y)/60)
    base=cv.remap(prev,xx,np.float32(yy+shift),cv.INTER_CUBIC,borderMode=cv.BORDER_REPLICATE)
    def normalized(pic):
        g=cv.cvtColor(pic[:,:,:3],cv.COLOR_RGB2GRAY)
        return cv.createCLAHE(4,(16,12)).apply(g)
    # Match texture only in the transition to the edited body, never inside the collar.
    a=normalized(roi);d=normalized(base)
    size=(round((r-l)/s*1.35),round((b-t)/s*1.35))
    flow=cv.DISOpticalFlow_create(cv.DISOPTICAL_FLOW_PRESET_MEDIUM).calc(cv.resize(a,size),cv.resize(d,size),None)
    flow=cv.resize(flow,(r-l,b-t))*float(s/1.35)
    flow=cv.GaussianBlur(flow,(0,0),6*s)
    flow=np.clip(flow,-29*s,29*s)*ease((yy-new)/float(22*s))[:,:,None]
    if front:
        # Align the opening to the existing button stand without displacing the upper corners.
        offset=float(np.median(flow[(abs(X)<27)&(Y>128)&(Y<151),0]))
        if abs(offset)>22*s:return
        slide=np.float32(offset*ease((Y-12)/120)*ease((157-abs(X))/110))
        roi=cv.remap(roi,xx-slide,yy,cv.INTER_CUBIC,borderMode=cv.BORDER_REPLICATE)
        flow=cv.remap(np.float32(flow),xx-slide,yy,1)
        flow[:,:,0]-=slide
    def warp(pic,f):
        return cv.remap(pic,np.float32(xx+flow[:,:,0]*f),np.float32(yy+flow[:,:,1]*f),cv.INTER_CUBIC,borderMode=cv.BORDER_REPLICATE)
    out=prev.copy()
    A=warp(roi,mix-1);B=warp(base,mix)
    out[:,:,:3]=np.uint8(np.rint(A*mix[:,:,None]+B[:,:,:3]*(1-mix[:,:,None])))
    edge=np.clip((yy-new)/(s*.9)+.5,0,1)
    change=(abs(X)<221)&(yy<np.maximum(old,new)+5*s)
    out[:,:,3]=np.where(change,np.rint(255*edge),prev[:,:,3])
    # Check for lost opaque areas, an interrupted edge or changed pixels on the patch border.
    actual=(out[:,:,3]>127).argmax(0)
    after=float(np.percentile(abs(actual-raw)[zone],90)/s)
    if after>1 or after>=before*.45:return
    if (out[:,:,3][(yy>actual+6*s)&zone]<150).any():return
    if np.any((out[:,:,3]<200)&(prev[:,:,3]>=200)&(yy>actual+6*s)&zone):return
    if np.max(np.abs(out[-1].astype(int)-prev[-1])) or np.any(out[:,[0,-1]]!=prev[:,[0,-1]]):return
    # Reject a reference containing a dark bar or equipment along the exposed fold.
    interior=(yy>actual+4*s)&(yy<actual+22*s)&zone
    if np.percentile(out[:,:,:3][interior],1)<112:return
    if np.max(abs(np.diff(actual[zone])))>7:return
    result=im.copy();result.paste(Image.fromarray(out),(l,t))
    return result,dict(box=[l,t,r,b],before=round(before,2),after=round(after,2),angle=round(float(np.degrees(theta)),2),description='원본 카라의 양 끝 높이를 맞추고 접힌 선과 봉제선을 함께 복원했습니다.')

def verify(im,rec):
    import hashlib
    part=im.crop(tuple(rec['box']))
    return hashlib.sha256(part.tobytes()).hexdigest()==rec['digest']

def apply(image,original,item,log):
    if item.get('protect_shape'):return image
    import qa,hashlib
    if (item.get('manual_change') or item.get('inspection_error') or item.get('collar_retry')
        or image.mode!='RGBA' or item.get('garment',{}).get('kind')!='top'
        or item['row'][2] not in ('정면','후면') or item.get('hanger920',{}).get('box')
        or item.get('zipper_edit') or '마네킹' in item.get('note','')):return image
    try:
        if not item.get('sha256') or qa.digest(original)!=item['sha256']:return image
        scale=1.
        transform=item.get('studio6',{}).get('transform')
        if transform:scale=transform[0][0]/image.width
        if not .84<scale<1.12:return image
        with Image.open(original) as file:
            src=ImageOps.exif_transpose(file).convert('RGB')
        candidate=trial(src,image,item['row'][2]=='정면',scale)
        if not candidate:return image
        output,rec=candidate
        rec['digest']=hashlib.sha256(output.crop(tuple(rec['box'])).tobytes()).hexdigest()
        item['collar_retry']=rec
        log('카라 재검사 통과 · '+rec['description'])
        return output
    except Exception as exc:
        item.pop('collar_retry',None)
        log('카라 대조 보류 · 기존 편집 유지 · '+str(exc)[:90])
        return image
