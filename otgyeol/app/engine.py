"""Still-photo garment editing. No network or file-name-specific alignment."""
import base64, io, math
from PIL import Image,ImageOps,ImageCms
import numpy as np, cv2 as cv
from cut import detect
from balance import mismatch,paired_shift,edge_color,ease
cv.setNumThreads(4)
W,H=2000,3000
def data(a,fmt='.png',q=95):
    if a.ndim==3:
        a=cv.cvtColor(a,cv.COLOR_RGBA2BGRA if a.shape[2]==4 else cv.COLOR_RGB2BGR)
    ok,z=cv.imencode(fmt,a,[cv.IMWRITE_JPEG_QUALITY,q] if fmt=='.jpg' else [cv.IMWRITE_PNG_COMPRESSION,2])
    if not ok: raise ValueError('이미지 저장에 실패했어요.')
    return ('data:image/jpeg;base64,' if fmt=='.jpg' else 'data:image/png;base64,')+base64.b64encode(z).decode('ascii')
def load(b):
    with Image.open(io.BytesIO(b)) as p:
        if p.format not in ('JPEG','PNG','WEBP'):raise ValueError('JPG, PNG, WEBP를 선택해 주세요.')
        if not 40<=min(p.size) or max(p.size)>20000 or p.width*p.height>65000000 or max(p.size)>min(p.size)*4:
            raise ValueError('사진 크기나 비율을 확인해 주세요. 최대 6,500만 화소까지 지원해요.')
        p=ImageOps.exif_transpose(p)
        alpha=p.convert('RGBA').getchannel('A') if 'A' in p.getbands() or 'transparency' in p.info else None
        rgb=p.convert('RGB')
        if p.info.get('icc_profile'):
            try:rgb=ImageCms.profileToProfile(p,io.BytesIO(p.info['icc_profile']),ImageCms.createProfile('sRGB'),outputMode='RGB')
            except Exception: pass
        if alpha is not None and alpha.getextrema()[0]<240:
            if alpha.getextrema()[1]<110:raise ValueError('투명한 사진에 상품이 없어요.')
            return rgb,np.asarray(alpha).copy()
        return rgb,None

