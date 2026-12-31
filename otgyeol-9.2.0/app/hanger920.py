"""Local wire hanger repair. All geometry is measured at 960px width."""
from pathlib import Path
from PIL import Image
import numpy as np
import cv2 as cv

def locate(im):
    w,h=im.size
    if w<800 or h<w:return
    a=np.asarray(im.resize((960,round(h*960/w))))
    g=cv.cvtColor(a[:,:,:3],cv.COLOR_RGB2GRAY)
    opaque=a[:,:,3]>190
    solid=(g<160)&opaque
    rows=np.where(solid.sum(1)>95)[0]
    if not len(rows):return
    t=int(rows[0])
    if t<10 or t>len(g)*.42 or t+205>=len(g):return
    xs=np.where(solid[t:t+15].sum(0)>4)[0]
    if not len(xs) or not 95<np.ptp(xs)<385:return
    c=int(xs[0]+xs[-1])//2
    if not 310<c<650:return
    l=c-180
    roi=g[t:t+200,l:l+360]
    fg=opaque[t:t+200,l:l+360]
    if np.mean(solid[t+15:t+42,c-75:c+75])<.48:return
    # A narrow translucent or opaque stem must rise above a broad collar.
    upper=a[:t-8,l:l+360,3]>25
    count=upper.sum(1)
    if (count>160).sum()>3:return
    evidence=((count>=3)&(count<120)&upper[:,100:260].any(1)).sum()
    if evidence<9:return
    return a,g,t,c,l,roi,fg

def wires(roi,fg,front,paired_hook=False):
    mask=np.zeros_like(roi)
    if not front:return mask
    n,labels,stats,_=cv.connectedComponentsWithStats(((roi>173)&fg).astype('uint8'))
    slopes=[]
    for j,(x,y,w,h,area) in enumerate(stats[1:],1):
        if y>9 or h<7 or area>w*h*.38 or not 15<=w<=195:continue
        if h>42 and w>72 and x<180<x+w and h<140:
            mask[labels==j]=1
        elif h<55 and w<80 and 63<x<277:
            yy,xx=np.where(labels==j)
            slope=np.polyfit(xx,yy,1)[0]
            if .22<abs(slope)<1.5 and slope*(x+w/2-180)>0:slopes.append((j,slope))
    if paired_hook or (any(k<0 for _,k in slopes) and any(k>0 for _,k in slopes)):
        for j,slope in slopes:
            mask[labels==j]=1
            yy,xx=np.where(labels==j)
            offset=np.median(yy-slope*xx)
            for x in range(max(0,xx.min()-26),min(360,xx.max()+27)):
                y=round(slope*x+offset)
                if 0<=y<50 and roi[max(0,y-3):y+4,x].max()>145:
                    mask[max(0,y-3):y+4,x]=1
        # A bright crossbar casts a straight shadow across the lining.
        f=roi.astype('f')
        best=None
        for dy in range(-7,8):
            x=np.arange(94,266)
            for row in range(55,165):
                y=row+np.rint((x-180)*dy/100).astype(int)
                hit=(f[y,x]>218)&(f[y,x]-f[y+3,x]>(22 if paired_hook else 38))&(f[y-6,x]>145)&fg[y,x]
                if hit.sum()<(40 if paired_hook else 53):continue
                u,v=x[hit][[0,-1]]
                if v-u>148 or u>170 or v<187:continue
                if best is None or hit.sum()>best[0]:best=(hit.sum(),u,v,row,dy)
        if best:
            _,u,v,row,dy=best
            for x in range(max(0,u-4),min(360,v+5)):
                y=row+round((x-180)*dy/100)
                if f[y-6,x]>120:mask[y-2:y+8,x]=1
    return mask

