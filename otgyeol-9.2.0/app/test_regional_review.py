from PIL import Image,ImageDraw
import numpy as np
import pin_review as pr,regional_review as rr,detail_audit as da

def check():
    im=Image.new('RGBA',(3333,120),(40,40,40,255))
    draw=ImageDraw.Draw(im)
    draw.ellipse((494,54,506,66),fill='white')
    assert pr.classify(im,500,60,True) is None
    draw.ellipse((490,50,510,70),fill=(40,40,40,255))
    draw.line((500,30,500,92),fill=(95,95,95,255),width=8)
    draw.ellipse((495,55,505,65),fill=(150,150,150,255))
    assert pr.classify(im,500,60,True)=='길게 이어지는 반사광'
    assert pr.classify(im,500,60) is None
    before=np.full((100,3333,3),30,np.uint8)
    final=np.full((100,3333,4),30,np.uint8);final[:,:,3]=255
    before[44:56,494:506]=190
    assert rr.restored(before,final)==[[500,50]]
    final[50,500,3]=0
    assert not rr.restored(before,final)
    src=np.full((720,480,3),245,np.uint8)
    alpha=np.zeros((720,480),np.uint8)
    src[150:600,90:390]=40;alpha[150:600,90:390]=255
    src[150:675,30:56]=80
    src[210:219,56:90]=80
    assert '왼쪽' in rr.regions(src,alpha)
    alpha[300:500,90:150]=0
    assert '왼쪽' not in rr.regions(src,alpha)
    issue='왼쪽 옆선 손실 의심'
    rec=dict(verified=True,regional={'regions':{'왼쪽':[900,950]}},side=[],edits=[],warnings=[],sha256='x')
    for bad in ('clean','side','hash','manual'):
        i=dict(garment={'kind':'long'},checks={'원본 대조':'통과'},review66={'warnings':[issue]},
               issues=[issue,'핀 후보 (50, 50)'],aligned_check=dict(rec),outputs={'preview':{'sha256':'x'}})
        if bad=='side':i['aligned_check']['side']=[[67,240]]
        if bad=='hash':i['outputs']['preview']['sha256']='y'
        if bad=='manual':i['manual_change']=True
        da.reconcile(i)
        assert (issue in i['issues'])==(bad!='clean')
        assert '핀 후보 (50, 50)' in i['issues']
    print('PASS pin, reflection, correction, alpha, stand, sleeve, independent flags and guards')

if __name__=='__main__':check()
