"""Local-only camera metadata and label recognition."""
import os, re, subprocess, tempfile
from datetime import datetime
from pathlib import Path
import cv2 as cv
import numpy as np
from PIL import Image, ImageOps

OCR = r"""
$ErrorActionPreference='Stop'
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$as=[System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object { $_.Name -eq 'AsTask' -and $_.IsGenericMethod -and $_.GetParameters().Count -eq 1 } | Select-Object -First 1
function Resolve-OcrTask($task,$type) {
    $as.MakeGenericMethod($type).Invoke($null,@($task)).GetAwaiter().GetResult()
}
$file=Resolve-OcrTask ([Windows.Storage.StorageFile,Windows.Storage,ContentType=WindowsRuntime]::GetFileFromPathAsync($env:OT_LABEL)) ([Windows.Storage.StorageFile])
$stream=Resolve-OcrTask ($file.OpenReadAsync()) ([Windows.Storage.Streams.IRandomAccessStreamWithContentType,Windows.Storage.Streams,ContentType=WindowsRuntime])
$decoder=Resolve-OcrTask ([Windows.Graphics.Imaging.BitmapDecoder,Windows.Graphics.Imaging,ContentType=WindowsRuntime]::CreateAsync($stream)) ([Windows.Graphics.Imaging.BitmapDecoder])
$bmp=Resolve-OcrTask ($decoder.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap,Windows.Graphics.Imaging,ContentType=WindowsRuntime])
$engine=[Windows.Media.Ocr.OcrEngine,Windows.Foundation,ContentType=WindowsRuntime]::TryCreateFromUserProfileLanguages()
$result=Resolve-OcrTask ($engine.RecognizeAsync($bmp)) ([Windows.Media.Ocr.OcrResult,Windows.Foundation,ContentType=WindowsRuntime])
[Console]::OutputEncoding=[Text.Encoding]::UTF8
$result.Lines | ForEach-Object { $_.Text }
"""

def read_text(gray):
    with tempfile.TemporaryDirectory() as tmp:
        path=Path(tmp)/'label.png'
        cv.imencode('.png',gray)[1].tofile(str(path))
        exe=Path(os.environ['SystemRoot'])/'System32/WindowsPowerShell/v1.0/powershell.exe'
        return subprocess.run([str(exe),'-NoProfile','-NonInteractive','-Command',OCR],
            env=dict(os.environ,OT_LABEL=str(path)),capture_output=True,timeout=6,
            creationflags=subprocess.CREATE_NO_WINDOW,check=True).stdout.decode('utf8','replace')

def label(gray,log):
    # Look for repeated character-sized strokes in either orientation.
    edge=cv.Canny(gray,65,160)
    boxes=cv.connectedComponentsWithStats(edge,8)[2][1:]
    chars=boxes[(boxes[:,2]>=3)&(boxes[:,2]<90)&(boxes[:,3]>=5)&(boxes[:,3]<90)]
    if len(chars)<8 and len(boxes)<35:return ''
    if len(boxes)<12000:
        try:
            code=cv.QRCodeDetector().detectAndDecode(gray)[0]
            if code:return 'QR '+re.sub(r'[^a-zA-Z0-9가-힣._/-]','_',code[:64])
        except cv.error:pass
        try:
            code=cv.barcode_BarcodeDetector().detectAndDecode(gray)[0]
            if code:return '바코드 '+code[:48]
        except (AttributeError,cv.error):pass
    if len(chars)<8:return ''
    try:text=read_text(gray).upper()
    except (OSError,subprocess.SubprocessError,KeyError):
        log('택 문자 인식 불가 · 이미지와 촬영 흐름으로 분류')
        return ''
    compact=re.sub(r'\s+','',text)
    sku=re.search(r'(?:품\s*번|상품코드|STYLE|SKU|ITEM)\s*(?:NO\.?)?\s*[:#.-]?\s*([A-Z0-9][A-Z0-9_-]{3,26})',text)
    if sku:return '품번 '+sku[1]
    if re.search(r'세탁|취급상|혼용률|섬유의|제조국|제조자|제조년|원산지|품질표시|소재명|MADEIN|POLYESTER|COTTON|DONOTWASH|HANDWASH|DRYCLEAN|\d{2,3}%|판매가|소비자가',compact):
        return '의류택'
    if len(re.findall(r'[A-Z가-힣0-9]{3,}',text))>=4 and len(text.splitlines())>=3:
        return '문자택 후보'
    return ''

def inspect(path,log):
    stamp=zoom=None
    with Image.open(path) as im:
        if im.width*im.height>65000000:return None,None,''
        try:
            ex=im.getexif().get_ifd(34665)
            zoom=float(ex.get(37386,0)) or None
            stamp=datetime.strptime(ex[36867],'%Y:%m:%d %H:%M:%S')
        except (ValueError,TypeError,KeyError,ZeroDivisionError,OverflowError):pass
        im.draft('RGB',(800,800))
        im.thumbnail((1440,1440))
        gray=np.asarray(__import__('landscape912').upright(im).convert('L'))
        # Temporary care-label fallback for a hand holding a pale label.
        result=label(gray,log)
        if result in ('','문자택 후보'):
            rgb=np.asarray(im.convert('RGB').resize((240,240)),dtype=np.int16)
            r,g,b=rgb.transpose(2,0,1)
            hand=(r>105)&(r>g+10)&(g>b+4)&(r>b+23)
            pale=(rgb.min(2)>148)&(np.ptp(rgb,axis=2)<50)
            near=cv.dilate(hand.astype('uint8'),np.ones((43,43),np.uint8))
            if .025<hand.mean()<.45 and (near & pale)[40:200,40:200].sum()>45:
                # Warm wood, cloth and studio paper can satisfy the skin/paper test.
                # Require compact high-contrast strokes on a pale region as well.
                g=cv.cvtColor(rgb.astype('uint8'),cv.COLOR_RGB2GRAY)
                ink=(cv.morphologyEx(g,cv.MORPH_BLACKHAT,np.ones((5,5),'uint8'))>40)
                text=cv.boxFilter(ink.astype('float32'),-1,(27,27))
                light=cv.boxFilter(pale.astype('float32'),-1,(27,27))
                strokes=cv.connectedComponentsWithStats(ink.astype('uint8'))[2][1:]
                marks=np.zeros_like(g,dtype='float32')
                for x,y,w,h,n in strokes:
                    if 1<=w<=14 and 2<=h<=14 and n>=3:
                        marks[y+h//2,x+w//2]=1
                count=cv.boxFilter(marks,-1,(41,41),normalize=False)
                if ((text>.055)&(count>=18)&(light>.48)&(near>0))[40:200,40:200].sum()>50:
                    result='세탁택 후보'
    return stamp,zoom,result
