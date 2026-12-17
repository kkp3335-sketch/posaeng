# 오늘의 편의점 — 안드로이드 앱

미니앱과 같은 화면(HTML)을 WebView 로 감싼 앱이다. 화면은 `index.html`, 데이터는 `data.json` +
스프라이트 이미지를 GitHub Pages 에서 받아 기기에 캐시하고, 그다음부터는 **오프라인에서도 열린다**.

**1.0.1 부터는 서버가 없어도 첫 화면이 바로 열린다** — 같은 파일을 APK `assets/site` 에 '씨앗'으로
넣어 두고, 첫 실행(캐시 없음)에 `filesDir/site` 로 풀어서 연다. 서버 주소가 유효해지면 그때부터는
기존대로 서버 데이터로 갱신된다(씨앗은 출발점일 뿐, 서버 데이터를 이기지 않는다).

```
android/
  app/src/main/java/com/juhwan/posaeng/
    MainActivity.kt   WebView + 하단 애드몹 배너
    ScreenLayout.kt   화면 뼈대(위: 웹뷰 / 아래: 배너 자리 — 겹치지 않게 나눈 칸) + 로딩 화면
    ScreenInsets.kt   상태 표시줄·내비게이션 바·키보드만큼 콘텐츠를 안쪽으로 들이는 인셋 처리
    SiteSync.kt       data.json·사진 내려받기/갱신(캐시) + 첫 실행 씨앗 풀기
    SiteSeed.kt       APK assets/site → filesDir/site 복사기(기기 없이 시험 가능)
  app/src/main/res/   아이콘·테마·문구
  app/src/test/       기기 없이 도는 단위 시험(Robolectric 포함)
  gradle.properties   ★ 데이터 주소·광고 ID 를 바꾸는 한 곳
  keystore/           서명 키(저장소에 넣지 않는다 — .gitignore)
```

## 씨앗(번들) 데이터

APK `assets/site` 에 들어 가는 것은 빌드할 때 `../../preview`(미니앱 프리뷰 폴더)에서 자동 복사한다
(`bundleSite` 태스크 → `app/build/generated/siteAssets/site`). 그래서 **데이터를 새로 뽑았으면
`preview` 만 최신이면 되고**, 앱 쪽에 파일을 따로 복사해 둘 필요가 없다.

- 들어 가는 것: `index.html`, `data.json`, `privacy.html`, `img/sheet_NN.jpg` (스프라이트 전체)
- 첫 실행: `SiteSync.ensureLocalSite()` 가 `filesDir/site` 로 풀고 `.version` 에 `data.json` 의 version 을 적는다
- 그다음: `update()` 가 서버 version 과 비교해 다를 때만 새로 받는다(서버가 없으면 조용히 씨앗으로 연다)
- 크기: 스프라이트가 JPEG 이라 압축은 거의 안 된다(22.3MB → 21.5MB). APK 는 약 28.8MB

## 빌드

준비물: JDK 17, Android SDK(플랫폼 35, 빌드툴 35).

```bash
# 1) SDK 위치
echo "sdk.dir=/path/to/Android/sdk" > local.properties

# 2) 디버그 APK (기기에 바로 설치)
./gradlew assembleDebug
#   app/build/outputs/apk/debug/app-debug.apk

# 3) 스토어 업로드용 AAB (서명 필요 — 아래 키스토어 먼저)
export POSAENG_STORE_PASS="키스토어 비밀번호"      # 비밀번호를 파일에 적지 않는다
export POSAENG_KEY_PASS="$POSAENG_STORE_PASS"
./gradlew bundleRelease
#   app/build/outputs/bundle/release/app-release.aab
```

> 이 저장소를 받은 PC 에서는 `gradlew.bat`(윈도우) / `./gradlew`(맥·리눅스) 를 쓴다.
> 윈도우에서 `local.properties` 는 `android\local.properties` 파일을 새로 만들어
> `sdk.dir=C:\\Users\\<이름>\\AppData\\Local\\Android\\Sdk` 처럼 적는다(역슬래시 두 개).
> 이 파일은 기계마다 다른 값이라 설치 zip 에는 들어 있지 않다.