def soft_slope(mask):
    # Correct a small hanging tilt over the whole upper body, using shoulder
    # contours to keep the central design intact. No reflected RGB sampling.
    h,w=mask.shape
    ix=np.arange(w//2)
    top=(mask>127).argmax(0)
    dh=top[w-1-ix]-top[ix]
    reach=w/2-ix
    use=(reach>w*.155)&(reach<w*.305)&(top[ix]>0)&(top[w-1-ix]>0)&(np.abs(dh)<100)
    if use.sum()<32:return 0
    return float(np.clip(np.median(dh[use]/(2*reach[use])),-.065,.065))

def warp(alpha,strength,align=False):
    h,w=alpha.shape
    pos=np.indices((h,w),dtype='f')[::-1].transpose(1,2,0).copy()
    best=pos.copy()
    score=mismatch(alpha)
    if score>18 or strength==0:return best,score
    if align:
        # Fit only broad lateral drift, with a limited slope. Do not deform
        # each row independently or remap the two sides from a single sleeve.
        cloth=alpha>127
        l=cloth.argmax(1);r=w-1-cloth[:,::-1].argmax(1)
        ok=(r-l)>.34*(r-l).max()
        rows=np.flatnonzero(ok)
        if len(rows)>200:
            centers=(l+r-w+1)*.5
            offset=np.interp(np.arange(h),rows,centers[rows]).astype('f')
            drift=cv.GaussianBlur(offset[:,None],(1,0),65,borderType=cv.BORDER_REPLICATE)
            drift*=min(1,.093/max(.001,np.abs(np.diff(drift[:,0])).max()),30/max(.01,np.abs(drift).max()))
            trial=pos.copy();trial[...,0]+=drift*strength
            val=mismatch(cv.remap(alpha,trial,None,cv.INTER_LINEAR))
            if val<score:best=trial;score=val
    prior=best.copy()
    slope=soft_slope(alpha)
    best[...,1]+=slope*strength*(pos[...,0]-w*.5)*ease((.84-pos[...,1]/h)/.42)
    test=cv.remap(alpha,best,None,cv.INTER_LINEAR)
    if mismatch(test)>score:best=prior
    else:score=mismatch(test)
    for factor in (1.,.72,.48):
        probe=cv.remap(alpha,best,None,cv.INTER_LINEAR)
        f,_=paired_shift(probe,True,strength*factor)
        cand=cv.remap(best,pos+f,None,cv.INTER_LINEAR,borderMode=cv.BORDER_REPLICATE)
        # Bound total local stretch even when multiple motions are combined.
        d=cv.resize(cand-pos,(125,188),interpolation=cv.INTER_AREA)
        jac=np.stack(np.gradient(d,axis=(1,0)),axis=-1)/(w/125)
        sig=np.linalg.svd(np.eye(2)+jac,compute_uv=False)
        if sig.min()<.79 or sig.max()>1.225:break
        val=mismatch(cv.remap(alpha,cand,None,cv.INTER_LINEAR))
        if val>=score:break
        score=val;best=cand
    return best,score

def trim(pic,a):
    # Warm cast shadows against a pale wall touching a blue or silver garment.
    h,w=a.shape
    ys,xs=np.nonzero(a>127)
    x0,x1=xs.min(),xs.max()
    y0,y1=ys.min(),ys.max()
    mid=(x0+x1)//2
    base=cv.GaussianBlur(cv.resize(pic,(w,h),interpolation=cv.INTER_AREA),(5,5),1.25).astype('f')
    light=base.mean(2);ch=base[...,0]-base[...,2]
    key=(a>127)&(light>45)
    if not key.any():return a
    med=np.median(ch[key])
    # Specular buttons and pale embroidery can resemble a white wall.
    n,labels,stats,_=cv.connectedComponentsWithStats((a<127).astype('uint8'))
    small=(stats[:,4] < .002*w*w)&(stats[:,2]<.088*w)&(stats[:,3]<.088*w)
    small[0]=False
    a[small[labels]]=255
    if med>7:
        return cv.morphologyEx(a,cv.MORPH_CLOSE,cv.getStructuringElement(cv.MORPH_ELLIPSE,(9,9)))
    # Keep the hem hardware, badges and contrasting logos, never treat red as wall.
    yy,xx=np.ogrid[:h,:w]
    shadow=(ch>(.9 if med<-7 else 5.4))&(ch<16)&(light>105)&(light<191)
    border=cv.distanceTransform((a>127).astype('uint8'),cv.DIST_L2,5)
    cand=shadow&(border<.034*w)&((xx>mid)|(yy>y0+(y1-y0)*.8))
    m=(a>127).astype('uint8')
    m[cand]=0
    joined=cv.morphologyEx(m,cv.MORPH_CLOSE,cv.getStructuringElement(cv.MORPH_ELLIPSE,(5,5)))
    outside=(1-joined).copy()
    cv.floodFill(outside,None,(0,0),3)
    m=(outside!=3).astype('uint8')*255
    m[(a==0)&(border==0)&(yy>y1-.12*h)]=0
    # Keep the original through-holes instead of changing internal artwork.
    m[a==0]=0
    # Remove thin shadow islands without eroding the central lower pull.
    hardware=(np.abs(xx-mid)<.10*w)&(yy>y1-.16*h)
    v=cv.morphologyEx(m,cv.MORPH_OPEN,cv.getStructuringElement(cv.MORPH_ELLIPSE,(7,7)))
    v=cv.morphologyEx(v,cv.MORPH_CLOSE,cv.getStructuringElement(cv.MORPH_ELLIPSE,(9,9)))
    m[~hardware]=v[~hardware]
    if med>-7:
        # Disconnected warm parallel cast shadow around a cool zip tag.
        m[hardware & shadow & (light>122) & (ch>6.8)]=0
    # A narrow, warm, low-contrast duplicate beside a dark-ended pull
    # is a cast shadow. Only trim below the last broad row of the hem.
    l,r=max(0,mid-w//7),min(w,mid+w//7)
    wide=np.where((m[:,l:r]>0).sum(1)>.038*w)[0]
    if len(wide) and wide[-1]<h-10:
        t=wide[-1]+1
        part=m[t:,l:r]
        count,lab,stats,_=cv.connectedComponentsWithStats(part)
        pieces=[]
        for j in range(1,count):
            px,py,pw,ph,area=stats[j]
            if py>3 or ph<.014*h or pw>.054*w:continue
            v=light[t:,l:r][lab==j]
            pieces.append((j,px+pw*.5,ph,np.percentile(v,6),np.std(v),np.median(ch[t:,l:r][lab==j])))
        for i,xc,ht,lo,sd,tone in pieces:
            if lo>135 and sd<16 and tone>1.25 and any(abs(xc-x2)<w*.055 and d<100 and ht<=h2*1.15 for _,x2,h2,d,_,_ in pieces):
                part[lab==i]=0
    from cut import blob
    try:m=blob(m)*255
    except ValueError:return a
    return m if m.sum()>.90*a.sum() else a

def neckline(col,a):
    # Estimate pale blue plastic entering the central collar. Only connect
    # small, narrow regions that touch the top. No brand-specific coordinates.
    x,y,w,h=cv.boundingRect((a>127).astype('uint8'))
    cx=x+w//2
    left=max(0,cx-round(.18*w));right=min(W,cx+round(.18*w))
    height=min(round(.12*h),round(.19*w))
    z=col[y:y+height,left:right];m=a[y:y+height,left:right]
    if min(m.shape)<40:return False
    smooth=cv.GaussianBlur(z,(5,5),1.2).astype('f')
    bright=smooth.mean(2);cool=smooth[...,2]-smooth[...,0]
    top=(m>120).argmax(0)
    baseline=int(np.percentile(top,33))
    if baseline>.36*height:return False
    yy,xx=np.ogrid[:height,:m.shape[1]]
    candidate=((bright>149)&(cool>5.8)&(cool<26)&(bright<238)).astype('uint8')
    candidate[yy<np.full(m.shape,max(0,baseline-3))]=0
    k=max(3,round(w*.006)|1)
    connected=cv.morphologyEx(candidate,cv.MORPH_CLOSE,cv.getStructuringElement(cv.MORPH_ELLIPSE,(k,k)))
    count,labels,stats,_=cv.connectedComponentsWithStats(connected)
    sel=np.zeros_like(connected)
    for j in range(1,count):
        dx,dy,bw,bh,area=stats[j]
        if dy>baseline+.022*w or bh<.015*w or bh>.98*height or area<.00012*w*w:continue
        if area/max(bw,bh)>.033*w or dx<2 or dx+bw>sel.shape[1]-2:continue
        sel[labels==j]=255
    if not sel.any():return False
    # Pale plastic can turn a darker blue inside a warm collar's shadow.
    if np.median(cool[m>120])<-9:
        extra=((cool>-2)&(bright>100)&(bright<220)&(yy<height*.45)&(m>60)).astype('uint8')
        count,labels,stats,_=cv.connectedComponentsWithStats(extra)
        for j in range(1,count):
            dx,dy,bw,bh,area=stats[j]
            if dy<baseline+.014*w and bh>.012*w and bw<.17*w and dx>0 and dx+bw<sel.shape[1]-1:
                sel[labels==j]=255
    if np.median(bright[m>120])<125:
        extra=((bright>162)&(cool>1)&(yy<height*.39)&(m>80)).astype('uint8')
        extra=cv.morphologyEx(extra,cv.MORPH_OPEN,np.ones((5,5),'uint8'))
        count,labels,stats,_=cv.connectedComponentsWithStats(extra)
        for j in range(1,count):
            dx,dy,bw,bh,area=stats[j]
            if dy<baseline+.012*w and bh>.006*w and bw<.035*w and area>.000022*w*w:
                sel[labels==j]=255
    radius=max(4,int(.004*w))
    bad=cv.dilate(sel,cv.getStructuringElement(cv.MORPH_ELLIPSE,(radius*4+1,radius*2+1)),anchor=(radius*3,radius))
    bad=cv.morphologyEx(bad,cv.MORPH_CLOSE,np.ones((9,9),np.uint8))
    # A small bridge replaces missing mask where the white hook met the wall.
    k=int(.045*w)|1
    closed=cv.morphologyEx(m,cv.MORPH_CLOSE,cv.getStructuringElement(cv.MORPH_ELLIPSE,(k,k)),borderType=cv.BORDER_REPLICATE)
    bridge=(bad>0)&(closed>0)&(yy>=baseline)
    m[bridge]=np.maximum(m[bridge],closed[bridge])
    # Keep the original collar curve, smoothing only the upper edge.
    oldtop=(m>120).argmax(0).astype('f')
    curve=cv.GaussianBlur(oldtop[None,:],(0,1),max(3,w*.007))[0]
    band=(np.abs(xx-m.shape[1]/2)<w*.105)&(yy<oldtop+7)&(np.abs(curve-oldtop)<8)
    line=np.clip((yy-curve+1.15)/2.3,0,1)
    m[band]=(line[band]*255).astype('uint8')
    m[(yy<oldtop-2)&(m<=120)]=0
    invalid=(m<90)|(bad>0)
    good=~invalid
    if not good.any():return False
    _,nearest=cv.distanceTransformWithLabels(invalid.astype('uint8'),cv.DIST_L2,5,labelType=cv.DIST_LABEL_PIXEL)
    pad=z.copy()
    r,c=np.argwhere(good)[nearest[invalid]-1].T
    pad[invalid]=z[r,c]
    fill=cv.inpaint(pad,bad,5,cv.INPAINT_NS)
    # Copy the weave separately from illumination to avoid repeating folds.
    weave=z.astype('f')-cv.GaussianBlur(z,(0,0),3.2).astype('f')
    safe=cv.erode(good.astype('uint8'),np.ones((9,9),'uint8'))>0
    rows,cols=np.where(bad>0)
    for distance in (.029,.043,.06,.085,.11,.14):
        for sign in (1,-1):
            delta=round(distance*w)*np.where(cols<m.shape[1]/2,sign,-sign)
            donor=np.clip(cols+delta,0,m.shape[1]-1)
            ok=safe[rows,donor] & (bright[rows,donor]>60)&(np.abs(bright[rows,donor]-fill[rows,cols].mean(1))<36)
            r,c,d=rows[ok],cols[ok],donor[ok]
            fill[r,c]=np.clip(fill[r,c]+weave[r,d]*.88,0,255)
            rows,cols=rows[~ok],cols[~ok]
    # Draw from intact adjacent cloth to retain texture in wider flat areas.
    weight=cv.GaussianBlur(bad,(7,7),1.4)[...,None].astype('f')/255
    z[:]=np.rint(z*(1-weight)+fill*weight)
    return True

def edit(b,strength=.85,mode='auto',occupancy=.89,neck=True,studio_mode=False,pin_mode='auto',edge='auto',large=0,precise=True,native_cut=False):
    import studio
    kind=None;patches=[];pins=[];marks=[];guide=None
    rgb,alpha=load(b)
    sw,sh=rgb.size
    accurate=False
    warn=[]
    source_alpha=alpha is not None
    if alpha is None and mode=='auto':
        try:
            if studio_mode:
                pic,matte,kind,wood=studio.segment(rgb)
                if wood and neck:
                    patches=studio.waist(pic,matte,wood)
                    if len(patches)!=2:warn.append('허리 집게 확인')
                if pin_mode!='off':
                    pins=studio.locate(np.asarray(rgb),matte,kind)
                if kind=='long' and neck:guide=studio.facing(pic,matte)
                import detail
                alpha=detail.refine(np.asarray(rgb),matte*255,kind,edge,patches)
                if kind=="waist":strength=0;warn.append("허리 확대 사진 · 집게 복원과 끈 끝 확인")
                if precise and kind!="waist" and edge!='old':
                    try:
                        import precision
                        accurate=precision.refine(np.asarray(rgb),pic,matte,alpha,kind,patches,edge,warn)
                        if not accurate:warn.append('AI 결과 차이가 커서 기존 누끼 유지')
                    except Exception as e:
                        warn.append('AI 실행 실패 · 기본 누끼 사용 ('+type(e).__name__+')')
            else:alpha=trim(np.asarray(rgb),detect(rgb)*255)
            if not alpha.max():raise ValueError()
            x,y,w,h=cv.boundingRect(alpha)
            if x<5 or x+w>alpha.shape[1]-5 or y<8 or y+h>alpha.shape[0]-8:
                warn.append('사진 가장자리의 누끼 확인')
        except (ValueError,cv.error,IndexError):
            alpha=None
            kind=None;pins=[];patches=[]
            mode='full'
            warn.append('자동 분리가 어려워 전체 사진을 유지했어요')
    if alpha is None or mode=='full':
        strength=0
        if alpha is None:alpha=np.full((sh,sw),255,np.uint8)
    mh,mw=alpha.shape
    x,y,bw,bh=cv.boundingRect((alpha>80).astype('uint8'))
    sx,sy=sw/mw,sh/mh
    scale=min(W*occupancy/(bw*sx),H*occupancy/(bh*sy))
    cx,cy=(x+bw*.5)*sx,(y+bh*.5)*sy
    if kind and kind!='waist':
        scale,raise_by=studio.framing(alpha,kind,occupancy,sx,sy)
        cy+=raise_by/scale
    def affine(rx,ry):
        return np.float32([[scale*rx,0,(W-1)/2-scale*(cx-rx*.5)],[0,scale*ry,(H-1)/2-scale*(cy-ry*.5)]])
    m=cv.warpAffine(alpha,affine(sx,sy),(W,H))

    preview=cv.resize(m,(1000,1500),interpolation=cv.INTER_AREA)
    pre=mismatch(preview)
    field,score=warp(preview,strength,kind in ('bottom','long'))
    if pre>18 and strength:warn.append('좌우 차이가 커서 대칭 보정을 보류했어요')
    gy,gx=np.ogrid[:1500,:1000]
    field[...,0]-=gx.astype('f')
    field[...,1]-=gy.astype('f')
    uv=cv.resize(field,(W,H),interpolation=cv.INTER_LINEAR)*2
    gy,gx=np.ogrid[:H,:W]
    uv[...,0]+=gx.astype('f')
    uv[...,1]+=gy.astype('f')
    a=cv.remap(m,uv,None,cv.INTER_LINEAR)
    src=np.asarray(rgb)
    fixed=None
    crops=[]
    for px,py in pins:
        sz=max(14,round(.012*sw))
        crop=src[py-sz:py+sz,px-sz:px+sz]
        crops.append(data(cv.resize(crop,(96,96),interpolation=cv.INTER_CUBIC),'.jpg',97))
    if pins or patches:
        fixed=Image.fromarray(studio.retouch(src,patches,pins if pin_mode=='auto' else []))
    if guide:fixed=studio.mend(fixed or rgb,guide)
    if native_cut:
        out=(fixed if fixed is not None else rgb).convert('RGBA')
        mask=Image.fromarray(alpha)
        if mask.size!=out.size:mask=mask.resize(out.size,Image.Resampling.BILINEAR)
        out.putalpha(mask)
        return out
    if scale<.7 and not large:
        rgb=rgb.resize((round(sw*scale*1.35),round(sh*scale*1.35)),Image.Resampling.LANCZOS)
        src=np.asarray(rgb)
    ratio=sw/src.shape[1],sh/src.shape[0]
    mat=affine(*ratio)
    original=cv.warpAffine(src,mat,(W,H),flags=cv.INTER_CUBIC,borderValue=(240,240,240))
    if source_alpha:
        original=np.rint(original*(m[...,None]/np.float32(255))+240*(1-m[...,None]/np.float32(255))).astype('uint8')
    before=data(cv.resize(original,(1000,1500),interpolation=cv.INTER_AREA),'.jpg',93)
    del original
    raw_src=src
    if fixed is not None:
        if fixed.size!=rgb.size:fixed=fixed.resize(rgb.size,Image.Resampling.LANCZOS)
        src=np.asarray(fixed)
    for px,py in pins:
        px=px*scale+affine(1,1)[0,2];py=py*scale+affine(1,1)[1,2]
        mx,my=px,py
        for _ in range(5):
            loc=uv[min(H-1,max(0,round(my))),min(W-1,max(0,round(mx)))]
            mx+=px-float(loc[0]);my+=py-float(loc[1])
        marks.append([round(float(mx)),round(float(my)),max(3,round(.0036*sw*scale))])
    for i in range(2):uv[...,i]=(uv[...,i]-mat[i,2])/mat[i,i]
    colour=cv.remap(src,uv,None,cv.INTER_CUBIC,borderValue=(240,240,240))
    raw=data(cv.remap(raw_src,uv,None,cv.INTER_CUBIC,borderValue=(240,240,240))) if not source_alpha else None
    if not large:del uv
    repaired=bool(guide or neck and not source_alpha and mode=='auto' and (studio.long_neck(colour,a) if kind=='long' else (not kind and neckline(colour,a))))
    if not source_alpha and mode=='auto':
        im=Image.fromarray(colour); im.putalpha(Image.fromarray(a))
        clean=np.array(edge_color(im,5.5,True))
        colour=clean[...,:3].copy()
    if large:
        # Evaluate the preview displacement field against the original pixels in strips.
        factor=large/W
        oh=round(H*factor)
        big=np.empty((oh,large,4),np.uint8)
        ax=(np.arange(large,dtype='f')+.5)/factor-.5
        base=cv.remap(src,uv,None,cv.INTER_CUBIC,borderValue=(240,240,240))
        repair=cv.absdiff(colour,base).max(2)>1
        native=cv.resize(alpha,(sw,sh)) if alpha.shape!=(sh,sw) else alpha
        for start in range(0,oh,192):
            stop=min(start+192,oh)
            xx,yy=np.meshgrid(ax,(np.arange(start,stop,dtype='f')+.5)/factor-.5)
            pos=cv.remap(uv,xx,yy,cv.INTER_LINEAR,borderMode=cv.BORDER_REPLICATE)
            col=cv.remap(src,pos,None,cv.INTER_LANCZOS4,borderValue=(240,240,240))
            use=cv.remap(repair.astype('uint8'),xx,yy,cv.INTER_NEAREST)>0
            if use.any():col[use]=cv.remap(colour,xx,yy,cv.INTER_CUBIC)[use]
            big[start:stop,:,:3]=col
            big[start:stop,:,3]=cv.remap(native,pos,None,cv.INTER_LINEAR)
        return dict(full=data(big))
    score=mismatch(a)
    # Keep full RGB outside the cutout privately for the undo / restore brush.
    return dict(accurate=accurate,before=before,raw=raw,rgb=data(colour),mask=data(a),initial=round(float(pre),2),score=round(float(score),2),warnings=warn,size=[sw,sh],alpha=source_alpha,repaired=repaired,kind=kind,pins=marks,clips=len(patches),pinPhotos=crops)

def heal(imgbuf,maskbuf):
    # Only selected pixels are replaced. Edge padding comes from visible fabric.
    im=cv.imdecode(np.frombuffer(imgbuf,np.uint8),cv.IMREAD_UNCHANGED)
    sel=cv.imdecode(np.frombuffer(maskbuf,np.uint8),cv.IMREAD_GRAYSCALE)
    if im is not None and im.ndim==3 and im.shape[2]==3:im=cv.cvtColor(im,cv.COLOR_BGR2BGRA)
    if im is None or sel is None or im.ndim!=3 or im.shape[2]!=4 or sel.shape!=im.shape[:2]:raise ValueError('선택 영역을 다시 확인해 주세요.')
    a=im[...,3];col=im[...,:3].copy()
    mask=((sel>50)&(a>8)).astype('uint8')
    if not mask.any():raise ValueError('원단 안쪽을 칠해 주세요.')
    if (mask>0).sum()>(a>8).sum()*.85:raise ValueError('작은 영역으로 나눠 칠해 주세요.')
    # Inpaint with the original photo only, using nearby colour and weave.
    yy,xx=np.where(mask)
    x,y=max(0,xx.min()-42),max(0,yy.min()-42)
    d,e=xx.max()+43,yy.max()+43
    z=col[y:e,x:d];selected=mask[y:e,x:d];valid=a[y:e,x:d]
    if not ((valid>100)&(selected==0)).any():raise ValueError('주변 원단이 보이도록 범위를 줄여 주세요.')
    unknown=((valid<100)|(selected>0)).astype('uint8')
    band=cv.dilate(selected,np.ones((13,13),'uint8'))
    # Avoid smearing black hidden pixels into edge seams.
    if np.any(valid<100):
        known=np.argwhere(unknown==0)
        _,labels=cv.distanceTransformWithLabels(unknown,cv.DIST_L2,5,labelType=cv.DIST_LABEL_PIXEL)
        r,c=known[labels[valid<100]-1].T
        z[valid<100]=z[r,c]
    repaired=cv.inpaint(z,unknown&band,5,cv.INPAINT_NS)
    dst=im[y:e,x:d,:3]
    dst[selected>0]=repaired[selected>0]
    return cv.imencode('.png',im,[cv.IMWRITE_PNG_COMPRESSION,2])[1].tobytes()

