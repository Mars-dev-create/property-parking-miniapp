$ErrorActionPreference = 'SilentlyContinue'
Add-Type -AssemblyName System.Drawing
Add-Type @"
using System;
using System.Text;
using System.Runtime.InteropServices;
public class WW {
  public delegate bool EnumProc(IntPtr hWnd, IntPtr lParam);
  [DllImport("user32.dll")] public static extern bool EnumWindows(EnumProc cb, IntPtr lParam);
  [DllImport("user32.dll")] public static extern int GetWindowTextLength(IntPtr hWnd);
  [DllImport("user32.dll")] public static extern int GetWindowText(IntPtr hWnd, StringBuilder s, int n);
  [DllImport("user32.dll")] public static extern bool IsWindowVisible(IntPtr hWnd);
  [DllImport("user32.dll")] public static extern uint GetWindowThreadProcessId(IntPtr hWnd, out uint pid);
  [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr hWnd, out RECT r);
  [DllImport("user32.dll")] public static extern bool PrintWindow(IntPtr hWnd, IntPtr hdc, uint flags);
  [DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr hWnd, int n);
  [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr hWnd);
  [DllImport("user32.dll")] public static extern bool SetWindowPos(IntPtr hWnd, IntPtr a, int x, int y, int cx, int cy, uint f);
  [StructLayout(LayoutKind.Sequential)] public struct RECT { public int Left, Top, Right, Bottom; }
}
"@

$EXE = "C:\Program Files (x86)\Tencent\微信web开发者工具\微信开发者工具.exe"
$CLI = "C:\Program Files (x86)\Tencent\微信web开发者工具\cli.bat"
$OUT = "D:\property-parking-miniapp-main\matrix"
New-Item -ItemType Directory -Force -Path $OUT | Out-Null

function Kill-IDE {
  Get-CimInstance Win32_Process | Where-Object { $_.Name -eq '微信开发者工具.exe' } | ForEach-Object {
    Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue
  }
  Start-Sleep -Seconds 3
}

function Get-IDEState {
  $procs = Get-Process -Name '微信开发者工具' -ErrorAction SilentlyContinue
  $count = ($procs | Measure-Object).Count
  $ids = @($procs | ForEach-Object { $_.Id })
  $wins = New-Object System.Collections.ArrayList
  if ($count -gt 0) {
    $cb = [WW+EnumProc]{
      param($h, $l)
      $p = 0
      [void][WW]::GetWindowThreadProcessId($h, [ref]$p)
      if ($ids -contains [int]$p) {
        $r = New-Object WW+RECT
        [void][WW]::GetWindowRect($h, [ref]$r)
        $w = $r.Right - $r.Left
        $ht = $r.Bottom - $r.Top
        if ($w -gt 400 -and $ht -gt 400) {
          $len = [WW]::GetWindowTextLength($h)
          $sb = New-Object System.Text.StringBuilder ($len + 2)
          if ($len -gt 0) { [void][WW]::GetWindowText($h, $sb, $sb.Capacity) }
          [void]$wins.Add([pscustomobject]@{ H = $h; W = $w; Ht = $ht; Vis = [WW]::IsWindowVisible($h); Title = $sb.ToString() })
        }
      }
      return $true
    }
    [void][WW]::EnumWindows($cb, [IntPtr]::Zero)
  }
  return [pscustomobject]@{ Count = $count; Wins = $wins }
}

