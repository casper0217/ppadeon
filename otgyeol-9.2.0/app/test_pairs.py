import sys
from pathlib import Path
from datetime import datetime,timedelta
from unittest.mock import patch
import numpy as np
import lite,qa,control6
def check(seconds,shift,delta,peak=3):
    session=lite.Session(Path('.'),lambda x:None)
    session.live=True
    session.dispatch=lambda *args:None
    session.product_folder=lambda n:Path(str(n))
    def analyze(p,s,v):
        i=int(p.stem)
        s[p]= .3+np.tile([-1,1],6)*shift*i
        v[p]=peak if i else 95
        return 'top',np.ones(3)*(100+delta*i),True
    def inspect(p,log):
        return datetime(2026,1,1)+timedelta(seconds=seconds*int(p.stem)),None,''
    with (patch.object(lite,'analyze',analyze), patch.object(lite.tether_tags,'inspect',inspect),
          patch('landscape912.detect',return_value=None), patch('sort831.cropped',return_value=False)):
        session.add(Path('0.jpg'))
        session.add(Path('1.jpg'))
    return session.number,session.rows[-1][1],session.flags
n,r,f=check(45,.065,35)
assert n==0 and r=='후면' and f
assert check(600,.065,35)[0]==1
assert check(45,.15,35)[0]==1
assert check(45,.065,35,90)[0]==1
assert check(45,.02,1,90)[2]
assert control6.grade(dict(row=['','','','성공',next(iter(f.values()))],checks={}),[])=='확인 필요'
with patch.object(qa,'capture_time',lambda p:{'b':None,'a':2,'c':1}[p.name]):
    assert [p.name for p in qa.ordered_files({Path(p):(1,i) for i,p in enumerate('abc')},print)]==list('cba')
print('7 checks passed')

