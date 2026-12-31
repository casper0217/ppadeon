import control6
"""Local tether session. Never write to camera files."""
from pathlib import Path
import re, csv, sys, time, threading, queue, shutil, struct
from PIL import Image, ImageOps
import numpy as np
import cv2 as cv
import studio,qa
import tether_tags
cv.setNumThreads(3)
kinds={'vest':'민소매','bottom':'하의','top':'상의','long':'긴옷'}
def usage():
    import ctypes as c,os
    class Stats(c.Structure):
        _fields_=[('size',c.c_uint32),('faults',c.c_uint32),('peak',c.c_size_t),('rest',c.c_size_t*7)]
    data=Stats()
    data.size=c.sizeof(data)
    if not c.windll.psapi.GetProcessMemoryInfo(c.c_void_p(-1),c.byref(data),data.size):
        raise OSError('memory')
    return data.peak/1048576,os.cpu_count() or 1

def export(path,ext,im,source=None):
    icc=im.info.get('icc_profile')
    if ext in ('png','preview'):im.save(path,'PNG',compress_level=1 if ext=='preview' or '--fast-png' in sys.argv else 6,dpi=(300,300),icc_profile=icc)
    elif ext=='psd':write_psd(path,im,source)
    else:
        canvas=Image.new('RGB',im.size,'white')
        canvas.paste(im,mask=im.getchannel('A'))
        canvas.save(path,'JPEG',quality=95,subsampling=0,dpi=(300,300),icc_profile=icc)

def write_psd(path,im,source=None):
    # PSD v1 with hidden aligned source below Cutout and merged transparency.
    w,h=im.size
    if max(w,h)>30000 or w*h*8+512>=2**31:
        raise ValueError('PSD 크기 제한 초과')
    def pack(fmt,*values):return struct.pack('>'+fmt,*values)
    channels=b''.join(pack('hI',i,w*h+2) for i in (0,1,2,-1))
    extra=bytes(8)+b'\x06Cutout\x00'
    record=(pack('h4IH',-1,0,0,h,w,4)+channels+b'8BIMnorm'
            +bytes([255,0,0,0])+pack('I',len(extra))+extra)
    original=None
    if source:
        with Image.open(source) as photo:
            original=__import__('landscape912').upright(photo).convert('RGB')
        if original.size!=im.size:original=None
        if original and im.info.get('studio_rotation'):
            original=original.rotate(im.info['studio_rotation'],resample=Image.Resampling.BICUBIC,fillcolor='white')
        if original and im.info.get('studio_transform'):
            original=__import__('studio6').transform(original,im.info['studio_transform'])
    if original:
        extra=bytes(8)+bytes([6])+b'Source'+bytes(1)
        hidden=pack('4IH',0,0,h,w,3)+channels[:18]+b'8BIMnorm'+bytes([255,0,2,0])+pack('I',len(extra))+extra
        record=pack('h',-2)+hidden+record[2:]
    length=len(record)+(7 if original else 4)*(2+w*h)
    if length%2:length+=1
    with path.open('wb') as f:
        f.write(b'8BPS'+pack('H6xHIIHH',1,4,h,w,8,3))
        icc=im.info.get('icc_profile') or b''
        resource=(b'8BIM'+pack('HHI',1039,0,len(icc))+icc+bytes(len(icc)%2)) if icc else b''
        f.write(pack('II',0,28+len(resource))+b'8BIM'+pack('HHI',1005,0,16))
        f.write(pack('IHH',300<<16,1,1)*2)
        f.write(resource)
        f.write(pack('II',length+8,length)+record)
        if original:
            for c in 'RGB':
                f.write(bytes(2))
                f.write(original.getchannel(c).tobytes())
        for c in 'RGBA':
            f.write(bytes(2))
            f.write(im.getchannel(c).tobytes())
        if original and w*h%2:f.write(bytes(1))
        f.write(bytes(6))
        for c in 'RGBA':f.write(im.getchannel(c).tobytes())

