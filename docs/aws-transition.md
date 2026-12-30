# 빠던 로컬 최종 테스트와 AWS 이전

로컬 서버는 기존 `run-ppadeon-lan.cmd`로 실행한다. 개발자는 AWS 계정이나 키가 필요 없다. 공동 QA와 운영 전환을 분리한다. 실제 이전은 운영 담당자 한 명이 진행한다.

## 무엇이 어디로 이동하는가

| 대상 | 로컬 | AWS |
|---|---|---|
| 웹·API | 8715의 React, FastAPI | EC2 한 대의 Caddy, FastAPI 컨테이너 |
| 회원, 기업, 소셜 연결, 발주, 검수, 대화, 문의 | PostgreSQL 17 | RDS PostgreSQL 17의 ppadeon 스키마 |
| 원본과 표시 사진 | photos 아래의 파일명과 DB의 ID | 비공개 S3의 `photos/{id}` |
| 납품 파일 | photos/deliveries | 비공개 S3의 `deliveries/{uuid}.zip` |
| 가이드와 홈에 쓰는 사진 | web/public/photos/samples | `releases/{release}/samples/` |
| 스튜디오 설치 프로그램 | 파일 목록으로 ZIP 생성 | `releases/{release}/installers/` |
| 편집 프로그램과 모델 실행 | 스튜디오 PC | 스튜디오 PC 유지 |

웹 페이지와 JS, CSS는 EC2가 제공한다. 사진과 ZIP은 같은 도메인에서 FastAPI가 요청 권한을 확인한 뒤 S3에서 읽는다. 가이드용 WebP 경로만 공개 정적 파일로 처리한다. 직접 공유할 수 있는 S3 URL은 응답하지 않는다. 첫 운영 구성에서는 CloudFront를 추가하지 않아 기존 주소 체계와 클라이언트 IP 판정을 유지한다. 대용량 트래픽이 늘면 EC2 전송량, 메모리와 지연을 측정해 공개 이미지 CDN 도입을 검토한다.

### 이전 범위와 예외

- [백업 코드](../localqa/backup.py)의 12개 테이블과 파일을 사용한다. 비밀번호 해시, 회원 ID, 주문 당사자, 컷 이력, 파일 ID를 유지하고 시퀀스를 복구한다. 포트폴리오 연결표가 있으면 별도의 `ppadeon.portfolio_sources`에 원본 ID와 웹 사진 ID를 연결한다.
- 로그인 세션, 소셜 인증 중간 상태, 로그인 시도 기록, 임시 챗봇 체크포인트, 옛 체험관 보관 테이블은 제외한다. 이전 후 다시 로그인한다. 스튜디오 PC 안에서 업로드하지 않은 파일도 이전 대상에서 제외한다.
- 40개 QA 스튜디오 등 테스트 회원 레코드는 이력 유지를 위해 복원한다. AWS에서는 이 계정의 로그인·비밀번호 조회를 차단한다. 승인된 QA 포트폴리오는 테스트 표기와 함께 노출된다. 실제 거래에는 별도 정상 계정을 사용한다. 공개 출시 전 QA 노출 여부를 결정한다.
- 서버의 .env, Windows CLIXML, 인증서 개인 키, AI·OAuth 비밀키를 이전 ZIP에 넣지 않는다. 운영용 비밀값은 별도 주입한다. 백업 ZIP 자체에 회원 정보와 사진이 포함되므로 암호화된 디스크와 제한된 접근 권한을 사용한다. Git, 메신저, 웹 루트에 올리지 않는다.

## 1. Windows 로컬 검증

저장소 루트에서 실행한다. 전환 직전에는 신규 가입과 의뢰, 파일 업로드를 일시 중단한다. 일반 테스트 중에는 서버를 그대로 둬도 된다. 최종 백업 전에 웹만 종료하고 PostgreSQL은 유지한다.

```powershell
.\run-qa.cmd backup
$zip = (Get-ChildItem runtime/localqa/backups/qa-*.zip | Sort-Object LastWriteTime -Descending | Select-Object -First 1).FullName
$sha = (Get-FileHash -LiteralPath $zip -Algorithm SHA256).Hash.ToLowerInvariant()
.\web\.venv\Scripts\python.exe -B deploy/aws/launch.py $zip --sha256 $sha
```

백업 명령이 실패하면 중단한다. 출력한 SHA-256은 별도 안전한 경로로 보관한다. 대상 장비에서는 최초에 기록한 값을 대조한다. `--apply`가 없으면 DB와 AWS에 쓰지 않는다. 이 검사는 파일 해시·테이블 건수·마이그레이션 이력·설치 파일 생성을 점검한다.

실제 복원 연습은 로컬 PostgreSQL 17 실행 파일이 갖춰진 QA PC에서 수행한다. `runtime/aws-test-deps`에 패키지가 준비되어 있으면 설치 줄을 생략한다.

```powershell
.\web\.venv\Scripts\python.exe -m pip install --target runtime/aws-test-deps -r deploy/aws/requirements-rehearsal.txt
$env:PYTHONPATH = (Resolve-Path runtime/aws-test-deps).Path
try {
  .\web\.venv\Scripts\python.exe -B deploy/rehearse_aws.py $zip
} finally {
  Remove-Item Env:PYTHONPATH -ErrorAction SilentlyContinue
}
```

