import csv, re
from pathlib import Path
from PIL import Image, ImageOps


def files(folder):
    return {
        p: (s.st_size, s.st_mtime_ns)
        for p in folder.iterdir()
        if p.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp")
        and p.is_file()
        and (s := p.stat())
    }


def corrected(source):
    buckets = {}
    seen = set()
    base = source.resolve()
    with (
        source
        / ("분류수정.csv" if (source / "분류수정.csv").is_file() else "분류표.csv")
    ).open(encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            original, name, role = (
                row["제품 폴더"],
                row["원본 파일"],
                row["유형 추정"].strip(),
            )
            key = (row.get("수정 그룹") or "").strip() or original.split("_")[0]
            if not re.fullmatch("[0-9]{1,6}", key) or role not in (
                "정면",
                "후면",
                "세부",
                "확인",
            ):
                raise ValueError("수정 그룹은 숫자, 유형은 정면/후면/세부/확인만 허용")
            if name.startswith(("'=", "'+", "'-", "'@")):
                name = name[1:]
            if (
                not re.fullmatch("[0-9]+_[가-힣_]+", original)
                or Path(name).name != name
                or ":" in name
            ):
                raise ValueError("원본 경로 변경 불가")
            path = (base / original / "원본" / name).resolve()
            if (
                not path.is_relative_to(base)
                or not path.is_file()
                or path in seen
                or path.suffix.lower() not in (".png", ".jpg", ".jpeg", ".webp")
            ):
                raise ValueError("원본 누락 또는 중복 " + name)
            seen.add(path)
            buckets.setdefault(int(key), []).append((path, role))
    expected = {
        p.resolve() for folder in base.glob("[0-9]*_*/원본") for p in files(folder)
    }
    if seen != expected or not seen:
        raise ValueError("분류표와 원본 목록 불일치")
    return list(buckets.values())


def review55(root):
    import base64, io, html
    from urllib.parse import quote

    with (root / "분류표.csv").open(encoding="utf-8-sig", newline="") as f:
        rows = list(csv.reader(f))[1:]
    cards = []
    for group, name, role, note, manual, link in rows:
        if name.startswith(("'=", "'+", "'-", "'@")):
            name = name[1:]
        rel = Path(group) / "원본" / name
        try:
            with Image.open(root / rel) as a:
                a.draft("RGB", (320, 400))
                a.thumbnail((320, 400))
                buf = io.BytesIO()
                ImageOps.exif_transpose(a).convert("RGB").save(buf, "JPEG", quality=83)
            pic = (
                '<img alt="원본 보기" src="data:image/jpeg;base64,'
                + base64.b64encode(buf.getvalue()).decode()
                + '">'
            )
        except (OSError, ValueError):
            pic = "미리보기 없음"
            note = note or "파일 확인"
        flag = bool(note or link or role == "확인")
        g, n, r, t = map(
            html.escape, [group, name, role, note or ("유형 확인" if flag else "")]
        )
        cards.append(
            f'<article class="{"check" if flag else "ok"}"><a target="_blank" href="{quote(rel.as_posix())}">{pic}</a><b>{g} · {r}</b>{n}<strong>{t}</strong></article>'
        )
    total = sum('class="check"' in c for c in cards)
    page = """<!doctype html><html lang="ko"><meta charset="utf-8"><title>옷결 5.8.2 계측판 · 분류 검토</title>
<style>body{margin:0;background:#f4f3ee;color:#193d35;font:14px/1.6 Malgun Gothic,sans-serif}header{position:sticky;top:0;padding:18px 4%;background:#173e36;color:white}header a{color:white;margin:0 22px}main{display:grid;grid-template-columns:repeat(auto-fill,minmax(225px,1fr));gap:16px;padding:24px 4%}article{background:white;padding:14px;overflow-wrap:anywhere;border-radius:9px}img{width:100%;height:290px;object-fit:contain}b,strong{display:block}strong{color:#a54012}.check{box-shadow:inset 0 0 0 2px #d58949}body:has(input:checked) .ok{display:none}</style>
<header><b>옷결 5.8.2 계측판　 /　 분류 검토</b>"""
    page += f'전체 {len(rows)}장　<label><input type="checkbox"> 검토 대상 {total}장만 보기</label><a href="분류표.csv">분류표 열기</a>사진을 누르면 원본이 열립니다.</header><main>'
    import json

    data = json.dumps(rows, ensure_ascii=True).replace("<", r"\u003c")
    page = page.replace(
        "</header>",
        """<div><button onclick="moveGroup()">그룹 병합</button> <button onclick="undo()">실행 취소</button> <button onclick="save()">수정 저장</button> <span id="msg">한 장 이동은 그룹 번호 변경 · 분리는 새 번호 입력</span></div></header>""",
    )
    page += (
        "".join(cards)
        + r"""</main><style>button,select,input{padding:6px;margin:3px}article input{width:76px}.changed{background:#def3ed}</style><script>
const rows=DATA, cards=[...document.querySelectorAll('article')], stack=[];
const state=rows.map(r=>[r[2],Number(r[0].split('_')[0])]);
function update(){cards.forEach((c,i)=>{
 c.querySelector('select').value=state[i][0];c.querySelector('input').value=state[i][1];
 c.classList.toggle('changed',state[i][0]!=rows[i][2]||state[i][1]!=Number(rows[i][0].split('_')[0]));
})}
function checkpoint(){stack.push(JSON.stringify(state));document.querySelector('#msg').textContent='변경됨 · 저장 필요'}
function valid(n){return /^[0-9]{1,6}$/.test(n)&&Number(n)>0}
cards.forEach((c,i)=>{
 c.insertAdjacentHTML('beforeend','<label>그룹<input type="number" min="1" max="999999"></label><select><option>정면</option><option>후면</option><option>세부</option><option>확인</option></select>');
 c.onchange=()=>{let n=c.querySelector('input').value;if(!valid(n)){alert('1~999999 입력');return update()}
 checkpoint();state[i]=[c.querySelector('select').value,+n];update()}
});update();
function moveGroup(){let a=prompt('이동할 그룹 번호'),b=prompt('합칠 대상 그룹 번호');if(!valid(a)||!valid(b))return;
 checkpoint();state.forEach(r=>{if(r[1]==+a)r[1]=+b});update()}
function undo(){if(stack.length){state.splice(0,state.length,...JSON.parse(stack.pop()));update();document.querySelector('#msg').textContent='되돌림 · 저장 필요'}}
async function save(){
 const table=[['제품 폴더','원본 파일','유형 추정','검토 사항','수정 그룹','리버서블 예상 원제품 번호'],...rows.map((r,i)=>[r[0],r[1],state[i][0],r[3],state[i][1],r[5]])];
 const blob=new Blob(['\ufeff'+table.map(r=>r.map(x=>'"'+String(x).replaceAll('"','""')+'"').join(',')).join('\r\n')],{type:'text/csv'});
 const name='분류수정.csv';
 try{if(window.showSaveFilePicker){let h=await showSaveFilePicker({suggestedName:name});if(h.name!==name)return alert(name+' 이름을 사용하세요');let w=await h.createWritable();await w.write(blob);await w.close()}
 else{let a=document.createElement('a');a.download=name;a.href=URL.createObjectURL(blob);a.click()}
 document.querySelector('#msg').textContent='분류수정.csv를 분류표 옆에 둔 뒤 해당 폴더로 일괄 편집 시작'}
 catch(e){alert('저장 미완료 '+e.message)}
}
</script></html>""".replace("DATA", data, 1)
    )
    (root / "분류검토.html").write_text(page, encoding="utf8")
