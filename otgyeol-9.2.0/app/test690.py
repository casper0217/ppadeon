from pathlib import Path
import sys
sys.path.insert(0,'app')
import review66 as r, numpy as np
from PIL import Image
for kind,left in [('하의',220),('상의',135)]:
 ref=np.zeros((720,480),bool)
 ref[110:620,85:395]=True
 ref[310:,left:left+40]=False
 photo=Image.fromarray(np.where(ref[:,:,None],np.array([55,49,38]),np.array([210,210,210])).astype('uint8'))
 image=photo.convert('RGBA')
 mask=ref.copy()
 mask[310:365,left:left+40]=True
 image.putalpha(Image.fromarray(mask.astype('uint8')*255))
 target=r.openings(photo,image,ref,kind)
 assert target is not None and not (target&ref).any()
 fixed=image.copy()
 fixed.paste((0,0,0,0),mask=Image.fromarray(target.astype('uint8')*255))
 assert r.score(fixed,ref)[1]<r.score(image,ref)[1]
 assert r.openings(photo,fixed,ref,kind) is None
 assert r.openings(Image.new('RGB',photo.size,'white'),image,ref,kind) is None
 print(kind,'PASS',target.sum())
