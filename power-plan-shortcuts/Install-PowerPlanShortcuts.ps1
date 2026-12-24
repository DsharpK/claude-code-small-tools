# 전원 모드 원클릭 바로가기 생성기
# - 대상은 Windows 서명 바이너리 System32\powercfg.exe 하나뿐 (자체 실행 파일 없음)
# - 관리자 권한 불필요, 네트워크/레지스트리 사용 없음
# - 사용법:  .\Install-PowerPlanShortcuts.ps1          (설치)
#            .\Install-PowerPlanShortcuts.ps1 -Verify  (변조 여부 점검)
#            .\Install-PowerPlanShortcuts.ps1 -Remove  (제거)
param([switch]$Verify, [switch]$Remove)

$ErrorActionPreference = 'Stop'
$powercfg = Join-Path $env:SystemRoot 'System32\powercfg.exe'
$icon     = Join-Path $env:SystemRoot 'System32\powercfg.cpl'

# Windows 표준 전원 구성표 GUID (고정값)
$plans = @(
    @{ Name = '전원-고성능'; Guid = '8c5e7fda-e8bf-4a96-9a85-a6e23a8c635c' },
    @{ Name = '전원-균형';   Guid = '381b4222-f694-41f0-9685-ff5bb260df2e' },
    @{ Name = '전원-절전';   Guid = 'a1841308-3541-4fab-bc81-f71556f20b4a' }
)
$folders = @(
    [Environment]::GetFolderPath('Desktop'),
    (Join-Path ([Environment]::GetFolderPath('Programs')) '')
)

if ($Verify) {
    $sig = Get-AuthenticodeSignature $powercfg
    Write-Host "powercfg.exe 서명: $($sig.Status) ($($sig.SignerCertificate.Subject))"
    $app = New-Object -ComObject Shell.Application   # 한글 경로 안전
    foreach ($f in $folders) { foreach ($p in $plans) {
        $name = "$($p.Name).lnk"
        $item = $app.Namespace($f).ParseName($name)
        if (-not $item) { Write-Host "없음: $f\$name"; continue }
        $l = $item.GetLink
        $ok = ($l.Path -ieq $powercfg) -and ($l.Arguments -eq "/setactive $($p.Guid)")
        Write-Host ("{0}  {1}\{2}" -f $(if ($ok) {'정상'} else {'*** 변조 의심 ***'}), $f, $name)
    }}
    return
}

foreach ($f in $folders) { foreach ($p in $plans) {
    $path = Join-Path $f "$($p.Name).lnk"
    if (Test-Path $path) { Remove-Item $path -Force }
    if ($Remove) { continue }
    $sh = New-Object -ComObject WScript.Shell
    # COM(WScript.Shell)은 한글 경로를 ANSI로 처리해 실패하므로 ASCII 임시명으로 저장 후 개명
    $tmp = Join-Path $f ("pp_" + [guid]::NewGuid().ToString('N') + ".lnk")
    $l = $sh.CreateShortcut($tmp)
    $l.TargetPath       = $powercfg
    $l.Arguments        = "/setactive $($p.Guid)"
    $l.WindowStyle      = 7          # 최소화 상태로 실행
    $l.IconLocation     = "$icon,0"
    $l.Description      = "전원 모드: $($p.Name)"
    $l.Save()
    Move-Item -LiteralPath $tmp -Destination $path -Force
    Write-Host "생성: $path"
}}
