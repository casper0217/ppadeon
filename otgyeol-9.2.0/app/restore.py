from PIL import Image
import cv2 as cv,numpy as np
def neck(im):
    w,h=im.size
    a=np.asarray(im.getchannel('A'))
    mask=a>145
    if not mask.any():return
    x,y,r,b=im.getchannel('A').point(lambda v:255 if v>145 else 0).getbbox()
    W,H=r-x,b-y
    if H<400 or W<320:return
    # Track the opening from the two collar tips down to their junction.
    lines=[]
    mid=(x+r)//2
    for j in range(y,y+int(.39*H)):
        row=mask[j,x:r].astype('uint8')
        ends=np.where(np.diff(np.r_[0,row,0])!=0)[0].reshape(-1,2)+x
        runs=[(l,u) for l,u in ends if u-l>W*.009]
        gaps=[(u,l) for (_,u),(l,_) in zip(runs,runs[1:]) if u-W*.025<mid<l+W*.025 and .005*W<l-u<.42*W]
        if not gaps:
            if lines and j-lines[-1][0]>6:break
            continue
        l,u=min(gaps,key=lambda q:abs(sum(q)/2-mid))
        if not lines and (j-y>.065*H or u-l<.07*W):continue
        if lines and abs((l+u)/2-mid)>.05*W:break
        mid=(l+u)//2
        lines.append((j,l,u))
    if len(lines)<.028*H or lines[-1][0]>y+.38*H:return
    first,L,R=lines[0]
    if lines[-1][2]-lines[-1][1]>.095*W:return
    # Find a uniform real fabric swatch away from seams, prints and fasteners.
    size=max(38,int(W*.08))
    patches=[]
    for fy in (.24,.32,.42,.54,.65):
        for fx in (.24,.31,.61,.69):
            i,j=int(x+fx*W),int(y+fy*H)
            if a[j:j+size,i:i+size].min()<248:continue
            p=np.array(im.crop((i,j,i+size,j+size)))[:,:,:3]
            g=cv.cvtColor(p,cv.COLOR_RGB2GRAY)
            cost=g.std()+np.percentile(abs(cv.Laplacian(g,cv.CV_32F)),98)*.32
            patches.append((cost,p))
    if not patches:return
    cost,p=min(patches,key=lambda q:q[0])
    if cost>48:return
    low=min(l for _,l,_ in lines)-10
    high=max(u for _,_,u in lines)+10
    j0=max(0,first-int(.05*H));j1=lines[-1][0]+10
    yy,xx=np.mgrid[j0:j1,low:high]
    js,ls,rs=np.array(lines).T
    left=np.interp(yy,js,ls);right=np.interp(yy,js,rs)
    def tip(i):
        region=mask[y:first+1,max(0,i-18):i+18]
        nz=np.where(region.any(1))[0]
        return y+nz[0] if len(nz) else first
    t=np.clip((xx-L)/(R-L),0,1)
    edge=tip(L)*(1-t)+tip(R)*t-4*t*(1-t)*min((R-L)*.11,.016*H)
    fill=((xx>left-6)&(xx<right+6)&(yy>=edge)&(yy<=js[-1]+3))
    dist=np.minimum(xx-left,right-xx)
    shade=.83-.26*np.exp(-np.maximum(dist,0)/(.032*W))-.14*np.clip((yy-first)/(j1-first),0,1)
    shade-=.12*np.exp(-((yy-edge-.009*H)/max(1,H*.0012))**2)
    # Mirror tile and blend the sampled weave with a low-frequency lining gradient.
    base=np.median(p,axis=(0,1))
    grain=p.astype("f")-cv.GaussianBlur(p.astype("f"),(0,0),2.1)
    limit=max(2,min(12,np.std(grain)*2.5))
    p=base+np.clip(grain,-limit,limit)
    # Bend weave along collar curvature, with deterministic low-frequency displacement.
    dx=np.rint(.025*size*np.sin(yy/(.28*size))).astype(int)
    dy=np.rint(.45*(edge-first)+.03*size*np.sin(xx/(.36*size))).astype(int)
    tile=np.concatenate([p,p[:,::-1]],1)
    tile=np.concatenate([tile,tile[::-1]],0)
    fabric=tile[(yy-j0+dy)%(size*2),(xx-low+dx)%(size*2)].astype('f')
    fabric=np.uint8(np.clip(fabric*shade[:,:,None],0,255))
    box=(low,j0,high,j1)
    front=np.array(im.crop(box))
    backing=cv.GaussianBlur(fill.astype('uint8')*255,(5,5),.85)
    inside=fill&(front[:,:,3]<210)
    if inside.sum()<.001*W*H:return
    front[:,:,3][inside]=np.where(front[:,:,3][inside]<135,0,front[:,:,3][inside])
    layer=Image.fromarray(fabric);layer.putalpha(Image.fromarray(backing))
    layer.alpha_composite(Image.fromarray(front))
    out=im.copy();out.paste(layer,box[:2])
    return out,box,'목 안쪽 원단 합성'


