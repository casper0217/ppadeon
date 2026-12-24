# 옷결 촬영 에이전트 개발

저장소 루트에서 Windows PowerShell로 실행한다. Python 3.12 환경과 모델은 otgyeol의 설치 안내에 따라 별도로 준비한다. 웹 가상환경은 사용하지 않는다.

~~~powershell
$py = ".\otgyeol\.venv\Scripts\python.exe"
& $py -B otgyeol/check_runtime.py
& $py -B agent/test_capture.py
& $py -B agent/build_capture.py
~~~

빌드에는 Windows .NET Framework 4.x C# 컴파일러가 필요하다. otgyeol 폴더의 OtgyeolCapture.exe 또는 Photoshop을 먼저 연 뒤 OtgyeolCapture-Photoshop.exe를 실행한다. 같은 폴더를 두 프로그램에서 동시에 감시하지 않는다.

- agent/capture/main.py가 일괄 처리와 감시를 선택한다. watcher.py는 쓰기 완료 대기, classifier.py는 분류, review.py는 수정표 및 검토 화면, session.py는 원본 복사 및 편집 작업을 관리한다.
- otgyeol/app/tether.py가 진입점이다. 개발 시 저장소의 agent/capture를 사용한다. 독립 실행 패키지를 빌드할 때는 agent/capture를 app/capture로 복사한다. app에 있는 복사본이 우선하므로 개발 폴더에는 복사하지 않는다.
- otgyeol/app/engine.py의 native_cut 옵션 기본값은 False다. 촬영 경로에서만 True로 호출한다. matting.py는 경계 처리, quality.py는 검사, garment_export.py는 저장, ps_agent.py는 선택적 Photoshop 연동을 담당한다.
- 명령행 형식은 python otgyeol/app/tether.py 입력폴더 결과폴더 --batch 이다. 분류만 할 때는 --sort-only를 사용한다. 두 옵션을 모두 생략하면 감시 모드이며 표준 입력으로 finish 또는 stop을 받는다.
- 분류검토.html에서 수정한 분류수정.csv는 분류표.csv와 같은 위치에 두고 해당 세션 폴더를 새 입력으로 선택한다. 결과 폴더는 별도로 지정한다.
- 5.8.2와 동일한 처리 규칙이다. 작은 점과 구멍, 소매와 바지 사이 배경은 직접 확인한다. 실제 고객 이미지, 모델, 빌드 파일과 세션 기록은 커밋하지 않는다.
