import unittest
from PIL import Image,ImageDraw
import review9,control6

class Verification(unittest.TestCase):
    def setUp(self):
        self.item=dict(row=['','x','정면','성공',''],outputs={'preview':dict(sha256='abc',state='성공')},
            aligned_check=dict(verified=True,sha256='abc'),inspection8=dict(findings=[],advice=[]),
            checks={'프레임':'통과','원본 대조':'통과'},detail_review=dict(status='유지'),
            issues=['목 안쪽 철사 직접 확인'],note='목 위 고리 제거',
            review9=dict(digest='abc',resolved=['목 안쪽 철사 직접 확인'],pattern=[],history=[]))
    def test_resolved(self):
        self.assertEqual(control6.grade(self.item,[]),'정상')
        self.item['issues'].append('원단 손실 의심')
        self.assertEqual(control6.grade(self.item,[]),'확인 필요')
    def test_guard(self):
        for k in ['partial_review','manual_change','edit_failed','inspection_error','zipper_warning']:
            self.assertNotEqual(control6.grade(dict(self.item,**{k:True}),[]),'정상')
        self.item['outputs']['preview']['sha256']='different'
        self.assertEqual(control6.grade(self.item,[]),'확인 필요')
    def test_parts(self):
        for key in ['findings','advice']:
            self.assertEqual(control6.grade(dict(self.item,inspection8={'findings':[],key:['x']}),[]),'확인 필요')
    def test_pin(self):
        im=Image.new('RGBA',(3333,128),'#19191b')
        ImageDraw.Draw(im).ellipse((54,54,66,66),fill='white')
        self.assertFalse(review9.texture(im,'핀 근거 약함 · 주변에도 비슷한 밝기 분포 (60, 60)'))
        self.assertFalse(review9.texture(im,'핀 후보 (60, 60)'))
    def test_keep_new_warning(self):
        self.item['issues'].append('부분 검수 · 오른쪽 허리 끝이 중앙보다 솟음')
        self.assertEqual(control6.grade(self.item,[]),'확인 필요')
if __name__=='__main__':unittest.main()
