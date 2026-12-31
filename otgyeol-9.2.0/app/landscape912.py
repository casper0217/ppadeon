# Landscape tether captures on a bright studio backdrop.
from pathlib import Path
from PIL import Image,ImageOps
import cv2 as cv
import numpy as np

def marker(p):
    return p.parent.parent/'촬영방향'/(p.name+'.txt')

def upright(im,*args,**kw):
    name=getattr(im,'filename','')
    pic=ImageOps.exif_transpose(im,*args,**kw)
    if name and pic is not None and pic.width>pic.height:
        p=Path(name)
        if p.parent.name=='원본' and marker(p).is_file():
            angle=marker(p).read_text('ascii').strip()
            if angle in ('90','270'):return pic.transpose(Image.Transpose.ROTATE_90 if angle=='90' else Image.Transpose.ROTATE_270)
    return pic

def detect(p, threshold=155):
    with Image.open(p) as im:
        ex=im.getexif().get(274,1)
        if im.width*im.height>65000000 or not 1.09<im.width/im.height<1.75 or ex not in (1,6,8):return None
        im.draft('RGB',(360,240))
        a=np.array(im.convert('RGB').resize((360,240)).transpose(Image.Transpose.ROTATE_90))
    if ex==6:a=a[::-1,::-1].copy()
    g=cv.cvtColor(a,cv.COLOR_RGB2GRAY)
    count,lab,stats,_=cv.connectedComponentsWithStats((g<threshold).astype('uint8'))
    if np.percentile(g,1)>185 and g.std()>5:
        edge=cv.Canny(cv.equalizeHist(g),45,110)
        lines=cv.HoughLinesP(edge,1,np.pi/180,26,minLineLength=42,maxLineGap=7)
        if lines is not None:
            slopes=[(v-u)/(b-a) for a,u,b,v in lines.reshape(-1,4) if abs(b-a)>35]
            if any(abs(r)<.22 for r in slopes) and any(.25<abs(r)<.9 for r in slopes):
                return dict(empty=True)
    if count<=1:return {}
    j=1+stats[1:,4].argmax()
    x,y,w,h,n=map(int,stats[j])
    if y>12 and y+h>=346 and x>=2 and x+w<=240:
        _,alt,boxes,_=cv.connectedComponentsWithStats((g<130).astype('uint8'))
        if len(boxes)>1:
            idx=1+boxes[1:,4].argmax()
            if boxes[idx,4]>.7*n and boxes[idx,1]+boxes[idx,3]<340:
                lab,j=alt,idx
                x,y,w,h,n=map(int,boxes[idx])
    if not (x>=2 and x+w<=238 and y>=14 and y+h<=346 and 125<h<320 and 90<w and .63<w/h<1.45 and n>.36*w*h):
        r=a[:,:,0].astype(float)
        hand=((r-a[:,:,2]>30)&(r>110)&(r>a[:,:,1]+8)).mean()
        tag=hand>.045 and (g>150).mean()>.003
        # Warm fabric alone often triggers the broad skin test. Look for a
        # hand beside contrasting label detail in a close-up.
        held=False
        if ex in (6,8) and tag:
            red,green,blue=a.astype(np.int16).transpose(2,0,1)
            skin=(red>100)&(red>green+18)&(green>blue-4)&((red-green)>1.25*(green-blue))
            if .02<skin.mean()<.45 and (g<80).mean()>.1:
                nearby=cv.dilate(skin.astype('uint8'),np.ones((55,55),'uint8'))>0
                ink=cv.morphologyEx(g,cv.MORPH_BLACKHAT,np.ones((7,7),'uint8'))
                held=bool(((ink>45)&nearby&(g<120)).sum()>120 and ((g>145)&nearby).sum()>100)
        return dict(exif=ex!=1,tag=tag,held=held)
    m=lab==j
    widths=m.sum(1)[y:y+h]
    top=np.median(widths[:h//5]);bottom=np.median(widths[-h//5:])
    if max(top,bottom)<1.22*min(top,bottom) and not (ex in (6,8) and y+h<330 and x>=10 and x+w<=230 and top>65 and bottom>=1.15*top):return {}
    angle=90
    if ex==1 and top>bottom:
        angle=270
        x,y=240-x-w,360-y-h
        g=g[::-1,::-1]
    rgb=np.median(a[m],axis=0)
    roi=g[y+h//4:y+4*h//5,x+w//3:x+2*w//3].astype(float)
    curve=roi.mean(1)
    signal=curve-np.polyval(np.polyfit(np.arange(len(curve)),curve,1),np.arange(len(curve)))
    freq=abs(np.fft.rfft(signal))
    quilt=signal.std()>10 and freq[4:12].max()>.45*np.linalg.norm(freq)
    blue=rgb[2]-rgb[0]>20 and rgb[2]-rgb[1]>10
    seam=roi.mean(0)
    center=seam[len(seam)//3:2*len(seam)//3]
    front=max(abs(center-np.median(seam)))>18
    facing=g[y+h//10:y+h//5,x+4*w//10:x+6*w//10]
    lining=(facing>165).mean()>.28
    front=bool(front or lining)
    label='패딩' if quilt else '청재킷' if blue and (lining or (center.max()-np.median(seam)>35 and np.abs(np.diff(roi,axis=1)).mean()>8)) else '상의'
    return dict(exif=ex!=1,angle=angle,rgb=rgb,front=front,label=label,blue=blue)

def handle(s,p,info,tag):
    if info.get('empty'):
        import shutil
        s.finish()
        dst=s.root/'촬영참고'/'빈옷걸이후보'/p.name
        dst.parent.mkdir(parents=True,exist_ok=True)
        with p.open('rb') as f,dst.open('xb') as out:shutil.copyfileobj(f,out)
        s.log('빈 옷걸이 후보 · 제품 제외 · '+p.name)
        return
    if info.get('held') and not info.get('angle'):
        tag=tag or '손에 든 택 후보'
        if not s.anchor and s.waiting and all(r=='세부' for _,r in s.waiting):
            for q,_ in s.waiting:s.flags[q]='첫 택 이전 촬영 · 별도 확인'
            s.waiting=[(q,'확인') for q,_ in s.waiting]
            s.finish()
    if tag:
        if s.anchor and any(role=='후면' for _,role in s.rows) and not s.waiting:
            s.finish()
        s.hold_tag(p,tag)
        return
    if not info.get('angle') and not info.get('tag') and (s.anchor is None or s.waiting):
        for threshold in (126,176):
            try:
                retry=detect(p,threshold)
            except (OSError,ValueError,cv.error):
                break
            if retry and retry.get('angle'):
                info=retry
                s.flags[p]='전체컷 재분석 후보 · 확인'
                s.log('전체컷 재분석 · '+p.name)
                break
    if not info.get('angle'):
        if info.get('tag') and not info.get('exif'):
            s.hold_tag(p,tag or '택 후보')
        elif s.anchor is None or s.waiting:
            s.waiting.append((p,'세부'))
            s.log('전체컷 대기 · '+p.name)
        else:
            if s.current_turn:s.turns[p]=s.current_turn
            s.record(p,'세부')
        return
    c=info['rgb']
    # Compare like identifiers before assigning a side. Pending labels and
    # close-ups belong with the next garment when its code has changed.
    if s.anchor and s.waiting:
        prior={s.tag_codes[q] for q,_ in s.rows if q in s.tag_codes}
        current={s.tag_codes[q] for q,_ in s.waiting if q in s.tag_codes}
        if prior.isdisjoint(current) and any(a.partition(' ')[0]==b.partition(' ')[0]
                                              for a in prior for b in current):
            pending,s.waiting=s.waiting,[]
            s.finish()
            s.waiting=pending
            s.log('택 식별번호 변경 · 새 상품 '+p.name)
    # Tagged studio tops are normally captured label, front, details, back.
    # Keep explicit identity changes and different colors as boundaries.
    if info.get('exif') and info['label']=='상의':
        if not s.anchor and any(r=='택' for _,r in s.waiting):
            if not info['front']:s.flags[p]='택 다음 첫 전체컷 · 정면 추정 확인'
            info=dict(info,front=True)
        elif (s.anchor and s.live_name and s.live_name.endswith('_상의') and not s.waiting
              and any(r=='택' for _,r in s.rows) and [r for _,r in s.rows if r in ('정면','후면')]==['정면']
              and s.rows[-1][1]=='세부' and np.linalg.norm(s.anchor[1]-c)<45):
            if info['front']:s.flags[p]='세부 다음 유사 전체컷 · 후면 추정 확인'
            info=dict(info,front=False)
    if s.anchor is not None:
        prev=s.anchor[1]
        back=any(r=='후면' for _,r in s.rows)
        different=np.linalg.norm((prev-prev.mean())-(c-c.mean()))>30 or abs(prev.mean()-c.mean())>70
        prior=(s.live_name or '').rsplit('_',1)[-1]
        new_kind={prior,info['label']}=={'패딩','청재킷'}
        if new_kind and any(role=='택' for _,role in s.waiting):
            different=True
            s.log('택 이후 의류 종류 변경 · '+p.name)
        repeat=back and not info['front'] and not s.waiting and np.linalg.norm(prev-c)<32 and s.rows[-1][1]=='후면'
        if repeat:s.flags[p]='동일 상품 후면 재촬영 후보 · 확인'
        first_full=next((i for i,(_,role) in enumerate(s.rows) if role in ('정면','후면')),len(s.rows))
        if (back and not repeat) or different or (s.waiting and info['front'] and not all(s.flags.get(q)=='세탁택 후보' for q,_ in s.waiting)) or (info['front'] and s.anchor[2] and any(r=='세부' for _,r in s.rows[first_full+1:])):
            hold,s.waiting=s.waiting,[]
            s.finish()
            s.waiting=hold
    s.current_turn=0 if info.get('exif') else info['angle']
    # A new tag can be pending until the previous group closes above.
    if (not s.anchor and info.get('exif') and info['label']=='상의'
        and not info['front'] and any(role=='택' for _,role in s.waiting)):
        s.flags[p]='택 다음 첫 전체컷 · 정면 추정 확인'
        info=dict(info,front=True)
    if s.anchor is None:
        from lite import color
        tone='그레이' if max(c)-min(c)<=20 and 48<max(c)<195 else color(c)
        s.live_name=tone+'_'+info['label']
        s.anchor=('top',c,info['front'])
        s.anchor_path=p
        role='정면' if info['front'] else '후면'
    else:
        role='정면' if info['front'] else '후면'
    for q,r in s.waiting:
        if s.current_turn and r=='세부':s.turns[q]=s.current_turn
    s.flush_labels()
    if s.current_turn:s.turns[p]=s.current_turn
    s.log('가로 촬영 · 회전 '+str(s.current_turn)+'도 · '+s.live_name+' 추정')
    s.record(p,role)

