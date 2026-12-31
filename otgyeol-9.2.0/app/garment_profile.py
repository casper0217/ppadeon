"""Shared local evidence for classification and saved-PNG review."""
import cv2 as cv
import numpy as np
from PIL import Image
import landscape912

SIZE=(320,480)
FULL=('정면','후면')

def photo(path):
    with Image.open(path) as im:
        if im.width*im.height>65000000:raise ValueError('image size')
        im.draft('RGB',SIZE)
        return np.asarray(landscape912.upright(im).convert('RGB').resize(SIZE,Image.Resampling.BILINEAR))

def detect(rgb,mode):
    # Estimate the backdrop independently of studio.segment and classifier votes.
    a=cv.GaussianBlur(rgb,(5,5),0).astype('f')
    bg=np.median(a[16:45,55:265],axis=(0,1))
    if min(bg)<155:return None
    d=a-bg
    delta=np.max(abs(d-d.mean(2,keepdims=True)),axis=2)
    m=((d.mean(2)<-54)|(delta>19)).astype('uint8')
    # Narrow vertical rack poles can touch sleeves. Exclude the outer
    # strips and measure only components with a substantial central body.
    edge=25 if mode==0 else 38
    if mode==2:
        m=(((d.mean(2)<-21)&(d.mean(2)>-75))|((delta>10)&(d.mean(2)>-75))).astype('uint8')
    m[:,:edge]=0;m[:,-edge:]=0
    m=cv.morphologyEx(m,cv.MORPH_OPEN,np.ones((9,7),'uint8'))
    n,ids,stats,_=cv.connectedComponentsWithStats(m)
    if n<2:return None
    idx=1+stats[1:,4].argmax()
    x,y,w,h,area=stats[idx]
    z=ids==idx
    # Open-front garments may have a light lining separating their panels.
    for j,(x2,y2,w2,h2,n2) in enumerate(stats[1:],1):
        if j!=idx and n2>area*.52 and h2>.77*h and abs(y2-y)<.13*h and abs((x2+w2/2)+(x+w/2)-320)<35:
            z|=ids==j
            x,y,w,h=cv.boundingRect(z.astype('uint8'))
            area=z.sum()
            break
    if not (19<y and y+h<473 and 150<h and w>80 and
            area>15500 and area>.32*w*h and abs(x+w/2-160)<44):return None
    if (z[:,edge].sum()>h*.29 or z[:,-edge-1].sum()>h*.29):return None
    return z.astype('uint8')

def outline(rgb):
    for mode in range(3):
        m=detect(rgb,mode)
        if m is not None:return m

def describe(rgb,m):
    x,y,w,h=map(int,cv.boundingRect(m))
    if not w or not h:raise ValueError('empty')
    r=rgb[y:y+h,x:x+w]
    z=m[y:y+h,x:x+w]
    inside=cv.erode(z,np.ones((7,7),'uint8'),borderType=cv.BORDER_CONSTANT,borderValue=0)>0
    if inside.sum()<500:raise ValueError('small')
    g=cv.cvtColor(r,cv.COLOR_RGB2GRAY)
    tone=np.median(r[inside],axis=0)
    profile=[round(float(b.mean()),3) for b in np.array_split(z,12)]
    gap=z[int(h*.81):int(h*.92)].mean(0)
    # Central contrasting cords. Require two distinct thin sustained strokes.
    band=r[round(.08*h):round(.32*h),round(.34*w):round(.66*w)].astype('f')
    diff=band-tone
    line=(diff.mean(2)>46)|(np.ptp(diff,axis=2)>43)
    segments=cv.connectedComponentsWithStats(line.astype('uint8'))[2][1:]
    strands=sum(1 for _,_,sw,sh,n in segments if sh>.09*h and sw<.15*w and n/sh<.05*w)
    # Measure fully enclosed gaps separately from outside contour changes.
    padded=np.pad(z.astype('uint8'),1)
    _,_,regions,_=cv.connectedComponentsWithStats(1-padded)
    holes=sum(int(n) for x0,y0,ww,hh,n in regions[1:] if x0 and y0 and n>10)
    return dict(holes=round(holes/max(1,int(z.sum())),4),box=[x,y,w,h],rgb=tone.astype(int).tolist(),widths=profile,
        aspect=round(w/h,3),area=round(float(m.mean()),4),
        asymmetry=round(float(np.count_nonzero(z!=z[:,::-1])/z.sum()),4),
        gap=bool((gap[round(.4*w):round(.6*w)]<.15).any() and gap[round(.22*w)]>.85 and gap[round(.78*w)]>.85),
        cord=bool(strands>=2),texture=round(float(np.mean(cv.absdiff(g,cv.GaussianBlur(g,(9,9),0))[inside])),2))

