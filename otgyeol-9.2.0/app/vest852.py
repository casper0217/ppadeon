"""Review and conservative repairs for photographed sleeveless garments."""
import cv2 as cv
import numpy as np
from PIL import Image

def spans(line):
    return np.flatnonzero(np.diff(np.r_[False,line,False])).reshape(-1,2)

def neck(zone,fix):
    # Work in a narrow strip. Anchor estimates at the visible contour.
    h,w=zone.shape[:2]
    s=w/4000
    L=int(w*.30);R=w-L
    roi=zone[:,L:R]
    g=cv.cvtColor(roi,cv.COLOR_RGBA2GRAY)
    alpha=roi[:,:,3]
    x=np.arange(g.shape[1]);y=np.arange(h)[:,None]
    old=(alpha>150).argmax(0)
    if old.min()<1 or old.max()+100*s>=h:return []
    mid=np.median(g[old+round(75*s),x])
    grey=(np.ptp(roi[:,:,:3],2)<24)&(g>=max(108,min(125,mid+24)))&(g<=186)&(alpha>125)
    metal=grey&(y>=old+2*s)&(y<old+60*s)
    flags=(metal.sum(0)>6*s).astype('uint8')
    flags=cv.morphologyEx(flags[None],cv.MORPH_CLOSE,np.ones((1,max(3,round(13*s))),'uint8'))[0]
    bars=[(int(a),int(b)) for a,b in spans(flags>0) if b-a>18*s and a>40*s and b<len(x)-40*s]
    if not bars and mid>=121:return []
    line=old.astype('f')
    hints=[]
    if mid>191:
        # Validate a light background gap below a long metallic bar.
        if sum(b-a for a,b in bars)<370*s:return []
        lo,hi=bars[0][0],bars[-1][1]
        if not lo<.5*len(x)<hi or hi-lo>1310*s:return []
        end=np.max(np.where(metal,y,0),axis=0)
        gap=(y>=end)&(y<old+235*s)&(g>=228)&(alpha>120)
        gap&=(y<old+170*s)|(g>230)
        hints=[(int((lo+hi)//2+L),int(np.median(old[lo:hi])))]
        if not fix:return hints
        # Recover the curved seam at the transition from backdrop to textile.
        blur=cv.GaussianBlur(g,(0,0),max(1,2*s))
        grad=cv.subtract(np.roll(blur,round(5*s),0),np.roll(blur,-round(5*s),0))
        OK=(y>old+8*s)&(y<old+240*s)&(y>end+3*s)&(blur>210)&(blur<238)&(alpha>145)
        score=np.where(OK & (np.roll(blur,round(6*s),0)>227),grad,0)
        boundary=(score>6).argmax(0)
        pts=(score.max(0)>6)&(gap.sum(0)>8*s)&(x>lo)&(x<hi)&(end>0)
        if pts.sum()<100*s:return hints
        for _ in range(3):
            if pts.sum()<65*s or np.ptp(x[pts])<.39*(hi-lo):return hints
            fit=np.polyfit((x[pts]-(lo+hi)/2)/(hi-lo),boundary[pts],2)
            curve=np.polyval(fit,(x-(lo+hi)/2)/(hi-lo))
            pts&=abs(curve-boundary)<13*s
        if not -750*s<fit[0]<-15*s or curve[lo:hi].max()>365*s:return hints
        if fit[0]>-75*s:
            curve=np.maximum(end+4*s,curve+(.034*(hi-lo))*(.08-4*((x-(lo+hi)/2)/(hi-lo))**2))
        pos=(x>=lo-3*s)&(x<=hi+3*s)
        line[pos]=np.maximum(curve[pos]+3*s,end[pos]+3*s)
        line[pos]=np.minimum(line[pos],old[pos]+238*s)
        pad=round(62*s)
        for a,b in ((lo-pad,lo+pad),(hi-pad,hi+pad)):
            if a>0 and b<len(line):
                line[a:b]=np.maximum(end[a:b]+2*s,np.linspace(line[a],line[b],b-a))
    elif mid<121:
        core=(g>113)&(np.ptp(roi[:,:,:3],2)<25)&(alpha>180)&(y<old+52*s)&(y>=old+3*s)
        if mid>96:
            core=(g>97)&(np.ptp(roi[:,:,:3],2)<26)&(alpha>120)&(y<old+48*s)&(y>=old+1*s)
        ker=np.ones((max(3,round((4 if mid>96 else 6)*s)),)*2,'uint8')
        comps=cv.connectedComponentsWithStats(cv.morphologyEx(core.astype('uint8'),cv.MORPH_OPEN,ker))[2]
        for lo,t,bw,bh,n in comps.tolist()[1:]:
            if not (19*s<bw<225*s and 6*s<bh<60*s and n>120*s*s and bw>bh*1.55):continue
            hi=lo+bw
            if lo<60*s or hi>len(x)-60*s or abs((lo+hi)*.5-len(x)*.5)<230*s:continue
            hints.append((int((lo+hi)//2+L),int(t+bh//2)))
            if not fix:continue
            lo=max(1,lo-round(65*s));hi=min(len(x)-1,hi+round(65*s))
            ix=x[lo:hi]
            # A metallic line crossing the neck has an exposed end facing the center.
            fill=np.interp(ix,[lo-1,hi],[old[lo-1],old[hi]])
            # Use a smooth continuous estimate and reject unstable anchor points.
            if abs(old[lo-1]-old[hi])>155*s:continue
            start=ix[0];stop=ix[-1]
            u=(ix-start)/max(1,stop-start)
            # A low arch under the wire avoids sharp bites into the ribbing.
            arc=fill+min(26*s,.21*abs(old[lo-1]-old[hi]))*4*u*(1-u)
            if mid<65:
                depth=86 if bw>92*s else 50
                bright=(g[:,ix]>77)&(alpha[:,ix]>80)&(y<old[ix]+depth*s)
                bright=cv.morphologyEx(bright.astype('uint8'),cv.MORPH_OPEN,np.ones((max(2,round(4*s)),)*2,'uint8'))>0
                last=np.max(np.where(bright,y,0),axis=0)
                rail_floor=cv.dilate(last.astype('f')[None],np.ones((1,round(12*s)|1),'uint8'))
                arc=np.maximum(arc,cv.GaussianBlur(rail_floor,(0,1),4*s)[0]+6*s)
            if lo<len(x)/2:arc=np.maximum.accumulate(arc)
            else:arc=np.maximum.accumulate(arc[::-1])[::-1]
            line[ix]=arc
    if fix and hints:
        def soften(v,sigma):
            return cv.GaussianBlur(v.astype('f')[None],(0,1),max(1,sigma*s))[0]
        line=np.maximum(old,line)
        new=np.maximum(old,soften(line,6))
        new[soften((line>old).astype('f'),6)<.015]=old[soften((line>old).astype('f'),6)<.015]
        if mid>191:
            # Keep the transition into both shoulder straps smooth.
            valid=(x>lo-80*s)&(x<hi+80*s)
            new[valid]=np.maximum(new,soften(new,12))[valid]
        if np.sum(new-old)<.014*w*w and np.max(new-old)<265*s:
            cap=np.clip((y-new+1)*175,0,255)
            pos=new>old+.6
            alpha[:,pos]=np.minimum(alpha[:,pos],cap[:,pos])
    return hints

def pins(band,fix):
    h,w=band.shape[:2];s=w/4000
    hits=[]
    for l,r in [(0,int(w*.34)),(int(w*.66),w)]:
        side=band[:,l:r]
        g=cv.cvtColor(side,cv.COLOR_RGBA2GRAY)
        v=cv.subtract(g,cv.GaussianBlur(g,(0,0),max(2,10*s)))
        blobs=cv.connectedComponentsWithStats(((g>135)&(v>24)).astype('uint8'))[2][1:]
        for x,y,dx,dy,n in blobs:
            if not 14*s<=min(dx,dy)<=max(dx,dy)<=30*s or abs(dx-dy)>4*s or n<.61*dx*dy:continue
            X,Y=int(x+dx//2+l),int(y+dy//2)
            rad=int(np.ceil(max(dx,dy)*.74))
            pad=rad*2
            if min(X,w-X,Y,h-Y)<=pad:continue
            roi=band[Y-pad:Y+pad+1,X-pad:X+pad+1]
            dist=np.hypot(*np.mgrid[-pad:pad+1,-pad:pad+1])
            ring=roi[(dist>rad)&(dist<pad)]
            core=roi[dist<.47*rad]
            if ring[:,3].min()<180 or core[:,3].mean()<45:continue
            if core[:,:3].mean()-ring[:,:3].mean()<44 or np.ptp(core[:,:3].mean(0))>40:continue
            hits.append((X,Y,rad))
    # Only remove a matched pair near opposite armholes. Isolated studs remain for review.
    if fix and len(hits)==2:
        (a,b,c),(e,f,g)=hits
        if a<w*.29 and e>w*.71 and abs(b-f)<.043*w and abs(c-g)<4*s:
            for X,Y,rad in hits:
                pad=2*rad
                roi=band[Y-pad:Y+pad+1,X-pad:X+pad+1]
                dist=np.hypot(*np.mgrid[-pad:pad+1,-pad:pad+1])
                ring=roi[dist>rad]
                if ring[:,:3].std(0).mean()>25:continue
                candidates=[]
                for x,y in [(X+3*rad,Y),(X-3*rad,Y),(X,Y-3*rad),(X,Y+3*rad)]:
                    donor=band[y-pad:y+pad+1,x-pad:x+pad+1]
                    if donor.shape!=roi.shape or donor[:,:,3].min()<210:continue
                    diff=np.abs(donor[dist>rad,:3].astype(float)-ring[:,:3]).mean()
                    if diff<25:candidates.append((diff,donor))
                if not candidates:continue
                sample=min(candidates,key=lambda c:c[0])[1]
                mix=np.clip((rad*1.18-dist)/(.32*rad),0,1)[:,:,None]
                roi[:]=np.rint(roi*(1-mix)+sample*mix)
    return hits

def inspect(im,repair=False,remove_pins=False):
    box=im.getchannel('A').getbbox()
    if not box:return im,[]
    l,t,r,b=box
    w,h=im.size
    if w<1200 or r-l<.44*w or b-t<.45*h or t<.02*w:return im,[]
    warnings=[]
    result=im.copy() if repair else im
    top=max(0,t-round(w/80))
    neckbox=(0,top,w,min(h,top+round(.1925*w)))
    zone=np.array(im.crop(neckbox))
    if neck(zone,repair):
        if repair:
            result.paste(Image.fromarray(zone),neckbox)
            warnings.append('목선 옷걸이 의심부 재확인')
        for x,y in neck(zone,False):warnings.append(f'목선 옷걸이 의심 ({x}, {y+top})')
    start=round(t+.21*(b-t))
    sidebox=(0,start,w,round(t+.54*(b-t)))
    band=np.array(im.crop(sidebox))
    hits=pins(band,repair and remove_pins)
    if repair and remove_pins and hits:
        result.paste(Image.fromarray(band),sidebox)
        previous=hits
        hits=pins(band,False)
        if not hits and not np.array_equal(band,np.asarray(im.crop(sidebox))):
            warnings.extend(f'암홀 핀 복원부 ({x}, {y+start})' for x,y,_ in previous)
    warnings.extend(f'암홀 핀 의심 ({x}, {y+start})' for x,y,_ in hits)
    return result,warnings
