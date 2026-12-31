"""Separate product requirements, image findings, coverage and review identity."""
import hashlib, json
from html import escape

def unique(seq):
    return list(dict.fromkeys(x for x in seq if x))

def identity(obj):
    return hashlib.sha256(json.dumps(obj,ensure_ascii=False,sort_keys=True).encode()).hexdigest()

def classification(i):
    _,_,role,_,memo=i['row']
    reasons=list(i.get('group_alerts',[]))+list(i.get('garment',{}).get('pair_alerts',[]))
    if role=='확인' or i.get('duplicate') or any(s in (memo or '') for s in
            ('확인','불가','실패','부족','후보','중복','임시','유사','불확실','불일치','보류','의심')):
        reasons.append(memo or ('중복 여부 확인' if i.get('duplicate') else '촬영 유형 확인'))
    return ('분류 확인' if reasons else '참고' if memo else '경고 없음', unique(reasons+[memo]))

def products(data, counts):
    grouped={g:[] for g in counts}
    for i in data['items']:grouped[i['row'][0]].append(i)
    result={}
    for group,rows in grouped.items():
        shots,done=counts[group]
        req=data['required']
        rules=data.get('order_mode','최소')
        uncertain=[]
        for i in rows:
            _,name,role,state,memo=i['row']
            cls,notes=classification(i)
            if cls=='분류 확인':
                uncertain.extend(name+' · '+n for n in notes)
        missing=[];extra=[];info=[]
        for role,num in req.items():
            if shots[role]<num:missing.append(f'{role} {shots[role]}/{num}장')
            elif rules=='정확' and shots[role]>num:extra.append(f'{role} {shots[role]}/{num}장')
            if role=='세부' and not data.get('all_cuts'):
                if num:info.append('세부 출력 별도 확인')
            elif done[role]<min(shots[role],num) and any('target' in r for r in rows):
                missing.append(f'{role} 출력 {done[role]}/{num}장')
        if not req:
            n=2 if any(i.get('classification_decision')=='리버서블' for i in rows) else 1
            info.append(f"참고 · 정면 {shots['정면']}장 / 후면 {shots['후면']}장 (기본 각 {n}장)")
        status='부족' if missing else '초과' if extra else '충족' if req else '기준 미설정'
        if not any('target' in i for i in rows) and req and status=='충족':info.append('촬영 수량만 확인')
        if data.get('interruption'):
            status='부분 검수'
            missing=[];extra=[]
            info=['미완료 작업 · 상품 수량 판정 보류']
        result[group]=dict(status=status,classification_issues=unique(uncertain),issues=unique(missing+extra),info=info,
            counts=dict(shots),outputs=dict(done),mode=rules,
            version=identity([data.get('criteria'),req,rules,[(r['source'],r['row'][2],r.get('sha256')) for r in rows]]))
    data['product_review']=result
    return result

def evaluate(i,product):
    import control6
    group,name,role,state,memo=i['row']
    checks=i['checks']
    limited=[]
    detail=i.get('detail_review',{}).get('status','미실시')
    if state=='성공' and role in ('정면','후면'):
        source=checks.get('원본 대조','미실시')
        if source not in ('통과','경고'):limited.append('원본 대조 · '+source)
        if detail not in ('유지','복원 채택','확인 필요'):limited.append('디테일 · '+detail)
    if i.get('manual_change'):limited.append(i['manual_change'])
    if i.get('inspection_error') or '자동 검사 오류' in i.get('issues',[]):limited.append('검사 오류')
    api=i.get('api_review',{})
    if api.get('status')=='미완료':limited.append('API 미완료')
    image=dict(i,row=[group,name,role,state,''])
    result,alerts=control6.decision(image,[])
    cls,notes=classification(i)
    group_flags=product.get('classification_issues',[])
    if i.get('manual_change'):
        result='확인 필요';alerts=[i['manual_change']]
    if limited and result in ('정상','주의'):result='제한 검수'
    if state=='성공' and (i.get('inspection_error') or '자동 검사 오류' in i.get('issues',[])):
        result='확인 필요'
    alerts=unique(list(alerts)+limited)
    execution=('오류' if i.get('inspection_error') or '자동 검사 오류' in i.get('issues',[]) else
               '미실시' if state!='성공' else '제한 검수' if limited else '실시')
    key=identity([i['source'],i.get('sha256'),{k:v.get('sha256') for k,v in i['outputs'].items()},
                  product['version'],result,alerts,product['status'],product['issues'],i.get('manual_change'),cls,notes,group_flags])
    i['review_axes']=dict(classification=cls,classification_notes=notes,group_flags=group_flags,product=product['status'],image=result,execution=execution,
        approval='만료' if i.get('manual_change') else '대기',key=key,limits=limited,
        product_notes=product['issues']+product['info'],detail=detail)
    return result,alerts

