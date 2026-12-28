# Cài link cố định qua Cloudflare. Cần có sẵn tên miền trong tài khoản Cloudflare.
# Chạy: powershell -ExecutionPolicy Bypass -File .\cai-cloudflare.ps1 -Link onthi.tenmien.com     Gỡ: thêm -Tat
param([string]$Link, [switch]$Tat)
$cf = Join-Path $PSScriptRoot 'tools\cloudflared.exe'
$ghi = Join-Path $PSScriptRoot 'tools\cloudflare.txt'  # có file này thì CHAY-CHATBOT.bat tự mở link Cloudflare
if ($Tat) { if (Test-Path $ghi) { Remove-Item $ghi }; 'Da tat. Lan sau mo chatbot se khong mo link Cloudflare nua.'; return }
if ($Link -notmatch '^([a-z0-9]([a-z0-9-]*[a-z0-9])?\.)+[a-z]{2,}$') { 'Can ghi link day du, vi du: -Link onthi.tenmien.com'; exit 1 }
if (-not (Test-Path "$HOME\.cloudflared\cert.pem")) {
  'Trinh duyet sap mo trang Cloudflare. Dang nhap, chon ten mien roi bam Authorize.'
  & $cf tunnel login
  if (-not (Test-Path "$HOME\.cloudflared\cert.pem")) { 'Chua cap quyen xong, chay lai nhe.'; exit 1 }
}
$co = (& $cf tunnel list --name onthi --output json 2>$null | Out-String).Trim()
if (-not $co -or $co -in 'null', '[]') {
  & $cf tunnel create onthi
  if ($LASTEXITCODE) { 'Khong tao duoc tunnel.'; exit 1 }
}
& $cf tunnel route dns onthi $Link   # không ghi đè bản ghi đã có
if ($LASTEXITCODE) { "Khong gan duoc $Link. Neu ten nay dang dung cho viec khac thi chon ten khac."; exit 1 }
Set-Content -Path $ghi -Value $Link -Encoding ascii -NoNewline
"Xong. Mo lai CHAY-CHATBOT.bat de bat link https://$Link"
