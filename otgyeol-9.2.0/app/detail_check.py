"""Local visual landmarks. Names describe candidates, not semantic labels."""
import cv2 as cv
import numpy as np
from PIL import Image
import landscape912

def locate(rgb,m,kind):
    x,y,w,h=map(int,cv.boundingRect(m))
    if min(w,h)<70:return []
    a=rgb[y:y+h,x:x+w]
    z=m[y:y+h,x:x+w]
    core=cv.erode(z,np.ones((7,7),'uint8'),borderType=0,borderValue=0)>0
    gray=cv.cvtColor(a,cv.COLOR_RGB2GRAY)
    light=cv.createCLAHE(3,(6,6)).apply(gray)
    edges=cv.Canny(light,32,80)
    edges[~core]=0
    out=[]
    def add(tag,u,v,b,d):
        l=max(0,int(u));t=max(0,int(v))
        r=min(w,int(u+b));bottom=min(h,int(v+d))
        if r-l>=3 and bottom-t>=3:
            out.append(dict(label=tag,box=[x+l,y+t,x+r,y+bottom]))
    if kind=='bottom':
        add('허리밴드',w*.23,0,w*.54,h*.1)
        # Search for two separated long strokes that contrast with the cloth.
        diff=a.astype('f')-np.median(a[core],axis=0) if core.any() else a*0
        strands=((diff.mean(2)>38)|(np.ptp(diff,axis=2)>42))&core
        rows,cols=np.ogrid[:h,:w]
        strands&=(rows>h*.07)&(rows<h*.43)&(abs(cols-w*.5)<w*.16)
        for u,v,b,d,n in cv.connectedComponentsWithStats(strands.astype('uint8'))[2][1:]:
            if d>h*.095 and b<w*.14 and n/d<w*.055:
                add('허리끈',u-2,v-2,b+4,d+4)
    else:
        add('카라·목선',w*.32,0,w*.36,h*.21)
        if kind!='vest':
            for start in (0,.83):
                piece=z[:,round(start*w):round((start+.17)*w)]
                yy=np.where(piece.sum(1)>.025*w)[0]
                if len(yy)>h*.07:add('소매 끝',start*w,max(0,yy[-1]-.09*h),.17*w,.1*h)
        # Vertically repeated round contours, deduplicated by level.
        buttons=[]
        for contour in cv.findContours(edges,cv.RETR_LIST,cv.CHAIN_APPROX_SIMPLE)[0]:
            u,v,b,d=cv.boundingRect(contour)
            if abs(u+b/2-w*.5)>.04*w or v<h*.11 or not (3<=b<=w*.055 and .7<b/d<1.4):continue
            if cv.contourArea(contour)<.4*b*d:continue
            if all(abs(v-v0)>h*.035 for _,v0,_,_ in buttons):buttons.append((u,v,b,d))
        if 3<=len(buttons)<=12 and np.std([u for u,v,b,d in buttons])<.026*w:
            for u,v,b,d in buttons:add('단추',u-2,v-2,b+4,d+4)
        stripe=edges[int(.18*h):int(.8*h),int(.45*w):int(.55*w)]>0
        if len(buttons)<3 and stripe.mean(0).max()>.5:
            add('지퍼·앞여밈',.45*w,.15*h,.1*w,.68*h)
    # Paired, near-horizontal pocket opening candidates.
    lines=cv.HoughLinesP(edges,1,np.pi/180,max(8,int(.073*w)),minLineLength=.095*w,maxLineGap=5)
    if lines is not None:
        found=[]
        for l,t,r,b in lines.reshape(-1,4):
            if not (.1*w<r-l<.31*w and abs(t-b)<.25*(r-l)):continue
            if not ((.1 if kind=='bottom' else .24)*h<t<(.5 if kind=='bottom' else .86)*h):continue
            if r<.49*w or l>.51*w:found.append((int(l),int(t),int(r)))
        pairs=[(i,j) for i in found for j in found if i[2]<.49*w and j[0]>.51*w
               and abs(i[1]-j[1])<.043*h and abs(i[0]+j[2]-w)<.11*w]
        if pairs:
            for l,t,r in max(pairs,key=lambda p:sum(v[2]-v[0] for v in p)):
                add('포켓 입구',l-2,t-5,r-l+4,11)
    # Compact high-contrast motifs may be lettering, print or embroidery.
    visible=cv.Canny(gray,65,150)
    visible[~core]=0
    dense=cv.boxFilter((visible>0).astype('f'),-1,(9,9))>.24
    for u,v,b,d,n in sorted(cv.connectedComponentsWithStats(dense.astype('uint8'))[2][1:],key=lambda s:-s[4]):
        if not (30<n<.055*w*h and b>.045*w and d>=5 and v>.06*h and v<.86*h):continue
        if any(l['label']=='무늬·로고' for l in out):break
        if np.std(gray[v:v+d,u:u+b])<20:continue
        add('무늬·로고',u-4,v-4,b+8,d+8)
    if kind!='bottom':
        band=gray[int(.87*h):int(.98*h),int(.29*w):int(.71*w)]
        if np.mean(abs(cv.Sobel(band,5,1,0)))>16:add('시보리·밑단',w*.29,h*.87,w*.42,h*.11)
    return out

