from pathlib import Path
import sys
import cv2 as cv
import numpy as np
from PIL import Image
import detail_audit as m,control6,review_axes
def grade(issues,**kwargs):
 i=dict(row=['그레이_상의','sample.jpg','정면','성공',''],issues=issues,source='x',checks={'프레임':'통과','원본 대조':'통과'},detail_review={'status':'유지'},note='밝은 테두리 300픽셀 보정 확인',outputs={'preview':dict(sha256='abc',state='성공')},pre_symmetry=True,**kwargs)
 return i
def check():
 h,w=1600,1100
 pic=np.full((h,w,3),240,np.uint8)
 pic[240:1300,100:1000]=[130,65,70]
 alpha=np.zeros((h,w),np.uint8);alpha[240:1300,100:1000]=255
 rgba=np.dstack((pic,alpha))
 assert not m.side_loss(pic,alpha)
 bad=alpha.copy();bad[600:800,100:144]=0
 assert m.side_loss(pic,bad)
 assert m.neckline(pic,rgba,alpha,'top')['collar']
 bad=alpha.copy();bad[100:240,545:555]=255
 assert not m.neckline(pic,rgba,bad,'top')['collar']
 new=rgba.copy();new[281:360,420:700,:3]=10
 assert not m.neckline(pic,new,alpha,'top')['same_line']
 assert m.neckline(new[:,:,:3],new,alpha,'top')['same_line']
 src=pic.copy()
 cv.circle(src,(550,770),22,(240,230,225),-1)
 cv.line(src,(390,840),(590,840),(8,8,8),12)
 assert len(m.hardware(src,rgba))==2
 assert not m.hardware(pic,rgba)
 src=pic.copy();bad=alpha.copy();bad[700:724,465:486]=0
 src[700:724:2,465:486]+=28
 assert len(m.internal(src,bad))==1
 src[700:724,465:486]=240
 assert not m.internal(src,bad)
 assert control6.grade(grade([]),[])=='정상'
 issue='목선 직선 합성 경계 의심'
 rec=dict(verified=True,same_line=True,edits=[],warnings=[])
 i=grade([issue],aligned_check=rec)
 m.reconcile(i);assert control6.grade(i,[])=='확인 필요'
 m.bind(i);m.reconcile(i);assert control6.grade(i,[])=='주의'
 for critical in ('원단 내부 투명 구멍 증가','엄지 고리 손실','API 정밀검수 · 불일치','지퍼 고리 끊김 의심','목 안쪽 철사 직접 확인','자동 검사 오류'):
  i=grade([issue,critical],aligned_check=rec.copy())
  m.reconcile(i)
  assert control6.grade(i,[])=='확인 필요' and critical in i['issues']
 for field in ('manual_change','inspection_error'):
  i=grade([issue],aligned_check=rec.copy(),**{field:'확인'})
  m.reconcile(i);assert issue in i['issues']
 i=grade([issue],aligned_check=rec.copy(),edit_failed=True)
 m.reconcile(i);assert control6.grade(i,[])=='편집 실패'
 i=grade([issue],aligned_check=rec.copy())
 i['outputs']['preview']['sha256']='other'
 m.reconcile(i);assert issue in i['issues']
 print('PASS sleeve, wire, seam, accessory, openings, grade and guard tests')
if __name__=='__main__':check()
