$ErrorActionPreference = 'SilentlyContinue'
Add-Type -AssemblyName System.Drawing
Add-Type @"
using System;
using System.Text;
using System.Runtime.InteropServices;
public class FV {
  public delegate bool EnumProc(IntPtr hWnd, IntPtr lParam);
  [DllImport("user32.dll")] public static extern bool EnumWindows(EnumProc cb, IntPtr lParam);
  [DllImport("user32.dll")] public static extern int GetWindowTextLength(IntPtr hWnd);
  [DllImport("user32.dll")] public static extern int GetWindowText(IntPtr hWnd, StringBuilder s, int n);
  [DllImport("user32.dll")] public static extern bool IsWindowVisible(IntPtr hWnd);
  [DllImport("user32.dll")] public static extern bool IsIconic(IntPtr hWnd);
  [DllImport("user32.dll")] public static extern uint GetWindowThreadProcessId(IntPtr hWnd, out uint pid);
  [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr hWnd, out RECT r);
  [DllImport("user32.dll")] public static extern bool PrintWindow(IntPtr hWnd, IntPtr hdc, uint flags);
  [DllImport("user32.dll")] public static extern bool SetWindowPos(IntPtr hWnd, IntPtr after, int x, int y, int cx, int cy, uint f);
  [DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr hWnd, int n);
  [DllImport("user32.dll")] public static extern IntPtr SetActiveWindow(IntPtr hWnd);
  [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr hWnd);
  [DllImport("user32.dll")] public static extern bool BringWindowToTop(IntPtr hWnd);
  [DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();
  [StructLayout(LayoutKind.Sequential)] public struct RECT { public int Left, Top, Right, Bottom; }
}
"@

$EXE = "C:\Program Files (x86)\Tencent\微信web开发者工具\微信开发者工具.exe"
$CLI = "C:\Program Files (x86)\Tencent\微信web开发者工具\cli.bat"
$OUT = "D:\property-parking-miniapp-main\verify"
New-Item -ItemType Directory -Force -Path $OUT | Out-Null

Get-Process -Name '微信开发者工具' -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
Start-Sleep -Seconds 4

Write-Host "=== 通过 CLI 启动 IDE ==="
& $CLI islogin 2>&1 | Select-Object -Last 2
Start-Sleep -Seconds 25

$ids = @(Get-Process -Name '微信开发者工具' -ErrorAction SilentlyContinue | ForEach-Object { $_.Id })
Write-Host ("IDE 进程数=" + $ids.Count)

$found = New-Object System.Collections.ArrayList
$cb = [FV+EnumProc]{
  param($h, $l)
  $p = 0
  [void][FV]::GetWindowThreadProcessId($h, [ref]$p)
  if ($ids -contains [int]$p) {
    $r = New-Object FV+RECT
    [void][FV]::GetWindowRect($h, [ref]$r)
    $w = $r.Right - $r.Left
    $ht = $r.Bottom - $r.Top
    if ($w -gt 200 -and $ht -gt 200) {
      $len = [FV]::GetWindowTextLength($h)
      $sb = New-Object System.Text.StringBuilder ($len + 2)
      if ($len -gt 0) { [void][FV]::GetWindowText($h, $sb, $sb.Capacity) }
      [void]$found.Add([pscustomobject]@{
        H = $h; W = $w; Ht = $ht
        Vis = [FV]::IsWindowVisible($h)
        Min = [FV]::IsIconic($h)
        Title = $sb.ToString()
      })
    }
  }
  return $true
}
[void][FV]::EnumWindows($cb, [IntPtr]::Zero)

Write-Host "=== 找到的窗口 ==="
$found | Format-Table -AutoSize

$i = 0
foreach ($w in ($found | Sort-Object -Property W -Descending)) {
  $i++
  $h = [IntPtr]$w.H
  [void][FV]::ShowWindow($h, 9)
  [void][FV]::ShowWindow($h, 5)
  [void][FV]::SetWindowPos($h, [IntPtr]::Zero, 5, 5, 1750, 1080, 0x0040)
  [void][FV]::BringWindowToTop($h)
  [void][FV]::SetForegroundWindow($h)
  Start-Sleep -Seconds 4

  $bmp = New-Object System.Drawing.Bitmap $w.W, $w.Ht
  $g = [System.Drawing.Graphics]::FromImage($bmp)
  $hdc = $g.GetHdc()
  $ok = [FV]::PrintWindow($h, $hdc, 2)
  $g.ReleaseHdc($hdc)
  $g.Dispose()

  $sum = 0.0; $sum2 = 0.0; $n = 0
  for ($y = 0; $y -lt $w.Ht; $y += 8) {
    for ($x = 0; $x -lt $w.W; $x += 8) {
      $c = $bmp.GetPixel($x, $y)
      $v = ($c.R + $c.G + $c.B) / 3.0
      $sum += $v; $sum2 += $v * $v; $n++
    }
  }
  $mean = $sum / $n
  $var = ($sum2 / $n) - ($mean * $mean)

  $path = "$OUT\win-$i.png"
  $bmp.Save($path, [System.Drawing.Imaging.ImageFormat]::Png)
  $bmp.Dispose()

  $verdict = if ($var -gt 100) { 'HAS-CONTENT' } else { 'BLANK' }
  Write-Host ("win-$i h=" + $w.H + " " + $w.W + "x" + $w.Ht + " title='" + $w.Title + "' Mean=" + [Math]::Round($mean, 1) + " Var=" + [Math]::Round($var, 1) + " => " + $verdict)
}

Write-Host ""
Write-Host "=== 最后前台窗口 ==="
$fg = [FV]::GetForegroundWindow()
Write-Host ("foreground handle=" + $fg)
