from pathlib import Path
from tempfile import TemporaryDirectory
import control6,quality

def case(group,note='',issues=(),state='성공',flag=''):
    return dict(row=[group,'photo.png','정면',state,flag],checks={},source=group+'/photo.png',outputs={},note=note,issues=list(issues))

def test():
    normal=case('normal')
    caution=case('caution','집게 2곳 보정',['허리선·집게 경계 확인'])
    pin=case('risk','집게 2곳 보정',['허리선·집게 경계 확인','핀 후보 (100, 200)'])
    assert control6.decision(normal,[])==('정상',[])
    assert control6.grade(caution,[])=='주의'
    assert control6.decision(pin,[])==('확인 필요',['핀 후보 (100, 200)'])
    assert control6.grade(caution,['후면 촬영 부족'])=='확인 필요'
    for issue in ('내부 손실 후보','옷걸이 사선 의심','자동 검사 오류','원본 무늬 대조','정후면 구성 확인','배경 잔존 또는 변형 의심','어깨선 확인'):
        assert control6.grade(case('risk','집게 2곳 보정',[issue]),[])=='확인 필요'
    assert control6.grade(case('risk',flag='분류 확인'),[])=='확인 필요'
    assert control6.grade(case('risk',state='실패'),[])=='처리 실패'
    assert control6.grade(case('risk',issues=['투명 결과']),[])=='편집 실패'
    assert control6.grade(dict(normal,review66={'changed':True}),[])=='주의'
    with TemporaryDirectory() as temp:
        root=Path(temp)
        rows=[normal,caution,pin]
        for i in rows:
            path=root/i['source']
            path.parent.mkdir()
            path.write_bytes(b'test')
            result,i['blocking_reasons']=control6.decision(i,[])
            i['status']={'검사 결과':result}
        dest=root/'review'
        assert quality.collect(root,rows,dest)==1
        assert {p.name for p in dest.iterdir() if p.is_dir()}=={'risk'}
        assert '집게' not in (dest/'목록.csv').read_text('utf-8-sig')
    print('PASS grades and review folders')
if __name__=='__main__':test()