### 검증된 빌드 (2026-12-12)
- **1.0.0**: `assembleDebug` → APK 2.7MB / `assembleRelease` → APK 6.0MB / `bundleRelease` → AAB 5.7MB
- **1.0.1**(씨앗 번들): `assembleRelease` → APK **28.8MB**(27.4MiB) — assets/site 67개(index.html·data.json·
  privacy.html·스프라이트 64장)가 APK 안 원본과 바이트 동일함을 확인. versionCode 2 / versionName 1.0.1
- **1.0.2**(상하단 가림 수정): versionCode 3 / versionName 1.0.2 — 상단은 상태 표시줄 인셋만큼 내리고,
  배너를 웹뷰와 다른 칸으로 옮겨 시트의 '확인' 버튼을 가리지 않게 했다(아래 '상하단 가림' 참고)
- 단위 시험: `./gradlew testDebugUnitTest` → 12개 통과
  · `SiteSeedTest` — assets 복사 로직 + 실제 preview 원본(64장) 검증
  · `SiteSyncSeedTest` — Robolectric 으로 진짜 AssetManager 씨앗 풀기 + `WebViewAssetLoader` 의
    `/site/index.html`·`/site/data.json`·`/site/img/sheet_00.jpg` 서빙까지 확인(에뮬레이터 불필요)
  · `ScreenInsetsTest` — 인셋 → 패딩 계산(상태 표시줄만큼 위, 내비게이션 바만큼 아래, 인셋이 바뀌어도
    여백이 쌓이지 않음, 키보드 올라올 때 그 높이, 가로 컷아웃 좌우)
  · `ScreenLayoutTest` — 배너 자리가 웹뷰 **아래 칸**이라 겹치지 않음(측정·배치까지 확인)
- 결과물: `dist/posaeng-1.0.0-테스트용.apk`, `.aab`, `dist/posaeng-1.0.1-테스트용.apk`,
  **`dist/posaeng-1.0.2-테스트용.apk`** — 모두
  **임시 키로 서명했고 그 키는 지웠다.** 기기에 설치해 동작만 확인하는 용도다.
  **스토어 업로드는 반드시 주환님 키스토어로 새로 빌드**한다.
  - 1.0.0 / 1.0.1 / 1.0.2 는 서명 키가 달라서 **겹쳐 설치되지 않는다** → 기존 테스트 앱을 지우고 설치한다.

### 상하단 가림 (1.0.2)
- **상단**: 앱은 시스템 바 뒤까지 그리는데(안드로이드 15 는 targetSdk 35 면 강제), 1.0.1 은 그 여백을
  잡지 않아 제목이 상태 표시줄에 가렸다. `ScreenInsets` 가 `systemBars | displayCutout` 인셋만큼 루트
  패딩을 주고, 키보드가 올라오면 `ime` 인셋으로 바꾼다(테마·배경색은 그대로, 콘텐츠만 안으로).
  웹의 `env(safe-area-inset-top)` 은 WebView 기본 설정에서 0 이라 쓸 수 없다.
- **하단**: 1.0.1 은 배너를 루트에 겹쳐 얹고 웹뷰에 56dp 패딩을 줬는데, 웹뷰의 `position:fixed`
  요소(상품 상세 시트)는 그 패딩을 무시하고 웹뷰 끝에 붙는다 → 시트의 '확인' 버튼이 배너 뒤로 들어갔다.
  이제 `LinearLayout` 세로 칸에 `웹뷰(0dp, weight 1)` + `배너 자리(wrap_content)` 를 따로 두어
  구조적으로 겹칠 수 없다. 웹 화면(index.html)은 손대지 않았다(서버 배포본과 같아야 하므로).

### 빌드 메모
- 이 프로젝트는 **난독화(R8)를 꺼 둔다**(`app/build.gradle.kts`). 앱이 작아 얻는 것보다,
  메모리가 적은 PC 에서 R8 단계가 메모리 부족으로 죽는 위험이 커서다. 켜려면 두 줄을 `true` 로.
- `gradle.properties` 의 `-Xmx1024m` 은 일부러 낮게 잡았다(램 4GB 환경에서도 빌드되게).
  PC 램이 넉넉하면 `-Xmx2048m` 정도로 올려도 된다.

## 서명 키스토어 만들기 (한 번만)

```bash
# 리눅스·맥
bash tools/new-keystore.sh
# 윈도우(파워셸)
powershell -ExecutionPolicy Bypass -File tools\new-keystore.ps1
```

- `keystore/posaeng-release.jks` 가 생긴다. **이 파일을 잃으면 앱 업데이트를 올릴 수 없다.**
  구글 드라이브 등 안전한 곳에 백업한다(저장소에는 올리지 않는다).
