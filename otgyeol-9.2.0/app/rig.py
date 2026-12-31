import learn30
import numpy as np,cv2 as cv
from PIL import Image

def facing_patch(raw,alpha,w):
    """Find a continuous cream binding touching both sides of a dark back."""
    h,n=alpha.shape
    col=np.arange(n)
    row=np.arange(h)[:,None]
    gray=cv.cvtColor(raw,cv.COLOR_RGB2GRAY)
    edge=(alpha>175).argmax(0)
    red,g,blue=raw.astype('i2').transpose(2,0,1)
    warm=(red-blue>19)&(red-blue<64)&(red>180)&(g>154)&(blue>125)
    band=warm&(row>edge-.033*w)&(row<=edge+.006*w)
    kernel=cv.getStructuringElement(cv.MORPH_ELLIPSE,(max(3,round(w*.003)|1),5))
    band=cv.morphologyEx(np.uint8(band),cv.MORPH_OPEN,kernel)
    _,lab,stats,_=cv.connectedComponentsWithStats(band)
    pieces=[j for j,(x,y,b,c,a) in enumerate(stats[1:],1)
            if .13*w<b<.28*w and abs(x+b/2-n/2)<.035*w and a>.0015*w*w]
    if len(pieces)!=1:return
    part=lab==pieces[0]
    top=part.argmax(0)
    end=h-1-part[::-1].argmax(0)
    valid=part.any(0)&(abs(end-edge)<.009*w)&(top>5)&(edge+.012*w<h)
    idx=np.flatnonzero(valid)
    if len(idx)<.13*w or np.max(np.diff(idx))>.006*w:return
    core=idx[abs(idx-n/2)<.05*w]
    if len(core)<.093*w or not .008*w<np.median(edge[core]-top[core])<.028*w:return
    if np.median(gray[edge[core]+round(.01*w),core])>128:return
    if np.median(gray[top[core]-5,core])<220:return
    # Follow the actual facing. Neutral wire above the seam is excluded.
    line=cv.GaussianBlur(np.interp(col,idx,top[idx]).astype('f')[None],(0,1),max(1,w*.001))[0]
    rim=np.clip((row-line+1)*127,0,255).astype('uint8')
    keep=(col>=idx[0])&(col<=idx[-1])&(row<=end+2)&(rim>0)
    if not keep.any() or np.mean(warm[keep])<.86:return
    # Taper to the two real shoulder peaks, including pale fabric that
    # becomes almost indistinguishable from the studio backdrop at the ends.
    base=np.argmax((gray<140)&(row>=edge-.006*w),axis=0)
    base=cv.GaussianBlur(base.astype('f')[None],(0,1),w*.002)[0]
    ends=[]
    for sign,bound in ((-1,idx[0]),(1,idx[-1])):
        near=np.flatnonzero((abs(col-bound)<.033*w)&(abs(base-edge)<.006*w))
        if not len(near):return
        peak=near[np.argmin(base[near])]
        anchor=peak-sign*max(round(.017*w),sign*(peak-bound)+round(.009*w))
        if not 0<=anchor<n or sign*(peak-anchor)<4:return
        side=np.arange(anchor,peak+sign,sign)
        line[side]=np.linspace(line[anchor],base[peak],len(side))
        ends.append(peak)
    line[ends[0]:ends[1]+1]=cv.GaussianBlur(line[None,ends[0]:ends[1]+1],(0,1),w*.0015,borderType=cv.BORDER_REPLICATE)[0]
    rim=np.clip((row-line+1)*127,0,255).astype('uint8')
    keep=(col>=ends[0])&(col<=ends[1])&(row<=edge+4)&(rim>0)
    return keep,rim

def rear_facing(image,mask,source):
    w,h=image.size
    if w<1500:return False
    l=round(.32*w)
    box=(l,0,w-l,round(.24*h))
    alpha=np.array(mask.crop(box))
    raw=source[:box[3],l:w-l]
    found=facing_patch(raw,alpha,w)
    if found is None:return False
    keep,rim=found
    out=np.array(image.crop(box))
    out[keep]=raw[keep]
    alpha[keep]=np.maximum(alpha[keep],rim[keep])
    image.paste(Image.fromarray(out),box)
    mask.paste(Image.fromarray(alpha),box)
    return True

