"""Read-only garment checks. Coordinates always refer to the saved cutout."""
import re
import cv2 as cv
import numpy as np
from PIL import Image, ImageOps

def lining(src):
    with Image.open(src) as raw:
        pic=ImageOps.exif_transpose(raw).convert('RGB')
        pic.thumbnail((1000,1800))
        h,w=pic.height,pic.width
        stripe=np.asarray(pic)[:h//2,45*w//100:55*w//100]
    colors=np.median(stripe,axis=1)
    g=colors.mean(1)
    # Skip rack and wire. Require a sustained dark body below the band.
    for v in np.flatnonzero(g<135):
        if v<max(40,h*.07) or v+45>=len(g) or np.mean(g[v:v+45]<140)<.95:
            continue
        bg=np.median(colors[v-37:v-26],axis=0)
        band=colors[v-15:v-2]
        warm=band[:,0]-band[:,2]-(bg[0]-bg[2])
        return bool(bg.mean()>190 and np.sum((warm>7)&(band.mean(1)>155)&(band.mean(1)<bg.mean()-8))>=8)
    return False

def wire(g,m,c,y,h):
    t=y+int(.036*h)
    roi=np.s_[t:y+int(.16*h),c-115:c+115]
    q=g[roi].astype('int16')
    contrast=np.minimum(q[5:-5]-q[:-10],q[5:-5]-q[10:])
    ridge=(contrast>7)&(q[5:-5]>170)&cv.erode(m[roi],np.ones((13,13),np.uint8))[5:-5].astype(bool)
    lines=cv.HoughLinesP(np.uint8(ridge)*255,1,np.pi/360,45,minLineLength=66,maxLineGap=8)
    if lines is not None:
        for a,b,u,v in lines.reshape(-1,4):
            if abs(v-b)<.22*abs(u-a) and min(a,u)<135 and max(a,u)>95:
                return c-115+(a+u)//2,t+5+(b+v)//2

def scan(im,src,item):
    role=item['row'][2]
    if role not in ('정면','후면') or im.width<300 or not .7<im.height/im.width<2.6:
        return {}
    height=round(im.height*1000/im.width)
    p=np.asarray(im.resize((1000,height)).convert('RGBA'))
    m=np.uint8(p[:,:,3]>140)
    x,y,w,h=cv.boundingRect(m)
    if w<320 or h<360:return {}
    g=cv.cvtColor(p,cv.COLOR_RGBA2GRAY)
    c=x+w//2
    heads=m.argmax(0)
    kind=(item.get('garment') or {}).get('kind')
    front=role=='정면'
    result={'findings':[],'advice':[]}
    def mark(msg,u,v,soft=False):
        result['advice' if soft else 'findings'].append(
            f'부분 검수 · {msg} ({round(float(u)*im.width/1000)}, {round(float(v)*im.height/height)})')
    if kind=='bottom':
        waist=np.flatnonzero((heads>=y)&(heads<=y+.035*h)&(m.max(0)>0))
        if waist.size>.28*w:
            mid=int(np.median(waist))
            baseline=np.median(heads[waist[len(waist)//4:3*len(waist)//4]])
            for side,sign in [('오른쪽',1),('왼쪽',-1)]:
                a=waist[(waist-mid)*sign>.3*waist.size]
                if len(a)<10:continue
                u=a[np.argmin(heads[a])]
                if np.sum(heads[a]<baseline-.004*h)>=10 and baseline-heads[u]>.006*h:
                    mark(side+' 허리 끝이 중앙보다 솟음 · 밴딩 확인',u,heads[u])
            # Only an internal gap continuing down between two opaque legs.
            for v in range(y+int(.42*h),y+int(.86*h)):
                gap=np.flatnonzero(m[v,mid-60:mid+60]==0)+mid-60
                if not len(gap) or gap[-1]-gap[0]>50:continue
                u=int(np.mean(gap))
                if np.all(m[v:v+24,[mid-75,mid+75]]) and np.all(np.any(m[v:v+24,mid-60:mid+60]==0,axis=1)):
                    if abs(u-mid)>.021*w:mark('다리 사이 시작점이 허리 중심보다 '+('왼쪽' if u<mid else '오른쪽')+'으로 치우침',u,v)
                    break
    if kind in ('long','top') and not front:
        cols=np.arange(c-45,c+45)
        top=heads[cols]
        if top.max()<y+.13*h and np.all(m[top+5,cols]) and np.median(g[top+5,cols])<130 and lining(src):
            mark('원본의 밝은 뒷목 띠가 결과에서 보이지 않음 · 안감 잘림 확인',c,np.median(top))
    if kind=='long' and front:
        spot=wire(g,m,c,y,h)
        if spot:mark('목 안쪽에 얇고 밝은 직선 · 옷걸이 잔존 확인',*spot)
        # Trace the light placket independently of the sleeves.
        axis=[]
        for v in range(y+int(.56*h),y+int(.91*h),6):
            band=g[v,c-90:c+90]
            z=np.flatnonzero((band>155)&(m[v,c-90:c+90]>0))
            if 10<len(z)<85 and z[-1]-z[0]<90:axis.append((v,np.mean(z)+c-90))
        if len(axis)>.04*h:
            u=np.median([a[1] for a in axis])
            if abs(u-c)>.02*w:mark('아래 여밈선이 몸판 중심보다 '+('왼쪽' if u<c else '오른쪽')+'으로 치우침',u,axis[-1][0],True)
    if kind=='top' and front:
        # Compare paired shoulders outside the collar, excluding collar tips.
        offsets=np.arange(int(.16*w),int(.235*w))
        diff=heads[c-offsets]-heads[c+offsets]
        for sign,side in [(1,'오른쪽'),(-1,'왼쪽')]:
            delta=sign*diff
            if np.median(delta[:len(delta)//2])>.0045*h and np.median(delta[-len(delta)//3:])<-.002*h and np.max(delta)<.035*h:
                u=c+sign*offsets[np.argmax(delta)]
                mark(side+' 어깨선이 반대편보다 솟음 · 봉제선 확인',u,heads[u],True)
        # Measure body edge only where a sleeve gap separates it from cuff.
        for sign,side in [(1,'오른쪽'),(-1,'왼쪽')]:
            edge=[]
            for v in range(y+int(.70*h),y+int(.94*h)):
                row=m[v,c::sign]
                gap=np.flatnonzero(row==0)
                if gap.size and .20*w<gap[0]<.39*w and row[gap[0]:].sum()>35:edge.append((v,gap[0]))
            if len(edge)>.115*h:
                vs,ds=np.array(edge).T
                if np.percentile(ds,90)-np.median(ds[:9])>.011*w and np.corrcoef(vs,ds)[0,1]>.87:
                    mark(side+' 몸판 하단이 바깥으로 휨 · A라인 여부 확인',c+sign*ds[np.argmax(ds)],vs[np.argmax(ds)],True)
        box=(item.get('zipper_edit') or {}).get('box')
        if box or item.get('collar_retry'):
            t=y+int(.115*h)
            roi=g[t:y+int(.21*h),c-55:c+55]
            mask=np.uint8(roi>(max(183,np.median(roi)+50) if box else max(216,np.median(roi)+25)))
            n,_,stats,centers=cv.connectedComponentsWithStats(cv.dilate(mask,np.ones((3,3),np.uint8)))
            for (_,_,bw,bh,area),(u,v) in zip(stats[1:],centers[1:]):
                u+=c-55
                if box and bh>=15 and bw<=20 and area>65 and abs(u-(box[0]+box[2])*500/im.width)<9 and abs(u-c)>.019*w:
                    mark('지퍼 축과 양 소매 포함 외곽 중심 차이 · 목 여밈 확인',u,t+v,True)
                    break
                if not box and 4<=bw<=16 and 4<=bh<=16 and area>=15 and abs(u-c)>.018*w:
                    mark('카라 사이 첫 단추 후보가 중심에서 벗어남 · 깃 끝과 대조',u,t+v,True)
                    break
    return result

def reconcile(item,path):
    check=item.get('inspection8',{})
    issues=item['issues']
    if path and any(s.startswith('핀 후보') for s in issues):
        with Image.open(path) as im:
            pins(issues,check,im)
    issues.extend(s for s in check.get('findings',[]) if s not in issues)

def pins(issues,check,im):
    for j,msg in enumerate(issues):
        match=re.fullmatch(r'핀 후보(?: 확인)? \((\d+),\s*(\d+)\)',msg)
        if not match:continue
        x,y=map(int,match.groups())
        r=max(8,round(im.width*.006))
        patch=np.asarray(im.crop((x-r,y-r,x+r+1,y+r+1)).convert('RGBA'))
        if patch[:,:,3].min()<180:continue
        gray=cv.cvtColor(patch,cv.COLOR_RGBA2GRAY)
        # Seams, pile and specular quilting also make tiny white dots.
        ring=gray[np.hypot(*np.ogrid[-r:r+1,-r:r+1])>.65*r]
        if np.std(ring)>10 or np.median(ring)>70:continue
        mask=np.uint8(gray>max(145,np.median(gray)+70))
        _,_,stats,centers=cv.connectedComponentsWithStats(mask)
        for (_,_,w,h,area),(u,v) in zip(stats[1:],centers[1:]):
            if .72<w/h<1.4 and .12*r*r<area<.85*r*r and np.hypot(u-r,v-r)<.45*r:
                issues[j]=f'부분 검수 · 저장본에 둥근 밝은 점 잔존 · 옷핀 확인 ({x}, {y})'
                check.setdefault('findings',[]).append(issues[j])
                break
