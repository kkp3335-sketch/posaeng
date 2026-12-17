# 앱 서명 키스토어를 만든다 (한 번만). 비밀번호는 이 자리에서 직접 정한다.
$ErrorActionPreference = 'Stop'
Set-Location (Join-Path $PSScriptRoot '..')
New-Item -ItemType Directory -Force -Path 'keystore' | Out-Null
$ks = 'keystore\posaeng-release.jks'
if (Test-Path $ks) {
    Write-Host "이미 키스토어가 있습니다: $ks"
    Write-Host "덮어쓰면 이후 업데이트를 올릴 수 없습니다. 그대로 둡니다."
    exit 1
}
$p1 = Read-Host "키스토어 비밀번호 (8자 이상, 직접 정하세요)" -AsSecureString
$p2 = Read-Host "한 번 더" -AsSecureString
$s1 = [Runtime.InteropServices.Marshal]::PtrToStringAuto([Runtime.InteropServices.Marshal]::SecureStringToBSTR($p1))
$s2 = [Runtime.InteropServices.Marshal]::PtrToStringAuto([Runtime.InteropServices.Marshal]::SecureStringToBSTR($p2))
if ($s1 -ne $s2) { Write-Host "두 번이 다릅니다."; exit 1 }
if ($s1.Length -lt 8) { Write-Host "8자 이상으로 정해 주세요."; exit 1 }
$cn = Read-Host "이름(영문, 예: Kim Juhwan)"
if ([string]::IsNullOrWhiteSpace($cn)) { $cn = 'Posaeng' }

$env:P = $s1
keytool -genkeypair -v -keystore $ks -alias posaeng -storepass:env P -keypass:env P `
    -keyalg RSA -keysize 4096 -validity 10000 -dname "CN=$cn, O=TodayConvenience, C=KR"
Remove-Item Env:\P -ErrorAction SilentlyContinue

Write-Host ""
Write-Host "만들었습니다: $ks"
Write-Host "★ 이 파일을 잃으면 앱을 업데이트할 수 없습니다. 안전한 곳에 백업하세요."
Write-Host "★ 비밀번호는 피클 앱 금고(Vault)에 POSAENG_KEYSTORE_PASS 로 저장해 두세요."
