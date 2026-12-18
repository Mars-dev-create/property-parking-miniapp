
Add-Type @"
using System;
using System.Runtime.InteropServices;
public class Win32b {
  [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr hWnd);
  [DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr hWnd, int nCmdShow);
  [DllImport("user32.dll")] public static extern bool SetCursorPos(int x, int y);
  [DllImport("user32.dll")] public static extern void mouse_event(int dwFlags, int dx, int dy, int dwData, int dwExtraInfo);
}
"@
$p = Get-Process -Id 41728
[Win32b]::ShowWindow($p.MainWindowHandle, 9) | Out-Null
[Win32b]::SetForegroundWindow($p.MainWindowHandle) | Out-Null
Start-Sleep -Milliseconds 400
# leftmost layout icon: simulator. window origin 228,9; icon ~974,70
[Win32b]::SetCursorPos(1202, 79)
Start-Sleep -Milliseconds 150
[Win32b]::mouse_event(0x0002, 0, 0, 0, 0)
Start-Sleep -Milliseconds 80
[Win32b]::mouse_event(0x0004, 0, 0, 0, 0)
Write-Output "clicked 1202,79"
