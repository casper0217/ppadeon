"""Inspect photos locally using the platform upload limits."""

import argparse
import json
import os
from io import BytesIO
from pathlib import Path

from PIL import Image, UnidentifiedImageError

MAX_BYTES = 12_000_000
MAX_PIXELS = 32_000_000
PHOTO_EXTENSIONS = {'.jpg', '.jpeg', '.png', '.webp', '.tif', '.tiff', '.heic', '.heif', '.gif', '.psd', '.dng', '.nef', '.arw', '.cr2', '.cr3', '.raw'}


def check_photo(path):
    try:
        with path.open('rb') as file:
            data = file.read(MAX_BYTES + 1)
        if len(data) > MAX_BYTES:
            return '사진은 12MB 이하로 올려 주세요.'
        with Image.open(BytesIO(data), formats=['JPEG', 'PNG']) as image:
            if image.width * image.height > MAX_PIXELS:
                return '사진 해상도가 너무 큽니다.'
            if getattr(image, 'is_animated', False):
                return '움직이는 이미지는 올릴 수 없습니다.'
            image.load()
    except (OSError, ValueError, SyntaxError, EOFError, Image.DecompressionBombError, UnidentifiedImageError):
        return '정상적인 JPG 또는 PNG 파일을 선택해 주세요.'
    return None


def check_folder(folder):
    root = folder.resolve(strict=True)
    if not root.is_dir():
        raise ValueError('검사할 경로가 폴더가 아닙니다.')
    failures, errors = [], []
    checked = 0

    def onerror(error):
        errors.append({'path': str(error.filename), 'reason': '폴더를 읽을 수 없습니다.'})

    for directory, subfolders, filenames in os.walk(root, followlinks=False, onerror=onerror):
        current = Path(directory)
        subfolders[:] = sorted(name for name in subfolders if not (current / name).is_symlink() and not (current / name).is_junction())
        for name in sorted(filenames):
            path = current / name
            if path.suffix.lower() not in PHOTO_EXTENSIONS or path.is_symlink():
                continue
            checked += 1
            reason = check_photo(path)
            if reason:
                failures.append({'path': path.relative_to(root).as_posix(), 'reason': reason})
    status = 'issues_found' if failures or errors else 'passed' if checked else 'no_images'
    return {'folder': str(root), 'status': status, 'checked': checked, 'passed': checked - len(failures), 'failed': len(failures), 'failures': failures, 'scanErrors': errors}


def main():
    parser = argparse.ArgumentParser(description='촬영 결과 폴더의 사진을 검사합니다.')
    parser.add_argument('folder', type=Path)
    args = parser.parse_args()
    try:
        result = check_folder(args.folder)
    except (OSError, ValueError) as error:
        parser.exit(1, f'{error}\n')
    print(json.dumps(result, ensure_ascii=False))
    return 0 if result['status'] == 'passed' else 1


if __name__ == '__main__':
    raise SystemExit(main())