def clean(image,mask):
    w,h=image.size
    if w<1000 or not .6<w/h<.75:return image,mask,''
    a=np.asarray(image)
    probe=a[::10,::10]
    dark=probe.max(2)<135
    if min(dark[int(h*.038):int(h*.07),int(w*x):int(w*(x+.009))].mean() for x in (.03,.063))<.38:return image,mask,''
    v=a.max(2)
    m=((v<104)|((v-a.min(2)>36)&(v<225))).astype('uint8')
    m=cv.morphologyEx(m,cv.MORPH_CLOSE,np.ones((9,9),np.uint8))
    m=cv.morphologyEx(m,cv.MORPH_OPEN,cv.getStructuringElement(cv.MORPH_ELLIPSE,(int(w*.022)|1,int(h*.003)|1)))
    m[int(h*.25):int(h*.8),int(w*.33):int(w*.67)]=1
    raw=((v<125)&(np.asarray(mask)>100)).astype(np.uint8)
    raw=cv.morphologyEx(raw,cv.MORPH_OPEN,np.ones((11,int(w*.025)),np.uint8))
    c=max(cv.findContours(m,cv.RETR_EXTERNAL,cv.CHAIN_APPROX_SIMPLE)[0],key=cv.contourArea)
    if cv.contourArea(c)<w*h*.21:return image,mask,''
    m.fill(0);cv.drawContours(m,[c],0,255,-1)
    original=np.asarray(mask)
    # Apply the silhouette only along the sides, below shoulder height.

    m[:int(.24*h),int(.18*w):int(.82*w)]=255
    m[:,int(.27*w):int(.74*w)]=255
    side=cv.GaussianBlur(cv.dilate(m,np.ones((3,3),np.uint8)),(7,7),1.25)
    if not (v[int(.95*h):]<140).any():side[int(.95*h):]=0
    # Clear detached floor hardware only across a verified background gap.
    floor=np.where((v[int(h*.87):]<130).sum(1)>w*.011)[0]
    last=int(.87*h)+(floor[-1]+1 if len(floor) else 0)
    if last<h*.963 and (v[last:last+int(.012*h)]<145).mean()<.0003:
        side[last+int(.012*h):]=0
    alpha=np.minimum(original,side)
    note=' · 측면 보정'
    lost=(original>175)&(alpha<90)&(v<95)
    if cv.morphologyEx(lost.astype(np.uint8),cv.MORPH_OPEN,np.ones((9,int(w*.014)),np.uint8)).sum()>.00015*w*h:
        alpha=original.copy()
        note=' · 측면 보정 취소 · 소매 확인'
    # A wide empty gap separates the bottom rail from the garment.
    strip=(v[int(.86*h):int(.985*h),int(.22*w):int(.78*w)]<165).sum(1)
    rows=np.flatnonzero(strip>.003*w)
    stop=int(.86*h)+(int(rows[-1])+1 if rows.size else 0)
    if stop<h*.947 and np.max(strip[stop-int(.86*h):])<w*.003:
        alpha[stop+int(.018*h):]=0
    l,r=int(.32*w),int(.68*w)
    end=int(.24*h)
    top=alpha[:end,l:r]
    roi=a[:end,l:r].copy()
    gray=cv.cvtColor(roi,cv.COLOR_RGB2GRAY)
    yy=np.arange(end)[:,None]
    # Estimate the upper fabric boundary from wide continuous regions.
    for cutoff in (155,120,95):
        solid=((gray<cutoff)&(top>100)).astype('uint8')
        support=cv.morphologyEx(solid,cv.MORPH_OPEN,np.ones((9,int(.017*w)),np.uint8))
        y=np.argmax(support,axis=0).astype('float32')
        valid=(y>.066*h)&(y<.218*h)
        if valid.mean()<.78:continue
        y=np.interp(np.arange(len(y)),np.flatnonzero(valid),y[valid]).astype('float32')
        y=cv.morphologyEx(y[:,None],cv.MORPH_OPEN,np.ones((int(.023*w),1),np.uint8))
        y=cv.GaussianBlur(y,(1,0),max(1,w*.001)).ravel()
        if np.max(abs(np.diff(y)))>4:continue
        if ((yy<y-5)&(solid>0)).sum()>.00055*w*h:continue
        break
    else:return image,Image.fromarray(alpha),note+' · 목선 자동 보정 취소 확인'
    pale=np.median(gray[int(.19*h):int(.22*h),int(.42*(r-l)):int(.58*(r-l))])>=140
    if pale:
        chroma=roi.max(2)-roi.min(2)
        cream=((chroma>22)&(gray<235)&(top>90)&(yy>y-.019*h)).astype('uint8')
        cream=cv.morphologyEx(cream,cv.MORPH_OPEN,np.ones((9,25),np.uint8))
        edge=np.argmax(cream,axis=0)
        valid=(edge>0)&(edge<y)&(y-edge<.018*h)
        curve=np.where(valid,edge,y).astype('float32')
        curve=cv.morphologyEx(curve[:,None],cv.MORPH_OPEN,np.ones((int(w*.043),1),np.uint8)).ravel()
        curve=cv.GaussianBlur(curve[:,None],(1,0),w*.004).ravel()
        y=np.minimum(y,curve)
        # Join each pale binding to its dark shoulder along the original slope.
        base=np.argmax((gray<110)&(yy>np.median(y)-.024*h),axis=0)
        center=len(y)//2
        for sign in (-1,1):
            ix=np.arange(center,len(y) if sign==1 else -1,sign)
            gap=np.flatnonzero((base[ix]>y[ix]+.018*h)&(np.arange(len(ix))>.05*w))
            if len(gap)<.004*w:continue
            j=gap[0]
            if j<.055*w or j>.13*w:continue
            k=np.flatnonzero((base[ix]<y[ix]+.004*h)&(base[ix]>.07*h)&(np.arange(len(ix))>gap[-1]))
            if not len(k) or k[0]-j>.06*w:continue
            left=j-int(.035*w)
            right=k[0]+int(.028*w)
            if right>=len(ix):continue
            region=ix[left:right]
            line=np.linspace(min(y[ix[left]],np.median(y[center-70:center+70])),base[ix[right]],len(region))
            if 0<line[-1]-line[0]<.025*h:
                # Ease into the shoulder using the measured outer slope.
                span=max(3,int(w*.008))
                if right+span<len(ix):
                    slope=(np.median(base[ix[right:right+span]])-np.median(base[ix[right-span:right]]))/span
                    rise=line[-1]-line[0]
                    u=np.linspace(0,1,len(region))
                    tangent=np.clip(slope*len(region),.65*rise,1.6*rise)
                    curved=line[0]+rise*u*u*(3-2*u)+tangent*u*u*(u-1)
                    line+=np.clip(curved-line,-.0025*h,.0025*h)
                top[:,region]=np.where(yy>line+.015*h,top[:,region],np.clip((yy-line+1)*128,0,255).astype('uint8'))
                y[region]=line
    top[:]=np.minimum(top,np.clip((yy-y+3)*63,0,255).astype('uint8'))
    # Only repair wire-like highlights directly adjacent to the neckline.
    bright=cv.morphologyEx(gray,cv.MORPH_TOPHAT,np.ones((int(w*.009)|1,int(w*.009)|1),np.uint8))
    holes=((abs(np.arange(r-l)[None,:]-(r-l)/2)<w*.105)&(gray>135)&(bright>48)&(yy>=y-2)&(yy<y+h*.025)).astype('uint8')
    below=gray[y.astype(int)+int(.021*h),np.arange(len(y))]
    wire=(gray>110)&(below<70)&(yy>=y-4)&(yy<y+.022*h)&(abs(np.arange(r-l)[None,:]-(r-l)/2)<w*.09)
    pale=np.median(gray[int(.19*h):int(.22*h),int(.42*(r-l)):int(.58*(r-l))])>=140
    if not pale:holes[wire]=1
    # Narrow horizontal bar over a pale lining
    edges=cv.Canny(gray,12,35)
    lines=cv.HoughLinesP(edges,1,np.pi/360,int(w*.045),minLineLength=int(w*.046),maxLineGap=int(w*.008))
    if lines is not None:
        for x,b,z,d in lines.reshape(-1,4):
            if abs(d-b)<.036*abs(z-x) and .025*h<b-np.median(y)<.079*h and gray[b,x:z].mean()>150 and b>np.median(y)+.047*h and abs(z-x)>.09*w:
                cv.line(holes,(x,b),(z,d),1,int(.004*w))
    delta=int(.004*h)
    score=gray.astype(float)-np.roll(gray,delta*-1,axis=0)
    score[(yy[:,0]<np.median(y)+.038*h)|(yy[:,0]>np.median(y)+.064*h)]=0
    b=int(np.argmax((score>15).sum(1)))
    if (score[b]>15).sum()>.075*w and np.median(gray[b])>165:
        line=(gray[b]>155)
        holes[b-int(h*.0025):b+int(h*.005),line]=1
    if pale:holes[yy[:,0]>np.median(y)+.033*h]=0
    if pale and b>0 and (score[b]>15).sum()>.075*w:
        # Follow the tilted crossbar, respecting the printed label above it.
        radius=int(.005*h)
        patch=gray[b-radius:b+radius+1].astype(float)
        diff=patch-gray[b-radius+delta:b+radius+1+delta].astype(float)
        valid=(diff.max(0)>14)&(patch.max(0)>180)
        xs=np.flatnonzero(valid)
        if len(xs)>.08*w:
            grad=(patch[:-3]-patch[3:])*((patch[:-3]>200)&(patch[3:]>135)&(patch[3:]<197))
            z=grad.argmax(0)+b-radius
            xs=np.flatnonzero((grad.max(0)>12)&(patch.max(0)>204))
            if len(xs)>.055*w:
                xs=xs[abs(z[xs]-np.median(z[xs]))<10]
                if len(xs)<2:return image,Image.fromarray(alpha),note+" · 라벨 확인"
                coeff=np.polyfit(xs,z[xs],1)
                xs=xs[abs(z[xs]-np.polyval(coeff,xs))<5]
                if len(xs)>.055*w:
                    line=np.polyval(np.polyfit(xs,z[xs],1),np.arange(len(y))).round().astype(int)
                    use=(np.arange(len(y))>=np.percentile(xs,1)-6)&(np.arange(len(y))<=np.percentile(xs,99)+6)
                    span=(np.arange(len(y))>=xs.min()-w*.023)&(np.arange(len(y))<=xs.max()+w*.023)
                    peak=gray[line-6,np.arange(len(y))]
                    use|=span&(peak>200)
                    use|=(np.arange(len(y))>=xs.min()-9)&(np.arange(len(y))<=xs.max()+int(w*.013))&(peak>178)
                    use=cv.morphologyEx(use.astype('uint8')[None,:],cv.MORPH_CLOSE,np.ones((1,25),np.uint8))[0]>0
                    holes[yy[:,0]>np.median(y)+.033*h]=0
                    off=yy-line
                    blend=np.minimum(np.clip((off+int(.0027*h))/2,0,1),np.clip((int(.0036*h)-off)/9,0,1))*use
                    donor=roi[np.minimum(yy+int(.005*h),end-1),np.arange(len(y))]
                    roi[:]=np.round(roi*(1-blend[:,:,None])+donor*blend[:,:,None])
    holes=cv.dilate(holes,np.ones((11,11),np.uint8))
    if holes.sum()>.002*w*h:
        holes=cv.erode(holes,np.ones((5,5),np.uint8))
    if holes.sum()>.0021*w*h:
        return image,Image.fromarray(alpha),note+' · 가로대 복원 취소 확인'
    if holes.any() or pale:
        padded=roi.copy()
        border=(yy<y)&(yy>y-h*.012)
        padded[border]=np.broadcast_to(roi[np.minimum(y.astype(int)+int((.008 if pale else .026)*h),end-1),np.arange(r-l)],roi.shape)[border]
        repaired=cv.inpaint(padded,holes,5,cv.INPAINT_TELEA)
        roi[holes>0]=repaired[holes>0]
        if not pale and np.median(gray[y.astype(int)+int(.021*h),np.arange(len(y))])<70:
            expanded=cv.dilate(holes,np.ones((17,17),np.uint8))
            near=(expanded>0)&(yy<y+h*.022)&(yy>=y-3)
            if np.count_nonzero(near & (roi.min(2)>95))>w*.025:
                retry=cv.inpaint(padded,expanded,7,cv.INPAINT_NS)
                if np.sum(retry[near].min(1)>95)<np.sum(roi[near].min(1)>95):roi[near]=retry[near]
        stripe=(yy>=y-2)&(yy<y+.026*h)&(abs(np.arange(r-l)[None,:]-(r-l)/2)<w*.088)
        if not pale and np.median(below)<65:
            residue=(roi.min(2)>72)&stripe
            repair=cv.dilate(residue.astype(np.uint8),np.ones((13,13),np.uint8))
            if 30<repair.sum()<.002*w*h:
                source=roi.copy()
                source[border]=padded[border]
                restored=cv.inpaint(source,repair,5,cv.INPAINT_TELEA)
                roi[repair>0]=restored[repair>0]
        inner=(holes>0)&(yy>y+2)&(yy<y+.026*h)&(roi.max(2)<125)
        if not pale:top[inner]=255
        import hanger_ai
        note+=hanger_ai.restore(roi,(holes>0)&(top>240)&(yy>y+3),'목선')
        image=image.copy()
        image.paste(Image.fromarray(roi),(l,0))
    if pale:
        # Sample only the first few edge pixels above confirmed dark shoulders.
        part=np.array(image.crop((0,0,w,end)))
        xs=np.arange(w)
        ys=np.argmax(alpha[:end]>128,axis=0)
        depth=max(5,round(.003*w))
        ok=(ys>.075*h)&(ys<end-3*depth)&(abs(xs-w/2)>.104*w)&(abs(xs-w/2)<.31*w)
        x=xs[ok];yt=ys[ok]
        dark=(part[yt+depth,x].max(1)<72)&(part[yt+2*depth,x].max(1)<72)&(alpha[yt+depth,x]>245)
        x=x[dark];yt=yt[dark]
        # Fit a subpixel boundary only along continuous dark shoulder runs.
        for run in np.split(x,np.flatnonzero(np.diff(x)>1)+1):
            if len(run)<4*depth:continue
            row=ys[run]
            offsets=np.arange(-depth,depth+1)[:,None]
            profile=part[row+offsets,run].mean(2)
            cross=np.argmax(profile<115,axis=0)
            cols=np.arange(len(run))
            prev=profile[np.maximum(cross-1,0),cols]
            drop=prev-profile[cross,cols]
            pos=row+cross-depth-1+np.clip((prev-115)/np.maximum(drop,1),0,1)
            valid=(drop>25)&(abs(pos-row)<depth*.7)
            if valid.mean()<.7:continue
            curve=np.interp(cols,cols[valid],pos[valid]).astype('f')
            curve=cv.GaussianBlur(curve[:,None],(1,0),depth*.65).ravel()
            blend=np.clip(np.minimum(cols,cols[::-1])/depth,0,1)*valid*(abs(curve-pos)<depth*.35)
            patch=alpha[row+offsets,run]
            sharp=np.clip((row+offsets-curve-.65)*.47+.5,0,1)*255
            alpha[row+offsets,run]=np.rint(patch*(1-blend)+sharp*blend)
        count=0
        for off in range(-depth,depth//2+1):
            rows=yt+off
            src=part[yt+depth+off//3,x]
            bright=(alpha[rows,x]>0)&(part[rows,x].min(1)>src.max(1).astype(int)+16)
            part[rows[bright],x[bright]]=src[bright]
            count+=int(bright.sum())
        if count:
            image=image.copy()
            image.paste(Image.fromarray(part),(0,0))
            note+=f' · 어깨 밝은 테두리 {count}픽셀 정리'
    return image,Image.fromarray(alpha),note+' · 긴옷 촬영대·목선 보정 확인'












def sleeve_pins(image,mask):
    w,h=image.size
    if w<1300:return image,0
    out=image.copy()
    matte=mask.copy()
    count=0
    for lo,hi in ((.065,.23),(.77,.935)):
        box=(int(w*lo),int(h*.4),int(w*hi),int(h*.61))
        rgb=np.array(image.crop(box))
        g=cv.cvtColor(rgb,cv.COLOR_RGB2GRAY)
        local=np.array(mask.crop(box))
        inner=cv.erode(cv.morphologyEx(local,cv.MORPH_CLOSE,np.ones((23,23),np.uint8)),np.ones((19,19),np.uint8))
        spots=((g>144)&(inner>205)).astype('uint8')
        fill=np.zeros_like(g)
        for x,y,b,d,n in cv.connectedComponentsWithStats(spots)[2][1:]:
            if not (.002*w<=b<=.0056*w and abs(b-d)<=3 and .54*b*d<n<=.96*b*d):continue
            ring=g[max(0,y-d):y+2*d,max(0,x-b):x+2*b]
            if ring.size<7*b*d or np.percentile(ring,85)>105:continue
            if np.max(g[y:y+d,x:x+b])<185:continue
            import detect6
            if detect6.score(image,box[0]+int(x+b//2),box[1]+int(y+d//2),int(max(b,d)))<.90:continue
            cv.circle(fill,(x+b//2,y+d//2),int(max(b,d)*.8),255,-1)
            count+=1
        if fill.any():
            local[fill>0]=255
            matte.paste(Image.fromarray(local),box[:2])
            out.paste(Image.fromarray(learn30.fill(rgb,fill)),box[:2])
    if count<=4:mask.paste(matte,(0,0))
    return (out,count) if count<=4 else (image,0)




def paired_pins(image,mask):
    w,h=image.size
    if w<1300:return image,0
    points=[]
    for x0 in (.26,.63):
        box=(int(w*x0),int(.31*h),int(w*(x0+.11)),int(.44*h))
        rgb=np.asarray(image.crop(box))
        g=cv.cvtColor(rgb,cv.COLOR_RGB2GRAY)
        for x,y,b,d,n in cv.connectedComponentsWithStats((rgb.min(2)>120).astype('uint8'))[2][1:]:
            if not (.002*w<=b<=.005*w and abs(b-d)<=3 and .5*b*d<n<=.97*b*d):continue
            ring=g[max(0,y-d):y+2*d,max(0,x-b):x+2*b]
            if ring.size<7*b*d or np.percentile(ring,85)>110 or ring.max()<175:continue
            points.append((box[0]+int(x+b//2),box[1]+int(y+d//2),int(max(b,d))))
    if len(points)!=2:return image,0
    (x,y,b),(u,v,d)=points
    if abs(x+u-w)>.035*w or abs(y-v)>.01*h or u-x<.25*w or abs(b-d)>3:return image,0
    out=image.copy()
    for x,y,b in points:
        box=(x-3*b,y-3*b,x+3*b,y+3*b)
        patch=np.array(image.crop(box))
        hole=np.zeros(patch.shape[:2],np.uint8)
        cv.circle(hole,(3*b,3*b),int(.8*b),255,-1)
        if np.asarray(mask.crop(box))[hole==0].min()<195:return image,0
        out.paste(Image.fromarray(learn30.fill(patch,hole)),box[:2])
    for x,y,b in points:
        mask.paste(255,(x-b,y-b,x+b,y+b))
    return out,2