def read(path):
    rgb=photo(path)
    mask=outline(rgb)
    return describe(rgb,mask) if mask is not None else {}

def observe(p,shot,ai=None):
    try:
        shot_rgb=photo(p)
        shot_mask=outline(shot_rgb)
        f=describe(shot_rgb,shot_mask) if shot_mask is not None else {}
        method='배경 대비'
        if not f and shot is not None:
            import studio
            with Image.open(p) as raw:
                raw.draft('RGB',(900,1300))
                rgb,m,k,_=studio.segment(landscape912.upright(raw).convert('RGB'))
            if k in ('top','bottom','long') and .08<m.mean()<.8:
                shot_rgb=cv.resize(rgb,SIZE,interpolation=cv.INTER_AREA)
                shot_mask=cv.resize(m,SIZE,interpolation=0)
                f=describe(shot_rgb,shot_mask)
                method='촬영 윤곽'
        rec={'source_method':method if f else '미확인','version':1,'source':f,'full':bool(shot is not None),'ai':dict(getattr(ai,'last_vote',{}))}
        if shot is not None:
            rec.update(kind=shot[0],front_hint=bool(shot[2]))
            try:
                import detail_check
                rec['landmarks']=detail_check.locate(shot_rgb,shot_mask,shot[0]) if shot_mask is not None else []
            except Exception as exc:
                rec['landmark_error']=type(exc).__name__
        return rec
    except Exception as exc:
        return dict(version=1,source={},ai={},error=type(exc).__name__)

def reconcile(session,p,shot,tag='',classify=True):
    if not hasattr(session,'garments'):session.garments={}
    rec=observe(p,shot,getattr(session,'ai84',None) if not tag else None)
    session.garments[p]=rec
    f=rec['source']
    if tag or not f or not classify:return shot
    if shot is not None:
        if shot[0]=='bottom' and f['cord'] and f['gap']:
            rec['front_hint']=True
            return shot[0],shot[1],True
        return shot
    # A visual vote alone cannot establish that the hem is in frame.
    vote=rec['ai'].get('full_ratio',0)
    if vote<.84 or rec['ai'].get('decision')=='DETAIL':return None
    x,y,w,h=f['box']
    if x<=38 or x+w>=282 or y<36 or y+h>457 or not .16<f['area']<.61:return None
    if f['gap'] and f['aspect']<.98:k='bottom'
    elif f['aspect']>=.87 and f['widths'][2]>.58 and min(f['widths'][4:8])>.46:k='top'
    else:return None
    rec.update(recovered=True,kind=k,front_hint=f['cord'])
    try:
        import detail_check
        rec['landmarks']=detail_check.collect(p,k)
    except Exception as exc:
        rec['landmark_error']=type(exc).__name__
    session.shapes[p]=np.array(f['widths'])*w/SIZE[0]
    session.flags[p]='전체컷 복구 후보 · 종류와 앞뒤 확인'
    return k,np.array(f['rgb'],float),bool(f['cord'])

def attach(session,p,item,role):
    rec=getattr(session,'garments',{}).pop(p,None)
    if rec is None and role in FULL:
        kind={'하의':'bottom','상의':'top','긴옷':'long','민소매':'vest'}.get(item['row'][0].split('_')[-1])
        rec=observe(p,(kind,None,role=='정면') if kind else None)
        rec.pop('front_hint',None)
        rec['role_source']='assigned'
    if rec is not None:
        rec['role']=role
        if role not in FULL:rec.pop('recovered',None)
        item['garment']=rec

def compare(f,g):
    warnings=[]
    if not f or not g:return warnings
    if np.linalg.norm(np.subtract(f['rgb'],g['rgb']))>48:
        warnings.append('원본 대비 원단 색상 차이')
    if abs(g['aspect']/f['aspect']-1)>.23:
        warnings.append('원본 대비 가로세로 비율 변화')
    if g['asymmetry']>max(.16,f['asymmetry']+.075):
        warnings.append('편집 후 좌우 윤곽 차이 증가')
    if f['gap'] and not g['gap'] and f['aspect']<.88:
        warnings.append('바짓단 사이 분리 확인')
    change=np.subtract(f['widths'],g['widths'])
    for a,b,title in [(1,4,'상단'),(4,8,'중앙'),(8,11,'하단')]:
        if np.median(change[a:b])>.18:
            warnings.append(title+' 원단 손실 의심')
        elif np.median(change[a:b])<-.21:
            warnings.append(title+' 배경 잔존 의심')
    if g.get('holes',0)>f.get('holes',0)+.012:
        warnings.append('원단 내부 투명 구멍 증가')
    if f['texture']>3 and g['texture']<.32*f['texture']:
        warnings.append('원단 무늬 또는 질감 약화')
    return warnings

