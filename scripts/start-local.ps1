# Піднімає весь стенд локально: нода Hardhat, контракти, версії моделей, API, оракул, вебінтерфейс.
#   powershell -ExecutionPolicy Bypass -File scripts/start-local.ps1
# Зупинка: scripts/stop-local.ps1
$ErrorActionPreference = "Stop"
$env:Path = [Environment]::GetEnvironmentVariable("Path","Machine") + ";" + [Environment]::GetEnvironmentVariable("Path","User")
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
if (Test-Path .local-pids.json) { & "$PSScriptRoot\stop-local.ps1" }
Remove-Item api\data.sqlite, oracle\state.sqlite, oracle\oracle.log -ErrorAction SilentlyContinue
$pids = @{}
$pids.node = (Start-Process cmd.exe -ArgumentList "/c npx hardhat node > docs\node.log 2>&1" -WindowStyle Hidden -PassThru).Id
Start-Sleep 8
npx hardhat run scripts/deploy.js --network localhost
npx hardhat run scripts/register-models.js --network localhost
$env:ORACLE_PRIVATE_KEY = (node scripts/local-keys.js 1)
$env:CHAIN = "localhost"; $env:DEV_MODE = "1"
$pids.api = (Start-Process python -ArgumentList "-m","uvicorn","api.app:app","--port","8000" -WindowStyle Hidden -PassThru -RedirectStandardOutput docs\api.log -RedirectStandardError docs\api.err.log).Id
$pids.oracle = (Start-Process python -ArgumentList "oracle/service.py" -WindowStyle Hidden -PassThru -RedirectStandardOutput docs\oracle.out.log -RedirectStandardError docs\oracle.err.log).Id
$pids.ui = (Start-Process node -ArgumentList "scripts/serve.js" -WindowStyle Hidden -PassThru).Id
$pids | ConvertTo-Json | Set-Content .local-pids.json
Start-Sleep 6
Write-Host "Стенд запущено: UI http://localhost:8080/?mock=1  API http://127.0.0.1:8000/docs"