- 비밀번호는 화면에 출력하지 않고, 만든 사람이 그 자리에서 정한다.
  **피클 앱의 금고(Vault)에 `POSAENG_KEYSTORE_PASS` 이름으로 넣어 두면** 나중에 잊어도 꺼낼 수 있다.
- 비밀번호를 채팅에 적지 않는다(기록에 남는다).

## 실제 광고 ID 로 바꾸는 법 (애드몹 계정을 만든 뒤)

2026-12-17 에 **실제 ID 로 교체 완료**했다(앱 ID `ca-app-pub-6892791986749738~6788184759`,
배너 단위 ID `ca-app-pub-6892791986749738/1087292208`). 아래는 앞으로 다른 ID 로 바꿀 때의 절차다.

1. [admob.google.com](https://admob.google.com) 에서 계정을 만들고 **앱 추가** → Android →
   패키지 이름 `com.juhwan.posaeng` 입력 (아직 스토어에 없으면 '앱이 아직 스토어에 없음' 선택).
2. 앱 안에서 **광고 단위 추가 → 배너** → 이름은 아무거나(예: `posaeng_banner_bottom`).
3. 콘솔이 주는 두 값을 `android/gradle.properties` 에 넣는다.
   ```properties
   POSAENG_AD_APP_ID=ca-app-pub-****************~**********
   POSAENG_AD_UNIT=ca-app-pub-****************/**********
   ```
   - `POSAENG_AD_UNIT` = **배너 광고 단위 ID** (앱 ID 아님)
   - `POSAENG_AD_APP_ID` = 앱 ID (`~` 가 들어간 쪽)
4. `./gradlew bundleRelease` 로 다시 빌드해 AAB 를 새로 올린다(앱 업데이트).
5. 확인: 앱을 열었을 때 하단에 테스트 광고 문구("Test Ad")가 **더 이상 뜨지 않으면** 실제 광고가 나가는 중이다.

> 광고 단위를 바꾸는 곳은 이 파일 하나뿐이다. 코드에는 ID 가 없다(`BuildConfig` 로 주입).

## 데이터 주소 바꾸는 법 (GitHub Pages 주소가 정해진 뒤)

`android/gradle.properties` 의 한 줄:
```properties
POSAENG_DATA_URL=https://kkp3335-sketch.github.io/posaeng/
```
끝에 `/` 를 붙인다. 이 주소에서 `data.json`, `index.html`, `img/sheet_NN.jpg` 를 받는다.

## 동작 방식 (앱 심사에서 물어볼 수 있는 부분)

- 첫 실행: 앱에 들어 있는 씨앗(assets/site)을 `filesDir/site` 로 풀어 바로 화면을 연다. 이어서 서버의
  `data.json` version 을 확인하고, 서버가 살아 있고 version 이 다르면 `index.html`·스프라이트를 새로 받는다.
  서버 주소가 아직 자리표시자면 갱신은 조용히 건너뛰고 씨앗 화면이 그대로 뜬다.
- 다음 실행: `data.json` 의 `version` 값만 확인하고, 바뀐 게 있으면 새로 받는다. 받는 동안에도
  이전 캐시로 화면이 떠 있고, 다 받은 뒤 폴더를 바꿔치기하므로 깨진 화면이 보이지 않는다.
- 오프라인: 저장된 캐시로 그대로 열린다. 화면 위 '확인한 날짜'가 마지막 수집일이다.
- 권한: `INTERNET`, `ACCESS_NETWORK_STATE` 만 쓴다. 위치·연락처·사진 권한을 요청하지 않는다.
- 광고: 하단 고정 배너 1개. 전면·보상형 광고는 넣지 않았다. 웹 화면의 광고 자리(`.adbar`)는
  앱에서 숨기고 네이티브 배너가 대신 들어간다(`#app` 모드). 배너는 웹 화면과 **다른 칸**에 있어
  웹에서 화면 아래에 붙는 요소(상품 상세 시트)를 가리지 않는다.
- 화면 여백: 상태 표시줄·내비게이션 바·화면 컷아웃(`systemBars | displayCutout`) 높이만큼 콘텐츠를
  안쪽으로 들인다. 키보드가 올라오면 그 높이만큼 더 들이고 배너는 잠시 숨긴다.
