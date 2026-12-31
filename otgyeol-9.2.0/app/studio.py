"""Warm backlit rack photos. Measurements use image proportions, never filenames."""
import cv2 as cv
import numpy as np
from PIL import Image
from cut import blob

def points(pic):
    # First pass at half scale. Recheck the head and its dark rim at full resolution.
    h,w=pic.shape[:2]
    small=cv.resize(pic,(1667,2500),interpolation=cv.INTER_AREA)
    gray=cv.cvtColor(small,cv.COLOR_RGB2GRAY)
    score=cv.subtract(cv.blur(gray,(3,3)),cv.blur(gray,(13,13)))
    peaks=(score>=13)&(cv.dilate(score,np.ones((9,9),np.uint8))==score)&(gray>=126)
    yy,xx=np.where(peaks)
    limit=np.argsort(score[yy,xx])[::-1][:3500]
    u=xx[limit]/1667;v=yy[limit]/2500
    use=(v>.255)&(v<.92)&(abs(u-.5)>.012)&(abs(u-.5)<.47)
    u,v=u[use],v[use]
    if not len(u):return []
    # Centre on the complete disc, not on an off-centre specular highlight.
    xx=np.round((u+.5/1667)*w-.5).astype(int)
    yy=np.round((v+.5/2500)*h-.5).astype(int)
    g=cv.cvtColor(pic,cv.COLOR_RGB2GRAY)
    dy,dx=np.mgrid[-9:10,-9:10].reshape(2,-1)
    patch=g[yy[:,None]+np.rint(dy*h/5000).astype(int),xx[:,None]+np.rint(dx*w/3333).astype(int)].astype('f')
    weights=np.clip(patch-np.percentile(patch,22,axis=1)[:,None]-17,0,55)
    weights[:,dx*dx+dy*dy>81]=0
    u=u+np.clip((weights*dx).sum(1)/(weights.sum(1)+.01),-3,3)/3333
    v=v+np.clip((weights*dy).sum(1)/(weights.sum(1)+.01),-3,3)/5000
    t=np.arange(24)*np.pi/12
    def ring(r):
        x=((u[:,None]+.5/1667)*w-.5+r*w/3333*np.cos(t)).round().astype(int)
        y=((v[:,None]+.5/2500)*h-.5+r*h/5000*np.sin(t)).round().astype(int)
        return pic[y,x].astype('f')
    core=ring(3);edge=ring(9);outer=ring(15)
    center=core.mean(1)
    light=center.mean(1)
    diff=core.mean(2)-edge.mean(2)
    surrounding=outer.mean(2)
    ok=(np.ptp(center,axis=1)<78)&(light>134)&(center[:,2]-center[:,0]>-54)
    ok&=(np.percentile(diff,18,axis=1)>11)&(diff.mean(1)>26)&(surrounding.std(1)<39)
    ok&=(light-surrounding.mean(1)>15)&((core.mean(2).std(1)<40)|(diff.mean(1)>95))
    ok&=(light>=151)&(diff.mean(1)>42)&(surrounding.std(1)<23)
    ok&=(np.percentile(diff,12,axis=1)>21)
    ok&=(light-surrounding.mean(1)>45)|(diff.mean(1)>65)
    # A pin may be half hidden by a seam. Pass this weaker evidence on
    # only as a possible partner to a clear head on the opposite side.
    partial=(light>142)&(np.ptp(center,axis=1)<80)&(diff.mean(1)>55)&(surrounding.std(1)<25)&(np.percentile(diff,12,axis=1)>6)&(light-surrounding.mean(1)>48)
    strong=ok.copy()
    ok|=partial
    found=[]
    for i in np.where(ok)[0]:
        x,y=round((u[i]+.5/1667)*w),round((v[i]+.5/2500)*h)
        if any(abs(x-a)+abs(y-b)<.006*w for a,b,*_ in found):continue
        found.append((x,y,int(light[i]),int(diff.mean(1)[i]),int(surrounding.std(1)[i]),bool(strong[i])))
    return found

