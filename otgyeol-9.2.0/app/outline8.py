import cv2 as cv,numpy as np
from PIL import Image
import balance8

def detect(im):
    a=np.asarray(im.resize((300,450))).astype('f')
    r,g,b=a.transpose(2,0,1)
    v=np.abs(np.diff(g[135:215],axis=1)).mean(0)
    center=v[139:161]
    if center.max()<max(8,np.median(v[95:135])*2.7):return False
    bar=(g[50:105]<110).mean(1).max()>.55 and np.median(g[113:125,144:156])<190
    light=(np.median(g[155:300,80:220])>175 and np.median((g-b)[155:300,80:220])>4
           and np.median((g-b)[155:300,:20])<2 and (g[385:]<85).sum()>150)
    return bar or light

def refine(im):
    w,h=im.size
    if not 1.39<h/w<1.61:return im,''
    a=np.asarray(im.getchannel('A').resize((600,900)))>127
    widths=a.sum(1)
    dense=np.flatnonzero(widths>240)
    if not len(dense):return im,''
    mid=np.flatnonzero(widths[370:550]>240)
    if len(mid)<130:return im,''
    # Trace back from the chest to the last narrow hanger stem.
    thin=np.flatnonzero(widths[110:320]<45)
    if not len(thin):return im,''
    y=111+int(thin[-1])
    if y>295 or widths[y:y+75].max()<170:return im,''
    stem=widths[y-55:y-4]
    rig=stem.max()>0 and stem.min()<22 and widths[y:y+12].mean()>50
    a[:y if rig else max(0,y-55)]=False
    n,l,stats,_=cv.connectedComponentsWithStats(a.astype('uint8'))
    i=1+stats[1:,4].argmax()
    x,t,bw,bh,area=stats[i]
    if not (.4*600<bw<580 and 350<bh<730 and abs(x+bw/2-300)<48 and t+bh<860):return im,''
    main=l==i
    center=int(round(x+bw/2))
    half=min(center,600-center)
    body=main[t:t+bh,center-half:center+half]
    score=(body&body[:,::-1]).sum()/(body|body[:,::-1]).sum()
    if score<.85:return im,' · 8.0 비대칭 보류'
    alpha=np.array(im.getchannel('A'))
    if rig:
        keep=cv.dilate(main.astype('uint8'),np.ones((9,9),np.uint8))
        alpha[cv.resize(keep,(w,h),interpolation=cv.INTER_NEAREST)==0]=0
        top=round(y*h/900)
        alpha[:top]=0
        alpha[top]=alpha[top]//2
    # Pad the centred garment before the original 4.0 paired contour fit.
    cx=round(center*w/600)
    radius=min(cx,w-cx,round((bw/2+13)*w/600))
    box=(cx-radius,max(0,round((t-12)*h/900)),cx+radius,min(h,round((t+bh+12)*h/900)))
    out=im.copy()
    out.putalpha(Image.fromarray(alpha))
    crop=out.crop(box)
    fixed,strain=balance8.balance(crop)
    out.paste(fixed,box[:2])
    out,count=level(out)
    return out,f' · 밑단 기준점 {count} · 8.0 외곽 {score:.3f} 행거 {int(rig)} 변형 {strain} · 목선 확인'

def level(im):
    from fit710 import field
    from sym692 import sample
    w,h=im.size
    a=np.asarray(im.getchannel('A').resize((600,900)))>127
    rows,cols=np.where(a)
    x,X=cols.min(),cols.max()
    y,Y=rows.min(),rows.max()
    b=899-a[::-1].argmax(0)
    pts=[]
    for u in (.085,.24,.39):
        l,r=[int(x+(X-x)*v) for v in (u,1-u)]
        vals=[b[j-10:j+11] for j in (l,r)]
        if any(np.ptp(v)>.06*(Y-y) for v in vals):return im,0
        left,right=[np.median(v) for v in vals]
        if min(left,right)<Y-.17*(Y-y) or abs(left-right)>.058*(Y-y):return im,0
        for j,z in [(l,left),(r,right)]:
            pts.append((j,z,j,(left+right)*.5))
    if max(abs(p[1]-p[3]) for p in pts)<2:return im,0
    for j in (x,300,X):
        for k in (y,(y+Y)/2,y+.68*(Y-y)):
            pts.append((j,k,j,k))
    delta=field(pts,600)
    if delta is None:return im,0
    start=int((y+.62*(Y-y))*h/900)
    shift=cv.resize(delta[:,:,1],(w,h),interpolation=cv.INTER_CUBIC)[start:]*(h/900)
    shift*=np.clip(np.arange(len(shift))[:,None]/(.12*h),0,1).astype('f')
    if np.abs(shift).max()>.04*h or Y+np.abs(shift).max()*900/h>=895:return im,0
    patch=im.crop((0,start,w,h))
    my=np.arange(len(shift),dtype='f')[:,None]+shift
    mx=np.broadcast_to(np.arange(w,dtype='f'),my.shape).copy()
    im.paste(sample(patch,mx,my),(0,start))
    return im,6

