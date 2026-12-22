param([string]$ScreenshotDirectory = '../docs/phase9_7/screenshots')
$ErrorActionPreference = 'Stop'
Push-Location $PSScriptRoot
$names = @('VITE_DATA_MODE','PLAYWRIGHT_SCREENSHOT_DIR')
$previous = @{}
foreach ($name in $names) { $previous[$name] = [Environment]::GetEnvironmentVariable($name, 'Process') }
$server = $null
try {
  $env:VITE_DATA_MODE = 'mock'
  $env:PLAYWRIGHT_SCREENSHOT_DIR = $ScreenshotDirectory
  $server = Start-Process -FilePath (Get-Command node).Source -ArgumentList 'node_modules/vite/bin/vite.js','--host','127.0.0.1','--port','5176','--strictPort' -WindowStyle Hidden -PassThru
  $ready = $false
  for ($i=0; $i -lt 60; $i++) {
    if ($server.HasExited) { throw 'Vite exited before readiness' }
    try { Invoke-WebRequest 'http://127.0.0.1:5176' -TimeoutSec 1 | Out-Null; $ready = $true; break }
    catch { Start-Sleep -Milliseconds 500 }
  }
  if (!$ready) { throw 'Vite readiness timed out' }
  & node node_modules/@playwright/test/cli.js test --config playwright.competition.config.ts --reporter=line,json
  $result = $LASTEXITCODE
} finally {
  if ($server -and !$server.HasExited) { $server.Kill(); $server.WaitForExit() }
  if ($server) { $server.Dispose() }
  foreach ($name in $names) { [Environment]::SetEnvironmentVariable($name, $previous[$name], 'Process') }
  Pop-Location
}
exit $result
