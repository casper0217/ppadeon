from PIL import Image,ImageDraw,ImageFont
from pathlib import Path
import numpy as np, cv2 as cv
def detect(im):
    w=1200
    k=im.width/w
    a=np.asarray(im.convert('RGB').resize((w,round(im.height/k)))).astype('int16')
    h=len(a)
    m=((a[:,:,1]<165)|(a[:,:,1]-a[:,:,2]>21)).astype('uint8')
    m[:int(h*.08)]=0
    m[:, :int(w*.18)]=0
    m[:,int(w*.84):]=0
    n,l,st,_=cv.connectedComponentsWithStats(cv.medianBlur(m,5))
    if n<2 or st[1:,4].max()<h*w*.1:raise ValueError('area')
    m=l==1+st[1:,4].argmax()
    top=np.where(m.any(0),m.argmax(0),h)
    low=h-1-m[::-1].argmax(0)
    def peak(i,j):
        x=i+top[i:j].argmin()
        p=np.arange(max(0,x-14),min(w,x+15))
        return int(np.median(p[top[p]<=top[x]+2]))
    left,right=peak(380,600),peak(600,820)
    c=round((left+right)/2)
    if not 65<right-left<300 or top[c]<max(top[left],top[right])+5:raise ValueError('neck')
    d=np.arange(int((right-left)*.8),int((right-left)*.8)+85)
    d=d[(top[c-d]<top[c]+h*.12)&(top[c+d]<top[c]+h*.12)]
    if len(d)<25:raise ValueError('shoulder')
    def slope(edge,d):
        return float(np.degrees(np.arctan(np.median((edge[c+d]-edge[c-d])/(2*d)))))
    e=np.arange(130,228)
    s,b=slope(top,d),slope(low,e)
    angle=(s+b)/2 if s*b>0 and abs(s-b)<1.5 and max(abs(s),abs(b))<4 else 0
    if angle*(top[right]-top[left])<0 or abs(angle)<.25:angle=0
    points=[(left,top[left]),(right,top[right])]
    for edge,dist in [(top,d),(low,e)]:
        z=int(np.median(dist))
        points.extend([(c-z,edge[c-z]),(c+z,edge[c+z])])
    return c*k,s,b,angle,[(int(x*k),int(y*k)) for x,y in points]
if __name__=='__main__':
    src=Path.home()/'Downloads/데뮤즈 원본/##인디고스튜디오 (1)'
    for id in ['0162','0055','0028','0181']:
        im=Image.open(next(src.glob('*_'+id+'.jpg')))


        if id=='0162':
            dest=Path('상의대칭_1단계/자동검증')
            dest.mkdir(parents=True,exist_ok=True)
            sheet=Image.new('RGB',(1440,650),'#122338')
            records=['id,auto_x,manual_x,shift,shoulder,hem,rotation']
        idx=['0162','0055','0028','0181'].index(id)
        ref=[1736,1717,1665,1740][idx]
        x,s,b,rot,points=detect(im)
        dx=round((im.width-1)/2-x)
        print(id,round(x),dx,rot)
        records.append(f'{id},{x:.1f},{ref},{dx},{s:.2f},{b:.2f},{rot:.2f}')
        pic=im.convert('RGB')
        draw=ImageDraw.Draw(pic)
        for y in range(180,4700,50):draw.line((ref,y,ref,y+25),'#ff6844',10)
        draw.line((x,200,x,4600),'#00c8cb',6)
        for i in range(0,6,2):
            draw.line(points[i:i+2],'#f9b132',6)
            for u,v in points[i:i+2]:draw.ellipse((u-18,v-18,u+18,v+18),'#ffc742','#203344',4)
        pic.save(dest/(id+'_guide.jpg'),quality=95)
        sheet.paste(pic.resize((358,537)),(360*idx,52))
        d=ImageDraw.Draw(sheet)
        d.text((360*idx+16,12),id+'   /   X '+str(round(x)),font=ImageFont.truetype('arial.ttf',23),fill='white')
        d.text((360*idx+12,605),f'어깨 {s:+.1f}°   밑단 {b:+.1f}°',font=ImageFont.truetype('malgun.ttf',20),fill='#eceef3')
        preview=im.convert('RGB').rotate(rot,Image.Resampling.BICUBIC,center=(x,points[0][1]),translate=(dx,0),fillcolor='white')
        preview.save(dest/(id+'_preview.jpg'),quality=96)
        print('after',detect(preview)[0])
    sheet.save(dest/'guide.jpg',quality=96)
    (dest/'report.csv').write_text('\n'.join(records),encoding='utf-8-sig')
