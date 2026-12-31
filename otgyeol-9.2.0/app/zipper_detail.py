"""Recover a bottom pull only from an aligned photograph with verified cutouts."""
import cv2 as cv
import numpy as np
from PIL import Image

def patch(pic,im,s,small=None,relocate=False):
    rgb=np.float32(pic)
    a=np.array(im)
    h,w=a.shape[:2]
    bg=np.median(rgb[-max(5,round(s*35)):],axis=(0,1))
    dist=np.abs(rgb-bg).max(2)
    if bg.min()<155 or np.percentile(dist[-round(20*s):],95)>10:return
    opaque=a[:round(70*s),:,3]>245
    if not relocate and (opaque.mean()<.4 or np.median(np.abs(rgb[:len(opaque)]-a[:len(opaque),:,:3])[opaque])>8):return
    k=max(3,round(3*s)|1)
    solid=cv.morphologyEx(np.uint8(dist>17),cv.MORPH_CLOSE,cv.getStructuringElement(cv.MORPH_ELLIPSE,(k,k)))
    n,labels,stats,cs=cv.connectedComponentsWithStats(1-solid)
    yy,xx=np.indices((h,w))
    holes=[]
    for j,(x,y,b,c,count) in enumerate(stats[1:],1):
        if (x>0 and x+b<w and y+c<h and 65*s<y<222*s and 7*s<b<43*s
            and 5*s<c<32*s and count>40*s*s and count>.43*b*c
            and np.median(dist[labels==j])<10):holes.append(j)
    pairs=[]
    for u in holes:
        for v in holes:
            dx,dy=cs[v]-cs[u]
            if abs(dx)>17*s or not 26*s<dy<62*s:continue
            if not 1.15*stats[u,2]<=stats[v,2]<3*stats[u,2] or stats[v,2]<17*s:continue
            xu,yu=cs[u];xv,yv=cs[v]
            if abs(xu-w/2)>w*.36:continue
            bridge=dist[round(yu+11*s):round(yv-13*s),round((xu+xv)/2-6*s):round((xu+xv)/2+6*s)]
            if not bridge.size or np.median(bridge)<24:continue
            pairs.append((u,v))
    if small is not None:
        x,y,r,t=small
        zone=(xx>=x)&(xx<r)&(yy>=y)&(yy<t)
        alpha=np.clip((dist-10)*12,0,255)
        check=[]
    else:
        if len(pairs)!=1:return
        u,v=pairs[0]
        xu,yu=cs[u];xv,yv=cs[v]
        t=np.clip((yy-yu)/(yv-yu),0,1)
        zone=(np.abs(xx-xu-(xv-xu)*t)<(.5*stats[v,2]+12*s))&(yy>=stats[u,1]-round(9*s))&(yy<stats[v,1]+stats[v,3]+round(11*s))
        outside=np.unique(np.r_[labels[-1],labels[:,0],labels[:,-1]])
        metal=(solid>0)|~np.isin(labels,outside)
        metal[(labels==u)|(labels==v)]=False
        alpha=metal.astype('float32')*255
        check=[[int(round(xu)),int(round(yu))],[int(round(xv)),int(round(yv))]]
        # Require support on both rails, and a continuous end below the hole.
        if not relocate and not np.any((a[:,:,3]>160)&(np.abs(xx-xu)<18*s)&(yy<yu)&(yy>yu-32*s)):return
        regions=np.uint8(metal&zone)
        _,cc,boxes,_=cv.connectedComponentsWithStats(regions)
        z=max(range(1,len(boxes)),key=lambda q:boxes[q,4],default=0)
        if not z or boxes[z,1]+boxes[z,3]<stats[v,1]+stats[v,3]+s or boxes[z,1]>yu:return
        alpha[cc!=z]=0
        rails=regions[round(yv),:]
        if not rails[:int(xv)].any() or not rails[int(xv):].any():return
    alpha=cv.GaussianBlur(np.float32(alpha),(3,3),.62)
    mask=np.uint8(np.rint(alpha))
    before=a[:,:,3].copy()
    if relocate:
        # Register on the surviving upper opening. Do not move the jacket
        # or borrow its background when a later warp displaced the pull.
        _,_,boxes,points=cv.connectedComponentsWithStats(np.uint8(before<125))
        anchors=[(px,py) for (l,t,b,c,n),(px,py) in zip(boxes[1:],points[1:])
                 if abs(px-xu)<32*s and abs(py-yu)<45*s and 5*s<b<24*s
                 and 4*s<c<22*s and n>30*s*s and n>.4*b*c and l*t>0 and l+b<w and t+c<h]
        def has_stem(point):
            x,y=map(round,point)
            stem=before[y+round(10*s):y+round(16*s),x-round(5*s):x+round(5*s)]
            return stem.size and np.mean(stem>160)>=.85
        anchors=list(filter(has_stem,anchors))
        if len(anchors)!=1:return
        px,py=anchors[0]
        dx,dy=round(px-xu),round(py-yu)
        check=[[x+dx,y+dy] for x,y in check]
        if any(not (32*s<x<w-32*s and 0<y<h-25*s) for x,y in check):return
        # Both rails at the surviving opening and a solid metal stem must
        # still be present. An intact lower loop needs no intervention.
        left,right=round(px-26*s),round(px+26*s)
        center=round(px)
        line=before[round(py),left:right]>150
        if not line[:center-left].any() or not line[center-left:].any():return
        if np.any(before[round(yv+dy):round(yv+dy+15*s),left:right]>120):return
        zone=np.roll(zone,(dy,dx),(0,1))&(yy>=round(py+8*s))
        if np.any((before>120)&(yy>=round(py+11*s))&(yy<yv+dy)&
                  (abs(xx-px)<31*s)&~zone):return
        mask=np.roll(mask,(dy,dx),(0,1))
        rgb=np.roll(rgb,(dy,dx),(0,1))
        zone&=(mask>0)|(before>0)
        # Feather the join in premultiplied colour on the solid stem only.
        mix=np.clip((yy-py-8*s)/(11*s),0,1).astype('f')
        new=mix*mask
        old=(1-mix)*before
        rgb=(rgb*new[:,:,None]+a[:,:,:3]*old[:,:,None])/np.maximum((new+old)[:,:,None],1)
        mask=np.rint(new+old).astype('uint8')
        rgb=np.clip(np.rint(rgb),0,255)
    if small is not None:mask=np.maximum(mask,before)
    changed=zone&(np.abs(mask.astype(int)-before)>30)
    if changed.sum()<max(12,25*s*s):return
    a[zone,:3]=rgb[zone,:3]
    a[zone,3]=mask[zone]
    y,x=np.where(changed)
    return Image.fromarray(a),[int(x.min()),int(y.min()),int(x.max()+1),int(y.max()+1)],check

