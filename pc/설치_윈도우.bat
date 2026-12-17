@echo off
chcp 65001 >nul
setlocal enabledelayedexpansion
title 오늘의 편의점 - 수집기 설치
echo.
echo ============================================================
echo   오늘의 편의점 : PC 수집기 설치 (윈도우)
echo ============================================================
echo.
echo  이 창은 1) 파이썬·깃 확인  2) 저장소 준비  3) 매일 00:00 자동 수집 등록
echo  을 차례로 합니다. 중간에 물어보는 것에만 답하면 됩니다.
echo.

rem ---------- 확정값 (2026-12-17) ----------
set "REPO_URL=https://github.com/kkp3335-sketch/posaeng.git"
set "GIT_USER_NAME=김주환"
set "GIT_USER_EMAIL=kkp3335@gmail.com"
set "REPO_DIR=%USERPROFILE%\posaeng"
rem 이 .bat 이 들어 있는 pc 폴더의 한 단계 위 = 압축을 푼 설치 폴더
for %%I in ("%~dp0..") do set "PKG=%%~fI"

rem ---------- 1) git ----------
where git >nul 2>nul
if errorlevel 1 goto :no_git
echo [O] Git 확인
goto :step_python

:no_git
echo [X] Git 이 없습니다.
echo     https://git-scm.com/download/win 에서 설치한 뒤 이 파일을 다시 실행해 주세요.
echo     설치 중 "Git from the command line..." 기본값 그대로 두면 됩니다.
start "" "https://git-scm.com/download/win"
pause
exit /b 1

rem ---------- 2) python ----------
:step_python
call :find_python
if defined PY goto :python_ok
echo [X] 파이썬이 없습니다. 자동 설치를 시도합니다 (몇 분 걸릴 수 있습니다).
where winget >nul 2>nul
if errorlevel 1 goto :no_python
winget install -e --id Python.Python.3.12 --accept-package-agreements --accept-source-agreements
call :find_python
if defined PY goto :python_ok

:no_python
echo.
echo [X] 파이썬을 자동으로 설치하지 못했습니다.
echo     Microsoft Store 에서 "Python 3.12" 를 설치하거나
echo     https://www.python.org/downloads/ 에서 설치하고 "Add python.exe to PATH" 를 체크한 뒤
echo     이 파일을 다시 실행해 주세요.
start "" "https://www.python.org/downloads/"
pause
exit /b 1

:python_ok
!PY! --version
echo [O] 파이썬 확인 (!PY!)

rem ---------- 3) 저장소 ----------
if exist "%REPO_DIR%\.git" goto :repo_existing

echo.
echo [i] GitHub 저장소를 확인합니다: %REPO_URL%
set "LSREMOTE=%TEMP%\posaeng_lsremote.txt"
git ls-remote --heads "%REPO_URL%" > "%LSREMOTE%" 2>&1
if errorlevel 1 goto :remote_error
set "HAS_COMMITS="
findstr /c:"refs/heads/" "%LSREMOTE%" >nul && set "HAS_COMMITS=1"
if defined HAS_COMMITS goto :repo_clone
goto :repo_seed

:remote_error
echo [X] 저장소에 접속하지 못했습니다.
type "%LSREMOTE%"
echo.
echo     - 인터넷이 되는지, 저장소 주소가 맞는지 확인해 주세요.
echo     - 비공개 저장소라면 뜨는 깃허브 로그인 창에서 승인해 주세요.
pause
exit /b 1

rem 이미 받아 둔 폴더 — 최신으로만 맞춘다
:repo_existing
echo [i] 이미 받아 둔 폴더가 있습니다: %REPO_DIR%
cd /d "%REPO_DIR%"
git pull --rebase --autostash
git rev-parse --abbrev-ref --symbolic-full-name "@{u}" >nul 2>nul
if not errorlevel 1 goto :repo_ready
echo [i] 아직 깃허브에 올리지 않은 상태입니다. 올립니다...
git push -u origin HEAD
if errorlevel 1 goto :push_failed
goto :repo_ready

rem 저장소에 이미 내용이 있다 — 받아 오기만 한다
:repo_clone
echo [i] 저장소에 이미 내용이 있습니다. 받아 옵니다...
git clone "%REPO_URL%" "%REPO_DIR%"
if errorlevel 1 goto :clone_failed
cd /d "%REPO_DIR%"
goto :repo_ready

