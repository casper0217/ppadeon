"""Rebase the local training index after extraction or relocation."""
import msvcrt,os,shutil,sys
from pathlib import Path
from store910 import SHARED,LEARNING,MODELS
from track65 import load,dump,signature,sha

ROOT=SHARED.parent
def initialize():
    with (LEARNING/'lock').open('a+b') as lock:
        lock.seek(0)
        msvcrt.locking(lock.fileno(),msvcrt.LK_LOCK,1)
        state=LEARNING/'location.json'
        info=load(state)
        old=Path(info['root'])
        for name,size in info['models'].items():
            if (MODELS/name).stat().st_size!=size:raise ValueError('모델 파일 크기 확인 · '+name)
        if old==ROOT:return
        def rebase(value):
            path=Path(value)
            if not path.is_relative_to(old):return value
            new=(ROOT/path.relative_to(old)).resolve()
            if not new.is_relative_to(ROOT):raise ValueError('이동 경로 확인')
            return str(new)
        rows=load(LEARNING/'list.json')
        sets=load(LEARNING/'sets.json')
        for r in [*sets.values(),*rows]:
            for k in ('original','base','edited','initial','output','restorePsd'):
                if r.get(k):r[k]=rebase(r[k])
            if not r.get('deferred'):
                for k in ('base','original','edited'):
                    if r.get(k) and Path(r[k]).is_relative_to(SHARED) and not Path(r[k]).is_file():
                        raise FileNotFoundError(r[k])
            if r.pop('prepareOutput',False):
                p=Path(r['output'])
                if not p.resolve().is_relative_to(ROOT/'검수사진'):raise ValueError('작업 경로 확인')
                p.parent.mkdir(parents=True,exist_ok=True)
                if not p.exists():
                    tmp=p.with_suffix('.restore')
                    shutil.copyfile(r['base'],tmp)
                    if sha(tmp)!=r['baseHash']:raise ValueError('복사 검증 실패 · '+p.name)
                    tmp.rename(p)
                if sha(p)==r['baseHash']:r['sig']=signature(p)
                else:r['sig']=[0,0]
        dump(LEARNING/'sets.json',sets)
        dump(LEARNING/'list.json',rows)
        info['root']=str(ROOT)
        dump(state,info)
if __name__=='__main__':
    try:initialize()
    except Exception as exc:
        print('이동 자료 확인 필요 · '+str(exc),file=sys.stderr)
        sys.exit(1)