def apply(im,reference,item,small=None):
    if item['row'][2]!='정면' or not item['row'][0].endswith(('상의','패딩','청재킷','긴옷','민소매')):return im
    w,h=im.size
    if w<1500 or not 1.05<h/w<1.9:return im
    s=w/3333
    c=w//2
    alpha=np.asarray(im.getchannel('A').crop((c-round(240*s),0,c+round(240*s),h)))
    y=int(np.median(h-1-(alpha[::-1]>120).argmax(0)))
    if not .35*h<y<h-round(170*s):return im
    l=c-round(300*s);t=y-round(110*s)
    box=(l,t,c+round(300*s),y+round(170*s))
    relocate=False
    if isinstance(reference,Image.Image):pic=reference.crop(box) if reference.size==im.size else reference
    elif not item.get('pre_symmetry'):
        spec=(item.get('studio6') or {}).get('transform')
        if not spec or small is not None or item.get('manual_change'):return im
        if '지퍼 손잡이 보정' not in item.get('note',''):return im
        (nw,nh),(dx,dy)=spec
        if not .8<nw/w<1.2 or abs(nw/w-nh/h)>.002:return im
        box=(l,y-round(130*s),c+round(300*s),y+round(200*s))
        t=box[1]
        with Image.open(reference) as original:
            if original.size!=im.size:return im
            region=tuple((v-off)*scale for v,off,scale in zip(box,(dx,dy)*2,(w/nw,h/nh)*2))
            if min(region)<0 or region[2]>w or region[3]>h:return im
            pic=original.resize((box[2]-l,box[3]-t),Image.Resampling.LANCZOS,box=region).convert('RGB')
        relocate=True
    else:
        with Image.open(reference) as original:
            if original.size!=im.size:return im
            pic=original.crop(box).convert('RGB')
    result=patch(pic,im.crop(box),s,small,relocate)
    if not result:return im
    crop,(x1,y1,x2,y2),holes=result
    out=im.copy();out.paste(crop,box)
    item['zipper_edit']=dict(box=[l+x1,t+y1,l+x2,t+y2],holes=[[l+x,t+y] for x,y in holes],
        description='밑단 지퍼 고리 복원 · 원본의 금속 테두리를 살리고 두 구멍은 투명하게 유지했습니다.' if holes else '밑단 아래로 드러난 지퍼 금속 부분을 원본에서 복원했습니다.')
    return out

def protect(image,reference,item,log):
    try:
        fixed=apply(image,reference,item)
        if fixed is not image:
            warnings=verify(fixed,item)
            if warnings:
                item.pop('zipper_edit',None)
                item['zipper_warning']=warnings[0]
                log(warnings[0])
                return image
            log(item['zipper_edit']['description'])
        return fixed
    except Exception as e:
        item.pop('zipper_edit',None)
        item['zipper_warning']='밑단 금속 확인 · 자동 대조 보류'
        log(item['zipper_warning']+' · '+str(e)[:80])
        return image

def verify(image,item):
    info=item.get('zipper_edit',{})
    if not info:return []
    box=info['box']
    mask=np.asarray(image.crop(box).getchannel('A'))
    holes=info['holes']
    l,t,r,b=box
    support=np.asarray(image.crop((l-32,t-60,r+32,b+10)).getchannel('A'))
    _,components,stats,_=cv.connectedComponentsWithStats(np.uint8(support>120))
    if not any(y==0 and y+h>=support.shape[0]-15 for x,y,w,h,n in stats[1:]):
        return ['지퍼와 밑단 연결 확인']
    if not holes:
        return [] if (mask>150).sum()>20 else ['지퍼 금속 손실 의심']
    # Check both transparent openings and the continuous metal around the lower loop.
    for x,y in holes:
        if image.getpixel((x,y))[3]>90:return ['지퍼 고리 구멍 막힘 의심']
    x,y=holes[-1]
    crop=image.crop((x-45,y-46,x+46,y+46)).getchannel('A')
    arr=np.uint8(np.asarray(crop)<115)
    _,labels=cv.connectedComponents(arr,connectivity=4)
    lab=labels[46,45]
    if not lab or lab in np.r_[labels[0],labels[-1],labels[:,0],labels[:,-1]]:return ['지퍼 고리 끊김 의심']
    return []