[리허설 도구](../deploy/rehearse_aws.py)는 보호된 로컬 폴더에 임시 PostgreSQL을 만들고 Moto에 S3를 모의한다. AWS SDK의 외부 HTTP 전송은 차단한다. 로컬 테스트용 DB 연결에만 TLS 대체 설정을 사용한다. 종료할 때 임시 클러스터를 정리한다.

## 2. AWS 전환 전 한 번 준비할 것

1. EC2 Linux x86-64에 Python 3.13, Node.js와 npm, Docker Engine 및 Compose v2를 준비한다. 저장소의 승인된 커밋을 체크아웃한다. HTTPS에 사용할 도메인과 인증서 발급 조건을 확인한다. Caddy만 80·443을 외부에 열고 API 8080은 컨테이너 네트워크 안에 둔다. 임시 ZIP 처리 공간과 동시 처리 메모리를 확보한다.
2. RDS PostgreSQL 17 전용 DB를 준비한다. DB 보안 그룹은 EC2에서만 접근할 수 있게 설정한다. 앱을 위한 전용 로그인 역할을 `CREATE ROLE ppadeon_api LOGIN NOINHERIT;`로 준비하고 관리 세션에서 안전하게 비밀번호를 설정한다. 상위 역할을 부여하지 않는다. 이전 계정은 별도로 만들고 스키마 생성과 권한 부여를 허용한다. 처음에는 `ppadeon` 스키마가 없어야 한다. [RDS 인증서 안내](https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/UsingWithRDS.SSL.html)에 따라 CA 번들을 절대 경로에 놓고 컨테이너 UID 10001이 읽을 수 있게 한다.
3. 전용 S3 버킷에서 [퍼블릭 액세스 차단](https://docs.aws.amazon.com/AmazonS3/latest/userguide/access-control-block-public-access.html) 네 항목과 [버전 관리](https://docs.aws.amazon.com/AmazonS3/latest/userguide/Versioning.html)를 켠다. 버킷 정책에서 외부 공개를 금지한다. 암호화는 SSE-S3를 사용한다. 버전별 저장 비용과 백업 보존 기간을 정한다. RDS 자동 백업과 복구 연습도 별도로 운영한다.
4. [EC2 IAM 역할](https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/iam-roles-for-amazon-ec2.html)을 적용한다. 버킷의 GetBucketPublicAccessBlock, GetBucketVersioning, ListBucket과 지정된 경로의 GetObject가 필요하다. API 쓰기는 photos와 deliveries의 PutObject, 미완료 사진 정리용 photos의 DeleteObject로 제한한다. 이전 때만 releases에 PutObject 권한을 추가한다. 컨테이너에서 [IMDSv2 접근](https://docs.aws.amazon.com/AWSEC2/latest/UserGuide/configuring-instance-metadata-options.html)을 확인한다. 고정 AWS 키는 저장하지 않는다.
5. [설정 예시](../deploy/aws/.env.example)의 값을 운영 프로세스 환경으로 주입한다. 도구는 파일을 자동으로 읽지 않는다. `PPA_HOST`에는 도메인만, `PPA_PUBLIC_URL`에는 같은 도메인의 HTTPS 주소를 쓴다. `PPA_ADMIN_IPS`에는 관리자 접속지의 고정 IP를 쉼표로 구분한다. `PPA_RELEASE`에는 매 버전마다 새로운 소문자·숫자·하이픈 조합을 쓴다. `AWS_REGION`은 RDS와 S3의 동일 리전을 지정한다.
6. `PPA_DATABASE_URL`은 앱용, `PPA_MIGRATION_URL`은 최초 이전 전용이다. 두 URL 모두 같은 RDS 엔드포인트·포트·DB를 사용한다. 암호의 특수문자를 URL 인코딩하고 추가 쿼리 옵션을 붙이지 않는다. 운영 비밀값은 [Secrets Manager](https://docs.aws.amazon.com/secretsmanager/latest/userguide/best-practices.html) 등에서 실행 시 주입한다. 이 저장소가 비밀값을 자동 생성하거나 조회하지 않는다. 호스트 및 Docker 관리자 접근도 제한한다.
7. 구글·카카오·네이버 콘솔에서 `https://운영도메인/api/social/{google|kakao|naver}/callback`을 각각 등록하고 [Compose](../deploy/aws/compose.yaml)에 명시된 클라이언트 ID와 시크릿을 주입한다. 챗봇 키도 필요한 공급자만 등록한다.

### 챗봇 운영 설정

OpenAI를 사용할 경우 API 컨테이너 실행 환경에 `PPA_CHATBOT_PROVIDER=openai`, `OPENAI_API_KEY`, 팀 계정에서 사용할 수 있는 모델 ID인 `PPA_OPENAI_MODEL`을 주입한다. 이미지 검색에는 운영용 `SERPAPI_API_KEY`를 추가한다. QA의 `PPA_QA_OPENAI_*` 설정은 QA 실행기에 사용된다. 개통 전 일반 브랜드 계정에서 자연어 질문을 보내 모델 답변, Pinterest 사진 카드, Google 이미지 대체 결과를 각각 확인한다.

## 3. 전환 당일

로컬 쓰기를 중단하고 최종 백업을 만든다. 백업과 동일한 소스 버전, 승인한 사진 및 설치 파일을 사용한다. 검증된 ZIP을 안전한 경로로 전송한 뒤 EC2에서 실행한다. 아래 변수는 운영 담당자가 미리 지정한다. 첫 줄은 Python 환경 준비 단계다.

```bash
python -m pip install -r web/requirements-aws.txt
python deploy/aws/launch.py "$BACKUP" --sha256 "$BACKUP_SHA256" --confirm "$DB_NAME/$PPA_S3_BUCKET" --apply
```

[전환 도구](../deploy/aws/launch.py)는 사전 점검, 웹 빌드, 이미지 빌드, DB 이전, S3 원본 대조, 컨테이너 시작을 순서대로 수행한다. 인프라 생성, IAM 변경, DNS 전환은 포함하지 않는다. AWS 사용료가 발생하므로 실제 전환할 때만 실행한다.

- DB는 빈 대상에만 복원한다. S3는 기존 파일과 바이트가 일치하면 재사용하고 다르면 멈춘다. 모든 파일을 다시 읽어 대조한 후 DB를 커밋한다. DB 실패 시 S3에는 확인된 일부 파일이 남을 수 있다. 원본과 설정이 같은 경우에만 재시도한다.
- DB 커밋 후 컨테이너 시작이 실패하면 최초 이전을 반복하지 않는다. `ppadeon.transfer_history`에서 해시를 대조하고 원인을 수정한 뒤 `docker compose -f deploy/aws/compose.yaml up -d --no-build --wait`로 시작한다. 이후 코드·정적 파일만 바꿀 때는 새 릴리스명으로 `python deploy/aws/launch.py --assets-only --confirm "$DB_NAME/$PPA_S3_BUCKET" --apply`를 사용한다. 이 모드는 신규 SQL을 적용하지 않는다.
- 개통 전에 `/api/health`의 postgresql, s3, cloud 값을 확인한다. 일반 회원 가입, 관리자 허용·거부, 소셜 로그인, 가이드 사진, 샘플 승인, 매칭된 계정의 ZIP 납품, 다른 계정의 접근 차단, 비공개 사진을 직접 점검한다.
- 개통 전 실패하면 로컬 서버를 다시 열고 AWS에 신규 쓰기를 허용하지 않는다. 개통 후 운영 데이터가 추가됐다면 양쪽 쓰기를 멈추고 변경분을 보존·대조한 다음 복구한다. 예전 로컬 백업으로 운영 DB를 덮어쓰지 않는다.

## 보안 변경과 코드 위치

| 변경 | 적용 범위 및 구현 |
|---|---|
| 설정 분리 | [cloud.py](../web/backend/cloud.py), [aws_store.py](../web/backend/aws_store.py)에서 AWS 전용 설정·리전·CA·DB 권한 분리 및 TLS verify-full 검증. 잘못된 설정으로 로컬에 저장하지 않는다. |
| 관리자 보호 | [Caddyfile](../deploy/aws/Caddyfile)이 실제 접속 IP로 헤더를 덮어쓴다. [policy.py](../web/backend/policy.py), [auth.py](../web/backend/auth.py), [core.py](../web/backend/core.py)가 AWS 관리자 로그인·세션·API 접근을 제한한다. 프록시 앞에 CDN이나 로드밸런서를 추가하면 신뢰할 IP 설정을 다시 검증한다. |
| QA 인증 차단 | [accounts.py](../web/backend/accounts.py), [operations.py](../web/backend/operations.py)에서 AWS QA 로그인 정보와 조회 API를 끈다. [social.py](../web/backend/social.py)는 로그인 쿠키와 인증 흐름 쿠키를 분리한다. |
| 파일 보호 | [storage.py](../web/backend/storage.py), [aws_store.py](../web/backend/aws_store.py)에서 버킷 소유 계정, 지정된 키 형식, 파일 유형·용량, SHA-256, [조건부 쓰기](https://docs.aws.amazon.com/AmazonS3/latest/API/API_PutObject.html)를 적용한다. 일반 사용자는 S3 키를 직접 지정할 수 없다. |
| 설치와 납품 | [packages.py](../web/backend/packages.py)는 설치 파일을 허용 목록으로 생성한다. [deliveries.py](../web/backend/deliveries.py)는 기존 128MB·100장 제한 및 ZIP 재검사 후 납품한다. 매 요청마다 발주·버전·당사자·활성 상태를 확인하고 서버를 통해 전송한다. |
| 이전 보호 | [aws_transfer.py](../deploy/aws_transfer.py)에서 백업·행 수·소유 관계·파일 해시를 확인한다. 이전용 DB 계정은 Compose에서 서비스에 넘기지 않는다. [테스트 코드](../web/tests/test_aws_storage.py)에서 권한과 충돌 처리를 확인한다. |