def mirror(im):
    w,h=im.size
    alpha=np.array(im.getchannel('A'))
    small=cv.resize(alpha,(500,750))
    _,lab,st,_=cv.connectedComponentsWithStats((small>128).astype('uint8'))
    if len(st)<2:return
    k=1+st[1:,4].argmax()
    x,y,b,t=map(int,st[k,:4])
    if b<140 or t<190:return
    solid=lab[y:y+t,x:x+b]==k
    if (solid&solid[:,::-1]).sum()/(solid|solid[:,::-1]).sum()<.85:return
    edges=np.array([solid.argmax(1),solid[:,::-1].argmax(1)],dtype=float)
    # Repair local indentations only if the opposite contour agrees above and below.
    for side in (0,1):
        edge,other=edges[side],edges[1-side]
        delta=edge-other
        smooth=cv.morphologyEx(edge[:,None],cv.MORPH_OPEN,np.ones((max(11,int(t*.14)),1),np.uint8)).ravel()
        gap=((edge-smooth>.018*b)&(delta>.018*b)).astype('uint8')
        for _,j,_,d,_ in cv.connectedComponentsWithStats(gap[:,None])[2][1:]:
            if j<t*.13 or j+d>t*.84 or d<4 or d>t*.125:continue
            a,z=j-5,j+d+5
            if max(abs(delta[a]),abs(delta[z]))>.022*b:continue
            if edge[a:z].max()>.23*b or np.ptp(other[a:z])>.055*b:continue
            l=int((x+max(0,other[a:z].min()-4))*w/500)
            r=int((x+edge[a:z].max()+7)*w/500)
            center=round((2*x+b)*w/500)
            target=(l,r) if not side else (center-r,center-l)
            box=(target[0],int((a+y)*h/750),target[1],int((z+y)*h/750))
            dst=np.array(im.crop(box))
            src=np.array(im.crop((center-box[2],box[1],center-box[0],box[3])))[:,::-1]
            common=(dst[:,:,3]>245)&(src[:,:,3]>245)
            if common.sum()<50:continue
            diff=np.median(dst[:,:,:3][common].astype(float)-src[:,:,:3][common],0)
            if abs(diff).max()>28:continue
            valid=src[:,:,3]>220
            if not valid.any() or src[:,:,:3][valid].std(0).max()>23:continue
            u=np.linspace(a,z,len(src))[:,None]
            zone=(u>=j-1)&(u<=j+d+1)
            src=src.copy()
            src[:,:,3]=src[:,:,3]*zone
            src[:,:,:3]=np.clip(src[:,:,:3]+diff,0,255)
            layer=Image.fromarray(src)
            layer.alpha_composite(Image.fromarray(dst))
            out=im.copy();out.paste(layer,box[:2])
            return out,box,'반대쪽 원단 반전 복원'
def save(root,src,im,result):
    out,box,name=result
    folder=root/'복원비교'/src.parent.parent.name/src.stem
    folder.mkdir(parents=True,exist_ok=True)
    x,y,r,b=map(int,box)
    pad=max(45,int(max(r-x,b-y)*.32))
    area=(max(0,x-pad),max(0,y-pad),min(im.width,r+pad),min(im.height,b+pad))
    for title,obj in [('01_before',im),('02_after',out)]:
        a=obj.crop(area)
        bg=Image.new('RGB',a.size,'white')
        bg.paste(a,mask=a.getchannel('A'))
        bg.save(folder/(title+'.jpg'),quality=98,subsampling=0)
    im.save(folder/'before.png',compress_level=1)
    out.save(folder/'after.png',compress_level=1)
    (folder/'비교.html').write_text('<meta charset=utf-8><style>body{font:16px Malgun Gothic;margin:4%;background:#eee}main{display:flex;gap:2%}section{width:49%}img{width:100%;margin-top:16px}</style><h2>'+name+'</h2><main><section><a href="before.png">복원 전 PNG</a><img src="01_before.jpg"></section><section><a href="after.png">복원 후 PNG</a><img src="02_after.jpg"></section></main>',encoding='utf8')
    return out,name
