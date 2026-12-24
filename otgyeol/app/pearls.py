import numpy as np
import cv2 as cv
from pathlib import Path

def find(pic,mask):
    h,w=pic.shape[:2]
    ratio=1667/w
    im=cv.resize(pic,(1667,round(h*ratio)),interpolation=cv.INTER_AREA)
    gray=cv.cvtColor(im,cv.COLOR_RGB2GRAY)
    valid=cv.erode(cv.resize(mask,gray.shape[::-1]),np.ones((25,25),'uint8'))
    valid[:int(len(gray)*.28)]=0
    valid[:,545:1122]=0
    found=[]
    for f in Path(__file__).parent.glob('pearl*.png'):
        template=cv.imdecode(np.fromfile(f,np.uint8),0)
        for r in (4,5,6):
            size=4*r+1
            score=cv.matchTemplate(gray,cv.resize(template,(size,size),interpolation=cv.INTER_AREA),cv.TM_CCOEFF_NORMED)
            ys,xs=np.where((score>.77)&(score==cv.dilate(score,np.ones((9,9),'uint8'))))
            for y,x in zip(ys,xs):
                j,i=y+2*r,x+2*r
                if not valid[j,i]:continue
                core=im[j-2:j+3,i-2:i+3]
                if core.mean()<147 or np.ptp(core.mean((0,1)))>(48 if f.stem=="pearl2" else 32):continue
                if gray[y:y+size,x:x+size].std()<4:continue
                found.append((score[y,x],round(i/ratio),round(j/ratio)))
    out=[]
    for score,x,y in sorted(found,reverse=True):
        if all(np.hypot(x-u,y-v)>w*.01 for u,v in out):out.append((x,y))
    return out if len(out)<=6 else []

