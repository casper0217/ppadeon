import numpy as np,cv2 as cv
from PIL import Image,ImageDraw,ImageOps

def scan(im):
    w,h=im.size
    if w<700:return []
    a=np.asarray(im.getchannel('A')) if 'A' in im.getbands() else np.where(np.asarray(im.convert('L'))>244,0,255).astype('uint8')
    g=np.asarray(im.convert('L'))
    found=[]
    for side in (0,1):
        m=a[:,::-1] if side else a
        e=(m>130).argmax(1).astype('f')
        d=e-cv.morphologyEx(e[:,None],cv.MORPH_OPEN,np.ones((max(13,int(.009*h)),1),np.uint8)).ravel()
        for rows in np.split(np.where(d>.003*w)[0],np.where(np.diff(np.where(d>.003*w)[0])>1)[0]+1):
            if not len(rows):continue
            i,j=int(rows[0]),int(rows[-1])
            if not (.15*h<i<.86*h and 2<=len(rows)<.006*h and .005*w<max(d[rows])<.03*w):continue
            k=max(4,int(.002*h))
            l,r=int(e[i-k]),int(e[j+k])
            if not (0<l<.35*w and abs(l-r)<.006*w):continue
            x=(l+r)//2
            found.append(('외곽 파임',w-1-x if side else x,(i+j)//2,int(max(d[rows])),side,i-k,j+k,l,r))
    bright=((g>135)&(a>160)).astype('uint8')
    for x,y,b,d,n in cv.connectedComponentsWithStats(bright)[2][1:]:
        if not (.0019*w<=b<=.0056*w and abs(b-d)<=max(2,.001*w) and .53*b*d<n<=.96*b*d):continue
        r=int(max(b,d));u=int(x+b//2);v=int(y+d//2)
        if min(u,v,w-u,h-v)<4*r:continue
        box=np.s_[v-3*r:v+3*r,u-3*r:u+3*r]
        patch=g[box]
        if a[box].min()<200 or np.percentile(patch,94)>112 or patch.max()<170:continue
        found.append(('핀 후보',u,v,r))
    return found

def paired(z,items,w,h):
    for q in items:
        if q==z or q[0]!=z[0]:continue
        if z[0]=='외곽 파임':
            if q[4]!=z[4] and abs(z[2]-q[2])<.045*h and abs(z[3]-q[3])<.008*w:return True
        elif .075*w<abs(z[1]-q[1])<.8*w and abs(z[1]+q[1]-w)<.16*w and abs(z[2]-q[2])<.012*h and abs(z[3]-q[3])<=3:return True
    return False

def edit(im,items):
    w,h=im.size
    out=im.copy()
    for z in items:
        if not paired(z,items,w,h):continue
        name,x,y,r=z[:4]
        if name=='핀 후보':
            import detect6
            if detect6.score(im,x,y,r)<.85:continue
            box=(x-4*r,y-4*r,x+4*r,y+4*r)
            p=np.array(im.crop(box));m=np.zeros(p.shape[:2],np.uint8)
            cv.circle(m,(4*r,4*r),r,255,-1)
            if p[m==0,:3].std(0).max()>21:continue
            p[:,:,:3]=cv.inpaint(p[:,:,:3],m,4,cv.INPAINT_NS)
        else:
            side,i,j,l,u=z[4:]
            left=min(l,u)-6;right=max(l,u)+r+28
            if left<0 or right>=w:continue
            box=(w-right if side else left,i,w-left if side else right,j+1)
            p=np.array(im.crop(box))
            if side:p=p[:,::-1].copy()
            dist=np.arange(right-left)[None,:]+left-np.linspace(l,u,j-i+1)[:,None]
            if np.max(p[[0,-1],max(l,u)-left+5:,:3])>130:continue
            alpha=np.clip((dist+1.6)*64,0,255).astype('uint8')
            for row in range(1,j-i):
                shift=round((u-l)*row/(j-i))
                upper=p[0,np.clip(np.arange(right-left)-shift,0,right-left-1),:3]
                lower=p[-1,np.clip(np.arange(right-left)-shift+u-l,0,right-left-1),:3]
                use=(dist[row]>=-2)&(dist[row]<r+21)
                p[row,use,:3]=(upper*(1-row/(j-i))+lower*(row/(j-i)))[use]
                p[row,use,3]=alpha[row,use]
            if side:p=p[:,::-1]
        out.paste(Image.fromarray(p),box[:2])
    return out

def repair(root,src,im):
    before=scan(im)
    if not before:return im,''
    if not any(paired(z,before,*im.size) for z in before):return im,''
    import control6
    result=edit(im,[z for z in before if z[0]=='외곽 파임'])
    proposal=edit(result,[z for z in before if z[0]=='핀 후보'])
    control6.propose(root,src,result,proposal,'핀')
    after=scan(result)
    if len(after)>=len(before):return im,' · 재검사 보류'
    folder=root/'재검수'/src.parent.parent.name/src.stem
    folder.mkdir(parents=True,exist_ok=True)
    with Image.open(src) as f:raw=__import__('landscape912').upright(f).convert('RGB')
    for n,z in enumerate(before[:16]):
        name,x,y,r=z[:4];d=max(55,2*r)
        sheet=Image.new('RGB',(6*d,2*d),'white')
        for j,obj in enumerate((raw,im,result)):
            a=obj.crop((x-d,y-d,x+d,y+d))
            sheet.paste(a,(2*d*j,0),a.getchannel('A') if j else None)
        sheet.resize((750,250)).save(folder/f'{n}_{name}_{x}_{y}.jpg',quality=96)
    return result,f' · 재검수 후보 {len(before)}→{len(after)}곳 · 복원부 확인'
