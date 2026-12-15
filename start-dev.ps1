param(
    [switch]$Once,
    [switch]$StopServices,
    [string]$Device,
    [int]$Port = 8001
)
$ErrorActionPreference = 'Stop'
$projectPython = Join-Path $PSScriptRoot '.venv3d\Scripts\python.exe'
if (-not (Test-Path -LiteralPath $projectPython)) {
    throw 'Missing .venv3d. Install backend dependencies before starting the dev connection.'
}
$devArguments = @((Join-Path $PSScriptRoot 'tools\dev\connect.py'), '--port', "$Port")
if ($Once) { $devArguments += '--once' }
if ($StopServices) { $devArguments += '--stop-services' }
if ($Device) { $devArguments += @('--device', $Device) }
& $projectPython @devArguments
exit $LASTEXITCODE
