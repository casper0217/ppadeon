"""Small, reversible edits for confirmed waistband clips and pale collar facings."""
from functools import lru_cache
from pathlib import Path
from store910 import MODELS
from edit_timing import timed
from PIL import Image,ImageOps
import numpy as np
import cv2 as cv

@lru_cache(maxsize=1)
def model():
    import onnxruntime as ort
    opts=ort.SessionOptions()
    opts.intra_op_num_threads=4
    opts.enable_mem_pattern=False
    opts.graph_optimization_level=ort.GraphOptimizationLevel.ORT_ENABLE_BASIC
    return ort.InferenceSession(str((MODELS/'lama_fp32.onnx')),opts,providers=['CPUExecutionProvider'])

@timed('LaMa')
def candidate(pixels,area):
    a=pixels.astype('f').transpose(2,0,1)[None]/255
    pred=model().run(None,{'image':np.ascontiguousarray(a),'mask':area.astype('f')[None,None]})[0]
    if pred.shape!=(1,3,512,512) or not np.isfinite(pred).all():raise ValueError('invalid restoration')
    return np.clip(pred[0].transpose(1,2,0),0,255)

def quality(p,region):
    gray=cv.cvtColor(p.astype('f'),cv.COLOR_RGB2GRAY)
    grad=np.abs(cv.Sobel(gray,cv.CV_32F,1,0))+np.abs(cv.Sobel(gray,cv.CV_32F,0,1))
    return np.median(p[region],axis=0),float(grad[region].mean())