function Measure-Brightness($h, $w, $ht) {
  try {
    $bmp = New-Object System.Drawing.Bitmap $w, $ht
    $g = [System.Drawing.Graphics]::FromImage($bmp)
    $hdc = $g.GetHdc()
    $ok = [WW]::PrintWindow([IntPtr]$h, $hdc, 2)
    $g.ReleaseHdc($hdc)
    $g.Dispose()
    $sum = 0.0; $sum2 = 0.0; $n = 0
    $stepX = [Math]::Max(1, [int]($w / 60))
    $stepY = [Math]::Max(1, [int]($ht / 60))
    for ($y = 0; $y -lt $ht; $y += $stepY) {
      for ($x = 0; $x -lt $w; $x += $stepX) {
        $c = $bmp.GetPixel($x, $y)
        $v = ($c.R + $c.G + $c.B) / 3.0
        $sum += $v; $sum2 += $v * $v; $n++
      }
    }
    $bmp.Dispose()
    $mean = $sum / $n
    $variance = ($sum2 / $n) - ($mean * $mean)
    return [pscustomobject]@{ Ok = $ok; Mean = [Math]::Round($mean, 1); Var = [Math]::Round($variance, 1) }
  } catch {
    return [pscustomobject]@{ Ok = $false; Mean = -1; Var = -1 }
  }
}

$CASES = @(
  @{ Name = 'A-baseline';        Args = @() },
  @{ Name = 'B-disable-gpu';     Args = @('--disable-gpu') },
  @{ Name = 'C-no-compositing';  Args = @('--disable-gpu-compositing') },
  @{ Name = 'D-angle-d3d11';     Args = @('--use-angle=d3d11') },
  @{ Name = 'E-angle-gl';        Args = @('--use-angle=gl') },
  @{ Name = 'F-angle-swiftshader'; Args = @('--use-angle=swiftshader', '--disable-gpu-sandbox') },
  @{ Name = 'G-disable-gpu-all'; Args = @('--disable-gpu', '--disable-gpu-compositing', '--disable-gpu-rasterization', '--disable-accelerated-2d-canvas') },
  @{ Name = 'H-no-occlusion';    Args = @('--disable-features=CalculateNativeWinOcclusion', '--disable-backgrounding-occluded-windows') }
)

$results = @()
foreach ($c in $CASES) {
  Write-Host ""
  Write-Host ("===== " + $c.Name + " =====")
  Kill-IDE
  if ($c.Args.Count -gt 0) {
    Start-Process -FilePath $EXE -ArgumentList $c.Args
  } else {
    & $CLI islogin 2>&1 | Out-Null
  }
  Start-Sleep -Seconds 28
  $st = Get-IDEState
  Write-Host ("  进程数=" + $st.Count)
  $main = $st.Wins | Sort-Object -Property W -Descending | Select-Object -First 1
  if ($main) {
    [void][WW]::ShowWindow([IntPtr]$main.H, 9)
    [void][WW]::ShowWindow([IntPtr]$main.H, 5)
    [void][WW]::SetWindowPos([IntPtr]$main.H, [IntPtr]::Zero, 20, 10, 1700, 1000, 0x0040)
    [void][WW]::SetForegroundWindow([IntPtr]$main.H)
    Start-Sleep -Seconds 4
    $br = Measure-Brightness $main.H $main.W $main.Ht
    Write-Host ("  主窗口 " + $main.W + "x" + $main.Ht + " Vis=" + [WW]::IsWindowVisible([IntPtr]$main.H) + " 亮度Mean=" + $br.Mean + " Var=" + $br.Var)
    $results += [pscustomobject]@{
      Case = $c.Name
      Procs = $st.Count
      Visible = [WW]::IsWindowVisible([IntPtr]$main.H)
      Mean = $br.Mean
      Var = $br.Var
      Verdict = $(if ($br.Var -gt 200) { 'RENDERED' } else { 'BLANK' })
    }
  } else {
    Write-Host "  无主窗口"
    $results += [pscustomobject]@{ Case = $c.Name; Procs = $st.Count; Visible = $false; Mean = -1; Var = -1; Verdict = 'NO-WINDOW' }
  }
}

Write-Host ""
Write-Host "================ 结果汇总 ================"
$results | Format-Table -AutoSize
$results | ConvertTo-Json | Set-Content "$OUT\matrix-result.json" -Encoding utf8
