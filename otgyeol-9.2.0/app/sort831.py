from PIL import Image,ImageOps
import numpy as np

def framing(path):
    with Image.open(path) as im:
        im.draft('RGB',(140,210))
        a=np.asarray(__import__('landscape912').upright(im).convert('RGB').resize((120,180)),dtype=float)
    # On a light studio sweep the centre of both margins must clear the garment.
    strips=[a[:9,18:102],a[-9:,18:102]]
    light=np.percentile(a[::3,::3].mean(2),93)
    limit=max(150,min(196,light-38))
    return [round(float(((s.mean(2)<limit)|(np.ptp(s,axis=2)>48)).mean()),3) for s in strips]


def cropped(path):
    top,bottom=framing(path)
    return top>.57 or bottom>.32

def classify(paths,session,analyze,inspect,stop):
    records=[]
    tag_hints={}
    for i,p in enumerate(paths):
        if stop():break
        session.log(f'분석 {i+1}/{len(paths)} · {p.name}')
        try:
            _,_,tag=inspect(p,session.log)
        except Exception:tag=''
        if tag=='세탁택 후보':tag_hints[p]=tag
        if tag and tag not in ('문자택 후보','세탁택 후보'):
            session.flags[p]=tag
            records.append((p,'택'))
            continue
        try:
            shot=None if cropped(p) else analyze(p,session.shapes,session.live_views)
        except Exception:
            session.flags[p]='분석 불가 · 원본 확인'
            records.append((p,'확인'))
            continue
        if hasattr(session,'ai84') and not tag:shot=session.ai84.check(p,shot,session.flags)
        import garment_profile
        shot=garment_profile.reconcile(session,p,shot,tag)
        if shot is not None:
            session.shots[p]=shot
            records.append((p,'전체'))
        else:
            records.append((p,'택' if tag else '세부'))
    groups=group(records,session)
    if not records or len(records)!=len(paths):return groups
    tags=sum(r=='택' for _,r in records)
    if session.shots and not (tags>=2 and len(groups)==1):return groups
    import landscape912
    class Replay(type(session)):
        def finish(self):
            self.flush_labels()
            if self.rows:
                self.groups.append((self.anchor,self.rows))
                if self.live_name:self.names[self.rows[0][0]]=self.live_name
                self.rows=[]
                self.live_name=self.anchor=None
                self.current_turn=0
    trial=Replay(session.root,session.log)
    trial.live=False
    trial.groups=[]
    trial.names={}
    trial.shots={}
    session.log('전체컷 부족 · 테더 판정으로 다시 분석')
    for path,role in records:
        if stop():return []
        if role=='확인':return groups
        try:info=landscape912.detect(path)
        except Exception as exc:
            session.log('재분석 보류 · '+str(exc))
            return groups
        if info is None or info.get('empty'):return groups
        tag=session.flags.get(path,'') if role=='택' else ''
        if not info.get('angle') and info.get('held'):tag=tag_hints.get(path,tag)
        landscape912.handle(trial,path,info,tag if tag!='문자택 후보' else '')
        if trial.rows and trial.rows[-1][0]==path and trial.rows[-1][1] in ('정면','후면'):
            trial.shots[path]=trial.anchor
    trial.finish()
    full=set(trial.shots)
    if not full or not set(session.shots).issubset(full):return groups
    if session.shots and len(trial.groups)<=len(groups):return groups
    if [p for _,rows in trial.groups for p,_ in rows]!=list(paths):return groups
    if getattr(session,'catalog',None) and any(p in session.catalog.readings and (j or role!='택')
            for _,rs in trial.groups for j,(p,role) in enumerate(rs)):
        return groups
    session.shots.update(trial.shots)
    session.turns.update(trial.turns)
    for path,role in records:
        if session.flags.get(path)=='전체컷 없음 · 세부만 보관':session.flags.pop(path)
    session.flags.update(trial.flags)
    session.batch_names=trial.names
    session.log(f'테더 재분석 적용 · 전체컷 {len(full)}장 · {len(trial.groups)}개 폴더')
    return trial.groups

def center_detail(path):
    with Image.open(path) as im:
        im.draft('RGB',(320,480))
        a=np.asarray(__import__('landscape912').upright(im).convert('L').resize((320,480)),float)
    return np.abs(np.diff(a[140:360,135:185],axis=1)).mean()

def group(records,s):
    groups=[]
    anchor=None
    rows=[]
    first=None
    paired=False
    codes=set()
    for p,role in records:
        code=s.flags.get(p,'') if role=='택' else ''
        if code.startswith(('품번 ','바코드 ','QR ')):
            if (getattr(s,'catalog',None) and p in s.catalog.readings and rows) or (codes and code not in codes) or (paired and code not in codes):
                groups.append((anchor,rows))
                rows=[];anchor=first=None;paired=False;codes=set()
            codes.add(code)
        if role=='전체':
            k,c,front=s.shots[p]
            same=False
            if first and not paired:
                old,ref,was_front=anchor
                delta=c-ref
                hue=np.linalg.norm(delta-delta.mean())
                distance=np.linalg.norm(delta)
                shape=np.mean(abs(s.shapes[p]-s.shapes[first]))
                details=sum(v=='세부' for _,v in rows)
                same=(old==k and hue<26 and distance<65 and shape<.135
                      and (details>0 or front!=was_front or (shape<.04 and distance<16)))
                if hasattr(s,'ai84'):
                    same=s.ai84.pair(first,p,same,old==k and hue<14 and distance<40 and shape<.065 and details>0,s.flags)
            if same:
                paired=True
                role='후면'
                reverse=front and not was_front
                if front==was_front and k!='bottom':
                    reverse=center_detail(p)>1.5*center_detail(first)+.3
                profiles=getattr(s,'garments',{})
                def drawstring(path):
                    e=profiles.get(path,{}).get('source',{})
                    return e.get('cord') and e.get('gap')
                strong_back_first=(k=='bottom' and drawstring(p) and not drawstring(first)
                                   and profiles.get(first,{}).get('source',{}).get('gap'))
                if strong_back_first:
                    s.flags[p]='허리끈 단서로 앞뒤 교환 · 방향 확인'
                if strong_back_first or (reverse and k!='bottom'):
                    rows=[(q,'후면' if q==first else v) for q,v in rows]
                    role='정면'
                if front==was_front and not strong_back_first:
                    s.flags[p]='앞뒤 단서 유사 · 촬영 순서 확인'
            else:
                if first:
                    groups.append((anchor,rows))
                    rows=[];codes=set()
                first=p;anchor=s.shots[p];paired=False
                role='정면'
                if not front and k!='bottom':s.flags[p]='앞뒤 방향 확인'
        rows.append((p,role))
    if rows:groups.append((anchor,rows))
    for a,rs in groups:
        if a is None:
            for p,v in rs:
                if v=='세부':s.flags[p]='전체컷 없음 · 세부만 보관'
    return groups

