# 一键重启微信开发者工具并生成登录二维码
# 用法：powershell -ExecutionPolicy Bypass -File .\scripts\restart-ide.ps1

$ErrorActionPreference = 'Continue'
$CLI = "C:\Program Files (x86)\Tencent\微信web开发者工具\cli.bat"
$QR  = "D:\property-parking-miniapp-main\qr-login.jpg"
$RAW = "D:\property-parking-miniapp-main\qr-login-raw.png"

Write-Host "[1/4] 结束所有 IDE 进程 ..."
Get-CimInstance Win32_Process |
  Where-Object { $_.Name -eq '微信开发者工具.exe' } |
  ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
Start-Sleep -Seconds 4

Write-Host "[2/4] 清理旧二维码 ..."
Remove-Item $QR, $RAW -Force -ErrorAction SilentlyContinue

Write-Host "[3/4] 启动 IDE 并生成二维码 ..."
Remove-Item $RAW -Force -ErrorAction SilentlyContinue
Start-Job -ScriptBlock {
  param($cli, $out)
  & $cli login -f image -o $out --result-output "D:\property-parking-miniapp-main\qr-result.json" 2>&1
} -ArgumentList $CLI, $RAW | Out-Null

for ($i = 0; $i -lt 40; $i++) {
  Start-Sleep -Seconds 1
  if (Test-Path $RAW) { break }
}
Start-Sleep -Seconds 2

if (-not (Test-Path $RAW)) {
  Write-Host "  !! 二维码未生成，检查 IDE 是否正常启动"
  exit 1
}

$b = [System.IO.File]::ReadAllBytes($RAW)
if ($b[0] -eq 0xFF -and $b[1] -eq 0xD8) {
  Move-Item $RAW $QR -Force
} else {
  Move-Item $RAW $QR -Force
}

Write-Host "[4/4] 二维码已生成：$QR"
Write-Host ""
Write-Host "用手机微信扫码。扫码成功后执行："
Write-Host "  & `"$CLI`" islogin"
Write-Host "  & `"$CLI`" open --project `"D:\property-parking-miniapp-main\frontend\dist\build\mp-weixin`""
