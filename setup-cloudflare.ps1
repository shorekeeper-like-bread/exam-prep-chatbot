# Set up a permanent Cloudflare link. Requires a domain in your Cloudflare account.
# Run: powershell -ExecutionPolicy Bypass -File .\setup-cloudflare.ps1 -Link exam.yourdomain.com     Remove: add -Off
param([string]$Link, [switch]$Off)
$cf = Join-Path $PSScriptRoot 'tools\cloudflared.exe'
$cfg = Join-Path $PSScriptRoot 'tools\cloudflare.txt'  # when present, START-CHATBOT.bat opens the Cloudflare link automatically
if ($Off) { if (Test-Path $cfg) { Remove-Item $cfg }; 'Disabled. Next time you start the chatbot it will not open the Cloudflare link.'; return }
if ($Link -notmatch '^([a-z0-9]([a-z0-9-]*[a-z0-9])?\.)+[a-z]{2,}$') { 'Provide a full hostname, e.g.: -Link exam.yourdomain.com'; exit 1 }
if (-not (Test-Path "$HOME\.cloudflared\cert.pem")) {
  'Your browser will open Cloudflare. Sign in, choose your domain, and click Authorize.'
  & $cf tunnel login
  if (-not (Test-Path "$HOME\.cloudflared\cert.pem")) { 'Authorization not completed, please run again.'; exit 1 }
}
$found = (& $cf tunnel list --name onthi --output json 2>$null | Out-String).Trim()
if (-not $found -or $found -in 'null', '[]') {
  & $cf tunnel create onthi
  if ($LASTEXITCODE) { 'Could not create tunnel.'; exit 1 }
}
& $cf tunnel route dns onthi $Link   # does not overwrite an existing record
if ($LASTEXITCODE) { "Could not bind $Link. If this hostname is already in use, pick another."; exit 1 }
Set-Content -Path $cfg -Value $Link -Encoding ascii -NoNewline
"Done. Reopen START-CHATBOT.bat to enable https://$Link"