def waist(out,raw,patches,standard,rec):
    w,h=out.size
    k=w/1200
    if len(patches)!=2 or not patches[0][1]<600<patches[1][0]:return
    for l,r,t,b,*_ in patches:
        L,R,T,B=[round(v*k) for v in (l,r,t,b)]
        x=(L+R)//2;y=(T+B)//2
        if not (34<R-L<190 and 43<B-T<320 and 256<x<w-256 and 256<y<h-256):continue
        box=(x-256,y-256,x+256,y+256)
        a=np.array(out.crop(box))
        original=np.asarray(raw.crop(box))
        rgb=a[:,:,:3]
        alpha=a[:,:,3]
        ly=L-x+256;ry=R-x+256;bot=B-y+256
        edge=(alpha>140).argmax(0)
        pad=max(6,round(k*5))
        ends=np.r_[edge[ly-pad:ly],edge[ry:ry+pad]]
        if min(ends)<35 or max(ends)>bot-15 or np.ptp(ends)>.68*(R-L):continue
        xx=np.arange(512)
        yy=xx[:,None]
        line=np.interp(xx,[ly,ry-1],[np.median(ends[:pad]),np.median(ends[pad:])])
        # A separate neutral metal jaw must be visible above the waistband.
        probe=original[int(min(ends))-32:int(min(ends))-5,240:272]
        if np.median(np.ptp(probe,axis=2))>48 or np.median(probe)>211:continue
        cols=(xx>=ly)&(xx<ry)
        # Both joins must have opaque fabric context. Never include a belt loop outside the jaws.
        context=(yy>line+12)&(yy<bot-12)&(((xx>=ly-39)&(xx<ly-3))|((xx>ry+3)&(xx<=ry+39)))
        if context.sum()<400 or np.mean(alpha[context]>245)<.96:continue
        rec['regions'].append(['허리 집게',x,y])
        # Seek the first continuous fabric run beneath the metal rail, outside the jaws.
        gray=cv.cvtColor(original,cv.COLOR_RGB2GRAY)
        black=np.median(rgb[context].max(1))<70 and np.median(np.ptp(rgb[context],1))<28
        blue=np.median(rgb[context,2].astype(float)-rgb[context,0])>9
        if black or blue:
            cloth=(gray<72) if black else ((original[:,:,2].astype(int)-original[:,:,0]>4)&(gray<226))
            stable=cv.morphologyEx(cloth.astype('uint8'),cv.MORPH_OPEN,np.ones((17,3),'uint8'))
            rim=((stable>0)&(yy>line-58)).argmax(0)
            side=(xx<ly-2)|(xx>ry+2)
            valid=side&(abs(rim-edge)<46)&(rim>12)&(abs(xx-256)<184)&(edge>10)
            # Do not alter a real cutout or a seam. Require a short bright rail at the old edge.
            probeY=np.minimum(511,edge[None]+np.arange(9)[:,None])
            bad=(rgb[probeY,xx].mean(2)>82).any(0) if black else (rgb[probeY,xx,0].astype(int)-rgb[probeY,xx,2]>12).any(0)
            if (bad&valid).sum()>3:
                region=cv.dilate((bad&valid).astype('uint8')[None],np.ones((1,19),'uint8'))[0]>0
                region&=valid
                fixed=cv.GaussianBlur(np.where(valid,rim,edge).astype('f')[None],(0,1),2.25)[0]
                region=cv.morphologyEx(region.astype('uint8')[None],cv.MORPH_CLOSE,np.ones((1,11),'uint8'))[0].astype(bool)&valid
                fixed=np.where(region,fixed,edge)
                fixed=cv.GaussianBlur(fixed[None],(0,1),2.8)[0]
                region=cv.dilate(region.astype('uint8')[None],np.ones((1,11),'uint8'))[0].astype(bool)&side&(edge>10)
                repair=region&(yy>=np.minimum(fixed,edge)-9)&(yy<np.maximum(fixed,edge)+9)
                sample=np.clip(np.maximum(yy,rim+2),0,511)
                rgb[repair]=original[sample,xx][repair]
                alpha[repair]=np.clip((yy-fixed+.75)*200,0,255)[repair]
                edge=(alpha>140).argmax(0)
                rec['events'].append(f'허리선 봉 잔상 원본 대조 ({x}, {y})')
        if black:
            bright=cols&(yy>=edge)&(yy<edge+12)&(rgb.mean(2)>78)
            if 0<bright.sum()<550:
                rgb[bright]=rgb[np.minimum(yy+16,511),xx][bright]
                rec['events'].append('검은 허리선 밝은 잔상 정리')
        # Remove isolated spikes using neighbouring edge samples, keeping natural gathers.
        sm=cv.GaussianBlur(edge.astype('f')[None],(0,1),max(1,k*1.6))[0]
        target=np.clip(sm,line-4*k,line+4*k)
        mix=np.clip(np.minimum(xx-ly,ry-1-xx)/(3*k),0,1)
        curve=edge+(target-edge)*mix
        step=max(abs(np.diff(edge[ly-1:ry+1])))
        if step>max(1.5,k*.65) and np.max(abs(curve[cols]-edge[cols]))<8*k and np.max(abs(np.diff(curve[ly-1:ry+1])))<step:
            near=cols&(yy>=np.minimum(curve,edge)-2)&(yy<=np.maximum(curve,edge)+2)
            rows=np.minimum(511,np.maximum(yy,edge+3))
            rgb[near]=rgb[rows,xx][near]
            alpha[near]=np.clip((yy-curve+1)*208,0,255)[near]
            rec['events'].append(f'집게 경계 단차 완화 ({x}, {y})')
        if black:
            # A rail captured as a long plateau can extend beyond both clip joins.
            flat=abs(edge-np.median(edge[cols]))<2*k
            ids=np.flatnonzero(flat&(abs(xx-256)<R-L))
            if len(ids)>R-L and np.ptp(edge[cols])<4*k:
                lo=max(5,int(ids.min())-11);hi=min(505,int(ids.max())+11)
                if 0<edge[lo]<bot and 0<edge[hi]<bot and abs(edge[lo]-edge[hi])<12*k:
                    fit=np.interp(xx,[lo,hi],edge[[lo,hi]])
                    fit=cv.GaussianBlur(np.where((xx>=lo)&(xx<=hi),fit,edge)[None],(0,1),3)[0]
                    anchor=edge[max(0,lo-68):lo]
                    if len(anchor)>30:
                        signature=anchor-cv.GaussianBlur(anchor.astype('f')[None],(0,1),6)[0]
                        fit+=np.interp(xx,np.linspace(lo,hi,len(anchor)),np.clip(signature,-2.5,2.5))*np.clip(np.minimum(xx-lo,hi-xx)/12,0,1)
                    trim=(xx>=lo)&(xx<=hi)&(yy<=fit+4)&(yy>=edge-8)&(fit>edge)&(fit-edge<9*k)
                    alpha[trim]=np.minimum(alpha[trim],np.clip((yy-fit+1)*205,0,255)[trim])
                    rec['events'].append('집게 양옆 수평 돌출 완화')
            outside=(gray>180)&(abs(xx-256)>R-L)&(yy>line-15)&(yy<bot+90)
            air=cv.morphologyEx(outside.astype('uint8'),cv.MORPH_OPEN,np.ones((13,13),'uint8'))
            background=(cv.erode(air,np.ones((3,3),'uint8'))>0)&(alpha>0)
            if 0<background.sum()<2300:
                spill=(rgb.min(2)>175)&(gray>174)&(cv.dilate(air,np.ones((5,7),'uint8'))>0)
                alpha[background|spill]=0
                border=cv.dilate((alpha<60).astype('uint8'),np.ones((5,13),'uint8'))>0
                fringe=border&(rgb.min(2)>158)&(gray>145)&(abs(xx-256)>R-L)&(yy>line)&(yy<bot+90)
                if fringe.sum()<420:alpha[fringe]=0
                rec['events'].append('허리 바깥 배경 잔상 제거')
        area=(yy>curve+6)&(yy<bot-7)&(xx>ly+4)&(xx<ry-4)&(alpha>248)
        if standard and area.sum()>600:
            try:
                pixels=rgb.copy()
                pixels[alpha<100]=235
                pred=candidate(pixels,area)
                color,grad=quality(rgb,context)
                base,g0=quality(rgb,area)
                alt,g1=quality(pred,area)
                def score(c,g):
                    return float(np.mean(abs(c-color))+.45*abs(g-grad))
                before,after=score(base,g0),score(alt,g1)
                good=(grad>4 and .78*grad<g1<1.28*grad and np.max(abs(alt-color))<14 and
                      after+.8<before and np.mean(abs(pred[area]-rgb[area]))<19)
                rec['candidates'].append([x,y,round(before,2),round(after,2),bool(good)])
                if good:
                    weight=np.clip(cv.distanceTransform(area.astype('uint8'),cv.DIST_L2,3)/10,0,1)[:,:,None]
                    rgb[:]=np.rint(pred*weight+rgb*(1-weight))
                    rec['events'].append(f'LaMa 허리 부분 보정 ({x}, {y})')
            except Exception as exc:
                rec['warnings'].append('LaMa 보류 · 기존 원단 복원 유지 '+type(exc).__name__)
        edge2=(alpha>140).argmax(0)
        if max(abs(np.diff(edge2[ly-1:ry+1])))>max(5*k,step):
            rec['warnings'].append(f'허리선 단차 재검사 · 후보 취소 ({x}, {y})')
            continue
        out.paste(Image.fromarray(a),box)
        rec['warnings'].append(f'허리 주름·집게 자리 대조 ({x}, {y})')