:clone_failed
echo [X] 저장소를 받지 못했습니다.
if exist "%REPO_DIR%" echo     이미 있는 폴더 때문에 막혔다면 그 폴더 이름을 바꾼 뒤 다시 실행해 주세요: %REPO_DIR%
echo     깃허브 로그인 창이 뜨면 승인해 주세요.
pause
exit /b 1

rem 빈 저장소 — 설치 폴더의 파일을 올려서 시작한다 (최초 1회)
:repo_seed
echo [i] 저장소가 아직 비어 있습니다. 설치 폴더의 파일을 올려서 시작합니다.
if not exist "%REPO_DIR%" mkdir "%REPO_DIR%"
if /I "%PKG%"=="%REPO_DIR%" goto :seed_copied
robocopy "%PKG%" "%REPO_DIR%" /E /R:1 /W:1 /NFL /NDL /NJH /NJS /NP /XD build .gradle .kotlin .android site img_src >nul
if errorlevel 8 goto :copy_failed
:seed_copied
cd /d "%REPO_DIR%"
git init
git config --get user.name >nul 2>nul
if errorlevel 1 git config user.name "%GIT_USER_NAME%"
git config --get user.email >nul 2>nul
if errorlevel 1 git config user.email "%GIT_USER_EMAIL%"
git add -A
git commit -m "init: 오늘의 편의점 (PC 수집기 + 파이프라인 + 앱)"
if errorlevel 1 goto :commit_failed
git branch -M main
git remote remove origin >nul 2>nul
git remote add origin "%REPO_URL%"
echo [i] 깃허브에 올립니다. 로그인 창이 뜨면 승인해 주세요 (처음 한 번만).
git push -u origin main
if errorlevel 1 goto :push_failed
echo [O] 저장소에 올렸습니다.
echo     브라우저에서 한 번만 해 두세요: 저장소 Settings - Pages - Source: GitHub Actions
goto :repo_ready

:copy_failed
echo [X] 설치 폴더를 %REPO_DIR% 로 복사하지 못했습니다.
pause
exit /b 1

:commit_failed
echo [X] 첫 커밋을 만들지 못했습니다.
pause
exit /b 1

:push_failed
echo [X] 깃허브에 올리지 못했습니다. 로그인 승인 뒤 이 파일을 다시 실행하면 이어서 올립니다.
pause
exit /b 1

rem ---------- 3) 끝 · 4) 예약 작업 등록 ----------
:repo_ready
echo [O] 저장소 준비 완료: %REPO_DIR%
powershell -NoProfile -ExecutionPolicy Bypass -File "%REPO_DIR%\pc\install_task.ps1" -RepoPath "%REPO_DIR%"
if errorlevel 1 goto :task_failed

rem ---------- 5) 지금 한 번 시험 ----------
echo.
echo ============================================================
echo   시험 수집을 지금 한 번 돌려 봅니다 (CU 2페이지만, 10초쯤)
echo ============================================================
!PY! "%REPO_DIR%\pipeline\collect_kr.py" --brand cu --pages 2 --dry
echo.
echo ============================================================
echo   설치 끝.
echo   - 매일 00:00 에 자동으로 수집합니다.
echo   - PC 가 꺼져 있었다면 다음에 켤 때 자동으로 따라잡습니다 (로그온 시 실행).
echo   - 기록: %REPO_DIR%\pc\logs
echo   - 등록 확인: 작업 스케줄러에서 "PosaengCollect" 두 개
echo   - 첫 수집이 올라가면 GitHub Actions 가 사이트를 갱신합니다.
echo   - Actions 가 처음 한 번 "한국 수집분 확인" 에서 실패할 수 있는데, 그건 정상입니다.
echo ============================================================
pause
exit /b 0

:task_failed
echo [X] 예약 작업 등록에 실패했습니다. 관리자 권한으로 이 파일을 다시 실행해 보세요.
pause
exit /b 1

rem ---------- 도우미: 파이썬 찾기 ----------
:find_python
set "PY="
where python >nul 2>nul && set "PY=python"
if not defined PY (
  where py >nul 2>nul && set "PY=py -3"
)
if not defined PY if exist "%LOCALAPPDATA%\Programs\Python\Python312\python.exe" set "PY=%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
if not defined PY if exist "%LOCALAPPDATA%\Programs\Python\Python313\python.exe" set "PY=%LOCALAPPDATA%\Programs\Python\Python313\python.exe"
if not defined PY if exist "%LOCALAPPDATA%\Programs\Python\Python311\python.exe" set "PY=%LOCALAPPDATA%\Programs\Python\Python311\python.exe"
if defined PY (
  !PY! --version >nul 2>nul
  if errorlevel 1 set "PY="
)
exit /b 0
