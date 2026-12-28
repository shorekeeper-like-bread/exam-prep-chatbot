# Enable or disable starting the chatbot automatically on Windows sign-in.  Disable: .\autostart.ps1 -Off
param([switch]$Off)
$lnk = Join-Path ([Environment]::GetFolderPath('Startup')) 'Chatbot on thi.lnk'
if ($Off) { if (Test-Path $lnk) { Remove-Item $lnk }; "Autostart disabled."; return }
$s = (New-Object -ComObject WScript.Shell).CreateShortcut($lnk)
$s.TargetPath = Join-Path $PSScriptRoot 'START-CHATBOT.bat'
$s.Arguments = 'auto'
$s.WorkingDirectory = $PSScriptRoot
$s.WindowStyle = 7
$s.Save()
"Autostart enabled: $(Test-Path $lnk) $lnk"
