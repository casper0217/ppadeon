import tempfile,sys,json
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from experiment65 import train,Image,np,cv

with tempfile.TemporaryDirectory() as folder:
    p=Path(folder)
    rows=[]
    for i in range(40):
        src=np.zeros((128,128,4),np.uint8)
        src[16:110,10:55+i,3]=255
        dst=src.copy()
        dst[:,:,3]=cv.blur(src[:,:,3],(3,3))
        names=[p/f'{i}_{j}.png' for j in range(2)]
        for im,name in zip((src,dst),names):Image.fromarray(im).save(name)
        rows.append(dict(group=str(i),base=str(names[0]),edited=str(names[1])))
    print(train(rows[:3],p/'small'));assert not (p/'small/alpha_candidate.npz').exists()
    print(train(rows,p/'full'));assert (p/'full/alpha_candidate.npz').exists()
    report=json.loads((p/'full/report.json').read_text(encoding='utf8'))
    assert not set(report['split']['reserved'])&set(report['metrics']) and not report['deployed']
    print(train(rows+[dict(rows[0],group='different')],p/'duplicate'))
    assert not (p/'duplicate/alpha_candidate.npz').exists()
    rows[0]['edited']=rows[0]['base']
    print(train(rows[:1],p/'same'))
    print('PASS')
