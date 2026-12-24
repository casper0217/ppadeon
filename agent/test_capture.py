"""Regression tests with generated images and isolated output folders."""
import csv
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from PIL import Image, ImageDraw

app = Path(__file__).resolve().parents[1] / "otgyeol/app"
sys.path.insert(0, str(app))
from matting import adaptive581, edge58
from garment_export import write_psd, save_jpg
from capture.review import corrected


class CaptureTests(unittest.TestCase):
    def test_mask_and_exports(self):
        image = Image.new("RGBA", (200, 300), (235, 235, 235, 0))
        ImageDraw.Draw(image).ellipse((40, 30, 160, 270), fill=(20, 40, 80, 255))
        old = edge58(image)[0]
        audit = {}
        result, counts = adaptive581(image, old, audit)
        self.assertEqual(image.convert("RGB").tobytes(), result.convert("RGB").tobytes())
        self.assertEqual(sum(counts[:2]), sum(counts[2:]))
        self.assertGreater(audit["band"], 0)
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "test.psd"
            write_psd(path, result)
            with Image.open(path) as ps:
                self.assertEqual(ps.tobytes(), result.tobytes())
            with Image.open(save_jpg(path, result)) as jpg:
                self.assertEqual(jpg.size, image.size)
                self.assertEqual(jpg.getpixel((0, 0)), (255, 255, 255))

    def test_manual_groups(self):
        with TemporaryDirectory() as tmp:
            base = Path(tmp)
            folder = base / "001_상의" / "원본"
            folder.mkdir(parents=True)
            with (base / "분류표.csv").open("w", encoding="utf-8-sig", newline="") as f:
                w = csv.writer(f)
                w.writerow(["제품 폴더", "원본 파일", "유형 추정", "수정 그룹"])
                for name, group in [("a.jpg",1),("b.jpg",2),("c.jpg",1)]:
                    Image.new("RGB", (10, 10)).save(folder/name)
                    w.writerow(["001_상의",name,"세부",group])
            self.assertEqual(list(map(len,corrected(base))),[2,1])

    def test_stop_and_sort(self):
        with TemporaryDirectory() as tmp:
            for mode in [[], ["--sort-only"]]:
                dest = Path(tmp) / str(len(mode))
                source = Path(tmp) / "input"
                source.mkdir(exist_ok=True)
                subprocess.run([sys.executable, "-B", str(app/"tether.py"),
                                str(source), str(dest), *mode],
                               input=b"stop\n" if not mode else b"", check=True, timeout=45)
                self.assertTrue(list(dest.glob("*/작업기록.txt")))


if __name__ == "__main__":
    unittest.main()
