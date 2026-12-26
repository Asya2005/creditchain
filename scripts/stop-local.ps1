# Зупиняє процеси, запущені start-local.ps1 (лише ті, чиї PID збережено).
$root = Split-Path -Parent $PSScriptRoot
$f = Join-Path $root ".local-pids.json"
if (Test-Path $f) {
  $p = Get-Content $f | ConvertFrom-Json
  foreach ($n in "ui","oracle","api","node") { if ($p.$n) { taskkill /PID $p.$n /T /F 2>$null | Out-Null } }
  Remove-Item $f
}
