# 옷결 9.2.1 Windows x64

[실행용 ZIP 다운로드](https://github.com/casper0217/ppadeon/releases/download/otgyeol-v9.2.1/Otgyeol-9.2.1-Setup-x64.zip) · [릴리스와 SHA-256](https://github.com/casper0217/ppadeon/releases/tag/otgyeol-v9.2.1)

[검수 개발 전 편집 현황과 업데이트 일정](옷결_이미지_현황과_검수_일정.md) · 이 브랜치의 추가 변경은 위 9.2.1 설치 ZIP에 포함되지 않습니다.

## 처음 실행하기

1. Windows 10 또는 11 64비트 PC에 여유 공간을 6GB 이상 확보합니다. 작업 사진과 결과물은 별도 공간이 필요합니다.
2. 실행용 ZIP 전체를 쓰기 가능한 새 폴더에 풉니다. 기존 버전이나 학습 폴더에 덮어쓰지 마세요. GitHub의 Source code 파일은 개발용입니다.
3. 프로그램 폴더의 Otgyeol.exe를 실행합니다. 옷결_공용 폴더는 프로그램 폴더 옆에 그대로 두세요. 별도의 Python 설치는 필요 없습니다.
4. 처음 실행할 때 GitHub와 Hugging Face에서 모델 9개(약 2.08 GB)를 내려받고 파일별 SHA-256을 검사합니다. 취소한 뒤 다시 열면 완료한 파일은 건너뜁니다. 이후 기본 분류와 편집은 로컬에서 동작합니다. 연결이 제한된 PC에서는 인터넷이 되는 PC에서 설치를 마친 뒤 옷결_공용/models 폴더를 통째로 복사하세요.
5. 사진 폴더와 결과 폴더를 따로 지정하고 테스트용 사진으로 먼저 확인하세요. PNG와 PSD는 누끼 폴더에 저장됩니다. 검수 경고와 정면·후면을 확인한 후 사용하세요.

학습센터는 비어 있는 상태로 시작합니다. 개인 사진, 작업 이력, 사용자 프로필, API 키는 포함하지 않습니다. API 정밀검수는 선택 기능이며 활성화하면 이미지가 외부로 전송되고 별도 요금이 발생할 수 있습니다. Photoshop 연동에는 별도 Photoshop 설치가 필요합니다. 이 배포판은 디지털 서명되지 않았습니다.

## 변경 사항

- 세탁택 후보도 전체 의류인지 확인하고 제품별로 묶습니다. 바코드, 품번 등 판독된 정보는 유지합니다.
- 정면과 후면의 곡선 보정 결과를 메인 PNG와 PSD에 반영합니다. 보정이 불가능하거나 윤곽 면적과 위치가 크게 달라지면 기존 보정 결과를 유지합니다.
- 촬영 방향, 소매, 허리 집게, 안감 등은 검수가 필요합니다. 이전 작업 폴더에는 소급 적용되지 않습니다.

## 모델 및 실행 환경

- [IS-Net 공개 파일](https://github.com/danielgatis/rembg/releases/download/v0.0.0/isnet-general-use.onnx) · SHA-256 60920e99c45464f2ba57bee2ad08c919a52bbf852739e96947fbb4358c0d964a
- [LaMa ONNX](https://huggingface.co/Carve/LaMa-ONNX/tree/c3c0c9e468934d62e79c329e35d82dd09ff8c444) · lama_fp32.onnx · Apache 2.0
- 분류 모델은 프로그램/사용안내.txt, BiRefNet과 SAM 2는 프로그램/app/Sources850.txt 및 동봉 라이선스를 확인하세요. 모델별 이용 조건은 각 제공처를 참고하세요.
- 설치용 ZIP은 Python 런타임, CPU 및 DirectML 추론 환경, 분류용 참조 특징과 보정 계수를 포함합니다. 각 모델의 고정된 다운로드 URL과 해시값은 source/FirstRun.cs에 있습니다. Git 소스 스냅샷만으로는 실행할 수 없습니다. 소스 폴더 이름은 이전 버전과의 호환을 위해 otgyeol-9.2.0으로 유지합니다.

