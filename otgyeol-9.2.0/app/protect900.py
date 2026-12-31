"""Local fabric protection for front and rear sleeveless photographs."""
import numpy as np
import cv2 as cv
import re
from PIL import Image
import local_ai

def guard(raw,line,edge,t,h,metal):
    g=cv.cvtColor(raw,cv.COLOR_RGB2GRAY)
    x=np.arange(g.shape[1])
    body=raw[t:t+h+60,360:415]
    mid=np.median(body)
    if np.median(np.ptp(body,2))>30:
        textile=(np.ptp(raw,2)>26)&(g<195)
    elif mid<92:
        textile=g<min(91,mid+32)
    else:
        return line
    textile=cv.morphologyEx(textile.astype('uint8'),cv.MORPH_OPEN,np.ones((4,4),'uint8'))
    # Follow only material connected to the interior, stopping at a real gap.
    band=(x>line[:,None]-100)&(x<line[:,None]+12)
    textile=cv.morphologyEx(textile,cv.MORPH_CLOSE,np.ones((5,7),'uint8'))
    bound=np.where(band&(textile>0),x,480).min(1)
    bound=cv.medianBlur(bound.astype('f')[:,None],5).ravel()
    bound=np.maximum(bound,edge)
    y=np.arange(len(edge))
    hits=(y>=t-25)&(y<t+h+106)&(bound<line-2)&(bound>line-94)
    # Interpolate hidden points between exposed textile edges. No extension outside input alpha.
    if hits.sum()<9:return line
    guarded=line.copy()
    guarded[hits]=bound[hits]+1
    for ix in [t,t+h-1]:
        a=max(0,ix-57); b=min(len(y),ix+58)
        left=y[hits&(y<ix-9)&(y>=a)]
        right=y[hits&(y>ix+9)&(y<b)]
        if len(left)<4 or len(right)<4:continue
        l=left[-4];r=right[3]
        seg=np.arange(l,r+1)
        interp=np.interp(seg,[l,r],guarded[[l,r]])
        guarded[seg]=np.minimum(guarded[seg],np.maximum(interp,edge[seg]))
    if np.median(np.ptp(body,2))>30:
        q=t+h
        left=y[(y>q-122)&(y<q-43)&hits]
        right=y[(y>q+12)&(y<q+84)&hits]
        if len(left)>6 and len(right)>6:
            l=left[max(0,len(left)-20)];r=right[min(len(right)-1,16)]
            guarded[l:r]=np.interp(y[l:r],[l,r],guarded[[l,r]])
    filt=cv.GaussianBlur(guarded.astype('f')[:,None],(1,15),2.6).ravel()
    return np.minimum(line,cv.GaussianBlur(filt[:,None],(1,31),5).ravel())

