from PIL import Image, ImageDraw, ImageFont
from pathlib import Path
import numpy as np
import cv2 as cv
def tilt(im):
    k=im.width/1200
    a=np.asarray(im.resize((1200,round(im.height/k)))).astype('int16')
    h=len(a)
    mask=((a[:,:,1]<165)|(a[:,:,1]-a[:,:,2]>21)).astype('uint8')
    if mask[400:950,450:750].mean()<.15: mask |= (a[:,:,2]-a[:,:,0]>-5).astype("uint8")
    mask[:int(h*.08)]=0
    mask[:,:216]=0
    mask[:,1008:]=0
    _,l,st,_=cv.connectedComponentsWithStats(cv.medianBlur(mask,5))
    m=l==1+st[1:,4].argmax()
    t=np.where(m.any(0),m.argmax(0),h)

    i=t[380:820].argmin()+380


    u=np.arange(320,880)
    u=u[(abs(u-i)>65)&(abs(u-i)<285)]
    peaks=u[(t[u]<=t[u-10])&(t[u]<=t[u+10])&(t[u]<=t[u-22])&(t[u]<=t[u+22])]
    if not len(peaks):raise ValueError("neck")
    j=peaks[t[peaks].argmin()]
    def peak(x):
        u=np.arange(x-14,x+15)
        return int(np.median(u[t[u]<=t[x]+2]))
    left,right=sorted([peak(i),peak(j)])
    cx=round((left+right)/2)
    cy=(int(t[left])+int(t[right]))/2
    if not 65<right-left<300 or max(t[left:right])<min(t[left],t[right])+8:raise ValueError('neck')
    p=[(left,t[left]),(right,t[right])]
    def shoulder(sign):
        ds=np.arange(60,365)
        xs=cx+sign*ds
        ys=t[xs]
        rad=np.hypot(ds,ys-cy)
        return np.array([(xs[i],ys[i]) for r in range(175,252) for i in [np.argmin(abs(rad-r))]])
    L,R=shoulder(-1),shoulder(1)
    def ang(v):return np.degrees(np.arctan2(v[:,1],v[:,0]))
    S=np.median(ang(R-L))
    N=ang(np.diff(p[:2],axis=0))[0]
    m=cv.warpAffine(m.astype(np.uint8),cv.getRotationMatrix2D((float(cx),float(cy)),float(S),1),(1200,h))
    low=h-1-m[::-1].argmax(0)
    y=np.median(low[int(cx)-150:int(cx)+150])
    center=cx
    d=np.arange(125,225)
    B=S+np.median(np.degrees(np.arctan2(low[center+d]-low[center-d],2*d)))

    if abs(N)>12 or abs(S)>8 or abs(N-S)>5:raise ValueError((N,S,B))
    vote=(S+B)/2 if abs(S-B)<1.5 else S
    angle=0 if abs(vote)<.5 or (abs(S-B)>=1.5 and abs(N-S)>2) else vote
    return float(angle),(cx*k,cy*k),float(S),float(B)

def correct(im):
    angle,center,s,b=tilt(im)
    dx=round((im.width-1)/2-center[0])
    result=im.rotate(angle,Image.Resampling.BICUBIC,center=center,translate=(dx,0),fillcolor='white')
    return result,angle,s,b

if __name__=='__main__':
    src=Path.home()/'Downloads/데뮤즈 원본/##인디고스튜디오 (1)'
    dest=Path('상의대칭_1단계/기울기검증')
    dest.mkdir(exist_ok=True)
    errors=[]
    rows=['id,input_deg,correction_deg,relative_error_deg']
    sheet=Image.new('RGB',(1280,1090),'#162435')
    draw=ImageDraw.Draw(sheet)
    font=ImageFont.truetype('malgun.ttf',20)
    for i,id in enumerate(['0162','0055','0028','0181']):
        im=Image.open(next(src.glob('*_'+id+'.jpg'))).convert('RGB')
        out,angle,s,b=correct(im)
        print(id,angle,s,b,tilt(out))
        out.save(dest/(id+'.jpg'),quality=97,subsampling=0)
        base=im.resize((1200,1800))
        for z in [-5,-3,3,5]:
            try:a=tilt(base.rotate(z,Image.Resampling.BICUBIC,fillcolor='white'))[0]
            except ValueError as ex:
                print(z,ex)
                rows.append(f'{id},{z},review,')
                continue
            error=abs(a+z-angle)
            errors.append(error)
            rows.append(f'{id},{z},{a:.3f},{error:.3f}')
        for j,pic in enumerate([im,out]):
            x=i*320
            y=j*545
            sheet.paste(pic.resize((318,477)),(x,y+54))
            draw.text((x+12,y+12),id+('   촬영 원본' if not j else '   '+('회전 보류' if angle==0 else ('시계' if angle<0 else '반시계')+f' {abs(angle):.2f}°')),fill='white',font=font)
    print('mean/max',np.mean(errors),max(errors))
    sheet.save(dest/'compare.jpg',quality=95)
    (dest/'tests.csv').write_text('\n'.join(rows))




