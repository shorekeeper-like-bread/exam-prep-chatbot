# Convert legacy .doc/.ppt files (.ole in data/raw) to PDF using installed Word and PowerPoint. Macros disabled, opened read-only.
$root = Split-Path $PSScriptRoot
$files = Get-ChildItem -LiteralPath "$root\data\raw" -Recurse -File -Filter *.ole
$tmp = New-Item -ItemType Directory -Force (Join-Path $env:TEMP ("ole_" + [guid]::NewGuid().ToString("N")))
$word = New-Object -ComObject Word.Application; $word.Visible = $false; $word.DisplayAlerts = 0; $word.AutomationSecurity = 3
$ppt = New-Object -ComObject PowerPoint.Application; $ppt.AutomationSecurity = 3; $ppt.DisplayAlerts = 1
$ok = 0
foreach ($f in $files) {
  $pdf = [IO.Path]::ChangeExtension($f.FullName, ".pdf")
  if (Test-Path -LiteralPath $pdf) { $ok++; continue }
  $isPpt = [Text.Encoding]::Unicode.GetString([IO.File]::ReadAllBytes($f.FullName)).Contains("PowerPoint Document")
  $src = Join-Path $tmp ("in" + $(if ($isPpt) { ".ppt" } else { ".doc" })); $out = Join-Path $tmp "out.pdf"
  Copy-Item -LiteralPath $f.FullName $src -Force
  try {
    if ($isPpt) { $d = $ppt.Presentations.Open($src, -1, 0, 0); $d.SaveAs($out, 32); $d.Close() }
    else { $d = $word.Documents.Open($src, $false, $true, $false, "x"); $d.ExportAsFixedFormat($out, 17); $d.Close(0) }
    Move-Item -LiteralPath $out $pdf; $ok++
  } catch { "ERROR $($f.Name): $($_.Exception.Message)" }
}
$word.Quit(0); $ppt.Quit()
Remove-Item -LiteralPath $tmp -Recurse -Force
"converted $ok/$($files.Count)"