def review(item,im):
    if item['row'][2] not in FULL:return []
    rec=item.get('garment')
    if not rec or not rec.get('source'):
        item['checks']['원본 대조']='기준 윤곽 부족'
        return []
    try:
        # Independently measure saved pixels and alpha, never a predicted role.
        thumb=np.asarray(im.convert('RGBA').resize(SIZE,Image.Resampling.LANCZOS))
        g=describe(thumb[:,:,:3],(thumb[:,:,3]>127).astype('uint8'))
        warnings=compare(rec['source'],g)
        if rec.get('kind') in ('top','vest','long'):
            warnings=[m for m in warnings if m!='바짓단 사이 분리 확인']
        rec['output']=g
        if rec.get('kind')=='bottom' and rec['source']['cord'] and not g['cord']:
            warnings.append('허리끈 후보 보존 확인')
        item['checks']['원본 대조']='경고' if warnings else '통과'
    except Exception as exc:
        item['checks']['원본 대조']='판정 불가'
        warnings=['원본 대조 불가 · '+type(exc).__name__]
    rec['alerts']=warnings
    return warnings

def group_checks(items):
    by={}
    for i in items:
        rec=i.get('garment',{})
        rec['pair_alerts']=[]
        if i['row'][2] in FULL and rec.get('source'):by.setdefault(i['row'][0],[]).append(i)
    for pair in by.values():
        if len(pair)!=2 or any(i.get('classification_decision')=='리버서블' for i in pair):continue
        a,b=[i['garment'] for i in pair]
        u,v=a['source'],b['source']
        alerts=[]
        if np.linalg.norm(np.subtract(u['rgb'],v['rgb']))>65 or abs(u['aspect']/v['aspect']-1)>.32:
            alerts.append('앞뒤 색상·비율 불일치 · 제품 혼입 확인')
        for r in (a,b):
            if r.get('kind')=='bottom' and r['role']=='후면' and r['source']['cord'] and not (u['cord'] and v['cord']):
                alerts.append('후면에 허리끈 후보 · 촬영 방향 확인')
        for r in (a,b):r['pair_alerts']=alerts

def report(root,items):
    import csv,io,qa
    text=io.StringIO(newline='')
    w=csv.writer(text)
    w.writerow(['제품','사진','분류','의류 종류','원본 분석 기준','AI 참고 사진 중 전체컷 비율','전체컷 복구','원본 RGB','원본 좌우차','결과 좌우차','원본 대조','확인 사유','디테일 후보','재편집 시도','복원 채택','디테일 검수'])
    def clean(s):return "'"+s if s.startswith(('=','+','-','@','\t','\r')) else s
    for i in items:
        g,n,role,_,flag=i['row']
        r=i.get('garment',{})
        f=r.get('source',{})
        result=r.get('output',{})
        from collections import Counter
        details=i.get('detail_review',{})
        alerts=r.get('pair_alerts',[])+r.get('alerts',[])+details.get('warnings',[])
        labels=Counter(v['label'] for v in r.get('landmarks',[]))
        candidates=' / '.join(f'{k} {n}' for k,n in labels.items())
        kind={'bottom':'하의','vest':'민소매','long':'긴옷','top':'상의'}.get(r.get('kind'),'')
        w.writerow([clean(g),clean(n),role,kind,r.get('source_method',''),r.get('ai',{}).get('full_ratio',''),'후보' if r.get('recovered') else '',
                    ' '.join(map(str,f.get('rgb',[]))),f.get('asymmetry',''),result.get('asymmetry',''),
                    i['checks'].get('원본 대조','미실시'),clean(' / '.join(filter(None,[flag]+alerts))),candidates,
                    details.get('attempts',''),' / '.join(details.get('events',[])),details.get('status','미실시')])
    qa.atomic(root/'의류분석.csv','\ufeff'+text.getvalue())

