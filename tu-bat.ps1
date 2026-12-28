# Bật hoặc tắt việc chatbot tự chạy khi đăng nhập Windows.  Tắt: .\tu-bat.ps1 -Tat
param([switch]$Tat)
$lnk = Join-Path ([Environment]::GetFolderPath('Startup')) 'Chatbot on thi.lnk'
if ($Tat) { if (Test-Path $lnk) { Remove-Item $lnk }; "Da tat tu bat."; return }
$s = (New-Object -ComObject WScript.Shell).CreateShortcut($lnk)
$s.TargetPath = Join-Path $PSScriptRoot 'CHAY-CHATBOT.bat'
$s.Arguments = 'auto'
$s.WorkingDirectory = $PSScriptRoot
$s.WindowStyle = 7
$s.Save()
"Da bat tu bat: $(Test-Path $lnk) $lnk"