def hanger(pic):
    r,g,b=pic.astype('f').transpose(2,0,1)
    h,w=r.shape
    gold=((r-b>38)&(r-g>10)&(g-b>11)&(r>151)&(g>108)&(b<185))
    gold[:int(.055*h)]=False
    gold[int(.17*h):]=False
    n,lab,stats,pts=cv.connectedComponentsWithStats(gold.astype('uint8'))
    for j in range(1,n):
        x,y,bw,bh,area=map(int,stats[j])
        if .235*w<bw<.73*w and .008*h<bh<.059*h and area>.0024*w*h and abs(pts[j,0]-w/2)<.13*w:
            return (x,y,bw,bh)
    return None

def opening(a,k):
    return cv.morphologyEx(a.astype('uint8'),cv.MORPH_OPEN,cv.getStructuringElement(cv.MORPH_ELLIPSE,(k,k)))
def segment(rgb):
    w=1200;h=round(rgb.height*w/rgb.width)
    if not 1300<=h<=2100:raise ValueError('세로 촬영 사진을 사용해 주세요')
    pic=np.array(rgb.resize((w,h),Image.Resampling.LANCZOS))
    wood=hanger(pic)
    yy,xx=np.ogrid[:h,:w]
    r,g,b=cv.GaussianBlur(pic,(5,5),.95).astype('f').transpose(2,0,1)
    light=(r+g+b)/3
    if wood and wood[2]>640 and len(clips(pic,wood))==2:
        x,y,bw,bh=wood
        # Close-up. Estimate board colour from both upper margins.
        bg=np.median(pic[y:y+bh,:80],axis=(0,1))
        cloth=(light<bg.mean()-54)|((b-r)>1)|((r-b)>55)
        cloth[:y+bh+int(.05*bw)]=False
        a=opening(cloth,15)
        _,ids=cv.connectedComponents(a)
        a=(ids==ids[int(.65*h),w//2]).astype('uint8')
        cs,_=cv.findContours(a,cv.RETR_EXTERNAL,cv.CHAIN_APPROX_SIMPLE)
        cv.drawContours(a,cs,-1,1,-1)
        if a[-1].mean()>.6:
            return pic,a,'waist',wood
    mid=np.s_[int(h*.35):int(h*.49),int(w*.35):int(w*.43)]
    R,G,B=np.median(pic[mid],axis=(0,1))
    pale=(R+G+B)/3>190
    shade=(r<199)|(g<184)|(b<164)
    if G>R+16 and G>B+6:
        shade=(g-r>6)|(light<94)
    elif R-G>26:
        shade=(r-g>max(18,(R-G)*.33))|(light<136)
        if R>200:shade=(r-g>max(27,(R-G)*.43))&(g<205)
        if R>155 and R-G>60:shade=(r-g>40)&(g<180)
    elif B-R>10 or (pale and B>R-8):
        shade=((r-b<(5 if pale else -3))&(light<226))|(light<145)
    elif pale and R-B>23:
        shade=(r-b>26)&(g-b>14)
    elif R-B>28 and R>148:
        shade=(r-b>31)&(r-g>14)
    elif R<100 and G<100:
        shade=light<137
    elif R<145 and G<116:
        shade=light<159
    else:shade=(light<192)|(r-b>34)
    # Discard upright rails. On overlapping sleeves, use fabric colour to
    # separate the sleeve from metal outside the main light panel.
    dist=np.abs(xx-w*.50)/w
    valid=(yy>h*.076)&(yy<h*.952)&(dist<.49)
    if wood:
        x,y,bw,bh=wood
        valid&=(yy>y+bh+3)&(dist<np.clip(.29+(yy/h-.20)*.24,.29,.392))
    else:
        valid&=(dist<.34)|((yy>h*.30)&(yy<h*.81))
    lined=not wood and light[mid].mean()<100 and np.mean(light[int(.81*h):int(.86*h),int(.39*w):int(.435*w)])<160 and np.percentile(light[int(.31*h):int(.48*h),530:670],80)>165
    if lined:
        # Cream lining between two dark open fronts belongs to the coat.
        panel=(dist<.127)&(yy>.105*h)&(yy<.895*h)&(light<226)
        shade|=panel
    core=blob(opening(shade&valid&(dist<.34),15))
    y0=int(np.where(core.sum(1)>w*.075)[0][0])
    y1=int(np.where(core.sum(1)>w*.057)[0][-1])
    kind='bottom' if wood else ('long' if y1-y0>h*.63 else 'top')
    if not wood:
        if kind=='long':valid&=(dist<.36)|((yy>h*.30)&(yy<h*.65))
        if R<150 and G<120 and not (B-R>10 and G-R>15):
            rim=dist>.355
            if B-R>10:cloth=((r-b<-8)&(light<198))|(light<92)
            elif R-G>32:cloth=(r-g>30)&(g<180)
            elif R-G>13:cloth=(r-g>9)&(light<143)&(r-b>14)
            else:cloth=(light<min(108,max(60,R+55)))|((b-r>3)&(light<155))
            shade[rim.repeat(h,0)]=cloth[rim.repeat(h,0)]
    if kind=='top' and B-R>10 and G-R>15:
        shade=((light<162)&(dist<.33))|((r-b<-6)&(light<193))
        # Use a neighbourhood larger than one check to keep crossing stripes.
        shade|=(cv.blur(b-r,(17,17))>13)&(light<177)
    if kind=='top' and R>200 and R-G>56:
        shade=(r-g>36)&(g<209)
    if kind=='top' and R-G>45 and R<200:shade|=(light<108)&(r-g>10)
    if kind=='top' and R>200 and R-G>56:shade=((r-g>41)&(g<208)&(b-g>-2))|((light<161)&(dist<.32))
    if kind=='long' and R-G>28:
        shade|=(r-g>15)&(light<167)&(dist<.395)
    if kind=='long' and R<98:
        shade|=(light<92)&(dist<.39)
    # Brown tweed and a brown floor have similar colour. Exclude smooth
    # areas beyond the rail using local weave detail.
    if kind=='top' and 96<R<136 and 11<R-G<31 and R-B>15:
        texture=cv.blur(np.abs(light-cv.blur(light,(7,7))),(13,13))
        shade&=(dist<.35)|(texture>7)
    valid&=(yy>=y0-35)&(yy<=y1+int(h*.11))
    mask=shade&valid
    if kind=='long' and lined:
        # Preserve interior lining that can split two dark fronts.
        band=(dist<.118)&(yy>y0+15)&(yy<y1-90)
        mask|=band&(light<230)
        mask=cv.morphologyEx(mask.astype('uint8'),cv.MORPH_CLOSE,np.ones((9,23),np.uint8))>0
    if kind=='top':
        mask=cv.morphologyEx(mask.astype('uint8'),cv.MORPH_CLOSE,np.ones((9,9),np.uint8))>0
    if wood:
        # Remove the horizontal wire before closing internal holes. Its gap
        # to the waistband would otherwise be filled with studio background.
        part=mask[:int(h*.265)]
        part[:]=cv.morphologyEx(part.astype('uint8'),cv.MORPH_OPEN,np.ones((18,1),np.uint8))>0
    base=blob(opening(mask,23))
    # A second broad opening removes rail segments touching the sleeves.
    broad=opening(base,47)
    if np.count_nonzero(broad)>.92*base.sum():
        base&=cv.dilate(broad,cv.getStructuringElement(cv.MORPH_ELLIPSE,(29,29)))
    # Reattach fine edges to the main region but not to distant supports.
    close=cv.dilate(base,cv.getStructuringElement(cv.MORPH_ELLIPSE,(21,21)))>0
    a=blob(mask&close)
    if wood:
        a[:int(.265*h)]&=cv.morphologyEx(a[:int(.265*h)],cv.MORPH_OPEN,np.ones((21,1),np.uint8))
    contours,_=cv.findContours(a,cv.RETR_EXTERNAL,cv.CHAIN_APPROX_SIMPLE)
    cv.drawContours(a,contours,-1,1,-1)
    a=cv.morphologyEx(a,cv.MORPH_CLOSE,cv.getStructuringElement(cv.MORPH_ELLIPSE,(7,7)))
    if kind=='top' and not pale:
        # Rejoin the outline across a pale sleeve label.
        for sl in (slice(0,230),slice(w-230,w)):
            region=a[:,sl].copy()
            full=cv.morphologyEx(region,cv.MORPH_CLOSE,cv.getStructuringElement(cv.MORPH_ELLIPSE,(64,151)),borderType=cv.BORDER_CONSTANT,borderValue=0)
            region[(full>0)&(light[:,sl]<210)]=1
            a[:,sl]=region
    if kind=='top':
        # Find thin dangling zipper hardware, including the ring's inner opening.
        midx=w//2
        l,r0=midx-int(.10*w),midx+int(.10*w)
        level=int(np.median(h-1-np.argmax(a[::-1,l:r0],axis=0)))
        y2=min(h,level+int(.053*h))
        roi=pic[level-20:y2,l:r0]
        if roi.shape[0]>30:
            gray=cv.cvtColor(roi,cv.COLOR_RGB2GRAY)
            dark=(gray.astype('f')<cv.GaussianBlur(gray,(0,0),6).astype('f')-11)|(gray<155)
            ext=cv.morphologyEx(dark.astype('uint8'),cv.MORPH_CLOSE,np.ones((2,2),np.uint8))
            zone=a[level-20:y2,l:r0]
            zone[:]=zone|ext
            a=blob(a)
    # Check the edge against the fabric rather than the brightness of
    # the support. Retain short pale interruptions such as sleeve labels.
    far=dist>.337
    valid_colour=None
    if kind=='top' and B-R>10 and G-R>15:valid_colour=(b-r>5)|(cv.blur(b-r,(13,13))>12)
    elif kind=='top' and R-G>55 and R>200:valid_colour=(r-g>35)&(b>g-4)
    elif kind=='top' and R-G>55:valid_colour=(r-g>28)
    elif kind=='top' and R<85 and B>R:valid_colour=(b-r>0)&(light<172)
    elif kind=='long' and R-G>55:valid_colour=(r-g>28)&(b-g>12)
    elif wood and R-G>50:valid_colour=r-g>39
    if valid_colour is not None:
        outer=far&(a>0)
        allowed=(valid_colour|~far)&(a>0)
        filled=cv.morphologyEx(allowed.astype('uint8'),cv.MORPH_CLOSE,cv.getStructuringElement(cv.MORPH_ELLIPSE,(33,127)),borderType=cv.BORDER_CONSTANT,borderValue=0)
        a[outer&(filled==0)]=0
        a=blob(a)
    if kind=='long':
        # Cut thin hanger tips rising above the neckline.
        a[:y0+125]&=opening(a[:y0+125],17)
        # Restore narrow open gaps to the wall near the wrist.
        exterior=(light>217)&(dist>.275)
        a[exterior]=0
        if R-G>26 and G>10:
            a[(dist>.33)&(r-g<16)&(light>102)]=0
    if kind=='top' and R>200 and R-G>56:
        a[(dist>.34)&(b-g<0)]=0
    if not wood:
        # Compute the opening on the entire silhouette so the strip boundary
        # cannot create a rectangular step midway down a diagonal sleeve.
        safe=cv.dilate(opening(a,21),np.ones((5,5),np.uint8))
        for sl in (slice(0,194),slice(w-194,w)):
            side=a[:,sl]
            # Remove narrow vertical rail spikes along the cuffs.
            side&=safe[:,sl]
            if kind=='top':
                # Linearly bridge small rectangular cut-outs left by light tags.
                reg=side if sl.start==0 else side[:,::-1]
                edge=reg.argmax(1)
                for start in np.flatnonzero(np.diff(edge)>8):
                    if start<h*.49 or edge[start]==0:continue
                    stop=min(h-1,start+145)
                    hits=np.where((np.diff(edge[start:stop])<-7)&(edge[start+1:stop]>0))[0]
                    if not len(hits):continue
                    end=start+hits[0]+1
                    if end-start<10 or abs(edge[end]-edge[start])>55:continue
                    for j in range(start,end):
                        target=round(edge[start]+(edge[end]-edge[start])*(j-start)/(end-start))
                        if 0<edge[j]-target<41:reg[j,target:edge[j]]=1
    a=blob(a)
    if kind=='long' and R<110:
        # Flood from outside so enclosed lining is protected.
        wall=(light>165)&(r-b>9)&(r-g>5)
        n,ids=cv.connectedComponents(((a==0)|wall).astype('uint8'))
        a[(ids==ids[0,0])&((dist>.18)|((yy>y1-100)&(dist<.10))|((yy<y0+65)&(dist<.1)))]=0
        if R-G>26:
            a[(dist>.34)&((r-g<23)|(b<g-7))]=0
            a&=cv.dilate(opening(a,33),np.ones((5,5),np.uint8))
    if kind=='top' and pale and R-B>23 and G-B>20:
        a[((g-b<17)|(r-g>13))&(dist>.17)]=0
        a=blob(opening(a,17) | (a & (dist<.17)).astype('uint8'))
        cv.drawContours(a,cv.findContours(a,cv.RETR_EXTERNAL,cv.CHAIN_APPROX_SIMPLE)[0],-1,1,-1)
    if kind=='top' and R<135 and 13<R-G<32:
        pink=(r-g>29)&(b-g>4)&(dist<.10)&(yy>y0-20)&(yy<y0+140)
        a[opening(pink,7)>0]=1
        a=cv.morphologyEx(a,cv.MORPH_CLOSE,np.ones((9,9),np.uint8))
        # Detect the tall parallel metal pole beyond the sleeve.
        rail=cv.morphologyEx(((light<175)&(g-b>10)&(dist>.405)).astype('uint8'),cv.MORPH_OPEN,np.ones((85,1),np.uint8))
        a[(cv.dilate(rail,np.ones((27,15),np.uint8))>0)&(g-b>9)]=0
        a[(dist>.40)&(light>165)&(r-g<28)]=0
    a=blob(a)

    if kind=='top' and R<135 and 13<R-G<32:
        a=blob(opening(a,39) | (a & (dist<.35)).astype('uint8'))
    # Bright pin heads are not holes. Close only tiny enclosed islands
    # while keeping true openings such as the bottom zipper ring.
    n,labels,stats,_=cv.connectedComponentsWithStats(1-a)
    tiny=(stats[:,4]<85)&(stats[:,2]<13)&(stats[:,3]<13)
    tiny[0]=False
    if kind=='top':
        tiny&=(np.abs(stats[:,0]-w*.5)>w*.11)|(stats[:,1]<h*.48)
    a[tiny[labels]]=1
    return pic,a,kind,wood

def clips(pic,wood):
    """Two vertical metal clips below the wooden bar."""
    x,y,bw,bh=wood
    gray=cv.cvtColor(pic,cv.COLOR_RGB2GRAY).astype('f')
    gx=np.abs(cv.Sobel(gray,cv.CV_32F,1,0,ksize=3))
    out=[]
    for side in [1,-1]:
        X=x if side==1 else x+bw
        sx=np.arange(round(.061*bw),round(.247*bw))
        # Find the two long parallel edges over the lighter background.
        p=gx[y+round(.116*bw):y+round(.222*bw),X+side*sx]
        p=np.minimum(p,320)
        best=None
        for slope in np.arange(-.14,.15,.035):
            v=np.mean([np.roll(row,-round(slope*(i-len(p)*.65))) for i,row in enumerate(p)],0)
            v=cv.GaussianBlur(v[None,:],(7,1),1.2)[0]
            for wid in range(round(.047*bw),round(.062*bw)+1):
                s=v[:-wid]+v[wid:]+np.minimum(v[:-wid],v[wid:])*1.6
                j=int(s.argmax())
                trial=(s[j],X+side*(sx[j]+wid/2),slope*side,wid)
                if best is None or trial[0]>best[0]:best=trial
        score,c,slope,wid=best
        if score<80:continue
        out.append((int(c),int(y+.185*bw),float(slope),int(bw*.037)))
    return out

def waist(pic,a,wood):
    rects=clips(pic,wood)
    h,w=a.shape
    top=np.argmax(opening(a,15)>0,axis=0).astype('f')
    # Use the nearest intact waistband column as the vertical reference.
    x,y,bw,bh=wood
    valid=(top>y+bh)&(top<y+bw*.39)
    for cx,cy,slope,r in rects:
        valid[max(0,cx-r-5):cx+r+6]=False
    if valid.sum()<bw*.38:return []
    ix=np.arange(w)
    clean=np.interp(ix,ix[valid],top[valid]).astype('f')
    curve=cv.GaussianBlur(clean[None],(0,1),3)[0]
    patches=[]
    for cx,cy,slope,r in rects:
        if abs(cy-curve[cx])>bw*.107:continue
        side=1 if cx<w//2 else -1
        shift=side*int(r*2.75)
        left,right=cx-r-5,cx+r+6
        if left+shift<0 or right+shift>=w:continue
        low=int(min(curve[left:right])-5);high=int(max(curve[left:right])+bw*.112)
        u=np.arange(left,right)
        base=curve[u]
        a[y+bh:low,left:right]=0
        a[low:high,left:right]=(np.arange(low,high)[:,None]>=base)
        # Match the seam at both edges using intact fabric from the other half.
        donors=u+shift
        if len(rects)==2:
            other=next(z[0] for z in rects if z[0]!=cx)
            best=float('inf')
            rows=np.arange(3,int(.084*bw))[:,None]
            border=np.r_[2:6,len(u)-6:len(u)-2]
            target=pic[np.rint(base[border]+rows).astype(int),u[border]].astype('f')
            for offset in range(int(.106*bw),int(.158*bw),1):
                candidate=other-side*offset-(u-cx)
                if not valid[candidate].all():continue
                pos=np.rint(curve[candidate[border]]+rows).astype(int)
                sample=pic[pos,candidate[border]].astype('f')
                cost=np.mean(abs(target-sample))+.10*offset
                if cost<best:best=cost;donors=candidate
        patches.append((left,right,low,high,donors,curve[donors]-curve[u]))
    # Suppress wire protrusions, leaving original cloth shape.
    cap=int(np.median(curve[valid])+.07*bw)
    a[:cap]&=(np.arange(cap)[:,None]>=curve-3)
    return patches

def locate(pic,mask,kind):
    if min(pic.shape[:2])<1150:return []
    H,W=pic.shape[:2]
    h,w=mask.shape
    candidates=[]
    for x,y,v,d,s,strong in points(pic):
        u,vv=round(x*w/W),round(y*h/H)
        if np.mean(mask[vv-5:vv+6,u-5:u+6])<.88:continue
        if abs(x/W-.50)<.022 or (kind=='top' and abs(x/W-.50)<.20):continue
        if kind=='bottom' and y/H<.42:continue
        if (d<58 and not (strong and v>210 and kind=='top')) or s>23 or (not strong and kind!='bottom'):continue
        candidates.append((int(x),int(y),d,s,strong))
    # Require paired points or a very isolated, high contrast highlight.
    kept=[]
    for x,y,d,s,strong in candidates:
        pair=any(other and abs(x+xx-W)<W*.12 and abs(yy-y)<H*.078 and (xx-W/2)*(x-W/2)<0 for xx,yy,_,_,other in candidates)
        if pair or (strong and d>81 and s<10 and abs(x/W-.5)>.20):
            kept.append((x,y))
    if kind=='waist':
        kept=[]
        # Locate near-neutral pearl heads on cream drawcords.
        small=cv.resize(pic,(1667,2500),interpolation=cv.INTER_AREA)
        roi=small[820:2180,530:1140]
        chroma=np.ptp(roi,axis=2).astype('f')
        score=cv.blur(chroma,(19,19))-cv.blur(chroma,(7,7))
        ys,xs=np.where((score>9)&(score==cv.dilate(score,np.ones((21,21),np.uint8))))
        for j,i in zip(ys,xs):
            if min(j,i,610-i,1360-j)<14:continue
            q=roi[j-10:j+11,i-10:i+11].astype('f')
            if q[7:14,7:14].mean()<145 or q[5:16,5:16].max()<221:continue
            if np.mean((q[:,:,0]-q[:,:,2]>19)&(q[:,:,2]>130))<.53:continue
            if chroma[j-2:j+3,i-2:i+3].mean()>18:continue
            kept.append((round((530+i)*W/1667),round((820+j)*H/2500)))
        kept=[max(group,key=lambda p:p[1]) for side in [True,False] if (group:=[p for p in kept if (p[0]<W/2)==side])] 
    if kind in ("top","long"):
        import pearls
        for x,y in pearls.find(pic,mask):
            if all(np.hypot(x-u,y-v)>W*.01 for u,v in kept):kept.append((x,y))
    return kept if len(kept)<=12 else []

def retouch(src,patches,pins):
    # All operations are performed before final resampling. Pin heads are
    # replaced in a small disk only. No texture is borrowed across garments.
    image=src.copy()
    h,w=image.shape[:2]
    k=w/1200
    for l,r,t,b,shift,delta in patches:
        x0,x1,y0,y1=[round(v*k) for v in (l,r,t,b)]
        yy,xx=np.mgrid[y0:y1,x0:x1].astype('f')
        dy=np.interp(xx/k,np.arange(l,r),delta).astype('f')*k
        sx=shift[0]*k+(xx-x0)*int(shift[1]-shift[0])
        patch=cv.remap(src,sx.astype(np.float32),yy+dy,cv.INTER_CUBIC)
        # Match front waistband seam depth at each join.
        if len(patches)==2:
            patch=align_band(src,patch,x0,x1,y0,y1,k)
        zone=image[y0:y1,x0:x1]
        blend=np.clip(np.minimum(np.minimum(xx-x0,x1-xx)/(3*k),(y1-yy)/(8*k)),0,1)[...,None]
        # Keep original folds and stitching below the jaws.
        blend*=np.clip((y1-yy-6*k)/(7*k),0,1)[...,None]
        zone[:]=np.rint(zone*(1-blend)+patch*blend)
    for x,y in pins:
        rad=max(5,round(.0036*w))
        n=rad*3
        patch=image[y-n:y+n+1,x-n:x+n+1]
        if patch.shape[:2]!=(2*n+1,2*n+1):continue
        sy,sx=np.ogrid[-n:n+1,-n:n+1]
        dist=np.hypot(sx,sy)
        # Pick the neighbouring fabric whose rim best matches the original.
        ring=(dist>rad)&(dist<rad*1.38)
        best=np.inf;donor=None
        for angle in np.arange(16)*np.pi/8:
            tx=x+round(2.55*rad*np.cos(angle));ty=y+round(2.55*rad*np.sin(angle))
            test=src[ty-n:ty+n+1,tx-n:tx+n+1]
            if test.shape!=patch.shape:continue
            err=np.abs(test[ring].astype('f')-patch[ring]).mean()
            if err<best:donor=test;best=err
        if donor is not None:
            blend=np.clip((rad*1.16-dist)/(.34*rad),0,1)[...,None]
            patch[:]=np.rint(patch*(1-blend)+donor*blend)
    return image

def framing(a,kind,fit,scale_x,scale_y):
    x,y,w,h=cv.boundingRect(a)
    # Reference canvases are 2000 x 3000. Preserve the aspect ratio and
    # take a common top guide instead of forcing all garments to equal height.
    if kind=='bottom':height,top=2110,399
    elif kind=='long':height,top=2315,402
    else:height,top=1635,600
    scale=min(height/(h*scale_y),1810/(w*scale_x))*fit/.89
    shift=(1500-top-height*.5)
    return scale,shift

def long_neck(col,a):
    """Remove narrow wire segments only where a bright line crosses fabric."""
    x,y,w,h=cv.boundingRect((a>127).astype('uint8'))
    pad=round(h*.115)
    l,r=max(0,x+w//2-pad*2),min(a.shape[1],x+w//2+pad*2)
    z=col[y:y+pad,l:r];m=a[y:y+pad,l:r]
    if min(m.shape)<60:return False
    gray=cv.cvtColor(z,cv.COLOR_RGB2GRAY)
    g=gray.astype('f')
    response=g-cv.blur(g,(3,29))
    # Near-horizontal hanger rails below inner labels; short slanted
    # supports are allowed only inside the upper part of the collar.
    seed=((g>156)&(response>10)&(m>100)).astype('uint8')
    lines=cv.HoughLinesP(seed,1,np.pi/360,threshold=19,minLineLength=23,maxLineGap=5)
    if lines is None:return False
    mask=np.zeros_like(m)
    for x0,y0,x1,y1 in lines.reshape(-1,4):
        dx=x1-x0;dy=y1-y0
        if dx<22:continue
        slope=abs(dy/dx)
        if slope<.075 and dx>w*.113 and min(y0,y1)>.70*pad:
            if np.median(response[np.linspace(y0,y1,100).astype(int),np.linspace(x0,x1,100).astype(int)])<12:continue
            thick=12
        elif .27<slope<.63 and max(y0,y1)<.39*pad and dx>.015*w:
            thick=11
        else:continue
        cv.line(mask,(x0,y0),(x1,y1),255,thick)
    # Preserve dark lettering on a light inner label above the crossbar.
    mask[(np.arange(len(m))[:,None]>.55*pad)&(gray<150)]=0
    if not mask.any():return False
    unknown=(mask>0)|(m<150)
    if not (~unknown).any():return False
    _,idx=cv.distanceTransformWithLabels(unknown.astype('uint8'),cv.DIST_L2,5,labelType=cv.DIST_LABEL_PIXEL)
    temp=z.copy()
    rows,cols=np.argwhere(~unknown)[idx[m<150]-1].T
    temp[m<150]=z[rows,cols]
    fix=cv.inpaint(temp,mask,4,cv.INPAINT_NS)
    z[mask>0]=fix[mask>0]
    return True


def facing(pic,a):
    # Dark inner collar bordered by continuous light binding and lining.
    g=cv.cvtColor(pic,cv.COLOR_RGB2GRAY)
    top=130+(g[130:]<95).argmax(0)
    mid=int(np.median(top[555:645]))
    if not 140<mid<320 or np.mean(g[mid+10:mid+29,540:655]<95)<.95:return
    if np.mean(g[mid+57:mid+76,535:655]>150)<.85:return
    row=g[mid+16]
    l=np.flatnonzero(row[:580]>155)
    r=np.flatnonzero(row[620:]>155)+620
    if not len(l) or not len(r):return
    l,r=l[-1],r[0]
    if not 145<r-l<260 or min(row[l-12:l].mean(),row[r:r+12].mean())<160:return
    # Locate the hanger crossbar by the light-to-shadow transition.
    q=g[mid+78:mid+139,l+6:r-6].astype('f')
    score=np.median(q[:-5]-q[5:],axis=1)
    y=mid+78+int(score.argmax())
    if score.max()<10:return
    xx=np.arange(l-40,r+41)
    center=(l+r)*.5
    u=abs(xx-center)/((r-l)*.5)
    cap=mid-20-5*np.minimum(u,1)**2+np.maximum(u-.84,0)*35
    for j,t in zip(xx,cap):
        if j<l-13 or j>r+5:
            t=max(t,mid-25+max(l-13-j,j-r-5)*.54)
            if top[j]<mid+12:t=max(t,top[j])
        a[:mid+97,j]=np.arange(mid+97)>=t
    return l,r,mid,y

def mend(rgb,guide):
    l,r,mid,y=guide
    src=np.array(rgb)
    h,w=src.shape[:2];k=w/1200
    # Clone the lining immediately below the bar, feather only the join.
    x0,x1=round((l-11)*k),round((r-3)*k)
    t,b=round((y-1.7)*k),round((y+15)*k)
    for x in range(x0,x1):
        frac=(x-x0)/(x1-x0)
        offset=round(((.5-frac)*3-(3 if frac<.366 else 0))*k)
        weight=np.clip(np.arange(b-t)[::-1]/(5*k),0,1)[:,None]
        target=src[t+offset:b+offset,x]
        target[:]=target*(1-weight)+src[b+offset:b+offset+b-t,x]*weight
    mask=np.zeros((h,w),np.uint8)
    for x,sign in [(l,1),(r,-1)]:
        cv.line(mask,(round((x-6*sign)*k),round((mid-15)*k)),(round((x+42*sign)*k),round((mid-36)*k)),255,round(8*k))
    src=cv.inpaint(src,mask,round(4*k),cv.INPAINT_NS)
    return Image.fromarray(src)

def align_band(src,patch,x0,x1,y0,y1,k,limit=None):
    H,W=patch.shape[:2]
    if min(H,W)<24:return patch
    def profile(z):
        g=cv.cvtColor(z,cv.COLOR_RGB2GRAY).astype('f').mean(1)
        return g-cv.GaussianBlur(g[:,None],(1,0),4*k).ravel()
    shifts=[]
    for sl in [slice(0,round(4*k)),slice(W-round(4*k),W)]:
        target=profile(src[y0:y1,x0:x1][:,sl])
        donor=profile(patch[:,sl])
        ids=np.arange(round(H*.21),round(H*.65))
        cost=lambda j:np.mean(np.abs(target[ids]-donor[ids+j]))+.08*abs(j)
        shifts.append(min(range(-round(H*.18),round(H*.18)+1),key=cost))
    y,x=np.indices((H,W),dtype='f')
    if limit is not None:shifts=np.clip(shifts,-limit,limit)
    dy=np.linspace(*shifts,W,dtype='f')[None,:]
    weight=np.clip(np.minimum((y/H-.10)*5,(.79-y/H)*5),0,1)
    return cv.remap(patch,x,y+dy*weight,cv.INTER_CUBIC)
