# 서명 키스토어 (여기에 넣는다)

- 파일 이름: `posaeng-release.jks`
- 만드는 법: `android/tools/new-keystore.sh` (맥·리눅스) 또는 `android/tools/new-keystore.ps1` (윈도우)
- **저장소에 올리지 않는다**(`.gitignore` 가 `*.jks` 를 막는다). 잃으면 앱 업데이트를 올릴 수 없다.
- 비밀번호는 피클 앱 금고에 `POSAENG_KEYSTORE_PASS` 로 보관하고, 빌드할 때 환경변수로 넘긴다.
