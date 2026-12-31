# 주환님 PC 설치 가이드 — 매일 자동 수집

이걸 한 번 해 두면 **매일 밤 12시에 PC 가 스스로 CU·세븐 행사 목록을 모아 올리고**,
GitHub 이 나머지(조립·대조·배포)를 끝낸다. 손으로 할 일은 없다.

준비물: 인터넷이 되는 윈도우 PC, GitHub 계정(`kkp3335-sketch`, 저장소 `posaeng` 은 만들어 둔 상태).

---

## 1. 한 번만: 설치

1. `posaeng-pc-pack.zip` 을 받아 **바탕화면 같은 곳에 압축을 푼다**(경로에 한글·공백이 있어도 된다).
2. 압축을 푼 폴더 안 `pc\설치_윈도우.bat` 를 **더블클릭**
3. 창이 열리면 안내에 따라:
   - `Git` 이 없다고 하면 → 열리는 페이지에서 설치(기본값 그대로 Next) → `.bat` 다시 실행
   - `파이썬` 이 없다고 하면 → 자동 설치를 시도한다. 실패하면 Microsoft Store 의 **Python 3.12** 설치
4. 저장소는 **묻지 않고 자동으로** `https://github.com/kkp3335-sketch/posaeng` 를 쓴다.
   - 저장소가 아직 비어 있으면 → 압축을 푼 폴더 내용을 `C:\Users\<이름>\posaeng` 으로 복사해 **첫 커밋으로 올린다**
     (깃허브 로그인 창이 뜨면 승인 — 처음 한 번만).
   - 이미 내용이 있는 저장소면 → `C:\Users\<이름>\posaeng` 으로 받아 오기만 한다.
5. 마지막에 **시험 수집**이 자동으로 돈다. `CU 1+1 p1: 40건` 같은 줄이 보이면 성공이다.
6. 끝나면 작업 스케줄러에 두 개가 등록된다.
   - `PosaengCollect` — 매일 00:05 · 00:30 · 01:00 · 06:00 (4회, 절전이어도 깨워서 실행)
   - `PosaengCollectBoot` — PC 켤 때(꺼져 있어 못 돌았으면 이때 따라잡기)

> **설치 직후에 깃허브에서 한 번만 해 둘 것** (브라우저에서)
> 1. 저장소 → **Settings → Pages → Source: GitHub Actions**
> 2. 저장소 → **Settings → Actions → General → Workflow permissions: Read and write**
>
> 첫 설치 때 올린 커밋 때문에 Actions 가 한 번 돌면서 `한국 수집분 확인` 에서 **빨간 실패 + 이슈**가 남을 수 있다.
> 그건 정상이다(아직 수집분이 없을 뿐). 다음 수집이 올라가면 풀린다.

## 2. 확인하는 법

- **작업 스케줄러** (시작 → "작업 스케줄러") → 왼쪽 **작업 스케줄러 라이브러리** →
  `PosaengCollect`, `PosaengCollectBoot` 두 개가 보이면 정상.
- **수동으로 한 번 돌려 보기** (관리자 파워셸):
  ```powershell
  powershell -ExecutionPolicy Bypass -File "$env:USERPROFILE\posaeng\pc\collect_daily.ps1" -RepoPath "$env:USERPROFILE\posaeng" -Force
  ```
- **사진만 다시 받아 올리기** (오늘 수집분이 이미 있어도 세븐 사진만 보충):
  ```powershell
  powershell -ExecutionPolicy Bypass -File "$env:USERPROFILE\posaeng\pc\collect_daily.ps1" -RepoPath "$env:USERPROFILE\posaeng" -ImagesOnly
  ```
- **기록 보기**: `C:\Users\<이름>\posaeng\pc\logs\2026-12-18.log`
- **결과 보기**: GitHub → Actions 탭에 `daily-refresh` 실행이 하나 생기고, 끝나면
  `https://kkp3335-sketch.github.io/posaeng/` 이 오늘 날짜로 바뀐다.

## 3. 잘 안 될 때

| 증상 | 원인 / 해결 |
|---|---|
| 설치 중 `저장소에 접속하지 못했습니다` | 인터넷·주소 확인. 비공개 저장소면 깃허브 로그인 창에서 승인 |
| 설치 중 `첫 올리기에 실패했습니다` | 깃허브 로그인 승인 뒤 `.bat` 를 **다시 실행**하면 이어서 올린다(이미 만든 커밋은 그대로) |
| 설치 중 `이미 있는 폴더 때문에` | `C:\Users\<이름>\posaeng` 폴더 이름을 `posaeng_old` 로 바꾼 뒤 다시 실행 |
| 수집이 `ok:false` | 사이트가 잠깐 막혔거나 마크업이 바뀜. 로그의 `WARN`·`errors` 확인. 다음 날 다시 돌면 대개 회복 |
| `git push` 실패 | 깃허브 로그인 만료. 파워셸에서 `git pull` 한 번 실행하면 로그인 창이 뜬다 |
| Actions 이슈 "[자동갱신 실패]" | 이슈 본문에 어느 단계에서 멈췄는지 적혀 있다. `한국 수집분 확인` 이면 PC 쪽, `대조` 면 데이터 문제 |
| 사이트 날짜가 안 바뀜 | Actions 실행이 실패했거나 Pages 배포 전이다. Settings → Pages 가 **GitHub Actions** 인지 확인 |
| PC 를 바꿈 | 새 PC 에서 `설치_윈도우.bat` 를 다시 실행하면 끝(예약 작업이 새 PC 에 등록된다) |

## 4. 알아 둘 것
- **매일 00:05·00:30·01:00·06:00 에 4번 시도**한다(달이 바뀌는 밤에 한 번 놓쳐도 그날 안에 반드시 한 번은 돌도록).
  이미 그날 수집분이 있으면 1초 만에 그냥 끝난다(중복 수집 없음).
  PC 가 꺼져 있었으면 다음에 켤 때 `PosaengCollectBoot`(로그온 시)가 따라잡는다
  (그때까지 사이트는 어제 날짜로 유지되고, 그 사실이 앱 화면 위 날짜에 그대로 보인다).
- PC 가 잠들어 있어도 **깨워서 실행한다**(-WakeToRun). 전원이 연결돼 있으면 자정 넘어 자동으로 깨어난다.
  '작업이 실행되지 않으면 최대한 빨리 실행'(StartWhenAvailable) 설정도 함께 켜 둔다.
- 수집은 5~8분 걸리고, 그동안 PC 로 하는 다른 일에 거의 영향이 없다.
- 수집 파일은 GitHub 저장소에 자동으로 커밋된다(하루 약 0.5MB).
- 압축을 푼 폴더는 설치 뒤에 지워도 된다 — 실제로 도는 것은 `C:\Users\<이름>\posaeng` 쪽이다.
