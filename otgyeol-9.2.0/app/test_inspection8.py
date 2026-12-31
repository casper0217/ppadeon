import unittest
import numpy as np
from PIL import Image,ImageDraw
import inspection8 as q

class Parts(unittest.TestCase):
    def test_waist_and_gap(self):
        im=Image.new('RGBA',(1000,1500))
        d=ImageDraw.Draw(im)
        d.rectangle((160,250,840,1250),fill='gray')
        d.rectangle((490,900,510,1250),fill=(0,0,0,0))
        item=dict(row=['','','후면'],garment=dict(kind='bottom'))
        self.assertFalse(q.scan(im,None,item)['findings'])
        d.rectangle((490,900,510,1250),fill='gray')
        d.rectangle((450,900,465,1250),fill=(0,0,0,0))
        d.rectangle((790,235,820,250),fill='gray')
        msgs=q.scan(im,None,item)['findings']
        self.assertEqual(len(msgs),2)
        self.assertIn('왼쪽',msgs[1])
    def test_pin(self):
        im=Image.new('RGBA',(1000,1500),'black')
        issues=['핀 후보 (500, 500)']
        q.pins(issues,{},im)
        self.assertTrue(issues[0].startswith('핀 후보'))
        ImageDraw.Draw(im).ellipse((498,498,502,502),fill='white')
        q.pins(issues,{},im)
        self.assertIn('옷핀',issues[0])
    def test_sleeve_gap(self):
        im=Image.new('RGBA',(1000,1500))
        d=ImageDraw.Draw(im)
        d.rectangle((100,250,900,950),fill='gray')
        for x in (100,820):
            d.rectangle((x,950,x+80,1250),fill='gray')
        d.polygon([(255,950),(745,950),(770,1170),(734,1250),(255,1250)],fill='gray')
        result=q.scan(im,None,dict(row=['','','정면'],garment=dict(kind='top')))
        self.assertEqual(len(result['advice']),1)
        self.assertIn('오른쪽',result['advice'][0])
        self.assertFalse(result['findings'])
    def test_reflection(self):
        im=Image.new('RGBA',(1000,1500),'black')
        d=ImageDraw.Draw(im)
        d.rectangle((490,501,510,510),fill='gray')
        d.ellipse((498,498,502,502),fill='white')
        issues=['핀 후보 (500, 500)']
        q.pins(issues,{},im)
        self.assertTrue(issues[0].startswith('핀 후보'))
    def test_wire(self):
        g=np.full((1200,1000),120,np.uint8)
        m=np.ones_like(g)
        self.assertIsNone(q.wire(g,m,500,150,900))
        g[210:213,440:560]=220
        self.assertIsNotNone(q.wire(g,m,500,150,900))
        m[210:213]=0
        self.assertIsNone(q.wire(g,m,500,150,900))
    def test_band(self):
        from io import BytesIO
        with BytesIO() as path:
            im=Image.new('RGB',(1000,1500),'white')
            d=ImageDraw.Draw(im)
            d.rectangle((100,220,900,1200),fill='black')
            path.seek(0)
            im.save(path,format='PNG')
            self.assertFalse(q.lining(path))
            d.rectangle((400,202,600,219),fill=(235,218,202))
            path.seek(0)
            im.save(path,format='PNG')
            self.assertTrue(q.lining(path))
if __name__=='__main__':unittest.main()

