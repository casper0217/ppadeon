import cv2 as cv,numpy as np
from PIL import Image,ImageDraw
import restore

def wires(im):
    w,h=im.size
    bbox=im.getchannel('A').point(lambda x:255 if x>150 else 0).getbbox()
    if not bbox:return
    l,t,r,b=bbox
    W,H=r-l,b-t
    if W<420 or H<420:return
    box=(l+int(.29*W),t,r-int(.29*W),t+int(.20*H))
    p=np.array(im.crop(box))
    g=cv.cvtColor(p,cv.COLOR_RGBA2GRAY)
    k=max(9,int(.014*W)|1)
    ridge=cv.morphologyEx(g,cv.MORPH_TOPHAT,np.ones((k,k),np.uint8))
    seed=((g>153)&(ridge>70)&(np.ptp(p[:,:,:3],axis=2)<45)&(p[:,:,3]>155)).astype('uint8')
    lines=cv.HoughLinesP(seed,1,np.pi/180,max(10,int(.018*W)),minLineLength=.023*W,maxLineGap=.004*W)
    if lines is None:return
    mid=g.shape[1]/2
    found=[]
    for x,y,u,v in lines.reshape(-1,4):
        slope=(v-y)/max(1,u-x)
        if .21<abs(slope)<.72 and (x+u-2*mid)*slope>0 and max(y,v)<.13*H:
            found.append((x,y,u,v,slope,y+(mid-x)*slope))
    mask=np.zeros_like(seed)
    for x,y,u,v,s,c in found:
        if not any(s*q[4]<0 and abs(c-q[5])<.021*W and abs(s+q[4])<.19 for q in found):continue
        cv.line(mask,(x,y),(u,v),255,k)
    mask=cv.dilate(mask*seed,np.ones((max(3,k//3),)*2,np.uint8))
    if not mask.any() or mask.sum()/255>.003*W*H:return
    ring=(cv.dilate(mask,np.ones((k,k),np.uint8))>0)&(mask==0)
    if not ring.any() or np.percentile(g[ring],85)>135 or np.min(p[:,:,3][ring])<180:return
    p[:,:,:3]=cv.inpaint(p[:,:,:3],mask,max(3,k//4),cv.INPAINT_NS)
    out=im.copy();out.paste(Image.fromarray(p),box[:2])
    return out,box,'양쪽 옷걸이 사선 복원'

def run(im,src,root,notes,args):
    original=im
    actions=[];boxes=[]
    if '--fabric' in args:
        if '마네킹 경계' in notes:
            steps=[restore.neck]
        else:steps=[wires]
    else:steps=[]
    import learn30

    mirror_done=False
    for fn in steps:
        if fn==restore.mirror and mirror_done:continue
        result=fn(im)
        if not result:
            if fn==restore.neck:notes+=' · 목선 복원 보류 확인'
            if fn==restore.mirror:mirror_done=True
            continue
        out,box,name=result
        if fn==restore.neck:
            import control6
            control6.propose(root,src,im,out,'안감')
            notes+=' · 안감 합성 후보 별도 보관 확인'
            continue
        if box in boxes:continue
        a=np.asarray(im.crop(box));b=np.asarray(out.crop(box))
        if fn==learn30.retry:
            if learn30.retry(out):continue
        elif fn==wires:
            if wires(out) is not None:
                notes+=' · 옷걸이 재검사 보류 확인';continue
        elif np.any(b[a[:,:,3]==255]!=a[a[:,:,3]==255]) or (b[:,:,3].astype(int)-a[:,:,3]).sum()<255*10:
            notes+=' · 원단 복원 보류 확인';break
        im=out;actions.append(name);boxes.append(box)
    if boxes:
        x,y,r,b=zip(*boxes)
        im,name=restore.save(root,src,original,(im,(min(x),min(y),max(r),max(b)),' + '.join(actions)))
        notes+=' · '+name+' 확인'
    return im,notes

def mark(root,src,im,issues):
    import re
    points=[]
    for item in issues:
        m=re.search(r'(?:(?:핀|소매 장식) 의심|핀 후보|외곽 파임) \((\d+), (\d+)\)',item)
        if m:points.append(tuple(map(int,m.groups())))
    if not points and not any('옷걸이' in s or '지지대' in s for s in issues):return
    a=im.copy();a.thumbnail((1100,1550))
    bg=Image.new('RGB',a.size,'white');bg.paste(a,mask=a.getchannel('A'))
    draw=ImageDraw.Draw(bg);w,h=a.size
    for x,y in points:
        x=x*w/im.width;y=y*h/im.height
        draw.ellipse((x-15,y-15,x+15,y+15),outline='red',width=3)
    if any('옷걸이' in s for s in issues):draw.rectangle((.29*w,1,.71*w,.32*h),outline='red',width=3)
    if any('지지대' in s for s in issues):
        for x in (0,.8):draw.rectangle((x*w,.68*h,(x+.2)*w-1,h-1),outline='red',width=3)
    for item in issues:
        found=re.search(r'소매 장식 의심 \((\d+), (\d+)\)',item)
        if not found:continue
        from PIL import ImageOps
        x,y=map(int,found.groups());d=int(im.height*.062)
        area=max(0,x-d),max(0,y-d),min(im.width,x+d),min(im.height,y+d)
        with Image.open(src) as original:
            left=__import__('landscape912').upright(original).crop(area).convert('RGB')
        right=im.crop(area)
        pair=Image.new('RGB',(2*left.width,left.height),'white')
        pair.paste(left);pair.paste(right,(left.width,0),right.getchannel('A'))
        target=root/'장식검수'/src.parent.parent.name
        target.mkdir(parents=True,exist_ok=True)
        pair.save(target/(src.stem+str(x)+'.jpg'),quality=97)
    folder=root/'검수표시'/src.parent.parent.name
    folder.mkdir(parents=True,exist_ok=True);bg.save(folder/(src.stem+'.jpg'),quality=93)

def gallery(root,items):
    from html import escape
    from urllib.parse import quote
    from qa import inside
    page=['<meta charset=utf-8><title>옷결 제품 검수</title><style>body{font:16px Malgun Gothic;margin:4%;background:#eef1f4;color:#19344a}article{background:white;padding:20px;margin:20px 0}main{display:flex;gap:1%}main a{width:32%}img{display:block;width:100%;max-height:68vh;object-fit:contain}p{color:#973928}a{color:#075966}</style><h1>제품별 검수</h1>사진을 누르면 원본 크기로 열립니다. 빨간 표시는 확인할 위치입니다.']
    for i in items:
        if not i.get('source'):continue
        src=inside(root,i['source'])
        def url(p):return quote(p.resolve().relative_to(root.resolve()).as_posix())
        page.append('<article><h3>'+escape(i['row'][0]+' · '+src.name+' · '+i['row'][2])+'</h3><main>')
        paths=[('촬영 원본',src)]
        jpg=i.get('outputs',{}).get('png',{}).get('path') or i.get('outputs',{}).get('jpg',{}).get('path')
        if jpg:paths.append(('최종 편집',inside(root,jpg)))
        paths.append(('검수 위치',root/'검수표시'/src.parent.parent.name/(src.stem+'.jpg')))
        for label,p in paths:
            if p.is_file():page.append(f'<a href="{url(p)}">{label}<img loading="lazy" src="{url(p)}"></a>')
        page.append('</main><p>'+escape(' / '.join(i.get('issues',[])))+'</p>'+escape(i.get('note','')))
        comp=root/'복원비교'/src.parent.parent.name/src.stem/'비교.html'
        if comp.is_file():page.append(f' <a href="{url(comp)}">복원 전후 확대</a>')
        for tag in (root/'장식검수'/src.parent.parent.name).glob(src.stem+'*.jpg'):
            page.append(f'<p>소매 장식 확대 · 왼쪽 원본 / 오른쪽 편집</p><img src="{url(tag)}">')
        for f in sorted((root/'재검수'/src.parent.parent.name/src.stem).glob('*.jpg')):
            page.append(f'<p>{escape(f.stem)} · 촬영 원본 / 최초 편집 / 재보정</p><img style="max-width:750px" src="{url(f)}">')
        page.append('</article>')
    (root/'제품검수.html').write_text(''.join(page),encoding='utf8')
