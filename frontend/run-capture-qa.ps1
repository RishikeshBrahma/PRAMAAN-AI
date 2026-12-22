$ErrorActionPreference = 'Stop'
Push-Location $PSScriptRoot
$names = @('VITE_DATA_MODE','VITE_API_BASE_URL','VITE_SUPABASE_URL','VITE_SUPABASE_ANON_KEY','QA_EXTERNAL_SERVER')
$previous = @{}
foreach ($name in $names) { $previous[$name] = [Environment]::GetEnvironmentVariable($name, 'Process') }
$server = $null
try {
  $env:VITE_DATA_MODE = 'live'
  $env:VITE_API_BASE_URL = 'http://127.0.0.1:5175/api/v1'
  $env:VITE_SUPABASE_URL = 'http://127.0.0.1:5175'
  $env:VITE_SUPABASE_ANON_KEY = 'sb_publishable_synthetic'
  $env:QA_EXTERNAL_SERVER = '1'
  $server = Start-Process -FilePath (Get-Command node).Source -ArgumentList 'node_modules/vite/bin/vite.js','--host','127.0.0.1','--port','5175','--strictPort' -WindowStyle Hidden -PassThru
  $ready = $false
  for ($i=0; $i -lt 60; $i++) {
    if ($server.HasExited) { throw 'Vite exited before readiness' }
    try { Invoke-WebRequest 'http://127.0.0.1:5175' -TimeoutSec 1 | Out-Null; $ready = $true; break }
    catch { Start-Sleep -Milliseconds 500 }
  }
  if (!$ready) { throw 'Vite readiness timed out' }
  & node node_modules/@playwright/test/cli.js test --config playwright.qa.config.ts --reporter=line,json
  $result = $LASTEXITCODE
} finally {
  if ($server -and !$server.HasExited) { $server.Kill(); $server.WaitForExit() }
  if ($server) { $server.Dispose() }
  foreach ($name in $names) { [Environment]::SetEnvironmentVariable($name, $previous[$name], 'Process') }
  Pop-Location
}
exit $result
