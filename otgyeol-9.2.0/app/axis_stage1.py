from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw,ImageFont
import sys
D=Path(__file__).resolve().parents[3]/'상의대칭_1단계'
def measure(im):
    # High contrast dark garment with light collar. Ignore bright fringe.
    a=np.asarray(im.resize((1000,round(im.height*1000/im.width))))
    m=(a[:,:,0]<100)&(a[:,:,3]>128)
    y,x=np.where(m)
    if not len(x): raise ValueError('empty')
    t,b=y.min(),y.max()
    w=x.max()-x.min()
    h=b-t
    c=(x.min()+x.max())//2
    if w<300 or h<450:raise ValueError('crop')
    pairs=[]
    for row in m[t+int(.027*h):t+int(.05*h)]:
        runs=[r for r in np.split(np.where(row)[0],np.where(np.diff(np.where(row)[0])>1)[0]+1) if len(r)>.035*w]
        if len(runs)>=2:
            l,r=runs[0][-1],runs[-1][0]
            if l<c<r and .17*w<r-l<.39*w:pairs.append((l,r))
    if len(pairs)<.01*h or np.std(np.mean(pairs,axis=1))>.012*w:raise ValueError('neck uncertain')
    neck=np.median(pairs,axis=0)
    cx=neck.mean()
    top=m.argmax(0)
    bottom=len(m)-1-m[::-1].argmax(0)
    def tilt(edge,start,end):
        d=np.arange(int(w*start),int(w*end))
        l,r=edge[np.rint(cx-d).astype(int)],edge[np.rint(cx+d).astype(int)]
        if edge is top and max(l.max(),r.max())>t+.16*h:raise ValueError('shoulder')
        if edge is bottom and min(l.min(),r.min())<b-.1*h:raise ValueError('hem')
        return float(np.degrees(np.arctan(np.median((r-l)/(2*d)))))
    s=tilt(top,.175,.24)
    e=tilt(bottom,.10,.25)
    k=im.width/1000
    return (cx+.5)*k-.5,(t+.038*h)*k,s,e,neck*k
def align(im):
    x,y,s,e,_=measure(im)
    if abs(s-e)>2 or max(abs(s),abs(e))>4:raise ValueError('manual review')
    angle=(s+e)/2
    dx=round((im.width-1)/2-x)
    if s*e<0 or abs(angle)<.1:angle=0
    result=im.rotate(angle,Image.Resampling.BICUBIC,center=(x+.5,y+.5),translate=(dx,0))
    if angle==0:
        result=Image.new('RGBA',im.size)
        result.paste(im,(dx,0))
    l,t,r,b=result.getbbox()
    if min(l,t,im.width-r,im.height-b)<3:raise ValueError('clipping')
    return result,angle,dx
if __name__=='__main__':
    src=Path.home()/'Downloads'
    im=Image.open(src/'옷결 편집.png').convert('RGBA')
    ref=Image.open(src/'수제편집-블랙-긴옷.jpg').convert('RGBA')
    print(measure(im),measure(ref))
    out,angle,dx=align(im)
    print(angle,dx,measure(out))
    D.mkdir(exist_ok=True)
    out.save(D/'블랙긴옷_중심축.png')
    sheet=Image.new('RGB',(1350,760),'#eef1f4')
    font=ImageFont.truetype('C:/Windows/Fonts/malgun.ttf',19)
    draw=ImageDraw.Draw(sheet)
    for j,(pic,title) in enumerate([(im,'기존 옷결'),(out,'목 중심 정렬'),(ref,'수제 편집')]):
        x,y,s,e,neck=measure(pic)
        left=j*450+5
        k=440/pic.width
        small=pic.resize((440,660))
        sheet.paste('white',(left,55,left+440,715))
        sheet.paste(small,(left,55),small)
        draw.text((left+12,15),title,font=font,fill='#152637')
        for xx,color in [(pic.width/2,'#e26440'),(x,'#00afbd')]:
            draw.line((left+xx*k,60,left+xx*k,710),fill=color,width=2)
        for xx in neck:
            u,v=left+xx*k,55+y*k
            draw.ellipse((u-4,v-4,u+4,v+4),fill='#00afbd')
        draw.text((left+10,722),f'어깨 {s:+.2f}°    밑단 {e:+.2f}°',font=font,fill='#152637')
    sheet.save(D/'비교.png')