def header(items):
    states={i['row'][0]:i['review_axes'] for i in items if i.get('review_axes')}
    cards=[]
    flagged=sum(i.get('review_axes',{}).get('classification')=='분류 확인' for i in items)
    for g,z in states.items():
        desc=' · '.join(z['product_notes'])
        cards.append('<li><b>'+escape(g)+'</b>　'+escape(z['product'])+'　'+escape(desc)+'</li>')
    problems=sum(v['product'] not in ('충족','기준 미설정') for v in states.values())
    unset=sum(v['product']=='기준 미설정' for v in states.values())
    banner='<p><b>부분 검수 · 저장 완료 사진만 표시합니다. 이어하기 완료 후 상품 구성을 판정합니다.</b></p>' if any(i.get('partial_review') for i in items) else ''
    return banner+f"""<style>header{{position:static}}nav{{position:sticky;top:0;background:#16303a;color:white;padding:12px;z-index:5}}nav button{{margin:3px}}article[hidden]{{display:none}}article main{{flex-wrap:wrap}}article main a{{min-width:210px}}article img{{background:var(--bg,#eee)}}small{{color:#456}}</style>
    <details open><summary>상품 구성 · {len(states)}개 중 확인 {problems}개 · 기준 미설정 {unset}개</summary><ul>{''.join(cards)}</ul></details>
    <nav id="filters">제품 분류　<button onclick="showQA('분류 확인')">분류 확인 {flagged}장</button>　이미지 편집　<button onclick="showQA('')">전체 {len(items)}</button>""" + ''.join(
        f'<button onclick="showQA(\'{label}\')">{label} {sum(i.get("review_axes",{}).get("image")==label for i in items)}</button>'
        for label in ('확인 필요','제한 검수','편집 실패','처리 실패','주의','정상','검사 미실시'))+"""
    <br>누끼 배경　<button onclick="setBG('#fff')">흰색</button><button onclick="setBG('#888')">회색</button><button onclick="setBG('#161616')">검정</button>
    <button onclick="setBG('repeating-conic-gradient(#ddd 0 25%,white 0 50%) 0/24px 24px')">체크</button></nav>
    <script>function showQA(label){document.querySelectorAll('article').forEach(a=>a.hidden=!!label&&(label==='분류 확인'?a.dataset.cls:a.dataset.grade)!==label)}
    function setBG(color){document.documentElement.style.setProperty('--bg',color)}</script>
    <p>사진 판정과 상품 구성은 별도로 표시합니다. 정상은 실시한 항목에서 이상이 없다는 뜻입니다. 저장한 검토 기록은 보고서 생성 당시 파일 기준이며 납품 전 실제 파일 변경 여부를 확인하세요. 사진 승인은 상품 납품 승인과 별도로 기록됩니다.</p>"""

def card(i):
    z=i.get('review_axes',{})
    checks=i.get('checks',{})
    values=['분류 '+z.get('classification','미판정'),*z.get('classification_notes',[]),'상품 '+z.get('product','미판정'),'검사 '+z.get('execution','미판정'),
            '원본 대조 '+checks.get('원본 대조','미실시'),'디테일 '+z.get('detail','미실시'),
            '샘플 '+checks.get('샘플 여백·비율','미실시')]
    return '<article data-cls="'+escape(z.get('classification',''))+'" data-grade="'+escape(z.get('image',''))+'"><small>'+escape('　·　'.join(values))+'</small><br>'

