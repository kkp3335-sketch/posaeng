# posaeng daily collector
param(
    [Parameter(Mandatory = $true)][string]$RepoPath,
    [switch]$Force,
    [string]$Brand = 'all',
    # -ImagesOnly: 목록 수집은 건너뛰고 세븐 사진(앱 CDN·공식 사이트)만 받아 올린다.
    #   오늘 수집분이 이미 올라가 있어도 한 번 더 돌려 빠진 사진만 채울 수 있다(main 푸시 → Actions 재빌드).
    [switch]$ImagesOnly
)

$ErrorActionPreference = 'Continue'
$logDir = Join-Path $RepoPath 'pc\logs'
New-Item -ItemType Directory -Force -Path $logDir | Out-Null
$logFile = Join-Path $logDir ("{0}.log" -f (Get-Date -Format 'yyyy-MM-dd'))

function Log($msg) {
    $line = "[{0}] {1}" -f (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'), $msg
    Write-Host $line
    Add-Content -Path $logFile -Value $line -Encoding UTF8
}

function Find-Python {
    foreach ($c in @('python', 'py')) {
        $cmd = Get-Command $c -ErrorAction SilentlyContinue
        if ($cmd) { return $cmd.Source }
    }
    return $null
}

# 1) 저장소 최신화
Set-Location $RepoPath
Log "=== 수집 시작 (RepoPath=$RepoPath, Brand=$Brand, Force=$Force, ImagesOnly=$ImagesOnly) ==="

# 깃을 처음 설치한 PC 는 커밋 작성자(이름·메일)가 비어 있어 commit 이 막힌다 — 없을 때만 이 저장소에 채운다
if (-not (git config --get user.name)) {
    git config user.name '김주환'
    Log "git user.name 이 없어 이 저장소에만 설정했습니다"
}
if (-not (git config --get user.email)) {
    git config user.email 'kkp3335@gmail.com'
    Log "git user.email 이 없어 이 저장소에만 설정했습니다"
}
git pull --rebase --autostash 2>&1 | ForEach-Object { Log "git: $_" }

# 2) 오늘 이미 했는지 — 06:00 이후에는 하루 한 번 더(오전 재수집) 받는다
#    왜: CU·세븐 공식 홈페이지가 자정 직후(00:45 수집)에는 그날 가격 인상분을 아직 반영하지 않아
#        아침에 보면 100~500원 낮은 구(12월) 가격이 남았다(2027-01-01 감사 39건).
#        그래서 한국 시간 06:00 트리거에서는 오늘 수집분이 있어도 **한 번만** 다시 받아 최신 가격으로 덮어쓴다.
#        재수집을 마치면 pc\logs\morning-<날짜>.done 마커를 남겨 그 뒤 실행(로그온 등)은 건너뛴다.
$meta = Join-Path $RepoPath 'research\collect.json'
$today = (Get-Date).ToString('yyyy-MM-dd')
$nowHour = (Get-Date).Hour
$morningDone = Join-Path $logDir ("morning-{0}.done" -f $today)
$morningRecollect = (-not $Force -and -not $ImagesOnly -and $nowHour -ge 6 -and -not (Test-Path $morningDone))
if (-not $Force -and -not $ImagesOnly -and (Test-Path $meta)) {
    try {
        $m = Get-Content $meta -Raw -Encoding UTF8 | ConvertFrom-Json
        $cu = Join-Path $RepoPath 'research\cu_live\collect.json'
        $sv = Join-Path $RepoPath 'research\seven_live\collect.json'
        $okCu = $false; $okSv = $false
        if (Test-Path $cu) {
            $d = Get-Content $cu -Raw -Encoding UTF8 | ConvertFrom-Json
            $okCu = ($d.collected -eq $today -and $d.ok)
        }
        if (Test-Path $sv) {
            $d = Get-Content $sv -Raw -Encoding UTF8 | ConvertFrom-Json
            $okSv = ($d.collected -eq $today -and $d.ok)
        }
        if ($okCu -and $okSv) {
            if ($morningRecollect) {
                Log "오늘($today) 수집분이 있지만 06:00 이후 1회 재수집 차례입니다(오전 가격 갱신) — 다시 받습니다."
            } else {
                if ($nowHour -ge 6 -and (Test-Path $morningDone)) {
                    Log "오늘($today) 수집분이 이미 있고 오전 재수집도 마쳐 끝냅니다."
                } else {
                    Log "오늘($today) 수집분이 이미 있어 끝냅니다."
                }
                exit 0
            }
        }
    } catch {
        Log "기존 수집 파일을 읽지 못했습니다(무시하고 진행): $($_.Exception.Message)"
    }
}

# 3) 인터넷 대기 (최대 5분)
for ($i = 1; $i -le 30; $i++) {
    if ($true) {
        Log "인터넷 확인"
        break
    }
    Log "인터넷을 기다리는 중... ($i/30)"
    Start-Sleep -Seconds 10
}

# 4) 수집
$env:PYTHONIOENCODING='utf-8'; $env:PYTHONUTF8='1'; $py = Find-Python
if (-not $py) {
    Log "[X] 파이썬을 찾지 못했습니다. 설치_윈도우.bat 을 다시 실행해 주세요."
    exit 1
}
Log "파이썬: $py"
$code = 0
if (-not $ImagesOnly) {
    & $py (Join-Path $RepoPath 'pipeline\collect_kr.py') --brand $Brand 2>&1 | ForEach-Object { Log $_ }
    $code = $LASTEXITCODE
    Log "collect_kr.py 종료 코드: $code (0=정상, 3=한 브랜드 실패)"
}

# 4-1) 세븐 앱 카탈로그 사진 — 한국 IP PC 전용(해외 IP 는 static.7-elevenapp.co.kr 403)
#      img_src/seven_api/ 에 없는 것만 천천히 받는다. 커밋해 두면 Actions(build_seven_rows)가 다운로드 없이 그대로 재사용한다.
& $py (Join-Path $RepoPath 'pipeline\collect_kr.py') --fetch-seven-api-images 2>&1 | ForEach-Object { Log $_ }
Log "세븐 앱 사진 종료 코드: $LASTEXITCODE"

# 4-2) 세븐 공식 사진 — 앱 카탈로그 사진이 실제 img_src/seven_api/ 에 없는 상품만 받는다(짝이 있다는 이유만으로 건너뛰지 않는다)
#      (한국 IP PC 전용. GITHUB_ACTIONS 환경변수가 있으면 collect_kr.py 가 스스로 건너뛴다)
& $py (Join-Path $RepoPath 'pipeline\collect_kr.py') --fetch-seven-images 2>&1 | ForEach-Object { Log $_ }
Log "세븐 공식 사진 종료 코드: $LASTEXITCODE"

# 5) 올리기 — 실패한 브랜드가 있어도 받은 것만 올린다(Actions 가 나머지를 직전 것으로 유지)
$paths = @('research/cu_live/collect.json', 'research/seven_live/collect.json', 'research/seven_live/seven_catalog.json', 'research/collect.json')
$webDir = Join-Path $RepoPath 'img_src\seven_web'
if (Test-Path $webDir) {
    $webFiles = @(Get-ChildItem -Path $webDir -File -ErrorAction SilentlyContinue)
    if ($webFiles.Count -gt 0) { $paths += 'img_src/seven_web' }
}
$apiDir = Join-Path $RepoPath 'img_src\seven_api'
if (Test-Path $apiDir) {
    $apiFiles = @(Get-ChildItem -Path $apiDir -File -ErrorAction SilentlyContinue)
    if ($apiFiles.Count -gt 0) { $paths += 'img_src/seven_api' }
}
git add $paths 2>&1 | ForEach-Object { Log "git add: $_" }
git diff --cached --quiet
if ($LASTEXITCODE -eq 0) {
    Log "바뀐 내용이 없어 커밋을 건너뜁니다."
} else {
    if ($ImagesOnly) {
        $msg = "data: {0} 세븐 사진 보충 (한국 IP PC)" -f $today
    } else {
        $msg = "data: {0} 한국 수집 (CU·세븐 목록)" -f $today
    }
    git commit -m $msg 2>&1 | ForEach-Object { Log "git commit: $_" }
    git push 2>&1 | ForEach-Object { Log "git push: $_" }
    if ($LASTEXITCODE -eq 0) {
        Log "올리기 완료 — GitHub Actions 가 빌드합니다."
    } else {
        Log "[X] git push 실패. 깃허브 로그인(자격 증명)을 확인해 주세요."
    }
}

Log "=== 끝 ==="
# 6) 오전(06:00 이후) 전체 재수집을 마쳤으면 오늘 마커를 남긴다 — 같은 날 다시 돌아도 중복 수집하지 않는다
#    (한 브랜드만 받은 -Brand cu/seven 이나 실패 코드 3 은 마커를 남기지 않는다 — 다음 실행이 이어서 받는다)
if (-not $ImagesOnly -and $Brand -eq 'all' -and $code -eq 0 -and $nowHour -ge 6) {
    try {
        Set-Content -Path $morningDone -Value ("{0} morning recollect done" -f (Get-Date -Format 'yyyy-MM-dd HH:mm:ss')) -Encoding UTF8
        Log "오전 재수집 완료 표시: $morningDone"
    } catch {
        Log "오전 재수집 표시를 남기지 못했습니다(무시): $($_.Exception.Message)"
    }
}
exit $code
