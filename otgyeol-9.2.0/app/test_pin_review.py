from pathlib import Path
import sys
from PIL import Image,ImageDraw
import pin_review as pr,control6,review_axes
def create(bg):
 return Image.new('RGBA',(1000,500),(bg,bg,bg,255))
def grade(issues,**kwargs):
 i=dict(row=['group','image','정면','성공',''],issues=issues,checks={'프레임':'통과','원본 대조':'통과'},detail_review={'status':'유지'},note='밝은 테두리 300픽셀 보정 확인 · 8.2 경계 보정 1100픽셀',**kwargs)
 return control6.grade(i,[])
warnings=['핀 후보 (500, 250)','핀 후보 확인 (501, 250)']
for bg in (14,86,195):
 im=create(bg)
 ImageDraw.Draw(im).ellipse((497,247,503,253),fill='white')
 points=pr.assess(im,warnings)
 assert len(points)==1 and grade(points)=='확인 필요',points
im=create(20)
ImageDraw.Draw(im).line((480,250,520,250),fill='white',width=4)
weak=pr.assess(im,warnings)
assert len(weak)==1 and grade(weak)=='주의',weak
for issue in ['원단 손실 의심','고리 잔존 의심','자동 검사 오류','핀 후보 (1, 1)','목선 직선 합성 경계 의심','외곽 파임 (120, 200)']:
 assert grade(weak+[issue])=='확인 필요'
assert grade(weak+['투명 결과'])=='편집 실패'
assert grade([])=='정상'
assert grade([],review66={'changed':True})=='주의'
assert grade([],inspection_error='오류')=='확인 필요'
print('PASS bright pins, weak ridge, duplicate, independent defects, failure, routine history')
