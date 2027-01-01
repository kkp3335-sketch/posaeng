# 매일 자정 넘어 수집을 윈도우 작업 스케줄러에 등록한다.
#   powershell -ExecutionPolicy Bypass -File install_task.ps1 -RepoPath C:\Users\...\posaeng
#
# 두 개를 만든다.
#   PosaengCollect        매일 00:05 · 00:30 · 01:00 · 06:00 4회 (절전이어도 깨워서 실행: -WakeToRun)
#                         — 달이 바뀌는 밤에 한 번 놓쳐도 그날 안에 반드시 한 번은 돌도록 4중 안전장치.
#                           이미 오늘 수집분이 있으면 collect_daily.ps1 이 1초 만에 그냥 끝낸다(중복 수집 없음).
#                           단 06:00 이후 첫 실행은 하루 한 번 오전 재수집(가격 인상분 반영 확인)을 한다.
#   PosaengCollectBoot    로그온할 때 (PC 가 꺼져 있어 못 돌았으면 이때 따라잡는다)
param(
    [Parameter(Mandatory = $true)][string]$RepoPath
)

$ErrorActionPreference = 'Stop'
$script = Join-Path $RepoPath 'pc\collect_daily.ps1'
if (-not (Test-Path $script)) {
    Write-Host "[X] collect_daily.ps1 이 없습니다: $script"
    exit 1
}

$ps = (Get-Command powershell.exe).Source
$action = New-ScheduledTaskAction -Execute $ps `
    -Argument "-NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$script`" -RepoPath `"$RepoPath`""

# 매일 00:05 · 00:30 · 01:00 · 06:00 (한국 시간) — 4회, 절전이어도 깨워서 실행
$daily = @(
    (New-ScheduledTaskTrigger -Daily -At '00:05'),
    (New-ScheduledTaskTrigger -Daily -At '00:30'),
    (New-ScheduledTaskTrigger -Daily -At '01:00'),
    (New-ScheduledTaskTrigger -Daily -At '06:00')
)
# 로그온 시 (부팅 뒤 따라잡기)
$boot = New-ScheduledTaskTrigger -AtLogOn

$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -WakeToRun `
    -DontStopIfGoingOnBatteries -AllowStartIfOnBatteries `
    -ExecutionTimeLimit (New-TimeSpan -Hours 2) `
    -MultipleInstances IgnoreNew

foreach ($pair in @(@('PosaengCollect', $daily), @('PosaengCollectBoot', $boot))) {
    $name = $pair[0]; $trigger = $pair[1]
    try {
        Register-ScheduledTask -TaskName $name -Action $action -Trigger $trigger -Settings $settings `
            -Force | Out-Null
        Write-Host "[O] 예약 작업 등록: $name"
    } catch {
        Write-Host "[X] $name 등록 실패: $($_.Exception.Message)"
        exit 1
    }
}

# 시간대 확인 — 00:05 등 트리거 시각은 PC 의 시간대 기준이다
$tz = (Get-TimeZone).Id
Write-Host "[i] PC 시간대: $tz (Asia/Seoul 이어야 한국 자정에 돕니다)"
if ($tz -ne 'Korea Standard Time') {
    Write-Host "[!] 시간대가 한국이 아닙니다. 설정 > 시간 및 언어 > 날짜 및 시간 에서 (UTC+09:00) 서울 로 바꿔 주세요."
}
Write-Host ""
Write-Host "다음으로 시험 실행:"
Write-Host "  powershell -ExecutionPolicy Bypass -File `"$script`" -RepoPath `"$RepoPath`" -Force"
exit 0
