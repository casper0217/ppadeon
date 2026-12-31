"""Local SKU lookup. Keep the existing garment suffix for the editing pipeline."""
from pathlib import Path
import re, sys, csv, unicodedata
from collections import defaultdict

def norm(s):
    return unicodedata.normalize('NFKC',str(s or '')).strip().upper()

def clean(s):
    return re.sub(r'[<>:"/\\|?*\x00-\x1f]+','-',s).strip(' .')

def cell(c):
    v=c.value
    if v is None:return ''
    if c.data_type=='e':raise ValueError('엑셀 오류 셀 확인 · '+c.coordinate)
    if isinstance(v,(float,int)) and not isinstance(v,bool):
        if int(v)!=v or len(str(int(v)))>15:raise ValueError(c.coordinate+' 코드는 텍스트 형식으로 저장하세요')
        return str(int(v)).zfill(len(c.number_format)) if re.fullmatch('0{1,64}',c.number_format or '') else str(int(v))
    return str(v).strip()

aliases={'상품명':'name','제품명':'name','품명':'name','상품명칭':'name','브랜드':'brand','색상':'color','컬러':'color','사이즈':'size','SIZE':'size','촬영코드':'code','품번':'style','스타일코드':'style','바코드':'barcode','바코드번호':'barcode','EAN':'barcode','SKU':'sku','상품코드':'sku','제품코드':'sku','QR':'qr','QR코드':'qr'}

class Catalog:
    def __init__(self,path,warn=True):
        import openpyxl,zxingcpp
        if not callable(getattr(zxingcpp,'read_barcodes',None)):raise RuntimeError('바코드 판독기 설치 확인')
        self.warn=warn
        self.index=defaultdict(list)
        self.readings={}
        self.results={}
        self.count=0
        book=openpyxl.load_workbook(path,read_only=True,data_only=True,keep_links=False)
        try:
            for sheet in book:
                if sheet.sheet_state!='visible':continue
                fields={}
                for line,row in enumerate(sheet.iter_rows(max_col=100),1):
                    if not fields:
                        if line>30:break
                        cols=[(aliases.get(re.sub(r'\s+','',norm(c.value))),j) for j,c in enumerate(row)]
                        cols=[(k,j) for k,j in cols if k]
                        names=dict(cols)
                        if 'name' not in names or not names.keys() & {'code','style','barcode','sku','qr'}:continue
                        if len(names)!=len(cols):raise ValueError(sheet.title+' · 중복된 상품 열')
                        fields=names
                        continue
                    r={k:cell(row[j]) for k,j in fields.items()}
                    get=lambda k:r.get(k,'')
                    style,size=get('style'),get('size')
                    combined='-'.join(v for v in (style,size) if v) if style else ''
                    code=get('code') or get('sku') or combined or get('barcode') or get('qr')
                    if not code and not get('name'):continue
                    if not get('name') or not code:raise ValueError(f'{sheet.title} {line}행 · 상품명 또는 코드 누락')
                    r['display']=code
                    self.count+=1
                    for k in {norm(v) for v in [code,style,combined,get('sku'),get('barcode'),get('qr')]}-{''}:
                        self.index[k].append(r)
        finally:book.close()
        if not self.count:raise ValueError('상품명과 품번·촬영코드·바코드 중 하나가 있는 상품표가 필요합니다.')
        self.summary=f'상품 {self.count}건 · 중복 식별값 {sum(len(v)>1 for v in self.index.values())}개'

    def inspect(self,path,log):
        from PIL import Image,ImageOps
        import zxingcpp,tether_tags
        self.readings.pop(path,None)
        with Image.open(path) as im:
            if im.width*im.height>65000000:return None,None,''
            im.draft('RGB',(1100,1100))
            im.thumbnail((2200,2200))
            gray=ImageOps.exif_transpose(im).convert('L')
            hits={norm(r.text) for r in zxingcpp.read_barcodes(gray) if r.valid and norm(r.text)}
        if hits:
            code=' | '.join(sorted(hits))
            self.readings[path]=hits
            log('바코드 인식 · '+clean(code)[:90])
            return None,None,'바코드 '+clean(code)[:90]
        stamp,zoom,tag=tether_tags.inspect(path,log)
        if tag.startswith(('QR ','바코드 ')):
            self.readings[path]={norm(tag.split(' ',1)[1])}
        elif tag.startswith('품번 '):
            self.readings[path]={norm(tag.split(' ',1)[1])}
            log('택 품번 대조 · '+tag)
        elif gray.width>gray.height:
            import landscape912, numpy as np, subprocess
            info=landscape912.detect(path)
            if info and info.get('tag') and not info.get('angle'):
                gray.thumbnail((1600,1600))
                for degrees in (90,270):
                    try:
                        text=tether_tags.read_text(np.array(gray.rotate(degrees,expand=True)))
                    except (OSError,subprocess.SubprocessError,KeyError):
                        log('회전 택 문자 판독 보류 · '+path.name)
                        break
                    codes={norm(v) for v in re.findall(r'[A-Z0-9]+(?:[-_][A-Z0-9]+)+',norm(text))}
                    matched=codes.intersection(self.index)
                    if matched:
                        self.readings[path]=matched
                        tag='품번 '+' | '.join(sorted(matched))
                        log('회전 택 대조 · '+tag)
                        break
        return stamp,zoom,tag

    def folder(self,s,name):
        hits=set().union(*(self.readings.get(p,set()) for p,_ in s.rows))
        code=' | '.join(sorted(hits))
        item=None
        if not hits:
            if not self.warn:
                self.current=dict(status='코드 없음',code='',product=None)
                return name
            reason='바코드미인식' if any(role=='택' for _,role in s.rows) else '바코드누락'
        elif any(k not in self.index for k in hits):
            reason='코드충돌' if len(hits)>1 else '미등록'
        else:
            candidates=[r for r in self.index[next(iter(hits))] if all(any(r is other for other in self.index[k]) for k in hits)]
            if len(candidates)==1:
                item=candidates[0]
                reason='일치'
            else:reason='코드중복' if candidates else '코드충돌'
        if item:
            parts=[item.get('brand',''),item['display'],item.get('color',''),item['name']]
            prefix='_'.join(clean(v)[:limit] for v,limit in zip(parts,[16,40,12,32]) if v)
            label=prefix+'_'+name.rsplit('_',1)[-1]
        else:
            label=reason+'_'+(clean(code)[:32]+'_' if code else '')+name
        s.log(('상품 연결 · ' if item else '상품 확인 · ')+label)
        self.current=dict(status=reason,code=code,product=item)
        return label

    def register(self,s,folder):
        self.results[folder]=self.current
        report=s.root/'상품연동.csv'
        def safe(v):
            v=str(v)
            return "'"+v if v.startswith(('=','+','-','@','\t','\r')) else v
        try:
            new=not report.exists()
            with report.open('a',encoding='utf-8-sig',newline='') as f:
                w=csv.writer(f)
                if new:w.writerow(['제품 폴더','상태','인식코드','브랜드','품번','상품명','색상','사이즈'])
                row=self.current['product'] or {}
                w.writerow(list(map(safe,[folder.name,self.current['status'],self.current['code']]+[row.get(k,'') for k in ('brand','style','name','color','size')])))
        except OSError as e:s.log('상품연동.csv 기록 실패 · '+str(e))

if __name__=='__main__':
    try:print(Catalog(sys.argv[1]).summary)
    except Exception as e:
        print('상품표 등록 실패 · '+str(e))
        sys.exit(1)

