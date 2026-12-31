import numpy as np, cv2 as cv
from PIL import Image
import parts_retry as pr
def check():
 raw=np.full((200,300,4),255,np.uint8)
 dy=np.float32(np.indices((200,300))[0]*.09)
 cv.rectangle(raw,(88,55),(211,158),(0,0,0,255),3)
 assert pr.detail_at_risk(raw,dy)
 assert not pr.detail_at_risk(raw,dy*0)
 raw[:]=255
 cv.putText(raw,'BRAND',(40,105),cv.FONT_HERSHEY_SIMPLEX,1.6,(0,0,0,255),3)
 raw[:,:,3]=255
 assert pr.detail_at_risk(raw,dy)
 i=dict(garment={'kind':'top'},row=['shirt','1.jpg','정면','성공',''])
 im=Image.new('RGBA',(1000,1400))
 assert pr.retry(im,i) is im
 im.paste((25,25,25,255),(70,200,930,1200))
 assert pr.retry(im,i) is im
 for f in ['manual_change','edit_failed','inspection_error','parts_retry']:
  assert pr.retry(im,dict(i,**{f:True})) is im
 print('PASS pocket, lettering, rigid shift, unchanged, failure and manual protection')
if __name__=='__main__':check()
