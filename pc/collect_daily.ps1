<#
  오늘의 편의점 — PC 쪽 수집 실행기 (윈도우)
  매일 00:00 과 로그온 때 작업 스케줄러가 부른다. 손으로도 돌릴 수 있다.

    powershell -ExecutionPolicy Bypass -File pc\collect_daily.ps1 -RepoPath C:\Users\me\posaeng
    ... -Force        이미 오늘 수집했어도 다시 돈다
    ... -Brand cu     한 브랜드만

  하는 일
    1) 저장소를 최신으로 (git pull --rebase --autostash)
    2) 오늘 수집분이 이미 있으면 조용히 끝난다 (00:00 과 로그온이 겹쳐도 한 번만)
    3) 인터넷이 붙을 때까지 최대 5분 기다린다 (PC 를 켜자마자 도는 경우)
    4) collect_kr.py 실행 → CU·세븐 목록 + 세븐 카탈로그
    5) 결과를 git add/commit/push → GitHub Actions 가 이어서 빌드·대조·배포
    6) 로그를 pc\logs\YYYY-MM-DD.log 에 남긴다
#>
param(
    [Parameter(Mandatory = $true)][string]$RepoPath,
    [switch]$Force,
    [string]$Brand = 'all'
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
Log "=== 수집 시작 (RepoPath=$RepoPath, Brand=$Brand, Force=$Force) ==="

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

# 2) 오늘 이미 했는지
$meta = Join-Path $RepoPath 'research\collect.json'
$today = (Get-Date).ToString('yyyy-MM-dd')
if (-not $Force -and (Test-Path $meta)) {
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
            Log "오늘($today) 수집분이 이미 있어 끝냅니다."
            exit 0
        }
    } catch {
        Log "기존 수집 파일을 읽지 못했습니다(무시하고 진행): $($_.Exception.Message)"
    }
}

# 3) 인터넷 대기 (최대 5분)
for ($i = 1; $i -le 30; $i++) {
    if (Test-Connection -ComputerName 'cu.bgfretail.com' -Count 1 -Quiet -ErrorAction SilentlyContinue) {
        Log "인터넷 확인"
        break
    }
    Log "인터넷을 기다리는 중... ($i/30)"
    Start-Sleep -Seconds 10
}

# 4) 수집
$py = Find-Python
if (-not $py) {
    Log "[X] 파이썬을 찾지 못했습니다. 설치_윈도우.bat 을 다시 실행해 주세요."
    exit 1
}
Log "파이썬: $py"
& $py (Join-Path $RepoPath 'pipeline\collect_kr.py') --brand $Brand 2>&1 | ForEach-Object { Log $_ }
$code = $LASTEXITCODE
Log "collect_kr.py 종료 코드: $code (0=정상, 3=한 브랜드 실패)"

# 5) 올리기 — 실패한 브랜드가 있어도 받은 것만 올린다(Actions 가 나머지를 직전 것으로 유지)
$paths = @('research/cu_live/collect.json', 'research/seven_live/collect.json', 'research/collect.json')
git add $paths 2>&1 | ForEach-Object { Log "git add: $_" }
git diff --cached --quiet
if ($LASTEXITCODE -eq 0) {
    Log "바뀐 내용이 없어 커밋을 건너뜁니다."
} else {
    $msg = "data: {0} 한국 수집 (CU·세븐 목록)" -f $today
    git commit -m $msg 2>&1 | ForEach-Object { Log "git commit: $_" }
    git push 2>&1 | ForEach-Object { Log "git push: $_" }
    if ($LASTEXITCODE -eq 0) {
        Log "올리기 완료 — GitHub Actions 가 빌드합니다."
    } else {
        Log "[X] git push 실패. 깃허브 로그인(자격 증명)을 확인해 주세요."
    }
}

Log "=== 끝 ==="
exit $code