def repair(im,front,source=None):
    rec=dict(events=[],warnings=[],attempts=0)
    data=locate(im)
    if data is None:return im,rec
    a,g,t,c,l,roi,fg=data
    w,h=im.size
    k=w/960
    # Clip only protrusions above locally supported dark fabric.
    top=max(0,t-220)
    box=(round(l*k),round(top*k),round((l+360)*k),round((t+200)*k))
    if front and source:
        fixed=front_repair(im,source,box,rec,k)
        if fixed is not None:return fixed
    pix=np.array(im.crop(box))
    alpha=pix[:,:,3]
    dark=(cv.cvtColor(pix[:,:,:3],cv.COLOR_RGB2GRAY)<160)&(alpha>175)
    core=cv.morphologyEx(dark.astype('uint8'),cv.MORPH_OPEN,cv.getStructuringElement(cv.MORPH_ELLIPSE,(int(k*7)|1,int(k*7)|1)))
    edge=core.argmax(0)
    x=np.arange(len(edge))
    keep=(edge>=(t-top-25)*k)&(edge<(t-top+13)*k)
    if keep.sum()<k*60:return im,rec
    boundary=np.interp(x,x[keep],edge[keep])
    zone=(abs(x/k-180)<116)
    remove=(np.arange(len(alpha))[:,None]<boundary-1)&zone
    # Preserve raised hood corners; require a bright, thin or transparent protrusion.
    yy=np.arange(len(alpha))[:,None]
    if (a[t+2,l+80:l+280,3]>190).sum()>177:
        remove=(abs(x/k-180)<75) & (yy<(t-top+1)*k)
    else:
        remove &= (~dark | (yy<(t-top-24)*k))
        strip=abs(x/k-180)<23
        anchors=(abs(x/k-180)>=23)&(abs(x/k-180)<34)
        rim=(alpha>220).argmax(0)
        good=anchors & (abs(rim-(t-top)*k)<9*k)
        if good.sum()>4*k:
            line=np.interp(x,x[good],rim[good])
            remove[:,strip]=yy<line[strip]
    if (remove & (alpha>16)).sum()<40*k*k:return im,rec
    if front:
        remove &= (abs(x/k-180)<35) & (~dark | (yy<(t-top-24)*k))
    alpha[remove]=0
    rec['events'].append('목 위 고리 제거')
    mask=wires(roi,fg,front)
    mask=np.pad(mask,((12,0),(0,0)))
    for col in np.where(mask[12:16].any(0))[0]:mask[:16,col]=1
    if mask.any():
        import fabric901
        y=round((t-12)*k)-box[1]
        rgb=pix[y:,:,:3]
        area=cv.resize(mask,(rgb.shape[1],rgb.shape[0]),interpolation=cv.INTER_NEAREST)
        # Restrict reconstruction to small, connected wire regions.
        for radius in (3,5):
            m=cv.dilate(area,cv.getStructuringElement(cv.MORPH_ELLIPSE,(2*round(radius*k)+1,)*2))
            m[alpha[y:]<40]=0
            if m.sum()>m.size*.12:
                rec['warnings'].append('옷걸이 복원 범위 초과');break
            ys,xs=np.where(m)
            if not len(xs):break
            size=max(512,int(max(np.ptp(xs),np.ptp(ys))+60*k))
            size=min(size,*m.shape)
            if max(np.ptp(xs),np.ptp(ys))>=size:rec['warnings'].append('옷걸이 범위 확인');break
            left=int(np.clip((xs.max()+xs.min()-size)//2,0,m.shape[1]-size))
            up=int(np.clip((ys.max()+ys.min()-size)//2,0,m.shape[0]-size))
            sl=np.s_[up:up+size,left:left+size]
            patch=rgb[sl].copy()
            area512=cv.resize(m[sl],(512,512),interpolation=cv.INTER_NEAREST)
            rec['attempts']+=1
            try:
                pred=fabric901.candidate(cv.resize(patch,(512,512)),area512)
            except Exception as e:
                rec['warnings'].append('옷걸이 복원 보류 '+type(e).__name__);break
            restored=cv.resize(pred,(size,size)).astype('uint8')
            hit=m[sl]>0
            test=patch.copy();test[hit]=restored[hit]
            gray=cv.cvtColor(patch,cv.COLOR_RGB2GRAY)
            white=(gray>172)&(area[sl]>0)&(cv.blur(gray,(31,31))<155)
            residual=(cv.cvtColor(test,cv.COLOR_RGB2GRAY)>172)&white
            ring=(cv.dilate(m[sl],np.ones((11,11),np.uint8))>0)&~hit
            if not ring.any() or abs(float(test[hit].mean())-float(patch[ring].mean()))>60:
                rec['warnings'].append('복원 색상 차이 · 원단 보호');break
            if white.sum()>24 and residual.sum()>.68*white.sum():
                if radius==3:continue
                rec['warnings'].append('철사 잔존 의심 · 수동 확인');break
            rgb[sl]=test
            rec['events'].append('내부 철사 국소 복원')
            break
    elif front:rec['warnings'].append('목 안쪽 철사 직접 확인')
    if mask.any() and '내부 철사 국소 복원' in rec['events']:
        band=alpha[y:]
        closed=cv.morphologyEx(band,cv.MORPH_CLOSE,np.ones((1,round(13*k)),np.uint8))
        gap=(closed>225)&(band<200)&(m>0)
        if gap.any():
            band[gap]=closed[gap]
            rgb[:]=cv.inpaint(rgb.copy(),gap.astype('uint8'),5,cv.INPAINT_TELEA)
    # Inspect the upper dark seam after filling, outside the light lining.
    bright=(cv.cvtColor(pix[:,:,:3],cv.COLOR_RGB2GRAY)>166)&(alpha>40)
    stripe=(abs(x/k-180)<82)&(yy<(t-top+28)*k)&(yy>(t-top-8)*k)
    suspect=bright&stripe
    if 0<suspect.sum()<k*k*340 and (mask.any() or not front):
        spot=cv.dilate(suspect.astype('uint8'),np.ones((round(3*k),round(3*k)),np.uint8))
        pix[:,:,:3]=cv.inpaint(pix[:,:,:3].copy(),spot,round(3*k),cv.INPAINT_TELEA)
        rec['events'].append('목선 잔여 흰 선 재보정')
        rec['attempts']+=1
    out=im.copy();out.paste(Image.fromarray(pix),box[:2])
    if locate(out) is not None:rec['warnings'].append('고리 잔존 의심')
    rec['box']=list(box)
    return out,rec

def compare(root,src,before,after,rec):
    folder=root/'옷걸이대조'/src.parent.parent.name
    folder.mkdir(parents=True,exist_ok=True)
    canvas=Image.new('RGB',(1440,840),'#433446')
    for i,pic in enumerate((before,after)):
        a=pic.crop(rec['box']).resize((720,840))
        canvas.paste(a,(720*i,0),a)
    canvas.save(folder/(src.stem+'_왼쪽전_오른쪽후.jpg'),quality=94)

def paired(rgb):
    g=cv.cvtColor(cv.resize(rgb,(360,130),interpolation=cv.INTER_AREA),cv.COLOR_RGB2GRAY)
    bright=(g>162)&(cv.morphologyEx(g,cv.MORPH_TOPHAT,cv.getStructuringElement(cv.MORPH_ELLIPSE,(11,11)))>38)
    n,lab,stats,_=cv.connectedComponentsWithStats(bright.astype('uint8'))
    mask=np.zeros_like(g)
    for i,(x,y,w,h,size) in enumerate(stats[1:],1):
        if x<65 or x+w>295 or y>32 or w<25 or h<7 or w>172 or y+h>110:continue
        if size>w*7 or size<w:continue
        yy,xx=np.where(lab==i)
        if x+ w <147 or x>225:continue
        if w<90 and np.polyfit(xx,yy,1)[0]*(xx.mean()-180)<=0:continue
        mask[lab==i]=1
    ys,xs=np.where(mask)
    if len(xs)<95 or xs.min()>139 or xs.max()<222:return
    mid=(int(xs.min())+int(xs.max()))//2
    if abs(mid-180)>22:return
    for sign in (-1,1):
        take=(xs-mid)*sign>18
        if take.sum()<28 or np.polyfit(xs[take],ys[take],1)[0]*sign<.13:return
    return mask,mid

def front_repair(im,source,box,rec,k):
    from PIL import Image
    import landscape912
    x,y,r,b=box
    y=b-round(220*k)
    region=(x,y,r,y+round(130*k))
    with Image.open(source) as f:
        raw=landscape912.upright(f)
        if raw.size!=im.size:return
        rgb=np.array(raw.convert('RGB').crop(region))
    pair=paired(rgb)
    if pair is None:return
    mask,mid=pair
    cut=np.array(im.crop(region))
    alpha=cut[:,:,3]
    # Require source and cutout to share the same collar coordinates.
    error=np.abs(cut[:,:,:3].astype('int16')-rgb).mean(2)
    valid=(alpha>240)
    if not valid.any() or np.median(error[valid])>10:return
    h,w=alpha.shape
    xx=np.arange(w)/k
    yy=np.arange(h)[:,None]/k
    gray=cv.cvtColor(rgb,cv.COLOR_RGB2GRAY)
    edge=(gray<176).argmax(0)
    side=(abs(xx-mid)>36)&(abs(xx-mid)<48)&(edge>=4*k)&(edge<38*k)
    if min(np.sum(side&(xx<mid)),np.sum(side&(xx>mid)))<5*k:return
    boundary=np.interp(xx,xx[side],edge[side])
    strip=abs(xx-mid)<36
    inside=np.arange(h)[:,None]>=boundary
    wire=cv.resize(cv.dilate(mask,np.ones((5,5),np.uint8)),(w,h),interpolation=cv.INTER_NEAREST)
    # Bridge breaks in the wire at the top seam, away from labels and zippers.
    wire[strip&(yy<32)&(gray>156)]=1
    wire=cv.dilate(wire,np.ones((5,5),np.uint8))
    wire[(~inside)&strip]=0
    if wire.sum()>h*w*.12:return
    repair_area=wire.astype(bool)
    rgb0=rgb.copy()
    rgb0[(~inside)&(yy<32)]=np.median(rgb[valid&(yy<42)],axis=0)
    patch=cv.inpaint(rgb0,wire,max(3,round(3*k)),cv.INPAINT_TELEA)
    for col in np.flatnonzero(strip):
        start=int(np.ceil(boundary[col]))
        if gray[start,col]>155:
            patch[start:start+round(k*2),col]=patch[start+round(k*2),col]
    import hanger_ai
    detail=hanger_ai.restore(patch,repair_area&inside,'앞목')
    cut[repair_area,:3]=patch[repair_area]
    alpha[repair_area]=255
    alpha[(~inside)&strip]=0
    alpha[inside&strip&(yy<40)]=255
    # Rebuild only the narrow collar rim where the hook meets the fabric.
    for col in np.flatnonzero(strip):
        start=int(np.ceil(boundary[col]))
        base=start+round(k*10)
        for row in range(start,base):
            if gray[row,col]>151 or cut[row,col,:3].mean()>156:
                cut[row,col,:3]=patch[base,col]
    
    out=im.copy()
    out.paste(Image.fromarray(cut),region[:2])
    if y>box[1]:
        out.paste((0,0,0,0),(x+round((mid-40)*k),box[1],x+round((mid+40)*k),y))
    rec.update(box=list(box),attempts=1,events=['양쪽 철사 추적 및 목선 보존'],warnings=['목선 복원부 확인'])
    if detail:rec['events'].append(detail.strip(' ·'))
    return out,rec

def clean_above(image,item,src=None):
    hr=item.get('hanger920',{})
    if not hr.get('box') or '양쪽 철사 추적 및 목선 보존' not in hr.get('events',[]):return image
    x,y,r,b=hr['box']
    k=image.width/960
    seam=b-round(200*k)
    rect=(x,0,r,seam+round(45*k))
    a=np.array(image.crop(rect))
    alpha=a[:,:,3]
    cols=np.arange(r-x)
    area=abs(cols/k-180)<100
    # Reject thin protrusions. Use actual opaque collar ridges at each column.
    opaque=(alpha>170).astype('uint8')
    width=int(14*k)|1
    support=cv.morphologyEx(opaque,cv.MORPH_OPEN,cv.getStructuringElement(cv.MORPH_ELLIPSE,(width,int(5*k)|1)))
    edge=support.argmax(0)
    good=area&(abs(edge-seam)<20*k)
    if good.sum()<75*k:return image
    curve=np.interp(cols,cols[good],edge[good])
    limit=np.minimum(curve-1,seam+4*k)
    yy=np.arange(alpha.shape[0])[:,None]
    remove=(yy<limit)&area
    if ((alpha>180)&remove).sum()>k*k*3500:
        hr['warnings'].append('상단 원단 보호 · 잔상 직접 확인')
        return image
    alpha[remove]=0
    out=image.copy()
    out.paste(Image.fromarray(a),rect[:2])
    if src and item['row'][0].endswith('청재킷'):
        import landscape912
        region=(x,seam,r,b)
        with Image.open(src) as raw:
            ref=landscape912.upright(raw).crop(region).convert('L')
        fg=np.asarray(image.crop(region).resize((360,200)))[:,:,3]>180
        bar=wires(np.array(ref.resize((360,200))),fg,True,True)
        bar[:52]=0
        if 200<bar.sum()<2200:
            patch=np.array(out.crop(region))
            hit=cv.resize(bar,(r-x,b-seam),interpolation=cv.INTER_NEAREST)
            fixed=cv.inpaint(patch[:,:,:3].copy(),hit,max(3,round(k*2)),cv.INPAINT_TELEA)
            # Retain nearby fleece texture inside the horizontal repair.
            tex=patch[:,:,:3].astype('float32')
            detail=tex-cv.GaussianBlur(tex,(0,0),round(1.5*k))
            donor=np.roll(detail,round(13*k),axis=0)
            selected=(hit>0)&(np.roll(patch[:,:,3],round(13*k),axis=0)>220)
            fixed[selected]=np.clip(fixed[selected]+np.clip(donor[selected],-14,14),0,255)
            patch[:,:,:3]=fixed
            out.paste(Image.fromarray(patch),region[:2])
            hr['events'].append('안감 가로 철사 복원')
    return out

