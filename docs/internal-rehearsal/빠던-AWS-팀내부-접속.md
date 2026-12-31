# 빠던 팀 내부 AWS 웹 검증

기존 RDS 시험 앱에 연결하는 Windows 명령 프롬프트용 안내입니다. 최신 PR 통합 후보는 이전 검증 후 종료했습니다.

1. AWS CLI와 Session Manager 플러그인이 설치된 PC에서 팀원이 본인 AWS 계정으로 로그인합니다. 아래 예시는 프로필 이름이 ppadeon인 경우입니다. 해당 계정에 시험 EC2 포트 전달 세션을 시작할 권한이 필요합니다.

~~~cmd
aws login --profile ppadeon
aws ssm start-session --profile ppadeon --region ap-northeast-2 --target <i-id> --document-name AWS-StartPortForwardingSession --parameters portNumber=18729,localPortNumber=18729
~~~

2. 포트가 열렸다는 메시지가 나오면 명령창을 유지하고 같은 PC 브라우저에서 http://127.0.0.1:18729/brand 를 엽니다.
3. 일반 시험 브랜드 계정으로 로그인해 스튜디오 조회, 샘플 견적 전송과 새로고침 후 재조회, 챗봇 이미지 표시를 확인합니다. 시험 계정 비밀번호는 팀의 기존 비밀 공유 경로로 받습니다.
4. 작업을 마치면 로그아웃하고 명령창에서 Ctrl+C로 세션을 종료합니다.

접속이 안 될 때는 포트 전달 시작 오류인지, 포트는 열렸지만 웹이 응답하지 않는지 구분해 담당자에게 알려주세요. 오류 문구만 공유하고 세션 ID, 쿠키, 키는 제외합니다. 공용 DNS 변경이나 보안 그룹 인바운드 포트 추가는 필요하지 않습니다.