def collar(out,raw,role,rec):
    w,h=out.size
    top=out.getchannel('A').getbbox()[1]
    if not .05*h<top<.32*h:return
    left=round(.325*w)
    box=(left,top,w-left,top+round(.125*h))
    src=np.asarray(raw.crop(box))
    dst=np.array(out.crop(box))
    rgb=dst[:,:,:3]
    alpha=dst[:,:,3]
    g=cv.cvtColor(src,cv.COLOR_RGB2GRAY)
    H,W=g.shape
    X=np.arange(W)
    Y=np.arange(H)[:,None]
    edge=(alpha>170).argmax(0)
    front=role=='정면'
    facing=(src[:,:,0]>184)&(src[:,:,2]>128)&(src[:,:,0].astype(int)-src[:,:,2]>19)&(src[:,:,0].astype(int)-src[:,:,2]<69)
    inside=(alpha>247)&(Y>edge+6)
    strip=(Y<.019*h)&inside
    if (strip&facing).sum()<w*3 or np.median(g[round(.022*h):round(.029*h),W//3:2*W//3])>133:return
    # Source and output must be in register away from the hanger.
    same=np.abs(src.astype('i2')-rgb).mean(2)<9
    if np.mean(same[inside])<.59:return
    # Keep the wire-covered top untouched. Restore side facings including both sides of their seam.
    if front:
        # Near the two collar edges, restore continuous panels, never a rectangle.
        d=abs(X-W/2)
        # Sample below the photographed edge so that a shifted shoulder never imports background.
        depth=Y-edge
        rim=(g<228)&(src[:,:,0].astype('i2')-src[:,:,2]>18)
        rim=cv.morphologyEx(rim.astype('uint8'),cv.MORPH_OPEN,np.ones((5,5),'uint8')).argmax(0)
        start=cv.GaussianBlur(rim.astype('f')[None],(0,1),3)[0]
        panel=np.clip((d-.049*w)/(.012*w),0,1)*np.clip((.153*w-d)/(.015*w),0,1)
        mix=panel*np.clip((.093*h-Y)/(.015*h),0,1)*(alpha>0)
        rows=np.maximum(Y,np.ceil(start+5).astype(int)).clip(0,H-1)
        rows=np.maximum(rows,np.where(d<.087*w,np.minimum(edge+round(.008*h),start+round(.006*h)),0).astype(int))
        projected=src[rows,X]
        # Avoid pulling a small dark hanger reflection into the pale top edge.
        shift=np.minimum(H-1,rows+round(.003*h))
        blemish=(projected.max(2)<143)&(depth<16)&(d<.083*w)&facing[shift,X]
        projected[blemish]=src[shift,X][blemish]
        src=src.copy()
        src[:]=np.where(((Y<.031*h)&(d>.049*w))[:,:,None],projected,src)
        # Do not reintroduce the diagonal wire above the inside facing.
        mix*=np.maximum(np.clip((.136*w-d)/(.012*w),0,1),np.clip((depth-18)/16,0,1))
        mix*=np.clip((242-src.mean(2))/6,0,1)
        # Find the crossbar under the label. Preserve all printing above its upper edge.
        mid=slice(round(.29*W),round(.71*W))
        gradient=g.astype('f')-np.roll(g.astype('f'),-round(h*.003),0)
        strength=((gradient[:,mid]>17)&(g[:,mid]>201)).mean(1)
        strength[:round(.043*h)]=0;strength[round(.075*h):]=0
        row=int(strength.argmax())
        if strength[row]<=.32:
            rec['warnings'].append('라벨 가림 여부 불확실 · 원본 대조')
            return
        if strength[row]>.32:
            end=row-round(.00125*h)
            label=inside&(Y>round(.04*h))&(Y<end)&(d<.066*w)
            if label.any() and np.median(g[label])>162:
                strip=np.clip((Y-.035*h)/(.007*h),0,1)*np.clip((.094*w-d)/(.018*w),0,1)
                mix=np.maximum(mix,strip*(Y<end)*inside)
                cut=(d<.115*w)&(Y>=end)&(Y<row+.004*h)&inside
                donor=src[np.minimum(Y+round(.008*h),H-1),X]
                if np.median(donor[cut])>159:
                    # Follow the small tilt of the bar, aligning by the luminance drop.
                    band_y=np.arange(row-7,row+12)
                    high=g[band_y].astype(float)-g[band_y+4].astype(float)
                    drop=band_y[high.argmax(0)]
                    valid=(high.max(0)>14)&(d<.083*w)
                    if valid.sum()<.042*w:return
                    slope,intercept=np.polyfit(X[valid],drop[valid],1)
                    if abs(slope)>.06:return
                    bar=slope*X+intercept
                    lower=bar+round(.0038*h)
                    upper=bar-round(.0023*h)
                    use=(Y>=upper)&(Y<=lower)&(d<.113*w)
                    # Interpolate the lower lining texture without copying label letters.
                    offset=np.clip(Y-lower,-round(.004*h),0)
                    rows=np.clip(np.rint(lower-offset*.67).astype(int),0,H-1)
                    donor=src[rows,X]
                    source=src.copy()
                    # At the trim, keep its varying edge and blend the transition.
                    inner=np.clip((.088*w-d)/(.009*w),0,1)
                    lateral=np.clip((.108*w-d)/(.012*w),0,1)
                    keep=np.clip((g.astype('f')-148)/32,0,1)
                    ramp=np.clip((Y-upper+5)/7,0,1)*np.clip((lower-Y+4)/7,0,1)
                    blend=np.maximum(use*inner,ramp*lateral*keep)
                    source[:]=np.rint(src*(1-blend[:,:,None])+donor*blend[:,:,None])
                    src=source
                    # Retain the already clean outer lining below the wire.
                    sidefade=np.clip((d-.065*w)/(.013*w),0,1)
                    mix*=1-sidefade*np.clip((Y-upper+round(.013*h))/round(.012*h),0,1)
                    mix=np.maximum(mix,strip*inside*np.clip((row+.014*h-Y)/(.006*h),0,1)*(1-sidefade))
                    rec['regions'].append(['넥 라벨',w//2,top+end-25])
                else:return
            else:return
        rgb[:]=np.rint(rgb*(1-mix[:,:,None])+src*mix[:,:,None])
        rec['events'].append('카라 안단 원본 대조 · 봉제선 보존')
    else:
        # Close only shallow notches over the light facing; avoid the sloping hanger.
        smooth=cv.GaussianBlur(edge.astype('f')[None],(0,1),w*.006)[0]
        lost=(Y>=smooth+1)&(Y<edge)&facing&(abs(X-W/2)<.113*w)&(edge-smooth<.007*w)
        if lost.any():
            rgb[lost]=src[lost];alpha[lost]=255
            rec['events'].append('후면 밝은 목둘레 원단 보존')
    rec['regions'].append(['카라',w//2,top+round(.023*h)])
    rec['warnings'].append('카라·라벨 및 옷걸이 겹침 확인')
    out.paste(Image.fromarray(dst),box)

def run(im,src,kind,role,standard):
    rec=dict(regions=[],events=[],warnings=[],candidates=[])
    if im.width<1600 or not im.getchannel('A').getbbox():return im,rec
    with Image.open(src) as photo:raw=__import__('landscape912').upright(photo).convert('RGB')
    if im.size!=raw.size:return im,rec
    out=im.copy()
    if kind=='bottom':
        import studio
        pic,a,detected,wood=studio.segment(raw)
        if detected=='bottom' and wood:waist(out,raw,studio.waist(pic,a,wood),standard,rec)
    elif kind=='long':collar(out,raw,role,rec)
    return out,rec