def analyze(path,shapes=None,live_views=None):
    with Image.open(path) as a:
        if a.width*a.height>65000000: raise ValueError('사진 크기 초과')
        a.draft('RGB',(900,1300))
        im=__import__('landscape912').upright(a).convert('RGB')
    if not 1.09<im.height/im.width<1.75:return None
    import vest83
    try:pic,m,k,_=studio.segment(im)
    except ValueError as exc:
        if str(exc) not in ('subject too small','no foreground'):raise
        return vest83.classify(im,path,shapes,live_views)
    if k=='long':
        v=vest83.classify(im,path,shapes,live_views)
        if v:return v
    h,w=m.shape
    y=np.nonzero(m)[0]
    if not len(y) or k not in kinds:return None
    t,b=np.percentile(y,[.2,99.8])/h
    import outline8
    zipped=outline8.detect(im)
    if zipped:
        k='top'
        t,b=.24,.88
    if t<.097 or b>.929 or b-t<.34:return None
    g=cv.cvtColor(pic,cv.COLOR_RGB2GRAY).astype('f')
    v=np.abs(g[:,10:]-g[:,:-10])[int(t*h)+25:int(b*h)-50].mean(0)
    center=v[550:650]
    c=np.median(pic[600:1150:8,360:840:8],axis=(0,1))
    # Placket, central zip or open facing usually produce a vertical peak.
    front=zipped or center.max()>max(9,v[360:450].mean()*1.65,center.mean()*1.55)
    if k in ('long','top') and not front:
        neck=g[int(t*h):int((t+.16*(b-t))*h),int(.45*w):int(.55*w)]
        if len(neck)>20 and (neck[:len(neck)//2]>241).mean()>.65 and (neck[-len(neck)//4:]<170).mean()>.68:
            front=True
    if not front and k in ('long','top'):
        # A vertical run of similar circular buttons supports a front view.
        l=int(w*.4);u=int(t*h+.14*(b-t)*h)
        strip=g[u:int(b*h),l:int(.6*w)].astype('uint8')
        circles=cv.HoughCircles(cv.GaussianBlur(strip,(5,5),1),cv.HOUGH_GRADIENT,1.2,int(h*.04),param1=45,param2=18,minRadius=int(w*.006),maxRadius=int(w*.019))
        if circles is not None:
            for x0,y0,r0 in circles[0]:
                ys=sorted(y1 for x1,y1,r1 in circles[0] if abs(x0-x1)<w*.016 and abs(r1-r0)<r0*.32)
                if len(ys)>=3 and max(ys)-min(ys)>h*.12 and np.std(np.diff(ys))<np.mean(np.diff(ys))*.3:
                    front=True
                    break
    if shapes is not None:
        band=m[int(t*h):int(b*h)]>0
        shapes[path]=np.array([np.median(block.sum(axis=1))/w for block in np.array_split(band,12)])
    if live_views is not None:
        rows=slice(int((t+.09*(b-t))*h),int((t+.36*(b-t))*h))
        chest=g[rows]
        mask=m[rows]>0
        valid=mask[mask.any(axis=1)]
        mid=w//2
        if len(valid):
            mid=int(np.median(valid.argmax(1)+w-1-valid[:,::-1].argmax(1))/2)
        mid=int(np.clip(mid,w//5,w-w//5))
        unit=w//12
        center_light=np.percentile(chest[:,mid-unit:mid+unit],85)
        side_light=np.median(np.hstack((chest[:,mid-2*unit:mid-unit],chest[:,mid+unit:mid+2*unit])))
        live_views[path]=float(center_light-side_light)
    return k,c,bool(front)

def color(c):
    r,g,b=c
    if max(c)<48:return '블랙'
    if max(c)-min(c)<16:return '화이트' if g>195 else '그레이'
    if b>r+12:return '블루'
    if g>r+10:return '그린'
    if r>g*2.8 and b>g*.78:return '레드'
    if r>185:return '핑크' if b>g else '베이지'
    return '브라운'

import backend

def extract(src, predict=None, closeup=False, skip_fit=0, role=None, aligned=None,product=''):
    with Image.open(src) as raw:
        if raw.width*raw.height>65000000:raise ValueError('사진 크기 초과')
        icc=raw.info.get('icc_profile')
        if icc and (raw.mode not in ('RGB','RGBA') or icc[16:20]!=b'RGB '):
            raise ValueError('RGB 프로파일 확인 필요')
        image=__import__('landscape912').upright(raw).convert('RGB')
    try:
        shot=analyze(src) if not closeup else None
    except Exception:shot=None
    kind=shot[0] if shot else None
    fit_note=''
    early=role in ('정면','후면') and not closeup and '--baseline' not in sys.argv and '--shape-fit' in sys.argv and not skip_fit
    if early:
        import pre_sym
        try:
            original_image=image
            image,fit_note=pre_sym.fit(image,kind,getattr(backend,'strength',1.),role,product)
            if image is original_image:fit_note='선대칭 보류 · '+fit_note
            del original_image
        except Exception as exc:
            image=original_image
            fit_note='선대칭 보류 · '+str(exc)[:120]
        if aligned is not None and fit_note.startswith('원본 선대칭'):aligned(image,fit_note)
    elif not skip_fit and not closeup and role is None and '--shape-fit' in sys.argv and kind and kind!='vest' and not control6.protect(image.convert('RGBA')):
        import shape_fit
        image,fit_note=shape_fit.fit(image,getattr(backend,'strength',1.),False)
    hanger_note=''
    if early and fit_note.startswith('원본 선대칭'):
        try:
            import hanger_stage
            image,hanger_note=hanger_stage.prepare(image,kind)
        except Exception as exc:
            hanger_note='옷걸이 선처리 보류 · '+str(exc)[:80]
    rgb=np.asarray(image)
    if getattr(predict,'route_context',None) is not None:
        predict.route_context.update(kind=kind,prepared=hanger_note)
    alpha=(predict or backend.predict)(rgb)
    if alpha.shape!=rgb.shape[:2] or not np.isfinite(alpha).all():
        raise ValueError('모델 출력 확인')
    # Match 6.5.0 interpolation and rounding without full-sized float temporaries.
    pixels=np.empty(alpha.shape,'uint8')
    scratch=np.empty((min(len(alpha),128),alpha.shape[1]),dtype='f')
    for y in range(0,len(alpha),128):
        block=alpha[y:y+128]
        work=scratch[:len(block)]
        np.clip(block,0,1,out=work)
        np.multiply(work,255,out=work)
        np.rint(work,out=work)
        pixels[y:y+128]=work
    mask=Image.fromarray(pixels)
    del pixels,scratch,block,work
    del alpha
    if mask.getextrema()[0]>64 or mask.getextrema()[1]<192:
        raise ValueError('분리 신뢰도 확인')
    note=hanger_note or 'AI 원본 유지'
    # Only the wooden hanger and verified clamp area may override AI.
    w,h=image.size
    small=image.resize((1200,round(h*1200/w)),Image.Resampling.LANCZOS)
    wood=None if closeup else studio.hanger(np.asarray(small))
    if hanger_note.startswith('누끼 전 집게'):
        wood=True
    if wood and wood is not True:
        note='옷걸이·집게 확인 필요 · AI 원본 유지'
        try:
            pic,a,kind,wood=studio.segment(image)
            patches=studio.waist(pic,a,wood) if kind=='bottom' and wood else []
            if len(patches)==2:
                y=wood[1]+wood[3]
                stop=max(p[3] for p in patches)
                if y<stop<.35*len(a):
                    top=round(stop*h/len(a))
                    # Use the waistband contour only above the first intact rows.
                    limit=np.argmax(a>0,axis=0)
                    active=(limit>y)&(limit<stop)
                    zone=np.arange(stop)[:,None] < y+1
                    zone=zone | (active & (np.arange(stop)[:,None]<limit+1))
                    for l,r,t,b,*_ in patches:zone[:b,l:r]=True
                    def scale(m):
                        return Image.fromarray(m.astype('uint8')*255).resize((w,top),Image.Resampling.BILINEAR)
                    fixed=studio.retouch(rgb,patches,[])
                    import hanger_ai
                    clip_note=hanger_ai.clips(fixed,patches,a)
                    mask.paste(scale(a[:stop]),(0,0),scale(zone))
                    image=Image.fromarray(fixed)
                    note='나무 옷걸이 및 집게 2곳 보정 · 허리선 확인'+clip_note
                    if '--baseline' not in sys.argv:
                        import cv2 as cv
                        box=(int(.27*w),round(y*h/len(a)),int(.73*w),int(.52*h))
                        roi=np.array(mask.crop(box))
                        count,labels,stats,_=cv.connectedComponentsWithStats((roi<245).astype('uint8'))
                        H,W=roi.shape
                        restored=0
                        for i,(x0,y0,dx,dy,area) in enumerate(stats[1:],1):
                            if not (0<x0 and x0+dx<W and 0<y0 and y0+dy<H):continue
                            if not (30<area<.008*w*h and dx<.24*w and dy<.30*h):continue
                            if not (.15*W<x0+dx/2<.85*W and y0<.65*H):continue
                            part=labels[y0:y0+dy,x0:x0+dx]==i
                            region=roi[y0:y0+dy,x0:x0+dx]
                            if region[part].min()>210:continue
                            region[part]=255
                            restored+=area
                        if restored:
                            mask.paste(Image.fromarray(roi),box)
                            note+=f' · 허리 내부 {restored}픽셀 복원 확인'
        except Exception as e:
            note+=' ('+str(e)[:100]+')'
    if not closeup and not wood and '--baseline' not in sys.argv:
        import fine
        if fine.pull(rgb,mask):note+=' · 지퍼 손잡이 보정 · 금속과 구멍 확인'
        n=fine.sleeve(rgb,mask)
        if n:note+=f' · 밝은 테두리 {n}픽셀 보정 확인'
    if closeup:note='세부·확인 컷 · AI 마스크 사용 · 원본 대조 확인'
    elif '--baseline' not in sys.argv:
        import fine
        note=' · '.join([note]+fine.inspect_edges(rgb,mask,bool(wood)))
    if '--pins' in sys.argv and not closeup and kind=='bottom':
        import pins
        note+=' · '+pins.clean(image)
    if kind=='long' and not closeup and not wood and '--baseline' not in sys.argv:
        import rig
        image,mask,detail=rig.clean(image,mask)
        note+=detail
        if role=='후면' and '긴옷 촬영대·목선 보정' in detail and rig.rear_facing(image,mask,rgb):
            note+=' · 후면 밝은 목둘레 원단 보존'
        if "--pins" in sys.argv:
            image,n=rig.sleeve_pins(image,mask)
            if n:note+=f" · 소매 핀 {n}곳 복원 확인"
            n=0
            if n:note+=" · 양쪽 옆선 핀 복원 확인"
    if icc:image.info['icc_profile']=icc
    if kind=='vest' and '--baseline' not in sys.argv:
        import vest83
        mask=vest83.clean(mask)
        note+=' · 민소매 어깨 경계 확인'
    image.putalpha(mask)
    if fit_note.startswith('형태 보정') and '원단 손실 의심' in note and not closeup:
        del image,rgb,mask,small
        retry,reason=extract(src,predict,False,1 if skip_fit==0 and '깃' in fit_note else 2,role)
        return retry,reason+' · 초기 보정 취소 · 원단 손실 의심 확인'
    if fit_note:note+=' · 형태 확인 · '+fit_note
    if not closeup and '--baseline' not in sys.argv:
        import demuze
        if not kind:note+=' · 종류 불명 변형 보류'
        try:
            if kind in ("top","bottom") and "--pins" in sys.argv:
                import rig
                matte=image.getchannel("A")
                rgb_clean,n=rig.sleeve_pins(image.convert("RGB"),matte)
                if n:
                    image=rgb_clean
                    image.putalpha(matte)
                    if icc:image.info["icc_profile"]=icc
                    note+=f" · 외측 핀 {n}곳 확인"
            import views
            note+=views.rail(image)
            if kind!="bottom":note+=views.extensions(image)
            if kind in ('top','long'):
                import shoulder
                note+=shoulder.tag(image,rgb)
            if kind=='bottom' and '집게 2곳 보정' in note and not hanger_note.startswith('누끼 전 집게'):
                try:
                    import detail832
                    image,changed=detail832.waist(image,rgb,patches)
                    if changed:note+=f' · 허리선 연속 보정 {changed}곳 · 주름 확인'
                except Exception as exc:note+=' · 허리선 추가 보정 보류 '+str(exc)[:60]
            image,edge_note=demuze.finish_edges(image,kind)
            note+=edge_note
            import trim696
            note+=trim696.preserve(image,kind)
            import views
            if early:
                if kind=='top' and '원단 보호' in fit_note:
                    import hanger_stage
                    if hanger_stage.light_hook(image):note+=' · 밝은 옷걸이 제거 · 목선 보존'
                elif fit_note.startswith('원본 선대칭'):
                    from soft_edge import soften
                    adjusted=soften(image)
                    if adjusted is not None:image=adjusted
                return image,note
            protect,ref,box,decision=views.choose(np.asarray(image.getchannel('A').resize((500,750)))>130,role)
            note+=decision
            if control6.protect(image) or not kind or fit_note.startswith('형태 보정'):
                protect=True
                note+=' · 비대칭 또는 중복 변형 보호'
            if not protect and kind:
                note+=views.repair(image,ref,box)
            if kind in ('long','top') and '대칭 기준' in decision and role in ('정면','후면') and not fit_note.startswith('형태 보정') and '마네킹' not in note:
                import sym692
                matched=sym692.best_native(image)
                if matched:
                    image,marks=matched
                    return image,note+f' · 5.0 방식 자동 대칭 {len(marks)}쌍 · 윤곽 확인'
            if protect:
                reason=' · 대칭 변형 생략 확인'
            else:
                if kind=='top' and '--mirror' in sys.argv:
                    image,reason=shoulder.align(image)
                else:image,reason=demuze.apply(image,kind)
            note+=reason
        except Exception as err:note+=' · 데뮤즈 보정 보류 확인 '+str(err)[:80]
    return image,note

class Session:
    def __init__(self,root,emit):
        self.root=root
        self.log=emit
        self.rows=[]
        self.anchor=None
        self.number=0
        self.stop=threading.Event()
        self.gate=threading.Condition()
        self.paused=False
        self.ending=''
        self.closed=False
        self.jobs=queue.Queue()
        self.reviewer=None
        self.shapes={}
        self.live_views={}
        self.camera={}
        self.times={}
        self.waiting=[]
        self.flags={}
        self.tag_codes={}
        self.catalog=None
        self.turns={}
        self.live_name=None
        self.current_turn=0
        self.live_folder=None
        self.live=not any(x in sys.argv for x in ('--sort-only','--batch','--resume'))
        self.pace=next((i for i in range(4) if f'--pace={i}' in sys.argv),0)
        self.until=0
        self.low=False
        self.done=self.failed=self.queued=0
        self.counter=threading.Lock()
    def priority(self,busy):
        import ctypes
        low=busy and self.pace in (0,1)
        if self.low==low:return
        if ctypes.windll.kernel32.SetPriorityClass(ctypes.c_void_p(-1),0x4000 if low else 0x20):
            self.log('촬영 우선 · CPU 우선순위 낮춤' if low else 'CPU 우선순위 복원')
        else:self.log('CPU 우선순위 변경 불가 · 현재 우선순위로 계속')
        self.low=low
    def progress(self,delta=0,result=None):
        with self.counter:
            self.queued+=delta
            if result is True:self.done+=1
            if result is False:self.failed+=1
            self.log(f'파일 저장 {self.done} · 대기 {self.queued} · 실패/부분 {self.failed}')
    def flush_labels(self):
        waiting,self.waiting=self.waiting,[]
        for path,role in waiting:self.record(path,role)

    def add(self,p):
        tag=''
        if self.live or hasattr(self,"collect"):
            try:stamp,zoom,tag=(self.catalog or tether_tags).inspect(p,self.log)
            except Exception:
                stamp=zoom=None
                self.log('촬영 정보 분석 불가 · 이미지로 분류 '+p.name)
            self.camera[p]=(stamp or self.times.get(p),zoom)
            if self.catalog and p in self.catalog.readings:
                if self.rows or any(q in self.catalog.readings for q,_ in self.waiting):
                    self.finish()
                self.hold_tag(p,tag)
                return
            if self.live and not hasattr(self,'collect'):
                import landscape912
                try:side=landscape912.detect(p)
                except Exception as exc:
                    self.log('가로 판정 오류 · '+str(exc))
                    side=None
                if side is not None and (side.get('angle') or self.live_name or self.anchor is None):
                    landscape912.handle(self,p,side,tag if tag!='문자택 후보' else '')
                    return
                if self.live_name and side is None:
                    self.finish()
            if tag and tag not in ('문자택 후보','세탁택 후보'):
                self.hold_tag(p,tag)
                return
        else:self.camera[p]=(self.times.get(p),None)
        import sort831
        try:f=None if sort831.cropped(p) else analyze(p,self.shapes,self.live_views)
        except Exception:
            self.log('분석 불가 · 원본 확인 '+p.name)
            f=None
            role='확인'
        else:role='세부'
        if role!='확인' and hasattr(self,'ai84'):
            f=self.ai84.check(p,f,self.flags)
        if role!='확인' and not tag:
            import garment_profile
            f=garment_profile.reconcile(self,p,f,classify=False)
        if tag and f is None:
            self.hold_tag(p,tag)
            return
        if f is None and role=='확인':
            self.finish()
            self.flags[p]='분석 실패 · 이전 제품과 분리 · 직접 확인'
            self.record(p,'확인')
            self.finish()
            return
        if self.waiting and f is None and (not self.anchor or any(v=='후면' for _,v in self.rows)):
            self.waiting.append((p,role))
            return
        # Decide the boundary only after the first non-label shot.
        waiting,self.waiting=self.waiting,[]
        if waiting and self.anchor:
            prior={self.tag_codes[q] for q,_ in self.rows if q in self.tag_codes}
            current={self.tag_codes[q] for q,_ in waiting if q in self.tag_codes}
            completed=any(v=='후면' for _,v in self.rows)
            different=any(a.split()[0]==b.split()[0] and a!=b for a in prior for b in current) and prior.isdisjoint(current)
            if different or (completed and f is not None and not (prior & current)):
                self.log('택과 촬영 흐름 대조 · 다음 제품 '+p.name)
                self.finish()
            elif f is None:
                self.waiting=waiting
                self.flush_labels()
                waiting=[]
        if f is not None:
            if hasattr(self,"shots"):self.shots[p]=f
            k,c,front=f
            if self.anchor is not None:
                old,ref,_=self.anchor
                dist=np.linalg.norm(c-ref)
                hasback=any(v=='후면' for _,v in self.rows)
                first=self.anchor_path
                shape=float(np.mean(abs(self.shapes[p]-self.shapes[first])))
                same_back=False
                new_front=False
                if k==old and k in ('top','long') and self.anchor[2]:
                    # Compare hue independently of exposure. An open front can
                    # reveal a bright lining; the back seam also has a vertical peak.
                    chroma=np.linalg.norm((c-c.mean())-(ref-ref.mean()))
                    open_front=self.live_views[first]>45 and self.live_views[p]<22
                    a,b=self.shapes[first],self.shapes[p]
                    scale=float(b.sum()/max(a.sum(),1e-6))
                    scaled_match=(.78<scale<1.28 and np.mean(abs(a*scale-b))<.045)
                    similar=(shape<.058 or scaled_match) and chroma<14 and dist<105
                    likely_back=open_front or (not front and self.live_views[p]<22)
                    visual_pair=(not waiting and not hasback and likely_back
                                and shape<.075 and chroma<12 and dist<100)
                    same_back=(similar and open_front) or visual_pair
                    if visual_pair and not (similar and open_front):
                        self.flags[p]=f'분류 확인 · {first.name}의 후면이 맞나요?'
                        self.log(self.flags[p])
                    # A return to the original framing after close-ups supports
                    # a rear view. Never split by elapsed time or shot count.
                    _,z=self.camera[p]
                    _,base=self.camera[first]
                    details=[self.camera[q] for q,v in self.rows if v=='세부']
                    if details and base and z and not hasback:
                        returned=abs(z/base-1)<.24 and any(d and d>base*1.24 for _,d in details)
                        if (returned and
                            (shape<.058 or scaled_match) and chroma<15 and dist<105
                            and self.live_views[p]<22 and (not front or dist>38)):
                            same_back=True
                            self.log('초점거리·윤곽 일치 '+p.name)
                    new_front=(hasback and front and self.live_views[first]>45
                               and self.live_views[p]>45 and self.rows[-1][1]=='후면'
                               and self.live_views.get(self.rows[-1][0],45)<22)
                    if same_back:
                        front=False
                        self.log('앞여밈·윤곽 대조 · 동일 제품 후면 '+p.name)
                if waiting and front and not same_back and any(v=='세부' for _,v in self.rows) and not (prior & current):
                    new_front=True
                if k==old and not same_back and not waiting:
                    if shape<.085 and (new_front or dist>38 or (hasback and front)):
                        self.flags[p]=f'분류 확인 · {first.name}과 같은 제품인가요? 리버서블 또는 유사 상품 가능'
                    elif not hasback and self.anchor[2] and front and shape<.08:
                        self.flags[p]=f'분류 확인 · {first.name} 다음 컷이 후면인가요, 다른 제품인가요?'
                    if p in self.flags:self.log(self.flags[p])
                tagged=any(q in self.tag_codes for q,_ in self.rows)
                if new_front and tagged and not waiting and k==old and shape<.08 and dist<38:
                    self.flags[p]=f'분류 확인 · {first.name}과 품번이 같은 재촬영인가요? 임시 분리'
                    self.log(self.flags[p])
                if hasattr(self,'ai84') and not hasback and not waiting and not new_front:
                    decision=self.ai84.pair(first,p,same_back or (k==old and dist<=38),k==old and dist<42 and shape<.075,self.flags)
                    if not decision:new_front=True
                    elif not same_back and dist>38:same_back=True
                if self.catalog and hasback and front and not same_back:
                    new_front=True
                if new_front:
                    self.finish()
                elif same_back:
                    role='후면'
                elif front and hasback and dist<=8 and shape>.045:
                    self.flags.setdefault(p,'유사색 · 윤곽 차이 확인')
                    if shape>.115:self.finish()
                elif k!=old or dist>38 or (front and hasback and dist>8):
                    self.finish()
                elif dist>22 and front:
                    self.flags.setdefault(p,'비슷한 제품 경계 확인')
                    self.log('비슷한 제품 · 분류 확인 '+p.name)
            elif self.rows:self.finish()
            if self.anchor is None:
                self.anchor=f
                self.anchor_path=p
                role='정면' if front or k=='bottom' else '후면'
            elif k=='bottom' or not front:
                role='후면'
            else:role='정면'
        self.waiting=waiting
        self.flush_labels()
        self.record(p,role)

    def hold_tag(self,p,tag):
        self.flags[p]=tag
        if tag.startswith(('품번 ','바코드 ','QR ')):self.tag_codes[p]=tag
        self.waiting.append((p,'택'))
        self.log('택 감지 · 다음 컷 대기 '+p.name+' · '+tag)

    def record(self,p,role):
        self.rows.append((p,role))
        self.log('제품 %03d  %s 추정  %s'%(self.number+len(getattr(self,'collect',[]))+1,role,p.name))
        if self.live and not hasattr(self,'collect'):
            if self.live_folder is None:
                self.live_folder=self.product_folder(self.number+1)
            self.dispatch(self.live_folder,[(p,role)],len(self.rows))

    def product_folder(self,number):
        name='확인필요' if self.anchor is None else color(self.anchor[1])+'_'+kinds[self.anchor[0]]
        name=getattr(self,'manual_name',self.live_name or name)
        if self.catalog:
            name=self.catalog.folder(self,name)
        folder=self.root/('%03d_'%number+name)
        folder.mkdir()
        if self.catalog:self.catalog.register(self,folder)
        return folder

    def finish(self):
        self.flush_labels()
        if not self.rows:return
        if hasattr(self,'collect'):
            self.collect.append((self.anchor,self.rows))
            self.rows=[]
            self.anchor=None
            return
        self.number+=1
        if self.live_folder is None:
            self.dispatch(self.product_folder(self.number),self.rows,1)
        else:
            self.log(f'{self.live_folder.name} 제품 마감 · {len(self.rows)}장')
            self.live_folder=None
        self.live_name=None
        if self.live:
            for p,_ in self.rows:
                self.shapes.pop(p,None)
                self.live_views.pop(p,None)
                self.camera.pop(p,None)
                self.tag_codes.pop(p,None)
        self.rows=[]
        self.anchor=None

    def dispatch(self,folder,rows,start):
        copies=[]
        for i,(p,role) in enumerate(rows,start):
            if self.catalog:
                result=self.catalog.results[folder]
                if result['product'] is None and result['status']!='코드 없음':
                    self.flags[p]='상품 확인 · '+result['status']+' '+self.flags.get(p,'')
            row=self.qa.add(folder,p,role,getattr(self,'flags',{}).get(p,'') or ('분류 확인' if role=='확인' or (self.anchor is None and not hasattr(self,'manual_name')) else ''))
            import garment_profile
            garment_profile.attach(self,p,self.qa.data['items'][-1],role)
            if self.catalog:self.qa.data['items'][-1]['catalog']=result
            if p in getattr(self,'decisions',{}):
                self.qa.data['items'][-1]['classification_decision']=self.decisions[p]
            dest=folder/'원본'/p.name
            dest.parent.mkdir(parents=True,exist_ok=True)
            try:
                with p.open('rb') as src,dest.open('xb') as out:shutil.copyfileobj(src,out)
                if dest.stat().st_size!=p.stat().st_size:raise IOError('파일 변경')
                if p in self.turns:
                    from landscape912 import marker
                    flag=marker(dest)
                    flag.parent.mkdir(exist_ok=True)
                    flag.write_text(str(self.turns.pop(p)),encoding='ascii')
                self.qa.copied(dest,row)
                if role!='택' and '--sort-only' not in sys.argv and (self.qa.data.get('all_cuts') or role in ('정면','후면')):copies.append((dest,role,i))
            except OSError as e:
                row[3:]=['실패',str(e)]
                self.log('복사 오류 · 촬영 폴더 확인 '+str(e))
        self.log(folder.name+' 분류 완료 · 누끼 대상 %d장'%len(copies))
        if hasattr(self,'report'):
            for p,role in rows:
                note=self.flags.get(p,'')
                if (not self.anchor and not hasattr(self,'manual_name')) or role=='확인':note='직접 확인'
                if not (folder/'원본'/p.name).exists():note='복사 오류'
                self.report.writerow([folder.name, ("'" if p.name.startswith(('=','+','-','@')) else '')+p.name,role,note,'',self.links.get(p,'')])
        if '--sort-only' not in sys.argv:
            for dest,role,i in copies:
                dst=folder/'누끼'/('%02d_%s_%s_cut.png'%(i,role,dest.stem))
                self.qa.plan(dest,dst)
                self.progress(1)
                self.jobs.put((dest,dst))
    def curve_main(self,src,item,im):
        if item.get('protect_shape'):return im
        if '--baseline' in sys.argv or item['row'][2] not in ('정면','후면') or not item['row'][0].endswith(('상의','긴옷','하의','민소매')):
            return im
        candidate=None
        try:
            if item['row'][0].endswith('상의') and item['row'][2] in ('정면','후면'):
                try:
                    from sleeve_restore import restore
                    path_s=self.root/'소매복원시안'/item['row'][0]/(src.stem+'.png')
                    if not path_s.exists():
                        sleeve=restore(im)
                        if sleeve is not None:
                            path_s.parent.mkdir(parents=True,exist_ok=True)
                            export(path_s,'png',sleeve)
                            item['sleeve_preview']=path_s.relative_to(self.root).as_posix()
                            self.log('소매복원시안 · 양쪽 무늬와 봉제선 확인 '+src.name)
                        del sleeve
                except Exception as exc:self.log('소매 복원 보류 '+str(exc))
            import natural_fit
            dest_fit=self.root/'자연대칭시안'/item['row'][0]/(src.stem+'.png')
            if not dest_fit.exists():
                fitted=natural_fit.preview(im,'bottom' if item['row'][0].endswith('하의') else 'top')
                if fitted is not None:
                    dest_fit.parent.mkdir(parents=True,exist_ok=True)
                    export(dest_fit,'png',fitted)
                    item['natural_preview']=dest_fit.relative_to(self.root).as_posix()
                    self.log('자연대칭시안 · 앞선과 트임 확인 '+src.name)
                    if item['row'][2]=='정면' and item['row'][0].endswith(('상의','긴옷')):
                        from front_edge import front_preview
                        front=front_preview(fitted)
                        if front is not None:
                            fp=self.root/'앞선검토시안'/item['row'][0]/(src.stem+'.png')
                            fp.parent.mkdir(parents=True,exist_ok=True)
                            if not fp.exists():
                                export(fp,'png',front)
                                item['front_preview']=fp.relative_to(self.root).as_posix()
                                self.log('앞선검토시안 · 레이어와 트임 확인 '+src.name)
                            del front
                    del fitted
            if dest_fit.exists() and item['row'][0].endswith('하의') and item['row'][2] in ('정면','후면'):
                from seam_fit import seam_preview
                from PIL import Image as SeamImage
                seam_path=self.root/'재봉선검토시안'/item['row'][0]/(src.stem+'.png')
                if not seam_path.exists():
                    with SeamImage.open(dest_fit) as base_fit:
                        seam_result=seam_preview(base_fit.convert('RGBA'))
                    if seam_result is not None:
                        seam_path.parent.mkdir(parents=True,exist_ok=True)
                        export(seam_path,'png',seam_result)
                        item['seam_preview']=seam_path.relative_to(self.root).as_posix()
                        self.log('재봉선검토시안 · 밑단 간격 확인 '+src.name)
                        del seam_result
            if dest_fit.exists() and item['row'][2] in ('정면','후면'):
                from soft_edge import soften
                from PIL import Image as EdgeImage
                edge_path=self.root/'곡선검토시안'/item['row'][0]/(src.stem+'.png')
                if not edge_path.exists():
                    edge_src=dest_fit
                    for field in ('front_preview','seam_preview'):
                        if item.get(field):
                            edge_src=self.root/item[field]
                    with EdgeImage.open(edge_src) as base_edge:
                        rounded=soften(base_edge.convert('RGBA'))
                    if rounded is not None and item['row'][0].endswith(('상의','민소매')):
                        from vest_shape import refine
                        shaped=refine(rounded)
                        if shaped is not rounded:self.log('민소매 실루엣 보정 · '+src.name)
                        rounded=shaped
                        del shaped
                        from torso_fit import fit as fit_torso
                        torso=fit_torso(rounded)
                        if torso is not rounded:self.log('몸통 평행 보정 · '+src.name)
                        rounded=torso
                        del torso
                        from top_finish import finish as finish_top
                        rounded,shape_note=finish_top(rounded,item['row'][0].endswith('민소매'))
                        if shape_note:self.log(shape_note+' · '+src.name)
                        if item['row'][0].endswith('민소매'):
                            from vest_shape import neck_join
                            joined=neck_join(rounded)
                            if joined is not rounded:self.log('민소매 뒷목 연결부 정돈 · '+src.name)
                            rounded=joined
                    if rounded is not None and item['row'][0].endswith('하의'):
                        from soft_edge import waist_finish
                        rounded=waist_finish(rounded)
                        from hip_fit import align as align_hips
                        rounded=align_hips(rounded,back=item['row'][2]=='후면')
                    if rounded is not None:
                        edge_path.parent.mkdir(parents=True,exist_ok=True)
                        export(edge_path,'png',rounded)
                        candidate=rounded
                        item['edge_preview']=edge_path.relative_to(self.root).as_posix()
                        self.log('곡선검토시안 · 소매와 밑단 확인 '+src.name)
                        if item['row'][0].endswith('상의') and item['row'][2]=='정면':
                            try:
                                from shirt_tail import clean as clean_tail
                                path_t=self.root/'뒷밑단검토시안'/item['row'][0]/(src.stem+'.png')
                                if not path_t.exists():
                                    trimmed=clean_tail(rounded)
                                    if trimmed is not None:
                                        path_t.parent.mkdir(parents=True,exist_ok=True)
                                        export(path_t,'png',trimmed)
                                        item['tail_preview']=path_t.relative_to(self.root).as_posix()
                                        self.log('뒷밑단검토시안 · 앞판 마감선 확인 '+src.name)
                                    del trimmed
                            except Exception as exc:self.log('뒷밑단 정리 보류 '+str(exc))
                        if item['row'][0].endswith('하의') and item['row'][2]=='정면':
                            from lining_fit import clean as clean_lining
                            lining_path=self.root/'안감검토시안'/item['row'][0]/(src.stem+'.png')
                            if not lining_path.exists():
                                cleaned=clean_lining(rounded)
                                if cleaned is not None:
                                    lining_path.parent.mkdir(parents=True,exist_ok=True)
                                    export(lining_path,'png',cleaned)
                                    item['lining_preview']=lining_path.relative_to(self.root).as_posix()
                                    self.log('안감검토시안 · 앞판 끝선 확인 '+src.name)
                                    del cleaned
                        del rounded
        except Exception as exc:self.log('자연대칭시안 보류 '+str(exc))

        if candidate is None:return im
        try:
            if candidate.size!=im.size or candidate.mode!='RGBA':raise ValueError('크기 또는 채널')
            def mask(pic):
                return np.asarray(pic.getchannel('A').resize((320,480)))>127
            old,new=mask(im),mask(candidate)
            if not old.any() or not .8<new.sum()/old.sum()<1.22 or (old&new).sum()<.72*(old|new).sum():
                raise ValueError('면적 또는 위치 변화 과다')
            candidate.info.update(im.info)
            item['main_shape']='곡선 보정'
            self.log('메인 누끼 · 곡선 보정 선택 · '+src.name)
            return candidate
        except Exception as exc:
            self.log('곡선 적용 보류 · '+src.name+' · '+str(exc))
            return im

    def command(self,cmd):
        with self.gate:
            if self.closed or self.ending:return
            if cmd=='pause':
                self.paused=True
            elif cmd=='continue':
                self.paused=False
                self.log('편집 재개')
            elif cmd in ('stop','stop-save','stop-review'):
                self.ending='save' if cmd=='stop-save' else 'review'
                self.log('종료 요청 접수 · 분류 중이면 원본 분류와 복사를 마치고 편집을 시작하지 않습니다.')
                self.stop.set()
                self.paused=False
            self.gate.notify_all()

    def ready(self):
        with self.gate:
            if self.paused:
                self.log('일시정지 완료 · 계속 또는 종료 방식을 선택하세요.')
                self.gate.wait_for(lambda:not self.paused)
            return not self.stop.is_set()

    def finish_batch(self):
        with self.gate:
            self.closed=True
        self.log('편집 마감 · 작업 기록 저장 중')
        data=self.qa.data
        if self.ending:
            for item in data['items']:
                if item['row'][3]=='대기':
                    item['row'][3]='작업 대기'
                    item['status']={'처리':'작업 대기','검사 수행':'미실시','검사 결과':'작업 대기','작업자 검토':'보류','제출':'제출 불가'}
                    for key in ('review_axes','blocking_reasons','review_reasons'):item.pop(key,None)
            waiting=sum(i['row'][3]=='작업 대기' for i in data['items'])
            saved=sum(i['row'][3]=='성공' for i in data['items'])
            data['interruption']=dict(action=self.ending,waiting=waiting,saved=saved)
            self.qa.save()
            failures=sum(i['row'][3] in ('부분 성공','실패','변경 감지') for i in data['items'])
            summary=f'파일 저장 {saved}장 · 작업 대기 {waiting}장 · 실패 또는 변경 {failures}장'
            if self.ending=='save' or data.get('skip_review') or not saved:
                self.log('작업 요약 · '+summary+' · 종합 검수 생략 · 이어하기 가능')
                return
            self.log('부분 검수 · '+summary)
        else:
            data.pop('interruption',None)
        self.qa.finish(self.log)
        if not self.ending:__import__('track65').capture(self.root,self.log)
        else:self.log('작업 요약 · '+summary+' · 저장 완료분 검수 종료')

    def render(self):
        while True:
            job=self.jobs.get()
            if job is None:return
            if not self.ready():return
            self.progress(-1)
            src,dst=job
            item=self.qa.index[src]
            if item.get('timing'):item.setdefault('previous_timings',[]).append(item['timing'].copy())
            item.pop('error',None)
            outputs=item['outputs']
            started=time.perf_counter()
            cpu=time.process_time()
            im=None
            reference=src
            temp_ref=None
            def remember(photo,message):
                nonlocal reference,temp_ref
                import uuid
                dest=self.root/'편집기록'/src.parent.parent.name/('.guide-'+uuid.uuid4().hex)/(src.stem+'.png')
                dest.parent.mkdir(parents=True)
                temp_ref=dest
                photo.save(dest,compress_level=1)
                reference=dest
                self.log(src.name+' · '+message+' · 누끼 시작')
            import edit_timing
            calls=[]
            token=edit_timing.active.set(calls)
            try:
                self.log('누끼 작업 중 '+src.name)
                dst.parent.mkdir(exist_ok=True)
                initial=[]
                def predictor(rgb):
                    t=time.perf_counter()
                    backend.session()
                    ready=time.perf_counter()
                    item['timing']['session_ready']=round(ready-t,3)
                    a=backend.predict(rgb)
                    if item['row'][2] in ('정면','후면') and '--baseline' not in sys.argv:
                        report=item['local850']=dict(predictor.route_context) if hanger_ai.enabled() else {}
                        try:
                            import matte850
                            standard=getattr(getattr(self,'ai84',None),'standard',False)
                            a=matte850.refine(rgb,a,standard,report)
                        except Exception as exc:
                            report['warning']='추가 AI 검사 보류 · '+str(exc)[:100]
                        self.log('8.5 로컬 누끼 · '+str(report))
                    initial[:]=[Image.fromarray(np.uint8(np.clip(a*255,0,255)))]
                    item['timing']['prediction']=round(time.perf_counter()-ready,3)
                    item['timing']['model']=round(time.perf_counter()-t,3)
                    return a
                import hanger_ai
                predictor.route_context={'cache_enabled':True}
                master='png' if 'png' in qa.FORMATS else 'preview'
                if outputs.get(master,{}).get('state')=='성공':
                    with Image.open(qa.inside(self.root,outputs[master]['path'])) as old:
                        im=old.copy()
                    notes=item.get('note','')
                    item['timing']={'cached_png':True}
                    meta=item.get('studio6',{})
                    for key in ('rotation','transform'):
                        if key in meta:im.info['studio_'+key]=meta[key]
                    if qa.digest(qa.inside(self.root,outputs[master]['path']))!=outputs[master]['sha256']:
                        raise ValueError('기존 이미지 변경 감지 · 재생성 중지')
                else:
                    product=((item.get('catalog') or {}).get('product') or {}).get('name','')
                    im,notes=extract(src,predictor,item['row'][2] in ('세부','확인'),role=item['row'][2],aligned=remember,product=product)
                    item['protect_shape']='원단 보호 · 중심 정렬' in notes or '선대칭 보류' in notes
                    item['pre_symmetry']=reference!=src
                    item['hanger_prepared']='누끼 전 ' in notes
                    if item['hanger_prepared']:self.log('옷걸이 선처리 완료 · '+src.name)
                    if '선대칭 보류' in notes:self.log(src.name+' · '+notes)
                skip=self.qa.data.get("skip_review",False)
                item.pop('inspection_error',None)
                if not skip and not item['timing'].get('cached_png') and item['row'][2] in ('정면','후면') and '--baseline' not in sys.argv:
                    import restore
                    try:
                        import recheck
                        im,notes=recheck.run(im,reference,self.root,notes,sys.argv)
                        if '--pins' in sys.argv and '마네킹 경계' not in notes:
                            import audit32
                            im,extra=audit32.repair(self.root,reference,im)
                            notes+=extra
                    except Exception as err:
                        notes+=' · 복원 오류 확인 '+str(err)[:100]
                        self.log(notes)
                profiles=self.qa.data.get('profiles',{})
                if profiles and initial and item['row'][2] in ('정면','후면') and '--baseline' not in sys.argv:
                    import personal67
                    try:
                        im,messages=personal67.batch(personal67.HOME,profiles,im,reference,item,control6.folder(self.root,src),sys.argv)
                    except Exception as exc:
                        messages=['학습 보정 보류 · 복원부 확인 '+str(exc)[:100]]
                    item['personal67']=messages
                    if messages:notes+=' · '+' · '.join(messages)
                if initial and '--baseline' not in sys.argv:
                    if '--no-fringe' not in sys.argv:
                        im,n=control6.edge(im)
                        if n:notes+=f' · 경계 RGB {n}픽셀'
                if reference==src and initial and not item.get('protect_shape') and item['row'][2]=='정면' and '--baseline' not in sys.argv and '마네킹' not in notes:
                    try:
                        import fit710
                        im,extra=fit710.apply(im,item['row'][0],sys.argv)
                        notes+=extra
                        if '--shape-fit' in sys.argv and item['row'][0].endswith('상의') and '기준점 보류' in extra:
                            import outline8
                            im,extra=outline8.refine(im)
                            notes+=extra
                    except Exception as exc:
                        notes+=' · 8.0 보정 보류 '+str(exc)[:100]
                if initial and item['row'][2] in ('정면','후면') and item['row'][0].endswith(('상의','긴옷')) and '--baseline' not in sys.argv and '마네킹' not in notes and '--fabric' in sys.argv and '후면 밝은 목둘레 원단 보존' not in notes:
                    try:
                        import neck81
                        candidate,detail=neck81.repair(im)
                        if detail:
                            _,residual=neck81.repair(candidate)
                            if residual:notes+=' · 옷걸이 잔존 의심 · 복원 보류 확인'
                            else:
                                im=candidate
                                notes+=detail
                    except Exception as exc:
                        notes+=' · 8.1 목선 복원 보류 확인 '+str(exc)[:90]
                if initial and item['row'][2] in ('정면','후면') and '--baseline' not in sys.argv and '--no-fringe' not in sys.argv:
                    try:
                        import edge82
                        im,extra=edge82.refine(im,reference)
                        notes+=extra
                    except Exception as exc:
                        notes+=' · 경계 보정 보류 확인 '+str(exc)[:80]
                if initial and item['row'][2] in ('정면','후면') and '--baseline' not in sys.argv:
                    import detail832
                    kind='long' if item['row'][0].endswith('긴옷') else 'bottom' if item['row'][0].endswith('하의') else 'other'
                    im,extra=detail832.finish(im,reference,kind,'--pins' in sys.argv,item['row'][2]=='정면')
                    if kind=='bottom' and item.get('pre_symmetry'):
                        import views
                        extra+=views.detached_side_rail(im)
                    if kind in ('bottom','long') and '--shape-fit' not in sys.argv and (kind=='long' or '집게 2곳 보정' in notes):
                        try:
                            import fabric901
                            use_model=not hanger_ai.enabled() and bool(getattr(getattr(self,'ai84',None),'standard',False))
                            im,record=fabric901.run(im,src,kind,item['row'][2],use_model)
                            item['fabric901']=record
                            if record['events']:self.log('원단 보호 · '+' / '.join(record['events']))
                            if record['candidates']:
                                self.log('LaMa 허리 후보 · '+str(sum(c[-1] for c in record['candidates']))+'곳 채택 / '+str(len(record['candidates']))+'곳 검사')
                        except Exception as exc:
                            item['fabric901']=dict(regions=[],events=[],warnings=['부분 보정 보류 · '+type(exc).__name__])
                            self.log('원단 복원 보류 · '+str(exc)[:95])
                    notes+=extra
                    if item['row'][0].endswith('민소매'):
                        try:
                            import vest852
                            im,item['repair852']=vest852.inspect(im,True,'--pins' in sys.argv)
                            if item['repair852']:notes+=' · 민소매 부분 보정 재확인'
                        except Exception:
                            item['repair852']=['민소매 보정 보류']
                        try:
                            import vest853
                            im,item['repair853']=vest853.run(im,reference,'--pins' in sys.argv)
                            if item['repair853']['events']:
                                self.log('민소매 자동 재작업 · '+' / '.join(item['repair853']['events']))
                        except Exception as exc:
                            self.log('민소매 재작업 보류 · '+type(exc).__name__)
                            item['repair853']=dict(regions=[],warnings=['민소매 재작업 보류'],events=[],issues=[],attempts=0)
                if reference==src and '--shape-fit' in sys.argv and item['row'][0].endswith('민소매'):
                    try:
                        import ribfit
                        fitted=ribfit.fit(im)
                        if fitted is not im:
                            im=fitted
                            notes+=' · 골지 옆선 및 밑단 보정'
                            self.log('골지 옆선 및 밑단 보정')
                    except Exception as exc:
                        self.log('골지 형태 보정 보류 · '+str(exc))
                if initial and item['row'][2] in ('정면','후면') and not item['row'][0].endswith('하의') and '--baseline' not in sys.argv:
                    try:
                        import hanger920
                        candidate,hr=hanger920.repair(im,item['row'][2]=='정면',reference)
                        if hr.get('box'):
                            hanger920.compare(self.root,src,im,candidate,hr)
                            im=candidate
                            notes+=' · '+' · '.join(hr['events'])
                            self.log(src.name+' · '+' · '.join(hr['events']+hr['warnings']))
                        item['hanger920']=hr
                    except Exception as exc:
                        item['hanger920']=dict(warnings=['옷걸이 보정 보류 · '+str(exc)[:100]])
                        self.log(str(item['hanger920']))
                if (skip or not initial) and not item['timing'].get('cached_png') and not outputs:
                    im=self.curve_main(src,item,im)
                if not item['timing'].get('cached_png'):
                    item.pop('parts_retry',None)
                    item.pop('collar_retry',None)
                    item.pop('aligned_check',None)
                    item.pop('zipper_edit',None)
                    item.pop('zipper_warning',None)
                    if (skip or not initial) and '--baseline' not in sys.argv:
                        import zipper_detail
                        im=zipper_detail.protect(im,reference,item,self.log)
                        import detail_audit
                        item['note']=notes
                        im=detail_audit.process(im,reference,item,self.log)
                        if '--shape-fit' in sys.argv:
                            import collar_retry
                            im=collar_retry.apply(im,src,item,self.log)
                            if item.get('collar_retry'):notes+=' · '+item['collar_retry']['description']
                            import parts_retry
                            im=parts_retry.apply(im,item,self.log)
                            for change in item.get('parts_retry',{}).get('edits',[]):
                                notes+=' · '+change['description']
                        if item.get('zipper_edit'):notes+=' · '+item['zipper_edit']['description']
                item['note']=notes
                item['timing']['prepare_total']=round(time.perf_counter()-started,3)
                formats=qa.work_formats(skip)
                for ext in formats:
                    if outputs.get(ext,{}).get('state')=='성공':continue
                    t=time.perf_counter()
                    final=dst.with_suffix('.'+ext)
                    if ext=='preview':
                        final=control6.folder(self.root,src)/'검수용.png'
                        final.parent.mkdir(parents=True,exist_ok=True)
                    if final.exists():final=final.with_name(final.stem+'_'+qa.uuid.uuid4().hex[:10]+final.suffix)
                    tmp=final.with_name(qa.uuid.uuid4().hex+'.part')
                    try:
                        export(tmp,ext,im,src)
                        qa.verified(tmp,im)
                        control6.exportcheck(tmp,im,ext)
                        sha=qa.digest(tmp)
                        tmp.rename(final)
                        outputs[ext]=dict(state='성공',path=final.relative_to(self.root).as_posix(),sha256=sha)
                    except Exception as err:
                        outputs[ext]=dict(state='실패',error=str(err)[:180])
                        self.log(ext+' 저장 오류 '+str(err))
                    finally:
                        tmp.unlink(missing_ok=True)
                        item['timing'][ext]=round(time.perf_counter()-t,3)
                ok=sum(outputs.get(ext,{}).get('state')=='성공' for ext in formats)
                item['row'][3]='성공' if ok==len(formats) else '부분 성공' if ok else '실패'
                if not skip and ok==len(formats):
                    try:
                        if initial:
                            import inspection68
                            def retry():
                                return extract(src,None,False,2,item['row'][2])[0]
                            im,extra=inspection68.inspect(self.root,reference,item,sys.argv,
                                retry if reference==src and '--shape-fit' in sys.argv and not item.get('protect_shape') else None,lambda path,ext,img:export(path,ext,img,src),self.log,self.curve_main if reference==src and not item.get('protect_shape') else None,matte=initial[0])
                            if extra:notes+=' · '+extra
                            control6.logedit(self.root,reference,im,initial.pop(),item)
                        elif item['timing'].get('cached_png'):
                            for fmt in formats:
                                file=qa.inside(self.root,outputs[fmt]['path'])
                                qa.verified(file,im)
                                control6.exportcheck(file,im,fmt)
                                if qa.digest(file)!=outputs[fmt]['sha256']:
                                    raise ValueError('저장본 변경 감지')
                            self.log('기존 저장본 재검사 · '+src.name)
                        import edge82
                        item['edge82'],item['edgeWarnings']=edge82.inspect(im)
                        if item['row'][2] in ('정면','후면') and '--baseline' not in sys.argv:
                            import quality841
                            checks=quality841.inspect(im,'bottom' if item['row'][0].endswith('하의') else 'top','--pins' in sys.argv)
                            if item['row'][0].endswith('민소매'):
                                import vest852
                                checks=vest852.inspect(im)[1]+checks
                                action=item.get('repair853')
                                if action:
                                    import vest853
                                    post=vest853.recheck(im,action)
                                    action['after']=post
                                    rec=item.setdefault('review66',{})
                                    rec.setdefault('events',[]).extend(action['events'])
                                    rec.setdefault('initial_issues',[]).extend(action['issues'])
                                    rec['attempts']=rec.get('attempts',0)+action['attempts']
                                    if action['attempts']:
                                        rec['changed']=True
                                        msg='민소매 저장 후 재검사 · '+(' / '.join(post+action['warnings']) or '보정 영역 추가 경고 없음')
                                        rec['events'].append(msg)
                                        self.log(msg)
                                    checks.extend(post+action['warnings'])
                                    import protect900
                                    checks=protect900.review(checks,action,im.width)
                                checks.extend(w for w in item.get('repair852',[]) if '보류' in w or '재확인' in w)
                            checks.extend(item.get('studio6',{}).get('warnings',[]))
                            checks.extend(item.get('hanger920',{}).get('warnings',[]))
                            changes=item.get('fabric901',{})
                            checks.extend(changes.get('warnings',[]))
                            if changes.get('events'):
                                item.setdefault('review66',{}).setdefault('events',[]).extend(changes['events'])
                            if item.get('local850',{}).get('warning'):checks.append(item['local850']['warning'])
                            item['edgeWarnings']=list(item['edgeWarnings'])+checks
                            if checks:self.log('확대 검수 · '+' / '.join(checks))
                        self.qa.inspect(item,im,notes)
                    except Exception as exc:
                        item['inspection_error']='저장 후 검수 오류 · '+str(exc)[:100]
                        item.setdefault('issues',[]).append(item['inspection_error'])
                        item.setdefault('checks',{})['자동검수']='미완료'
                        self.log(item['inspection_error'])
                if item.get('aligned_check') and not item['timing'].get('cached_png') and ok==len(formats):
                    import detail_audit
                    detail_audit.bind(item)
                if self.reviewer is not None and not skip and not self.stop.is_set():
                    try:
                        self.reviewer.check(self.root,item,self.log)
                    except Exception:
                        item['api_review']=dict(status='미완료',details=['검수 처리 오류'])
                        self.log('API 검수 미완료 · 저장된 편집 결과 유지')
                elif self.reviewer is not None and self.stop.is_set() and item['row'][3]=='성공':
                    item['api_review']=dict(status='미완료',details=['작업 중지'])
                if im.info.get('icc_profile'):item['checks']['ICC']='보존 확인' if ok==len(formats) else '일부 미확인'
                if ok==len(formats) and not item.get('protect_shape') and item['row'][0].endswith(('상의','긴옷')) and '--baseline' not in sys.argv:
                    try:
                        import catalog691
                        candidate=catalog691.finish(im)
                        if candidate is not None:
                            target=self.root/'정렬시안'/item['row'][0]/(src.stem+'.png')
                            target.parent.mkdir(parents=True,exist_ok=True)
                            if not target.exists():
                                export(target,'png',candidate)
                                item['catalog_preview']=target.relative_to(self.root).as_posix()
                                self.log('정렬시안 · 목선 및 복원부 확인 '+src.name)
                        import sym692
                        aligned=sym692.fit(candidate if candidate is not None else im)
                        if aligned:
                            preview,marks=aligned
                            dst692=self.root/'대칭시안'/item['row'][0]/(src.stem+'.png')
                            dst692.parent.mkdir(parents=True,exist_ok=True)
                            if not dst692.exists():
                                export(dst692,'png',preview)
                                item['symmetry_preview']=dst692.relative_to(self.root).as_posix()
                                item['symmetry_points']=marks
                                self.log('대칭시안 · 어깨와 소매 확인 '+src.name)
                            del preview
                        del aligned,candidate
                    except Exception as exc:self.log('정렬시안 보류 '+str(exc))
                if '--photoshop' in sys.argv and 'psd' in qa.FORMATS and ok==len(formats):
                    try:
                        from ps_agent import prepare
                        self.log(str(prepare(src,qa.inside(self.root,outputs['psd']['path']))))
                    except Exception as err:item['error']=str(err)
            except Exception as err:
                item['row'][3]='실패'
                item['error']=str(err)[:200]
                self.log('보정 확인 필요 '+src.name+' '+str(err))
            finally:
                edit_timing.active.reset(token)
                item.setdefault('timing',{})['inference']=calls
                if temp_ref is not None:
                    try:
                        temp_ref.unlink(missing_ok=True)
                        temp_ref.parent.rmdir()
                    except OSError:self.log('대칭 임시 파일 정리 확인')
                if im is not None:im.close()
                self.progress(result=item['row'][3]=='성공')
                elapsed=time.perf_counter()-started
                item['timing']['total']=round(elapsed,3)
                try:
                    peak,n=usage()
                    if calls:self.log('AI 실행 · '+' / '.join(f'{name} {seconds:.2f}초'+('' if state=='ok' else ' '+state) for name,seconds,state in calls))
                    self.log(f"{qa.storage_label(item['row'][3])} · {src.name} · {elapsed:.2f}초 · 평균 CPU {100*(time.process_time()-cpu)/elapsed/n:.1f}% · 최대 RAM {peak:.0f} MiB")
                except Exception:pass
                if '--batch' in sys.argv or '--resume' in sys.argv:self.qa.save()

def files(folder):
    return {p:(s.st_size,s.st_mtime_ns) for p in folder.iterdir()
        if p.suffix.lower() in ('.jpg','.jpeg','.png','.webp') and (s:=file_stamp(p))}

def file_stamp(p):
    try:return p.stat() if p.is_file() else None
    except FileNotFoundError:return None

def features(path):
    with Image.open(path) as im:
        im.thumbnail((850,850))
        gray=np.asarray(__import__('landscape912').upright(im).convert('L'))
    points,desc=cv.ORB_create(900,fastThreshold=9).detectAndCompute(gray,None)
    return np.float32([k.pt for k in points]),desc

def similarity(a,b):
    if a[1] is None or b[1] is None or len(b[1])<2:return 0
    matches=[x for x,y in cv.BFMatcher(cv.NORM_HAMMING).knnMatch(a[1],b[1],k=2)
             if x.distance<.75*y.distance]
    if len(matches)<6:return 0
    src=np.float32([a[0][m.queryIdx] for m in matches])
    dst=np.float32([b[0][m.trainIdx] for m in matches])
    _,mask=cv.estimateAffinePartial2D(src,dst,ransacReprojThreshold=4)
    return int(mask.sum()) if mask is not None else 0

def consecutive(a,b):
    nums=[re.search(r'(\d+)$',p.stem) for p in (a,b)]
    return not all(nums) or int(nums[1][1])==int(nums[0][1])+1

def long_pairs(groups,shots):
    result=[]
    for anchor,rows in groups:
        full=[j for j,(_,role) in enumerate(rows) if role in ('정면','후면')]
        if not anchor or anchor[0]!='long' or len(full) not in (2,4):
            result.append((anchor,rows))
            continue
        features=[]
        for j in full:
            with Image.open(rows[j][0]) as im:
                im.draft('RGB',(600,900))
                a=np.asarray(im.convert('RGB').resize((600,900)))
            gray=cv.cvtColor(a,cv.COLOR_RGB2GRAY)
            colour=np.median(a[250:600,200:250],axis=(0,1))
            edges=np.count_nonzero(cv.Canny(gray,25,50)[170:520,260:340])
            front=edges+5000*(np.percentile(gray[155:300,270:330],95)>150)
            features.append((colour,front))
        cuts=[0,len(rows)]
        if len(full)==4:
            dist=[np.linalg.norm(x[0]-y[0]) for x,y in zip(features,features[1:])]
            if dist[1]>max(12,1.6*max(dist[0],dist[2])) and full[2]==full[1]+1:
                cuts.insert(1,full[2])
            else:
                result.append((anchor,rows))
                continue
        rows=rows.copy()
        for pair,(start,stop) in enumerate(zip(cuts,cuts[1:])):
            (a,u),(b,v)=features[2*pair:2*pair+2]
            if max(a.max(),b.max())<130 and max(u,v)>1.45*min(u,v)+300:
                for j,front in zip(full[2*pair:2*pair+2],(u>v,v>u)):
                    rows[j]=(rows[j][0],'정면' if front else '후면')
            result.append((shots.get(rows[start][0],anchor),rows[start:stop]))
    return result

def split_candidates(groups,shots):
    # A single contrasting full view next to a complete set, never auto-merge.
    out=[]
    for anchor,rows in groups:
        if out and anchor and anchor[0]=='top' and rows[0][1]=='정면':
            prev,prior=out[-1]
            last=prior[-1][0]
            first=rows[0][0]
            isolated=len(rows)==1 or rows[1][1]=='정면'
            if (prev and prev[0]==anchor[0] and isolated and prior[-1][1]=='후면'
                and any(r=='정면' for _,r in prior) and consecutive(last,first)
                and np.linalg.norm(shots[last][1]-anchor[1])>25):
                out.append((anchor,rows[:1]))
                if len(rows)>1:
                    rest=rows[1:]
                    out.append((shots[rest[0][0]],rest))
                continue
        out.append((anchor,rows))
    # A colour shift can split a lone back immediately before the reverse shot.
    fixed=[]
    for i,(anchor,rows) in enumerate(out):
        if fixed and anchor and anchor[0]=='top' and len(rows)==1 and rows[0][1]=='후면' and i+1<len(out):
            prev,prior=fixed[-1]
            nxt,after=out[i+1]
            back=rows[0][0]
            if (prev and nxt and prev[0]==nxt[0]=='top' and len(after)==1
                and after[0][1]=='정면' and prior[0][1]=='정면' and len(prior)>1
                and all(r=='세부' for _,r in prior[1:])
                and consecutive(prior[-1][0],back) and consecutive(back,after[0][0])
                and np.linalg.norm(anchor[1]-prev[1])<np.linalg.norm(anchor[1]-nxt[1])):
                fixed[-1]=(prev,prior+rows)
                continue
        fixed.append((anchor,rows))
    separated=[]
    for anchor,rows in fixed:
        full=[j for j,(_,role) in enumerate(rows) if role in ('정면','후면')]
        if len(full)==4 and full[2]==full[1]+1 and min(full[1]-full[0],full[3]-full[2])>=3:
            k=full[2]
            separated.extend([(anchor,rows[:k]),(shots[rows[k][0]],rows[k:])])
        else:separated.append((anchor,rows))
    for j in range(len(separated)-1):
        a,r=separated[j]
        b,q=separated[j+1]
        if not a or not b or a[0]!='bottom' or b[0]!='bottom' or len(q)!=1:continue
        full=[k for k,(_,role) in enumerate(r) if role in ('정면','후면')]
        if len(full)==3 and full[2]==full[1]+1 and len(r)-full[2]>=3 and q[0][0] in shots:
            k=full[2]
            p=r[k][0]
            if p in shots and np.linalg.norm(shots[p][1]-b[1])<18:
                separated[j]=(a,r[:k])
                separated[j+1]=(shots[p],[(p,'정면')]+r[k+1:]+[(q[0][0],'후면')])
    return long_pairs(separated,shots)

def candidate_links(groups,shots):
    links={}
    for idx,(anchor,rows) in enumerate(groups):
        if not idx or not anchor or len(rows)!=1 or anchor[0]!='top':continue
        prev,prior=groups[idx-1]
        p,r=rows[0]
        last,side=prior[-1]
        if (prev and prev[0]==anchor[0] and r=='정면' and side=='후면'
            and any(role=='정면' for _,role in prior) and consecutive(last,p)
            and np.linalg.norm(shots[last][1]-anchor[1])>18):
            links[p]=f'{idx:03d}'
    return links

def regroup(groups,flags,log):
    from functools import lru_cache
    cached=lru_cache(maxsize=8)(features)
    full=[[p for p,r in rows if r in ('정면','후면')][:2] for _,rows in groups]
    revised=[[] for _ in groups]
    for i,(_,rows) in enumerate(groups):
        for p,r in rows:
            target=i
            if r=='세부' and len(groups)>1:
                try:
                    scores=[(max((similarity(cached(p),cached(q)) for q in full[j]),default=0),j)
                            for j in range(max(0,i-1),min(len(groups),i+2))]
                    scores.sort(reverse=True)
                    best,j=scores[0]
                    if best>=12 and best>=2*scores[1][0]:
                        if j!=i:flags[p]=f'인접 제품 {j+1:03d} 유사 · 이동 전 확인 ({best}점)'
                    elif best<6:flags[p]='특징 부족 · 순서 기준'
                    else:flags[p]='제품 경계 확인'
                except Exception:flags[p]='비교 실패 · 순서 기준'
            revised[target].append((p,r))
    return [(a,rows) for (a,_),rows in zip(groups,revised) if rows]

def corrected(source,decisions=None):
    buckets={}
    seen=set()
    base=source.resolve()
    with (source/('분류수정.csv' if (source/'분류수정.csv').is_file() else '분류표.csv')).open(encoding='utf-8-sig',newline='') as f:
        for row in csv.DictReader(f):
            original,name,role=row['제품 폴더'],row['원본 파일'],row['유형 추정'].strip()
            key=(row.get('수정 그룹') or '').strip() or original.split('_')[0]
            if not re.fullmatch('[0-9]{1,6}',key) or role not in ('정면','후면','세부','확인','택'):
                raise ValueError('수정 그룹은 숫자, 유형은 정면/후면/세부/확인/택만 허용')
            if name.startswith(("'=","'+","'-","'@")):name=name[1:]
            if not re.fullmatch(r'[0-9]+_[^/\\:\x00-\x1f]+',original) or Path(name).name!=name or ':' in name:
                raise ValueError('원본 경로 변경 불가')
            path=(base/original/'원본'/name).resolve()
            if not path.is_relative_to(base) or not path.is_file() or path in seen or path.suffix.lower() not in ('.png','.jpg','.jpeg','.webp'):
                raise ValueError('원본 누락 또는 중복 '+name)
            answer=row.get('사용자 판단','')
            if decisions is not None and answer in ('동일 제품','후면으로 연결','다른 제품','리버서블'):
                decisions[path]=answer
            seen.add(path)
            buckets.setdefault(int(key),[]).append((path,role))
    expected={p.resolve() for folder in base.glob('[0-9]*_*/원본') for p in files(folder)}
    if seen!=expected or not seen:raise ValueError('분류표와 원본 목록 불일치')
    return list(buckets.values())

def review55(root):
    import base64, io, html
    from urllib.parse import quote
    with (root/'분류표.csv').open(encoding='utf-8-sig',newline='') as f:
        rows=list(csv.reader(f))[1:]
    cards=[]
    for group,name,role,note,manual,link in rows:
        if name.startswith(("'=","'+","'-","'@")): name=name[1:]
        rel=Path(group)/'원본'/name
        try:
            with Image.open(root/rel) as a:
                a.draft('RGB',(320,400))
                a.thumbnail((320,400))
                buf=io.BytesIO()
                __import__('landscape912').upright(a).convert('RGB').save(buf,'JPEG',quality=83)
            pic='<img alt="원본 보기" src="data:image/jpeg;base64,'+base64.b64encode(buf.getvalue()).decode()+'">'
        except (OSError,ValueError):
            pic='미리보기 없음'
            note=note or '파일 확인'
        flag=bool(note or link or role=='확인')
        g,n,r,t=map(html.escape,[group,name,role,note or ('유형 확인' if flag else '')])
        cards.append(f'<article class="{"check" if flag else "ok"}"><a target="_blank" href="{quote(rel.as_posix())}">{pic}</a><b>{g} · {r}</b>{n}<strong>{t}</strong></article>')
    total=sum('class="check"' in c for c in cards)
    page="""<!doctype html><html lang="ko"><meta charset="utf-8"><title>옷결 6.9.0 IS-Net · 분류 검토</title>
<style>body{margin:0;background:#f4f3ee;color:#193d35;font:14px/1.6 Malgun Gothic,sans-serif}header{position:sticky;top:0;padding:18px 4%;background:#173e36;color:white}header a{color:white;margin:0 22px}main{display:grid;grid-template-columns:repeat(auto-fill,minmax(225px,1fr));gap:16px;padding:24px 4%}article{background:white;padding:14px;overflow-wrap:anywhere;border-radius:9px}img{width:100%;height:290px;object-fit:contain}b,strong{display:block}strong{color:#a54012}.check{box-shadow:inset 0 0 0 2px #d58949}body:has(input:checked) .ok{display:none}</style>
<header><b>옷결 6.9.0 IS-Net　 /　 분류 검토</b>"""
    page+=f'전체 {len(rows)}장　<label><input type="checkbox"> 검토 대상 {total}장만 보기</label><a href="분류표.csv">분류표 열기</a>사진을 누르면 원본이 열립니다.</header><main>'
    import json
    data=json.dumps(rows,ensure_ascii=True).replace('<',r'\u003c')
    page=page.replace('</header>',"""<div><button onclick="moveGroup()">그룹 병합</button> <button onclick="undo()">실행 취소</button> <button onclick="save()">수정 저장</button> <span id="msg">한 장 이동은 그룹 번호 변경 · 분리는 새 번호 입력</span></div></header>""")
    page+=''.join(cards)+r"""</main><style>button,select,input{padding:6px;margin:3px}article input{width:76px}.changed{background:#def3ed}</style><script>
const rows=DATA, cards=[...document.querySelectorAll('article')], stack=[];
const state=rows.map(r=>[r[2],Number(r[0].split('_')[0])]);
function update(){if(typeof syncPairs==="function" && document.querySelector("[data-pair]"))syncPairs();cards.forEach((c,i)=>{
 c.querySelector('select').value=state[i][0];c.querySelector('input').value=state[i][1];
 c.classList.toggle('changed',state[i][0]!=rows[i][2]||state[i][1]!=Number(rows[i][0].split('_')[0]));
})}
function checkpoint(){stack.push(JSON.stringify(state));document.querySelector('#msg').textContent='변경됨 · 저장 필요'}
function valid(n){return /^[0-9]{1,6}$/.test(n)&&Number(n)>0}
cards.forEach((c,i)=>{
 c.insertAdjacentHTML('beforeend','<label>그룹<input type="number" min="1" max="999999"></label><select><option>정면</option><option>후면</option><option>세부</option><option>확인</option><option>택</option></select>');
 c.onchange=()=>{let n=c.querySelector('input').value;if(!valid(n)){alert('1~999999 입력');return update()}
 checkpoint();state[i]=[c.querySelector('select').value,+n];update()}
});update();
function moveGroup(){let a=prompt('이동할 그룹 번호'),b=prompt('합칠 대상 그룹 번호');if(!valid(a)||!valid(b))return;
 checkpoint();state.forEach(r=>{if(r[1]==+a)r[1]=+b});update()}
function undo(){if(stack.length){state.splice(0,state.length,...JSON.parse(stack.pop()));update();document.querySelector('#msg').textContent='되돌림 · 저장 필요'}}
const panel=document.createElement('section');
document.querySelector('main').before(panel);
panel.style.cssText="padding:0 4%;background:#e7eee9";
rows.forEach((r,i)=>{
 if(!/분류 확인|리버서블|유사색|비슷한 제품|중복/.test(r[3])||!['정면','후면'].includes(r[2]))return;
 const prior=rows.slice(0,i).map((x,k)=>k).filter(k=>['정면','후면'].includes(rows[k][2]));
 const j=prior.findLast(k=>r[3].includes(rows[k][1]))??prior.findLast(k=>Number(rows[k][0].split('_')[0])===Number(r[5]))??prior.at(-1);
 if(j===undefined)return;
 const box=document.createElement('article');panel.append(box);
 const title=document.createElement('b');title.textContent=rows[j][1]+' ↔ '+r[1]+' · '+r[3];box.append(title);
 for(const k of [j,i]){const pic=cards[k].querySelector('img');if(pic){const clone=pic.cloneNode();clone.style.width='46%';box.append(clone)}}
 box.append(document.createElement('br'));
 for(const label of ['동일 제품','후면으로 연결','다른 제품','리버서블','나중에 확인']){
  const b=document.createElement('button');b.textContent=label;box.append(b);
  b.onclick=()=>{
   if(label==='나중에 확인'){box.hidden=true;return}
   checkpoint();
   const from=state[i][1],to=state[j][1];
   if(label==='다른 제품'){
    if(from===to){const id=Math.max(...state.map(x=>x[1]))+1;
     state.slice(i).forEach(x=>{if(x[1]===from)x[1]=id})}
   }else if(label==='후면으로 연결'){state[i][0]='후면';state[i][1]=to}
   else state.forEach(x=>{if(x[1]===from)x[1]=to});
   state[i][2]=label;update();
  }
 }
 const result=document.createElement('strong');box.append(result);box.dataset.pair=i;
});
function syncPairs(){panel.querySelectorAll('[data-pair]').forEach(box=>box.querySelector('strong').textContent=state[+box.dataset.pair][2]||'판단 대기')}
syncPairs();
async function save(){
 const table=[['제품 폴더','원본 파일','유형 추정','검토 사항','수정 그룹','리버서블 예상 원제품 번호','사용자 판단'],...rows.map((r,i)=>[r[0],r[1],state[i][0],r[3],state[i][1],r[5],state[i][2]||""])];
 const blob=new Blob(['\ufeff'+table.map(r=>r.map(x=>'"'+String(x).replaceAll('"','""')+'"').join(',')).join('\r\n')],{type:'text/csv'});
 const name='분류수정.csv';
 try{if(window.showSaveFilePicker){let h=await showSaveFilePicker({suggestedName:name});if(h.name!==name)return alert(name+' 이름을 사용하세요');let w=await h.createWritable();await w.write(blob);await w.close()}
 else{let a=document.createElement('a');a.download=name;a.href=URL.createObjectURL(blob);a.click()}
 document.querySelector('#msg').textContent='분류수정.csv를 분류표 옆에 둔 뒤 해당 폴더로 일괄 편집 시작'}
 catch(e){alert('저장 미완료 '+e.message)}
}
</script></html>""".replace('DATA',data,1)
    (root/'분류검토.html').write_text(page,encoding='utf8')

def new_session_dir(out):
    stamp = time.strftime('옷결_%Y%m%d_%H%M%S')
    for index in range(1000):
        root = out / (stamp if not index else f'{stamp}_{index:03d}')
        try:
            root.mkdir(parents=True)
            return root
        except FileExistsError:
            continue
    raise FileExistsError('작업 폴더 이름 충돌')


def main():
    if '--openai-edit' in sys.argv:raise ValueError('이 버전은 로컬 편집만 지원합니다.')
    sys.stdout.reconfigure(encoding='utf-8',line_buffering=True)
    source,out=map(lambda p:Path(p).resolve(),sys.argv[1:3])
    if source==out and '--resume' not in sys.argv:raise ValueError('서로 다른 폴더를 선택하세요')
    resume='--resume' in sys.argv
    catalog=None
    if not resume and '--catalog' in sys.argv:
        from sku_catalog import Catalog
        try:catalog=Catalog(sys.argv[sys.argv.index('--catalog')+1],'--check-tags' in sys.argv)
        except Exception as exc:
            print('상품표 등록 실패 · '+str(exc))
            raise SystemExit(1)
    if not resume:
        root = new_session_dir(out)
    else:
        root = source
        if not (root/'qa_manifest.json').is_file():raise ValueError('6.8.0 작업 결과 폴더를 선택하세요')
    import msvcrt
    guard=(root/'.session.lock').open('a+b')
    guard.seek(0)
    msvcrt.locking(guard.fileno(),msvcrt.LK_NBLCK,1)
    lock=threading.Lock()
    def log(s):
        with lock:
            print(s)
            with (root/'작업기록.txt').open('a',encoding='utf8') as stream:print(time.strftime('%H:%M:%S'),s,file=stream)
    seen={} if '--existing' in sys.argv else files(source)
    sess=Session(root,log)
    sess.catalog=catalog
    if catalog:log('상품 정보 연동 · '+catalog.summary)
    sess.qa=qa.Audit(source,root,resume)
    qa.set_formats(sess.qa.data,resume,sys.argv)
    if '--sort-only' not in sys.argv:
        log('저장 형식 · '+' + '.join(ext.upper() for ext in qa.FORMATS))
    if not resume:sess.qa.data['skip_review']='--skip-review' in sys.argv
    import precision851
    sess.reviewer=precision851.configure(sys.argv,sys.stdin,sess.qa.data.get('skip_review'))
    log('작업 위치 · '+str(root))
    if sess.reviewer:log('OpenAI 정밀검수 사용 · 편집 저장 성공 컷만 전송 · '+sess.reviewer.model)
    elif '--precision-review' in sys.argv:log('검수 제외 작업 · API 전송 안 함')
    else:log('로컬 처리 · OpenAI 전송 안 함')
    log('검수 제외' if sess.qa.data.get('skip_review') else '저장 후 자동 검수 사용')
    import personal67
    if not resume:
        sess.qa.data['profiles']=personal67.read(personal67.HOME/'deployment.json',{}).get('active',{})
    log('개인 학습 적용 · '+(', '.join(sess.qa.data.get('profiles',{})) or '꺼짐'))
    if resume:
        if sess.qa.data.get('baseline',False) and '--baseline' not in sys.argv:sys.argv.append('--baseline')
    else:sess.qa.data['baseline']='--baseline' in sys.argv
    if not resume:sess.qa.data['all_cuts']='--all-cuts' in sys.argv and '--sort-only' not in sys.argv
    if '--sort-only' not in sys.argv:log('누끼 범위 · '+('모든 제품 (세부·확인 포함)' if sess.qa.data.get('all_cuts') else '정면·후면'))
    if not resume:sess.qa.data['fast_png']='--fast-png' in sys.argv
    elif sess.qa.data.get('fast_png') and '--fast-png' not in sys.argv:sys.argv.append('--fast-png')
    if not resume:sess.qa.data['shape_fit']='--shape-fit' in sys.argv
    elif sess.qa.data.get('shape_fit') and '--shape-fit' not in sys.argv:sys.argv.append('--shape-fit')
    if sess.qa.data.get('shape_fit'):log('형태 보정 시험 · 정면·후면만 판단')
    import hanger_ai
    if '--sort-only' not in sys.argv and hanger_ai.enabled():
        log('혼합형 편집 · 옷걸이·집게 정밀 검사 / 가려진 원단 국소 복원 / 일반 윤곽 선택 검사')
    if not resume:sess.qa.data['strength']=.65 if '--gentle' in sys.argv else 1.18 if '--strong' in sys.argv else 1.
    backend.strength=sess.qa.data.get('strength',1.)
    for key in ('fabric','mirror'):
        flag='--'+key
        if not resume:sess.qa.data[key]=flag in sys.argv
        elif key in sess.qa.data:
            if sess.qa.data[key] and flag not in sys.argv:sys.argv.append(flag)
            if not sess.qa.data[key] and flag in sys.argv:sys.argv.remove(flag)
    if not resume:sess.qa.data['pins']='--pins' in sys.argv
    elif sess.qa.data.get('pins') and '--pins' not in sys.argv:sys.argv.append('--pins')
    commands=queue.Queue()
    def read():
        for line in sys.stdin:
            cmd=line.strip()
            if '--batch' in sys.argv or resume:
                sess.command(cmd)
                continue
            commands.put(cmd)
        if '--batch' in sys.argv or resume:
            with sess.gate:
                if sess.paused:sess.command('stop-save')
        elif '--sort-only' not in sys.argv:commands.put('stop')
    threading.Thread(target=read,daemon=True).start()
    if resume:
        for job in sess.qa.pending():sess.progress(1);sess.jobs.put(job)
        log(f'재개 대상 {sess.jobs.qsize()}장')
        sess.jobs.put(None)
        sess.render()
        sess.finish_batch()
        return
    if '--sort-only' in sys.argv or '--batch' in sys.argv:
        snapshot=files(source)
        ordered=qa.ordered_files(snapshot,log,sess.times)
        sess.flags={}
        sess.shots={}
        sess.links={}
        count=0
        with (root/'분류표.csv').open('w',encoding='utf-8-sig',newline='') as report:
            sess.report=csv.writer(report)
            sess.report.writerow(['제품 폴더','원본 파일','유형 추정','검토 사항','수정 그룹','리버서블 예상 원제품 번호'])
            if not ordered and (source/'분류표.csv').exists():
                decisions={}
                import ai840
                sess.ai84=ai840.Classifier(log,profile_only=True)
                groups=corrected(source,decisions)
                if catalog:
                    for group in groups:
                        for photo,role in group:
                            if role=='택':catalog.inspect(photo,log)
                sess.decisions=decisions
                if (source/'분류수정.csv').is_file():log('분류수정.csv 적용')
                count=sum(map(len,groups))
                ordered=range(count)
                for rows in groups:
                    sess.manual_name=rows[0][0].parent.parent.name.split('_',1)[1]
                    sess.rows=rows
                    sess.finish()
            else:
                import sort831
                def stopped():
                    if '--batch' in sys.argv and sess.paused:sess.ready()
                    return '--sort-only' in sys.argv and not commands.empty() and commands.get()=='stop'
                import ai840
                sess.ai84=ai840.Classifier(log)
                groups=sort831.classify(ordered,sess,analyze,(catalog or tether_tags).inspect,stopped)
                sess.ai84.release()
                count=sum(len(rs) for _,rs in groups)
                sess.links=candidate_links(groups,sess.shots)
                for idx,(a,rs) in enumerate(groups[1:],1):
                    prior,prev=groups[idx-1]
                    first=rs[0][0]
                    if (a and prior and a[0]==prior[0]=='top' and rs[0][1]=='정면'
                        and all(r=='세부' for _,r in rs[1:]) and prev[-1][1]=='후면'
                        and any(r=='정면' for _,r in prev) and consecutive(prev[-1][0],first)
                        and np.linalg.norm(a[1]-prior[1])>18 and first in sess.shapes and prev[-1][0] in sess.shapes
                        and np.mean(abs(sess.shapes[first]-sess.shapes[prev[-1][0]]))<.035):
                        sess.links[first]=f'{idx:03d}'
                for p,num in sess.links.items():
                    sess.flags[p]='리버서블 후보 · 원제품 '+num+' 확인'
                    log(p.name+' · '+sess.flags[p])
                if count and not sess.shots:
                    log('전체컷 0장 · 자동 편집 불가 · 분류검토에서 정면과 후면 지정 필요')
                    for _,rows in groups:
                        for path,role in rows:
                            if role=='세부':sess.flags[path]='전체컷 없음 · 직접 확인'
                for sess.anchor,sess.rows in groups:
                    sess.live_name=getattr(sess,'batch_names',{}).get(sess.rows[0][0])
                    sess.finish()
        try:
            review55(root)
            log('분류검토.html 저장 완료')
        except Exception as e:
            log('검토 화면 생성 실패 · 분류표.csv 확인 '+str(e))
        if not sess.jobs.empty():
            sess.qa.save()
            log('분류 종료 · 예약된 누끼 저장 중')
            sess.jobs.put(None)
            sess.render()
        log(f'분류 {count}/{len(ordered)}장 · {sess.number}개 폴더')
        sess.finish_batch()
        return
    import os
    cores=os.cpu_count() or 1
    backend.thread_limit=min((4,2,3,4)[sess.pace],max(1,cores//2))
    cv.setNumThreads(min(3,backend.thread_limit))
    log('감시 모드 · '+('자동','촬영 우선','균형','고속 편집')[sess.pace]+f' · AI 최대 {backend.thread_limit}스레드')
    import ai840
    sess.ai84=ai840.Classifier(log)
    worker=threading.Thread(target=sess.render,daemon=True)
    worker.start()
    log('감시 시작 · '+str(root))
    pending={}
    action=''
    while True:
        if not action and not commands.empty():action=commands.get()
        try:now=files(source)
        except OSError as e:
            log('폴더 접근 오류 '+str(e))
            if action=='stop':break
            time.sleep(2);continue
        for p in list(pending):
            if p not in now:del pending[p]
        for p,stamp in now.items():
            if seen.get(p)!=stamp and pending.get(p,(None,))[0]!=stamp:
                pending[p]=(stamp,time.monotonic())
                sess.until=time.monotonic()+(3.5,5,0,0)[sess.pace]
        sess.priority(sess.pace==1 or time.monotonic()<sess.until)
        for p in sorted(pending,key=lambda p:(pending[p][0][1],p.name)):
            stamp,t=pending[p]
            if time.monotonic()-t<2:break
            try:
                with Image.open(p) as a:a.verify()
                with Image.open(p) as a:a.load()
                st=p.stat()
                if (st.st_size,st.st_mtime_ns)!=stamp:break
            except Exception:
                if time.monotonic()-t<12:break
                sess.qa.add(root/'미분류',p,'확인','저장 미완료')[3]='실패'
                log('저장 미완료 · 원본 확인 '+p.name)
            else:sess.add(p)
            seen[p]=stamp
            del pending[p]
        if action and not pending:
            sess.finish()
            if action=='stop':break
            action=''
            log('다음 제품 대기')
        time.sleep(.55)
    sess.until=0
    sess.priority(False)
    sess.finish()
    sess.jobs.put(None)
    worker.join()
    try:
        with (root/'분류표.csv').open('w',encoding='utf-8-sig',newline='') as out:
            w=csv.writer(out)
            w.writerow(['제품 폴더','원본 파일','유형 추정','검토 사항','수정 그룹','리버서블 예상 원제품 번호'])
            for item in sess.qa.data['items']:
                g,n,r,_,note=item['row']
                w.writerow([g,("'" if n.startswith(('=','+','-','@')) else '')+n,r,note,'',''])
        review55(root)
    except Exception as exc:log('분류검토 생성 실패 '+str(exc))
    sess.qa.finish(log);__import__('track65').capture(root,log)
if __name__=='__main__':main()






