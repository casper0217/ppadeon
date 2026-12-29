import numpy as np
import cv2 as cv

def equipment(a,fix=False):
    h,w=a.shape[:2]
    issues=[]
    for side in (a,a[:,::-1]):
        alpha=side[:,:,3]
        edge=w-1-(alpha[:,::-1]>10).argmax(1)
        edge[alpha.max(1)<11]=0
        k=max(3,int(.044*w))
        base=cv.morphologyEx(edge.astype('f')[:,None],cv.MORPH_OPEN,np.ones((k,1),'uint8')).ravel()
        for i,j in np.flatnonzero(np.diff(np.r_[False,edge-base>.032*w,False])).reshape(-1,2):
            if i<15 or j>=h-15 or j-i<.007*w or j-i>.04*w:continue
            margin=max(3,round(.009*w))
            if i<=margin or j+margin>=h:continue
            i-=margin
            j+=margin
            left,right=edge[i-1],edge[j]
            if min(left,right)<w*.6 or abs(left-right)>.015*w or edge[i:j].max()-left<.07*w:continue
            line=np.linspace(left,right,j-i+2)[1:-1]
            x0=min(left,right)
            if np.max(abs(edge[i:i+margin//2]-left))>.004*w or np.max(abs(edge[j-margin//2:j]-right))>.004*w:continue
            area=side[i:j,x0:]
            mask=(np.arange(x0,w)>line[:,None]+4)&(area[:,:,3]>10)
            pixels=area[mask]
            if len(pixels)<.0003*w*w or np.mean(pixels[:,3]<200)<.52:continue
            if np.median(np.ptp(pixels[:,:3],axis=1))>32:continue
            issues.append(f'배경 장비 흔적 확인 (y={i})')
            if fix:
                cap=np.clip((line[:,None]-np.arange(x0,w)+.5)*255,0,255)
                area[:,:,3]=np.minimum(area[:,:,3],cap)
    return issues

def inspect(im,kind,pins):
    a=np.asarray(im)
    h,w=a.shape[:2]
    issues=equipment(a)
    l,r=(int(.21*w),int(.79*w)) if kind=='bottom' else (int(.34*w),int(.66*w))
    alpha=a[:h//2,l:r,3]
    edge=(alpha>150).argmax(0)
    edge=edge[edge>0]
    if len(edge)>w*.08:
        y=int(np.median(edge))
        crop=a[max(0,y-int(.045*h)):y+int(.09*h),l:r]
        label='허리선' if kind=='bottom' else '목선'
        # Long flat segment terminating at a steep step in the alpha silhouette.
        if kind!='bottom':
            span=max(24,round(.042*w))
            rise=max(5,round(.010*w))
            for side in (edge,edge[::-1]):
                if len(side)<=span+rise:continue
                windows=np.lib.stride_tricks.sliding_window_view(side[:-rise],span)
                flat=np.ptp(windows,axis=1)<=max(2,.001*w)
                steep=windows[:,-1]-side[span+rise-1:]>w*.010
                if (flat&steep).any():
                    issues.append('목선 수평 절단 의심 · 원본 대조')
                    break
        if np.count_nonzero(abs(np.diff(edge))>.006*w)>=2:issues.append(label+' 단차 확인')
        g=cv.cvtColor(crop,cv.COLOR_RGBA2GRAY)
        for axis in (0,1):
            v=g if axis==0 else g.T
            m=crop[:,:,3] if axis==0 else crop[:,:,3].T
            hard=(abs(np.diff(v.astype('i2'),axis=0))>12)&(m[:-1]>180)&(m[1:]>180)
            run=max(8,int(w*(.048 if axis==0 else .019)))
            if cv.morphologyEx(hard.astype('uint8'),cv.MORPH_OPEN,np.ones((1,run),'uint8')).any():
                issues.append(label+' 직선 합성 경계 의심')
                break
    if pins:
        # Detect small round highlights even where they touch a thin seam.
        g=cv.cvtColor(a,cv.COLOR_RGBA2GRAY)
        s=w/3333
        hot=((cv.subtract(g,cv.GaussianBlur(g,(0,0),max(2,5*s)))>22)&(g>112)&(a[:,:,3]>60)).astype('uint8')
        k=max(3,round(5*s)|1)
        blue=a[:,:,2].copy()
        seam=(cv.subtract(blue,cv.GaussianBlur(blue,(0,0),max(2,5*s)))>30)&(blue>95)&(a[:,:,3]>180)
        for x,y,b,c,n in cv.connectedComponentsWithStats(seam.astype('uint8'))[2][1:]:
            if not (5*s<=min(b,c)<=max(b,c)<=13*s and n>.55*b*c and .42*h<y<.92*h):continue
            pad=max(4,round(13*s))
            region=a[y-pad:y+c+pad,x-pad:x+b+pad]
            if not region.size or region[:,:,3].min()<195:continue
            if np.median(region[:,:,2])<65 and region[:,:,2].std()>16:
                issues.append(f'봉제선 주변 핀 후보 ({x+b//2}, {y+c//2})')
                if len(issues)>=5:break
        hot=cv.morphologyEx(hot,cv.MORPH_OPEN,cv.getStructuringElement(cv.MORPH_ELLIPSE,(k,k)))
        for x,y,b,c,n in cv.connectedComponentsWithStats(hot)[2][1:]:
            if 5*s<=min(b,c)<=max(b,c)<=18*s and n>.48*b*c and abs(b-c)<5*s and .19*h<y<.94*h and (a[y+c//2,x+b//2,3]<195 or y>.42*h):
                issues.append(f'핀 후보 확인 ({x+b//2}, {y+c//2})')
                if len(issues)>=8:break
    return issues

