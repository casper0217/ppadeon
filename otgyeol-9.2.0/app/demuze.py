from pathlib import Path
import cv2 as cv,numpy as np,json
from PIL import Image
def outline(m):
    _,lab,st,_=cv.connectedComponentsWithStats(m.astype('uint8'))
    if len(st)<2:raise ValueError('윤곽 없음')
    k=1+st[1:,4].argmax()
    x,y,w,h=map(int,st[k,:4])
    if w<90 or h<120:raise ValueError('작은 영역')
    body=lab[y:y+h,x:x+w]==k
    left=body.argmax(1);right=w-1-body[:,::-1].argmax(1)
    upper=body.argmax(0);lower=h-1-body[::-1].argmax(0)
    return (x,y,w,h),[(left+right-w+1)*.5/w,upper/h,lower/h]
def smooth(v,s):
    return cv.GaussianBlur(v.astype('float32')[:,None],(1,0),s).ravel()
def residual(v,j):
    return smooth(v if not j else (v-v[::-1])/2,max(1,len(v)*.017))
def features(m):
    box,curves=outline(m)
    return [float(np.percentile(abs(residual(c,j)),70)) for j,c in enumerate(curves)]
def apply(im,kind):
    if not kind:return im,''
    rules=json.loads(Path(__file__).with_name('style.json').read_text())[kind]
    w,h=im.size
    alpha=im.getchannel('A')
    m=np.asarray(alpha.resize((500,750)))>130
    try:(x,y,b,t),curves=outline(m)
    except ValueError:return im,' · 형태 확인'
    if x<3 or y<3 or x+b>497 or y+t>747:return im,' · 화면 경계 형태 보류'
    Y,X=np.mgrid[0:750,0:500].astype('f')
    U=(X-x)/b;V=(Y-y)/t
    def fade(z):return np.clip(z,0,1)**2*(3-2*np.clip(z,0,1))
    paired=json.loads(Path(__file__).with_name('paired30.json').read_text())[kind]
    fields=[]
    for j,c in enumerate(curves):
        r=residual(c,j)
        gain=np.clip(1-rules[j]/max(.0001,float(np.percentile(abs(r),70))),0,.85)
        gain=min(gain,paired[j])
        if not j:
            r-=np.median(r)
            dx=np.interp(Y-y,np.arange(t),r)*b*gain
            dx*=fade(V/.12)*fade((1-V)/.12)
            dx*=fade((U+.02)/.18)*fade((1.02-U)/.18)
            fields.append(np.clip(dx,-.018*b,.018*b))
        else:
            # Compare opposing hem sections, excluding openings and protruding straps.
            edge=smooth(c,len(c)*.012)
            ok=(abs(c-c[::-1])<.085)&(abs(c-edge)<.022)
            shift=smooth(np.where(ok,r,0),len(c)*.025)*gain*t
            if j==1 and kind=="bottom":
                center=np.arange(b)/b-.5
                belt=(abs(center)<.32)&(edge<.1)
                if belt.sum()>.36*b:
                    curve=np.polyfit(center[belt],edge[belt],2)
                    bow=np.clip(-curve[0]*.05-.002,0,.018)
                    shift+=bow*t*fade(1-(center/.29)**2)
            d=np.interp(X-x,np.arange(b),shift)
            local=np.interp(X-x,np.arange(b),edge)
            if j==1 and kind!='bottom':d*=fade((abs(U-.5)-.17)/.12)
            if j==2 and kind=='long':d*=fade((abs(U-.5)-.11)/.13)
            d*=fade(1-abs(V-local)/.24)*fade(U/.08)*fade((1-U)/.08)
            fields.append(np.clip(d,-.018*t,.018*t))
    dx,dy=fields[0],fields[1]+fields[2]
    for f in (dx,dy):
        f[:]=cv.GaussianBlur(f,(0,0),5)
        f*=min(1,.19/max(.001,max(abs(g).max() for g in np.gradient(f))))
    # Reject candidates with new clipping, area loss or worse bilateral balance.
    before=np.array(features(m));best=0;choice=0
    for scale in (1.,.55):
        a=cv.remap(m.astype('uint8'),(X+scale*dx).astype('f'),(Y+scale*dy).astype('f'),cv.INTER_NEAREST)
        if abs(a.sum()/float(m.sum())-1)>.015:continue
        err=np.array(features(a))
        score=np.maximum(before-rules,0).sum()-np.maximum(err-rules,0).sum()
        if score>best+.00025 and (err-before).max()<.003:best,choice=score,scale
    if not choice:return im,' · 형태 원본 유지'
    src=np.array(im.convert('RGBa'));dst=np.empty_like(src)
    for start in range(0,h,256):
        yy,xx=np.mgrid[start:min(h,start+256),:w].astype('f')
        grid=(xx*500/w,yy*750/h)
        mx=xx+cv.remap(dx.astype('f'),*grid,cv.INTER_LINEAR)*(choice*w/500)
        my=yy+cv.remap(dy.astype('f'),*grid,cv.INTER_LINEAR)*(choice*h/750)
        dst[start:start+len(xx)]=cv.remap(src,mx,my,cv.INTER_LINEAR)
    out=Image.fromarray(dst,'RGBa').convert('RGBA')
    out.info.update(im.info)
    return out,' · 데뮤즈 형태 보정 '+str(choice)


def finish_edges(im,kind):
    if not kind:return im,''
    w,h=im.size
    alpha=np.array(im.getchannel('A'))
    small=cv.resize(alpha,(800,1200),interpolation=cv.INTER_AREA)
    n,lab,stats,_=cv.connectedComponentsWithStats((small>55).astype('uint8'))
    if n<2:return im,' · 외곽선 확인'
    k=stats[1:,4].argmax()+1
    if stats[k,4]<55000:return im,' · 외곽선 확인'
    primary=(lab==k).astype('uint8')
    valid=stats[:,4]>.0025*stats[k,4]
    valid[0]=False
    core=valid[lab].astype('uint8')
    keep=cv.dilate(core,np.ones((13,13),np.uint8))
    new=alpha.copy()
    new[cv.resize(keep,(w,h),interpolation=cv.INTER_NEAREST)==0]=0
    notes=[]
    if np.count_nonzero((new==0)&(alpha>55))>20:notes.append('분리 잔상 정리')
    if kind in ('top','long'):
        # Only remove a thin, centered neck extension surrounded by empty space.
        counts=primary.sum(1)
        wide=np.flatnonzero(counts>95)
        if len(wide) and 25<wide[0]<340:
            stop=wide[0]
            ys,xs=np.where(primary[:stop])
            if len(xs)>35 and np.ptp(ys)>28 and np.max(abs(xs-400))<77 and np.median(counts[np.unique(ys)])<18:
                if kind=='top' and np.ptp(xs)<55:
                    new[:int((stop-2)*h/1200)]=0
                    notes.append('상단 고리 정리')
                else:notes.append('목선 옷걸이 확인')
    if np.count_nonzero((alpha>110)&(new==0))>.008*np.count_nonzero(alpha>110):return im,' · 외곽 손실 우려 보류 확인'
    if not np.array_equal(alpha,new):im.putalpha(Image.fromarray(new))
    return im,''.join(' · '+v for v in notes)
