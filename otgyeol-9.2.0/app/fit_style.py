import sys,pathlib;sys.path.insert(0,str(pathlib.Path(__file__).parent))
from demuze import *
import sys,zipfile
groups={'long':[1,6,7,12,13,18,143,149,150,156],'top':[19,25,26,27,33,34,35,41,42,43,48,49,50,55],'bottom':[64,68,70,74,76,80,82,86,88,91,93,96,98,101,103,106,108,111,113,118,119,124,125,129,131,135]}
groups['bottom']=sorted(set(groups['bottom']))
z=zipfile.ZipFile(sys.argv[1]);data={}
for k,ids in groups.items():
 vals=[]
 for n in ids:
  im=Image.open(z.open(f'{n:04}.jpg'));im.draft('RGB',(500,750))
  a=np.asarray(im.resize((500,750))).astype(float)
  vals.append(features(abs(a-233).max(2)>14))
 data[k]=np.median(vals,0).tolist()
 print(k,len(vals),data[k])
Path(__file__).with_name('style.json').write_text(json.dumps(data))
