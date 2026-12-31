"""Replay tether boundaries without camera files or writes."""
from pathlib import Path
import unittest
import numpy as np
import landscape912
from lite import Session


class TetherBoundary(unittest.TestCase):
    def setUp(self):
        self.groups = []
        self.s = Session(Path('.'), lambda msg: None)
        self.s.live = False
        def finish():
            self.s.flush_labels()
            if self.s.rows:
                self.groups.append(self.s.rows)
            self.s.rows = []
            self.s.live_name = self.s.anchor = None
        self.s.finish = finish

    def feed(self, name, tag='', full=False, held=False, front=False):
        info = dict(exif=True, tag=True, held=held)
        if full:
            info.update(angle=90, label='상의', front=front, rgb=np.array([20.,21.,23.]))
        landscape912.handle(self.s, Path(name), info, tag)

    def test_unreadable_second_tag_after_completed_pair(self):
        self.feed('a', '품번 A')
        self.feed('a_front', full=True, front=True)
        self.feed('a_detail')
        self.feed('a_back', full=True)
        landscape912.handle(self.s, Path('b'), dict(tag=True, exif=False, held=False), '')
        self.feed('b_front', full=True)
        self.feed('b_detail')
        self.feed('b_back', full=True)
        self.s.finish()
        self.assertEqual([[r for _, r in g] for g in self.groups],
                         [['택','정면','세부','후면']]*2)
        self.assertEqual(self.groups[1][0][0], Path('b'))

    def test_exposure_change_after_long_pause(self):
        from unittest.mock import patch
        def analyze(path, shapes, views):
            front = path.name == 'first'
            shapes[path] = np.ones(40)
            views[path] = 30 if front else 10
            return 'top', np.full(3, 90. if front else 120.), front
        with patch('lite.analyze', analyze), patch('sort831.cropped', return_value=False), \
             patch('garment_profile.reconcile', side_effect=lambda s,p,f,**kw: f):
            for gap in (1, 31, 1800):
                self.s.times = {Path('first'):100, Path('second'):100+gap}
                self.s.add(Path('first'))
                self.s.add(Path('second'))
                self.s.finish()
        self.assertEqual(self.groups, [[(Path('first'),'정면'), (Path('second'),'후면')]]*3)

    def test_short_sleeves_avoid_local_warp_without_catalog(self):
        from PIL import Image
        import pre_sym
        from unittest.mock import patch
        mask = np.zeros((600, 400), np.uint8)
        mask[110:330, 50:370] = 255
        mask[330:510, 110:310] = 255
        pic = Image.fromarray(np.repeat(mask[:,:,None], 3, axis=2))
        with patch.object(pre_sym.studio, 'segment', return_value=(np.asarray(pic),mask,'top',True)), \
             patch.object(pre_sym, 'upper', side_effect=AssertionError('local warp')):
            aligned, note = pre_sym.fit(pic, 'top')
        self.assertIn('반팔', note)
        self.assertTrue(np.array_equal(np.asarray(aligned)[:, :380, 0], mask[:, 10:390]))

    def test_same_color_two_products(self):
        self.feed('test')
        for n in ('A', 'B'):
            self.feed(n+'1', held=True)
            self.feed(n+'2', full=True)
            self.feed(n+'3')
            self.feed(n+'4', full=True, front=True)
        self.s.finish()
        self.assertEqual([[r for _,r in g] for g in self.groups],
                         [['확인'], ['택','정면','세부','후면'], ['택','정면','세부','후면']])
        self.assertEqual([g[0][0].name for g in self.groups], ['test','A1','B1'])

    def test_no_back_before_code_change(self):
        self.feed('a', '품번 A')
        self.feed('front', full=True)
        self.feed('b', '품번 B')
        self.feed('close')
        self.feed('next', full=True)
        self.s.finish()
        self.assertEqual(self.groups, [[(Path('a'),'택'), (Path('front'),'정면')],
                                       [(Path('b'),'택'), (Path('close'),'세부'), (Path('next'),'정면')]])

    def test_same_code_or_unrelated_kind(self):
        self.feed('a', '품번 A')
        self.feed('front', full=True)
        self.feed('a2', '품번 A')
        self.feed('qr', 'QR other')
        self.feed('back', full=True)
        self.s.finish()
        self.assertEqual(len(self.groups), 1)
        self.assertEqual(self.groups[0][-1][1], '후면')


if __name__ == '__main__':
    unittest.main()
