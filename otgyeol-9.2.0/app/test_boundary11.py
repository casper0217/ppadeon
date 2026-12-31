import unittest
import numpy as np
import boundary11 as b
import detail_audit

class Boundaries(unittest.TestCase):
    def test_sleeve(self):
        raw=np.full((200,400,3),145,np.uint8)
        alpha=np.zeros((200,400),np.uint8)
        alpha[:,90:]=255
        raw[:,90:]=75
        raw[:,90::2]=110
        rows=np.arange(90,120)
        self.assertTrue(b.background(raw,alpha,False,rows))
        self.assertTrue(b.background(raw[:,::-1],alpha[:,::-1],True,rows))
        alpha[:,:108]=0
        self.assertFalse(b.background(raw,alpha,False,rows))
        raw[:]=90
        self.assertFalse(b.background(raw,alpha,False,rows))

    def test_hem(self):
        raw=np.full((900,600,3),230,np.uint8)
        alpha=np.zeros((900,600),np.uint8)
        raw[80:800,120:480]=44
        alpha[80:800,120:480]=255
        self.assertFalse(b.hem(raw,alpha,{}))
        self.assertTrue(b.hem(raw,alpha,{'왼쪽':[901,950]}))
        alpha[772:,:]=0
        self.assertFalse(b.hem(raw,alpha,{'왼쪽':[901,950]}))

    def test_keep_opposite_and_manual(self):
        left='왼쪽 옆선 손실 의심'
        right='오른쪽 소매 손실 의심'
        hem='밑단·기장 손실 의심'
        for guard in ['ok','manual_change','partial_review','hash','changed','warning']:
            rec=dict(verified=True,sha256='a',edits=[],warnings=[],side=[[500,20]],
                     regional={'regions':{'왼쪽':[921,980]}},
                     boundary11=dict(sides=['오른쪽'],clear=False,hem=True))
            i=dict(garment={'kind':'long'},pre_symmetry=True,aligned_check=rec,
                   detail_review={'status':'유지'},review66={'warnings':[left,right,hem]},
                   checks={'프레임':'통과','원본 대조':'통과'},
                   outputs={'preview':{'sha256':'a'}},issues=[left,right,hem,'원단 손실 의심'])
            if guard=='hash':rec['sha256']='b'
            elif guard=='changed':i['review66']['changed']=True
            elif guard=='warning':rec['warnings']=['복원 확인']
            elif guard!='ok':i[guard]=True
            detail_audit.reconcile(i)
            self.assertIn(right,i['issues'])
            self.assertIn('원단 손실 의심',i['issues'])
            self.assertEqual(left in i['issues'],guard!='ok')
            self.assertEqual(hem in i['issues'],guard!='ok')
if __name__=='__main__':unittest.main()
