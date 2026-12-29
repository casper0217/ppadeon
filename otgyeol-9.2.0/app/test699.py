from pathlib import Path
import sys, numpy as np
from PIL import Image
import pins,trim696,sym692
def test():
    im=Image.new('RGBA',(1000,1500),(140,105,70,255))
    a=np.array(im)
    a[500:650,490:502,3]=0
    a[500:650:2,490:502,0]=151
    a[:80,:,:3]=240
    a[500:650,540:552,:3]=242
    a[500:650,540:552,3]=0
    target=Image.fromarray(a)
    assert trim696.preserve(target,'top')
    assert target.getpixel((495,550))[3]==255 and target.getpixel((545,550))[3]==0
    assert np.array_equal(np.asarray(target)[:,:,:3],a[:,:,:3])
    if len(sys.argv)<2:return
    root=Path(sys.argv[1])
    detected={}
    for path in sorted(root.glob('*.jpg')):
        num=path.stem[-4:]
        if num not in '0069 0075 0081 0086 0091 0097 0102 0107 0114 0119 0125 0137 0143 0149'.split():continue
        photo=Image.open(path).convert('RGB')
        prev=photo.copy()
        msg=pins.clean(photo)
        print(num,msg)
        if num=='0075':
            assert '리본 핀 2곳' in msg
            change=np.any(np.asarray(photo)!=np.asarray(prev),axis=2)
            assert 0<change.sum()<1300
            for x,y in [(1725,1553),(1540,1850)]:
                assert change[y,x]
            # The patch follows the shadow, offset from the glint.
            for x,y in [(1721,1558),(1544,1852)]:
                change[y-14:y+15,x-14:x+15]=False
            assert not change.any()
            # With one candidate left, the pair-only path must preserve the image.
            prev.paste(photo.crop((1700,1528,1750,1578)),(1700,1528))
            assert not pins.ribbon(prev)
    print('PASS')
if __name__=='__main__':test()