def collect(p,kind):
    import garment_profile as gp
    rgb=gp.photo(p)
    m=gp.outline(rgb)
    return locate(rgb,m,kind) if m is not None else []

def test_candidate(src,image,item,matte):
    # Compare in the exact coordinates used for inference. Reject unrelated,
    # unregistered or border regions instead of reconstructing guessed content.
    if matte is None or matte.size!=image.size or image.mode!='RGBA':return image
    import garment_profile as gp
    rec=item.setdefault('detail_review',dict(events=[],warnings=[],attempts=0))
    kind=item.get('garment',{}).get('kind') or ('bottom' if item['row'][0].endswith('하의') else 'top')
    with Image.open(src) as f:
        ref=landscape912.upright(f).convert('RGB')
    if ref.size!=image.size:return image
    rgb=np.asarray(ref.resize(gp.SIZE,Image.Resampling.BILINEAR))
    outline=gp.outline(rgb)
    if outline is None:
        rec['status']='기준 윤곽 부족'
        return image
    w,h=image.size
    landmarks=locate(rgb,outline,kind)
    rec['reference']=landmarks
    sx,sy=w/320,h/480
    small=np.asarray(image.resize(gp.SIZE,Image.Resampling.BILINEAR))
    alpha=small[:,:,3]
    base=np.asarray(matte.resize(gp.SIZE))
    core=cv.erode(outline,np.ones((11,11),'uint8'))>0
    valid=core&(base>244)
    # Find enclosed groups of pixels missing from the current alpha.
    lost=(alpha<100).astype('uint8')
    jobs=[]
    for x,y,b,d,n in cv.connectedComponentsWithStats(lost)[2][1:]:
        if x<4 or y<4 or x+b>=316 or y+d>=476 or n<12:continue
        if not valid[y:y+d,x:x+b].all():continue
        jobs.append(('내부 원단',[x,y,x+b,y+d]))
    jobs.extend((g['label'],g['box']) for g in landmarks if g['label'] in ('단추','무늬·로고','허리끈','포켓 입구','지퍼·앞여밈'))
    # Protect the hanger, neck opening, original cutouts and outer seam.
    top=cv.boundingRect(outline)[1]
    result=image
    rec['comparison']=[]
    for label,(x,y,r,b) in jobs:
        if y<top+20 or x<5 or r>=315 or b>=475:continue
        roi=np.s_[y:b,x:r]
        if valid[roi].mean()<.97:continue
        hole=label=='내부 원단'
        if not hole:
            if np.min(alpha[roi])<230:continue
            before=cv.cvtColor(rgb[roi],cv.COLOR_RGB2GRAY)
            after=cv.cvtColor(small[roi][:,:,:3],cv.COLOR_RGB2GRAY)
            if before.std()<11 or after.std()>.5*before.std():continue
            if np.mean(cv.absdiff(before,after))<7:continue
        record={'label':label,'box':[int(v) for v in (x,y,r,b)],'adopted':False}
        rec['comparison'].append(record)
        area=(r-x)*(b-y)
        msg=label+' 손실 의심 · 위치 '+str(round((x+r)*sx/2))+', '+str(round((y+b)*sy/2))
        if area>1650 or rec['attempts']>=3:
            rec['warnings'].append(msg);continue
        box=(round((x-3)*sx),round((y-3)*sy),round((r+3)*sx),round((b+3)*sy))
        raw=np.asarray(ref.crop(box))
        old=np.asarray(result.crop(box))
        prior=np.asarray(matte.crop(box))
        border=np.ones(prior.shape,bool)
        px=max(1,round(sx));py=max(1,round(sy))
        border[py:-py,px:-px]=False
        diff=np.max(cv.absdiff(raw,old[:,:,:3]),axis=2)
        if (np.percentile(diff[border],95)>5 or old[:,:,3][border].min()<248
            or prior.min()<235 or old.shape[0]*old.shape[1]>.022*w*h):
            rec['warnings'].append(msg);continue
        rec['attempts']+=1
        new=old.copy()
        if hole:
            edit=old[:,:,3]<251
            new[edit,:3]=raw[edit]
            new[edit,3]=255
        else:
            edit=(diff>2)&~border
            if old[:,:,3].min()<250 or edit.mean()>.68:
                rec['warnings'].append(msg);continue
            new[edit,:3]=raw[edit]
        def loss(p):
            return int(cv.absdiff(raw,p[:,:,:3]).sum())+int((255-p[:,:,3]).sum())*3
        orig,score=loss(old),loss(new)
        record.update(before=orig,after=score)
        # Require a material improvement, a continuous boundary, and no
        # edits outside the supported interior. Never paste a mirrored logo.
        if not orig or score>.3*orig or edit[border].any() or not edit.any():
            rec['warnings'].append(msg);continue
        if result is image:result=image.copy()
        result.paste(Image.fromarray(new),box[:2])
        record['adopted']=True
        rec['events'].append(label+' 원본 복원')
    rec['status']='복원 채택' if result is not image else ('확인 필요' if rec['warnings'] else '유지')
    return result

