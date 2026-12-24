from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from agent.photo_check import check_folder


class FolderCheckTests(TestCase):
    def test_folder_reports_invalid_photos(self):
        with TemporaryDirectory() as directory:
            root = Path(directory)
            folder = root / '니트'
            folder.mkdir()
            Image.new('RGB', (20, 30)).save(folder / '정면.png')
            (folder / '후면.jpg').write_bytes(b'broken')
            (folder / 'notes.txt').write_text('ignore')
            result = check_folder(root)
            self.assertEqual(result['status'], 'issues_found')
            self.assertEqual((result['checked'], result['passed'], result['failed']), (2, 1, 1))
            self.assertEqual(result['failures'][0]['path'], '니트/후면.jpg')

    def test_empty_folder_is_distinct_from_pass(self):
        with TemporaryDirectory() as directory:
            self.assertEqual(check_folder(Path(directory))['status'], 'no_images')
