import unittest
from copy import deepcopy
from control6 import decision
import reference12

class HumanReview(unittest.TestCase):
    def setUp(self):
        self.i=dict(row=['g','x','후면','성공',''],note='',
            issues=['핀 근거 약함 · 주변 무늬·반사 (33, 45)'],
            outputs={'preview':dict(state='성공',sha256='a')},
            aligned_check=dict(verified=True,sha256='a',warnings=[],edits=[]),
            inspection8=dict(findings=[],advice=[]),
            pin_review=dict(weak=1,digest='a',pattern=[]),
            checks={'프레임':'통과','원본 대조':'통과'},
            detail_review=dict(status='유지'))
    def test_weak_only(self):
        copy=deepcopy(self.i)
        self.assertEqual(decision(self.i,[]),('정상',[]))
        self.assertEqual(self.i,copy)
    def test_protections(self):
        for field in ('inspection_error','manual_change','partial_review','edit_failed','zipper_warning'):
            self.assertNotEqual(decision(dict(self.i,**{field:True}),[])[0],'정상')
        for k in ('inspection8','pin_review','aligned_check'):
            i=deepcopy(self.i)
            del i[k]
            self.assertNotEqual(decision(i,[])[0],'정상')
        self.i['outputs']['preview']['sha256']='b'
        self.assertEqual(decision(self.i,[])[0],'주의')
    def test_strong_stays(self):
        for msg in ('핀 후보 (35, 44)','옷걸이 사선 의심','원단 손실 의심','지퍼 고리 끊김 의심','부분 검수 · 안감 잘림 확인 (3, 4)'):
            self.assertEqual(decision(dict(self.i,issues=self.i['issues']+[msg]),[])[0],'확인 필요')
        self.i['inspection8']['advice']=['어깨선 직접 확인']
        self.assertEqual(decision(self.i,[])[0],'주의')
    def test_unknown(self):
        self.i['issues']=['핀 근거 약함 · 미확인 (5, 4)']
        self.assertEqual(decision(self.i,[])[0],'주의')
    def test_missing_detail(self):
        self.i['aligned_check']['side']=[[200,180]]
        self.assertFalse(reference12.reference(self.i))
        self.i['aligned_check']['boundary11']={'clear':True}
        self.i['aligned_check']['edits']=[{'kind':'라벨'}]
        self.assertFalse(reference12.reference(self.i))

if __name__=='__main__':unittest.main()