def neck(im,raw,box,rec):
    w=im.width
    top=max(0,box[1]-round(.026*w))
    rect=(round(.30*w),top,round(.70*w),top+round(.112*w))
    zone=np.array(im.crop(rect).resize((1600,448)))
    src=np.array(raw.crop(rect).resize((1600,448)))
    if np.median(src[300:360,550:1050])>80:return
    changed=False
    for right in (False,True):
        photo=src[:,::-1] if right else src
        dst=zone[:,::-1] if right else zone
        g=cv.cvtColor(photo[:,:800],cv.COLOR_RGB2GRAY)
        dark=cv.morphologyEx((g<73).astype('uint8'),cv.MORPH_OPEN,np.ones((3,3),'uint8'))>0
        y=np.arange(len(g))[:,None];x=np.arange(800)
        start=dark.argmax(0)
        gap=((~dark)&(y>start)).argmax(0)
        low=(dark&(y>gap)).argmax(0)
        alpha=dst[:,:800,3]
        prev=(alpha>127).argmax(0)
        ok=(gap-start>7)&(low-gap>14)&(low-gap<46)&(prev-start>16)&(start>10)&(start<220)&(x>130)&(x<570)
        ix=x[ok]
        if len(ix)<15 or np.ptp(ix)>155:continue
        a=int(ix[0]);b=int(ix[-1])
        if np.median(g[((y>=gap)&(y<low)&ok)])<90:continue
        # Validate rod using a separate SAM 2 prompt on the source crop.
        if getattr(local_ai,'skip_rod_sam',False):
            rec['warnings'].append('최소형 · 목선 장비 원본 대조 필요')
            continue
        seed=int(ix[len(ix)//2]);sy=int((gap[seed]+low[seed])//2)
        wire=((g>73)&(g<202)&(np.ptp(photo[:,:800],2)<38))
        ref=wire&(y>sy-85)&(y<sy+55)&(x>=a-8)
        try:
            seg=local_ai.select(cv.imencode('.png',photo[:,:800,::-1])[1],seed,sy,ref)
            test=(y>=gap)&(y<low)&ok
            score=float(seg[test].mean())
            rec.setdefault('sam_rod',[]).append(round(score,3))
            if score<.55 or seg[dark].mean()>.12:
                rec['warnings'].append('목선 장비 분리 불확실 · 원본 대조 필요')
                continue
        except Exception:
            rec['warnings'].append('목선 SAM 2 확인 실패')
            continue
        # Find where the backdrop returns above the inside of the collar.
        visible=x[(x>b+20)&(x<b+200)&(start>start[b])&(start<260)&(g[np.maximum(start-9,0),x]>210)]

        if len(visible)<12:continue
        end=int(visible[6])
        if not 12<end-b<185:continue
        left=max(0,a-100);rightend=min(799,end+120)
        boundary=start.astype(float)
        boundary[b:end+1]=np.interp(x[b:end+1],[b,end],start[[b,end]])
        contour=cv.GaussianBlur(boundary[None],(11,1),2)[0]
        target=np.clip((y-contour+0.5)*210,0,255).astype('uint8')
        near=(x>=left)&(x<rightend)&(start>0)&(prev>0)&(prev-contour<124)&(contour<248)
        add=(target>alpha)&near&(y<=prev+1)
        bridge=(x>=a-1)&(x<=end)
        bar_top=np.polyval(np.polyfit(ix,gap[ix],1),x)
        bar_end=np.polyval(np.polyfit(ix,low[ix],1),x)
        fill=add&(~dark | (bridge&(y>=bar_top-3)&(y<bar_end+5)))

        if not 200<add.sum()<16000:continue
        # Preserve visible pixels. Use nearby same-column knit only across the rod.
        sy2=np.maximum(prev,np.where(ok,low,start))+22
        rows=np.clip(sy2+(y-contour).astype(int)%64,0,447)
        donor=photo[rows,x].copy()
        # Avoid sampling stitches, specular hardware or light backdrop from the neck edge.
        donor=cv.medianBlur(donor,3)
        donor=np.minimum(donor,62)
        fill|=add&(g>68)
        if not fill.any() or np.mean(g[rows,x][fill]>98)>.03:
            rec['warnings'].append('목선 복원 원단 부족')
            continue
        dst[:,:800,:3][add]=photo[:,:800][add]
        dst[:,:800,:3][fill]=donor[fill]
        alpha[add]=target[add]
        rec['events'].append('목선 노출 원단 보존 · 가림부 복원 '+('우' if right else '좌'))
        rec['warnings'].append('목선 가림부 복원 확인 '+('우' if right else '좌'))
        changed=True
    if changed:
        patch=Image.fromarray(zone).resize(im.crop(rect).size)
        if w==4000:im.paste(patch,rect)
        else:
            before=im.crop(rect)
            diff=np.asarray(patch.getchannel('A')).astype(int)-np.asarray(before.getchannel('A'))
            im.paste(patch,rect,Image.fromarray((diff>20).astype('uint8')*255))

def review(checks,rec,width):
    out=[];seen=set()
    for msg in checks:
        match=re.search(r'핀 후보 확인 \((\d+), (\d+)\)',msg)
        if match:
            u,v=map(int,match.groups())
            key=next(((x,y) for name,x,y in rec['regions'] if name=='옆선 부품' and np.hypot(u-x,v-y)<.007*width),None)
            if key:
                if key in seen:continue
                seen.add(key)
                msg=f'판단 보류 · 옆선 장식 또는 핀 원본 대조 {key}'
        if msg not in out:out.append(msg)
    rec['review900']={'보정 이력':rec['events'][:],'확인 대상':out[:]}
    return out


