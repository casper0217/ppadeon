import unittest
from PIL import Image,ImageDraw
import reflection10 as check

class Detail(unittest.TestCase):
    def test_ridge(self):
        m=Image.new('RGBA',(3333,200),'#272727')
        d=ImageDraw.Draw(m)
        weak='핀 근거 약함 · 주변에도 비슷한 밝기 분포 (300, 100)'
        d.line((250,100,350,100),fill='#999999',width=5)
        self.assertTrue(check.ridge(m,weak))
        self.assertFalse(check.ridge(m,'핀 후보 (300, 100)'))
        self.assertFalse(check.ridge(m,weak.replace('주변에도 비슷한 밝기 분포','외곽 경계')))
        d.ellipse((294,94,306,106),fill='white')
        self.assertFalse(check.ridge(m,weak))
    def test_metal(self):
        m=Image.new('RGBA',(500,700))
        d=ImageDraw.Draw(m)
        d.rectangle((100,300,400,499),fill='#444444')
        info=dict(box=[240,500,260,520],holes=[])
        self.assertFalse(check.metal(m,info))
        d.rectangle((244,503,255,518),fill='#444444')
        d.rectangle((245,504,248,517),fill='#dddddd')
        self.assertFalse(check.metal(m,info))
        d.rectangle((244,499,255,503),fill='#444444')
        self.assertTrue(check.metal(m,info))
        self.assertFalse(check.metal(m,dict(info,holes=[[246,511]])))
        d.rectangle((240,500,260,520),fill='#444444')
        self.assertFalse(check.metal(m,info))
if __name__=='__main__':unittest.main()
